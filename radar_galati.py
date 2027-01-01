#!/usr/bin/env python3
"""
Radar ANM — observație radar pentru toată România (plus Republica Moldova și zona Odesei, cât acoperă radarele)
și estimarea cantitativă a precipitațiilor (QPE), din volumele polare ale celor 7 radare ANM: Medgidia, Bârnova,
București, Bobohalma, Craiova, Oradea, Timișoara (ODIM_H5, banda S, la 5 minute; date deschise ANM, CC BY 4.0).

Lanțul de procesare, pe fiecare volum (la 5 minute), după literatura de specialitate:
  1. citire parțială (HTTP Range) a celor 3 elevații de jos: DBZH, ZDR, KDP, RHOHV, VRAD; ETOP (produs ANM);
  2. blocarea fasciculului de relief (Bech et al. 2003, J. Atmos. Oceanic Technol. 20, 845–855), cu raza
     efectivă 4/3 și lățimea fasciculului din fișier; „hybrid scan”: în fiecare punct, cea mai joasă elevație
     blocată sub 50%, cu corecția reflectivității pentru blocarea parțială 10–50% (Fulton et al. 1998, Wea.
     Forecasting 13, 377–395);
  3. textura reflectivității și clasificarea hidrometeorilor fuzzy (Park et al. 2009, Wea. Forecasting 24,
     730–748), cu stratul de topire din volum (Giangrande et al. 2008, J. Appl. Meteor. Climatol. 47, 1354–1364);
     ecourile de sol / biologice sunt clase ale algoritmului; hartă statică de ecouri fixe după frecvența de
     apariție (practica OPERA/BALTRAD, Ośrodka et al. 2014) pentru turbine eoliene și ținte fixe;
  4. intensitatea după clasa de hidrometeori (algoritmul NEXRAD, Giangrande & Ryzhkov 2008, J. Appl. Meteor.
     Climatol. 47, 2445–2462);
  5. compozit „cel mai jos fascicul” din cele 7 radare;
  6. cumul orar: fiecare volum reprezintă 5 minute; ora (încheiată la HH:00) se calculează doar unde există
     ≥ 10 din 12 volume valide (lipsurile se compensează proporțional), altfel rămâne necunoscută;
  7. tipul precipitației la sol pe relieful real (baza stratului de topire și temperatura umedă la stații,
     Stull 2011); vânt VAD (Browning & Wexler 1968); deplasarea ecourilor prin corelație.

Ieșiri: pagina radar.html (România, valori exacte la mouse) și cumulul orar pe grila comună ALADIN
(qpe/ro_YYYYMMDDHH.npz), folosit de obs_harti.py pentru precipitațiile orare și zilnice îmbinate cu pluviometrele.
"""
import base64
import gzip
import hashlib
import http.client
import io
import json
import logging
import math
import os
import re
import shutil
import ssl
import struct
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
try:
    import cloud_patch  # noqa: F401  publicare robustă pe GitHub: arbori mari pe bucăți, reîncercări (vezi cloud_patch.py)
except ImportError:
    pass
import wis2
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import numpy as np

log = logging.getLogger("radar")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "radar")
CACHE = os.path.join(HERE, "radar_cache")
QPE = os.path.join(HERE, "qpe")


# lăcat: la 5 minute, o rulare mai lentă nu trebuie să se suprapună peste următoarea (fișierele de stare s-ar strica)
LOCK = os.path.join(tempfile.gettempdir(), "radar_galati.lock")
LOCK_MAX_S = 540                       # lacăt mai vechi de 9 min = rulare moartă (paznicul oprește orice rulare la 8 min 20 s)


def ia_lacatul():
    try:
        if os.path.exists(LOCK):
            try:
                pornit = float(open(LOCK, encoding="utf-8").read().split()[1])
            except (ValueError, IndexError, OSError):
                pornit = os.path.getmtime(LOCK)
            if time.time() - pornit < LOCK_MAX_S:
                return False
        with open(LOCK, "w", encoding="utf-8") as f:
            f.write("%d %.0f" % (os.getpid(), time.time()))
    except OSError:
        pass
    return True


def lasa_lacatul():
    try:
        os.remove(LOCK)
    except OSError:
        pass


HOST = "opendata.meteoromania.ro"
SRC = "https://%s/radar/" % HOST
# ordinea contează: indicele radarului e salvat în compozit („who”); radarele noi se adaugă la sfârșit
RADARS = {"MED": "Medgidia", "BAR": "Bârnova", "BUC": "București", "BOB": "Bobohalma", "CRA": "Craiova",
          "ORA": "Oradea", "TIM": "Timișoara"}
# poziția radarelor (lat, lon, altitudinea antenei în m), din atributele /where ale volumelor ANM (07.12.2026);
# folosită doar pentru masca zonei acoperite — prelucrarea citește poziția din fiecare volum
RADAR_POS = {"MED": (44.243359, 28.250585, 112.0), "BAR": (47.011836, 27.582546, 454.0), "BUC": (44.512667, 26.077346, 133.0),
             "BOB": (46.360216, 24.225228, 567.0), "CRA": (44.310293, 23.86743, 218.5), "ORA": (47.092181, 21.942893, 246.0),
             "TIM": (45.77174, 21.257725, 145.0)}
RANGE_KM = 230.0                                    # raza volumelor ANM (produsele ANM: 700 × 658 m în jurul radarului)
RCODES = list(RADARS)
VOLP = ["dBZ", "ZDR", "KDP", "RhoHV", "V"]          # volume polare necesare (Height = ETOP, opțional)
QMAP = {"dBZ": "DBZH", "ZDR": "ZDR", "KDP": "KDP", "RhoHV": "RHOHV", "V": "VRAD"}
NTILT = 3                                           # elevațiile de jos folosite în „hybrid scan”
KEEP_FRAMES = 37                                    # 3 ore la 5 minute (inclusiv capetele)
FRAME_SPAN_MIN = 180                                # fereastra de timp a paginii
BUDGET_S = 170                                      # timp maxim de procesare pe rulare (rularea e la 5 minute)
LOOKBACK_H = 6                                      # recuperare după oprirea calculatorului (orele mai vechi: compozitul ANM)
CENTER = (45.4353, 28.0080)                         # Galați: originea grilei (proiecție lat/lon cu pas fix)
KX = 111.32 * math.cos(math.radians(CENTER[0]))
KY = 110.57
# grila de lucru, 1 km: acoperă toată raza (230 km) a celor 7 radare (Timișoara până la −759, Oradea/Bârnova
# până la +414, Medgidia până la −362 și +249). Originea și pasul nu se schimbă față de grila veche (−392 … 258,
# −368 … 410), așa că fișierele vechi se mută doar cu un decalaj de coloane (vezi migreaza_grila)
XW, XE, YS, YN = -764, 258, -368, 416
XW_OLD, YN_OLD, GH_OLD, GW_OLD = -392, 410, 779, 651
GX = np.arange(XW, XE + 1, dtype=np.float64)
GY = np.arange(YN, YS - 1, -1, dtype=np.float64)    # rândul 0 = nord
GH, GW = GY.size, GX.size
GLON = CENTER[1] + GX[None, :] / KX + 0 * GY[:, None]
GLAT = CENTER[0] + GY[:, None] / KY + 0 * GX[None, :]


def _dist_km(la1, lo1, la2, lo2):
    p1, p2 = np.radians(la1), np.radians(la2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def set_window(pxw, pxe, pys, pyn):
    """fereastra de lucru (km față de Galați, x spre est, y spre nord) pe grila de 1 km: pagina radar (România) sau,
       pentru drumuri.py, pătratul de ±250 km în jurul Galațiului (cu aceeași grilă, aceleași date)"""
    global PXW, PXE, PYS, PYN, PH, PW, PR0, PC0, PSL, GI, GJ, PDIST, RDIST, INSIDE, BOUNDS, MERC_ROWS, HALF
    PXW, PXE, PYS, PYN = pxw, pxe, pys, pyn
    PH, PW = PYN - PYS + 1, PXE - PXW + 1
    PR0, PC0 = YN - PYN, PXW - XW
    PSL = (slice(PR0, PR0 + PH), slice(PC0, PC0 + PW))
    GI, GJ = PYN, -PXW                                  # Galați în fereastră (rând, coloană)
    PDIST = np.hypot(GX[None, PC0:PC0 + PW], GY[PR0:PR0 + PH, None])  # distanța față de Galați (km)
    # zona acoperită: în raza a cel puțin unui radar
    RDIST = np.min([_dist_km(GLAT[PSL], GLON[PSL], la, lo) for la, lo, _ in RADAR_POS.values()], axis=0)
    INSIDE = RDIST <= RANGE_KM
    BOUNDS = [float(GLON[0, PC0]) - 0.5 / KX, float(GLAT[PR0 + PH - 1, 0]) - 0.5 / KY,
              float(GLON[0, PC0 + PW - 1]) + 0.5 / KX, float(GLAT[PR0, 0]) + 0.5 / KY]
    _merc = lambda la: np.log(np.tan(np.pi / 4 + np.radians(la) / 2))
    _yT, _yB = _merc(BOUNDS[3]), _merc(BOUNDS[1])
    _latr = np.degrees(2 * np.arctan(np.exp(_yT + (_yB - _yT) * (np.arange(PH) + 0.5) / PH))) - 90
    MERC_ROWS = np.clip(np.round(PYN - (_latr - CENTER[0]) * KY).astype(int), 0, PH - 1)
    HALF = PYN if (PYN == -PYS == PXE == -PXW) else None   # doar pentru fereastra pătrată (pagina Drumuri)


# fereastra paginii radar: România + Republica Moldova + Odesa, puțin peste granițe (20,0–31,2 °E, 43,2–48,5 °N);
# include tot pătratul de ±250 km al paginii Drumuri, ca drumuri.py să poată decupa cadrele radar
set_window(-626, 250, -250, 339)
PAGE_PR0, PAGE_PC0, PAGE_PH, PAGE_PW = PR0, PC0, PH, PW


def in_zone(lat, lon):
    """punctele (lat, lon) din zona acoperită a paginii"""
    lat = np.asarray(lat, float); lon = np.asarray(lon, float)
    i = np.round(PYN - (lat - CENTER[0]) * KY).astype(int); j = np.round((lon - CENTER[1]) * KX - PXW).astype(int)
    ok = (i >= 0) & (i < PH) & (j >= 0) & (j < PW)
    out = np.zeros(lat.shape, bool)
    out[ok] = INSIDE[i[ok], j[ok]]
    return out


_ROW = None


def ro_window():
    """masca României pe fereastra paginii (conturul județelor, romania_contur.py): temperatura, rafala și riscurile
       vin din analiza stațiilor ANM + modele, deci se arată pe țară, nu pe aria (neregulată) a radarelor"""
    global _ROW
    if _ROW is None:
        try:
            from romania_contur import INELE
            lat = GLAT[PSL][:, 0]; lon = GLON[PSL][0, :]
            E = np.vstack([np.hstack([np.asarray(r, float), np.roll(np.asarray(r, float), -1, axis=0)]) for r in INELE])
            x1, y1, x2, y2 = E.T
            M = np.zeros((lat.size, lon.size), bool)
            for r, la in enumerate(lat):
                c = (y1 <= la) != (y2 <= la)
                if not c.any():
                    continue
                xs = np.sort(x1[c] + (la - y1[c]) * (x2[c] - x1[c]) / (y2[c] - y1[c]))
                for k in range(0, len(xs) - 1, 2):
                    M[r, (lon >= xs[k]) & (lon < xs[k + 1])] = True
            _ROW = M if M.shape == INSIDE.shape else INSIDE
        except Exception as e:
            log.warning("conturul României nu a putut fi folosit (%s): rămâne aria radarelor", e)
            _ROW = INSIDE
    return _ROW


# grila comună ALADIN (pentru precipitațiile pe România)
A_LON0, A_LAT0, A_DLON, A_DLAT, A_W, A_H = 19.0, 42.5, 0.03, 0.021, 367, 334
RE = 6371000.0
KE = 4.0 / 3.0
PLACES = [("Galați", 45.4353, 28.0080), ("Brăila", 45.2692, 27.9575), ("Tulcea", 45.1787, 28.8050), ("Focșani", 45.6967, 27.1837),
          ("Tecuci", 45.8496, 27.4268), ("Bârlad", 46.2316, 27.6694), ("Buzău", 45.1500, 26.8333), ("Râmnicu Sărat", 45.3800, 27.0600),
          ("Isaccea", 45.2700, 28.4600), ("Măcin", 45.2430, 28.1350), ("Hârșova", 44.6880, 27.9500), ("Slobozia", 44.5640, 27.3660),
          ("Vaslui", 46.6400, 27.7300), ("Adjud", 46.1000, 27.1700), ("Cahul (MD)", 45.9070, 28.1990), ("Reni (UA)", 45.4560, 28.2830),
          ("Ismail (UA)", 45.3500, 28.8370), ("Bujor", 45.8700, 27.9100), ("Ianca", 45.1350, 27.4750), ("Babadag", 44.8930, 28.7120),
          ("Constanța", 44.1733, 28.6383), ("Medgidia", 44.2500, 28.2700), ("Călărași", 44.2000, 27.3300), ("Bacău", 46.5670, 26.9140),
          ("Onești", 46.2500, 26.7700), ("Huși", 46.6730, 28.0620), ("Bolgrad (UA)", 45.6770, 28.6140), ("Comrat (MD)", 46.3000, 28.6560),
          ("Sulina", 45.1560, 29.6530), ("Urziceni", 44.7180, 26.6420), ("Ploiești", 44.9400, 26.0300), ("Fetești", 44.3850, 27.8300),
          ("Mahmudia", 45.0850, 29.0800), ("Panciu", 45.9080, 27.0870), ("Mărășești", 45.8800, 27.2300), ("Pogoanele", 44.9160, 27.0000),
          ("Iași", 47.1585, 27.6014), ("Suceava", 47.6514, 26.2556), ("Botoșani", 47.7486, 26.6694), ("Piatra Neamț", 46.9275, 26.3708),
          ("Roman", 46.9200, 26.9300), ("Miercurea Ciuc", 46.3600, 25.8000), ("Sfântu Gheorghe", 45.8636, 25.7875), ("Brașov", 45.6427, 25.5887),
          ("Târgu Mureș", 46.5425, 24.5575), ("Sibiu", 45.7983, 24.1256), ("Pitești", 44.8565, 24.8692), ("Târgoviște", 44.9254, 25.4567),
          ("Râmnicu Vâlcea", 45.1000, 24.3693), ("Craiova", 44.3302, 23.7949), ("Slatina", 44.4300, 24.3700), ("Alexandria", 43.9686, 25.3328),
          ("Giurgiu", 43.9037, 25.9699), ("București", 44.4268, 26.1025), ("Ruse (BG)", 43.8356, 25.9657), ("Silistra (BG)", 44.1170, 27.2600),
          ("Dobrich (BG)", 43.5726, 27.8273), ("Varna (BG)", 43.2141, 27.9147), ("Shumen (BG)", 43.2706, 26.9361), ("Mangalia", 43.8170, 28.5830),
          ("Chișinău (MD)", 47.0105, 28.8638), ("Bălți (MD)", 47.7617, 27.9289), ("Tiraspol (MD)", 46.8403, 29.6433), ("Odesa (UA)", 46.4825, 30.7233),
          ("Bilhorod-Dnistrovskîi (UA)", 46.1900, 30.3400), ("Deva", 45.8833, 22.9000), ("Cluj-Napoca", 46.7712, 23.6236), ("Bistrița", 47.1333, 24.5000),
          ("Vatra Dornei", 47.3450, 25.3600), ("Câmpulung Moldovenesc", 47.5300, 25.5500), ("Sinaia", 45.3500, 25.5500), ("Vrancea (munte)", 45.7400, 26.5700),
          ("Tulcea – Delta (Gorgova)", 45.1700, 29.1700), ("Fălticeni", 47.4600, 26.3000), ("Dorohoi", 47.9600, 26.4000), ("Hunedoara", 45.7500, 22.9000),
          # vestul și centrul țării (pagina acoperă toată România, din 07.12.2026)
          ("Timișoara", 45.7489, 21.2087), ("Arad", 46.1866, 21.3123), ("Oradea", 47.0465, 21.9189), ("Satu Mare", 47.7900, 22.8857),
          ("Baia Mare", 47.6567, 23.5850), ("Sighetu Marmației", 47.9289, 23.8925), ("Zalău", 47.1911, 23.0572), ("Alba Iulia", 46.0667, 23.5833),
          ("Reșița", 45.3008, 21.8892), ("Drobeta-Turnu Severin", 44.6369, 22.6597), ("Târgu Jiu", 45.0333, 23.2833), ("Caransebeș", 45.4214, 22.2219),
          ("Petroșani", 45.4167, 23.3667), ("Lugoj", 45.6886, 21.9031), ("Turda", 46.5667, 23.7833), ("Mediaș", 46.1667, 24.3500),
          ("Sighișoara", 46.2197, 24.7964), ("Făgăraș", 45.8447, 24.9744), ("Odorheiu Secuiesc", 46.3000, 25.3000), ("Gheorgheni", 46.7239, 25.6017),
          ("Toplița", 46.9236, 25.3489), ("Reghin", 46.7756, 24.7083), ("Dej", 47.1417, 23.8750), ("Beiuș", 46.6667, 22.3500),
          ("Carei", 47.6833, 22.4667), ("Orșova", 44.7253, 22.3961), ("Calafat", 43.9900, 22.9339), ("Caracal", 44.1125, 24.3472),
          ("Turnu Măgurele", 43.7517, 24.8708), ("Roșiori de Vede", 44.1114, 24.9942), ("Oltenița", 44.0867, 26.6367), ("Câmpina", 45.1250, 25.7417),
          ("Câmpulung", 45.2678, 25.0464), ("Curtea de Argeș", 45.1392, 24.6792), ("Motru", 44.8033, 22.9711),
          ("Vidin (BG)", 43.9900, 22.8725), ("Pleven (BG)", 43.4170, 24.6067), ("Vršac (RS)", 45.1167, 21.3036), ("Kikinda (RS)", 45.8297, 20.4653),
          ("Szeged (HU)", 46.2530, 20.1414), ("Békéscsaba (HU)", 46.6833, 21.1000), ("Debrecen (HU)", 47.5316, 21.6273),
          ("Cernăuți (UA)", 48.2915, 25.9403), ("Soroca (MD)", 48.1558, 28.2975), ("Orhei (MD)", 47.3831, 28.8231),
          ("Ungheni (MD)", 47.2108, 27.8000), ("Edineț (MD)", 48.1683, 27.3050)]


# ---------------- acces HTTP (conexiuni persistente, citire parțială) ----------------
_TL = threading.local()
STATS = {"bytes": 0, "req": 0}
_SLOCK = threading.Lock()


def _conn(fresh=False):
    c = getattr(_TL, "c", None)
    if c is None or fresh:
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
        c = http.client.HTTPSConnection(HOST, timeout=60, context=ssl.create_default_context())
        _TL.c = c
    return c


def http_get(path, rng=None, tries=4):
    """GET pe aceeași conexiune (keep-alive); rng = (start, end) inclusiv → (date, mărimea totală)"""
    for k in range(tries):
        try:
            c = _conn(fresh=k > 0)
            h = {"User-Agent": "HartiMeteo/2.0", "Connection": "keep-alive"}
            if rng:
                h["Range"] = "bytes=%d-%d" % rng
            c.request("GET", path, headers=h)
            r = c.getresponse()
            data = r.read()
            if r.status == 404:
                raise FileNotFoundError(path)
            if r.status not in (200, 206):
                raise IOError("HTTP %d %s" % (r.status, path))
            total = len(data)
            cr = r.getheader("Content-Range")
            if cr and "/" in cr:
                total = int(cr.rsplit("/", 1)[1])
            with _SLOCK:
                STATS["bytes"] += len(data); STATS["req"] += 1
            return data, total
        except FileNotFoundError:
            raise
        except Exception:
            if k == tries - 2:
                break
            time.sleep(2 * (k + 1))
    # rezervă: urllib (respectă proxy-ul configurat în sistem), fără conexiune persistentă
    req = urllib.request.Request(SRC.rsplit("/radar/", 1)[0] + path, headers={"User-Agent": "HartiMeteo/2.0", **({"Range": "bytes=%d-%d" % rng} if rng else {})})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = r.read()
            total = len(data)
            cr = r.headers.get("Content-Range")
            if cr and "/" in cr:
                total = int(cr.rsplit("/", 1)[1])
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise FileNotFoundError(path)
        raise
    with _SLOCK:
        STATS["bytes"] += len(data); STATS["req"] += 1
    return data, total


_RFC = {}                                            # calea → (bucățile citite, mărimea); doar în rularea curentă
_RFC_ORDER = []
_RFC_MAX = 48


class RangeFile(io.RawIOBase):
    """fișier la distanță citit pe bucăți (HTTP Range), pentru h5py. Bucăți de 1 MB: volumele ANM au 0,2–0,8 MB, deci
       fiecare se citește dintr-o singură cerere. Cu 7 radare, bucățile de 16 kB însemnau ~460 de cereri la fiecare
       5 minute, iar serverul ANM le servește cam 4 pe secundă: 2 minute pe moment (rularea din 07.12.2026, 21:30)"""
    BS = 1 << 20

    def __init__(self, path):
        self.path = path; self.pos = 0
        c = _RFC.get(path)
        if c is not None:                            # același fișier citit din nou în rulare (volumul complet pentru
            self.blocks, self.size = c               # analizor): fără o nouă descărcare de la ANM
            return
        self.blocks = {}
        d, self.size = http_get(path, (0, self.BS - 1))
        self.blocks[0] = d
        _RFC[path] = (self.blocks, self.size); _RFC_ORDER.append(path)
        while len(_RFC_ORDER) > _RFC_MAX:
            _RFC.pop(_RFC_ORDER.pop(0), None)

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        k0, k1 = self.pos // self.BS, (self.pos + n - 1) // self.BS
        miss = [k for k in range(k0, k1 + 1) if k not in self.blocks]
        if miss:
            a, z = miss[0], miss[-1]
            d, _ = http_get(self.path, (a * self.BS, min(self.size, (z + 1) * self.BS) - 1))
            for k in range(a, z + 1):
                self.blocks[k] = d[(k - a) * self.BS:(k - a + 1) * self.BS]
        out = b"".join(self.blocks[k] for k in range(k0, k1 + 1))
        o = self.pos - k0 * self.BS
        b[:n] = out[o:o + n]
        self.pos += n
        return n


class LocalFile(io.FileIO):
    pass


def open_src(code, ts, prod):
    loc = os.environ.get("RADAR_LOCAL")
    if loc:
        return open(os.path.join(loc, "%s_%s%s.hdf" % (code, ts, prod)), "rb")
    return RangeFile("/radar/%s/%s_%s%s.hdf" % (code, code, ts, prod))


def listing(code):
    """{ts: set(produse)} din indexul directorului radarului"""
    loc = os.environ.get("RADAR_LOCAL")
    if loc:
        names = "\n".join(os.listdir(loc))
    else:
        names = http_get("/radar/%s/" % code)[0].decode("latin-1")
    found = {}
    for ts, prod in re.findall(code + r"_(\d{16})(dBZ|V|ZDR|KDP|RhoHV|dBR|Height)\.hdf", names):
        found.setdefault(ts, set()).add(prod)
    return found


def ts_time(ts):
    return datetime.strptime(ts[:12], "%Y%m%d%H%M").replace(tzinfo=timezone.utc)


# ---------------- citire ODIM_H5 ----------------
def _attrs(g):
    out = {}
    for k, v in g.attrs.items():
        if isinstance(v, bytes):
            v = v.decode("latin-1")
        elif hasattr(v, "item") and np.size(v) == 1:
            v = v.item()
            if isinstance(v, bytes):
                v = v.decode("latin-1")
        out[k] = v
    return out


def _dset(f, name):
    g = f[name]
    w = _attrs(g["where"]) if "where" in g else {}
    wh = _attrs(g["what"]) if "what" in g else {}
    d = g["data1"]
    dw = _attrs(d["what"]) if "what" in d else {}
    raw = d["data"][()]
    gain = float(dw.get("gain", wh.get("gain", 1.0))); off = float(dw.get("offset", wh.get("offset", 0.0)))
    nod, und = dw.get("nodata", wh.get("nodata")), dw.get("undetect", wh.get("undetect"))
    return {"raw": raw, "gain": gain, "off": off, "nod": nod, "und": und, "q": str(dw.get("quantity", "")),
            "el": float(w.get("elangle", 0.0)), "rscale": float(w.get("rscale", 250.0)),
            "rstart": float(w.get("rstart", 0.0)) * 1000.0, "nrays": raw.shape[0], "nbins": raw.shape[1],
            "a1gate": int(w.get("a1gate", 0)), "where": w}


def read_volume(code, ts, prod, names):
    import h5py
    fh = open_src(code, ts, prod)
    try:
        f = h5py.File(fh, "r")
        root = {k: _attrs(f[k]) for k in ("what", "where", "how") if k in f}
        sets = {}
        for nm in names:
            if nm in f:
                sets[nm] = _dset(f, nm)
        f.close()
    finally:
        fh.close()
    return root, sets


def decode(ds):
    """valori fizice; NaN = fără date (nodata), -inf = sub pragul de detecție (undetect)"""
    v = ds["raw"].astype(np.float32) * ds["gain"] + ds["off"]
    if ds["nod"] is not None:
        v[ds["raw"] == ds["nod"]] = np.nan
    if ds["und"] is not None:
        v[ds["raw"] == ds["und"]] = -np.inf
    return v


# ---------------- relief și geometria fasciculului ----------------
_RZ = None


def relief_at(lat, lon):
    """altitudinea (m) din relieful comun ALADIN 2,3 km, biliniar; în afara domeniului (est de 30°E: Marea Neagră
       și câmpia Odesei, sud de 42,5°N) se ia 0 m"""
    global _RZ
    if _RZ is None:
        _RZ = np.load(os.path.join(HERE, "relief_aladin.npy")).astype(np.float64)
    z = _RZ
    fx = (np.asarray(lon) - A_LON0) / A_DLON; fy = (np.asarray(lat) - A_LAT0) / A_DLAT
    out = (fx >= 0) & (fy >= 0) & (fx <= z.shape[1] - 1) & (fy <= z.shape[0] - 1)
    i0 = np.clip(np.floor(fx).astype(int), 0, z.shape[1] - 2); j0 = np.clip(np.floor(fy).astype(int), 0, z.shape[0] - 2)
    wx = np.clip(fx - i0, 0, 1); wy = np.clip(fy - j0, 0, 1)
    v = (z[j0, i0] * (1 - wx) + z[j0, i0 + 1] * wx) * (1 - wy) + (z[j0 + 1, i0] * (1 - wx) + z[j0 + 1, i0 + 1] * wx) * wy
    return np.where(out, np.maximum(v, 0.0), 0.0)


_RELIEF_G = None


def relief_grid():
    global _RELIEF_G
    if _RELIEF_G is None:
        _RELIEF_G = relief_at(GLAT, GLON).astype(np.float32)
    return _RELIEF_G


def az_range(lat0, lon0, lat, lon):
    """azimutul (grade) și distanța pe sol (m) de la radar la puncte (sferă)"""
    p0, l0, p, l = map(np.radians, (lat0, lon0, lat, lon))
    dl = l - l0
    a = np.sin((p - p0) / 2) ** 2 + np.cos(p0) * np.cos(p) * np.sin(dl / 2) ** 2
    s = 2 * RE * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    az = np.degrees(np.arctan2(np.sin(dl) * np.cos(p), np.cos(p0) * np.sin(p) - np.sin(p0) * np.cos(p) * np.cos(dl))) % 360
    return az, s


def dest(lat0, lon0, az_deg, s):
    p0, l0, th, d = math.radians(lat0), math.radians(lon0), np.radians(az_deg), s / RE
    p = np.arcsin(np.sin(p0) * np.cos(d) + np.cos(p0) * np.sin(d) * np.cos(th))
    l = l0 + np.arctan2(np.sin(th) * np.sin(d) * np.cos(p0), np.cos(d) - np.sin(p0) * np.sin(p))
    return np.degrees(p), np.degrees(l)


def slant_from_ground(s, el_deg, h0):
    """distanța oblică r și înălțimea centrului fasciculului (m, deasupra nivelului mării), raza efectivă 4/3 (Doviak & Zrnić)"""
    ae = KE * RE
    el = math.radians(el_deg)
    h = np.zeros_like(s, dtype=np.float64)
    for _ in range(5):
        r = (ae + h) * np.sin(s / ae) / math.cos(el)
        h = np.sqrt(r ** 2 + ae ** 2 + 2 * r * ae * math.sin(el)) - ae
    return r, h + h0


def height_from_slant(r, el_deg, h0):
    ae = KE * RE
    el = math.radians(el_deg)
    h = np.sqrt(r ** 2 + ae ** 2 + 2 * r * ae * math.sin(el)) - ae
    s = ae * np.arcsin(r * math.cos(el) / (ae + h))
    return h + h0, s


def geometry(code, root, tilts):
    """pentru fiecare punct al grilei din raza radarului: raza, poarta pe fiecare elevație, elevația aleasă („hybrid
       scan”: cea mai joasă cu blocare cumulată < 50%), corecția de blocare (dB) și înălțimea fasciculului"""
    w = root.get("where", {}); how = root.get("how", {})
    lat0, lon0, h0 = float(w["lat"]), float(w["lon"]), float(w.get("height", 0.0))
    bw = float(how.get("beamwidth", how.get("beamwH", 1.0)) or 1.0)
    sig = json.dumps([code, round(lat0, 4), round(lon0, 4), round(h0), round(bw, 2),
                      [[round(t["el"], 2), t["nrays"], t["nbins"], t["rscale"], t["rstart"]] for t in tilts], GH, GW, 3])
    key = hashlib.md5(sig.encode()).hexdigest()[:10]
    p = os.path.join(CACHE, "geom_%s_%s.npz" % (code, key))
    if os.path.exists(p):
        with np.load(p) as d:
            return {k: d[k] for k in d.files}
    t0 = tilts[0]
    nr, nb, rs, r0 = t0["nrays"], t0["nbins"], t0["rscale"], t0["rstart"]
    # 1. blocarea fasciculului în coordonate polare (Bech et al. 2003): profilul reliefului pe fiecare rază
    rr = r0 + (np.arange(nb) + 0.5) * rs
    azc = (np.arange(nr) + 0.5) * 360.0 / nr
    hh0, ss0 = height_from_slant(rr, t0["el"], h0)
    la, lo = dest(lat0, lon0, azc[:, None], ss0[None, :])
    terr = relief_at(la, lo)                                        # (nr, nb)
    cbb = []
    for t in tilts:
        rrt = t["rstart"] + (np.arange(t["nbins"]) + 0.5) * t["rscale"]
        ht, _ = height_from_slant(rrt, t["el"], h0)
        a = rrt * math.tan(math.radians(bw) / 2.0)                  # raza fasciculului la -3 dB
        tt = terr[:, :t["nbins"]] if t["nbins"] <= nb else np.pad(terr, ((0, 0), (0, t["nbins"] - nb)), mode="edge")
        y = np.clip(tt - ht[None, :], -a[None, :], a[None, :])
        aa = np.broadcast_to(a[None, :], y.shape)
        pbb = (y * np.sqrt(np.maximum(aa ** 2 - y ** 2, 0)) + aa ** 2 * np.arcsin(y / aa) + math.pi * aa ** 2 / 2) / (math.pi * aa ** 2)
        cbb.append(np.maximum.accumulate(np.clip(pbb, 0, 1), axis=1).astype(np.float32))
    # 2. punctele grilei din raza radarului
    maxs = max(height_from_slant(t["rstart"] + t["nbins"] * t["rscale"], t["el"], h0)[1] for t in tilts)
    az, s = az_range(lat0, lon0, GLAT, GLON)
    pix = np.flatnonzero((s <= maxs).ravel())
    az = az.ravel()[pix]; s = s.ravel()[pix]
    nt = len(tilts)
    rays = np.zeros((nt, pix.size), np.int32)
    bins = np.full((nt, pix.size), -1, np.int32)
    hb = np.full((nt, pix.size), np.nan, np.float32)
    cb = np.ones((nt, pix.size), np.float32)
    for k, t in enumerate(tilts):
        r, h = slant_from_ground(s, t["el"], h0)
        ib = np.floor((r - t["rstart"]) / t["rscale"]).astype(np.int32)
        ok = (ib >= 0) & (ib < t["nbins"])
        bins[k, ok] = ib[ok]
        hb[k] = h
        rk = (np.floor(az / (360.0 / t["nrays"])).astype(np.int32)) % t["nrays"]
        rays[k] = rk
        cb[k, ok] = cbb[k][rk[ok], ib[ok]]
    tilt = np.full(pix.size, -1, np.int8)
    for k in range(nt - 1, -1, -1):
        good = (bins[k] >= 0) & (cb[k] < 0.5)
        tilt[good] = k
    sel = np.clip(tilt, 0, nt - 1)
    cbs = cb[sel, np.arange(pix.size)]
    corr = np.where((tilt >= 0) & (cbs >= 0.1), -10 * np.log10(np.maximum(1 - cbs, 0.5)), 0.0).astype(np.float32)
    g = {"pix": pix.astype(np.int32), "rays": rays, "bins": bins, "tilt": tilt, "corr": corr,
         "hbeam": np.where(tilt >= 0, hb[sel, np.arange(pix.size)], np.nan).astype(np.float32),
         "h_low": hb[0].astype(np.float32), "cbb0": cb[0].astype(np.float32), "s": (s / 1000.0).astype(np.float32),
         "hb_all": hb.astype(np.float32), "cb_all": cb.astype(np.float16),
         "lat0": np.float64(lat0), "lon0": np.float64(lon0), "h0": np.float64(h0)}
    np.savez_compressed(p + ".tmp.npz", **g)
    os.replace(p + ".tmp.npz", p)
    log.info("%s: geometrie nouă — %d puncte în rază; blocare la 0,5°: %.0f%% din puncte peste 50%%, %.0f%% între 10 și 50%%",
             code, pix.size, 100 * np.mean(cb[0] >= 0.5), 100 * np.mean((cb[0] >= 0.1) & (cb[0] < 0.5)))
    return g


# ---------------- procesarea unui volum ----------------
def texture(z):
    """SD(Z) de-a lungul razei pe 9 porți (~2 km), Park et al. 2009"""
    zz = np.where(np.isfinite(z), z, np.nan).astype(np.float64)
    k = 9
    zf = np.nan_to_num(zz, nan=0.0); n = np.isfinite(zz).astype(float)
    pad = ((0, 0), (k // 2 + 1, k // 2))
    c1 = np.cumsum(np.pad(zf, pad), 1); c2 = np.cumsum(np.pad(zf ** 2, pad), 1); cn = np.cumsum(np.pad(n, pad), 1)
    S1 = c1[:, k:] - c1[:, :-k]; S2 = c2[:, k:] - c2[:, :-k]; N = cn[:, k:] - cn[:, :-k]
    sd = np.sqrt(np.maximum(S2 / np.maximum(N, 1) - (S1 / np.maximum(N, 1)) ** 2, 0))
    return np.where(N >= 3, sd, np.nan).astype(np.float32)


def sample_image(ds, where, lat, lon):
    """produs cartografic ODIM (aeqd) → puncte"""
    pj = str(where.get("projdef", ""))
    lon0 = float(re.search(r"lon_0=([-\d.]+)", pj).group(1)); lat0 = float(re.search(r"lat_0=([-\d.]+)", pj).group(1))
    R = 6370997.0

    def fwd(la, lo):
        p0, l0, p, l = map(np.radians, (lat0, lon0, la, lo))
        c = np.arccos(np.clip(np.sin(p0) * np.sin(p) + np.cos(p0) * np.cos(p) * np.cos(l - l0), -1, 1))
        k = np.where(c > 1e-9, c / np.maximum(np.sin(c), 1e-12), 1.0)
        return R * k * np.cos(p) * np.sin(l - l0), R * k * (np.cos(p0) * np.sin(p) - np.sin(p0) * np.cos(p) * np.cos(l - l0))
    xll, yll = fwd(float(where["LL_lat"]), float(where["LL_lon"]))
    xur, yur = fwd(float(where["UR_lat"]), float(where["UR_lon"]))
    v = decode(ds)
    ny, nx = v.shape
    x, y = fwd(lat, lon)
    col = np.floor((x - xll) / ((xur - xll) / nx)).astype(int); row = np.floor((yur - y) / ((yur - yll) / ny)).astype(int)
    ok = (col >= 0) & (row >= 0) & (col < nx) & (row < ny)
    out = np.full(np.shape(lat), np.nan, np.float32)
    out[ok] = v[row[ok], col[ok]]
    return out


# ---------------- profilul vertical al reflectivității (VPR) ----------------
#   Germann & Joss (2002, J. Appl. Meteor. 41, 542–557; MeteoSwiss): profilul „mesobeta” = reflectivitatea medie pe
#   straturi de înălțime într-un cilindru de 70 km în jurul radarului, din toate elevațiile volumului, integrată în
#   timp cu ponderea „pwe” (volumul de precipitații × descreștere exponențială, constanta de timp ~100 min).
#   Corecția: ecoul măsurat de fascicul (profilul ponderat cu forma gaussiană a fasciculului) e adus la nivelul
#   solului (Joss & Lee 1995; Germann & Joss 2002): ΔZ = 10·log10( P(sol) / ∫P·f ).
#   Profilele convective nu se corectează (practica Met Office, Kitchen et al. 1994: Z ≥ 30 dBZ la 1,5 km
#   deasupra izotermei 0 °C ⇒ fără corecție VPR).
VPR_DH = 200.0              # m, grosimea straturilor
VPR_HMAX = 12000.0
VPR_RMIN, VPR_RMAX = 5000.0, 70000.0
VPR_TAU_MIN = 100.0
VPR_NMIN = 500              # porți (ponderate) pe strat ca stratul să fie folosit
VPR_MAXDB = 10.0            # siguranță: corecția limitată la ±10 dB
VPR_ZMAX = 40.0             # dBZ: corecția nu ridică un ecou peste pragul de nucleu convectiv (Steiner et al. 1995);
                            # ecourile măsurate deja peste prag nu se schimbă. verificare_vpr.py, 24.12.2026: maximul fals
                            # 200 → 45 mm/h, eroarea față de 307 perechi radar–pluviometru neschimbată (0,40 mm)
VPR_ZDR = True              # ZDR măsurat în fascicul nu descrie ploaia de la sol: la ecourile corectate se folosește R(Z)
VPR_NB = int(VPR_HMAX / VPR_DH)


def vpr_observe(sz, sr, h0):
    """sume pe straturi de 200 m: Σz (liniar, porțile „sub prag” = 0) și numărul de porți; RhoHV < 0,85 cu ecou
       = ecou nemeteorologic (Park et al. 2009), exclus"""
    SZ = np.zeros(VPR_NB); NN = np.zeros(VPR_NB)
    for nm, dz in sz.items():
        Z = decode(dz)
        rr = dz["rstart"] + (np.arange(Z.shape[1]) + 0.5) * dz["rscale"]
        sel = (rr >= VPR_RMIN) & (rr <= VPR_RMAX)
        if not sel.any():
            continue
        Z = Z[:, sel]; rr = rr[sel]
        hh, _ = height_from_slant(rr, dz["el"], h0)
        ok = ~np.isnan(Z)
        if nm in sr and decode(sr[nm]).shape == decode(dz).shape:
            P = decode(sr[nm])[:, sel]
            with np.errstate(invalid="ignore"):
                ok &= ~(np.isfinite(Z) & (Z >= 5) & np.isfinite(P) & (P < 0.85))
        z = np.where(np.isfinite(Z), 10 ** (np.where(np.isfinite(Z), Z, 0) / 10.0), 0.0)
        kb = np.clip((hh / VPR_DH).astype(int), 0, VPR_NB - 1)
        SZ += np.bincount(np.broadcast_to(kb[None, :], Z.shape)[ok], weights=z[ok], minlength=VPR_NB)
        NN += np.bincount(np.broadcast_to(kb[None, :], Z.shape)[ok], minlength=VPR_NB)
    return SZ, NN


def vpr_update(prev, obs, now):
    """integrarea în timp „pwe” (Germann & Joss 2002): sumele vechi scad cu exp(−Δt/τ), cele noi se adaugă;
       media Σz/N e astfel ponderată cu volumul de precipitații"""
    SZ, NN = obs
    if prev:
        dt = (now - datetime.fromisoformat(prev["t"])).total_seconds() / 60.0
        e = math.exp(-max(dt, 0.0) / VPR_TAU_MIN)
        SZ = SZ + e * np.asarray(prev["sz"]); NN = NN + e * np.asarray(prev["n"])
    return {"t": now.isoformat(), "sz": [round(float(x), 3) for x in SZ], "n": [round(float(x), 1) for x in NN]}


def vpr_profile(st, fl, h0=0.0):
    """profilul mediu (z liniar pe straturi), înălțimea de referință „la sol” și dacă e utilizabil (stratiform)"""
    if not st:
        return None
    SZ = np.asarray(st["sz"]); NN = np.asarray(st["n"])
    ok = NN >= VPR_NMIN
    if ok.sum() < 5:
        return None
    hc = (np.arange(VPR_NB) + 0.5) * VPR_DH
    P = np.where(ok, SZ / np.maximum(NN, 1e-9), np.nan)
    # nivelul de referință: primele două straturi văzute aflate la cel puțin 500 m deasupra radarului — dedesubt,
    # până la 70 km, porțile sunt dominate de ecourile de sol rămase (de ex. turbinele eoliene de lângă Medgidia)
    cand = np.flatnonzero(ok & (hc >= h0 + 500.0))
    if cand.size < 2:
        return None
    k0 = int(cand[0])
    ref = float(np.nanmean(P[k0:k0 + 2]))
    if not ref > 10 ** (5 / 10.0):                       # sub 5 dBZ în medie: prea puține precipitații pentru un profil
        return None
    # extrapolare: sub primul strat văzut profilul e constant (Germann & Joss 2002); deasupra ultimului, fără ecou
    P[:k0] = P[k0]
    last = int(np.flatnonzero(ok)[-1]); P[last + 1:] = 0.0
    P = np.where(np.isfinite(P), P, 0.0)
    if fl is not None and np.isfinite(fl):
        kc = int(min(max((fl + 1500.0) / VPR_DH, 0), VPR_NB - 1))
        if ok[kc] and 10 * math.log10(max(P[kc], 1e-6)) >= 30.0:
            return {"conv": True}
    return {"P": P, "hc": hc, "ref": ref, "href": float(hc[k0 + 1]), "conv": False}


def vpr_correction(prof, hbeam, s_km, bw_deg):
    """ΔZ (dB) pentru fiecare punct: profilul la sol / profilul văzut de fascicul (gaussian, lățimea la −3 dB = bw)"""
    out = np.zeros(hbeam.shape, np.float32)
    if not prof or prof.get("conv"):
        return out
    P, hc = prof["P"], prof["hc"]
    m = np.isfinite(hbeam) & (hbeam > prof["href"])
    if not m.any():
        return out
    sig = np.maximum(s_km[m] * 1000.0 * math.tan(math.radians(bw_deg) / 2.0) / math.sqrt(2 * math.log(2)), VPR_DH / 2)
    res = np.empty(m.sum(), np.float64)
    for a in range(0, m.sum(), 20000):
        hb = hbeam[m][a:a + 20000].astype(np.float64)[:, None]; sg = sig[a:a + 20000][:, None]
        w = np.exp(-0.5 * ((hc[None, :] - hb) / sg) ** 2)
        pb = (w * P[None, :]).sum(1) / np.maximum(w.sum(1), 1e-12)
        res[a:a + 20000] = 10 * np.log10(prof["ref"] / np.maximum(pb, 1e-6))
    out[m] = np.clip(res, -VPR_MAXDB, VPR_MAXDB)
    return out


def melting_layer(code, ts):
    """strat de topire din elevațiile 4–10°, distanțe 5–60 km: porți cu RhoHV 0,90–0,97, ZDR 0,8–2,5 dB și
       Z 20–47 dBZ (criteriile Giangrande et al. 2008); bază / mijloc / vârf = percentilele 20 / 50 / 80 ale
       înălțimilor (m deasupra nivelului mării). None dacă sunt sub 300 de porți.
       Întoarce și observația pentru profilul vertical (toate elevațiile 1–10, distanțe 5–70 km)."""
    names = ["dataset%d" % k for k in range(1, 11)]
    root, sz = read_volume(code, ts, "dBZ", names)
    _, sd = read_volume(code, ts, "ZDR", names[3:])
    _, sr = read_volume(code, ts, "RhoHV", names)
    h0 = float(root["where"].get("height", 0.0))
    vobs = vpr_observe(sz, sr, h0)
    hs = []
    for nm, dz in sz.items():
        if nm not in sd or nm not in sr or not (4.0 <= dz["el"] <= 10.5):
            continue
        Z, D, P = decode(dz), decode(sd[nm]), decode(sr[nm])
        if Z.shape != D.shape or Z.shape != P.shape:
            continue
        rr = dz["rstart"] + (np.arange(Z.shape[1]) + 0.5) * dz["rscale"]
        hh, _ = height_from_slant(rr, dz["el"], h0)
        with np.errstate(invalid="ignore"):
            m = (P >= 0.90) & (P <= 0.97) & (D >= 0.8) & (D <= 2.5) & (Z >= 20) & (Z <= 47)
        m &= ((rr > 5000) & (rr < 60000))[None, :]
        if m.any():
            hs.append(np.broadcast_to(hh[None, :], m.shape)[m])
    a = np.concatenate(hs) if hs else np.zeros(0)
    if a.size < 300:
        return None, vobs
    return [float(np.percentile(a, 20)), float(np.percentile(a, 50)), float(np.percentile(a, 80)), int(a.size)], vobs


def vad(dv, h0):
    """vânt orizontal din viteza Doppler (VAD, Browning & Wexler 1968), porți la 10–30 km"""
    v = decode(dv)
    nr, nb = v.shape
    rs, r0 = dv["rscale"], dv["rstart"]
    i0, i1 = int((10000 - r0) / rs), int((30000 - r0) / rs)
    vr = v[:, i0:i1]
    az = np.radians((np.arange(nr) + 0.5) * 360.0 / nr)
    ok = np.isfinite(vr)
    if ok.sum() < 300:
        return None
    A = np.stack([np.ones(ok.sum()), np.sin(np.broadcast_to(az[:, None], vr.shape)[ok]), np.cos(np.broadcast_to(az[:, None], vr.shape)[ok])], 1)
    c, *_ = np.linalg.lstsq(A, vr[ok], rcond=None)
    el = dv["el"]
    u = c[1] / math.cos(math.radians(el)); w = c[2] / math.cos(math.radians(el))
    hm, _ = height_from_slant(20000.0, el, h0)
    return {"u": float(u), "v": float(w), "h": float(hm), "el": el}


def process_radar(code, ts, want_ml):
    tn = ["dataset%d" % k for k in range(1, NTILT + 1)]
    root, sz = read_volume(code, ts, "dBZ", tn)
    tilts = [sz[n] for n in tn if n in sz]
    if len(tilts) < 1 or "where" not in root or "lat" not in root["where"]:
        raise ValueError("volum incomplet")
    els = [t["el"] for t in tilts]
    if els != sorted(els) or els[0] > 1.0:
        raise ValueError("ordinea elevațiilor neașteptată: %s" % els)
    g = geometry(code, root, tilts)
    pix, tilt = g["pix"], g["tilt"]
    have = tilt >= 0
    ar = np.arange(pix.size)
    k = np.clip(tilt, 0, len(tilts) - 1)

    nt = len(tilts)

    def pick_k(sets, kk):
        """valorile elevației kk în toate punctele (NaN unde elevația nu ajunge)"""
        out = np.full(pix.size, np.nan, np.float32)
        nm = tn[kk]
        if nm not in sets:
            return out
        arr = decode(sets[nm]) if isinstance(sets[nm], dict) else sets[nm]
        if arr.shape != (tilts[kk]["nrays"], tilts[kk]["nbins"]):
            return out
        m = g["bins"][kk] >= 0
        out[m] = arr[g["rays"][kk][m], g["bins"][kk][m]]
        return out

    def pick(sets, sel_k):
        out = np.full(pix.size, np.nan, np.float32)
        for kk in range(nt):
            m = have & (sel_k == kk)
            if m.any():
                out[m] = pick_k(sets, kk)[m]
        return out
    res = {"code": code, "ts": ts, "pix": pix, "h_low": g["h_low"], "cbb0": g["cbb0"], "s": g["s"],
           "lat": float(g["lat0"]), "lon": float(g["lon0"]), "h0": float(g["h0"]), "elev": els[0],
           "wl": root.get("how", {}).get("wavelength")}
    sdz_sets = {nm: texture(np.where(np.isfinite(decode(sz[nm])), decode(sz[nm]), np.nan)) for nm in tn if nm in sz}
    pol = {}
    for p in ("ZDR", "KDP", "RhoHV"):
        try:
            _, pol[p] = read_volume(code, ts, p, tn)
        except Exception as e:
            log.warning("%s %s: %s lipsește (%s)", code, ts[:12], p, e)
            pol[p] = {}
    # „hybrid scan” fără ecouri de sol (ca RADOLAN, DWD): în fiecare punct, cea mai joasă elevație neblocată de relief
    # (blocare < 50%) pe care nu e ecou de sol — nici ecou fix (harta de frecvență a elevației), nici ecou de sol
    # recunoscut în volumul curent (clasificarea polarimetrică); altfel elevația următoare
    hb_all = g["hb_all"] if "hb_all" in g else None
    cb_all = g["cb_all"].astype(np.float32) if "cb_all" in g else None
    sel_k = k.copy()
    clut = []; nfix = 0
    for kk in range(nt):
        Zk = pick_k(sz, kk)
        Dk, Kk, Rk, Sk = pick_k(pol["ZDR"], kk), pick_k(pol["KDP"], kk), pick_k(pol["RhoHV"], kk), pick_k(sdz_sets, kk)
        vk = (g["bins"][kk] >= 0) & ~np.isnan(Zk)
        fx, nfix_k = clutter_update_t(code, kk, pix, vk, Zk)
        if kk == 0:
            nfix = nfix_k
        zz = np.where(np.isfinite(Zk), Zk, np.nan)
        ck, _ = hca(zz, Dk, Kk, Rk, Sk, None, None)
        dyn = (ck == 1) & np.isfinite(zz) & (zz >= 5)
        clut.append((fx & np.isfinite(zz) & (zz >= 5)) | dyn)
    if hb_all is not None and cb_all is not None:
        for kk in range(nt - 1):
            nxt = (g["bins"][kk + 1] >= 0) & (cb_all[kk + 1] < 0.5)
            mv = have & (sel_k == kk) & clut[kk] & nxt
            sel_k[mv] = kk + 1
        ar_ = np.arange(pix.size)
        selc = np.clip(sel_k, 0, nt - 1)
        res["hbeam"] = np.where(have, hb_all[selc, ar_], np.nan).astype(np.float32)
        cbs = cb_all[selc, ar_]
        corr = np.where(have & (cbs >= 0.1), -10 * np.log10(np.maximum(1 - cbs, 0.5)), 0.0).astype(np.float32)
    else:
        res["hbeam"] = g["hbeam"]; corr = g["corr"]
        ar_ = np.arange(pix.size); selc = np.clip(sel_k, 0, nt - 1)
    clut_a = np.array(clut)
    res["fixed"] = have & clut_a[selc, ar_]                 # rămâne ecou de sol și pe elevația aleasă
    res["clut_n"] = nfix
    res["tilt_up"] = int((have & (sel_k > k)).sum())
    Z = pick(sz, sel_k)
    res["Z"] = np.where(np.isfinite(Z), Z + corr, Z)          # corecția de blocare parțială (dB)
    res["SDZ"] = pick(sdz_sets, sel_k)
    for p in ("ZDR", "KDP", "RhoHV"):
        res[p] = pick(pol[p], sel_k)
    try:
        _, sv = read_volume(code, ts, "V", tn + ["dataset4"])
        res["V"] = pick(sv, sel_k)
        res["vad"] = vad(sv["dataset4"], res["h0"]) if "dataset4" in sv else None
    except Exception as e:
        res["V"] = np.full(pix.size, np.nan, np.float32); res["vad"] = None
    res["etop"] = np.full(pix.size, np.nan, np.float32)
    try:
        r2, s2 = read_volume(code, ts, "Height", ["dataset1"])
        if "dataset1" in s2:
            wh = dict(r2.get("where", {}))
            e = sample_image(s2["dataset1"], wh, GLAT.ravel()[pix], GLON.ravel()[pix])
            e = np.where(np.isfinite(e) & (e > 0), e, np.nan)
            if np.nanmax(np.append(e, 0)) > 100:
                e = e / 1000.0
            res["etop"] = e.astype(np.float32)
    except Exception:
        pass
    res["ml"] = None; res["vobs"] = None
    res["bw"] = float(root.get("how", {}).get("beamwidth", root.get("how", {}).get("beamwH", 1.0)) or 1.0)
    if want_ml:
        try:
            res["ml"], res["vobs"] = melting_layer(code, ts)
        except Exception as e:
            log.info("%s: stratul de topire nu poate fi estimat (%s)", code, e)
    for p in ("Z", "ZDR", "KDP", "RhoHV", "SDZ", "V"):
        res[p] = np.where(have, res[p], np.nan).astype(np.float32)
    res["valid"] = have & ~np.isnan(res["Z"])
    try:
        res["wl"] = float(res["wl"])
    except (TypeError, ValueError):
        res["wl"] = None
    return res


# ---------------- clasificarea hidrometeorilor ----------------
# Clasele algoritmului de clasificare a hidrometeorilor (Park et al. 2009, Wea. Forecasting 24, 730–748),
# plus „fără ecou” pe poziția 0. Funcții de apartenență trapezoidale pe Z, ZDR, log KDP, RhoHV și SD(Z);
# textura ΦDP nu este publicată de ANM și lipsește din calcul.
CLASSES = ["fără ecou", "ecouri de sol / propagare anormală", "ecouri biologice (insecte, păsări)", "ninsoare uscată",
           "ninsoare umedă (strat de topire)", "cristale de gheață", "măzăriche (graupel)", "picături mari",
           "ploaie slabă–moderată", "ploaie puternică", "ploaie cu grindină"]
CLS_COL = ["#00000000", "#8a8a8a", "#b89a6a", "#bfe6ff", "#f6b12f", "#e9d8ff", "#c06ad6", "#58c45b", "#2fb35a", "#0b6e2b", "#e2391f"]


def _trap(x, a, b, c, d):
    x = np.asarray(x, dtype=np.float64)
    up = np.clip((x - a) / np.maximum(b - a, 1e-9), 0, 1)
    dn = np.clip((d - x) / np.maximum(d - c, 1e-9), 0, 1)
    return np.where(np.isfinite(x), np.minimum(up, dn), np.nan)


def hca(Z, ZDR, KDP, RHO, SDZ, beam_h, ml):
    """clasificare fuzzy (Park et al. 2009); ml = (bază, mijloc, vârf) strat de topire în m, sau None"""
    f1 = -0.50 + 2.50e-3 * Z + 7.50e-4 * Z ** 2
    f2 = 0.68 - 4.81e-2 * Z + 2.92e-3 * Z ** 2
    f3 = 1.42 + 6.67e-2 * Z + 4.85e-4 * Z ** 2
    g1 = -44.0 + 0.8 * Z
    g2 = -22.0 + 0.5 * Z
    LK = np.where(np.isfinite(KDP), np.where(KDP > 0, 10 * np.log10(np.maximum(KDP, 1e-6)), -30.0), np.nan)   # KDP lipsă = nefolosit
    LK = np.where(Z >= 40, LK, np.nan)     # KDP e prea zgomotos la reflectivități mici: folosit doar peste 40 dBZ (Park et al. 2009)
    # (Z, ZDR, LKDP, RhoHV, SD(Z)) — câte 4 puncte ale trapezului; ponderi după Park et al. (2009)
    P = {
        1: ((15, 20, 70, 80), (-4, -2, 1, 2), (-30, -25, 10, 20), (0.5, 0.6, 0.9, 0.95), (2, 4, 35, 50)),
        2: ((5, 10, 20, 30), (0, 2, 10, 12), (-30, -25, 10, 10), (0.3, 0.5, 0.8, 0.83), (1, 2, 4, 7)),
        3: ((5, 10, 35, 40), (-0.3, 0.0, 0.3, 0.6), (-30, -25, 10, 20), (0.95, 0.98, 1.0, 1.01), (0, 0.5, 3, 6)),
        4: ((25, 30, 50, 60), (0.5, 1.0, 2.0, 3.0), (-30, -25, 10, 20), (0.88, 0.92, 0.95, 0.985), (0, 0.5, 3, 6)),
        5: ((0, 5, 20, 25), (0.1, 0.4, 3.0, 3.3), (-5, 0, 10, 15), (0.95, 0.98, 1.0, 1.01), (0, 0.5, 3, 6)),
        6: ((25, 35, 50, 55), (-0.3, 0.0, f1, f1 + 0.3), (-30, -25, 10, 20), (0.9, 0.97, 1.0, 1.01), (0, 0.5, 3, 6)),
        7: ((20, 25, 45, 50), (f2 - 0.3, f2, f3, f3 + 1.0), (g1 - 1, g1, g2, g2 + 1), (0.92, 0.95, 1.0, 1.01), (0, 0.5, 3, 6)),
        8: ((5, 10, 45, 50), (f1 - 0.3, f1, f2, f2 + 0.5), (g1 - 1, g1, g2, g2 + 1), (0.95, 0.97, 1.0, 1.01), (0, 0.5, 3, 6)),
        9: ((40, 45, 55, 60), (f1 - 0.3, f1, f2, f2 + 0.5), (g1 - 1, g1, g2, g2 + 1), (0.92, 0.95, 1.0, 1.01), (0, 0.5, 3, 6)),
        10: ((45, 50, 75, 80), (-0.3, 0.0, f1, f1 + 0.5), (-10, -4, g1, g1 + 1), (0.75, 0.8, 0.97, 1.0), (0, 0.5, 3, 6)),
    }
    W = {1: (0.2, 0.4, 1.0, 1.0, 0.6), 2: (0.4, 0.6, 1.0, 0.8, 0.8), 3: (1.0, 0.8, 0.6, 1.0, 0.6),
         4: (0.6, 0.8, 0.4, 1.0, 0.6), 5: (1.0, 0.6, 1.0, 0.6, 0.6), 6: (0.8, 1.0, 0.6, 1.0, 0.6),
         7: (0.8, 1.0, 1.0, 0.6, 0.6), 8: (1.0, 0.8, 1.0, 1.0, 0.6), 9: (1.0, 0.8, 1.0, 1.0, 0.6),
         10: (1.0, 0.8, 1.0, 0.8, 0.6)}
    X = (Z, ZDR, LK, RHO, SDZ)
    score = np.full((11,) + Z.shape, -1.0)
    for k, pars in P.items():
        num = np.zeros(Z.shape); den = np.zeros(Z.shape)
        for x, (a, b, c, d), w in zip(X, pars, W[k]):
            m = _trap(x, a, b, c, d)
            ok = np.isfinite(m)
            num += np.where(ok, w * m, 0.0); den += np.where(ok, w, 0.0)
        score[k] = np.where(den > 0, num / np.maximum(den, 1e-9), -1.0)
    # clasele definite de intensitate nu pot fi alese în afara intervalului lor de reflectivitate (apartenență 0 pe Z):
    # ploaie puternică sub 40 dBZ, ploaie cu grindină sub 45 dBZ (agregarea aditivă le-ar putea alege altfel)
    for k in (9, 10):
        a, b_, c_, d_ = P[k][0]
        score[k][~((Z > a) & (Z < d_))] = -1
    # constrângeri după poziția fasciculului față de stratul de topire (Park et al. 2009, sect. 3)
    if ml is not None and beam_h is not None:
        bh = np.nan_to_num(beam_h, nan=0.0)
        below = bh < ml[0]; above = bh > ml[2]
        for k in (3, 4, 5, 6):
            score[k][below] = -1           # sub stratul de topire: fără zăpadă/cristale/măzăriche
        for k in (7, 8, 9):
            score[k][above] = -1           # deasupra lui: fără ploaie
        score[4][~(~below & ~above)] = np.minimum(score[4][~(~below & ~above)], 0.5)   # zăpada umedă e favorizată doar în strat
    c = np.argmax(score, 0).astype(np.uint8)
    c[~(np.isfinite(Z) & (Z >= 5))] = 0
    conf = np.max(score, 0)
    return c, conf



# ---------------- temperatura umedă ----------------
def wet_bulb(t, td):
    """temperatura umedă (°C), Stull (2011) din T și umezeala relativă"""
    es = lambda x: 6.112 * np.exp(17.67 * x / (x + 243.5))
    rh = np.clip(100 * es(td) / es(t), 1, 100)
    return (t * np.arctan(0.151977 * np.sqrt(rh + 8.313659)) + np.arctan(t + rh) - np.arctan(rh - 1.676331)
            + 0.00391838 * rh ** 1.5 * np.arctan(0.023101 * rh) - 4.686035)



# ---------------- intensitate ----------------
def rain_rate(Z, ZDR, KDP, cls, wl_cm):
    """intensitatea (mm/h) în funcție de clasa de hidrometeori — algoritmul NEXRAD de estimare polarimetrică
       (Giangrande & Ryzhkov 2008, J. Appl. Meteor. Climatol. 47, 2445–2462), banda S:
         ploaie, ploaie puternică, picături mari: R(Z,ZDR) = 1.42e-2 Z^0.77 Zdr^-1.67
         ploaie cu grindină: R(KDP) = 44 |KDP|^0.822 doar pentru Z ≥ 45 dBZ (dacă KDP lipsește: R(Z) cu plafon 53 dBZ;
         sub 45 dBZ: relația ploii)
         măzăriche 0.8·R(Z); ninsoare umedă (strat de topire) 0.6·R(Z); ninsoare uscată și cristale 2.8·R(Z),
         cu R(Z) = 1.70e-2 Z^0.714.
       Banda C: aceleași reguli cu relațiile Bringi & Chandrasekar (2001). ZDR în afara intervalului fizic al ploii
       (−0.5…5 dB) → R(Z)."""
    zdb = np.nan_to_num(Z, nan=-30.0)
    zl = 10 ** (zdb / 10.0)
    zdr_db = np.asarray(ZDR, dtype=np.float64)
    zdr_ok = np.isfinite(zdr_db) & (zdr_db >= -0.5) & (zdr_db <= 5.0)
    zdr = 10 ** (np.where(zdr_ok, zdr_db, 0.0) / 10.0)
    kdp = np.asarray(KDP, dtype=np.float64)
    zc = 10 ** (np.minimum(zdb, 53.0) / 10.0)          # plafon de 53 dBZ (practica NEXRAD) pentru grindină
    if wl_cm is not None and wl_cm < 7:     # banda C
        RZ = lambda z: (z / 200.0) ** (1 / 1.6)
        rzd = 6.7e-3 * zl ** 0.927 * zdr ** -3.43
        rk = 24.68 * np.abs(np.nan_to_num(kdp)) ** 0.81
    else:                                   # banda S
        RZ = lambda z: 1.70e-2 * z ** 0.714
        rzd = 1.42e-2 * zl ** 0.770 * zdr ** -1.67
        rk = 44.0 * np.abs(np.nan_to_num(kdp)) ** 0.822
    rz = RZ(zl)
    rain = np.where(zdr_ok, rzd, rz)
    r = np.zeros(zl.shape)
    r = np.where(np.isin(cls, (7, 8, 9)), rain, r)
    # grindină: R(KDP) doar în nuclee reale (Z ≥ 45 dBZ, 0 < KDP ≤ 15 °/km); sub 45 dBZ clasa „grindină” e de obicei
    # zgomot de KDP / fascicul larg la distanță mare (în noiembrie, la munte, R(KDP) dădea 75…136 mm/h) → relația ploii
    hk = np.isfinite(kdp) & (kdp > 0) & (kdp <= 15) & (zdb >= 45)
    r = np.where(cls == 10, np.where(hk, rk, np.where(zdb >= 45, RZ(zc), rain)), r)
    r = np.where(cls == 6, 0.8 * rz, r)
    r = np.where(cls == 4, 0.6 * rz, r)
    # ninsoare uscată / cristale: 2.8·R(Z) (NEXRAD) doar până la 35 dBZ — zăpada uscată nu dă reflectivități mai mari;
    # peste 35 dBZ e stratul de topire (bright band), unde se aplică relația zăpezii umede (0.6·R(Z))
    r = np.where(np.isin(cls, (3, 5)), np.where(zdb <= 35, 2.8 * rz, 0.6 * rz), r)
    r = np.where(np.isfinite(Z), np.clip(r, 0, 200), 0.0)
    return r.astype(np.float32)


# ---------------- deplasare ----------------
def motion(prev, cur, dt_min):
    a = np.nan_to_num(prev, nan=0.0); b = np.nan_to_num(cur, nan=0.0)
    a = np.where(a > 15, a - 15, 0); b = np.where(b > 15, b - 15, 0)
    if (a > 0).mean() < 0.01 or (b > 0).mean() < 0.01:
        return None
    F = np.fft.rfft2(a) * np.conj(np.fft.rfft2(b))
    cc = np.fft.irfft2(F, s=a.shape)
    k = int(np.argmax(cc)); dy, dx = np.unravel_index(k, cc.shape)
    if dy > a.shape[0] // 2: dy -= a.shape[0]
    if dx > a.shape[1] // 2: dx -= a.shape[1]
    dy, dx = -dy, -dx                      # deplasarea ecourilor de la prev la cur (pixeli = km)
    if abs(dx) > 40 or abs(dy) > 40:
        return None
    vx, vy = dx / (dt_min / 60.0), -dy / (dt_min / 60.0)     # km/h, est / nord
    spd = math.hypot(vx, vy)
    to = (math.degrees(math.atan2(vx, vy)) + 360) % 360
    return {"vx": vx, "vy": vy, "kmh": spd, "spre": to}


def bearing_txt(deg):
    names = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSV", "SV", "VSV", "V", "VNV", "NV", "NNV"]
    return names[int((deg % 360) / 22.5 + 0.5) % 16]



# ---------------- palete ----------------
PAL = {
    "dbz": ([5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65],
            ["#9ad6f2", "#5bb4e6", "#2f86d0", "#29a85c", "#57c84d", "#a7dc42", "#f2e33a", "#f6b12f", "#f07b26", "#e2391f", "#b5162a", "#ce38c4", "#ffffff"]),
    "rate": ([0.1, 0.5, 1, 2, 4, 7, 10, 20, 30, 50, 80],
             ["#c6e9ff", "#8fd0ff", "#4fa8f0", "#2a75d0", "#2fb35a", "#9bd543", "#f2e33a", "#f6a12f", "#e8452b", "#b8163c", "#d23fd0"]),
    "vrad": ([-30, -20, -14, -9, -5, -2, -0.5, 0.5, 2, 5, 9, 14, 20, 30],
             ["#0b3d91", "#1a5fc7", "#2f86e6", "#62aef2", "#9dd1f7", "#cfe9fb", "#e0e0e0", "#fbd3c9", "#f7a68f", "#f07a5d", "#e2492f", "#c21f1f", "#8f0d0d", "#5c0505"]),
    "zdr": ([-2, -0.5, 0, 0.3, 0.6, 1, 1.5, 2, 3, 4, 6],
            ["#3d3d9c", "#5a7fd6", "#7fb6e6", "#a9e0d2", "#7fd18b", "#c8e65a", "#f2e33a", "#f6b12f", "#ec6b26", "#d0302a", "#a3197a"]),
    "kdp": ([-1, -0.25, 0.1, 0.3, 0.6, 1, 1.5, 2.5, 4],
            ["#6b6bb5", "#a6a6d6", "#d8f0e0", "#9be08e", "#58c45b", "#f2e33a", "#f69a2f", "#e2391f", "#a3197a"]),
    "rho": ([0.70, 0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995],
            ["#3d1f6b", "#6c3fa8", "#3d6fd6", "#3fb3d6", "#5fd18b", "#b8e05a", "#f2e33a", "#f6a12f", "#e8452b", "#b5162a"]),
    "etop": ([0.5, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12],
             ["#cfe9fb", "#9dd1f7", "#62aef2", "#2fb35a", "#9bd543", "#f2e33a", "#f6b12f", "#ec6b26", "#d0302a", "#a3197a", "#ffffff"]),
    "acc": ([0.1, 0.5, 1, 2, 5, 10, 15, 20, 30, 50, 75, 100],
            ["#c6e9ff", "#8fd0ff", "#4fa8f0", "#2a75d0", "#2fb35a", "#9bd543", "#f2e33a", "#f6a12f", "#e8452b", "#b8163c", "#d23fd0", "#7a1fa2"]),
    "beam": ([0, 500, 1000, 1500, 2000, 2500, 3000, 4000],
             ["#1d7a3b", "#57b05a", "#a7d06a", "#e8e26a", "#f2b84a", "#e8803a", "#d0482a", "#9c1d2a"]),
}




# ---------------- hartă statică de ecouri fixe ----------------
# Ecourile fixe (sol, clădiri, turbine eoliene, propagare anormală persistentă) se recunosc după frecvența de apariție:
# un punct cu ecou în peste jumătate din volume și mult mai des decât împrejurimile (~30 km) este ecou nemeteorologic —
# principiul hărților de ecouri fixe din lanțurile operaționale OPERA/BALTRAD (Ośrodka et al. 2014, Atmos. Meas. Tech.).
# Precipitația, chiar persistentă, apare pe arii largi, deci nu depășește mult frecvența din jur. Turbinele eoliene
# trec de filtrele polarimetrice și Doppler (pale în mișcare), de aceea e nevoie de harta statică (Isom et al. 2009).
CLUT_ALPHA_MIN = 1.0 / 576          # memorie ~2 zile la 5 minute
CLUT_MIN_N = 12                     # o oră de volume înainte de a fi aplicată


def clutter_update_t(code, kk, pix, valid, Z):
    """harta de frecvență a ecourilor fixe pe elevația kk (Z ≥ 20 dBZ în cel puțin jumătate din volume, mult peste
       vecinătate); elevația 0 continuă harta anterioară. Întoarce (ecou fix, numărul de volume)"""
    p = os.path.join(CACHE, "clutter_%s.npz" % code if kk == 0 else "clutter_%s_e%d.npz" % (code, kk))
    ind = np.where(valid, (np.nan_to_num(Z, nan=-99.0, neginf=-99.0) >= 20).astype(np.float32), np.nan)
    f, n = None, 0
    try:
        with np.load(p) as d:
            if d["f"].shape == pix.shape:
                f, n = d["f"].astype(np.float32), int(d["n"])
    except Exception:
        pass
    mig = p[:-4] + "_grila.npz"                 # harta mutată de pe grila veche (migreaza_grila)
    if f is not None and os.path.exists(mig):
        # aceeași hartă: radarul era acoperit complet și de grila veche, iar o translație păstrează ordinea punctelor
        try:
            os.remove(mig)
        except OSError:
            pass
    if f is None and os.path.exists(mig):
        try:
            with np.load(mig) as d:
                f, n = np.nan_to_num(d["full"].ravel()[pix]).astype(np.float32), int(d["n"])
            log.info("%s: harta de ecouri fixe (elevația %d) continuată de pe grila veche (%d volume)", code, kk, n)
        except Exception as e:
            log.info("%s: harta de ecouri fixe mutată nu poate fi citită (%s)", code, e)
        try:
            os.remove(mig)
        except OSError:
            pass
    old = os.path.join(CACHE, "ecouri_fixe_%s.npz" % code)
    if f is None and kk == 0 and os.path.exists(old):
        # pornire din harta versiunii anterioare (grilă de 1 km ±172 km în jurul Galațiului, aceeași proiecție)
        try:
            with np.load(old) as d:
                fo, no = d["f"].astype(np.float32), int(d["n"])
            if fo.shape == (345, 345):
                full = np.full((GH, GW), np.nan, np.float32)
                full[YN - 172:YN - 172 + 345, -172 - XW:-172 - XW + 345] = fo
                fv = full.ravel()[pix]
                f, n = np.nan_to_num(fv).astype(np.float32), no
                log.info("%s: harta de ecouri fixe pornită din versiunea anterioară (%d cadre)", code, no)
        except Exception as e:
            log.info("%s: harta veche de ecouri fixe nu poate fi folosită (%s)", code, e)
    if f is None:
        f = np.where(np.isfinite(ind), ind, 0).astype(np.float32)
    n += 1
    a = max(1.0 / n, CLUT_ALPHA_MIN)
    f = np.where(np.isfinite(ind), (1 - a) * f + a * np.nan_to_num(ind), f).astype(np.float32)
    try:
        np.savez(p + ".tmp.npz", f=f, n=n)
        os.replace(p + ".tmp.npz", p)
    except OSError as e:
        log.warning("%s: harta de ecouri fixe nu poate fi salvată (%s)", code, e)
    if n < CLUT_MIN_N:
        return np.zeros(pix.shape, bool), n
    full = np.zeros(GH * GW, np.float32); full[pix] = f
    full = full.reshape(GH, GW)
    from numpy.lib.stride_tricks import sliding_window_view as swv
    k = 3
    H, W = GH - GH % k, GW - GW % k
    fc = full[:H, :W].reshape(H // k, k, W // k, k).mean((1, 3))
    q = 5
    med = np.median(swv(np.pad(fc, q, mode="edge"), (2 * q + 1, 2 * q + 1)), axis=(-1, -2))
    med = np.repeat(np.repeat(med, k, 0), k, 1)
    med = np.pad(med, ((0, GH - med.shape[0]), (0, GW - med.shape[1])), mode="edge").ravel()[pix]
    return (f > 0.5) & (f - med > 0.3), n


# ---------------- temperatura la sol din stații ----------------
_MET = {}


def met_points(lat, lon, h):
    """T, Td și temperatura umedă la sol în puncte: stațiile ANM aduse la nivelul mării (T −6,5 °C/km, Td −2 °C/km),
       interpolate IDW (8 vecini, ≤ 150 km) și readuse la altitudinea reliefului; None dacă nu sunt date"""
    if "st" not in _MET:
        _MET["st"] = None
        try:
            store = json.load(open(os.path.join(HERE, "arhiva_orara.json"), encoding="utf-8"))
            st = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
            keys = sorted({k for v in store.values() for k in v})
            for key in keys[::-1][:3]:
                pts = [(s[2], s[3], s[4], store[s[0]][key]) for s in st if s[0] in store and key in store[s[0]]]
                pts = [(lo, la, z, float(r[2]), float(r[5])) for lo, la, z, r in pts if len(r) > 5 and r[2] is not None and r[5] is not None]
                if len(pts) >= 15:
                    a = np.array(pts, float)
                    _MET["st"] = (a[:, 0], a[:, 1], a[:, 3] + 0.0065 * a[:, 2], a[:, 4] + 0.0020 * a[:, 2], key, len(pts))
                    break
        except Exception as e:
            log.info("temperatura la stații nu e disponibilă (%s)", e)
    if _MET["st"] is None or len(lat) == 0:
        return None
    lo, la, tsl, dsl, key, n = _MET["st"]
    T = np.full(len(lat), np.nan); D = np.full(len(lat), np.nan)
    for a in range(0, len(lat), 50000):
        d = np.hypot((lon[a:a + 50000, None] - lo[None, :]) * KX, (lat[a:a + 50000, None] - la[None, :]) * KY)
        k = min(8, len(lo))
        idx = np.argpartition(d, k - 1, axis=1)[:, :k]
        dd = np.take_along_axis(d, idx, 1); w = 1.0 / np.maximum(dd, 2.0) ** 2
        t = (w * tsl[idx]).sum(1) / w.sum(1); td = (w * dsl[idx]).sum(1) / w.sum(1)
        far = dd.min(1) > 150
        t[far] = np.nan; td[far] = np.nan
        T[a:a + 50000] = t; D[a:a + 50000] = td
    T = T - 0.0065 * h; D = np.minimum(D - 0.0020 * h, T)
    # aceeași temperatură ca pe hartă: analiza de acum (model + stații, ca INCA) din rularea anterioară, dacă e
    # pentru aceeași oră a stațiilor; din stații rămâne doar deficitul punctului de rouă (pentru temperatura umedă)
    try:
        A = np.load(os.path.join(CACHE, "analiza_t.npz"))
        ak = datetime.strptime(str(A["key"]), "%Y-%m-%dT%H"); mk = datetime.strptime(key, "%Y-%m-%dT%H")
        if abs((mk - ak).total_seconds()) <= 3600 and A["t"].shape == (PH, PW):   # (fereastra paginii neschimbată)      # aceeași analiză ca temperatura afișată pe hartă
            ry = (lat - GLAT[0, 0]) / (GLAT[1, 0] - GLAT[0, 0]) - PSL[0].start
            rx = (lon - GLON[0, 0]) / (GLON[0, 1] - GLON[0, 0]) - PSL[1].start
            Ta = bilinear(A["t"].astype(np.float64), ry, rx)
            ok = np.isfinite(Ta)
            dep = np.where(np.isfinite(T) & np.isfinite(D), np.maximum(T - D, 0.0), np.nan)
            T = np.where(ok, Ta, T)
            D = np.where(ok & np.isfinite(dep), Ta - dep, np.where(ok, np.nan, D))
    except Exception:
        pass
    return {"T": T, "Td": D, "Tw": wet_bulb(T, D), "key": key, "n": n}


SFC = ["–", "ploaie", "lapoviță (ploaie cu ninsoare)", "ninsoare", "ploaie care îngheață (polei)", "grindină / măzăriche"]
SFC_COL = ["#00000000", "#2fb35a", "#f6b12f", "#7fd0ff", "#ff4fa3", "#e2391f"]


GRAUPEL_SFC_DBZ = 35.0       # măzăriche la sol doar în nuclee convective (ecouri ≥ 35 dBZ) …
GRAUPEL_SFC_AGL = 2000.0     # … văzute de un fascicul la cel mult 2 km deasupra reliefului


def ground_class(cls, Z, hbeam, hz):
    """clasa radar folosită pentru tipul la sol: „măzăriche” (graupel) e păstrată doar unde e o semnătură convectivă
       apropiată de sol (Z ≥ 35 dBZ, fascicul ≤ 2 km deasupra reliefului). Altfel — de obicei în precipitațiile
       stratiforme de iarnă, unde fulgii mari, aglomerați sau ușor brumați sunt clasificați „măzăriche” în fascicul
       (Park et al. 2009; Bechini & Chandrasekar 2015) — clasa devine „ninsoare uscată”, iar tipul la sol rezultă din
       temperatura umedă / stratul de topire, ca pentru orice altă precipitație."""
    cls = np.asarray(cls).copy()
    agl = np.asarray(hbeam, np.float64) - np.asarray(hz, np.float64)
    keep = (np.nan_to_num(Z, nan=-99.0) >= GRAUPEL_SFC_DBZ) & (np.nan_to_num(agl, nan=1e9) <= GRAUPEL_SFC_AGL)
    cls[(cls == 6) & ~keep] = 3
    return cls


def surface_type(cls, h, mlb, met):
    """tipul precipitației la sol pe relieful real (vectori de puncte cu precipitații):
       - cu strat de topire detectat (baza mlb, m): ninsoare unde relieful e peste bază, lapoviță în cei 300 m de sub
         bază, ploaie dedesubt; T ≤ 0 °C la sol sub un strat cald → ploaie care îngheață; Tw ≤ 0 °C → ninsoare;
       - fără strat de topire: după temperatura umedă la sol (ninsoare ≤ 1 °C, lapoviță 1–2 °C, ploaie > 2 °C;
         Matsuo et al. 1981; Ding et al. 2014);
       - fără nicio informație de temperatură: după clasa radar (zăpadă în fascicul → ninsoare);
       - grindina/măzărichea după clasa radar (cls deja „la sol”: vezi ground_class).
       Clasificarea polarimetrică (HCA) descrie hidrometeorii din fascicul, nu de la sol; tipul la sol se stabilește
       termodinamic, iar clasa radar se folosește doar unde e reprezentativă pentru sol (Schuur et al. 2012,
       J. Appl. Meteor. Climatol. 51, 763–779)."""
    t = np.ones(cls.shape, np.uint8)
    has_ml = np.isfinite(mlb)
    t[has_ml & (h >= mlb - 300)] = 2
    t[has_ml & (h >= mlb)] = 3
    if met is not None:
        T, Tw = met["T"], met["Tw"]
        okm = np.isfinite(Tw)
        t[has_ml & okm & (T <= 0.0) & (h < mlb - 500)] = 4
        t[has_ml & okm & (Tw <= 0.0) & (h >= mlb - 500)] = 3
        nm = ~has_ml & okm
        t[nm & (Tw <= 2.0)] = 2
        t[nm & (Tw <= 1.0)] = 3
        none = ~has_ml & ~okm
    else:
        none = ~has_ml
    t[none & np.isin(cls, (3, 4, 5))] = 3
    t[np.isin(cls, (6, 10))] = 5
    return t


# ---------------- evaporarea ploii sub fascicul (virga) — variantă testată în paralel ----------------
#   Picăturile văzute de radar la înălțimea fasciculului pot să se evapore în aerul nesaturat de dedesubt (26.11,
#   Galați: radarul 4,1 mm în 12–16 UTC, pluviometrul 0,1 mm). Model cu clase de picături (Li & Srivastava 2001,
#   J. Atmos. Sci. 58; efectul asupra Z și ZDR: Kumjian & Ryzhkov 2010, J. Appl. Meteor. Climatol. 49):
#   distribuția Marshall–Palmer la fascicul, viteza de cădere Atlas et al. (1973), creșterea/scăderea prin difuzie
#   r·dr/dt = f_v·(S − 1)/(F_k + F_d) cu ventilația Pruppacher & Klett (1997); fluxul fiecărei clase se conservă în
#   număr, deci intensitatea la sol = Σ N(D0)·v(D0)·D_sol³. Profilul: T la sol (stațiile ANM) cu −6,5 °C/km în sus,
#   umezeala relativă de la valoarea de la sol la saturație la fascicul (aerul în care cade ploaia e saturat).
#   Rulează în paralel: cumulul orar evaporat (qpe/k1e_*) se compară zilnic cu pluviometrele și cel nou se folosește
#   pe pagină doar dacă eroarea lui verificată e mai mică (verif_evap.json).
EV_R = np.exp(np.linspace(np.log(0.1), np.log(50.0), 14))
EV_DH = np.arange(0.0, 4001.0, 250.0)
EV_T = np.arange(-4.0, 30.1, 4.0)
EV_RH = np.array([20.0, 35.0, 50.0, 60.0, 70.0, 80.0, 90.0, 95.0, 100.0])
_EVT = None


def evap_table():
    """tabelul f = R_sol / R_fascicul pe (R, Δh, T_sol, RH_sol); calculat o dată și păstrat în radar_cache"""
    global _EVT
    if _EVT is not None:
        return _EVT
    p = os.path.join(CACHE, "evaporare_v1.npy")
    if os.path.exists(p):
        _EVT = np.load(p)
        return _EVT
    D0 = np.linspace(0.1, 6.0, 60); dD = D0[1] - D0[0]                       # mm
    vt = lambda D: np.maximum(9.65 - 10.3 * np.exp(-0.6 * D), 0.05)          # m/s (Atlas et al. 1973)
    L, Rv, rw, K, Dv, nu = 2.5e6, 461.5, 1000.0, 0.024, 2.2e-5, 1.5e-5
    out = np.ones((EV_R.size, EV_DH.size, EV_T.size, EV_RH.size), np.float32)
    dz = 50.0
    for iR, R in enumerate(EV_R):
        lam = 4.1 * R ** -0.21
        N = 8000.0 * np.exp(-lam * D0)                                         # m⁻³ mm⁻¹
        flux0 = N * vt(D0)                                                      # flux de picături pe clasă (se conservă)
        Rtop = 6e-4 * math.pi * float((flux0 * D0 ** 3).sum() * dD)
        for iT, Tg in enumerate(EV_T):
            for iH, RHg in enumerate(EV_RH):
                for iz, dh in enumerate(EV_DH):
                    if dh <= 0 or RHg >= 100:
                        continue
                    D = D0.copy()
                    nz = int(dh / dz)
                    for k in range(nz):                                         # de la fascicul în jos
                        z = dh - (k + 0.5) * dz
                        T = Tg - 0.0065 * z + 273.15
                        RH = RHg + (100.0 - RHg) * z / dh
                        es = 611.2 * math.exp(17.67 * (T - 273.15) / (T - 29.65))
                        Fk = (L / (Rv * T) - 1.0) * L * rw / (K * T); Fd = rw * Rv * T / (Dv * es)
                        alive = D > 0.01
                        v = vt(D)
                        Re = v * D * 1e-3 / nu
                        fv = 0.78 + 0.308 * 0.89 * np.sqrt(Re)
                        r = D * 5e-4                                            # m
                        dt = dz / v
                        r2 = r ** 2 + 2.0 * fv * (RH / 100.0 - 1.0) / (Fk + Fd) * dt
                        D = np.where(alive, np.sqrt(np.maximum(r2, 0.0)) * 2e3, 0.0)
                    out[iR, iz, iT, iH] = 6e-4 * math.pi * float((flux0 * D ** 3).sum() * dD) / Rtop
    np.save(p, out)
    _EVT = out
    return out


def evap_factor(R, dh, T, RH):
    """factorul de evaporare (0…1) prin căutare în tabel (cel mai apropiat nod pe T, RH; liniar în Δh)"""
    tab = evap_table()
    iR = np.clip(np.searchsorted(EV_R, np.maximum(R, EV_R[0])), 0, EV_R.size - 1)
    iT = np.clip(np.round((T - EV_T[0]) / (EV_T[1] - EV_T[0])).astype(int), 0, EV_T.size - 1)
    iH = np.clip(np.searchsorted(EV_RH, np.clip(RH, EV_RH[0], 100.0)), 0, EV_RH.size - 1)
    x = np.clip(dh / (EV_DH[1] - EV_DH[0]), 0, EV_DH.size - 1.001)
    i0 = np.floor(x).astype(int); w = x - i0
    f = (1 - w) * tab[iR, i0, iT, iH] + w * tab[iR, i0 + 1, iT, iH]
    return np.clip(f, 0.0, 1.0)


def k1_path(k):
    """cumulul orar de 1 km folosit pe pagină: cu evaporare sub fascicul dacă verificarea a ales-o (și există)"""
    if evap_use():
        p = os.path.join(QPE, "k1e_%s.npz" % k)
        if os.path.exists(p):
            return p
    return os.path.join(QPE, "k1_%s.npz" % k)


def evap_use():
    """True dacă verificarea cu pluviometrele a arătat că varianta cu evaporare e mai bună (vezi evap_verify)"""
    try:
        return bool(json.load(open(os.path.join(CACHE, "verif_evap.json"), encoding="utf-8")).get("use"))
    except Exception:
        return False


def evap_verify(now):
    """compară orele încheiate (ultimele 26 h) radar fără / cu evaporare față de pluviometrele ANM; cumulează în
       verif_evap.json; varianta cu evaporare se folosește dacă, după ≥ 150 de perechi cu precipitații, are eroarea
       medie absolută cu cel puțin 3% mai mică"""
    p = os.path.join(CACHE, "verif_evap.json")
    try:
        V = json.load(open(p, encoding="utf-8"))
    except Exception:
        V = {"h": {}, "use": False}
    try:
        store = json.load(open(os.path.join(HERE, "arhiva_orara.json"), encoding="utf-8"))
        st = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
    except Exception:
        return V
    lon = np.array([x[2] for x in st], float); lat = np.array([x[3] for x in st], float)
    rr = np.array([int(np.argmin(np.abs(GLAT[:, 0] - la))) for la in lat]); cc = np.array([int(np.argmin(np.abs(GLON[0, :] - lo))) for lo in lon])
    ins = in_zone(lat, lon)
    new = 0
    for nm in sorted(os.listdir(QPE)):
        m = re.match(r"k1e_(\d{10})\.npz$", nm)
        if not m or m.group(1) in V["h"]:
            continue
        k = m.group(1)
        k2 = "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:10])
        G = np.array([(store.get(x[0], {}).get(k2) or [None] * 6)[4] if len(store.get(x[0], {}).get(k2) or []) > 4 else None for x in st], dtype=float)
        if (np.isfinite(G) & ins).sum() < 12 or not os.path.exists(os.path.join(QPE, "k1_%s.npz" % k)):
            continue                                   # pluviometrele orei n-au venit încă
        with np.load(os.path.join(QPE, "k1_%s.npz" % k)) as d:
            A = d["mm"][rr, cc].astype(np.float64)
        with np.load(os.path.join(QPE, nm)) as d:
            B = d["mm"][rr, cc].astype(np.float64)
        ok = ins & np.isfinite(G) & np.isfinite(A) & np.isfinite(B) & ((G > 0.1) | (A > 0.1) | (B > 0.1))
        V["h"][k] = [float(np.abs(A[ok] - G[ok]).sum()), float(np.abs(B[ok] - G[ok]).sum()), int(ok.sum()),
                     float(A[ok].sum()), float(B[ok].sum()), float(G[ok].sum())]
        new += 1
    if new:
        lim = (now - timedelta(days=30)).strftime("%Y%m%d%H")
        V["h"] = {k: v for k, v in V["h"].items() if k >= lim}
        tot = np.sum([v for v in V["h"].values()], axis=0) if V["h"] else np.zeros(6)
        n = int(tot[2])
        if n:
            ea, eb = tot[0] / n, tot[1] / n
            V["use"] = bool(n >= 150 and eb < 0.97 * ea)
            log.info("evaporarea sub fascicul (test în paralel, %d perechi oră–pluviometru cu precipitații, %d ore): eroare medie "
                     "radar %.3f mm/h, cu evaporare %.3f mm/h; sume radar %.1f / cu evaporare %.1f / pluviometre %.1f mm → %s",
                     n, len(V["h"]), ea, eb, tot[3], tot[4], tot[5],
                     "se folosește varianta cu evaporare" if V["use"] else ("rămâne radarul fără evaporare" if n >= 150 else "încă se strâng cazuri (≥ 150)"))
        json.dump(V, open(p, "w", encoding="utf-8"))
    return V


# ---------------- cumul orar ----------------
def hour_end(ts):
    t = ts_time(ts)
    return t.replace(minute=0) + timedelta(hours=1)


class Hours:
    """sume pe ore (încheiate la HH:00) pe grila de 1 km: S = Σ R·5/60 (mm), N = numărul de volume valide"""

    def __init__(self):
        self.h = {}

    def get(self, he):
        k = he.strftime("%Y%m%d%H")
        if k not in self.h:
            p = os.path.join(QPE, "h1_%s.npz" % k)
            S = np.zeros(GH * GW, np.float32); N = np.zeros(GH * GW, np.uint8); done = []
            Se = np.zeros(GH * GW, np.float32)
            if os.path.exists(p):
                try:
                    with np.load(p) as d:
                        S, N, done = d["S"].astype(np.float32), d["N"].astype(np.uint8), list(d["done"])
                        Se = d["Se"].astype(np.float32) if "Se" in d.files else None    # oră începută înainte de test
                except Exception as e:
                    log.warning("cumulul orei %s nu poate fi citit (%s); îl refac", k, e)
            self.h[k] = {"S": S, "N": N, "Se": Se, "done": [str(x) for x in done], "dirty": False}
        return self.h[k]

    def add(self, ts, rate, qvalid, rate_ev=None):
        e = self.get(hour_end(ts))
        if ts[:12] in e["done"]:
            return
        e["S"] += np.where(qvalid, rate * (5.0 / 60.0), 0.0).astype(np.float32)
        if e["Se"] is not None:
            if rate_ev is None:
                e["Se"] = None
            else:
                e["Se"] += np.where(qvalid, rate_ev * (5.0 / 60.0), 0.0).astype(np.float32)
        e["N"] += qvalid.astype(np.uint8)
        e["done"].append(ts[:12]); e["dirty"] = True

    def save(self):
        for k, e in self.h.items():
            if e["dirty"]:
                p = os.path.join(QPE, "h1_%s.npz" % k)
                extra = {"Se": e["Se"]} if e["Se"] is not None else {}
                np.savez_compressed(p + ".tmp.npz", S=e["S"], N=e["N"], done=np.array(e["done"]), **extra)
                os.replace(p + ".tmp.npz", p)
                e["dirty"] = False


_AIDX = None


def to_aladin(mm):
    """media punctelor de 1 km din fiecare celulă a grilei ALADIN (2,35 × 2,33 km); NaN unde sub jumătate sunt valide"""
    global _AIDX
    if _AIDX is None:
        ci = np.round((GLON.ravel() - A_LON0) / A_DLON).astype(np.int64)
        cj = np.round((GLAT.ravel() - A_LAT0) / A_DLAT).astype(np.int64)
        ok = (ci >= 0) & (ci < A_W) & (cj >= 0) & (cj < A_H)
        cell = np.where(ok, cj * A_W + ci, -1)
        tot = np.bincount(cell[ok], minlength=A_W * A_H)
        _AIDX = (cell, ok, tot)
    cell, ok, tot = _AIDX
    v = mm.ravel()
    good = ok & np.isfinite(v)
    s = np.bincount(cell[good], weights=v[good], minlength=A_W * A_H)
    n = np.bincount(cell[good], minlength=A_W * A_H)
    out = np.where((n >= 1) & (n * 2 >= tot), s / np.maximum(n, 1), np.nan)
    return out.reshape(A_H, A_W).astype(np.float32)


def finalize_hours(hours, avail_minutes, now, sdone):
    """închide orele complete: mm = S·12/N unde N ≥ 10 (≥ 83% din volume), altfel necunoscut"""
    done_any = []
    for nm in sorted(os.listdir(QPE)):
        m = re.match(r"h1_(\d{10})\.npz$", nm)
        if not m:
            continue
        he = datetime.strptime(m.group(1), "%Y%m%d%H").replace(tzinfo=timezone.utc)
        if now < he + timedelta(minutes=20):
            continue
        e = hours.get(he)
        slots = [(he - timedelta(minutes=60 - 5 * i)).strftime("%Y%m%d%H%M") for i in range(12)]
        pending = [s for s in slots if s not in e["done"] and s not in sdone and s in avail_minutes]
        if pending and now < he + timedelta(hours=LOOKBACK_H):
            continue
        N = e["N"].astype(np.float32)
        mm = np.where(N >= 10, e["S"] * 12.0 / np.maximum(N, 1), np.nan).reshape(GH, GW).astype(np.float32)
        k = m.group(1)
        np.savez_compressed(os.path.join(QPE, "k1_%s.npz" % k), mm=mm.astype(np.float16) if False else mm,
                            nvol=np.array(len(e["done"])))
        if e.get("Se") is not None:                      # varianta cu evaporare sub fascicul (test în paralel)
            mme = np.where(N >= 10, e["Se"] * 12.0 / np.maximum(N, 1), np.nan).reshape(GH, GW).astype(np.float32)
            np.savez_compressed(os.path.join(QPE, "k1e_%s.npz" % k), mm=mme, nvol=np.array(len(e["done"])))
        ro = to_aladin(mm)
        np.savez_compressed(os.path.join(QPE, "ro_%s.npz" % k), mm=ro, nvol=np.array(len(e["done"])),
                            lon0=A_LON0, lat0=A_LAT0, dlon=A_DLON, dlat=A_DLAT)
        os.remove(os.path.join(QPE, nm))
        hours.h.pop(k, None)
        done_any.append(k)
        try:
            write_conv_obs(he)
        except Exception as exc:
            log.info("furtunile observate în ora %s nu au putut fi scrise (%s)", k, exc)
        log.info("ora %s UTC închisă: %d volume compozit; valid pe %.0f%% din România; maxim %.1f mm/h",
                 k, len(e["done"]), 100 * np.mean(np.isfinite(ro)), float(np.nanmax(np.append(ro.ravel(), 0))))
    # păstrare: 1 km 26 de ore (cumulul de 24 h al paginii), grila ALADIN cel mult 48 de ore — obs_harti.py le șterge
    # mai devreme, imediat după îmbinarea zilei cu pluviometrele (rămâne doar rezultatul)
    lim1 = (now - timedelta(hours=26)).strftime("%Y%m%d%H"); lim2 = (now - timedelta(hours=48)).strftime("%Y%m%d%H")
    for nm in os.listdir(QPE):
        m = re.match(r"(k1e|k1|ro|h1)_(\d{10})\.npz$", nm)
        if m and ((m.group(1) in ("k1", "k1e") and m.group(2) < lim1) or (m.group(1) == "ro" and m.group(2) < lim2)
                  or (m.group(1) == "h1" and m.group(2) < lim2)):
            os.remove(os.path.join(QPE, nm))
    return done_any


RES = os.path.join(HERE, "rezultate_precipitatii")
ACC_ADJ = {}                     # câte ore din ultimul cumul au fost corectate cu pluviometrele (pentru pagină)


def adjust_hour_1km(a, key):
    """ora `key` (AAAALLZZHH, încheiată la HH) corectată cu pluviometrele ANM, ca în analiza orară din obs_harti.py
       (metoda aleasă prin validare încrucișată: factor mediu, conditional merging, kriging cu derivă radar sau doar
       kriging, cu sau fără masca uscată a radarului); componentele netede de pe grila comună se aduc biliniar pe grila de 1 km, structura rămâne a radarului.
       Fără analiză pentru acea oră (pluviometrele vin la 15–40 min după oră): radarul singur."""
    p = wis2.cale_ora(RES, key)
    if not os.path.exists(p):
        return a, None
    try:
        with np.load(p) as d:
            m = str(d["method"])
            fj = (GLAT - float(d["lat0"])) / float(d["dlat"]); fi = (GLON - float(d["lon0"])) / float(d["dlon"])
            up = lambda nm: bilinear(d[nm].astype(np.float64), fj, fi, edge=True)
            # masca uscată a radarului nu se aplică lângă pluviometrele cu precipitații (vezi obs_harti.HQ_WET_KM)
            dry = (a < 0.05) & ~(up("wz") > 0.5) if "wz" in d.files else (a < 0.05)
            if m == "radar":
                out = a
            elif m == "factor":
                out = a * float(d["f"])
            elif m == "cm":
                out = np.maximum(a + up("Dk"), 0.0)
            elif m == "ked":
                out = np.maximum(float(d["a"]) + float(d["b"]) * a + up("Ek"), 0.0)
            elif m == "kedm":
                out = np.where(dry, 0.0, np.maximum(float(d["a"]) + float(d["b"]) * a + up("Ek"), 0.0))
            elif m == "kriging":
                out = np.maximum(up("Gk"), 0.0)
            elif m == "krigingm":
                out = np.where(dry, 0.0, np.maximum(up("Gk"), 0.0))
            else:
                return a, None
        return np.where(np.isfinite(a), out, np.nan).astype(np.float32), m
    except Exception as e:
        log.info("ora %s: corecția cu pluviometrele nu a putut fi aplicată (%s)", key, e)
        return a, None


def a24_context(a24, he, t0):
    """pentru „Cumul ultimele 24 h” în prognoză: cele mai vechi 8 ore ale ferestrei de acum (ies din fereastră pe măsură
       ce termenul avansează, până la +7 h) și precipitațiile radar dintre ultima oră încheiată și imaginea de acum
       (din compozitele de 5 minute); fiecare oră cu aceeași corecție cu pluviometrele ca cumulul de 24 h"""
    if a24 is None or he is None:
        return None
    keep = ACC_ADJ.get(1)
    try:
        olds = []
        for i in range(8):
            end = he - timedelta(hours=23 - i)
            a, he2, _ = accum_1km(1, end)
            if a is None or he2 != end:
                return None
            olds.append(a)
    finally:
        if keep is None:
            ACC_ADJ.pop(1, None)
        else:
            ACC_ADJ[1] = keep
    gap = np.zeros((GH, GW), np.float32); seen = np.ones((GH, GW), bool)
    for nm in sorted(os.listdir(CACHE)):
        mm = re.match(r"comp_(\d{12})\.npy$", nm)
        if not mm:
            continue
        tm = datetime.strptime(mm.group(1), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        if he < tm <= t0:
            R = load_comp(mm.group(1))
            if R is None:
                return None
            gap += np.nan_to_num(R) * 5.0 / 60.0; seen &= np.isfinite(R)
    return {"base": a24, "he": he, "t0": t0, "olds": olds, "gap": np.where(seen, gap, np.nan)}


def acc_advect(R0, rates, mot, outL):
    """cumulul prognozei de la emitere (mm) la termenele outL, fără dungi: între două câmpuri consecutive F1 (la t1)
       și F2 (la t2), câmpul la t1 + τ este (1 − a)·F1 mutat înainte cu τ + a·F2 mutat înapoi cu t2 − t1 − τ, a = τ/(t2 − t1),
       pe câmpul de deplasare (corecția de advecție a cumulului radar, Fabry et al. 1994, J. Appl. Meteor. 33; Liu &
       Krajewski 1996), la pași de 1 min (intervalele de 5 min) și 3 min (intervalele de 30 min). 14.12.2026: suma
       imaginilor de la 30 de minute lăsa dungi paralele la ~22 km (precipitații deplasate cu ~45 km/h).
       R0 = intensitatea de acum, rates = [(termen, pas, intensitate)] pe fereastra paginii; NaN unde < 90 % din
       interval are date."""
    u = mot["u"][PSL].astype(np.float64) / 60.0          # pixeli (km) spre est pe minut
    vr = -mot["v"][PSL].astype(np.float64) / 60.0        # rânduri în jos pe minut
    H, W = u.shape
    Y, X = np.meshgrid(np.arange(H, dtype=np.float64), np.arange(W, dtype=np.float64), indexing="ij")
    A = np.zeros((H, W)); cov = np.zeros((H, W)); out = {}
    pL, pF = 0, np.asarray(R0, np.float64)
    for L, dur, F in rates:
        F = np.asarray(F, np.float64)
        d = L - pL
        K = max(1, int(round(d / (1.0 if d <= 10 else 3.0))))
        for j in range(K):
            tau = (j + 0.5) / K * d; a = tau / d
            Fa = bilinear(pF, Y - vr * tau, X - u * tau)
            Fb = bilinear(F, Y + vr * (d - tau), X + u * (d - tau))
            oa, ob = np.isfinite(Fa), np.isfinite(Fb)
            v = np.where(oa & ob, (1 - a) * np.nan_to_num(Fa) + a * np.nan_to_num(Fb), np.where(oa, Fa, Fb))
            ok = np.isfinite(v)
            A += np.where(ok, v, 0.0) * d / K / 60.0; cov += ok * d / K
        pL, pF = L, F
        if L in outL:
            out[L] = np.where(cov >= 0.9 * L, A, np.nan).astype(np.float32)
    return out


def a24_forecast(ctx, rates, cum=None):
    """cumulul ultimelor 24 h la termenele prognozei: cumulul de acum − orele care ies din fereastră + precipitațiile
       radar de după ultima oră încheiată + prognoza cumulată (rates: listă (termen în min, pas în min, intensitate))"""
    out = {}
    if not ctx:
        return out
    base = ctx["base"][PSL]; gap = ctx["gap"][PSL]; olds = [o[PSL] for o in ctx["olds"]]
    off = (ctx["t0"] - ctx["he"]).total_seconds() / 60.0
    P = np.zeros(base.shape, np.float32)
    for L, dt, R in rates:
        P = P + np.nan_to_num(R) * dt / 60.0
        if cum is not None and L in cum:         # cumulul prognozei cu corecție de advecție (fără dungi)
            P = np.nan_to_num(cum[L]).astype(np.float32)
        D = (off + L) / 60.0                     # ore din vechea fereastră care au ieșit
        k = int(D); fr = D - k
        if k >= len(olds):
            continue
        drop = sum(olds[:k]) if k else 0.0
        drop = drop + olds[k] * fr
        out[L] = np.where(np.isfinite(base) & np.isfinite(gap), np.maximum(base - drop + gap + P, 0.0), np.nan).astype(np.float32)
    return out


def accum_1km(n_hours, now):
    """suma ultimelor n ore încheiate (1 km); NaN unde lipsește vreo oră; fiecare oră corectată cu pluviometrele
       când analiza orară există (ACC_ADJ[n_hours] = câte ore au fost corectate)"""
    he = now.replace(minute=0, second=0, microsecond=0)
    for _ in range(3):
        if os.path.exists(os.path.join(QPE, "k1_%s.npz" % he.strftime("%Y%m%d%H"))):
            break
        he -= timedelta(hours=1)
    out = None; got = 0; nadj = 0
    ACC_ADJ[n_hours] = 0
    for i in range(n_hours):
        k = (he - timedelta(hours=i)).strftime("%Y%m%d%H")
        p = k1_path(k)
        if not os.path.exists(p):
            return None, he, got
        with np.load(p) as d:
            a = d["mm"].astype(np.float32)
        a, meth = adjust_hour_1km(a, k)
        nadj += meth is not None
        out = a if out is None else out + a
        got += 1
    ACC_ADJ[n_hours] = nadj
    return out, he, got


# ---------------- compozitele recente (pentru deplasare și prognoză) ----------------
COMP_KEEP_MIN = 180


def save_comp(m, C):
    """intensitatea compozită (mm/h; NaN = nevăzut / ecou fix) la fiecare 5 minute, păstrată 3 ore"""
    r = np.where(C["qvalid"] | (C["valid"] & (C["cls"] != 1)), C["rate"], np.nan).astype(np.float16)
    p = os.path.join(CACHE, "comp_%s.npy" % m)
    np.save(p, r)
    # reflectivitatea compozită a ecourilor de precipitații (dBZ; „fără ecou” = NC_ZZERO; NaN = nevăzut)
    z = np.where(C["valid"] & (C["cls"] != 1), np.where((C["cls"] >= 3) & np.isfinite(C["Z"]), C["Z"], NC_ZZERO), np.nan).astype(np.float16)
    np.save(os.path.join(CACHE, "compz_%s.npy" % m), z)
    # masca clasei 4 (ninsoare umedă / strat de topire): furtunile observate pentru verificarea și recalibrarea din
    # instabilitate.py nu trebuie să numere banda strălucitoare de iarnă (≥ 46 dBZ fără convecție), la fel ca set_cells
    np.save(os.path.join(CACHE, "compb_%s.npy" % m), (C["valid"] & (C["cls"] == 4)))
    lim = (ts_time(m + "0000") - timedelta(minutes=COMP_KEEP_MIN)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"comp[zb]?_(\d{12})\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


def load_comp(m, kind=""):
    p = os.path.join(CACHE, "comp%s_%s.npy" % (kind, m))
    if not os.path.exists(p):
        return None
    a = np.load(p).astype(np.float32)
    return a if a.shape == (GH, GW) else None


# ---------------- clasificare, control al calității, intensitate (pe un radar) ----------------
_FLG = {}


def model_fl_grid(now):
    """înălțimea celui mai de sus nivel de 0 °C (m deasupra mării) din profilul ICON pe niveluri de presiune
       (cea mai nouă rulare care acoperă ora, din pagina ICON), pe grila de 1 km; NaN unde toată coloana de deasupra
       solului e sub 0 °C (nu există strat de topire). Prima estimare a stratului de topire din model, ca în
       algoritmul NEXRAD (Giangrande et al. 2008, J. Appl. Meteor. Climatol. 47, 1354–1364). Cache pe oră."""
    hk = now.strftime("%Y%m%d%H")
    if hk in _FLG:
        return _FLG[hk]
    mi = [i for i, m in enumerate(SM_MODELS) if m[0] == "ICON"][0]
    cand = []
    for sub in ("data", "scurt"):
        try:
            runs = json.loads(_sm_text(mi, "runs.js", sub).split("=", 1)[1].rstrip().rstrip(";"))
            cand += [(r["run"], sub) for r in runs]
        except Exception:
            pass
    res = None
    for run, sub in sorted(cand, reverse=True):
        base = datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=timezone.utc)
        h = int(round((now - base).total_seconds() / 3600.0))
        if h < 1 or h > 12:
            continue
        try:
            meta = json.loads(_sm_text(mi, run + "/meta.js", sub).split("=", 1)[1].rstrip().rstrip(";"))
            o = json.loads(_sm_text(mi, "%s/h%02d_p.js" % (run, h), sub).split("=", 2)[2].rstrip().rstrip(";"))["f"]
        except Exception:
            continue
        g = meta["grid"]; st = int(meta.get("ua_step", 1)); levs = meta["levels"]
        uh, uw = (g["h"] + st - 1) // st, (g["w"] + st - 1) // st
        dec = lambda n: (_unpack_med(o[n]["d"], uh, uw) + o[n]["k0"]) * o[n]["st"]
        T = np.array([dec("t%d" % L) for L in levs], np.float64); Zg = np.array([dec("z%d" % L) for L in levs], np.float64)
        if np.nanmean(T) > 150:
            T = T - 273.15
        la = g["lat0"] + np.arange(uh) * g["dlat"] * st; lo = g["lon0"] + np.arange(uw) * g["dlon"] * st
        zs = relief_at(la[:, None] + 0 * lo[None, :], lo[None, :] + 0 * la[:, None])
        o_ = np.argsort(Zg, 0); T = np.take_along_axis(T, o_, 0); Zg = np.take_along_axis(Zg, o_, 0)
        above = Zg > zs[None] + 50                      # doar nivelurile de deasupra solului
        warm = above & (T >= 0.0)
        fl = np.full((uh, uw), np.nan)
        nl = T.shape[0]
        for k in range(nl):                             # de jos în sus: rămâne cel mai de sus nivel cald (+ trecerea la 0 °C)
            wk = warm[k]
            if k + 1 < nl:
                z0 = Zg[k] + (Zg[k + 1] - Zg[k]) * T[k] / np.maximum(T[k] - T[k + 1], 1e-6)
                z0 = np.where(T[k + 1] < 0, z0, Zg[k + 1])
            else:
                z0 = Zg[k]
            fl = np.where(wk, z0, fl)
        y = (GLAT - g["lat0"]) / (g["dlat"] * st); x = (GLON - g["lon0"]) / (g["dlon"] * st)
        cold = bilinear(np.isnan(fl).astype(np.float64), y, x, edge=True) > 0.5
        flv = bilinear(np.where(np.isnan(fl), zs - 1000.0, fl), y, x, edge=True)
        res = np.where(cold, np.nan, flv).astype(np.float32)
        log.info("izoterma 0 °C din ICON %s+%d h: %d%% din zonă fără strat cald deasupra solului", run, h, int(100 * np.isnan(res[PSL]).mean()))
        break
    _FLG.clear(); _FLG[hk] = res
    return res


def ml_for_radar(code, r, ml_radar, FL):
    """stratul de topire pe punctele radarului (bază, mijloc, vârf, m): din model (vârful = izoterma 0 °C, baza cu
       500 m mai jos), corectat cu stratul detectat de radar doar dacă acesta e confirmat de model la radar
       (± 700 m față de izoterma 0 °C); unde coloana e rece: sub sol (fără ploaie în fascicul). Fără model: doar
       stratul propriu al radarului (nu se mai transferă de la alte radare, aflate în altă masă de aer).
       Întoarce (ml pentru HCA: tuplu de vectori sau None, baza pentru tipul la sol: vector, nota pentru jurnal)"""
    if FL is None:
        if ml_radar is None:
            return None, None, "fără strat de topire"
        return (tuple(np.full(r["pix"].size, float(x)) for x in ml_radar[:3]), np.full(r["pix"].size, float(ml_radar[0])),
                "stratul radarului (model indisponibil)")
    f = FL.ravel()[r["pix"]].astype(np.float64)
    hz = relief_grid().ravel()[r["pix"]].astype(np.float64)
    fs = float(bilinear(FL, np.array([(r["lat"] - GLAT[0, 0]) / (GLAT[1, 0] - GLAT[0, 0])]),
                        np.array([(r["lon"] - GLON[0, 0]) / (GLON[0, 1] - GLON[0, 0])]), edge=True)[0])
    d = np.zeros(3); note = "din model (ICON)"
    if ml_radar is not None:
        if np.isfinite(fs) and abs(ml_radar[2] - fs) <= 700:
            d = np.array(ml_radar[:3]) - np.array([fs - 500, fs - 250, fs]); note = "radar, confirmat de model"
        else:
            note = "radarul (vârf %.0f m) respins: modelul are izoterma 0 °C %s" % (ml_radar[2], ("la %.0f m" % fs) if np.isfinite(fs) else "sub sol (coloană rece)")
    cold = ~np.isfinite(f)
    top = np.where(cold, -800.0, f + d[2]); mid = np.where(cold, -900.0, f - 250 + d[1]); bot = np.where(cold, -1000.0, f - 500 + d[0])
    # baza pentru tipul la sol doar pentru un strat cald ridicat (≥ 500 m deasupra solului); altfel temperatura umedă la sol
    mlb = np.where(~cold & (top - hz >= 500), bot, np.nan)
    return (bot, mid, top), mlb, note


def classify(res, ml, prof=None, mlb=None):
    """HCA + ecouri fixe + intensitate pentru un radar; ml = [bază, mijloc, vârf] (m) sau None;
       prof = profilul vertical (VPR) al radarului"""
    Z = np.where(np.isfinite(res["Z"]), res["Z"], np.nan)
    bh = res["hbeam"]
    if ml is None:
        mlt = None
    elif np.ndim(ml[0]):
        mlt = tuple(np.asarray(x, np.float64) for x in ml[:3])
    else:
        mlt = tuple(np.full(Z.shape, float(x)) for x in ml[:3])
    c, cf = hca(Z, res["ZDR"], res["KDP"], res["RhoHV"], res["SDZ"], bh, mlt)
    if "fixed" in res:
        fixed, nfr = res["fixed"], res.get("clut_n", 0)
    else:
        fixed, nfr = np.zeros(Z.shape, bool), 0
    echo = np.isfinite(Z) & (Z >= 5)
    c = np.where(echo & fixed, 1, c).astype(np.uint8)
    res["fixed_km2"] = int((fixed & echo).sum()); res["clut_n"] = nfr
    res["cls"] = c
    res["rate"] = np.where(c >= 3, rain_rate(Z, res["ZDR"], res["KDP"], c, res["wl"]), 0.0).astype(np.float32)
    # QPE: punct valid dacă radarul vede (elevație neblocată) și nu e ecou fix / de sol (care ar putea ascunde ploaia)
    res["qvalid"] = res["valid"] & ~fixed & (c != 1)
    if mlb is not None:
        res["mlb"] = np.asarray(mlb, np.float32)
    else:
        res["mlb"] = np.nan if ml is None else float(np.nanmin(ml[0]) if np.ndim(ml[0]) else ml[0])
    res["dzv"] = vpr_correction(prof, res["hbeam"], res["s"], res.get("bw", 1.0))
    res["vpr_conv"] = bool(prof and prof.get("conv"))


def composite(per):
    """compozit „cel mai jos fascicul”: în fiecare punct, radarul cu fasciculul (ales după blocare) cel mai jos"""
    n = GH * GW
    C = {"h": np.full(n, np.inf, np.float32), "hq": np.full(n, np.inf, np.float32), "who": np.full(n, -1, np.int8)}
    for p in ("Z", "ZDR", "KDP", "RhoHV", "SDZ", "etop", "rate", "mlb", "dzv", "wl"):
        C[p] = np.full(n, np.nan, np.float32)
    C["cls"] = np.zeros(n, np.uint8); C["qvalid"] = np.zeros(n, bool); C["valid"] = np.zeros(n, bool)
    for i, code in enumerate(RCODES):
        r = per.get(code)
        if r is None:
            continue
        ok = r["valid"]
        idx = r["pix"][ok]
        # radarul vecin completează punctele unde radarul cu fasciculul cel mai jos vede doar ecou de sol (RADOLAN):
        # la comparație, fasciculul unui punct fără precipitații măsurabile (ecou de sol) „cântărește” +100 km
        hq = r["hbeam"][ok] + np.where(r["qvalid"][ok], 0.0, 1e5)
        take = hq < C["hq"][idx]
        idx = idx[take]; sel = np.flatnonzero(ok)[take]
        C["h"][idx] = r["hbeam"][sel]; C["hq"][idx] = hq[take]; C["who"][idx] = i
        for p in ("Z", "ZDR", "KDP", "RhoHV", "SDZ", "etop", "rate", "dzv"):
            C[p][idx] = r[p][sel]
        C["mlb"][idx] = r["mlb"][sel] if np.ndim(r["mlb"]) else r["mlb"]; C["wl"][idx] = r["wl"] if r["wl"] else np.nan
        C["cls"][idx] = r["cls"][sel]; C["qvalid"][idx] = r["qvalid"][sel]; C["valid"][idx] = True
    for k in C:
        C[k] = C[k].reshape(GH, GW)
    # pete izolate (sub 3 vecini cu precipitații din 8) = zgomot; pe compozit, ca să nu depindă de radar
    met = C["cls"] >= 3
    nb = sum(np.roll(np.roll(met, di, 0), dj, 1) for di in (-1, 0, 1) for dj in (-1, 0, 1)) - met
    lone = met & (nb < 3)
    C["cls"][lone] = 0; C["rate"][lone] = 0.0; C["Z"][lone] = -np.inf
    C["rate"] = np.where(C["valid"], np.where(C["cls"] >= 3, C["rate"], 0.0), np.nan).astype(np.float32)
    C["etop"] = np.where(C["cls"] >= 3, C["etop"], np.nan).astype(np.float32)
    for p in ("ZDR", "KDP", "RhoHV"):
        C[p] = np.where(C["cls"] >= 3, C[p], np.nan).astype(np.float32)
    C["h"] = np.where(np.isfinite(C["h"]), C["h"], np.nan).astype(np.float32)
    # tip la sol
    S = np.zeros((GH, GW), np.uint8)
    pm = C["cls"] >= 3
    if pm.any():
        lat, lon = GLAT[pm], GLON[pm]
        hz = relief_grid()[pm].astype(np.float64)
        met_ = met_points(lat, lon, hz)
        gcl = ground_class(C["cls"][pm], C["Z"][pm], C["h"][pm], hz)
        C["cls_g"] = C["cls"].copy(); C["cls_g"][pm] = gcl
        S[pm] = surface_type(gcl, hz, C["mlb"][pm].astype(np.float64), met_)
        C["met_key"] = met_["key"] if met_ else None
    else:
        C["met_key"] = None
    C.setdefault("cls_g", C["cls"].copy())
    C["sfc"] = S
    # intensitatea la sol după corecția VPR (doar ecouri de precipitații necorvective, fără grindină/măzăriche)
    C["rate_nv"] = C["rate"].copy()
    v = pm & (np.nan_to_num(C["dzv"]) != 0) & ~np.isin(C["cls_g"], (6, 10)) & (S != 5)
    if v.any():
        # 24.12.2026: profilul mediu (+10 dB la Bârnova) aplicat pe un ecou de 44 dBZ dădea 105–170 mm/h din nori stratiformi
        zb = C["Z"][v]; zc = zb + C["dzv"][v]
        zc = np.where(C["dzv"][v] > 0, np.maximum(zb, np.minimum(zc, VPR_ZMAX)), zc)
        C["rate"][v] = vpr_rate(zc, C["ZDR"][v] if VPR_ZDR else np.full(int(v.sum()), np.nan, np.float32), C["cls"][v], S[v], C["wl"][v])
    C["vpr_px"] = int(v.sum())
    # filtru de pixeli izolați: o intensitate ≥ 5 mm/h de peste 4 ori mai mare decât mediana celor 8 vecini (cu cel
    # puțin 5 vecini măsurați) e o țintă izolată (vârf de munte, turbină, avion), nu precipitație — se înlocuiește cu mediana
    from numpy.lib.stride_tricks import sliding_window_view as sw
    import warnings
    rp = np.pad(C["rate"].astype(np.float64), 1, constant_values=np.nan)
    win = sw(rp, (3, 3)).reshape(GH, GW, 9)
    nb = np.delete(win, 4, axis=2)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        med = np.nanmedian(nb, axis=2)
    cnt = np.isfinite(nb).sum(2)
    spk = np.isfinite(C["rate"]) & (C["rate"] >= 5.0) & (cnt >= 5) & (C["rate"] > 4.0 * np.nan_to_num(med) + 1.0)
    if spk.any():
        zp = np.pad(np.where(np.isfinite(C["Z"]), C["Z"], np.nan).astype(np.float64), 1, constant_values=np.nan)
        zwin = np.delete(sw(zp, (3, 3)).reshape(GH, GW, 9), 4, axis=2)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            zmed = np.nanmedian(zwin, axis=2)
        med0 = np.nan_to_num(med)
        C["rate"] = np.where(spk, med0, C["rate"]).astype(np.float32)
        C["Z"] = np.where(spk, np.where((med0 >= 0.05) & np.isfinite(zmed), zmed, -np.inf), C["Z"]).astype(np.float32)
        C["cls"] = np.where(spk & (med0 < 0.05), 0, C["cls"]).astype(np.uint8)
    C["spikes"] = int(spk.sum())
    # varianta cu evaporare sub fascicul (ploaie / polei la sol, cu temperatura și umezeala de la stații)
    C["rate_ev"] = C["rate"].copy()
    try:
        if pm.any() and met_ is not None:
            sp = S[pm]; rp_ = C["rate"][pm]
            Tg, Tdg = met_["T"], met_["Td"]
            RH = 100.0 * np.exp(17.62 * Tdg / (243.12 + Tdg) - 17.62 * Tg / (243.12 + Tg))
            dh = np.nan_to_num(C["h"][pm] - hz, nan=0.0)
            ok = np.isin(sp, (1, 4)) & np.isfinite(rp_) & (rp_ > 0) & np.isfinite(Tg) & np.isfinite(RH) & (dh > 0)
            if ok.any():
                f = np.ones(rp_.shape, np.float32)
                f[ok] = evap_factor(rp_[ok], np.minimum(dh[ok], EV_DH[-1]), Tg[ok], RH[ok])
                ev = C["rate_ev"][pm]; ev = np.where(ok, rp_ * f, ev); C["rate_ev"][pm] = ev
    except Exception as e:
        log.info("evaporarea sub fascicul nu a putut fi calculată (%s)", e)
    return C


def vpr_rate(Zg, ZDR, cls, sfc, wl):
    """intensitatea la sol din reflectivitatea adusă la sol: ploaie (și polei) — relațiile de ploaie ale algoritmului
       NEXRAD (R(Z,ZDR) unde fasciculul e în ploaie, altfel R(Z)); lapoviță — 0,6·R(Z) (ninsoare umedă, Giangrande &
       Ryzhkov 2008); ninsoare — Z = 2000·S² (Gunn & Marshall 1958, echivalent în apă). Coeficienții de clasă aplicați
       în fascicul deasupra stratului de topire (0,6 / 2,8) nu se mai folosesc aici: profilul îi înlocuiește."""
    out = np.zeros(Zg.shape, np.float32)
    for band_c in (False, True):
        b = (np.nan_to_num(wl, nan=10.0) < 7) == band_c
        if not b.any():
            continue
        wlc = 5.3 if band_c else 10.7
        rain_cls = np.where(np.isin(cls[b], (7, 8, 9)), cls[b], 8)
        zdr = np.where(np.isin(cls[b], (7, 8, 9)), ZDR[b], np.nan)
        r_rain = rain_rate(Zg[b], zdr, np.full(b.sum(), np.nan), rain_cls, wlc)
        zl = 10 ** (np.nan_to_num(Zg[b], nan=-30.0) / 10.0)
        rz = (zl / 200.0) ** (1 / 1.6) if band_c else 1.70e-2 * zl ** 0.714
        snow = np.sqrt(zl / 2000.0)
        sb = sfc[b]
        r = np.where(sb == 3, snow, np.where(sb == 2, 0.6 * rz, r_rain))
        out[b] = np.clip(np.where(np.isfinite(Zg[b]), r, 0.0), 0, 200)
    return out



# ---------------- date pentru pagină (valori exacte la mouse) ----------------
MISS, UNDET = -32768, -32767


def pack(fields, r0, c0, h, w):
    """gzip( 'RGD1' + lungime + antet JSON + matrice int16 ); valoare = întreg / scară"""
    hdr = {"r0": r0, "c0": c0, "h": h, "w": w, "f": []}
    blobs = []
    for name, arr, sc in fields:
        a = np.asarray(arr, dtype=np.float64)
        q = np.full(a.shape, MISS, np.int32)
        fin = np.isfinite(a)
        q[fin] = np.clip(np.round(a[fin] * sc), -32700, 32700)
        q[np.isneginf(a)] = UNDET
        blobs.append(q.astype("<i2").tobytes()); hdr["f"].append([name, sc])
    hj = json.dumps(hdr).encode()
    if len(hj) % 2:
        hj += b" "
    return gzip.compress(b"RGD1" + struct.pack("<I", len(hj)) + hj + b"".join(blobs), 6)


def crop(full):
    return full[PSL]


def radar_crop(r, name, fill=np.nan, dtype=np.float32):
    a = np.full(GH * GW, fill, dtype)
    a[r["pix"]] = r[name]
    return a.reshape(GH, GW)[PSL]


def bbox(mask):
    rows = np.flatnonzero(mask.any(1)); cols = np.flatnonzero(mask.any(0))
    if rows.size == 0:
        return 0, 0, 1, 1
    return int(rows[0]), int(cols[0]), int(rows[-1] - rows[0] + 1), int(cols[-1] - cols[0] + 1)


def mesh_swath(Hz, t, hours=24, thr=5.0):
    """urmele de grindină: maximul MESH (mm) din ultimele `hours` ore, în fiecare punct (ca „hail swath” / MESH tracks,
       NOAA/NSSL MRMS: maximul MESH pe 24 h). Se păstrează în radar_cache/mesh24.npz câte un maxim pe oră, rar (doar
       punctele cu MESH ≥ thr mm, pragul de la care MESH indică grindină, Witt et al. 1998); orele mai vechi de `hours`
       se șterg. Întoarce câmpul pe grila completă (NaN unde n-a fost grindină) sau None dacă nu există urme."""
    p = os.path.join(CACHE, "mesh24.npz")
    S = {}
    try:
        with np.load(p) as d:
            for k in d.files:
                if k.endswith("_i"):
                    S[k[:-2]] = (d[k], d[k[:-2] + "_v"])
    except Exception:
        S = {}
    hk = "h" + t.strftime("%Y%m%d%H")
    if Hz is not None and Hz.get("mesh") is not None:
        m = np.nan_to_num(Hz["mesh"].ravel(), nan=0.0)
        idx = np.flatnonzero(m >= thr).astype(np.int32)
        if idx.size:
            full = np.zeros(GH * GW, np.float32)
            if hk in S:
                full[S[hk][0]] = S[hk][1]
            full[idx] = np.maximum(full[idx], m[idx])
            keep = np.flatnonzero(full >= thr).astype(np.int32)
            S[hk] = (keep, full[keep].astype(np.float32))
    lim = (t - timedelta(hours=hours)).strftime("%Y%m%d%H")
    S = {k: v for k, v in S.items() if k[1:] > lim}
    try:
        np.savez_compressed(p + ".tmp.npz", **{k + "_i": v[0] for k, v in S.items()}, **{k + "_v": v[1] for k, v in S.items()})
        os.replace(p + ".tmp.npz", p)
    except Exception as e:
        log.info("urmele de grindină nu s-au salvat (%s)", e)
    if not S:
        return None
    out = np.zeros(GH * GW, np.float32)
    for i_, v_ in S.values():
        out[i_] = np.maximum(out[i_], v_)
    out = np.where(out >= thr, out, np.nan).reshape(GH, GW)
    return out if np.isfinite(out).any() else None


def write_frame(key, C, per, a1, a24, Hz=None, wx0=None, m24=None):
    files = []
    fn = "%s_C.dat" % key
    sl = PSL
    fields = [("dbz", np.where(C["valid"], C["Z"], np.nan)[sl], 2), ("rate", C["rate"][sl], 100),
              ("sfc", np.where(C["valid"], C["sfc"], np.nan)[sl], 1), ("cls", np.where(C["valid"], C["cls"], np.nan)[sl], 1),
              ("zdr", C["ZDR"][sl], 100), ("kdp", C["KDP"][sl], 100), ("rho", C["RhoHV"][sl], 1000),
              ("etop", C["etop"][sl], 10), ("who", np.where(C["who"] >= 0, C["who"], np.nan)[sl], 1)]
    if wx0:                                           # temperatura, rafala și riscurile acum (analiza stații + modele)
        RO = ro_window()
        fields += [("t2", np.where(RO, wx0["T"], np.nan), 10), ("gst", np.where(RO, wx0["G"], np.nan), 1),
                   ("wx", np.where(RO & (np.nan_to_num(wx0["W"]) > 0), wx0["W"], np.nan), 1)]
        for nm, k in (("pst", "S"), ("phl", "K"), ("pvj", "J")):
            if wx0.get(k) is not None:
                fields.append((nm, np.where(RO, wx0[k], np.nan), 1))
    if a1 is not None:
        fields.append(("a1", a1[sl], 10))
    if a24 is not None:
        fields.append(("a24", a24[sl], 10))
    if Hz is not None:
        fields += [("vil", Hz["vil"][sl], 10), ("mesh", Hz["mesh"][sl], 10), ("poh", Hz["poh"][sl], 1), ("wg", Hz["wg"][sl], 1),
                   ("et18", Hz["et18"][sl] / 1000.0, 10), ("ett", Hz["ett"][sl], 10), ("hail", Hz["hail"][sl].astype(float), 1),
                   ("wind", Hz["wind"][sl].astype(float), 1), ("risk", Hz["risk"][sl].astype(float), 1)]
    if m24 is not None:                               # urmele de grindină din ultimele 24 h (maximul MESH, mm)
        fields.append(("m24", m24[sl], 10))
    with open(os.path.join(OUT, fn), "wb") as fh:
        fh.write(pack(fields, 0, 0, PH, PW))
    files.append(fn)
    for code, r in per.items():
        cov = radar_crop(r, "valid", False, bool)
        r0, c0, h, w = bbox(cov)
        s2 = (slice(r0, r0 + h), slice(c0, c0 + w))
        Zf = radar_crop(r, "Z")
        flds = [("dbz", Zf[s2], 2), ("rate", radar_crop(r, "rate")[s2], 100), ("cls", radar_crop(r, "cls", 0, np.float32)[s2], 1),
                ("v", radar_crop(r, "V")[s2], 10), ("zdr", radar_crop(r, "ZDR")[s2], 100), ("kdp", radar_crop(r, "KDP")[s2], 100),
                ("rho", radar_crop(r, "RhoHV")[s2], 1000), ("etop", radar_crop(r, "etop")[s2], 10)]
        clsr = flds[2][1]
        clsr[~cov[s2]] = np.nan
        for i, (nm, arr, sc) in enumerate(flds):
            if nm in ("zdr", "kdp", "rho", "etop"):
                flds[i] = (nm, np.where(clsr >= 3, arr, np.nan), sc)
        fn = "%s_%s.dat" % (key, code)
        with open(os.path.join(OUT, fn), "wb") as fh:
            fh.write(pack(flds, r0, c0, h, w))
        files.append(fn)
        # geometria radarului (fixă): înălțimea fasciculului ales și blocarea la elevația cea mai joasă
        gp = os.path.join(OUT, "geo_%s.dat" % code)
        gk = hashlib.md5(r["pix"].tobytes() + r["hbeam"].tobytes() + str((PH, PW, PR0, PC0)).encode()).hexdigest()[:10]
        need = True
        if os.path.exists(gp) and os.path.exists(gp + ".key"):
            need = open(gp + ".key").read().strip() != gk
        if need:
            hb = radar_crop(r, "hbeam")[s2]; cb = radar_crop(r, "cbb0")[s2]
            hb[~cov[s2] & ~np.isfinite(hb)] = np.nan
            with open(gp, "wb") as fh:
                fh.write(pack([("beam", hb, 1), ("cbb", cb, 100), ("agl", hb - relief_grid()[PSL][s2], 1)], r0, c0, h, w))
            open(gp + ".key", "w").write(gk)
    return files


def _med3(a):
    """mediana 3×3 (pixeli izolați eliminați: valorile raportate ca „maxim” trebuie să fie susținute de vecini)"""
    from numpy.lib.stride_tricks import sliding_window_view as sw
    p = np.pad(np.asarray(a, np.float64), 1, constant_values=np.nan)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return np.nanmedian(sw(p, (3, 3)), axis=(-2, -1))


def doppler_line(per, Hz):
    """vântul măsurat Doppler în nucleele convective, la mai puțin de 1 km deasupra solului (componenta radială =
       limita de jos a vitezei reale)"""
    if Hz is None:
        return []
    best = None
    rel = relief_grid().ravel()
    from numpy.lib.stride_tricks import sliding_window_view as sw
    for code, r in per.items():
        agl = r["hbeam"] - rel[r["pix"]]
        # controlul calității: viteza trebuie să fie coerentă cu vecinii (5×5 km: cel puțin 13 valori, abatere
        # ≤ 4 m/s față de mediana lor) — elimină erorile de pliere a vitezei (aliasing, dual-PRF) și ținte izolate
        Vf = np.full(GH * GW, np.nan, np.float64); Vf[r["pix"]] = r["V"]; Vf = Vf.reshape(GH, GW)
        win = sw(np.pad(Vf, 2, constant_values=np.nan), (5, 5))
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            med = np.nanmedian(win, axis=(-2, -1)).ravel()[r["pix"]]
        cnt = np.isfinite(win).sum(axis=(-2, -1)).ravel()[r["pix"]]
        with np.errstate(invalid="ignore"):
            coh = (cnt >= 13) & (np.abs(r["V"] - med) <= 4.0)
        m = np.isfinite(r["V"]) & coh & (np.nan_to_num(r["Z"], nan=-99, neginf=-99) >= 35) & (agl < 1000) & (r["cls"] >= 3)
        if not m.any():
            continue
        k = int(np.argmax(np.where(m, np.abs(r["V"]), -1)))
        v = abs(float(r["V"][k])) * 3.6
        if best is None or v > best[0]:
            best = (v, int(r["pix"][k]), code, float(agl[k]))
    if best is None or best[0] < 40:
        return []
    i, j = divmod(best[1], GW)
    if not (0 <= i - PR0 < PH and 0 <= j - PC0 < PW):
        return []
    return ["Vânt măsurat Doppler în nucleele de precipitații, sub 1 km deasupra solului: până la %.0f km/h %s (radar %s, componenta radială — viteza reală e cel puțin atât)." % (
        best[0], where_txt(i - PR0, j - PC0), RADARS[best[2]])]


HZ_FC = (("mesh", 10), ("poh", 1), ("wg", 1), ("vil", 10), ("et18", 10), ("risk", 1))


N_PASTRATE = 6                                      # fișiere de prognoză păstrate (cele mai noi)


def curata_prognoze():
    """22.12.2026: paginile, drumuri.py și evaluare.py citesc prognoza (…_N.dat, ~17 MB) numai de la cel mai nou cadru;
       cele 37 păstrate ocupau peste jumătate din site (533 din 947 MB, limita GitHub Pages: 1 GB). Rămân ultimele 6,
       pentru paginile deja deschise și pentru un cadru nou fără prognoză. Cadrele observate (…_C.dat) nu se ating."""
    for nm in sorted(nm for nm in os.listdir(OUT) if re.fullmatch(r"\d{12}_N\.dat", nm))[:-N_PASTRATE]:
        os.remove(os.path.join(OUT, nm))


def write_nowcast(key, nc, Hz, ftyp=None, ext=None, wx=None, a24ctx=None, horizon=120):
    """prognoza: intensitatea (f), reflectivitatea (z) și tipul la sol (t) la +10 … +120 min (radar) și, cu ext,
       la +150 … +360 min (îmbinarea INCA radar + ALADIN; reflectivitatea echivalentă Marshall–Palmer);
       produsele de volum și zonele de risc mutate cu celulele (persistență lagrangiană, ca TRT) la +10 … +60 min"""
    fields = []
    ftyp = ftyp or {}
    if nc and nc.get("fc"):
        for lead in range(10, horizon + 1, 10):
            if lead // NC_DT > len(nc["fc"]):
                break
            fields.append(("f%d" % lead, nc["fc"][lead // NC_DT - 1][PSL], 100))
            if nc.get("fz") and (lead <= ZH_CUR or not nc.get("lag")):
                fields.append(("z%d" % lead, nc["fz"][lead // NC_DT - 1][PSL], 2))
            if lead in ftyp:
                fields.append(("t%d" % lead, ftyp[lead], 1))
            for _th, pre in NL_PTH:
                if (pre, lead) in (nc.get("prob") or {}):
                    fields.append(("%s%d" % (pre, lead), nc["prob"][(pre, lead)][PSL], 1))
    if a24ctx and nc and nc.get("fc"):              # „Cumul ultimele 24 h” și în prognoză (la 10 min până la +2 h, apoi la 30 min)
        try:
            rates = [((k + 1) * NC_DT, NC_DT, nc["fc"][k][PSL]) for k in range(min(len(nc["fc"]), horizon // NC_DT))]
            if ext and not nc.get("lag"):
                rates += [(L, 30, ext["f"][L]) for L in EXT_LEADS if L in ext["f"]]
            cum = None
            if nc.get("mot") and nc.get("r0") is not None:
                try:
                    cum = acc_advect(nc["r0"][PSL], rates, nc["mot"], {L for L, _d, _F in rates if L % 10 == 0})
                except Exception as e:
                    log.info("cumulul cu corecție de advecție a eșuat (%s); rămâne suma pe pași", e)
            A = a24_forecast(a24ctx, rates, cum)
            for L in sorted(A):
                if L <= horizon and L % 10 == 0:
                    fields.append(("A%d" % L, A[L], 10))
        except Exception as e:
            log.info("cumulul de 24 h în prognoză nu a putut fi calculat (%s)", e)
    # după +3 h (și dincolo de orizontul gărzii) pagina Radar nu mai arată precipitații: modelele sunt pe pagina
    # „Precipitații 0–8 h”, cu ponderile și scorurile lor
    if wx:                                            # la 30 de minute, în cerc (pagina ia termenul cel mai apropiat)
        for lead in sorted(wx["T"]):
            if lead % 30:
                continue
            RO = ro_window()
            fields.append(("T%d" % lead, np.where(RO, wx["T"][lead], np.nan), 10))
            fields.append(("G%d" % lead, np.where(RO, wx["G"][lead], np.nan), 1))
            fields.append(("W%d" % lead, np.where(RO & (np.nan_to_num(wx["W"][lead]) > 0), wx["W"][lead], np.nan), 1))
            for k in ("S", "K", "J"):
                if lead in wx.get(k, {}):
                    fields.append(("%s%d" % (k, lead), np.where(RO, wx[k][lead], np.nan), 1))
    if Hz is not None and nc and nc.get("mot"):
        for lead in range(10, 61, 10):
            for nm, sc in HZ_FC:
                F = Hz[nm].astype(np.float32) / (1000.0 if nm == "et18" else 1.0)
                if nm in ("risk",):
                    A = advect_nearest(F, nc["mot"], lead)
                else:
                    A = advect_nearest(np.nan_to_num(F), nc["mot"], lead)
                    A = np.where(A > 0, A, np.nan)
                fields.append(("%s%d" % ({"risk": "r", "et18": "e"}.get(nm, nm), lead), A[PSL], sc))
    with open(os.path.join(OUT, "%s_N.dat" % key), "wb") as fh:
        fh.write(pack(fields, 0, 0, PH, PW))


def extra_lines(C, nc, Hz, mot, verif, hz_note, iso):
    L = []
    if nc and nc.get("fc"):
        fc = nc["fc"][:max(1, nc.get("hz", 120) // NC_DT)]
        g = [float(np.nanmax(np.append(f[PSL][GI - 2:GI + 3, GJ - 2:GJ + 3], -1))) for f in fc]
        now_r = float(np.nanmax(np.append(np.nan_to_num(C["rate"][PSL][GI - 2:GI + 3, GJ - 2:GJ + 3]), 0)))
        if now_r >= 0.1:
            stop = next(((k + 1) * NC_DT for k, v in enumerate(g) if 0 <= v < 0.1), None)
            L.append("Prognoză Galați: precipitații acum (%.1f mm/h); " % now_r + ("se opresc în ~%d min, dacă se deplasează fără să se schimbe." % stop if stop else "continuă cel puțin %s, dacă se deplasează fără să se schimbe." % _hz_txt(len(fc) * NC_DT)))
        else:
            start = next(((k + 1) * NC_DT for k, v in enumerate(g) if v >= 0.1), None)
            mx = max([v for v in g if v >= 0] or [0])
            L.append("Prognoză Galați: " + ("precipitații în ~%d min, maxim %.1f mm/h în următoarele %s (extrapolarea radar)." % (start, mx, _hz_txt(len(fc) * NC_DT)) if start
                                             else "fără precipitații în următoarele %s după extrapolarea radar." % _hz_txt(len(fc) * NC_DT)))
    elif nc and nc.get("why"):
        L.append("Prognoza radar 0–3 h: nu se face acum — %s." % nc["why"])
    if mot:
        L.append("Câmpul de deplasare (TREC, %d vectori, corelație medie %.2f): spre %s cu ~%.0f km/h în medie." % (mot["n"], mot["cc"], bearing_txt(mot["spre"]), mot["kmh"]))
    if hz_note:
        L.append("Atenție: " + hz_note + ".")
    if Hz is not None:
        I = INSIDE
        mesh = np.where(I, np.nan_to_num(Hz["mesh"][PSL]), 0); wg = np.where(I, np.nan_to_num(Hz["wg"][PSL]), 0)
        hz = Hz["hail"][PSL]; wd = Hz["wind"][PSL]
        if (hz > 0).any() or (wd > 0).any():
            if (hz >= 2).any():
                i, j = np.unravel_index(int(np.argmax(mesh)), mesh.shape)
                L.append("GRINDINĂ — %s: zonă de %d km², diametru maxim estimat %.1f cm %s (MESH)." % (
                    "RISC SEVER (≥ 5 cm)" if (hz == 3).any() else "risc mediu (≥ 2 cm)", int((hz >= 2).sum()), mesh[i, j] / 10, where_txt(i, j)))
            elif (hz == 1).any():
                L.append("Grindină posibilă (probabilitate ≥ 50%%, dimensiuni sub 2 cm) pe %d km²." % int((hz == 1).sum()))
            if (wd >= 1).any():
                i, j = np.unravel_index(int(np.argmax(wg)), wg.shape)
                L.append("VIJELIE — %s: rafale estimate la sol până la %.0f km/h %s (potențial din VIL și vârful ecourilor, Stewart 1991)." % (
                    "RISC SEVER (≥ 90 km/h)" if (wd == 2).any() else "risc mediu (≥ 60 km/h)", wg[i, j], where_txt(i, j)))
            if mot and mot["kmh"] >= 5:
                L.append("Zonele de risc se deplasează spre %s cu ~%.0f km/h (conturul estimat la 30 și 60 min e pe hartă)." % (bearing_txt(mot["spre"]), mot["kmh"]))
        else:
            vmax = float(np.nanmax(np.append(np.where(I, Hz["vil"][PSL], np.nan), 0)))
            L.append("Nuclee convective analizate în volumul complet: fără semnătură de grindină mare sau rafale ≥ 60 km/h (VIL maxim %.0f kg/m²)." % vmax)
        if iso:
            h0 = float(np.mean([p[2] for p in iso["pts"]])) / 1000
            L.append("Izoterma 0 °C %s, −20 °C ~%.1f km (model ICON prin Open-Meteo)." % (
                "la sol (aerul e sub 0 °C de la sol în sus)" if h0 < 0.05 else "~%.1f km" % h0, np.mean([p[3] for p in iso["pts"]]) / 1000))
    if verif:
        parts = ["la %d min: CSI %s (persistență %s)" % (k, v["csi"], v["csi_pers"]) for k, v in sorted(verif.items()) if v.get("csi") is not None]
        if parts:
            L.append("Verificarea prognozelor anterioare (precipitații ≥ 0,5 mm/h): " + "; ".join(parts) + ".")
    return L


def ext_lines(ext):
    """Galați la +2 … +6 h, din îmbinarea INCA"""
    if not ext:
        return []
    g = [(L, float(np.nanmax(np.append(ext["f"][L][GI - 2:GI + 3, GJ - 2:GJ + 3], -1)))) for L in EXT_LEADS]
    wet = [(L, v) for L, v in g if v >= 0.1]
    run = ext["run"]
    src = "extrapolarea radar îmbinată cu ALADIN, rularea %s.%s %s UTC, ca INCA" % (run[6:8], run[4:6], run[8:10])
    if wet:
        mx = max(v for _, v in wet)
        return ["Prognoză Galați +2…+6 h (%s): precipitații de la ~+%d h %02d min, maxim %.1f mm/h." % (src, wet[0][0] // 60, wet[0][0] % 60, mx)]
    return ["Prognoză Galați +2…+6 h (%s): fără precipitații." % src]


# ---------------- vizibilitate pe anotimpuri ----------------
def png_rgba(rgba):
    import zlib
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[r].tobytes() for r in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def visibility(C):
    """zona în care fasciculul cel mai jos neblocat trece peste înălțimea tipică a norilor cu precipitații ai anotimpului
       (înălțime deasupra reliefului)"""
    agl = (C["h"] - relief_grid())[PSL]
    bm = np.where(np.isfinite(agl), agl, 1e9)
    vis = []
    for name, H, why in (("iarnă", 1500, "ninsoarea din nori joși (vârfuri de 2–4 km) se vede doar unde fasciculul e sub ~1,5 km deasupra solului"),
                         ("primăvară / toamnă", 2500, "ploaia stratiformă cu strat de topire la 1–2,5 km"),
                         ("vară", 4000, "averse și furtuni cu nori de peste 6–10 km")):
        rr = 0
        for rad in range(5, 251):
            if bm[PDIST <= rad].max() > H:
                break
            rr = rad
        mask = bm > H
        rgba = np.zeros(bm.shape + (4,), np.uint8)
        stripe = ((np.add.outer(np.arange(bm.shape[0]), np.arange(bm.shape[1])) // 3) % 3 == 0)
        rgba[mask & stripe] = (200, 200, 200, 120)
        rgba[mask & ~stripe] = (40, 40, 40, 70)
        edge = mask & ~np.roll(mask, 1, 0) | mask & ~np.roll(mask, -1, 0) | mask & ~np.roll(mask, 1, 1) | mask & ~np.roll(mask, -1, 1)
        rgba[edge] = (255, 200, 60, 230)
        rgba[~INSIDE] = 0
        rgba = rgba[MERC_ROWS]                 # rânduri în proiecția hărții (Mercator), ca imaginea să cadă exact
        fnv = "vis_%d.png" % len(vis)
        with open(os.path.join(OUT, fnv), "wb") as fh:
            fh.write(png_rgba(rgba))
        vis.append({"name": name, "h": H, "r": rr, "why": why, "png": fnv,
                    "pct": round(100.0 * float((~mask & INSIDE).sum()) / float(INSIDE.sum())),
                    "galati": round(float(bm[GI, GJ]))})
    return vis


# ---------------- buletin ----------------
def where_txt(i, j):
    """(i, j) în fereastra paginii"""
    lat, lon = GLAT[PR0 + i, 0], GLON[0, PC0 + j]
    best = min(PLACES, key=lambda p: math.hypot((p[2] - lon) * KX, (p[1] - lat) * KY))
    d = math.hypot((best[2] - lon) * KX, (best[1] - lat) * KY)
    if d < 8:
        return "la " + best[0]
    b = (math.degrees(math.atan2((lon - best[2]) * KX, (lat - best[1]) * KY)) + 360) % 360
    return "la %d km %s de %s" % (round(d / 5) * 5 if d >= 10 else round(d), bearing_txt(b), best[0])


def bulletin(t, C, per, mot, a1, a1h):
    I = INSIDE
    Z = np.where(np.isfinite(C["Z"]), C["Z"], np.nan)[PSL]; R = C["rate"][PSL]; ET = C["etop"][PSL]
    Cl = C["cls"][PSL]; S = C["sfc"][PSL]
    n = I.sum()
    met = (Cl >= 3) & I
    cov = lambda thr: 100.0 * np.sum(met & (np.nan_to_num(Z, nan=-99) >= thr)) / n
    lines = []
    loc = t.astimezone(timezone(timedelta(hours=2)))
    head = "Observație radar · România (7 radare ANM) · %s UTC (%s ora României)" % (t.strftime("%d.%m.%Y %H:%M"), loc.strftime("%H:%M"))
    if cov(15) < 0.5:
        lines.append("Fără ecouri de precipitații semnificative în zonă (sub 0,5% din suprafață peste 15 dBZ).")
    else:
        zi = np.where(met, np.nan_to_num(_med3(np.where(met, np.nan_to_num(Z, nan=-99, neginf=-99), np.nan)), nan=-99), -99)
        i, j = np.unravel_index(int(np.argmax(zi)), zi.shape)
        lines.append("Precipitații pe %.0f%% din zonă (ecouri ≥15 dBZ); %.0f%% peste 30 dBZ, %.1f%% peste 45 dBZ." % (cov(15), cov(30), cov(45)))
        lines.append("Reflectivitate maximă %.0f dBZ %s." % (zi[i, j], where_txt(i, j)))
        rr = np.where(met, np.nan_to_num(_med3(np.where(met, np.nan_to_num(R, nan=0), np.nan)), nan=0), 0)
        i2, j2 = np.unravel_index(int(np.argmax(rr)), rr.shape)
        if rr[i2, j2] >= 0.1:
            lines.append("Intensitate maximă %.1f mm/h %s; medie pe suprafața cu precipitații %.1f mm/h." % (
                rr[i2, j2], where_txt(i2, j2), float(np.mean(rr[met & (rr > 0.1)])) if (met & (rr > 0.1)).any() else 0))
        tot = np.sum((S > 0) & met)
        if tot:
            part = {k: 100.0 * np.sum((S == k) & met) / tot for k in range(1, len(SFC))}
            txt = ", ".join("%s %.0f%%" % (SFC[k], v) for k, v in sorted(part.items(), key=lambda x: -x[1]) if v >= 1)
            lines.append("Tipul precipitațiilor la sol, pe relieful real (radar%s): %s." % (
                " + temperatura umedă la stații, ora " + C["met_key"][11:13] + " UTC" if C.get("met_key") else ", fără date de temperatură la sol", txt))
            if part.get(3, 0) >= 1:
                sn = (S == 3) & met
                ii, jj = np.nonzero(sn)
                lines.append("Ninsoare pe aproximativ %d km², mai ales %s." % (int(sn.sum()), where_txt(int(ii.mean()), int(jj.mean()))))
        hcls = {k: 100.0 * np.sum((Cl == k) & I) / max(1, np.sum(met)) for k in range(3, len(CLASSES))}
        top = sorted(((v, k) for k, v in hcls.items() if v >= 3), reverse=True)[:3]
        if top:
            lines.append("În fasciculul radar (clasificare polarimetrică): " + ", ".join("%s %.0f%%" % (CLASSES[k], v) for v, k in top) + ".")
        if np.sum((Cl == 10) & I) >= 3:
            lines.append("Semnătură polarimetrică de grindină în fascicul pe %d km² (vezi și estimarea din volumul complet)." % int(np.sum((Cl == 10) & I)))
        # vârful ecourilor: doar până la 150 km de cel mai apropiat radar — mai departe fasciculul are peste 2,5 km
        # lățime și vârful e supraestimat sistematic (de aici valorile de 11–12 km la marginea zonei, în noiembrie)
        dmin = np.full(ET.shape, np.inf)
        for r_ in per.values():
            dmin = np.minimum(dmin, np.hypot((GLON[PSL] - r_["lon"]) * KX, (GLAT[PSL] - r_["lat"]) * KY))
        et = np.where(met & (dmin <= 150), np.nan_to_num(_med3(np.where(met & np.isfinite(ET), ET, np.nan)), nan=0), 0)
        # maximul produsului ANM nu se mai scrie în text: nu poate fi verificat independent (pragul de reflectivitate al
        # produsului nu e documentat) și dădea 11–12 km în noiembrie la ≤ 40 dBZ; harta lui rămâne, ca produs ANM
        _ = et
        if mot:
            lines.append("Deplasarea ecourilor: spre %s cu ~%.0f km/h." % (bearing_txt(mot["spre"]), mot["kmh"]))
        zc = np.nan_to_num(np.where(met, Z, np.nan)[GI - 2:GI + 3, GJ - 2:GJ + 3], nan=-99).max()
        if zc >= 15:
            lines.append("Precipitații în prezent deasupra municipiului Galați (%.1f mm/h)." % float(np.nan_to_num(R[GI, GJ])))
        elif mot and mot["kmh"] >= 5:
            ux, uy = mot["vx"] / mot["kmh"], mot["vy"] / mot["kmh"]
            for dkm in range(5, 151, 5):
                jj = int(round(GJ - ux * dkm)); ii = int(round(GI + uy * dkm))
                if 0 <= ii < Z.shape[0] and 0 <= jj < Z.shape[1] and met[ii, jj] and np.nan_to_num(Z[ii, jj], nan=-99) >= 15:
                    lines.append("Precipitațiile din amonte se află la ~%d km de Galați; sosire estimată în ~%d min, dacă direcția se menține." % (
                        dkm, round(dkm / mot["kmh"] * 60 / 5) * 5))
                    break
    if a1 is not None and np.isfinite(a1[PSL][I]).any():
        g = a1[PSL][GI, GJ]
        amax = float(np.nanmax(np.where(I, a1[PSL], np.nan)))
        # sub 0,05 mm (afișat 0,0) nu are sens „maxim 0,0 mm la …”: se spune că în zonă nu s-a adunat nimic
        zona = ("maxim în zonă %.1f mm %s" % (amax, where_txt(*np.unravel_index(int(np.nanargmax(np.where(I, np.nan_to_num(a1[PSL], nan=-1), -1))), I.shape)))
                if amax >= 0.05 else "în toată zona sub 0,1 mm")
        lines.append("Cumul %s în ora %s–%s UTC: Galați %s; %s." % (
            "radar corectat cu pluviometrele ANM" if ACC_ADJ.get(1) else "radar (pluviometrele orei nu au venit încă)",
            (a1h - timedelta(hours=1)).strftime("%H:%M"), a1h.strftime("%H:%M"),
            "%.1f mm" % g if np.isfinite(g) else "necunoscut", zona))
    mls = ["%s: bază %.1f km, vârf %.1f km" % (RADARS[k], v["ml"][0] / 1000, v["ml"][2] / 1000) for k, v in per.items() if v.get("ml") and v.get("ml_ok")]
    if mls and cov(15) >= 0.5:
        lines.append("Stratul de topire (din volum, deasupra nivelului mării) — " + "; ".join(mls) + ".")
    vads = ["%s: %s %.0f km/h la ~%.0f m" % (RADARS[k], bearing_txt((math.degrees(math.atan2(-v["vad"]["u"], -v["vad"]["v"])) + 360) % 360),
                                             math.hypot(v["vad"]["u"], v["vad"]["v"]) * 3.6, v["vad"]["h"]) for k, v in per.items() if v.get("vad")]
    if vads:
        lines.append("Vânt din viteza Doppler (VAD, deasupra radarului): " + "; ".join(vads) + ".")
    lines.append("Surse: " + ", ".join("%s %s UTC" % (RADARS[k], ts_time(v["ts"]).strftime("%H:%M")) for k, v in per.items())
                 + (". Lipsește: " + ", ".join(RADARS[k] for k in RCODES if k not in per) if len(per) < len(RCODES) else "") + ".")
    return head, lines


# =====================================================================================================
# DEPLASARE ȘI PROGNOZĂ IMEDIATĂ (nowcasting) PE 2 ORE
#   - câmpul de deplasare: TREC (Rinehart & Garvey 1978, Nature 273) — corelația încrucișată normalizată între
#     două compozite la 10 minute, pe ferestre de 24 km, cu controlul calității vectorilor (corelație minimă,
#     filtrul median al vecinilor, ca în COTREC, Li et al. 1995) și interpolare gaussiană într-un câmp continuu;
#   - extrapolarea: schema semi-lagrangiană înapoi, pas de 5 minute (Germann & Zawadzki 2002, Mon. Wea. Rev. 130);
#   - evoluția: S-PROG (Seed 2003, J. Appl. Meteor. 42, 381–388) — câmpul în dBR descompus în 8 cascade spectrale,
#     fiecare evoluând după un model AR(2) estimat din ultimele 3 compozite (structurile mici, mai puțin previzibile,
#     se estompează mai repede), recompunere și potrivirea distribuției cu observația (probability matching);
#     același lanț ca în pysteps (Pulkkinen et al. 2019, Geosci. Model Dev. 12).
# =====================================================================================================
NC_DT = 5                     # pasul (minute) = intervalul volumelor
NC_STEPS = 24                 # 2 ore
NC_ZERO = -15.0               # dBR pentru „fără precipitații” (R < 0,1 mm/h → 0,03 mm/h)
NC_LEVELS = 8
NC_ZTHR = 10.0                # dBZ: pragul de ecou pentru prognoza reflectivității
NC_ZZERO = 5.0                # valoarea „fără ecou” (pragul − 5 dB, ca în pysteps)


def to_dbr(R):
    R = np.asarray(R, dtype=np.float64)
    return np.where(np.isfinite(R) & (R >= 0.1), 10 * np.log10(np.maximum(R, 0.1)), NC_ZERO)


def from_dbr(D):
    return np.where(D > 10 * math.log10(0.1) - 1e-6, 10 ** (D / 10.0), 0.0)


def _down2(a):
    H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))


def _box_sums(I, ys, xs, h):
    """sumele pe ferestre (2h × 2h) centrate în (ys, xs) dintr-o imagine integrală I (cu bordură de 0)"""
    y0, y1 = ys - h, ys + h
    x0, x1 = xs - h, xs + h
    return I[y1[:, None], x1[None, :]] - I[y0[:, None], x1[None, :]] - I[y1[:, None], x0[None, :]] + I[y0[:, None], x0[None, :]]


def _integral(a):
    I = np.zeros((a.shape[0] + 1, a.shape[1] + 1))
    I[1:, 1:] = a.cumsum(0).cumsum(1)
    return I


def trec(A, B, dt_min, km=2.0, half=6, step=6, smax=8):
    """A = câmpul anterior, B = câmpul curent (dBR, grilă de `km` km). Pentru fiecare fereastră din A se caută
       deplasarea (±smax pixeli) cu corelația maximă în B. Întoarce centrele (rând, coloană) și vitezele (km/h)
       spre est (u) și spre nord (v), plus corelația."""
    H, W = A.shape
    ys = np.arange(half + smax, H - half - smax, step); xs = np.arange(half + smax, W - half - smax, step)
    n = (2 * half) ** 2
    IA, IAA = _integral(A), _integral(A * A)
    SA, SAA = _box_sums(IA, ys, xs, half), _box_sums(IAA, ys, xs, half)
    IR = _integral((A > NC_ZERO + 0.5).astype(float))
    frac = _box_sums(IR, ys, xs, half) / n
    best = np.full(SA.shape, -2.0); bdy = np.zeros(SA.shape); bdx = np.zeros(SA.shape)
    C = {}
    Bp = np.pad(B, smax, mode="constant", constant_values=NC_ZERO)
    for dy in range(-smax, smax + 1):
        for dx in range(-smax, smax + 1):
            Bs = Bp[smax + dy:smax + dy + H, smax + dx:smax + dx + W]        # Bs[y, x] = B[y+dy, x+dx]
            SB, SBB, SAB = _box_sums(_integral(Bs), ys, xs, half), _box_sums(_integral(Bs * Bs), ys, xs, half), _box_sums(_integral(A * Bs), ys, xs, half)
            va = SAA - SA * SA / n; vb = SBB - SB * SB / n
            r = np.where((va > 1e-6) & (vb > 1e-6), (SAB - SA * SB / n) / np.sqrt(np.maximum(va * vb, 1e-12)), -1.0)
            C[(dy, dx)] = r
            better = r > best
            best = np.where(better, r, best); bdy = np.where(better, dy, bdy); bdx = np.where(better, dx, bdx)
    # poziție sub-pixel: parabolă pe vecinii maximului
    sy = np.zeros(best.shape); sx = np.zeros(best.shape)
    for idx in np.ndindex(best.shape):
        dy, dx = int(bdy[idx]), int(bdx[idx])
        if abs(dy) < smax:
            a, b_, c = C[(dy - 1, dx)][idx], best[idx], C[(dy + 1, dx)][idx]
            den = a - 2 * b_ + c
            sy[idx] = 0.5 * (a - c) / den if den < -1e-9 else 0.0
        if abs(dx) < smax:
            a, b_, c = C[(dy, dx - 1)][idx], best[idx], C[(dy, dx + 1)][idx]
            den = a - 2 * b_ + c
            sx[idx] = 0.5 * (a - c) / den if den < -1e-9 else 0.0
    fy = (bdy + np.clip(sy, -0.5, 0.5)) * km; fx = (bdx + np.clip(sx, -0.5, 0.5)) * km
    u = fx / (dt_min / 60.0); v = -fy / (dt_min / 60.0)
    ok = (best >= 0.45) & (frac >= 0.10) & (np.abs(bdy) < smax) & (np.abs(bdx) < smax)
    Y, X = np.meshgrid(ys, xs, indexing="ij")
    return Y, X, u, v, best, ok


def motion_field(Rs, dt_min=10, logf=False, smax=8):
    """Rs = [R(t−10 min), R(t)] pe grila de 1 km → câmpul dens (u, v) în km/h, vectorii pentru săgeți, statistici
       (logf=True: câmpurile sunt deja logaritmice / scalate, cu NC_ZERO = „nimic”)"""
    A = _down2(Rs[0] if logf else to_dbr(Rs[0])); B = _down2(Rs[1] if logf else to_dbr(Rs[1]))
    Y, X, u, v, cc, ok = trec(A, B, dt_min, smax=smax)
    if ok.sum() < 3:
        return None
    # controlul calității: vectorul trebuie să difere cu < 20 km/h de mediana vecinilor valizi pe ~50 km (Li et al. 1995)
    yy, xx, uu, vv, cw = Y[ok] * 2.0, X[ok] * 2.0, u[ok], v[ok], cc[ok]
    keep = np.ones(uu.size, bool)
    if uu.size >= 5:
        D = np.hypot(yy[:, None] - yy[None, :], xx[:, None] - xx[None, :])
        for i in range(uu.size):
            nb = (D[i] <= 50) & (D[i] > 0)
            if nb.sum() >= 3 and math.hypot(uu[i] - np.median(uu[nb]), vv[i] - np.median(vv[nb])) > 20:
                keep[i] = False
    yy, xx, uu, vv, cw = yy[keep], xx[keep], uu[keep], vv[keep], cw[keep]
    if uu.size < 3:
        return None
    um, vm = float(np.average(uu, weights=cw)), float(np.average(vv, weights=cw))
    # câmp dens pe o grilă de 4 km (interpolare gaussiană, σ = 40 km; spre media domeniului unde nu sunt vectori)
    G = 8.0
    gy = np.arange(0, GH, G); gx = np.arange(0, GW, G)
    Gy, Gx = np.meshgrid(gy, gx, indexing="ij")
    py, px = Gy.ravel(), Gx.ravel()
    U = np.empty(py.size); V = np.empty(py.size); w0 = 0.3
    for a in range(0, py.size, 2000):
        d2 = (py[a:a + 2000, None] - yy[None, :]) ** 2 + (px[a:a + 2000, None] - xx[None, :]) ** 2
        w = np.exp(-d2 / (2 * 40.0 ** 2)) * cw[None, :]
        U[a:a + 2000] = ((w * uu[None, :]).sum(1) + w0 * um) / (w.sum(1) + w0)
        V[a:a + 2000] = ((w * vv[None, :]).sum(1) + w0 * vm) / (w.sum(1) + w0)
    U = U.reshape(Gy.shape); V = V.reshape(Gy.shape)
    # pe grila de 1 km (biliniar)
    ry = np.arange(GH) / G; rx = np.arange(GW) / G
    Uf = bilinear(U, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True)
    Vf = bilinear(V, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True)
    return {"u": Uf.astype(np.float32), "v": Vf.astype(np.float32), "um": um, "vm": vm,
            "vec": (yy, xx, uu, vv, cw), "n": int(uu.size), "ccm": float(np.mean(cw))}


def bilinear(F, y, x, edge=False):
    """interpolare biliniară în F la poziții fracționare (rând y, coloană x); NaN în afara grilei (sau marginea, edge=True)"""
    H, W = F.shape
    if edge:
        y = np.clip(y, 0, H - 1); x = np.clip(x, 0, W - 1)
    out = (y >= 0) & (x >= 0) & (y <= H - 1) & (x <= W - 1)
    yc = np.clip(y, 0, H - 1); xc = np.clip(x, 0, W - 1)
    y0 = np.clip(np.floor(yc).astype(int), 0, H - 2); x0 = np.clip(np.floor(xc).astype(int), 0, W - 2)
    wy = yc - y0; wx = xc - x0
    v = (F[y0, x0] * (1 - wy) * (1 - wx) + F[y0 + 1, x0] * wy * (1 - wx) + F[y0, x0 + 1] * (1 - wy) * wx + F[y0 + 1, x0 + 1] * wy * wx)
    return np.where(out, v, np.nan)


def sl_steps(mot, nsteps, dt_min=NC_DT):
    """deplasările cumulate ale schemei semi-lagrangiene înapoi (Germann & Zawadzki 2002): pentru fiecare pas n,
       originea (în pixeli de 1 km) a punctului care ajunge în fiecare pixel după n·dt"""
    U = mot["u"] * dt_min / 60.0          # km (= pixeli) spre est într-un pas
    V = -mot["v"] * dt_min / 60.0         # pixeli în jos (rând) într-un pas
    Y, X = np.meshgrid(np.arange(GH, dtype=np.float64), np.arange(GW, dtype=np.float64), indexing="ij")
    # un pas: punctul de mijloc al traiectoriei (2 iterații)
    dy1, dx1 = -V, -U
    for _ in range(2):
        my, mx = Y + dy1 / 2, X + dx1 / 2
        dy1 = -bilinear(V, my, mx, edge=True); dx1 = -bilinear(U, my, mx, edge=True)
    out = []
    Dy_prev = Dx_prev = None
    for n in range(nsteps):
        # D_{n+1}(x) = D_1(x) + D_n(x + D_1(x))
        if n == 0:
            Dy, Dx = dy1.copy(), dx1.copy()
        else:
            Dy = dy1 + bilinear(Dy_prev, Y + dy1, X + dx1, edge=True)
            Dx = dx1 + bilinear(Dx_prev, Y + dy1, X + dx1, edge=True)
        Dy_prev, Dx_prev = Dy, Dx
        out.append((Y + Dy, X + Dx))
    return out


def cascade_weights(shape, n=NC_LEVELS):
    """filtre gaussiene în log(număr de undă), normalizate să însumeze 1 (descompunerea în cascadă din pysteps)"""
    H, W = shape
    ky = np.fft.fftfreq(H) * H; kx = np.fft.rfftfreq(W) * W
    L = max(H, W)
    r = np.hypot(ky[:, None] * (L / H), kx[None, :] * (L / W))
    lr = np.log(np.maximum(r, 0.5))
    centres = np.linspace(np.log(0.5), np.log(L / 2.0), n)
    s = (centres[1] - centres[0])
    Wk = np.array([np.exp(-0.5 * ((lr - c) / s) ** 2) for c in centres])
    return Wk / Wk.sum(0)


def decompose(D, Wk, pad=0):
    if pad > 0:
        Dp = np.pad(D, pad, mode="reflect")
        F = np.fft.rfft2(Dp)
        H, W = D.shape
        return np.array([np.fft.irfft2(F * w, s=Dp.shape)[pad:pad + H, pad:pad + W] for w in Wk])
    F = np.fft.rfft2(D)
    return np.array([np.fft.irfft2(F * w, s=D.shape) for w in Wk])


def adjust_lag2(g1, g2):
    """corecția coeficientului de autocorelație la pasul 2 înainte de estimarea AR(2), ca în pysteps
       (pysteps.timeseries.autoregression.adjust_lag2_corrcoef2, folosită în S-PROG): (1) condiția de staționaritate
       γ2 > 2γ1² − 1 și (2) condiția ca funcția de autocorelație a procesului AR(2) să descrească fără oscilații
       (γ2 ≥ [3γ1² − 2 + 2(1 − γ1²)^1,5] / γ1²). Fără a doua condiție, la scările mari γ1 ≈ γ2 ≈ 1 dau φ2 ≈ −1:
       un proces neamortizat care extrapolează liniar schimbarea dintre ultimele imagini (inele și pete false)."""
    g2 = max(g2, 2 * g1 * g1 - 1 + 1e-6)
    if g1 > 0:
        g2 = max(g2, (3 * g1 * g1 - 2 + 2 * (1 - g1 * g1) ** 1.5) / (g1 * g1))
    return min(g2, 0.999)


def sprog_log(D, mot, valid, zero, steps=None):
    """S-PROG pe câmpuri logaritmice (dBR sau dBZ) D = [t−10, t−5, t], valoarea „fără precipitații” = zero.
       Întoarce câmpurile logaritmice prognozate la +5 … +120 min (NaN unde originea nu e văzută de radar)."""
    steps = steps or sl_steps(mot, NC_STEPS)
    aligned = []
    for k, Dk in enumerate(D):
        lag = len(D) - 1 - k
        if lag == 0:
            aligned.append(Dk); continue
        oy, ox = steps[lag - 1]
        a = bilinear(Dk, oy, ox)
        aligned.append(np.where(np.isfinite(a), a, zero))
    _pad = 64
    Wk = cascade_weights((D[-1].shape[0] + 2 * _pad, D[-1].shape[1] + 2 * _pad))
    cas = [decompose(a, Wk, pad=_pad) for a in aligned]
    mu = cas[-1].mean((1, 2)); sd = cas[-1].std((1, 2)) + 1e-9
    norm = [((c - mu[:, None, None]) / sd[:, None, None]).astype(np.float32) for c in cas]
    del cas
    m = valid
    phi = []
    for k in range(Wk.shape[0]):
        x0, x1, x2 = norm[0][k][m], norm[1][k][m], norm[2][k][m]
        g1 = float(np.corrcoef(x2, x1)[0, 1]) if x2.std() > 0 and x1.std() > 0 else 0.0
        g2 = float(np.corrcoef(x2, x0)[0, 1]) if x2.std() > 0 and x0.std() > 0 else 0.0
        g1 = min(max(g1, 0.0), 0.999)
        g2 = adjust_lag2(g1, g2)
        p1 = g1 * (1 - g2) / (1 - g1 * g1); p2 = (g2 - g1 * g1) / (1 - g1 * g1)
        phi.append((p1, p2, g1, g2))
    obs_sorted = np.sort(D[-1][m])
    cprev, ccur = norm[1].copy(), norm[2].copy()
    outs = []
    for n in range(NC_STEPS):
        cnext = np.array([phi[k][0] * ccur[k] + phi[k][1] * cprev[k] for k in range(len(phi))])
        cprev, ccur = ccur, cnext
        Df = (ccur * sd[:, None, None] + mu[:, None, None]).sum(0)
        vals = Df[m]
        order = np.argsort(vals)
        pm = np.empty_like(vals); pm[order] = obs_sorted
        Dm = np.full(Df.shape, zero); Dm[m] = pm
        oy, ox = steps[n]
        Fn = bilinear(Dm, oy, ox)
        vis = bilinear(valid.astype(np.float64), oy, ox)
        outs.append(np.where(np.isfinite(Fn) & (vis >= 0.5), Fn, np.nan).astype(np.float32))
    return outs, phi


def sprog(Rs, mot, valid, steps=None):
    """intensitatea: S-PROG în dBR (R < 0,1 mm/h → −15 dBR)"""
    outs, phi = sprog_log([to_dbr(R) for R in Rs], mot, valid, NC_ZERO, steps)
    return [np.where(np.isfinite(F), from_dbr(F), np.nan).astype(np.float32) for F in outs], phi


def nowcast(m):
    """prognoza pentru momentul m (yyyymmddHHMM); folosește compozitele de la m−10, m−5, m"""
    t = ts_time(m + "0000")
    keys = [(t - timedelta(minutes=k)).strftime("%Y%m%d%H%M") for k in (10, 5, 0)]
    Rs = [load_comp(k) for k in keys]
    if any(r is None for r in Rs):
        return None
    valid = np.isfinite(Rs[0]) & np.isfinite(Rs[1]) & np.isfinite(Rs[2])
    if (np.nan_to_num(Rs[2]) >= 0.1).sum() < 200:
        return {"mot": None, "fc": None, "why": "prea puține precipitații pentru estimarea deplasării"}
    mot = motion_field([Rs[0], Rs[2]], 10)
    if mot is None:
        return {"mot": None, "fc": None, "why": "deplasarea nu poate fi estimată (corelație slabă între compozite)"}
    steps = sl_steps(mot, NC_STEPS)
    fc, phi = sprog(Rs, mot, valid, steps)
    out = {"mot": mot, "fc": fc, "phi": phi, "steps": steps}
    # reflectivitatea: același lanț S-PROG direct pe dBZ (pysteps lucrează și pe reflectivitate)
    Zs = [load_comp(k, "z") for k in keys]
    if all(z is not None for z in Zs):
        vz = valid & np.isfinite(Zs[0]) & np.isfinite(Zs[1]) & np.isfinite(Zs[2])
        Dz = [np.where(np.isfinite(z), np.where(z >= NC_ZTHR, z, NC_ZZERO), NC_ZZERO).astype(np.float64) for z in Zs]
        fz, _ = sprog_log(Dz, mot, vz, NC_ZZERO, steps)
        out["fz"] = [np.where(np.isfinite(F) & (F < NC_ZTHR), -np.inf, F).astype(np.float32) for F in fz]
        # pentru verificare: extrapolarea lagrangiană simplă a reflectivității (fără evoluție; referința din pysteps)
        out["zlag"] = {}; out["zlag_all"] = []
        for n in range(NC_STEPS):
            oy, ox = steps[n]
            F = bilinear(Dz[-1], oy, ox); vis = bilinear(vz.astype(np.float64), oy, ox)
            out["zlag_all"].append(np.where(np.isfinite(F) & (vis >= 0.5), F, np.nan).astype(np.float32))
        for lead in ZV_LEADS:
            out["zlag"][lead] = out["zlag_all"][lead // NC_DT - 1]
    return out


def verify_nowcast(m, R_obs):
    """verificarea prognozelor emise acum 60 și 120 de minute față de observația de acum (pragul 0,5 mm/h, în cerc);
       comparat cu persistența (observația de la emiterea prognozei)"""
    t = ts_time(m + "0000")
    res = {}
    obs = R_obs[PSL]
    for lead in (60, 120):
        issue = (t - timedelta(minutes=lead)).strftime("%Y%m%d%H%M")
        p = os.path.join(CACHE, "fc_%s_%03d.npy" % (issue, lead))
        q = load_comp(issue)
        if not os.path.exists(p):
            continue
        fc = np.load(p).astype(np.float32)
        if fc.shape != INSIDE.shape:
            continue
        ok = INSIDE & np.isfinite(fc) & np.isfinite(obs)
        if ok.sum() < 1000:
            continue

        def csi(f):
            o = obs[ok] >= 0.5; ff = f[ok] >= 0.5
            h = np.sum(o & ff); mi = np.sum(o & ~ff); fa = np.sum(~o & ff)
            return (h / (h + mi + fa) if h + mi + fa else float("nan")), int(o.sum())
        c, n_obs = csi(fc)
        cp = csi(q[PSL])[0] if q is not None else float("nan")
        res[lead] = {"csi": None if not np.isfinite(c) else round(float(c), 2),
                     "csi_pers": None if not np.isfinite(cp) else round(float(cp), 2), "n": n_obs}
    return res


# ---------------- verificarea prognozei reflectivității (comparația variantelor) ----------------
#   Variante: A = S-PROG direct pe dBZ (actuală); B = varianta anterioară: intensitatea S-PROG (dBR) adusă în dBZ cu
#   Marshall–Palmer Z = 200·R^1,6; L = extrapolare lagrangiană fără evoluție; P = persistența (imaginea de la emitere).
#   Scoruri standard de verificare a prognozei imediate (WMO/WWRP JWGFVR; pysteps): CSI pe praguri și FSS
#   (Roberts & Lean 2008, vecinătate 9 km), cumulate pe toate cazurile cu ecouri ≥ 20 dBZ observate.
ZV_LEADS = (30, 60)
ZV_THR = (20, 35, 45)
ZV_FSS_N = 9
ZV_DECAY = 0.985              # memoria recentă a scorurilor: ~65 de cazuri (≈ 5–6 ore cu precipitații)
ZV_MIN_RECENT = 12.0          # cazuri recente (ponderate) necesare pentru a alege după scorurile recente


def _fss_mean(S):
    v = []
    for thr in ("20", "35"):
        c = S.get(thr)
        if c and c[4] > 0:
            v.append(1 - c[3] / c[4])
    return sum(v) / len(v) if v else None


def choose_zvariant(V):
    """alegerea variantei de prognoză a reflectivității după verificare (FSS mediu la 20 și 35 dBZ), separat pentru
       termenele scurte (scorurile de la +30 min, folosite pentru +10 … +40) și lungi (+60 min, pentru +50 … +120):
       S-PROG (A) sau extrapolarea lagrangiană (L). Se folosesc scorurile recente (aceeași situație meteo) când există
       destule cazuri, altfel cele cumulate. Schimbarea cere un avantaj de cel puțin 0,01."""
    out = {}
    for lead in ZV_LEADS:
        src = V.get("r", {}) if V.get("rn", {}).get(str(lead), 0.0) >= ZV_MIN_RECENT else V.get("s", {})
        a = _fss_mean(src.get("A", {}).get(str(lead), {}))
        l = _fss_mean(src.get("L", {}).get(str(lead), {}))
        out[lead] = "L" if (a is not None and l is not None and l > a + 0.01) else "A"
        out["%d_scor" % lead] = (a, l, "recent" if src is V.get("r") else "cumulat")
    return out


def mp_dbz(R):
    R = np.asarray(R, np.float64)
    return np.where(np.isfinite(R), np.where(R >= 0.1, 10 * np.log10(200.0 * np.maximum(R, 0.1) ** 1.6), NC_ZZERO), np.nan)


def save_zforecasts(m, nc):
    if not nc.get("fz"):
        return
    for lead in ZV_LEADS:
        k = lead // NC_DT - 1
        for v, F in (("A", nc["fz"][k]), ("B", mp_dbz(nc["fc"][k])), ("L", nc["zlag"][lead])):
            F = np.where(np.isneginf(F), NC_ZZERO, F)
            np.save(os.path.join(CACHE, "fcz%s_%s_%03d.npy" % (v, m, lead)), F[PSL].astype(np.float16))
    lim = (ts_time(m + "0000") - timedelta(minutes=COMP_KEEP_MIN)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"fcz[ABL]_(\d{12})_\d{3}\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


def _boxmean(a, n):
    c = np.pad(a, ((n // 2 + 1, n // 2), (n // 2 + 1, n // 2))).cumsum(0).cumsum(1)
    return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]) / float(n * n)


def verify_reflectivity(m):
    """compară variantele de prognoză a reflectivității cu observația de acum; cumulează scorurile în verif_z.json"""
    p = os.path.join(CACHE, "verif_z.json")
    try:
        V = json.load(open(p, encoding="utf-8"))
    except Exception:
        V = {"since": m, "cases": {}, "s": {}}
    zo = load_comp(m, "z")
    if zo is None:
        return V
    obs = zo[PSL].astype(np.float64)
    t = ts_time(m + "0000")
    for lead in ZV_LEADS:
        issue = (t - timedelta(minutes=lead)).strftime("%Y%m%d%H%M")
        key = "%s+%d" % (issue, lead)
        if key in V["cases"]:
            continue
        fcs = {}
        for v in "ABL":
            q = os.path.join(CACHE, "fcz%s_%s_%03d.npy" % (v, issue, lead))
            if os.path.exists(q):
                fcs[v] = np.load(q).astype(np.float64)
                if fcs[v].shape != INSIDE.shape:
                    fcs = {}
                    break
        zp = load_comp(issue, "z")
        if len(fcs) < 3 or zp is None:
            continue
        fcs["P"] = zp[PSL].astype(np.float64)
        ok = INSIDE & np.isfinite(obs)
        for F in fcs.values():
            ok &= np.isfinite(F)
        if (ok & (obs >= 20)).sum() < 200:
            continue
        V["cases"][key] = 1
        Rr = V.setdefault("r", {})
        for v in Rr:                                       # memoria recentă: scade cu fiecare caz nou
            for c in Rr[v].get(str(lead), {}).values():
                for i in range(5):
                    c[i] *= ZV_DECAY
        rn = V.setdefault("rn", {})
        rn[str(lead)] = rn.get(str(lead), 0.0) * ZV_DECAY + 1.0       # numărul (ponderat) de cazuri recente
        for v, F in fcs.items():
            S = V["s"].setdefault(v, {}).setdefault(str(lead), {})
            Sr = Rr.setdefault(v, {}).setdefault(str(lead), {})
            for thr in ZV_THR:
                o = ok & (obs >= thr); f = ok & (F >= thr)
                c = S.setdefault(str(thr), [0, 0, 0, 0.0, 0.0])
                c[0] += int((o & f).sum()); c[1] += int((o & ~f).sum()); c[2] += int((~o & f).sum())
                po = _boxmean(o.astype(np.float64), ZV_FSS_N)[ok]; pf = _boxmean(f.astype(np.float64), ZV_FSS_N)[ok]
                c[3] += float(((pf - po) ** 2).sum()); c[4] += float((pf ** 2 + po ** 2).sum())
                cr = Sr.setdefault(str(thr), [0.0, 0.0, 0.0, 0.0, 0.0])
                cr[0] += int((o & f).sum()); cr[1] += int((o & ~f).sum()); cr[2] += int((~o & f).sum())
                cr[3] += float(((pf - po) ** 2).sum()); cr[4] += float((pf ** 2 + po ** 2).sum())
    V["cases"] = {k: 1 for k in sorted(V["cases"])[-2000:]}
    json.dump(V, open(p, "w", encoding="utf-8"))
    return V


def zverif_summary(V):
    names = {"A": "S-PROG pe dBZ", "B": "intensitate→dBZ (anterioară)", "L": "extrapolare simplă", "P": "persistență"}
    out = []
    for lead in ZV_LEADS:
        parts = []
        for v in "ABLP":
            S = V.get("s", {}).get(v, {}).get(str(lead))
            if not S:
                continue
            seg = []
            for thr in ZV_THR:
                h, mi, fa, num, den = S[str(thr)]
                csi = h / (h + mi + fa) if h + mi + fa else float("nan")
                fss = 1 - num / den if den else float("nan")
                seg.append("%d dBZ CSI %.2f FSS %.2f" % (thr, csi, fss))
            parts.append("%s: %s" % (names[v], ", ".join(seg)))
        if parts:
            out.append("+%d min — " % lead + " | ".join(parts))
    return out


def save_forecasts(m, fc):
    for lead in (60, 120):
        np.save(os.path.join(CACHE, "fc_%s_%03d.npy" % (m, lead)), fc[lead // NC_DT - 1][PSL].astype(np.float16))
    lim = (ts_time(m + "0000") - timedelta(minutes=COMP_KEEP_MIN)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"fc_(\d{12})_\d{3}\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


# =====================================================================================================
# PROGNOZA +2 … +6 ORE, CA INCA (Haiden et al. 2011, Wea. Forecasting 26, 166–183; Kann & Haiden 2011):
#   - componenta radar: translația (extrapolarea lagrangiană) a câmpului de intensitate de acum, pe câmpul de
#     deplasare TREC, continuată până la +6 h;
#   - componenta model: precipitațiile ALADIN 2,3 km (rularea cea mai nouă disponibilă), intensitatea medie a
#     intervalului de ieșire, interpolată pe grila radar;
#   - îmbinarea cu funcția de ponderare predefinită din INCA: până la +2 h doar prognoza radar (cea de pe pagină),
#     apoi ponderea modelului crește liniar de la 0 la +2 h la 1 la +6 h. Unde radarul nu vede, doar modelul.
#   - verificare separată, la +3, +4 și +6 h, pentru îmbinare, extrapolare și model singur (CSI și FSS, ca mai sus),
#     ca ponderile să poată fi ajustate după scoruri (Haiden & Pistotnik 2007, ponderare adaptivă).
# =====================================================================================================
EXT_LEADS = tuple(range(150, 361, 30))
RUN_T0 = time.time()                                # începutul rulării (pentru bugetul de timp)
EXT_T0, EXT_T1 = 120.0, 360.0                     # INCA: model 0 % la +2 h, 100 % la +6 h
EXT_VLEADS = (180, 240, 360)
NWP_LOCAL = [os.path.join(os.path.dirname(HERE), "HartiAladin4", "data")]
NWP_URL = os.environ.get("ALADIN_DATA_URL", "https://ionutbordeianu.github.io/harti-aladin/data/")
_NWP = {}


def _nwp_text(rel):
    for d in NWP_LOCAL:
        p = os.path.join(d, *rel.split("/"))
        if os.path.exists(p):
            return open(p, encoding="utf-8").read()
    req = urllib.request.Request(NWP_URL + rel, headers={"User-Agent": "HartiMeteo/2.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def _unpack_med(d, h, w):
    """inversul codării paginilor de model (predictor MED / LOCO-I pe întregi, zigzag pe 16 biți, gzip)"""
    b = np.frombuffer(gzip.decompress(base64.b64decode(d)), np.uint8)
    n = h * w
    z = b[:n].astype(np.int64) | (b[n:2 * n].astype(np.int64) << 8)
    r = ((z >> 1) ^ -(z & 1)).reshape(h, w)
    x = np.zeros((h, w), np.int64)
    x[0, :] = np.cumsum(r[0, :]); x[:, 0] = np.cumsum(r[:, 0]); x[0, 0] = r[0, 0]
    for s in range(2, h + w - 1):                 # pe diagonale: fiecare punct depinde doar de diagonalele anterioare
        i = np.arange(max(1, s - w + 1), min(h - 1, s - 1) + 1)
        j = s - i
        a = x[i, j - 1]; bb = x[i - 1, j]; c = x[i - 1, j - 1]
        mx = np.maximum(a, bb); mn = np.minimum(a, bb)
        x[i, j] = r[i, j] + np.where(c >= mx, mn, np.where(c <= mn, mx, a + bb - c))
    return x


def nwp_run(t):
    """rularea ALADIN cea mai nouă care acoperă intervalul t … t+6 h (din runs.js)"""
    runs = json.loads(_nwp_text("runs.js").split("=", 1)[1].rstrip().rstrip(";"))
    for r in runs:
        base = datetime.strptime(r["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        if base <= t and base + timedelta(hours=r.get("h1", 72)) >= t + timedelta(minutes=EXT_T1):
            if r["run"] not in _NWP:
                meta = json.loads(_nwp_text(r["run"] + "/meta.js").split("=", 1)[1].rstrip().rstrip(";"))
                g = meta["grid"]
                _NWP[r["run"]] = {"meta": meta, "base": base, "h": {},
                                  "fj": (GLAT[PSL] - g["lat0"]) / g["dlat"], "fi": (GLON[PSL] - g["lon0"]) / g["dlon"]}
            return r["run"]
    return None


def nwp_rate(run, t):
    """intensitatea medie (mm/h) a intervalului de ieșire al modelului care conține momentul t, pe fereastra paginii"""
    R = _NWP[run]; meta = R["meta"]; g = meta["grid"]
    lt = (t - R["base"]).total_seconds() / 3600.0
    for (a, b), h in zip(meta["pint"], meta["hours"]):
        if a <= lt < b:
            if h not in R["h"]:
                o = json.loads(_nwp_text("%s/h%02d.js" % (meta["run"], h)).split("=", 2)[2].rstrip().rstrip(";"))
                f = o["f"]["prectot"]
                P = (_unpack_med(f["d"], g["h"], g["w"]) + f["k0"]) * f["st"]
                R["h"][h] = np.maximum(bilinear(P / float(b - a), R["fj"], R["fi"]), 0.0).astype(np.float32)
            return R["h"][h]
    return None


def sl_origins(mot, leads, dt_min=NC_DT):
    """originile schemei semi-lagrangiene înapoi doar pentru termenele cerute (minute), fără a păstra toți pașii"""
    U = mot["u"] * dt_min / 60.0; V = -mot["v"] * dt_min / 60.0
    Y, X = np.meshgrid(np.arange(GH, dtype=np.float64), np.arange(GW, dtype=np.float64), indexing="ij")
    dy1, dx1 = -V, -U
    for _ in range(2):
        my, mx = Y + dy1 / 2, X + dx1 / 2
        dy1 = -bilinear(V, my, mx, edge=True); dx1 = -bilinear(U, my, mx, edge=True)
    out = {}; Dy = Dx = None
    want = {L // dt_min: L for L in leads}
    for n in range(1, max(want) + 1):
        if n == 1:
            Dy, Dx = dy1.copy(), dx1.copy()
        else:
            Dy = dy1 + bilinear(Dy, Y + dy1, X + dx1, edge=True)
            Dx = dx1 + bilinear(Dx, Y + dy1, X + dx1, edge=True)
        if n in want:
            out[want[n]] = (Y + Dy, X + Dx)
    return out


def inca_weight(lead):
    return min(max((lead - EXT_T0) / (EXT_T1 - EXT_T0), 0.0), 1.0)


def inca_extension(m, t, nc):
    """intensitatea la +150 … +360 min pe fereastra paginii: îmbinarea INCA dintre extrapolarea radar și ALADIN;
       întoarce și componentele (pentru verificare)"""
    run = nwp_run(t)
    if not run:
        log.info("prognoza +2…+6 h: nicio rulare ALADIN nu acoperă intervalul (rămâne prognoza de 2 ore)")
        return None
    R0 = load_comp(m)
    if R0 is None:
        return None
    vis0 = np.isfinite(R0)
    mot = nc.get("mot") if nc else None
    leads = sorted(set(EXT_LEADS) | set(EXT_VLEADS))
    org = sl_origins(mot, leads) if mot else None
    out = {"run": run, "f": {}, "ext": {}, "nwp": {}, "w": {}}
    for L in leads:
        N = nwp_rate(run, t + timedelta(minutes=L))
        if N is None:
            return None
        if org is not None:
            oy, ox = org[L]
            E = bilinear(np.where(vis0, R0, np.nan), oy, ox)[PSL]
        else:                                     # fără deplasare (prea puține ecouri): radarul spune „nimic” unde vede
            E = np.where(vis0, np.nan_to_num(R0), np.nan)[PSL]
        w = inca_weight(L)
        # unde extrapolarea nu are date (originea e în afara hărții sau a radarelor) nu se pune bloc de model:
        # 08.12.2026 umplerea 100 % cu ALADIN dădea în vestul Banatului un dreptunghi de ploaie cu margini drepte.
        # Ca în pysteps/STEPS (Seed et al. 2013): ponderea radarului scade lin spre marginea zonei cu date
        # (0 la margine, 1 la ≥ ~30 km înăuntru), iar în afara ei câmpul rămâne „fără date” până când modelul
        # are oricum pondere majoritară (w ≥ 0,5); astfel nu apar margini drepte nici în interior, nici la frontieră.
        from scipy.ndimage import distance_transform_edt
        ok = np.isfinite(E)
        A = np.clip(distance_transform_edt(ok) / 30.0, 0.0, 1.0)
        wr = (1 - w) * A
        F = np.where(ok, wr * np.nan_to_num(E) + (1 - wr) * N, N if w >= 0.5 else np.nan)
        out["f"][L] = F.astype(np.float32); out["ext"][L] = E.astype(np.float32); out["nwp"][L] = N; out["w"][L] = round(w, 3)
    meta = _NWP[run]["meta"]
    log.info("prognoza +2…+6 h (INCA): ALADIN %s UTC (actualizată %s), ponderea modelului %s", run,
             meta.get("updated", "?"), ", ".join("+%dh%02d %.0f%%" % (L // 60, L % 60, 100 * out["w"][L]) for L in EXT_LEADS))
    return out


_ZR = None      # relația intensitate → reflectivitate din imaginea radar de acum (potrivirea probabilităților)


def zr_pmm(R, Z):
    """relația Z–R a imaginii de acum prin potrivirea distribuțiilor (window probability matching, Rosenfeld et al.
       1993, J. Appl. Meteor. 32): cuantilele intensității ↔ cuantilele reflectivității pe pixelii cu ecou. Iarna
       (ninsoare, strat de topire) diferă mult de Marshall–Palmer pentru ploaie; 11.12.2026 reflectivitatea
       prognozată după +2 h (din intensitate, cu Marshall–Palmer) avea jumătate din aria cu ≥ 20 dBZ de la +120 min"""
    R = np.asarray(R, np.float64); Z = np.asarray(Z, np.float64)
    m = np.isfinite(R) & (R >= 0.1) & np.isfinite(Z)
    if m.sum() < 2000:
        return None
    q = np.linspace(0.0, 1.0, 201)
    rq = np.maximum.accumulate(np.quantile(R[m], q)); zq = np.maximum.accumulate(np.quantile(Z[m], q))
    return rq, zq


def ext_dbz(R):
    """reflectivitatea echivalentă a intensității: relația Z–R a imaginii radar de acum (zr_pmm) când există, altfel
       Marshall & Palmer (1948, Z = 200 R^1,6); în afara cuantilelor, panta Marshall–Palmer (16 dB pe decadă);
       sub 0,1 mm/h = fără ecou"""
    R = np.asarray(R, np.float64)
    Rc = np.maximum(R, 0.1)
    if _ZR is not None:
        rq, zq = _ZR
        z = np.interp(Rc, rq, zq)
        z = np.where(Rc > rq[-1], zq[-1] + 16.0 * np.log10(Rc / rq[-1]), z)
        z = np.where(Rc < rq[0], zq[0] + 16.0 * np.log10(Rc / rq[0]), z)
    else:
        z = 10 * np.log10(200.0 * Rc ** 1.6)
    return np.where(np.isfinite(R), np.where(R >= 0.1, z, -np.inf), np.nan).astype(np.float32)


def save_ext_forecasts(m, ext):
    """la fiecare jumătate de oră: îmbinarea, extrapolarea și modelul la +3, +4, +6 h, pentru verificare"""
    if m[-2:] not in ("00", "30"):
        return
    for L in EXT_VLEADS:
        for v, F in (("I", ext["f"][L]), ("E", ext["ext"][L]), ("N", ext["nwp"][L])):
            np.save(os.path.join(CACHE, "fx%s_%s_%03d.npy" % (v, m, L)), np.asarray(F, np.float32).astype(np.float16))
    lim = (ts_time(m + "0000") - timedelta(minutes=EXT_T1 + 30)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"fx[IEN]_(\d{12})_\d{3}\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


def verify_ext(m, R_obs):
    """verificarea prognozelor +3/+4/+6 h emise la :00/:30: CSI la 0,5 mm/h, FSS (9 km) la 0,5 și 2 mm/h, în cerc;
       cumulat (și cu memorie recentă, ca la reflectivitate) în verif_ext.json"""
    p = os.path.join(CACHE, "verif_ext.json")
    try:
        V = json.load(open(p, encoding="utf-8"))
    except Exception:
        V = {"s": {}, "r": {}, "rn": {}, "n": 0, "since": m}
    if m[-2:] not in ("00", "30"):
        return V
    t = ts_time(m + "0000")
    obs = R_obs[PSL]
    done = False
    for L in EXT_VLEADS:
        issue = (t - timedelta(minutes=L)).strftime("%Y%m%d%H%M")
        fs = {v: os.path.join(CACHE, "fx%s_%s_%03d.npy" % (v, issue, L)) for v in "IEN"}
        if not all(os.path.exists(f) for f in fs.values()):
            continue
        F = {v: np.load(f).astype(np.float32) for v, f in fs.items()}
        if any(a.shape != INSIDE.shape for a in F.values()):
            continue
        ok = INSIDE & np.isfinite(obs) & np.isfinite(F["I"]) & np.isfinite(F["N"])
        if ok.sum() < 1000 or not (np.nan_to_num(obs[ok]) >= 0.5).any() and not any((np.nan_to_num(F[v][ok]) >= 0.5).any() for v in "IN"):
            continue
        F["E"] = np.where(np.isfinite(F["E"]), F["E"], 0.0)          # extrapolarea nu are nimic unde radarul n-a văzut
        rn = V["rn"].get(str(L), 0.0) * ZV_DECAY + 1.0; V["rn"][str(L)] = rn
        for v in "IEN":
            for thr in (0.5, 2.0):
                o = (np.nan_to_num(obs) >= thr) & ok; f = (np.nan_to_num(F[v]) >= thr) & ok
                po = _boxmean(o.astype(np.float64), ZV_FSS_N); pf = _boxmean(f.astype(np.float64), ZV_FSS_N)
                a = [int((o & f).sum()), int((o & ~f).sum()), int((~o & f).sum()), float(((pf - po) ** 2)[ok].sum()), float((pf ** 2 + po ** 2)[ok].sum())]
                for key, dec in (("s", 1.0), ("r", ZV_DECAY)):
                    c = V[key].setdefault(v, {}).setdefault(str(L), {}).setdefault(str(thr), [0.0] * 5)
                    for i in range(5):
                        c[i] = c[i] * dec + a[i]
        done = True
    if done:
        V["n"] = V.get("n", 0) + 1
        json.dump(V, open(p, "w", encoding="utf-8"))
        names = {"I": "îmbinare INCA", "E": "extrapolare", "N": "ALADIN singur"}
        for L in EXT_VLEADS:
            parts = []
            for v in "IEN":
                S = V["s"].get(v, {}).get(str(L))
                if not S:
                    continue
                seg = []
                for thr in ("0.5", "2.0"):
                    h, mi, fa, num, den = S[thr]
                    seg.append("%s mm/h CSI %.2f FSS %.2f" % (thr.replace(".", ","), h / (h + mi + fa) if h + mi + fa else float("nan"), 1 - num / den if den else float("nan")))
                parts.append("%s: %s" % (names[v], ", ".join(seg)))
            if parts:
                log.info("verificare +%d h (%d cazuri din %s): %s", L // 60, V["n"], V["since"], " | ".join(parts))
    return V


# =====================================================================================================
# PROGNOZA 0–6 h „FĂRĂ CUSĂTURĂ” A PRECIPITAȚIILOR (ca SINFONY / DWD și blending-ul STEPS):
#   - ansamblu multi-model: ALADIN, ALARO, ICON-EU, ECMWF (ultimele rulări de pe paginile de model);
#   - fiecare model e calibrat pe radarul de acum:
#       * corecția de poziție (fază): deplasarea model→radar găsită prin corelație pe ferestre (TREC) și aplicată
#         câmpurilor de model la toate termenele (Atencia et al. 2010, J. Hydrometeor. 11; Brewster et al. 2015);
#       * corecția de amplitudine: potrivirea distribuției (probability / CDF matching, ca în STEPS și pysteps;
#         Imhoff et al. 2023, QJRMS 149) față de radar, care se estompează cu termenul spre factorul mediu
#         model/observație verificat (modelele supraestimează aria precipitațiilor);
#   - modelele sunt mediate cu ponderi invers proporționale cu eroarea lor verificată;
#   - îmbinarea cu extrapolarea radar la fiecare termen are ponderea optimă pentru erori independente,
#     w_model = MSE_extrapolare / (MSE_extrapolare + MSE_model), din erorile FSS (Roberts & Lean 2008) cumulate
#     zilnic (ca ponderile pe termen din STEPS, Bowler et al. 2006, și din blending-ul INTENSE / SINFONY);
#     până se strâng cazurile: punctul de egalitate la +1 h 30 min, cât a găsit DWD (Blahak et al., EMS 2025).
# =====================================================================================================
SM_MODELS = (("ALADIN", "HartiAladin4", "https://ionutbordeianu.github.io/harti-aladin/data/"),
             ("ALARO", "HartiALARO4", "https://ionutbordeianu.github.io/harti-meteo/data/"),
             ("ICON", "HartiICON", "https://ionutbordeianu.github.io/harti-icon/data/"),
             ("ECMWF", "HartiECMWF", "https://ionutbordeianu.github.io/harti-ecmwf/data/"))
SM_NCL = tuple(range(NC_DT, 121, NC_DT))
SM_VLEADS = (30, 60, 120, 180, 240, 360)
SM_X50 = 90.0                    # termenul (min) cu ponderi egale, până la verificare (DWD: 1–1,5 h)
SM_TAU = 180.0                   # min: estomparea potrivirii distribuției spre factorul mediu
SM_FCLIM = 0.6                   # factorul model→observație inițial (verificarea pe 24–27.11: 0,09 / 0,155 mm/h)
SM_MIN = 8.0                     # cazuri recente (ponderate) cerute pentru ponderile din verificare
SM_THR = (0.1, 0.5, 2.0)
SM_FSS_N = 5                     # vecinătatea FSS pe grila de verificare de 2 km (10 km)
SM_DMAX = 60.0                   # km: corecția de poziție maximă
_SMR = {}                        # (model, rulare) → meta + câmpuri citite
# modelele IMGW (19.12.2026), în probă: grila comună de 2,3 km publicată de imgw.py din hărțile-imagine IMGW (pentru
# fiecare oră doar CLASA precipitațiilor). Se citește mijlocul clasei și trece prin aceeași corecție de poziție și
# potrivire a distribuției pe radarul de acum ca celelalte modele (deci valoarea clasei nu intră direct). Ponderea e 0
# până când verificarea lor (FSS la 0,1 și 0,5 mm/h — praguri care sunt chiar limite de clasă) arată o eroare cel mult
# egală cu media modelelor principale la aceleași termene; până atunci sunt doar verificate. Nu intră în riscurile
# 0–6 h (temperatură, rafală) și nici în „modelele brute”.
IMGW_SM = (("ALARO IMGW", "alaro4k0"), ("AROME IMGW", "arome2k0"), ("ICON IMGW", "icon2k5"))
IMGW_URL = "https://ionutbordeianu.github.io/harti-observatii/imgw/grila/"
IMGW_MID = np.array([0, .15, .35, .75, 1.5, 3.5, 7.5, 12.5, 22.5, 30.0], np.float32)   # mm/h, clasele 0 … 9
_IMGW = {}


def _imgw_grid(code):
    """grila IMGW a modelului (citită o dată pe rulare a scriptului): antet, planuri de coduri, ora → index"""
    if code in _IMGW:
        return _IMGW[code]
    req = urllib.request.Request(IMGW_URL + code + ".bin?t=%d" % time.time(), headers={"User-Agent": "HartiMeteo/2.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = gzip.decompress(r.read())
    k = raw.index(b"\n")
    head = json.loads(raw[:k])
    lat0, lon0, dlat, dlon, ny, nx = head["grid"]
    planes = np.frombuffer(raw[k + 1:], np.uint8).reshape(len(head["hours"]), ny, nx)
    G = {"head": head, "planes": planes, "h": {}, "rate": {},
         "idx": {datetime.strptime(x["valid"], "%Y%m%d%H").replace(tzinfo=timezone.utc): n for n, x in enumerate(head["hours"])},
         "fj": (GLAT[PSL] - lat0) / dlat, "fi": (GLON[PSL] - lon0) / dlon}
    _IMGW[code] = G
    return G


def imgw_rate(x, t):
    """intensitatea IMGW (mm/h, mijlocul clasei) a orei care conține t, pe fereastra paginii; None dacă ora lipsește.
       Aceeași convenție ca sm_rate: ora etichetată V acoperă [V − 1 h, V)."""
    G = x["G"]
    hv = t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if hv in G["rate"]:
        return G["rate"][hv]
    n = G["idx"].get(hv)
    if n is None:
        G["rate"][hv] = None
        return None
    c = G["planes"][n].astype(np.int64)
    mm = np.where(c == 255, np.nan, np.where(c == 0, 0.0, IMGW_MID[c % 10])).astype(np.float32)
    F = np.maximum(bilinear(mm, G["fj"], G["fi"]), 0.0).astype(np.float32)
    G["rate"][hv] = F
    return F


def imgw_models(t, R0, Vis):
    """modelele IMGW care acoperă ora de acum, calibrate pe radar ca celelalte (poziție + distribuție)"""
    out = []
    for name, code in IMGW_SM:
        try:
            G = _imgw_grid(code)
            x = {"name": name, "imgw": True, "G": G, "lag": 0, "k": ("imgw", code)}
            N0 = imgw_rate(x, t)
            if N0 is None or not np.isfinite(N0).any():
                continue
            Vm = Vis & np.isfinite(N0)
            x["ph"] = sm_phase(N0, R0, Vm)
            x["Q"] = sm_qmap(sm_shift(N0, x["ph"]), R0, Vm)
            runs = sorted({h["run"] for h in G["head"]["hours"]})
            x["lab"] = "%s %s.%s %s UTC" % (name, runs[-1][6:8], runs[-1][4:6], runs[-1][8:10])
            out.append(x)
        except Exception as e:
            log.info("prognoza 0–6 h: %s nu poate fi folosit (%s)", name, e)
    return out


def mg_imgw_weights(V, inames, mains, now, mwsrc):
    """ponderea modelelor IMGW (în probă): 1/eroare, ca la celelalte, DOAR dacă eroarea lor verificată (media pe
       termenele verificate) e cel mult media erorilor modelelor principale la aceleași termene; altfel 0"""
    stat = {}
    if not inames:
        return (lambda n, L: 0.0), stat
    if str(mwsrc).startswith("egale"):
        return (lambda n, L: 0.0), {n: "pondere 0: modelele principale nu au încă verificare" for n in inames}
    cm = [mg_curve(V, "m" + n, now) for n in mains]
    cm = [c for c in cm if c is not None]
    ok = {}
    for n in inames:
        c = mg_curve(V, "m" + n, now)
        if c is None or not cm:
            stat[n] = "pondere 0: verificare insuficientă (în probă)"
            continue
        ei = float(np.mean(c[1]))
        em = float(np.mean([np.mean([np.interp(L, m[0], m[1]) for L in c[0]]) for m in cm]))
        if ei <= em:
            ok[n] = c
            stat[n] = "folosit: eroare %.3f ≤ media modelelor %.3f" % (ei, em)
        else:
            stat[n] = "pondere 0: eroare %.3f > media modelelor %.3f" % (ei, em)

    def f(n, L):
        if n not in ok:
            return 0.0
        return 1.0 / max(float(np.interp(L, ok[n][0], ok[n][1])), 1e-3)
    return f, stat


# PRECIPITAȚIILE 0–8 h ÎN STILUL MERGE (IMGW-PIB, sistemul SEiNO; Szturc, Jurczyk, Ośródka și al., 2018,
# Meteorology Hydrology and Water Management 6(1)): îmbinarea de mai sus, extinsă la +8 h la rulările de la :00 și
# :30, cu ponderea fiecărui model pe fiecare termen din scorurile ultimelor ore (modulul METRICS: F = Σ Wi(t)·Fi(t) /
# Σ Wi(t)) și cu indicele de calitate al rezultatului, media ponderată a calității surselor (formula 6 din articol).
MG_FAR = (390, 420, 450, 480)    # termenele de după +6 h (doar la :00 și :30, pentru pagina „Precipitații 0–8 h”)
MG_VLEADS = (480,)               # verificarea în plus, la +8 h
SM_VALL = SM_VLEADS + MG_VLEADS
MG_WIN_H = 12.0                  # fereastra scorurilor pentru ponderi: ultimele 12 ore (24 de verificări la 30 min)
MG_WIN_MIN = 8                   # cazuri cu precipitații cerute în fereastră; altfel memoria cumulată
MG_WL = (120, 180, 240, 360, 480)  # termenele verificate din care se iau ponderile modelelor
MG_OUTL = tuple(range(10, 121, 10)) + tuple(range(150, 481, 30))
MG_QL = tuple(range(30, 481, 30))
MG_ACC = (60, 180, 360, 480)


def mg_mse(V, var, L, now=None):
    """eroarea fracțiilor (1 − FSS, pragurile 0,1 și 0,5 mm/h) a variantei var la termenul L și sursa ei: ultimele 12 ore
       (≥ 8 cazuri cu precipitații), altfel memoria cumulată (sm_mse), altfel None"""
    if now is not None:
        lim = (now - timedelta(hours=MG_WIN_H)).strftime("%Y%m%d%H%M")
        E = [e for e in V.get("w", {}).get(var, {}).get(str(L), []) if e[0] >= lim]
        if len(E) >= MG_WIN_MIN:
            den = sum(e[2] for e in E)
            if den > 0:
                return sum(e[1] for e in E) / den, "ultimele 12 ore (%d cazuri)" % len(E)
    x = sm_mse(V, var, L)
    return (x, "memoria scorurilor") if x is not None else (None, None)


def mg_curve(V, var, now, leads=MG_WL):
    """(termene, erori) verificate ale variantei var; None dacă sunt sub 2 puncte"""
    xs, ys, src = [], [], set()
    for L in leads:
        e, s_ = mg_mse(V, var, L, now)
        if e is not None:
            xs.append(L); ys.append(e); src.add(s_.split(" (")[0])
    return (xs, ys, src) if len(xs) >= 2 else None


def mg_model_weights(V, names, now):
    """ponderea fiecărui model pe fiecare termen (Wi(t) din MERGE): invers proporțională cu eroarea lui verificată la
       acel termen (interpolată între termenele verificate); egale până când fiecare model are cel puțin 2 termene verificate"""
    cur = {n: mg_curve(V, "m" + n, now) for n in names}
    if not names or any(c is None for c in cur.values()):
        return (lambda n, L: 1.0), "egale (verificare insuficientă)", None
    def f(n, L):
        xs, ys, _ = cur[n]
        return 1.0 / max(float(np.interp(L, xs, ys)), 1e-3)
    src = " + ".join(sorted({x for c in cur.values() for x in c[2]}))
    return f, src, {n: [cur[n][0], [round(1 - y, 3) for y in cur[n][1]]] for n in names}


def mg_fss_at(V, var, L, now):
    """FSS-ul verificat al variantei var la termenul L (interpolat între termenele verificate), sau None"""
    c = mg_curve(V, var, now, leads=SM_VALL)
    if c is None:
        return None
    return 1.0 - float(np.interp(L, c[0], c[1]))


SM_LAGN = 2                      # rulări folosite din fiecare model (cea mai nouă + cea dinainte)
SM_LAGW = 0.5                    # ponderea rulării anterioare față de cea nouă


def _sm_text(mi, rel, sub="data", ver=""):
    """sub = "data" (rulările lungi, publicate) sau "scurt" (rulările intermediare, doar pe acest calculator)"""
    name, d, url = SM_MODELS[mi]
    p = os.path.join(os.path.dirname(HERE), d, sub, *rel.split("/"))
    if os.path.exists(p):
        return open(p, encoding="utf-8").read()
    if sub != "data":
        raise FileNotFoundError(p)
    req = urllib.request.Request(url + rel + ver, headers={"User-Agent": "HartiMeteo/2.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def sm_runs(mi, t):
    """rulările modelului mi care acoperă t … t+6 h, cele mai noi primele (cel mult SM_LAGN): și cele lungi (00/12 UTC),
       și cele intermediare (ICON-EU la 3 ore, ECMWF și ALADIN la 06/18 UTC) — ansamblu decalat în timp"""
    cand = []
    for sub in ("data", "scurt"):
        try:
            runs = json.loads(_sm_text(mi, "runs.js", sub).split("=", 1)[1].rstrip().rstrip(";"))
        except Exception as e:
            if sub == "data":
                log.info("prognoza 0–6 h: lista rulărilor %s nu poate fi citită (%s)", SM_MODELS[mi][0], e)
            continue
        cand += [(r, sub) for r in runs]
    keys = []
    for r, sub in sorted(cand, key=lambda x: x[0]["run"], reverse=True):
        base = datetime.strptime(r["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        if not (base + timedelta(hours=max(r.get("h0", 1) - 1, 0)) <= t and base + timedelta(hours=r.get("h1", 72)) >= t + timedelta(minutes=EXT_T1)):
            continue
        k = (mi, r["run"], sub)
        if any(k2[1] == k[1] for k2 in keys):
            continue
        if k not in _SMR or _SMR[k]["upd"] != r.get("updated", "?"):      # rulare nouă sau publicată din nou: câmpurile din memorie se iau de la capăt
            try:
                meta = json.loads(_sm_text(mi, r["run"] + "/meta.js", sub, **({"ver": sm_ver(mi, r)} if sm_ver(mi, r) else {})).split("=", 1)[1].rstrip().rstrip(";"))
            except Exception as e:
                log.info("prognoza 0–6 h: %s %s nu poate fi citit (%s)", SM_MODELS[mi][0], r["run"], e)
                continue
            g = meta["grid"]
            _SMR[k] = {"meta": meta, "base": base, "h": {}, "upd": r.get("updated", "?"),
                       "fj": (GLAT[PSL] - g["lat0"]) / g["dlat"], "fi": (GLON[PSL] - g["lon0"]) / g["dlon"]}
        keys.append(k)
        if len(keys) >= SM_LAGN:
            break
    return keys


def sm_interval(meta, lt):
    """(ora fișierului, ora de scăzut sau None, durata) pentru intervalul de precipitații care conține termenul lt (ore). Rulările ALARO cu
       ploaia cumulată de la începutul rulării au intervalele (0,1], (0,2] …: cantitatea orei e diferența a două termene, nu cumulul
       împărțit la toate orele scurse"""
    ant = None
    for (a, b), h in zip(meta["pint"], meta["hours"]):
        cumul = ant is not None and a == ant[0] and b > ant[1]
        a1 = ant[1] if cumul else a
        if a1 <= lt < b:
            return h, (ant[2] if cumul else None), float(b - a1)
        ant = (a, b, h)
    return None


def sm_set(mi, meta):
    """ALARO: sufixul care leagă un câmp de ploaie păstrat pe disc de setul din care vine. Aceeași rulare poate fi publicată din nou, în alt
       format (6: cumul rafinat, 7: ore rafinate) sau cu alte date; fiecare publicare are fișierele ei. Celelalte modele rămân cum erau"""
    return "_ora_f%s_%s" % (meta.get("format", 0), re.sub(r"\D", "", str(meta.get("updated", ""))) or "0") if SM_MODELS[mi][0] == "ALARO" else ""


def sm_ver(mi, meta):
    """ALARO: versiunea publicării, pentru adresa fișierelor (ca să nu vină din cache-ul altei publicări)"""
    return "?r=%s-%s" % (meta.get("format", 0), re.sub(r"\D", "", str(meta.get("updated", "")))) if SM_MODELS[mi][0] == "ALARO" else ""


def set_comun(meta, h, o):
    """fișierul orei h (obiectul întreg) trebuie să vină din aceeași publicare cu meta.js: același „rev”, iar la paginile fără rev același interval
       de precipitații. Altfel ridică ValueError: datele din publicări diferite nu se amestecă"""
    f = (o.get("f") or {}).get("prectot") or {}; q = [float(x) for x in meta["pint"][meta["hours"].index(h)]]
    if o.get("rev") != meta.get("rev"):
        raise ValueError("ALARO +%d h: fișierul e din altă publicare (%s) decât meta.js (%s)" % (h, o.get("rev"), meta.get("rev")))
    if "p1" in f and [float(f["p1"]), float(f["p2"])] != q or f and "p1" not in f and meta.get("format", 0) >= 7:
        raise ValueError("ALARO +%d h: intervalul din fișier (%s–%s) nu este cel din meta.js (%g–%g)" % (h, f.get("p1"), f.get("p2"), *q))


def sm_verifica(mi, meta, h, o):
    if SM_MODELS[mi][0] == "ALARO":
        set_comun(meta, h, o)
    return o["f"]


def sm_rate(k, t):
    """intensitatea medie (mm/h) a intervalului de ieșire care conține t, pe fereastra paginii (NaN în afara modelului);
       câmpurile decodate se păstrează pe disc (radar_cache/nwp_*), ca rulările următoare să nu le decodeze din nou"""
    mi, run, sub = k
    R = _SMR[k]; meta = R["meta"]; g = meta["grid"]
    x = sm_interval(meta, (t - R["base"]).total_seconds() / 3600.0)
    if x is None:
        return None
    h, h0, ore = x
    if h not in R["h"]:
        p = os.path.join(CACHE, "nwp_%s_%s_h%03d%s.npy" % (SM_MODELS[mi][0], run, h, sm_set(mi, meta)))
        F = np.load(p).astype(np.float32) if os.path.exists(p) else None
        if F is not None and F.shape == (PH, PW):                    # (câmp decupat pe fereastra de acum)
            R["h"][h] = F
        else:
            def camp(hh):
                f = sm_verifica(mi, meta, hh, json.loads(_sm_text(mi, "%s/h%02d.js" % (run, hh), sub, sm_ver(mi, meta)).split("=", 2)[2].rstrip().rstrip(";")))["prectot"]
                return (_unpack_med(f["d"], g["h"], g["w"]) + f["k0"]) * f["st"]
            P = camp(h) if h0 is None else np.maximum(camp(h) - camp(h0), 0.0)
            F = np.maximum(bilinear(P / ore, R["fj"], R["fi"]), 0.0).astype(np.float32)
            R["h"][h] = F
            np.save(p, F.astype(np.float16))
    return R["h"][h]


def sm_cleanup(keep):
    """șterge câmpurile de model decodate ale rulărilor care nu mai sunt folosite"""
    for nm in os.listdir(CACHE):
        mm = re.match(r"nwp_([A-Za-z]+)_(\d{10})_h\d{3}(?:_\w+)?\.npy$", nm)
        if mm and (mm.group(1), mm.group(2)) not in keep:
            try:
                os.remove(os.path.join(CACHE, nm))
            except OSError:
                pass


def _down4(a):
    H, W = a.shape[0] // 4 * 4, a.shape[1] // 4 * 4
    return a[:H, :W].reshape(H // 4, 4, W // 4, 4).mean((1, 3))


def _corr(a, b):
    a = a - a.mean(); b = b - b.mean()
    d = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    return float((a * b).sum()) / d if d > 0 else 0.0


def sm_phase(N0, R0, V):
    """deplasarea (rânduri, coloane, la 1 km) care aduce modelul peste radar, sau None
       (TREC pe 4 km, ferestre de 64 km, căutare ±48 km; acceptată doar dacă mărește corelația întregului câmp)"""
    wn = (np.nan_to_num(N0) >= 0.1) & V; wr = (np.nan_to_num(R0) >= 0.1) & V
    if wn.sum() < 1500 or wr.sum() < 1500:
        return None
    a = np.where(V, to_dbr(np.nan_to_num(N0)), NC_ZERO); b = np.where(V, to_dbr(np.nan_to_num(R0)), NC_ZERO)
    A, B = _down4(a), _down4(b)
    Y, X, u, v, cc, ok = trec(A, B, 60.0, km=4.0, half=8, step=4, smax=12)
    if ok.sum() < 3:
        return None
    yy, xx = Y[ok] * 4.0 + 1.5, X[ok] * 4.0 + 1.5
    dxk, dyk, cw = u[ok], -v[ok], np.maximum(cc[ok], 0.05)          # km spre est / spre sud (rânduri)
    G = 8.0
    gy = np.arange(0, a.shape[0], G); gx = np.arange(0, a.shape[1], G)
    Gy, Gx = np.meshgrid(gy, gx, indexing="ij")
    d2 = (Gy.ravel()[:, None] - yy[None, :]) ** 2 + (Gx.ravel()[:, None] - xx[None, :]) ** 2
    w = np.exp(-d2 / (2 * 60.0 ** 2)) * cw[None, :]
    w0 = 0.5                                      # departe de vectori: fără corecție
    DX = ((w * dxk[None, :]).sum(1) / (w.sum(1) + w0)).reshape(Gy.shape)
    DY = ((w * dyk[None, :]).sum(1) / (w.sum(1) + w0)).reshape(Gy.shape)
    mag = np.hypot(DX, DY); s = np.minimum(1.0, SM_DMAX / np.maximum(mag, 1e-6)); DX *= s; DY *= s
    ry = np.arange(a.shape[0]) / G; rx = np.arange(a.shape[1]) / G
    Ry, Rx = ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None]
    dy = bilinear(DY, Ry, Rx, edge=True); dx = bilinear(DX, Ry, Rx, edge=True)
    Yg, Xg = np.meshgrid(np.arange(a.shape[0], dtype=np.float64), np.arange(a.shape[1], dtype=np.float64), indexing="ij")
    sh = bilinear(a, Yg - dy, Xg - dx, edge=True)
    c0, c1 = _corr(a[V], b[V]), _corr(np.where(V, sh, NC_ZERO)[V], b[V])
    if c1 <= c0 + 0.02:
        return None
    return {"dy": dy.astype(np.float32), "dx": dx.astype(np.float32), "c0": c0, "c1": c1,
            "km": float(np.average(np.hypot(dx, dy)[V], weights=(wn | wr)[V] + 1e-3))}


def sm_shift(F, ph):
    if ph is None:
        return F
    Yg, Xg = np.meshgrid(np.arange(F.shape[0], dtype=np.float64), np.arange(F.shape[1], dtype=np.float64), indexing="ij")
    return bilinear(F, Yg - ph["dy"], Xg - ph["dx"]).astype(np.float32)


def sm_qmap(Ns, R0, V):
    """potrivirea distribuției modelului (deja mutat) pe a radarului în zona văzută acum; None dacă nu e nimic de potrivit"""
    m = V & np.isfinite(Ns)
    x = np.nan_to_num(Ns[m]); y = np.nan_to_num(R0[m])
    if x.size < 5000 or ((x >= 0.1).mean() < 0.003 and (y >= 0.1).mean() < 0.003):
        return None
    q = np.linspace(0, 0.999, 401)                    # fără ultima miime: valorile izolate (ecouri parazite) nu contează
    xq = np.quantile(x, q); yq = np.quantile(y, q)
    xq = np.maximum.accumulate(xq + np.arange(q.size) * 1e-7)
    return xq, yq, float((x >= 0.1).mean()), float((y >= 0.1).mean())


def sm_apply_q(F, Q, L, fclim, tau=SM_TAU):
    """modelul calibrat la termenul L: potrivirea distribuției (cu ponderea e^(−L/τ); τ = None: păstrată la toate
       termenele) + factorul mediu"""
    G = F * fclim
    if Q is None:
        return G
    xq, yq = Q[0], Q[1]
    Fv = np.nan_to_num(F)
    M = np.interp(Fv, xq, yq)
    hi = Fv > xq[-1]                               # peste distribuția de acum: același raport, limitat la 0,2…2
    r = min(max(yq[-1] / xq[-1], 0.2), 2.0) if xq[-1] >= 0.1 else fclim
    M = np.where(hi, np.maximum(yq[-1], 0.0) + (Fv - xq[-1]) * r, M)
    a = 1.0 if tau is None else math.exp(-L / tau)
    return np.where(np.isfinite(F), a * M + (1 - a) * G, np.nan).astype(np.float32)


def _sm_load_verif():
    p = os.path.join(CACHE, "verif_sm.json")
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {"s": {}, "r": {}, "rn": {}, "n": 0, "since": None, "bias": [0.0, 0.0]}


def sm_mse(V, var, L, key="r"):
    """eroarea fracțiilor (numărătorul FSS, praguri 0,1 și 0,5 mm/h) cumulată; None dacă sunt prea puține cazuri"""
    if V["rn"].get(str(L), 0.0) < SM_MIN:
        return None
    S = V[key].get(var, {}).get(str(L))
    if not S:
        return None
    num = sum(S[t][0] for t in ("0.1", "0.5") if t in S); den = sum(S[t][1] for t in ("0.1", "0.5") if t in S)
    return num / den if den > 0 else None


def sm_weight(V, L):
    """ponderea modelului în îmbinare la termenul L (minute) și sursa ei"""
    pts = []
    for Lv in SM_VALL:
        me, mc = sm_mse(V, "E", Lv), sm_mse(V, "C", Lv)
        if me is not None and mc is not None and me + mc > 0:
            # 19.12.2026: ponderea „optimă” me/(me+mc) presupune erori independente; erorile extrapolării și ale
            # modelelor sunt corelate, iar verificarea (460 de cazuri, 27.11–19.12) a arătat îmbinarea mai slabă decât
            # modelele calibrate de la +4 h (FSS 0,45 față de 0,47–0,48). Unde eroarea verificată a îmbinării (B) e
            # cel puțin cât a modelelor calibrate, radarul nu mai aduce nimic: ponderea modelului = 1 la acel termen.
            # Cu w = 1 îmbinarea devine identică cu modelele, deci condiția rămâne îndeplinită (fără oscilație).
            mb = sm_mse(V, "B", Lv)
            pts.append((Lv, 1.0 if mb is not None and mb >= mc else me / (me + mc)))
    prior = (L / SM_X50) ** 2 / (1 + (L / SM_X50) ** 2)
    if len(pts) >= 2:
        xs = [0.0] + [p[0] for p in pts]; ys = [0.0] + [p[1] for p in pts]
        w = float(np.interp(L, xs, ys))
        if L > xs[-1]:
            w = max(w, prior)
        return min(max(w, 0.0), 1.0), "verificare"
    return prior, "inițial"


def sm_model_weights(V, names):
    """ponderile modelelor: invers proporționale cu eroarea verificată la +2…+6 h (egale până la verificare)"""
    e = {}
    for n in names:
        vals = [sm_mse(V, "m" + n, L) for L in (120, 180, 240, 360)]
        vals = [x for x in vals if x is not None]
        if len(vals) >= 2:
            e[n] = sum(vals) / len(vals)
    if len(e) < len(names) or not e:
        return {n: 1.0 for n in names}
    return {n: 1.0 / max(e[n], 1e-3) for n in names}


def sm_fss(F, O, mask):
    """FSS (10 km pe grila de 1 km: vecinătate 9) la 0,1 și 0,5 mm/h, cumulat; None dacă nu e nimic în niciunul"""
    num = den = 0.0
    for thr in (0.1, 0.5):
        o = ((np.nan_to_num(O) >= thr) & mask).astype(np.float64); f = ((np.nan_to_num(F) >= thr) & mask).astype(np.float64)
        if o.sum() + f.sum() < 200:
            continue
        po = _boxmean(o, 9); pf = _boxmean(f, 9)
        num += float(((pf - po) ** 2)[mask].sum()); den += float((pf ** 2 + po ** 2)[mask].sum())
    return 1 - num / den if den > 0 else None


def sm_pm(B, E, C, w):
    """potrivirea probabilităților a câmpului îmbinat pe amestecul distribuțiilor componentelor,
       F_țintă = (1 − w)·F_extrapolare + w·F_model (ca în blending-ul pysteps, Imhoff et al. 2023): media liniară
       ar întinde aria (unde radarul spune 0 și modelul 1 mm/h ar ieși 0,3 mm/h peste tot)"""
    m = np.isfinite(B) & np.isfinite(E) & np.isfinite(C)
    if m.sum() < 5000 or w <= 0.0 or w >= 1.0:
        return B
    b = B[m]; e = np.sort(np.nan_to_num(E[m])); c = np.sort(np.nan_to_num(C[m]))
    v = np.unique(np.concatenate([np.quantile(e, np.linspace(0, 1, 1001)), np.quantile(c, np.linspace(0, 1, 1001))]))
    cdf = (1 - w) * np.searchsorted(e, v, side="right") / e.size + w * np.searchsorted(c, v, side="right") / c.size
    order = np.argsort(b, kind="stable")
    p = (np.arange(b.size) + 0.5) / b.size
    tgt = np.interp(p, cdf, v)
    out = np.empty_like(b); out[order] = tgt
    R = B.copy(); R[m] = out
    return R.astype(np.float32)


def sm_choose_cal(V):
    """K = potrivirea distribuției păstrată la toate termenele; Q = estompată (τ = 3 h): cea cu eroarea verificată
       mai mică la +2…+6 h (implicit K, prudentă: o rulare greșită acum rămâne de obicei greșită)"""
    e = {}
    for v in ("K", "Q"):
        vals = [sm_mse(V, v, L) for L in (120, 180, 240, 360)]
        vals = [x for x in vals if x is not None]
        if len(vals) >= 2:
            e[v] = sum(vals) / len(vals)
    return "Q" if len(e) == 2 and e["Q"] < e["K"] else "K"


def seamless(m, t, nc):
    """prognoza 0–6 h: întoarce câmpurile pe fereastra paginii pentru +5…+120 (îmbinate) și +150…+360 min"""
    R0f = load_comp(m)
    if R0f is None:
        return None
    R0 = R0f[PSL]
    Vis = INSIDE & np.isfinite(R0)
    V = _sm_load_verif()
    fclim = SM_FCLIM
    if V.get("bias") and V["bias"][1] > 50:
        fclim = min(max(V["bias"][0] / V["bias"][1], 0.2), 1.5)
    mg = m[-2:] in ("00", "30")                      # la :00 și :30 și termenele +6 h 30 … +8 h (pagina 0–8 h)
    leads = sorted(set(SM_NCL) | set(EXT_LEADS) | set(SM_VLEADS) | (set(MG_FAR) if mg else set()))
    models = []
    for mi in range(len(SM_MODELS)):
        try:
            keys = sm_runs(mi, t)
        except Exception as e:
            log.warning("prognoza 0–6 h: modelul %s nu poate fi folosit (%s)", SM_MODELS[mi][0], e); keys = []
        for lag, k in enumerate(keys):
            try:
                N0 = sm_rate(k, t)
                if N0 is None:
                    continue
                Vm = Vis & np.isfinite(N0)
                ph = sm_phase(N0, R0, Vm)
                Q = sm_qmap(sm_shift(N0, ph), R0, Vm)
                models.append({"name": SM_MODELS[mi][0], "k": k, "ph": ph, "Q": Q, "lag": lag,
                               "lab": "%s %s.%s %s UTC" % (SM_MODELS[mi][0], k[1][6:8], k[1][4:6], k[1][8:10])})
            except Exception as e:
                log.warning("prognoza 0–6 h: %s rularea %s nu poate fi folosită (%s)", SM_MODELS[mi][0], k[1], e)
    if not models:
        log.info("prognoza 0–6 h: niciun model nu acoperă intervalul (rămâne prognoza radar de 2 ore)")
        return None
    sm_cleanup({(SM_MODELS[x["k"][0]][0], x["k"][1]) for x in models})
    names = sorted({x["name"] for x in models})
    mwl, mwsrc, mwcur = mg_model_weights(V, names, t)
    try:                                             # modelele IMGW (în probă): orice eroare le scoate, nu oprește prognoza
        imods = imgw_models(t, R0, Vis)
        inames = [x["name"] for x in imods]
        iwl, istat = mg_imgw_weights(V, inames, names, t, mwsrc)
    except Exception as e:
        log.warning("prognoza 0–6 h: modelele IMGW nu pot fi folosite (%s)", e)
        imods, inames, iwl, istat = [], [], (lambda n, L: 0.0), {}
    mw = {n: mwl(n, 240) for n in names}            # (pentru jurnal: ponderile la +4 h)
    cal = sm_choose_cal(V)
    # extrapolarea radar (aceeași ca până acum): S-PROG până la +2 h, apoi extrapolarea lagrangiană a imaginii de acum
    # priceperea modelelor ACUM (ca în STEPS / pysteps: abilitatea modelului măsurată față de radar la momentul
    # analizei): FSS-ul mediei calibrate la t0; ponderea modelului se înmulțește cu
    # g(L) = s0 + (1 − s0)·(1 − e^(−L/6 h)) — un model nepotrivit acum câștigă încredere doar treptat
    s0 = None
    try:
        acc = None; cnt = None
        for x in models:
            F0 = sm_apply_q(sm_shift(sm_rate(x["k"], t), x["ph"]), x["Q"], 0, fclim, None)
            ok = np.isfinite(F0)
            acc = (0 if acc is None else acc) + np.where(ok, F0, 0); cnt = (0 if cnt is None else cnt) + ok
        C0 = np.where(cnt > 0, acc / np.maximum(cnt, 1), np.nan)
        Fr = None; nr = None
        for x in models:
            F0 = sm_rate(x["k"], t); ok = np.isfinite(F0)
            Fr = (0 if Fr is None else Fr) + np.where(ok, F0, 0); nr = (0 if nr is None else nr) + ok
        Rr = np.where(nr > 0, Fr / np.maximum(nr, 1), np.nan)
        msk = Vis & np.isfinite(C0)
        s0 = sm_fss(C0, R0, msk); s0raw = sm_fss(Rr, R0, msk)
    except Exception as e:
        log.warning("prognoza 0–6 h: priceperea de acum a modelelor nu poate fi calculată (%s)", e); s0raw = None
    mot = nc.get("mot") if nc else None
    far = [L for L in leads if L > 120]
    # după +2 h se mută mai departe prognoza S-PROG de la +120 min (scalele mici, imprevizibile, deja filtrate), nu
    # câmpul radar brut de acum: 11.12.2026 un nucleu de 5 minute (50 mm/h, măzăriche în Banat) era purtat neschimbat
    # până la +6 h (59 mm/h, pluviometrele 1–4 mm/h). Ca în S-PROG (Seed 2003): structurile mici se pierd cu termenul
    F120 = nc["fc"][120 // NC_DT - 1] if (nc and nc.get("fc") and len(nc["fc"]) >= 120 // NC_DT) else None
    org = (sl_origins(mot, [L - 120 for L in far]) if F120 is not None else sl_origins(mot, far)) if mot else None
    out = {"f": {}, "E": {}, "C": {}, "R": {}, "w": {}, "mods": {}, "models": models, "mw": mw, "mg": mg, "qi": {}, "wl": {},
           "mwsrc": mwsrc, "mwcur": mwcur, "imgw": istat}
    # calitatea surselor (FSS verificat), pentru indicele de calitate al rezultatului (formula 6 din MERGE)
    qE = {L: mg_fss_at(V, "E", L, t) for L in MG_QL} if mg else {}
    qM = {n: {L: mg_fss_at(V, "m" + n, L, t) for L in MG_QL} for n in names + inames} if mg else {}
    for L in leads:
        tl = t + timedelta(minutes=L)
        num = None; den = None; raw = None; nraw = None
        qnum = None; qden = None; qok = mg and L in MG_QL
        for x in models + imods:
            try:
                F = imgw_rate(x, tl) if x.get("imgw") else sm_rate(x["k"], tl)
            except Exception as e:
                if not x.get("err"):
                    log.warning("prognoza 0–6 h: %s nu poate fi citit la +%d min (%s)", x["lab"], L, e); x["err"] = 1
                F = None
            if F is None:
                continue
            Fs = sm_shift(F, x["ph"])
            Fk = sm_apply_q(Fs, x["Q"], L, fclim, None); Fq = sm_apply_q(Fs, x["Q"], L, fclim, SM_TAU)
            Fc = Fk if cal == "K" else Fq
            if L in SM_VALL and x["lag"] == 0:
                out["mods"].setdefault(x["name"], {})[L] = Fc
            ww = (iwl(x["name"], L) if x.get("imgw") else mwl(x["name"], L)) * (1.0 if x["lag"] == 0 else SM_LAGW)
            if mg and L in MG_OUTL:
                out["wl"].setdefault(L, {})[x["lab"]] = ww
            if ww <= 0:                               # IMGW în probă: doar verificat (out["mods"]), fără contribuție
                continue
            ok = np.isfinite(Fc)
            num = (0 if num is None else num) + np.where(ok, Fc, 0) * ww
            den = (0 if den is None else den) + ok * ww
            if qok:
                qi = qM[x["name"]].get(L)
                if qi is None:
                    qok = False
                else:
                    qnum = (0 if qnum is None else qnum) + ok * ww * qi; qden = (0 if qden is None else qden) + ok * ww
            if L in SM_VALL:
                ak = out.setdefault("_ak", {}).setdefault(L, [0, 0, 0])
                ak[0] = ak[0] + np.where(np.isfinite(Fk), Fk, 0) * ww; ak[1] = ak[1] + np.where(np.isfinite(Fq), Fq, 0) * ww; ak[2] = ak[2] + ok * ww
            if x.get("imgw"):                         # „modelele brute” rămân cele 4 modele principale
                continue
            okr = np.isfinite(F)
            raw = (0 if raw is None else raw) + np.where(okr, F, 0); nraw = (0 if nraw is None else nraw) + okr
        if num is None:
            continue
        C = np.where(den > 0, num / np.maximum(den, 1e-9), np.nan).astype(np.float32)
        Rw = np.where(nraw > 0, raw / np.maximum(nraw, 1), np.nan).astype(np.float32)
        if L <= 120:
            E = nc["fc"][L // NC_DT - 1][PSL] if nc and nc.get("fc") else np.where(Vis, np.nan_to_num(R0), np.nan)
        elif org is not None:
            if F120 is not None:
                oy, ox = org[L - 120]
                E = bilinear(np.where(np.isfinite(F120), F120, np.nan), oy, ox)[PSL]
            else:
                oy, ox = org[L]
                E = bilinear(np.where(np.isfinite(R0f), R0f, np.nan), oy, ox)[PSL]
        else:                                         # fără deplasare (prea puține ecouri): radarul spune „nimic” unde vede
            E = np.where(Vis, np.nan_to_num(R0), np.nan)
        w, src = sm_weight(V, L)
        # 19.12.2026: unde verificarea a arătat modelele calibrate mai bune decât îmbinarea (w = 1, vezi sm_weight),
        # nu se mai reduce ponderea după priceperea de acum a modelelor (s0): la acel termen extrapolarea e mai slabă
        if s0 is not None and w < 0.999:
            w *= max(s0, 0.0) + (1 - max(s0, 0.0)) * (1 - math.exp(-L / 360.0))
        # spre marginea zonei în care radarul a văzut ceva (dincolo: doar modelul), ponderea modelului crește lin
        # pe ~60 km, ca să nu rămână o „cusătură”
        vE = _boxmean(np.isfinite(E).astype(np.float64), 61)
        ws = w + (1 - w) * np.clip((1 - vE) * 2.0, 0.0, 1.0)
        F = blend_edge(E, C, ws, w_out=w)
        F = sm_pm(F, E, C, w)
        if qok and qE.get(L) is not None and qnum is not None:
            # indicele de calitate: aceleași ponderi ca la îmbinare (radar wr, modelele în rest), pe fiecare punct
            from scipy.ndimage import distance_transform_edt
            okE = np.isfinite(E)
            wr = (1 - ws) * np.clip(distance_transform_edt(okE) / 30.0, 0.0, 1.0)
            qC = np.where(qden > 0, qnum / np.maximum(qden, 1e-9), np.nan)
            QI = np.where(okE, wr * qE[L] + (1 - wr) * qC, qC)
            out["qi"][L] = np.where(np.isfinite(F), np.clip(QI, 0.0, 1.0), np.nan).astype(np.float32)
        out["f"][L] = F.astype(np.float32); out["E"][L] = np.asarray(E, np.float32); out["C"][L] = C; out["R"][L] = Rw
        out["w"][L] = round(w, 3); out["wsrc"] = src
    if not all(L in out["f"] for L in EXT_LEADS):
        log.info("prognoza 0–6 h: modelele nu acoperă toate termenele")
        return None
    out["s0"] = s0; out["s0raw"] = s0raw; out["cal"] = cal; out["qsrc"] = {"E": qE, "M": qM}
    for L, (k_, q_, d_) in out.pop("_ak", {}).items():
        out.setdefault("K", {})[L] = np.where(d_ > 0, k_ / np.maximum(d_, 1e-9), np.nan).astype(np.float32)
        out.setdefault("Q", {})[L] = np.where(d_ > 0, q_ / np.maximum(d_, 1e-9), np.nan).astype(np.float32)
    out["run"] = ", ".join(x["lab"] for x in models)
    if imods:
        log.info("prognoza 0–6 h: modelele IMGW (în probă): %s", "; ".join("%s — %s, poziție %s" % (
            x["lab"], istat.get(x["name"], "?"), ("%.0f km" % x["ph"]["km"]) if x.get("ph") else "fără corecție") for x in imods))
    log.info("prognoza 0–6 h (îmbinare radar + %s): priceperea modelelor acum FSS %s (brute %s); calibrare %s; ponderea modelului (%s) %s; poziție corectată: %s; distribuție potrivită pe radar: %s; factor mediu %.2f; ponderi modele %s",
             out["run"], "–" if s0 is None else "%.2f" % s0, "–" if s0raw is None else "%.2f" % s0raw, cal, out.get("wsrc"), ", ".join("+%d' %.0f%%" % (L, 100 * out["w"][L]) for L in (30, 60, 90, 120, 180, 240, 360) if L in out["w"]),
             ", ".join("%s %.0f km (corelație %.2f→%.2f)" % (x["lab"], x["ph"]["km"], x["ph"]["c0"], x["ph"]["c1"]) for x in models if x["ph"]) or "—",
             ", ".join("%s (arie model %.1f%% → radar %.1f%%)" % (x["lab"], 100 * x["Q"][2], 100 * x["Q"][3]) for x in models if x["Q"]) or "—",
             fclim, ", ".join("%s %.2f" % (n, w / sum(mw.values())) for n, w in mw.items()))
    return out


def sm_blend_nowcast(nc, sm):
    """+5…+120 min: intensitatea S-PROG îmbinată cu modelul"""
    if not sm or not nc or not nc.get("fc"):
        return
    for n, L in enumerate(SM_NCL):
        if L in sm["f"]:
            F = nc["fc"][n].copy(); F[PSL] = sm["f"][L]; nc["fc"][n] = F


def blend_edge(E, C, w, w_out=None):
    """îmbinarea extrapolare radar (E) – model (C) cu ponderea modelului w, fără margini drepte (08.12.2026: unde
       extrapolarea nu avea date — originea în afara hărții sau a radarelor — se punea modelul 100 %, deci un bloc de
       ploaie cu laturi drepte lângă ploaia radar). Ca în STEPS/pysteps (Seed et al. 2013) ponderea radarului scade
       lin spre marginea zonei cu date: 0 la margine, întreagă la ≥ 30 km înăuntru. În afara zonei: modelul, ca în
       MERGE (IMGW) și STEPS. 14.12.2026: înainte, „fără date” când ponderea modelului era sub 50 %, iar cumulul pe 8 h,
       gol dacă lipsea un singur termen, avea o margine dreaptă (marginea zonei văzute de radar, mutată spre est)."""
    from scipy.ndimage import distance_transform_edt
    ok = np.isfinite(E)
    A = np.clip(distance_transform_edt(ok) / 30.0, 0.0, 1.0)
    wr = (1 - w) * A
    inside = np.where(np.isfinite(C), wr * np.nan_to_num(E) + (1 - wr) * np.nan_to_num(C), E)
    # w poate fi un câmp (seamless: ponderea modelului crește spațial unde extrapolarea e nesigură); în afara zonei cu
    # date decide ponderea temporală a termenului (scalară), w_out — 11.12.2026: comparația cu un câmp ridica
    # ValueError și oprea toată prognoza +2…+6 h
    wo = float(np.nanmean(w)) if w_out is None else float(w_out)
    return np.where(ok, inside, C)


def sm_blend_z(nc, sm):
    """+5…+120 min: reflectivitatea afișată îmbinată cu modelul la fel (în Z liniar; Marshall–Palmer pentru model);
       se face după alegerea variantei de reflectivitate"""
    if not sm or not nc or not nc.get("fz") or nc.get("from_nwp"):
        return
    for n, L in enumerate(SM_NCL):
        if L in sm["f"]:
            Z = nc["fz"][n].copy(); zp = Z[PSL]; w = sm["w"][L]
            ze = np.isfinite(zp) & (zp >= NC_ZTHR)                 # −inf = fără ecou (0), NaN = nevăzut
            zl = np.where(np.isnan(zp), np.nan, np.where(ze, np.power(10.0, np.where(ze, zp, 0.0) / 10.0), 0.0))
            C = sm["C"][L]
            zc = np.where(np.isfinite(C) & (C >= 0.1), 200.0 * np.power(np.maximum(np.nan_to_num(C), 0.1), 1.6), 0.0)
            zc = np.where(np.isfinite(C), zc, np.nan)
            b = blend_edge(zl, zc, w)
            zb = np.where(np.isfinite(b), np.where(b > 0, 10 * np.log10(np.maximum(b, 1e-9)), -np.inf), np.nan)
            zb = np.where(np.isfinite(zb) & (zb < NC_ZTHR), -np.inf, zb)
            Z[PSL] = zb.astype(np.float32); nc["fz"][n] = Z


def _d2(a):
    """2 km (media; NaN dacă oricare dintre cele 4 e NaN)"""
    a = np.asarray(a, np.float32)
    H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))


def sm_save(m, sm):
    """la :00 și :30 — variantele la +30 … +360 min, pe 2 km, pentru verificare"""
    if m[-2:] not in ("00", "30") or not sm:
        return
    for L in SM_VALL:
        if L not in sm["f"]:
            continue
        flds = {"E": sm["E"][L], "R": sm["R"][L], "C": sm["C"][L], "B": sm["f"][L]}
        for v in ("K", "Q"):
            if L in sm.get(v, {}):
                flds[v] = sm[v][L]
        for n, d in sm["mods"].items():
            if L in d:
                flds["m" + n] = d[L]
        np.savez_compressed(os.path.join(CACHE, "sm_%s_%03d.npz" % (m, L)), **{k: _d2(v).astype(np.float16) for k, v in flds.items()})
    lim = (ts_time(m + "0000") - timedelta(minutes=max(SM_VALL) + 40)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"sm_(\d{12})_\d{3}\.npz$", nm) or re.match(r"fx[IEN]_(\d{12})_\d{3}\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


_SM_IN2 = None


def sm_verify(m, R_obs):
    """verificarea tuturor variantelor față de radarul de acum: FSS (10 km) la 0,1 / 0,5 / 2 mm/h și CSI la 0,5 mm/h"""
    global _SM_IN2
    V = _sm_load_verif()
    if m[-2:] not in ("00", "30"):
        return V
    if _SM_IN2 is None:
        _SM_IN2 = _d2(INSIDE.astype(np.float32)) >= 0.99
    t = ts_time(m + "0000")
    obs = _d2(R_obs[PSL])
    done = False
    cazuri = {}                                      # pentru jurnalul auditului la Galați (audit_local.py)
    tk = t.strftime("%Y%m%d%H%M"); lim24 = (t - timedelta(hours=24)).strftime("%Y%m%d%H%M")
    for L in SM_VALL:
        issue = (t - timedelta(minutes=L)).strftime("%Y%m%d%H%M")
        p = os.path.join(CACHE, "sm_%s_%03d.npz" % (issue, L))
        if not os.path.exists(p):
            continue
        with np.load(p) as d:
            F = {k: d[k].astype(np.float32) for k in d.files}
        if any(a.shape != obs.shape for a in F.values()) or "C" not in F:
            continue
        F["E"] = np.where(np.isfinite(F["E"]), F["E"], 0.0)          # extrapolarea nu are nimic unde radarul n-a văzut
        cazuri[L] = F
        ok = _SM_IN2 & np.isfinite(obs) & np.isfinite(F["C"]) & np.isfinite(F["R"])
        if ok.sum() < 500:
            continue
        o_any = (np.nan_to_num(obs[ok]) >= 0.1).mean() >= 0.002
        f_any = any((np.nan_to_num(F[v][ok]) >= 0.1).mean() >= 0.002 for v in F if "IMGW" not in v)   # IMGW în probă nu alege cazurile
        if not (o_any or f_any):
            continue
        rn = V["rn"].get(str(L), 0.0) * ZV_DECAY + 1.0; V["rn"][str(L)] = rn
        for v, Fv in F.items():
            wn = wd = 0.0
            for thr in SM_THR:
                o = (np.nan_to_num(obs) >= thr) & ok; f = (np.nan_to_num(Fv) >= thr) & ok
                po = _boxmean(o.astype(np.float64), SM_FSS_N); pf = _boxmean(f.astype(np.float64), SM_FSS_N)
                a = [float(((pf - po) ** 2)[ok].sum()), float((pf ** 2 + po ** 2)[ok].sum()),
                     int((o & f).sum()), int((o & ~f).sum()), int((~o & f).sum())]
                for key, dec in (("s", 1.0), ("r", ZV_DECAY)):
                    c = V[key].setdefault(v, {}).setdefault(str(L), {}).setdefault(str(thr), [0.0] * 5)
                    for i in range(5):
                        c[i] = c[i] * dec + a[i]
                if thr in (0.1, 0.5):
                    wn += a[0]; wd += a[1]
            # fereastra recentă (METRICS din MERGE): un caz pe termen și variantă, păstrat 24 de ore
            lst = V.setdefault("w", {}).setdefault(v, {}).setdefault(str(L), [])
            lst[:] = [e for e in lst if e[0] >= lim24 and e[0] != tk] + [[tk, wn, wd]]
        if L >= 120:                                  # factorul mediu observație / model brut (pentru calibrare)
            V["bias"] = [V.get("bias", [0.0, 0.0])[0] * ZV_DECAY + float(np.nan_to_num(obs[ok]).sum()),
                         V.get("bias", [0.0, 0.0])[1] * ZV_DECAY + float(np.nan_to_num(F["R"][ok]).sum())]
        done = True
    try:                                              # numai măsurare: o eroare aici nu atinge prognoza
        import audit_local
        audit_local.verify(t, cazuri, obs, _SM_IN2 & (_d2(PDIST.astype(np.float32)) <= audit_local.RADIUS_KM))
    except Exception as e:
        log.warning("jurnalul Galați nu a putut fi actualizat (%s)", e)
    if done:
        V["n"] = V.get("n", 0) + 1
        V["since"] = V.get("since") or m
        json.dump(V, open(os.path.join(CACHE, "verif_sm.json"), "w", encoding="utf-8"))
        names = {"E": "extrapolare", "R": "modele brute", "C": "modele calibrate", "K": "calibrare păstrată", "Q": "calibrare estompată", "B": "îmbinare"}
        for L in SM_VALL:
            S = V["s"]
            parts = []
            for v in sorted(S, key=lambda v: (v not in names, list(names).index(v) if v in names else 0, v)):
                c = S[v].get(str(L))
                if not c or "0.5" not in c:
                    continue
                num, den, h, mi, fa = c["0.5"]
                parts.append("%s FSS %.2f CSI %.2f" % (names.get(v, v[1:]), 1 - num / den if den else float("nan"), h / (h + mi + fa) if h + mi + fa else float("nan")))
            if parts:
                log.info("verificare 0–6 h +%d min (%d cazuri din %s; 0,5 mm/h): %s", L, V["n"], V["since"], " | ".join(parts))
    return V


def sm_lines(sm):
    """Galați +2 … +6 h, din prognoza îmbinată"""
    if not sm:
        return []
    g = [(L, float(np.nanmax(np.append(sm["f"][L][GI - 2:GI + 3, GJ - 2:GJ + 3], -1)))) for L in EXT_LEADS]
    wet = [(L, v) for L, v in g if v >= 0.1]
    src = "radar îmbinat cu %s, modelele corectate pe radarul de acum" % sm["run"]
    if wet:
        mx = max(v for _, v in wet)
        return ["Prognoză Galați +2…+6 h (%s): precipitații de la ~+%d h %02d min, maxim %.1f mm/h." % (src, wet[0][0] // 60, wet[0][0] % 60, mx)]
    return ["Prognoză Galați +2…+6 h (%s): fără precipitații." % src]


def mg_write(m, t, ext, nc, yw, cu_wis2=False):
    """pagina „Precipitații 0–8 h” (în stilul MERGE), la :00 și :30: radar/mg_ultima.dat (intensitatea la +10 … +120 min
       din 10 în 10 și la +150 … +480 din 30 în 30, cumulul de la emitere la +1, +3, +6, +8 h, indicele de calitate la
       +30 … +480) și radar/mg_index.js (termenele, ponderile pe model și termen, scorurile). Aceleași valori ca pagina
       Radar până la +6 h (inclusiv corecția cu pluviometrele)."""
    if not ext or not ext.get("mg"):
        return
    fields, avail, rates = [], [], []
    if nc and nc.get("fc"):
        for k, F in enumerate(nc["fc"][:len(SM_NCL)]):
            L = (k + 1) * NC_DT
            E = F[PSL]
            Cm = (ext.get("C") or {}).get(L)
            if nc.get("lag") and Cm is not None:      # unde originea nu e văzută de radar: modelele (ca MERGE)
                E = blend_edge(E, Cm, 0.0, w_out=1.0).astype(np.float32)
            rates.append((L, NC_DT, E))
    else:
        rates += [(L, NC_DT, ext["f"][L]) for L in SM_NCL if L in ext["f"]]
    if [r[0] for r in rates] != list(SM_NCL):
        log.info("pagina 0–8 h: lipsește prognoza primelor 2 ore")
        return
    for L in range(150, 481, 30):
        if L not in ext["f"]:
            break
        rates.append((L, 30, ext["f"][L]))
    byL = {r[0]: r[2] for r in rates}
    for L in MG_OUTL:
        if L in byL:
            fields.append(("f%d" % L, byL[L], 100)); avail.append(L)
    A = None; acc = []
    cum = None
    if nc and nc.get("mot") and nc.get("r0") is not None:
        try:
            cum = acc_advect(nc["r0"][PSL], rates, nc["mot"], set(MG_ACC))
        except Exception as e:
            log.info("pagina 0–8 h: cumulul cu corecție de advecție a eșuat (%s); rămâne suma pe pași", e)
    for L, dur, F in rates:                          # cumulul: intensitatea fiecărui interval × durata lui
        A = (0.0 if A is None else A) + np.asarray(F, np.float64) * dur / 60.0
        if L in MG_ACC:
            fields.append(("a%d" % L, cum[L] if cum is not None and L in cum else A, 10)); acc.append(L)
    ql = [L for L in MG_QL if L in ext.get("qi", {})]
    for L in ql:
        fields.append(("q%d" % L, ext["qi"][L] * 100.0, 1))
    with open(os.path.join(OUT, "mg_ultima.dat.tmp"), "wb") as fh:
        fh.write(pack(fields, 0, 0, PH, PW))
    # ponderile: partea modelelor (față de radar) și, între modele, partea fiecărei rulări
    wl = {}
    for L in avail:
        d = ext["wl"].get(L) or {}
        tot = sum(d.values())
        if L <= 120 and nc and nc.get("lag"):         # +10 … +120 min: doar extrapolarea radar (prognoza 0–3 h)
            wl[str(L)] = {"m": 0.0, "r": {}}
            continue
        wl[str(L)] = {"m": ext["w"].get(L), "r": {k: round(v / tot, 3) for k, v in d.items()} if tot > 0 else {}}
    V = _sm_load_verif()
    names = {"B": "îmbinare", "E": "extrapolare radar", "C": "modele calibrate", "R": "modele brute"}
    sc = {}
    for L in SM_VALL:
        row = {}
        for v, c in V.get("s", {}).items():
            S = c.get(str(L))
            if not S or "0.5" not in S:
                continue
            num, den, h, mi, fa = S["0.5"]
            row[names.get(v, v[1:] if v.startswith("m") else v)] = [round(1 - num / den, 3) if den else None,
                                                                    round(h / (h + mi + fa), 3) if h + mi + fa else None]
        if row:
            sc[str(L)] = row
    q = ext.get("qsrc") or {}
    meta = {"issue": t.strftime("%Y-%m-%dT%H:%MZ"), "key": m, "file": "mg_ultima.dat", "leads": avail, "acc": acc, "qi": ql,
            "run": ext["run"], "mwsrc": ext.get("mwsrc"), "mwcur": ext.get("mwcur"), "wsrc": ext.get("wsrc"), "w": wl,
            "imgw": ext.get("imgw") or {},
            "qE": {str(k): (None if v is None else round(v, 3)) for k, v in (q.get("E") or {}).items()},
            "qM": {n: {str(k): (None if v is None else round(v, 3)) for k, v in d.items()} for n, d in (q.get("M") or {}).items()},
            "scores": sc, "n": V.get("n", 0), "since": V.get("since"), "yw": bool(yw), "cal": ext.get("cal"),
            **({"wis2": True} if cu_wis2 else {}), "s0": None if ext.get("s0") is None else round(ext["s0"], 3),
            "h": PH, "w_": PW, "bounds": BOUNDS, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(os.path.join(OUT, "mg_index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.MERGE=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    # întâi amândouă fișierele complete, abia apoi mutarea lor. Cu WIS2 se mută întâi indexul marcat: o întrerupere nu lasă niciodată valori WIS2 nemarcate
    for nm in MG_FIS[::-1] if cu_wis2 else MG_FIS:
        os.replace(os.path.join(OUT, nm + ".tmp"), os.path.join(OUT, nm))
    log.info("pagina 0–8 h: %d termene (până la +%d min), cumul %s, încredere la %d termene; ponderile modelelor: %s",
             len(avail), avail[-1] if avail else 0, acc, len(ql), ext.get("mwsrc"))


# =====================================================================================================
# TEMPERATURA, RAFALA ȘI RISCURILE 0–6 h (ca INCA și NowCastMIX)
#   - temperatura la 2 m și rafala: analiza de acum de la stațiile ANM (pagina de observații: regresie-kriging pe relief)
#     + evoluția din ansamblul de modele; corecția analiză − model se reduce liniar la zero în 6 ore (INCA,
#     Haiden et al. 2011, Wea. Forecasting 26, 166–183);
#   - riscurile, din „ingrediente”, ca în NowCastMIX (DWD; James et al. 2018, Wea. Forecasting 33): precipitația
#     îmbinată, tipul la sol, rafala, instabilitatea din modele (CAPE) și nucleele convective din radar mutate cu
#     furtunile (primele 60 min); pragurile — cele ale avertizărilor ANM (vânt: rafale ≥ 55 km/h; viscol: ninsoare
#     + rafale ≥ 50 km/h) și ESSL (grindină, vijelie ≥ 90 km/h).
# =====================================================================================================
WX_FIELDS = ("t2m", "gust", "cape")
WX_KEEP_H = 6.0                        # ore în care se estompează corecția analizei (INCA)
WX_NOW_H = 2.0                         # „acum” = analiza neschimbată doar dacă are cel mult atâtea ore
WX_CLASSES = ["–", "ninsoare", "ploaie torențială (≥ 10 mm/h)", "vânt puternic (rafale ≥ 55 km/h)",
              "viscol (ninsoare + rafale ≥ 50 km/h)", "polei (ploaie care îngheață)", "furtună (oraj)",
              "grindină sau rafale ≥ 90 km/h"]
WX_COL = ["#00000000", "#7fd0ff", "#2f6df2", "#f2e33a", "#b388ff", "#ff4fa3", "#f6a12f", "#d0302a"]
_WXF = {}


def wx_model_field(k, h, name):
    """câmpul `name` (T °C, rafală km/h, CAPE J/kg) al modelului la ora h a rulării, pe grila modelului (decodat o dată)"""
    mi, run, sub = k
    key = (k, h, name)
    if key in _WXF:
        return _WXF[key]
    p = os.path.join(CACHE, "nwp_%s_%s_h%03d_%s.npy" % (SM_MODELS[mi][0], run, h, name))
    if os.path.exists(p):                                     # (câmpul pe grila modelului, nu pe fereastra paginii)
        a = np.load(p).astype(np.float32)
    else:
        meta = _SMR[k]["meta"]; g = meta["grid"]
        o = json.loads(_sm_text(mi, "%s/h%02d.js" % (run, h), sub).split("=", 2)[2].rstrip().rstrip(";"))
        F = o["f"]

        def dec(n):
            f = F[n]
            return ((_unpack_med(f["d"], g["h"], g["w"]) + f["k0"]) * f["st"]).astype(np.float32)
        if name == "t2m":
            a = dec("t2m"); a = a - 273.15 if np.nanmean(a) > 150 else a
        elif name == "gust":
            if "gust" in F:
                a = dec("gust") * 3.6
            elif "ug" in F:
                a = np.hypot(dec("ug"), dec("vg")) * 3.6
            else:
                a = None
        elif name == "cape":
            a = dec("cape") if "cape" in F else None
        if a is None:
            _WXF[key] = None
            return None
        np.save(p, a.astype(np.float16))
    _WXF[key] = a
    return a


def wx_model_at(k, tv, name):
    """câmpul modelului la momentul tv pe fereastra paginii (interpolare liniară între orele de ieșire)"""
    R = _SMR[k]; meta = R["meta"]
    lt = (tv - R["base"]).total_seconds() / 3600.0
    hs = sorted(meta["hours"])
    if lt < hs[0] - 1e-6 or lt > hs[-1]:
        return None
    h1 = next(h for h in hs if h >= lt - 1e-6); i1 = hs.index(h1)
    h0 = hs[i1 - 1] if i1 > 0 else h1
    a1 = wx_model_field(k, h1, name)
    if a1 is None:
        return None
    if h0 != h1 and lt < h1:
        a0 = wx_model_field(k, h0, name)
        if a0 is None:
            return None
        f = (lt - h0) / float(h1 - h0)
        a = a0 * (1 - f) + a1 * f
    else:
        a = a1
    return bilinear(a, R["fj"], R["fi"]).astype(np.float32)


def wx_ens(models, tv, name):
    acc = None; n = None
    for x in models:
        try:
            a = wx_model_at(x["k"], tv, name)
        except Exception as e:
            log.info("riscuri 0–6 h: %s %s indisponibil (%s)", x["lab"], name, e); a = None
        if a is None:
            continue
        ok = np.isfinite(a)
        acc = (0 if acc is None else acc) + np.where(ok, a, 0); n = (0 if n is None else n) + ok
    if acc is None:
        return None
    return np.where(n > 0, acc / np.maximum(n, 1), np.nan).astype(np.float32)


def wx_analysis():
    """analiza orară de la stații (pagina de observații): {"time", "t" (°C), "g" (rafala, km/h)} pe fereastra paginii, sau None"""
    d = os.path.join(HERE, "data")
    meta = json.loads(open(os.path.join(d, "meta.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
    if meta.get("wis2"):                              # hărțile paginii folosesc WIS2: rezerva nu le ia, altfel ar ajunge în prognoza evaluată
        return None
    hours = meta["hours"] if isinstance(meta["hours"], list) else json.loads(meta["hours"])
    g = meta["grid"]; base = datetime.strptime(meta["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
    fj = (GLAT[PSL] - g["lat0"]) / g["dlat"]; fi = (GLON[PSL] - g["lon0"]) / g["dlon"]
    for h in sorted(hours, reverse=True)[:3]:
        o = json.loads(open(os.path.join(d, "h%d.js" % h), encoding="utf-8").read().split("=", 2)[2].rstrip().rstrip(";"))
        out = {"time": base + timedelta(hours=h)}
        for n in ("t", "g"):
            if n not in o["f"]:
                break
            f = o["f"][n]
            a = ((_unpack_med(f["d"], g["h"], g["w"]) + f["k0"]) * f["st"]).astype(np.float32)
            a[a <= -98] = np.nan
            out[n] = bilinear(a, fj, fi).astype(np.float32)
        else:
            if np.isfinite(out["t"]).mean() > 0.2:
                return out
    return None


def _idw_grid(lat, lon, val, maxd=80.0, step=2):
    """valori la stații → fereastra paginii (IDW, putere 2, până la maxd km; 0 departe de stații), pe o grilă de
       step km apoi biliniar (la stație valoarea e practic cea măsurată)"""
    GL, GO = GLAT[PSL], GLON[PSL]
    ys = np.arange(0, GL.shape[0], step); xs = np.arange(0, GL.shape[1], step)
    La = GL[np.ix_(ys, xs)]; Lo = GO[np.ix_(ys, xs)]
    d = np.hypot((Lo[..., None] - lon) * KX, (La[..., None] - lat) * KY)
    w = np.where(d < maxd, 1.0 / np.maximum(d, 0.5) ** 2, 0.0)
    sw = w.sum(-1)
    f = np.where(sw > 0, (w * val).sum(-1) / np.maximum(sw, 1e-12), 0.0)
    ry = np.arange(GL.shape[0]) / step; rx = np.arange(GL.shape[1]) / step
    return bilinear(f, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True).astype(np.float32)


_WMASK = False


def water_mask():
    """apa (mare + lacuri mari) pe grila de 1 km, din Natural Earth 1:10 mil. (ne_10m_land minus ne_10m_lakes),
       precalculată în masca_apa_1km.npy; None dacă lipsește"""
    global _WMASK
    if _WMASK is False:
        try:
            m = np.load(os.path.join(HERE, "masca_apa_1km.npy"))
            _WMASK = m if m.shape == GLAT.shape else None
        except Exception:
            _WMASK = None
    return _WMASK


def station_marina(s_):
    """stație expusă la mare: cade pe apă în mască sau e pe dig (digurile sunt sub rezoluția măștii)"""
    if "dig" in s_[1].lower().split():
        return True
    WM = water_mask()
    if WM is None:
        return False
    r = int(round((s_[3] - GLAT[0, 0]) / (GLAT[1, 0] - GLAT[0, 0]))); c = int(round((s_[2] - GLON[0, 0]) / (GLON[0, 1] - GLON[0, 0])))
    return bool(0 <= r < WM.shape[0] and 0 <= c < WM.shape[1] and WM[r, c])


def wx_analysis_st(models):
    """analiza de acum ca în INCA: câmpul ansamblului de modele + abaterile stațiilor ANM (ultima oră cu ≥ 40 de stații
       din arhiva orară, reîmprospătată de radar la fiecare sfert de oră), interpolate IDW; temperatura cu corecția
       de altitudine stație ↔ relief (−6,5 °C/km). La stație, analiza reproduce măsurătoarea."""
    store = json.load(open(os.path.join(HERE, "arhiva_orara.json"), encoding="utf-8"))
    st = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
    cnt = {}
    for v in store.values():
        for k, r in v.items():
            if len(r) > 2 and r[2] is not None:
                cnt[k] = cnt.get(k, 0) + 1
    keys = sorted((k for k, n in cnt.items() if n >= 40), reverse=True)
    if not keys:
        return None
    key = keys[0]
    tan = datetime.strptime(key, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    Tm = wx_ens(models, tan, "t2m"); Gm = wx_ens(models, tan, "gust")
    if Tm is None:
        return None
    GL, GO = GLAT[PSL], GLON[PSL]
    zw = relief_grid()[PSL]
    r0, c0 = GL[0, 0], GO[0, 0]; dr, dc = GL[1, 0] - GL[0, 0], GO[0, 1] - GO[0, 0]
    out = {"time": tan, "n": 0}
    for nm, M, col, lapse, sc in (("t", Tm, 2, 0.0065, 1.0), ("g", Gm, 1, 0.0, 3.6)):
        if M is None:
            continue
        la, lo, dv, mar, obs_px = [], [], [], [], []
        for s_ in st:
            r = store.get(s_[0], {}).get(key)
            if not r or len(r) <= col or r[col] is None:
                continue
            fr, fc = (s_[3] - r0) / dr, (s_[2] - c0) / dc
            if not (-60 <= fr <= M.shape[0] + 60 and -60 <= fc <= M.shape[1] + 60):
                continue
            mv = bilinear(M, np.array([fr]), np.array([fc]), edge=True)[0]
            zp = bilinear(zw, np.array([fr]), np.array([fc]), edge=True)[0]
            if not np.isfinite(mv):
                continue
            # modelul adus la altitudinea stației doar unde relieful grilei (ALADIN 2,3 km, netezit) diferă mult de stație
            # (vârfuri, văi); la câmpie diferențele de câteva zeci de metri țin de netezirea reliefului, iar pixelul stației
            # trebuie să arate exact măsurătoarea (ex.: Galați, stația la 69 m, relieful grilei 38 m)
            ms = mv - lapse * (s_[4] - zp) if abs(s_[4] - zp) > 150 else mv
            la.append(s_[3]); lo.append(s_[2]); dv.append(float(r[col]) * sc - ms)
            mar.append(station_marina(s_)); obs_px.append((int(round(fr)), int(round(fc)), float(r[col]) * sc, bool(mar[-1])))
        if len(dv) < 10:
            continue
        la, lo, dv, mar = np.array(la), np.array(lo), np.array(dv), np.array(mar, bool)
        WM = water_mask()
        if WM is not None and mar.any() and (~mar).sum() >= 10:
            # uscatul doar din stațiile de pe uscat, apa din stațiile expuse la mare (dacă e vreuna în 80 km, altfel toate);
            # ex.: Constanța 29 km/h și Constanța Dig 58 km/h la 0,7 km una de alta — ambele corecte, fiecare pe mediul ei
            Dl = _idw_grid(la[~mar], lo[~mar], dv[~mar])
            Dm = _idw_grid(la[mar], lo[mar], dv[mar])
            Dall = _idw_grid(la, lo, dv)
            near_m = _idw_grid(la[mar], lo[mar], np.ones(mar.sum())) > 0.5
            D = np.where(WM[PSL], np.where(near_m, Dm, Dall), Dl).astype(np.float32)
        else:
            D = _idw_grid(la, lo, dv)
        out[nm] = (M + D).astype(np.float32)
        if nm == "g":
            out[nm] = np.maximum(out[nm], 0.0)
        # pixelul fiecărei stații arată exact măsurătoarea (12.12.2026: Vârfu Omu −10,9 °C măsurat, −8,0 °C pe hartă,
        # pentru că relieful pixelului de 1 km e cu ~450 m sub stație); în jur rămâne câmpul adus la relieful pixelilor
        WMw = water_mask()
        best = {}
        for rr, cc, v, mm in obs_px:
            if not (0 <= rr < out[nm].shape[0] and 0 <= cc < out[nm].shape[1]):
                continue
            wet = bool(WMw[PSL][rr, cc]) if WMw is not None else False
            if (rr, cc) not in best or (mm == wet and best[(rr, cc)][1] != wet):     # două stații în același pixel:
                best[(rr, cc)] = (v, mm)                                              # cea de pe același mediu (apă/uscat)
        for (rr, cc), (v, mm) in best.items():
            out[nm][rr, cc] = v
        out["n"] = max(out["n"], len(dv))
    if "t" not in out:
        return None
    try:
        np.savez(os.path.join(CACHE, "analiza_t.npz"), t=out["t"].astype(np.float32), key=key)
    except Exception:
        pass
    log.info("analiza de acum (stații %s UTC, %d stații) peste ansamblul de modele, ca INCA", key[11:13], out["n"])
    return out


# ---------------- furtunile 0–12 h (instabilitate.py) și celulele radar ----------------
#   instabilitate.py calculează din profilele modelelor (ICON, ECMWF, ALADIN, ALARO) probabilitățile de furtună,
#   grindină ≥ 2 cm și vijelie ≥ 90 km/h pe oră (structura AR-CHaMo, ESSL). În primele 2 ore se combină cu celulele
#   convective din radar (≥ 46 dBZ, pragul KONRAD al DWD), mutate cu câmpul de deplasare: o celulă existentă
#   persistă cu probabilitatea 0,95·exp(−t / 60 min) (durata de viață a celulelor obișnuite, Wilson et al. 1998,
#   BAMS 79, 2079–2099), într-o vecinătate de 10 km (aceeași ca evenimentul verificat).
CELL_DBZ = 46.0
HAIL_DBZ = 55.0
_INSTP = {}
_CELLS = {}


def inst_prob(tv):
    """(furtună, grindină, vijelie) în [0, 1] pe fereastra paginii la ora tv (interpolare liniară între orele
       vecine), sau None dacă instabilitate.py nu are ora"""
    def one(h):
        k = h.strftime("%Y%m%d%H")
        if k not in _INSTP:
            p = os.path.join(CACHE, "inst_v%s.npz" % k)
            if not os.path.exists(p):
                _INSTP[k] = None
            else:
                with np.load(p) as d:
                    y = (GLAT[PSL] - float(d["lat0"])) / float(d["dlat"]); x = (GLON[PSL] - float(d["lon0"])) / float(d["dlon"])
                    _INSTP[k] = tuple(np.clip(bilinear(d[n].astype(np.float64), y, x), 0, 100) / 100.0 for n in ("pst", "phl", "pvj"))
        return _INSTP[k]
    h0 = tv.replace(minute=0, second=0, microsecond=0)
    a = one(h0)
    if tv == h0:
        return a
    b = one(h0 + timedelta(hours=1))
    if a is None or b is None:
        return a if b is None else b
    w = (tv - h0).total_seconds() / 3600.0
    return tuple(x * (1 - w) + y * w for x, y in zip(a, b))


def _near10(mask):
    """vecinătatea de 10 km (fereastra paginii)"""
    from scipy.ndimage import maximum_filter
    yy, xx = np.mgrid[-10:11, -10:11]
    return maximum_filter(mask.astype(np.uint8), footprint=(np.hypot(yy, xx) <= 10)) > 0


def conv_probs(tv, L, mot):
    """probabilitățile combinate (mediul din modele + celulele radar în primele 2 ore), în [0, 1], sau None"""
    pe = inst_prob(tv)
    if pe is None:
        if not (_CELLS and L <= 120 and (_CELLS["s"].any() or _CELLS["h"].any() or _CELLS["w"].any())):
            return None
        ps = np.zeros(INSIDE.shape, np.float64); ph = np.zeros(INSIDE.shape, np.float64); pw = np.zeros(INSIDE.shape, np.float64)
    else:
        ps, ph, pw = (np.nan_to_num(x) for x in pe)
    if _CELLS and L <= 120:
        dec = 0.95 * math.exp(-L / 60.0)
        cs, ch, cw = _CELLS["s"], _CELLS["h"], _CELLS["w"]
        if L > 0 and mot:
            cs, ch, cw = (advect_nearest(a.astype(np.float32), mot, L) > 0.5 for a in (cs, ch, cw))
        cs, ch, cw = (_near10(a[PSL]) for a in (cs, ch, cw))
        ps = 1 - (1 - ps) * (1 - dec * cs)
        ph = 1 - (1 - ph) * (1 - dec * ch)
        pw = 1 - (1 - pw) * (1 - dec * cw)
    return ps, ph, pw


def _cluster_mask(mask, min_px=6):
    """păstrează doar nucleele conectate (8-vecinătate) de cel puțin `min_px` km² (exclude pixelii izolați de clutter)"""
    if not np.any(mask):
        return np.zeros(mask.shape, bool)
    from scipy.ndimage import label
    lbl, n = label(mask, structure=np.ones((3, 3), dtype=np.int8))
    if n == 0:
        return np.zeros(mask.shape, bool)
    cnt = np.bincount(lbl.ravel())
    keep = cnt >= min_px
    keep[0] = False
    return keep[lbl]


def set_cells(C, Hz):
    """celulele convective de acum (pentru combinarea cu probabilitățile din modele)"""
    _CELLS.clear()
    # excludem clasa 4 (ninsoare umedă / bandă strălucitoare): iarna poate trece de 46 dBZ fără convecție
    Z = np.where(C["valid"] & (C["cls"] >= 3) & (C["cls"] != 4), np.nan_to_num(C["Z"], nan=-99.0, neginf=-99.0), -99.0)
    vil_ok = (np.nan_to_num(Hz["vil"]) >= 5.0) if Hz is not None else True
    s_raw = (Z >= CELL_DBZ) & vil_ok
    _CELLS["s"] = _cluster_mask(s_raw, min_px=6)
    vil_h = (np.nan_to_num(Hz["vil"]) >= 10.0) if Hz is not None else False
    hail = _cluster_mask(((Z >= HAIL_DBZ) | (C["cls"] == 10)) & vil_h, min_px=4)
    wind = np.zeros(Z.shape, bool)
    if Hz is not None:
        hail |= _cluster_mask(np.nan_to_num(Hz["hail"]) >= 2, min_px=4)
        wind |= _cluster_mask(np.nan_to_num(Hz["wind"]) >= 2, min_px=4)
    _CELLS["h"] = hail; _CELLS["w"] = wind


def write_conv_obs(he):
    """furtunile observate de radar în ora încheiată la he (pentru verificarea și recalibrarea din instabilitate.py):
       celule ≥ 46 dBZ (furtună) și ≥ 55 dBZ (grindină, Kunz & Puskeiler 2010, Meteor. Z. 19, 427–439) în cel puțin un
       volum al orei, în celula de ≈ 7 km a produsului sau în vecinele ei; doar unde radarul a văzut toată ora"""
    slots = [(he - timedelta(minutes=60 - 5 * i)).strftime("%Y%m%d%H%M") for i in range(12)]
    pairs = [(load_comp(m, "z"), load_comp(m, "b")) for m in slots]
    pairs = [(z, b) for z, b in pairs if z is not None]
    Zs = [z for z, _ in pairs]
    if len(Zs) < 10:
        return False
    St = np.stack(Zs)
    seen = np.all(np.isfinite(St), 0)
    lat0, lon0, dlat, dlon = A_LAT0, A_LON0, A_DLAT * 3, A_DLON * 3
    uh, uw = (A_H + 2) // 3, (A_W + 2) // 3
    cj = np.round((GLAT - lat0) / dlat).astype(int); ci = np.round((GLON - lon0) / dlon).astype(int)
    ok = (cj >= 0) & (cj < uh) & (ci >= 0) & (ci < uw)
    cell = np.where(ok, cj * uw + ci, -1).ravel()
    m = cell >= 0
    tot = np.bincount(cell[m], minlength=uh * uw)
    cov = np.bincount(cell[m], weights=seen.ravel()[m].astype(float), minlength=uh * uw)
    # filtrarea de cluster se face PE FIECARE VOLUM de 5 minute (nu pe maximul orar, unde un ecou mobil de 1 px ar desena
    # o urmă de 12 px) și cerem persistență (≥ 2 volume în celulă/vecinătate) sau nucleu extins (≥ 10 km²) într-un volum
    s_cnt = np.zeros(uh * uw, dtype=np.int16); h_cnt = np.zeros(uh * uw, dtype=np.int16)
    s_big = np.zeros(uh * uw, dtype=bool); h_big = np.zeros(uh * uw, dtype=bool)
    for z, bb in pairs:
        zf = np.nan_to_num(z, nan=-99.0)
        if bb is not None:                                       # fără banda strălucitoare (clasa 4), ca în set_cells
            zf = np.where(bb > 0.5, -99.0, zf)
        sc = _cluster_mask(zf >= CELL_DBZ, min_px=6)
        hc = _cluster_mask(zf >= HAIL_DBZ, min_px=4)
        sc_n = np.bincount(cell[m], weights=sc.ravel()[m].astype(float), minlength=uh * uw)
        hc_n = np.bincount(cell[m], weights=hc.ravel()[m].astype(float), minlength=uh * uw)
        s_cnt += (sc_n > 0).astype(np.int16); s_big |= (sc_n >= 10)
        h_cnt += (hc_n > 0).astype(np.int16); h_big |= (hc_n >= 6)
    s = (s_cnt >= 2) | s_big
    h = (h_cnt >= 2) | h_big
    from scipy.ndimage import maximum_filter
    s = maximum_filter(s.reshape(uh, uw).astype(np.uint8), size=3) > 0
    h = maximum_filter(h.reshape(uh, uw).astype(np.uint8), size=3) > 0
    covm = (cov >= 0.9 * np.maximum(tot, 1)) & (tot > 0)
    np.savez_compressed(os.path.join(CACHE, "obs_conv_%s.npz" % he.strftime("%Y%m%d%H")), s=s, h=h, cov=covm.reshape(uh, uw))
    lim = (he - timedelta(hours=30)).strftime("%Y%m%d%H")
    for nm in os.listdir(CACHE):
        mm = re.match(r"obs_conv_(\d{10})\.npz$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))
    return True


def inst_lines(t):
    """textul: probabilitățile maxime de furtună, grindină și vijelie în următoarele 2, 6 și 12 ore (din modele)"""
    p = os.path.join(CACHE, "inst_pagina", "index.js")
    if not os.path.exists(p):
        return []
    out = []
    best = {}
    for L in range(0, 13):
        tv = t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=L)
        if tv < t - timedelta(minutes=30):
            continue
        pe = inst_prob(tv)
        if pe is None:
            continue
        for k, a in zip(("s", "h", "w"), pe):
            a = np.where(INSIDE, np.nan_to_num(a), 0.0)
            i, j = np.unravel_index(int(np.argmax(a)), a.shape)
            v = float(a[i, j])
            for win, lim in (("2", 2), ("6", 6), ("12", 12)):
                if L <= lim and v > best.get((k, win), (-1,))[0]:
                    best[(k, win)] = (v, L, i, j)
    if not best:
        return []
    parts = []
    for win in ("2", "6", "12"):
        if ("s", win) not in best:
            continue
        v, L, i, j = best[("s", win)]
        txt = "%s h: furtună %d%%" % (win, round(100 * v))
        if v >= 0.05:
            txt += " (%s, ora %s)" % (where_txt(i, j), (t.replace(minute=0) + timedelta(hours=L)).astimezone(timezone(timedelta(hours=2))).strftime("%H:00"))
        hv = best.get(("h", win), (0,))[0]; wv = best.get(("w", win), (0,))[0]
        if hv >= 0.01 or wv >= 0.01:
            txt += ", grindină ≥ 2 cm %d%%, vijelie ≥ 90 km/h %d%%" % (round(100 * hv), round(100 * wv))
        parts.append(txt)
    if parts:
        try:
            idx = json.loads(open(p, encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
            mods = ", ".join(sorted(idx.get("models") or {})) or "modelele"
        except Exception:
            mods = "modelele"
        out.append("Furtuni — probabilitatea maximă în zonă (%s; mediul convectiv: CAPE, CIN, forfecare, SRH; ca AR-CHaMo / ESSL): " % mods + "; ".join(parts) + ".")
    return out


def wx_nowcast(t, sm, nc, ftyp, Hz, now=None, leads=None):
    """T 2 m, rafala și clasa de risc la termenele paginii (leads; 0 = acum, cu now = compozitul radar de acum);
       None dacă nu sunt modele"""
    models = (sm or {}).get("models")
    if not models:
        return None
    try:
        an = wx_analysis_st(models)
    except Exception as e:
        log.info("riscuri 0–6 h: analiza din arhiva stațiilor a eșuat (%s); încerc pagina de observații", e); an = None
    if an is None:
        try:
            an = wx_analysis()
        except Exception as e:
            log.info("riscuri 0–6 h: analiza de la stații indisponibilă (%s); doar modelele", e); an = None
    dT = dG = None
    if an is not None:
        T0 = wx_ens(models, an["time"], "t2m"); G0 = wx_ens(models, an["time"], "gust")
        if T0 is not None:
            dT = np.where(np.isfinite(an["t"]) & np.isfinite(T0), an["t"] - T0, 0.0).astype(np.float32)
        if G0 is not None and "g" in an:
            dG = np.where(np.isfinite(an["g"]) & np.isfinite(G0), an["g"] - G0, 0.0).astype(np.float32)
    leads = leads if leads is not None else list(range(30, 121, 30)) + list(EXT_LEADS)
    out = {"T": {}, "G": {}, "W": {}, "S": {}, "K": {}, "J": {}, "an": an["time"] if an else None}
    mot = nc.get("mot") if nc else None
    for L in leads:
        tv = t + timedelta(minutes=L)
        T = wx_ens(models, tv, "t2m"); G = wx_ens(models, tv, "gust"); CA = wx_ens(models, tv, "cape")
        if T is None:
            continue
        a = max(0.0, 1.0 - (tv - an["time"]).total_seconds() / 3600.0 / WX_KEEP_H) if an else 0.0
        if dT is not None:
            T = T + a * dT
        if G is not None and dG is not None:
            G = np.maximum(G + a * dG, 0.0)
        if L == 0 and an is not None and (tv - an["time"]).total_seconds() <= WX_NOW_H * 3600:
            # (22.12.2026: doar cât analiza e proaspătă; una mai veche se estompează ca în prognoză — cu EUMETNET oprit,
            # „acum” arăta la ora 23 temperatura și rafala de la ora 12)
            # acum = analiza stațiilor neschimbată (la stație = măsurătoarea); corecția se estompează doar în prognoză.
            # Analiza acoperă doar zona cu stații (fără estul cercului, R. Moldova / Ucraina): acolo rămân modelele,
            # altfel harta „acum” avea o fâșie goală la est
            T = np.where(np.isfinite(an["t"]), an["t"], T)
            if "g" in an:
                G = np.where(np.isfinite(an["g"]), an["g"], G) if G is not None else an["g"].copy()
        # precipitația îmbinată și tipul la sol la acest termen (acum: radarul și tipul la sol observat)
        if L == 0 and now is not None:
            Rr = now["rate"][PSL]
        elif nc and nc.get("fc") and 0 < L <= min(len(nc["fc"]) * NC_DT, nc.get("hz", 120)):
            Rr = nc["fc"][L // NC_DT - 1][PSL]
        elif L in (sm.get("f") or {}):
            Rr = sm["f"][L]
        else:
            Rr = None
        typ = ftyp.get(L) if ftyp else None
        if L == 0 and now is not None:
            typ = np.where(now["valid"], now["sfc"], 0)[PSL]
        rr = np.nan_to_num(Rr) if Rr is not None else np.zeros(INSIDE.shape)
        ty = np.nan_to_num(typ).astype(np.int16) if typ is not None else np.zeros(INSIDE.shape, np.int16)
        gg = np.nan_to_num(G) if G is not None else np.zeros(INSIDE.shape)
        ca = np.nan_to_num(CA) if CA is not None else np.zeros(INSIDE.shape)
        # nucleele convective din radar, mutate cu furtunile (doar primele 60 min, ca TRT)
        rk = np.zeros(INSIDE.shape)
        wgc = np.zeros(INSIDE.shape)
        if Hz is not None and L == 0:
            rk = np.nan_to_num(Hz["risk"][PSL].astype(np.float32))
            wgc = np.nan_to_num(Hz["wg"][PSL]).astype(np.float32)
            gg = np.maximum(gg, wgc)
        elif Hz is not None and mot and L <= 60:
            rk = np.nan_to_num(advect_nearest(Hz["risk"].astype(np.float32), mot, L)[PSL])
            wgc = np.nan_to_num(advect_nearest(np.nan_to_num(Hz["wg"]).astype(np.float32), mot, L)[PSL])
            gg = np.maximum(gg, wgc)
        try:
            cp = conv_probs(tv, L, mot)
        except Exception as e:
            log.info("probabilitățile de furtună la +%d min nu au putut fi calculate (%s)", L, e); cp = None
        W = np.zeros(INSIDE.shape, np.uint8)
        W[(ty == 3) & (rr >= 0.2)] = 1
        W[rr >= 10.0] = 2
        W[gg >= 55.0] = 3
        W[np.isin(ty, (2, 3)) & (rr >= 0.2) & (gg >= 50.0)] = 4
        W[(ty == 4) & (rr >= 0.1)] = 5
        if cp is not None:
            # furtună: probabilitate ≥ 40% (mediu + celule); grindină / vijelie: ≥ 15% (pragul nivelului 1 ESTOFEX)
            # grindina/măzăriche la sol înseamnă furtună doar în mediu convectiv: iarna, în aer stabil, măzărichea (snow
            # pellets) cade fără descărcări electrice (12.12.2026: „furtună” la −0,5…−7,5 °C, 11–37 dBZ, VIL < 1)
            W[(rk >= 1) | (cp[0] >= 0.4) | ((ty == 5) & (cp[0] >= 0.1))] = 6
            W[(rk >= 2) | (gg >= 90.0) | (cp[1] >= 0.15) | (cp[2] >= 0.15)] = 7
            out["S"][L] = (100 * cp[0]).astype(np.float32); out["K"][L] = (100 * cp[1]).astype(np.float32); out["J"][L] = (100 * cp[2]).astype(np.float32)
        else:
            W[(rk >= 1) | ((rr >= 5.0) & (ca >= 200.0)) | ((ty == 5) & (ca >= 100.0))] = 6
            W[(rk >= 2) | (gg >= 90.0) | ((rr >= 10.0) & (ca >= 1000.0))] = 7
        out["T"][L] = T; out["G"][L] = G if G is not None else np.full(INSIDE.shape, np.nan, np.float32)
        out["W"][L] = np.where(np.isfinite(T), W, np.nan).astype(np.float32)
    if not out["T"]:
        return None
    log.info("riscuri 0–6 h: analiza de la stații %s, corecția se estompează în %d h; modele: %s",
             an["time"].strftime("%H UTC") if an else "indisponibilă", WX_KEEP_H, ", ".join(x["lab"] for x in models))
    return out


def wx_lines(wx):
    """textul: Galați (T și rafala la +1…+6 h) și riscurile din zonă, cu primul termen la care apar"""
    if not wx:
        return []
    L = []
    pts = [h for h in (60, 120, 180, 240, 300, 360) if h in wx["T"]]
    if pts:
        tt = [("+%d h %.1f °C" % (h // 60, float(np.nanmean(wx["T"][h][GI - 2:GI + 3, GJ - 2:GJ + 3])))).replace(".", ",") for h in pts]
        gm = max(float(np.nanmax(wx["G"][h][GI - 2:GI + 3, GJ - 2:GJ + 3])) for h in pts if np.isfinite(wx["G"][h][GI - 2:GI + 3, GJ - 2:GJ + 3]).any()) if any(np.isfinite(wx["G"][h][GI - 2:GI + 3, GJ - 2:GJ + 3]).any() for h in pts) else None
        L.append("Galați, următoarele 6 ore: temperatura %s%s." % (", ".join(tt), "; rafale până la %.0f km/h" % gm if gm is not None else ""))
    found = []
    for c in range(len(WX_CLASSES) - 1, 0, -1):
        first = None; area = 0; best = None
        for h in sorted(wx["W"]):
            m = (wx["W"][h] == c) & INSIDE
            n = int(m.sum())
            if n >= 25:
                first = h if first is None else first
                if n > area:
                    area = n; best = m
        if first is not None:
            # unde: punctul zonei afectate cel mai apropiat de centrul ei (cu pragul fenomenului, ca să nu pară că e la Galați)
            ii, jj = np.nonzero(best)
            k = int(np.argmin((ii - ii.mean()) ** 2 + (jj - jj.mean()) ** 2))
            found.append("%s de la +%s, până la %d km², mai ales %s" % (WX_CLASSES[c], ("%d min" % first) if first <= 120 else ("%d h %02d" % (first // 60, first % 60)), area, where_txt(int(ii[k]), int(jj[k]))))
    L.append("Riscuri în zonă, următoarele 6 ore: " + ("; ".join(found) if found else "niciunul dintre fenomenele urmărite (ninsoare, ploaie torențială, vânt puternic, viscol, polei, furtună, grindină).") + "")
    return L


# ---------------- intensitatea de acum corectată cu pluviometrele (ca RADOLAN YW, DWD) ----------------
#   DWD corectează imaginile la 5 minute cu factorii locali ai ultimei ajustări orare radar–pluviometre (produsul YW).
#   Aici: factorul local al unei ore = log(G+0,1) − log(R+0,1) la fiecare stație fără ninsoare (T ≥ 0 °C) cu
#   precipitații, interpolat IDW (80 km); departe de stații — factorul mediu. Se face media pe ultimele 3 ore cu
#   pluviometre, se limitează la 0,1…1 (YW_MAX) și nu se aplică unde ninge la sol (T < 0 °C) — vezi yw_factor.
#   Se aplică intensității și prognozei de precipitații; reflectivitatea rămâne cea măsurată.
_YW = {}
YW_MAX = 1.0                 # factorul doar micșorează radarul: verificat (24–27.11), limitele 3 / 2 / 1,5 / 1 dau
                             # erori 0,406 / 0,403 / 0,402 / 0,400 mm/h — mărirea nu aduce nimic, doar risc


def yw_mfb24(he, store, st, rr, cc, ins):
    """rezerva când ultima oră n-a avut precipitații la stații: factorul mediu pluviometre / radar pe ultimele 24 de
       ore (perechi cu precipitații, doar stațiile fără ninsoare: T ≥ 0 °C în ora respectivă), aplicat uniform;
       None dacă sunt sub 20 de perechi"""
    gs = rs = 0.0; n = 0
    for back in range(1, 25):
        k = (he - timedelta(hours=back)).strftime("%Y%m%d%H")
        p = k1_path(k)
        if not os.path.exists(p):
            continue
        with np.load(p) as d:
            A = d["mm"]
        if A.shape != GLAT.shape:
            continue
        R = A[rr, cc].astype(np.float64)
        G = yw_station_vals(store, st, k, 4); T = yw_station_vals(store, st, k, 2)
        w = ins & np.isfinite(G) & np.isfinite(R) & np.isfinite(T) & (T >= 0.0) & ((G > 0.1) | (R > 0.1))
        gs += float(G[w].sum()); rs += float(R[w].sum()); n += int(w.sum())
    if n < 20:
        return None
    f = min(max((gs + 0.1) / (rs + 0.1), 0.1), YW_MAX)
    log.info("corecția intensității cu pluviometrele: ultima oră fără precipitații la stații → factorul mediu pe 24 h %.2f (%d perechi)", f, n)
    return (np.full(GLAT.shape, f, np.float32), "24h", n, f, np.full(GLAT.shape, math.log(f), np.float32))


def yw_station_vals(store, st, k, idx):
    """valorile orei k (AAAALLZZOO) la stații: idx 4 = precipitațiile (mm), idx 2 = temperatura (°C)"""
    k2 = "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:10])
    return np.array([(store.get(s[0], {}).get(k2) or [None] * 6)[idx] if len(store.get(s[0], {}).get(k2) or []) > idx else None
                     for s in st], dtype=float)


_YWS = {}


def yw_snow(produse=False):
    """unde ninge la sol (T < 0 °C) pe toată grila: aceeași temperatură ca tipul precipitației (met_points: analiza
       de pe hartă sau stațiile ANM aduse la relief); o dată pe oră de stații (păstrată în radar_cache). Unde nu e
       temperatură (departe de stații), corecția se aplică, ca în test_yw.py."""
    try:
        if "st" not in _MET:
            met_points(GLAT[:1, 0], GLON[0, :1], np.zeros(1))
        if _MET.get("st") is None:
            return None
        try:                                      # analiza de pe hartă (dacă există) intră în temperatură: și ea în cheie
            key = "%s|%d" % (_MET["st"][4], int(os.path.getmtime(os.path.join(CACHE, "analiza_t.npz"))))
        except OSError:
            key = _MET["st"][4]
        if key in _YWS:
            return _YWS[key]
        p = os.path.join(CACHE, "yw_ninsoare.npz")
        if produse:                               # aceeași mască (temperatura nu vine din WIS2), dar starea de bază nu primește un fișier în plus
            p = wis2.cale_stare(p)
        try:
            with np.load(p) as d:
                if str(d["key"]) == key and d["snow"].shape == GLAT.shape:
                    _YWS[key] = d["snow"].astype(bool)
                    return _YWS[key]
        except Exception:
            pass
        m = met_points(GLAT.ravel(), GLON.ravel(), relief_grid().ravel().astype(np.float64))
        if m is None:
            return None
        snow = (np.isfinite(m["T"]) & (m["T"] < 0.0)).reshape(GLAT.shape)
        np.savez_compressed(p + ".tmp.npz", key=np.array(key), snow=snow)
        os.replace(p + ".tmp.npz", p)
        _YWS[key] = snow
        log.info("corecția cu pluviometrele: ninsoare la sol (T < 0 °C) pe %.0f%% din grilă (stațiile %s UTC) — acolo nu se aplică",
                 100.0 * snow.mean(), _MET["st"][4][11:13])
        return snow
    except Exception as e:
        log.warning("corecția cu pluviometrele: masca de ninsoare nu a putut fi calculată (%s); se aplică peste tot", e)
        return None


def yw_factor(now, produse=False):
    """produse: pluviometrele lipsă se iau din WIS2 (numai pentru ce se afișează); altfel numai arhiva de bază, ca verificările adaptive să nu depindă de WIS2.
       factorul folosit (varianta „fază: log, 3 ore, ≤1, nu pe ninsoare” din test_yw.py, aleasă 14.12.2026):
       - factorul fiecărei ore doar din stațiile fără ninsoare (T ≥ 0 °C): pe ninsoare, vântul deviază fulgii peste
         pluviometru, care prinde mai puțin decât cade (WMO-SPICE; Kochendorfer et al. 2017, 2018);
       - media logaritmilor pe ultimele 3 ore cu pluviometre, apoi limitarea la 0,1…1 (ca în test);
       - nu se aplică unde ninge la sol (T < 0 °C).
       Verificat pe 64 de ore (1608 perechi stație–oră, 10–13.12.2026): pe ploaie eroarea medie absolută 0,307 → 0,291 mm/h,
       pe lapoviță 0,292 → 0,276 mm/h față de varianta precedentă (factor din toate stațiile, aplicat peste tot); pe
       ninsoare radarul rămâne necorectat (suma radar / pluviometre 0,96, față de 0,44 cu corecția). Întoarce
       (factorul, ora cea mai nouă, stațiile ei, factorul mediu) sau None."""
    he = now.replace(minute=0, second=0, microsecond=0)
    got = []
    h = he
    for _ in range(3):
        r = yw_factor_1(h, produse)
        if r is None or not re.fullmatch(r"\d{10}", str(r[1])):
            if not got and r is not None:
                got = [r]                                 # rezerva pe 24 h (fără precipitații la stații)
            break
        if got and r[1] == got[-1][1]:
            break
        got.append(r)
        hk = datetime.strptime(r[1], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        if he - hk > timedelta(hours=6):
            break
        h = hk - timedelta(hours=1)
    if not got:
        return None
    lf = np.clip(np.mean([g[4] for g in got], 0), math.log(0.1), math.log(YW_MAX))
    F = np.exp(lf).astype(np.float32)
    snow = yw_snow(produse)
    if snow is not None:
        F = np.where(snow, np.float32(1.0), F).astype(np.float32)
    mfb = float(np.exp(np.mean([math.log(max(g[3], 1e-6)) for g in got])))
    if len(got) > 1:
        log.info("corecția intensității cu pluviometrele: media pe %d ore (%s UTC), factor mediu %.2f", len(got), ", ".join(g[1][8:10] for g in got), mfb)
    return (F, got[0][1], got[0][2], mfb)


def yw_factor_1(now, produse=False):
    """factorul ultimei ore cu pluviometre la sau înainte de ora lui `now`, doar din stațiile fără ninsoare
       (T ≥ 0 °C): (factorul pe grila completă, ora, stațiile folosite, factorul mediu, log-factorul nelimitat) sau
       None. Ca în test_yw.py (factors, only = T ≥ 0 °C): sub 6 stații fără ninsoare sau sub 3 cu precipitații → factor 1."""
    try:
        store = json.load(open(os.path.join(HERE, "arhiva_orara.json"), encoding="utf-8"))
        st = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
    except Exception as e:
        log.info("corecția intensității cu pluviometrele: date indisponibile (%s)", e)
        return None
    lon = np.array([s[2] for s in st], float); lat = np.array([s[3] for s in st], float)
    rr = np.array([int(np.argmin(np.abs(GLAT[:, 0] - la))) for la in lat]); cc = np.array([int(np.argmin(np.abs(GLON[0, :] - lo))) for lo in lon])
    ins = in_zone(lat, lon)
    if produse:
        store = wis2.vedere(store)
    he = now.replace(minute=0, second=0, microsecond=0)
    for back in range(0, 4):
        k = (he - timedelta(hours=back)).strftime("%Y%m%d%H")
        if (k, produse) in _YW:
            return _YW[k, produse]
        p = k1_path(k)
        if not os.path.exists(p):
            continue
        G = yw_station_vals(store, st, k, 4)
        if (np.isfinite(G) & ins).sum() < 12:
            continue
        with np.load(p) as d:
            A = d["mm"].astype(np.float64)
        if A.shape != GLAT.shape:
            continue
        R = A[rr, cc]
        ok = ins & np.isfinite(G) & np.isfinite(R)
        wet = ok & ((R > 0.1) | (G > 0.1))
        if ok.sum() < 12 or wet.sum() < 3:
            res = yw_mfb24(he, store, st, rr, cc, ins)
            _YW[k, produse] = res
            return res
        T = yw_station_vals(store, st, k, 2)
        okf = ok & np.isfinite(T) & (T >= 0.0)
        wetf = okf & ((R > 0.1) | (G > 0.1))
        if okf.sum() < 6 or wetf.sum() < 3:
            res = (np.ones(GLAT.shape, np.float32), k, 0, 1.0, np.zeros(GLAT.shape, np.float32))
            _YW[k, produse] = res
            log.info("corecția intensității cu pluviometrele: ora %s UTC, sub 6 stații fără ninsoare sau sub 3 cu precipitații → factor 1", k[8:10])
            return res
        mfb_l = math.log((G[wetf].sum() + 0.1) / (R[wetf].sum() + 0.1))
        mfb = min(max(math.exp(mfb_l), 0.1), YW_MAX)
        fl = np.log((G[wetf] + 0.1) / (R[wetf] + 0.1)); lo_, la_ = lon[wetf], lat[wetf]
        S = 8
        gy = np.arange(0, GH, S); gx = np.arange(0, GW, S)
        Lo = GLON[np.ix_(gy, gx)]; La = GLAT[np.ix_(gy, gx)]
        d = np.hypot((Lo[..., None] - lo_) * KX, (La[..., None] - la_) * KY)
        w = np.where(d < 80.0, 1.0 / np.maximum(d, 3.0) ** 2, 0.0)
        sw = w.sum(-1)
        f = np.where(sw > 0, (w * fl).sum(-1) / np.maximum(sw, 1e-12), np.nan)
        ry = np.arange(GH) / S; rx = np.arange(GW) / S
        LF = bilinear(f, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True)
        LF = np.where(np.isfinite(LF), LF, mfb_l).astype(np.float32)          # departe de stații: factorul mediu
        F = np.exp(np.clip(LF, math.log(0.1), math.log(YW_MAX))).astype(np.float32)
        res = (F, k, int(wetf.sum()), mfb, LF)
        _YW[k, produse] = res
        log.info("corecția intensității cu pluviometrele (ca RADOLAN YW): ora %s UTC, %d stații fără ninsoare cu precipitații, factor mediu %.2f, local %.2f…%.2f",
                 k[8:10], int(wetf.sum()), mfb, float(F.min()), float(F.max()))
        return res
    return None



# =====================================================================================================
# PRODUSE DIN VOLUMUL COMPLET (doar când există convecție: reflectivitate ≥ 40 dBZ în aria radarului)
#   - VIL, apa lichidă integrată pe verticală (Greene & Clark 1972, J. Appl. Meteor. 11), Z plafonat la 56 dBZ;
#   - vârful ecourilor de 18 dBZ (ET) și înălțimea ecoului de 45 dBZ;
#   - grindina: SHI/MESH (Witt et al. 1998, Wea. Forecasting 13, 286–303) cu izotermele 0 °C și −20 °C
#     (model numeric ICON prin Open-Meteo), POH = 29·ln(ΔH) + 50, ΔH = H45 − H0 (Waldvogel et al. 1979;
#     forma din algoritmul NEXRAD, Witt et al. 1998);
#   - rafala la sol în furtuni: potențialul de rafală din VIL și vârful ecourilor (Stewart 1991, NWS Southern
#     Region; folosit de NWS pentru furtunile „puls” de vară): W = √(20,628571·VIL − 3,125·10⁻⁶·ET²) m/s.
#   Praguri de risc (categoriile ESSL / ESWD): grindină mare ≥ 2 cm (risc mediu), foarte mare ≥ 5 cm (risc sever);
#   rafale ≥ 60 km/h (risc mediu, prag de avertizare ANM), ≥ 90 km/h (risc sever, „severe wind gust” ESSL ≥ 25 m/s).
# =====================================================================================================
def isotherms(now):
    """înălțimea izotermelor 0, −15, −20 și −25 °C (m, deasupra mării) pe o grilă regulată de 1° peste tot domeniul radar,
       ora curentă (ICON prin Open-Meteo); cache 1 oră. Grila de 1° (~135 de puncte) ține cererile sub limitele API-ului
       gratuit Open-Meteo (pe minut și pe zi); cea de 0,5° (448 de puncte) depășea limita pe minut.
       19.12.2026: înainte erau doar 9 puncte între 25,6° și 30° E, iar vestul țării era extrapolat (temperatura la vârful
       ecourilor ieșea cu 3,5–4,8 °C prea caldă la vest de 23° E față de profilul ICON din punct)."""
    p = os.path.join(CACHE, "izoterme.json")
    try:
        j = json.load(open(p, encoding="utf-8"))
        if j.get("hour") == now.strftime("%Y%m%d%H") and "grid" in j:
            return j
    except Exception:
        pass
    D = 1.0
    la0 = math.floor(float(GLAT.min()) / D) * D; lo0 = math.floor(float(GLON.min()) / D) * D
    ny = int(math.ceil((float(GLAT.max()) - la0) / D)) + 1; nx = int(math.ceil((float(GLON.max()) - lo0) / D)) + 1
    pts = [(la0 + i * D, lo0 + j * D) for i in range(ny) for j in range(nx)]
    lev = [925, 850, 700, 600, 500, 400, 300]
    hv = ["freezing_level_height"] + ["temperature_%dhPa" % l for l in lev] + ["geopotential_height_%dhPa" % l for l in lev]
    key = now.strftime("%Y-%m-%dT%H:00")
    G = {k: [[None] * nx for _ in range(ny)] for k in ("h0", "h15", "h20", "h25")}
    out = {"hour": now.strftime("%Y%m%d%H"), "pts": []}
    for k0 in range(0, len(pts), 60):
        ch = pts[k0:k0 + 60]
        url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&hourly=%s&forecast_days=1&timezone=GMT"
               % (",".join("%.2f" % a for a, _ in ch), ",".join("%.2f" % b for _, b in ch), ",".join(hv)))
        req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/2.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read().decode())
        if isinstance(data, dict):
            data = [data]
        for (la, lo), d in zip(ch, data):
            h = d["hourly"]
            if key not in h["time"]:
                continue
            i = h["time"].index(key)
            h0 = h["freezing_level_height"][i]
            T = [h["temperature_%dhPa" % l][i] for l in lev]; Z = [h["geopotential_height_%dhPa" % l][i] for l in lev]
            def hiso(tc):                             # înălțimea izotermei tc (°C) pe profilul la niveluri de presiune
                for k in range(len(lev) - 1):
                    if T[k] is None or T[k + 1] is None or Z[k] is None or Z[k + 1] is None:
                        continue
                    if T[k] >= tc >= T[k + 1]:
                        return Z[k] + (Z[k + 1] - Z[k]) * (T[k] - tc) / (T[k] - T[k + 1] + 1e-9)
                return None
            h20, h15, h25 = hiso(-20.0), hiso(-15.0), hiso(-25.0)
            if h0 is None or h20 is None:
                continue
            gi, gj = int(round((la - la0) / D)), int(round((lo - lo0) / D))
            G["h0"][gi][gj], G["h20"][gi][gj] = float(h0), float(h20)
            G["h15"][gi][gj] = float(h15) if h15 is not None else None
            G["h25"][gi][gj] = float(h25) if h25 is not None else None
            out["pts"].append([la, lo, float(h0), float(h20),
                               float(h15) if h15 is not None else float("nan"), float(h25) if h25 is not None else float("nan")])
    out["grid"] = {"lat0": la0, "lon0": lo0, "d": D, "ny": ny, "nx": nx, **G}
    if len(out["pts"]) >= 0.8 * len(pts):
        with open(p + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(out, fh)
        os.replace(p + ".tmp", p)
        return out
    raise RuntimeError("izotermele nu pot fi calculate din model")


def nwp_surface(now):
    """INCA (Haiden et al. 2011): în prognoza imediată temperatura = analiza la stații + tendința modelului numeric.
       Aici: T 2 m, Td 2 m și izoterma 0 °C din ICON (Open-Meteo) în 9 puncte, orele now−1 … now+7; cache 1 oră."""
    p = os.path.join(CACHE, "icon_sol.json")
    try:
        j = json.load(open(p, encoding="utf-8"))
        if j.get("hour") == now.strftime("%Y%m%d%H") and all(len(r[2]) == 9 for r in j.get("pts", [])):
            return j
    except Exception:
        pass
    lats = [43.6, 45.4, 47.2]; lons = [25.6, 27.8, 30.0]
    pts = [(a, b) for a in lats for b in lons]
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&hourly=temperature_2m,dew_point_2m,freezing_level_height"
           "&models=icon_seamless&past_days=1&forecast_days=2&timezone=GMT"
           % (",".join(str(a) for a, _ in pts), ",".join(str(b) for _, b in pts)))
    req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/2.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
    if isinstance(data, dict):
        data = [data]
    h0 = now.replace(minute=0, second=0, microsecond=0)
    hours = [(h0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:00") for k in range(-1, 8)]     # până la +7 h (prognoza de 6 ore)
    out = {"hour": now.strftime("%Y%m%d%H"), "t0": (h0 - timedelta(hours=1)).strftime("%Y%m%d%H"), "pts": []}
    for (la, lo), d in zip(pts, data):
        h = d["hourly"]
        try:
            ii = [h["time"].index(k) for k in hours]
            rows = [[h["temperature_2m"][i], h["dew_point_2m"][i], h["freezing_level_height"][i]] for i in ii]
        except (ValueError, KeyError):
            continue
        if all(v is not None for r_ in rows for v in r_):
            out["pts"].append([la, lo, rows])
    if len(out["pts"]) >= 4:
        json.dump(out, open(p, "w", encoding="utf-8"))
        return out
    raise RuntimeError("temperatura la sol din model nu e disponibilă")


def nwp_trend(nwp, t_an, t_fc, lat, lon):
    """tendința modelului între momentul analizei și momentul prognozei (interpolare liniară în timp între ore,
       IDW în spațiu): (ΔT, ΔTd, ΔH0) în puncte"""
    t0 = datetime.strptime(nwp["t0"], "%Y%m%d%H").replace(tzinfo=timezone.utc)

    def at(t):
        x = (t - t0).total_seconds() / 3600.0
        nh = min(len(r[2]) for r in nwp["pts"]) - 2
        k = int(min(max(math.floor(x), 0), nh)); f = min(max(x - k, 0.0), 1.0)
        return np.array([[(1 - f) * a + f * b for a, b in zip(r[2][k], r[2][k + 1])] for r in nwp["pts"]])
    D = at(t_fc) - at(t_an)
    P = np.array([[r[0], r[1]] for r in nwp["pts"]], float)
    d = np.hypot((lat[:, None] - P[None, :, 0]) * KY, (lon[:, None] - P[None, :, 1]) * KX)
    w = 1.0 / np.maximum(d, 5.0) ** 2; w /= w.sum(1, keepdims=True)
    return w @ D[:, 0], w @ D[:, 1], w @ D[:, 2]


def fc_surface_types(C, nc, t, Hz, ext=None):
    """tipul precipitației la sol în prognoză, ca INCA: precipitația prognozată (S-PROG) + relieful + temperatura la sol
       prognozată = analiza de acum la stații + tendința ICON; baza stratului de topire = cea observată acum + tendința
       izotermei 0 °C din ICON; clasa hidrometeorilor și grindina (TRT) sunt mutate odată cu celulele."""
    try:
        nwp = nwp_surface(t)
    except Exception as e:
        log.info("tendința ICON la sol nu e disponibilă (%s); tipul în prognoză folosește temperatura de acum", e)
        nwp = None
    lat = GLAT[PSL].ravel(); lon = GLON[PSL].ravel(); hz = relief_grid()[PSL].ravel().astype(np.float64)
    met = met_points(lat, lon, hz)
    mlb0 = C["mlb"][PSL].ravel().astype(np.float64)
    cls_now = C.get("cls_g", C["cls"]).astype(np.float32)
    out = {}
    nfl = (len(nc["fc"]) * NC_DT) if nc and nc.get("fc") else 0
    todo = [(lead, nc["fc"][lead // NC_DT - 1][PSL]) for lead in range(10, nfl + 1, 10)] if nfl else []
    if ext and not (nc and nc.get("lag")):
        todo += [(lead, ext["f"][lead]) for lead in EXT_LEADS]
    for lead, Rl in todo:
        R = Rl.ravel()
        pm = np.nan_to_num(R) >= 0.1
        typ = np.full(R.shape, np.nan, np.float32)
        typ[np.isfinite(R)] = 0
        if pm.any():
            # clasa hidrometeorilor mutată cu celulele are sens doar în primele 2 ore; după aceea, ploaie (tipul îl dau
            # temperatura umedă la sol și baza stratului de topire, ca în INCA)
            cl = advect_nearest(cls_now, nc["mot"], lead)[PSL].ravel()[pm] if lead <= max(120, nfl) and nc and nc.get("mot") else np.full(int(pm.sum()), 3, np.float32)
            if Hz is not None and lead <= 60 and nc and nc.get("mot"):
                cl = np.where(advect_nearest(Hz["hail"].astype(np.float32), nc["mot"], lead)[PSL].ravel()[pm] >= 1, 10, cl)
            mlb = mlb0[pm].copy(); mt = None
            if met is not None:
                T = met["T"][pm].copy(); Td = met["Td"][pm].copy()
                if nwp is not None:
                    dT, dTd, dH = nwp_trend(nwp, t, t + timedelta(minutes=lead), lat[pm], lon[pm])
                    T = T + dT; Td = np.minimum(Td + dTd, T); mlb = mlb + dH
                mt = {"T": T, "Td": Td, "Tw": wet_bulb(T, Td)}
            elif nwp is not None:
                mlb = mlb + nwp_trend(nwp, t, t + timedelta(minutes=lead), lat[pm], lon[pm])[2]
            typ[pm] = surface_type(cl, hz[pm], mlb, mt)
        out[lead] = typ.reshape(PH, PW)
    return out


def _iso_fields(iso, lat, lon):
    """H0, H15, H20, H25 (m) în punctele (lat, lon). Grila de 0,5°: interpolare biliniară, golurile grilei umplute cu
       valoarea validă cea mai apropiată. Cache vechi (9 puncte): IDW ca înainte; −15 și −25 °C lipsă se iau liniar din
       0 și −20 °C."""
    g = iso.get("grid")
    if g:
        from scipy.ndimage import distance_transform_edt
        def fill(name, fb=None):
            A = np.array([[np.nan if v is None else v for v in row] for row in g[name]], float)
            if fb is not None:
                A = np.where(np.isfinite(A), A, fb)
            bad = ~np.isfinite(A)
            if bad.all():
                return None
            if bad.any():
                idx = distance_transform_edt(bad, return_distances=False, return_indices=True)
                A = A[tuple(idx)]
            return A
        A0, A20 = fill("h0"), fill("h20")
        A15 = fill("h15", A0 + 0.75 * (A20 - A0)); A25 = fill("h25", A20 + 0.25 * (A20 - A0))
        fi = np.clip((lat - g["lat0"]) / g["d"], 0, g["ny"] - 1.000001); fj = np.clip((lon - g["lon0"]) / g["d"], 0, g["nx"] - 1.000001)
        i0 = np.floor(fi).astype(int); j0 = np.floor(fj).astype(int); a = fi - i0; b = fj - j0
        bil = lambda A: (A[i0, j0] * (1 - a) * (1 - b) + A[i0, j0 + 1] * (1 - a) * b + A[i0 + 1, j0] * a * (1 - b) + A[i0 + 1, j0 + 1] * a * b)
        return bil(A0), bil(A15), bil(A20), bil(A25)
    P = np.array(iso["pts"], float)
    d = np.hypot((lat[:, None] - P[None, :, 0]) * KY, (lon[:, None] - P[None, :, 1]) * KX)
    w = 1.0 / np.maximum(d, 5.0) ** 2
    H0 = (w * P[None, :, 2]).sum(1) / w.sum(1); H20 = (w * P[None, :, 3]).sum(1) / w.sum(1)
    def col(j, fb):
        if P.shape[1] <= j:
            return fb
        v = P[:, j]; ok = np.isfinite(v)
        if not ok.any():
            return fb
        ww = w * ok[None, :]
        r = (ww * np.nan_to_num(v)[None, :]).sum(1) / np.maximum(ww.sum(1), 1e-12)
        return np.where(ww.sum(1) > 0, r, fb)
    return H0, col(4, H0 + 0.75 * (H20 - H0)), H20, col(5, H20 + 0.25 * (H20 - H0))


def iso_temp(iso, lat, lon, h):
    """temperatura (°C) la înălțimea h (m) în punctele (lat, lon): interpolare liniară între izotermele 0, −15, −20 și
       −25 °C din model; peste −25 °C și sub 0 °C, extrapolare cu panta segmentului vecin"""
    H0, H15, H20, H25 = _iso_fields(iso, lat, lon)
    K = np.stack([H0, H15, H20, H25], 0); Tk = np.array([0.0, -15.0, -20.0, -25.0])
    K = np.maximum.accumulate(K, 0)                    # înălțimile cresc cu temperatura care scade
    out = np.full(h.shape, np.nan, np.float64)
    for a in range(3):
        lo, hi = K[a], K[a + 1]
        m = (h >= lo) & (h <= hi)
        out = np.where(m & np.isnan(out), Tk[a] + (Tk[a + 1] - Tk[a]) * (h - lo) / np.maximum(hi - lo, 1.0), out)
    s_top = (Tk[3] - Tk[2]) / np.maximum(K[3] - K[2], 1.0)       # °C/m deasupra izotermei −25 °C
    s_bot = (Tk[1] - Tk[0]) / np.maximum(K[1] - K[0], 1.0)       # sub izoterma 0 °C
    out = np.where(np.isnan(out) & (h > K[3]), Tk[3] + s_top * (h - K[3]), out)
    out = np.where(np.isnan(out) & (h < K[0]), Tk[0] + s_bot * (h - K[0]), out)
    return np.where(np.isfinite(h), out, np.nan)


def iso_at(iso, lat, lon):
    H0, _, H20, _ = _iso_fields(iso, lat, lon)
    return H0, H20


def vol_geometry(code, root, tilts, pix):
    """porțile pe toate elevațiile pentru punctele radarului (cache)"""
    w = root.get("where", {})
    lat0, lon0, h0 = float(w["lat"]), float(w["lon"]), float(w.get("height", 0.0))
    sig = json.dumps([code, round(lat0, 4), round(lon0, 4), round(h0), [[round(t["el"], 2), t["nrays"], t["nbins"], t["rscale"], t["rstart"]] for t in tilts], int(pix.size), GH, GW])
    key = hashlib.md5(sig.encode()).hexdigest()[:10]
    p = os.path.join(CACHE, "vgeom_%s_%s.npz" % (code, key))
    if os.path.exists(p):
        with np.load(p) as d:
            return {k: d[k] for k in d.files}
    az, s = az_range(lat0, lon0, GLAT.ravel()[pix], GLON.ravel()[pix])
    ne = len(tilts)
    bins = np.full((ne, pix.size), -1, np.int32); rays = np.zeros((ne, pix.size), np.int32); hb = np.full((ne, pix.size), np.nan, np.float32)
    for k, t in enumerate(tilts):
        r, h = slant_from_ground(s, t["el"], h0)
        ib = np.floor((r - t["rstart"]) / t["rscale"]).astype(np.int32)
        ok = (ib >= 0) & (ib < t["nbins"])
        bins[k, ok] = ib[ok]; hb[k] = h
        rays[k] = (np.floor(az / (360.0 / t["nrays"])).astype(np.int32)) % t["nrays"]
    g = {"bins": bins, "rays": rays, "h": hb}
    np.savez_compressed(p + ".tmp.npz", **g)
    os.replace(p + ".tmp.npz", p)
    return g


def column_products(res, iso):
    """VIL, ET18, H45, MESH, POH și rafala Stewart pentru punctele unui radar (volumul complet de reflectivitate)"""
    code, ts, pix = res["code"], res["ts"], res["pix"]
    names = ["dataset%d" % k for k in range(1, 21)]
    root, sz = read_volume(code, ts, "dBZ", names)
    tilts = sorted(sz.values(), key=lambda t: t["el"])
    tilts = [t for t in tilts if t["el"] <= 30]
    vg = vol_geometry(code, root, tilts, pix)
    ne = len(tilts)
    Z = np.full((ne, pix.size), np.nan, np.float32)
    for k, t in enumerate(tilts):
        v = decode(t)
        ok = vg["bins"][k] >= 0
        Z[k, ok] = v[vg["rays"][k][ok], vg["bins"][k][ok]]
    Z = np.where(np.isneginf(Z), np.nan, Z)
    # ecourile fixe și nemeteorologice de la elevația joasă nu trebuie să intre în coloană: punctele marcate ca
    # nemeteorologice la sol (clasele 1, 2) sunt excluse
    bad = np.isin(res["cls"], (1, 2))
    Z[:, bad] = np.nan
    H = vg["h"].astype(np.float64)
    lat, lon = GLAT.ravel()[pix], GLON.ravel()[pix]
    H0, H20 = iso_at(iso, lat, lon)
    Zc = np.minimum(np.nan_to_num(Z, nan=-99.0), 56.0)
    zl = np.where(Zc > -50, 10 ** (Zc / 10.0), 0.0)
    # VIL (kg/m²), trapez pe straturile dintre elevații
    q = 3.44e-6 * zl ** (4.0 / 7.0)
    dh = np.diff(H, axis=0)
    vil = np.nansum(0.5 * (q[1:] + q[:-1]) * np.where(dh > 0, dh, 0), 0)
    # vârfurile ecourilor
    def top(thr):
        m = np.nan_to_num(Z, nan=-99.0) >= thr
        hh = np.where(m, H, -np.inf).max(0)
        return np.where(np.isfinite(hh), hh, np.nan)
    et18 = top(18.0); h45 = top(45.0)
    # temperatura la vârful ecourilor (EUMeTrain, Cb & MCS, „Key Parameters” — radar Tops: la −15 °C încep precipitațiile,
    # la −25 °C șansa de tunete e considerabilă); izotermele din același profil ICON ca pentru MESH/POH
    ett = iso_temp(iso, lat, lon, et18)
    # SHI / MESH (Witt et al. 1998)
    Zh = np.nan_to_num(Z, nan=-99.0)
    WZ = np.clip((Zh - 40.0) / 10.0, 0, 1)
    E = 5e-6 * 10 ** (0.084 * np.minimum(Zh, 80)) * WZ
    WT = np.clip((H - H0[None, :]) / np.maximum(H20 - H0, 100.0)[None, :], 0, 1)
    f = WT * E
    shi = 0.1 * np.sum(0.5 * (f[1:] + f[:-1]) * np.where(dh > 0, dh, 0), 0)
    mesh = 2.54 * np.sqrt(np.maximum(shi, 0))           # mm
    # POH
    dH = (h45 - H0) / 1000.0
    poh = np.where(np.isfinite(dH) & (dH > 0), np.clip(29 * np.log(np.maximum(dH, 1e-6)) + 50, 0, 100), 0.0)
    # rafala potențială (Stewart 1991) — doar în nucleele convective (VIL ≥ 10 kg/m² și ecou ≥ 40 dBZ)
    et_m = np.nan_to_num(et18, nan=0.0)
    wg2 = 20.628571 * vil - 3.125e-6 * et_m ** 2
    conv = (vil >= 10) & (np.nanmax(np.where(np.isnan(Z), -99, Z), 0) >= 40)
    wg = np.where(conv & (wg2 > 0), np.sqrt(np.maximum(wg2, 0)) * 3.6, np.nan)     # km/h
    seen = np.isfinite(Z).any(0)
    return {"vil": np.where(seen, vil, np.nan).astype(np.float32), "et18": et18.astype(np.float32), "ett": ett.astype(np.float32), "h45": h45.astype(np.float32),
            "mesh": np.where(seen, mesh, np.nan).astype(np.float32), "poh": np.where(seen, poh, np.nan).astype(np.float32),
            "wg": wg.astype(np.float32), "ntilt": ne}


def hazards(per, iso_ok):
    """compozitul produselor de volum (în fiecare punct radarul cel mai apropiat) și zonele de risc"""
    n = GH * GW
    best = np.full(n, np.inf, np.float32)
    out = {k: np.full(n, np.nan, np.float32) for k in ("vil", "et18", "ett", "mesh", "poh", "wg")}
    for code, r in per.items():
        cp = r.get("col")
        if cp is None:
            continue
        take = r["s"] < best[r["pix"]]
        idx = r["pix"][take]
        best[idx] = r["s"][take]
        for k in out:
            if k in cp:
                out[k][idx] = cp[k][take]
    for k in out:
        out[k] = out[k].reshape(GH, GW)
    # nucleu convectiv: VIL ≥ 15 kg/m² (în ploaia stratiformă, banda strălucitoare lărgită de fascicul la distanță mare
    # poate ridica artificial ecoul de 45 dBZ peste izoterma 0 °C — limită cunoscută a POH/MESH, Witt et al. 1998)
    core = np.nan_to_num(out["vil"]) >= 15
    hail = np.zeros((GH, GW), np.uint8)
    hail[(np.nan_to_num(out["poh"]) >= 50) & core] = 1
    hail[(np.nan_to_num(out["mesh"]) >= 20) & core] = 2
    hail[(np.nan_to_num(out["mesh"]) >= 50) & core] = 3
    wind = np.zeros((GH, GW), np.uint8)
    wind[np.nan_to_num(out["wg"]) >= 60] = 1
    wind[np.nan_to_num(out["wg"]) >= 90] = 2
    risk = np.zeros((GH, GW), np.uint8)
    risk[hail == 1] = 1
    risk[(hail == 2) | (wind == 1)] = 2
    risk[(hail == 3) | (wind == 2)] = 3
    out.update({"hail": hail, "wind": wind, "risk": risk})
    return out


def advect_nearest(F, mot, minutes):
    """mută câmpul F înainte cu `minutes` după câmpul de deplasare (persistență lagrangiană)"""
    U = mot["u"] * minutes / 60.0; V = -mot["v"] * minutes / 60.0
    Y, X = np.meshgrid(np.arange(GH, dtype=np.float64), np.arange(GW, dtype=np.float64), indexing="ij")
    oy, ox = Y - V, X - U
    for _ in range(2):
        oy = Y - bilinear(V, (Y + oy) / 2, (X + ox) / 2, edge=True)
        ox = X - bilinear(U, (Y + oy) / 2, (X + ox) / 2, edge=True)
    iy = np.round(oy).astype(int); ix = np.round(ox).astype(int)
    ok = (iy >= 0) & (ix >= 0) & (iy < GH) & (ix < GW)
    out = np.zeros_like(F)
    out[ok] = F[iy[ok], ix[ok]]
    return out


# ---------------- GitHub ----------------
GH_API = os.environ.get("ALARO_GH_API", "https://api.github.com")


def gh_conf():
    p = os.path.join(HERE, "github.txt")
    if not os.path.exists(p):
        return None
    c = {}
    for line in open(p, encoding="utf-8-sig"):
        if "=" in line:
            k, v = line.split("=", 1); c[k.strip().lower()] = v.strip()
    return c if c.get("repo") and c.get("token") else None


def gh(conf, method, path, data=None, ok404=False):
    url = GH_API + path if path == "/graphql" else "%s/repos/%s%s" % (GH_API, conf["repo"], path)
    body = json.dumps(data).encode() if data is not None else None
    for i in range(5):
        req = urllib.request.Request(url, data=body, method=method, headers={
            "Authorization": "Bearer " + conf["token"], "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "HartiMeteo/1.0", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if ok404 and e.code in (403, 404, 409, 422):
                return {"_status": e.code, "_msg": msg}
            raise RuntimeError("GitHub %s %s -> %s %s" % (method, path, e.code, msg))
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            if i == 4:
                raise
            time.sleep(5 * (i + 1))




# ---------------- publicare ----------------
def publish():
    from publicare import amprente, incarca, inventar, muta_ramura, pastreaza, trimite_git, verifica_sursa
    conf = gh_conf()
    if not conf:
        return
    verifica_sursa(conf["repo"])
    mine = [("radar.html", os.path.join(HERE, "radar.html"))] if os.path.exists(os.path.join(HERE, "radar.html")) else []
    if os.path.exists(os.path.join(HERE, "radar_analizor.html")):
        mine.append(("radar_analizor.html", os.path.join(HERE, "radar_analizor.html")))
    for nm in sorted(os.listdir(OUT)):
        if nm.endswith((".dat", ".png", ".js")) and not nm.endswith(".key"):
            mine.append(("radar/" + nm, os.path.join(OUT, nm)))
    # pagina „Drumuri” (drumuri.py scrie fișierele; se publică aici, ca să nu existe două publicări simultane)
    dd = os.path.join(HERE, "drumuri")
    if os.path.exists(os.path.join(HERE, "drumuri.html")) and os.path.isdir(dd):
        mine.append(("drumuri.html", os.path.join(HERE, "drumuri.html")))
        for nm in sorted(os.listdir(dd)):
            if nm.endswith((".dat", ".js")):
                mine.append(("drumuri/" + nm, os.path.join(dd, nm)))
    # pagina „Drumuri România” (drumuri.py cu DRUM_ZONA=tara scrie în drumuri_date/tara/pagina, care e în memoria rulărilor)
    dt = os.path.join(HERE, "drumuri_date", "tara", "pagina")
    if os.path.exists(os.path.join(HERE, "drumuri_ro.html")) and os.path.exists(os.path.join(dt, "index.js")):
        mine.append(("drumuri_ro.html", os.path.join(HERE, "drumuri_ro.html")))
        for nm in sorted(os.listdir(dt)):
            if nm.endswith((".dat", ".js")):
                mine.append(("drumuri_tara/" + nm, os.path.join(dt, nm)))
    # pagina „Inundații” (inundatii.py scrie inundatii/index.js; tot aici se publică)
    di = os.path.join(HERE, "inundatii")
    if os.path.exists(os.path.join(HERE, "inundatii.html")) and os.path.exists(os.path.join(di, "index.js")):
        mine.append(("inundatii.html", os.path.join(HERE, "inundatii.html")))
        mine.append(("inundatii/index.js", os.path.join(di, "index.js")))
        # inundațiile pe toată țara (inundatii_tara.py scrie inundatii/tara/)
        dit = os.path.join(di, "tara")
        if os.path.isdir(dit):
            for nm in sorted(os.listdir(dit)):
                if nm.endswith((".dat", ".js")):
                    mine.append(("inundatii/tara/" + nm, os.path.join(dit, nm)))
    # pagina „Evaluare” (evaluare.py scrie evaluare/index.js și arhiva zilnică evaluare/zile.json)
    # fișierele paginii stau în drumuri_date/evaluare_pagina (în memoria rulărilor); dosarul „evaluare” de lângă
    # script nu e în memorie, deci între două rulări ale evaluării lipsea și pagina dispărea de pe site
    de = os.path.join(HERE, "drumuri_date", "evaluare_pagina")
    if not os.path.exists(os.path.join(de, "index.js")):
        de = os.path.join(HERE, "evaluare")
    have_eval = os.path.exists(os.path.join(HERE, "evaluare.html")) and os.path.exists(os.path.join(de, "index.js"))
    if have_eval:
        mine.append(("evaluare.html", os.path.join(HERE, "evaluare.html")))
        for nm in ("index.js", "zile.json", "ponderi.js"):
            if os.path.exists(os.path.join(de, nm)):
                mine.append(("evaluare/" + nm, os.path.join(de, nm)))
    ja = os.path.join(CACHE, "audit", "galati.json")  # jurnalul auditului (audit_local.py)
    if have_eval and os.path.exists(ja):
        mine.append(("evaluare/galati.json", ja))
    # instabilitatea și furtunile 0–12 h (instabilitate.py scrie în radar_cache/inst_pagina; se publică aici)
    dn = os.path.join(CACHE, "inst_pagina")
    if os.path.exists(os.path.join(dn, "index.js")):
        for nm in sorted(os.listdir(dn)):
            if nm.endswith((".dat", ".js")):
                mine.append(("instabilitate/" + nm, os.path.join(dn, nm)))
    # pagina „Meteograme” (statică: datele se cer direct de la Open-Meteo, din browser)
    if os.path.exists(os.path.join(HERE, "meteograme.html")):
        mine.append(("meteograme.html", os.path.join(HERE, "meteograme.html")))
    if os.path.exists(os.path.join(HERE, "meteograma.html")):          # meteograma (24 h măsurat + 10 zile, 7 modele)
        mine.append(("meteograma.html", os.path.join(HERE, "meteograma.html")))
    # pagina „Prognoza lunară și sezonieră” (statică: EC46 și SEAS5 se cer direct de la Open-Meteo, din browser)
    if os.path.exists(os.path.join(HERE, "sezonier.html")):
        mine.append(("sezonier.html", os.path.join(HERE, "sezonier.html")))
    # pagina „Satelit” (statică: imaginile EUMETSAT se cer direct din browser)
    if os.path.exists(os.path.join(HERE, "satelit.html")):
        mine.append(("satelit.html", os.path.join(HERE, "satelit.html")))
    if os.path.exists(os.path.join(HERE, "satelit_culori.js")):       # infraroșu colorat și „sandwich” (24.12.2026)
        mine.append(("satelit_culori.js", os.path.join(HERE, "satelit_culori.js")))
    # pagina „Precipitații 0–8 h” (datele ei sunt în radar/: mg_ultima.dat, mg_index.js)
    if os.path.exists(os.path.join(HERE, "merge.html")):
        mine.append(("merge.html", os.path.join(HERE, "merge.html")))
    # portalul (îl publică și obs_harti.py, o dată pe oră; aici o schimbare ajunge pe site în câteva minute)
    if os.path.exists(os.path.join(HERE, "portal.html")):
        mine.append(("portal.html", os.path.join(HERE, "portal.html")))
    if os.path.exists(os.path.join(HERE, "roza_portal.js")):          # roza vânturilor de pe portal (21.12.2026)
        mine.append(("roza_portal.js", os.path.join(HERE, "roza_portal.js")))
    if os.path.exists(os.path.join(HERE, "teren.html")):              # formularul pentru notele de teren (23.12.2026)
        mine.append(("teren.html", os.path.join(HERE, "teren.html")))
    # aplicația de telefon (statică, în dosarul ei, ca lucrătorul de fundal să nu atingă restul site-ului)
    da = os.path.join(HERE, "aplicatie")
    if os.path.isdir(da):
        for nm in sorted(os.listdir(da)):
            if nm.endswith((".html", ".js", ".webmanifest", ".png")):
                mine.append(("aplicatie/" + nm, os.path.join(da, nm)))
    # gh-pages e scris și de obs_harti.py și imgw.py: fiecare publicare pornește de la ce e publicat și înlocuiește doar fișierele ei.
    # Ca două publicări simultane să nu se suprascrie (cea mai lentă ar readuce fișierele vechi ale celeilalte),
    # ramura se mută doar dacă e încă la versiunea citită la început, verificat de GitHub în aceeași operație
    # (publicare.muta_ramura); altfel se reface cu versiunea nouă.
    # PUBLICARE_GIT=1 (numai în flux): toate fișierele pleacă într-un singur push; fără ea, ca înainte, pe rând prin API
    prin_git = os.environ.get("PUBLICARE_GIT") == "1"
    sent = 0
    for attempt in range(5):
        ref = gh(conf, "GET", "/git/refs/heads/gh-pages", ok404=True)
        if ref.get("_status") or "object" not in ref:
            raise RuntimeError("Nu pot citi ramura gh-pages pentru publicarea radarului")
        com = gh(conf, "GET", "/git/commits/" + ref["object"]["sha"])
        t = gh(conf, "GET", "/git/trees/%s?recursive=1" % com["tree"]["sha"])
        existing = inventar(t)                        # un arbore citit incomplet oprește publicarea
        tree = pastreaza(existing, mine, observatii=False)
        if prin_git:
            entries, uploaded = amprente(mine, set(existing.values()))
            if existing == {e["path"]: e["sha"] for e in tree + entries}:
                log.info("nicio schimbare de publicat")
                return
            t0 = time.time()
            csha = trimite_git(conf, ref["object"]["sha"], tree + entries, mine, "radar Galați")
            if csha:
                sent += uploaded
                log.info("fișiere trimise prin git: %.1f s", time.time() - t0)
                if muta_ramura(gh, conf, ref["object"]["sha"], csha):
                    break
                log.info("publicare radar: între timp s-a publicat altceva (observațiile); reiau cu versiunea nouă")
                time.sleep(2)
                continue
            prin_git = False                          # git nu a mers; ramura e neatinsă: calea veche, prin API
        entries, uploaded = incarca(mine, set(existing.values()), lambda body: gh(conf, "POST", "/git/blobs", body)["sha"])
        tree.extend(entries)
        sent += uploaded
        if existing == {e["path"]: e["sha"] for e in tree}:
            log.info("nicio schimbare de publicat")
            return
        tsha = gh(conf, "POST", "/git/trees", {"tree": tree})["sha"]
        csha = gh(conf, "POST", "/git/commits", {"message": "radar Galați", "tree": tsha, "parents": []})["sha"]
        if not muta_ramura(gh, conf, ref["object"]["sha"], csha):
            log.info("publicare radar: între timp s-a publicat altceva (observațiile); reiau cu versiunea nouă")
            time.sleep(2)
            continue
        break
    else:
        raise RuntimeError("Conflict repetat la publicarea radarului")
    log.info("publicat radar (%d fișiere trimise)", sent)


def ro_num(s):
    """numerele zecimale cu virgulă (scrierea românească) în textele paginii: 2.3 mm/h → 2,3 mm/h; datele
       (06.12.2026) și orele (22:25) rămân neschimbate"""
    # „06.12 12 UTC” (zi.lună + ora rulării) e o dată, nu un număr zecimal
    return re.sub(r"(?<![\d.])(\d+)\.(\d+)(?![\d.])(?! \d{2} UTC)", r"\1,\2", s) if isinstance(s, str) else s


# =====================================================================================================
# PROGNOZA RADAR 0–3 h (refăcută la 14.12.2026)
#   De ce: verificarea din 13.12.2026 (prognozele emise la 19:40–21:05 UTC, ninsoare și lapoviță în destrămare)
#   a arătat prognoza veche (S-PROG în dBR, amestec cu modelele, corecția cu pluviometrele aplicată separat) mai slabă
#   decât persistența la toate termenele: FSS 0,46 față de 0,73 la +30 min pentru 0,5 mm/h, aria ≥ 0,5 mm/h ținută
#   la ~10 000 km² cât cea observată scădea de la 7 471 la 1 833 km², ecourile sub 10 dBZ tăiate (ninsoarea slabă).
#   Acum, pentru pagina Radar și pentru primele 2 ore ale paginii „Precipitații 0–8 h”:
#   - extrapolarea lagrangiană (schema semi-lagrangiană înapoi, Germann & Zawadzki 2002, Mon. Wea. Rev. 130) a
#     intensității AFIȘATE (cu evaporarea și corecția cu pluviometrele) și a reflectivității ecourilor de precipitații,
#     de la orice valoare (deci și ninsoarea slabă de 5–10 dBZ): la +0 prognoza e identică cu imaginea, pe aceeași scară;
#   - netezirea gaussiană pe termen (σ din NL_SIGMA), aleasă pe banca de test (test_prognoza.py) după FSS;
#   - probabilitatea ≥ 0,1 / 0,5 / 2 mm/h: fracția din vecinătatea originii lagrangiene (Germann & Zawadzki 2004,
#     J. Appl. Meteor. 43), raza pe termen din NL_RADIUS, aleasă pe banca de test după scorul Brier;
#   - fără modele în 0–3 h (nu există o arhivă a modelelor pe care să se poată arăta un câștig);
#   - garda de calitate (nl_guard): un termen apare pe pagină doar dacă verificarea continuă (ultimele 7 zile) arată
#     că bate persistența; până la cel puțin NL_GUARD_MIN cazuri cu precipitații decide rezultatul băncii de test.
NL_STEPS = 36                                   # 3 ore la 5 minute
NL_LEADS = tuple(range(10, 181, 10))
NL_PTH = ((0.1, "pa"), (0.5, "pb"), (2.0, "pc"))
# parametrii aleși pe banca de test (test_prognoza.py, rularea din 13–14.12.2026: 141 de emisii cu precipitații,
# 10.12 22:30 – 13.12 22:00 UTC, compozitele refăcute din volumele ANM):
#   - netezirea gaussiană (σ = 2 / 4 / 8 km) n-a îmbunătățit FSS la niciun prag și niciun termen → fără netezire;
#   - extrapolarea a bătut persistența la ≥ 0,1 și ≥ 0,5 mm/h la toate termenele +10 … +180 min, pe 9 și 31 km
#     (≥ 0,5 mm/h, 31 km: 0,985/0,980 la +10, 0,823/0,799 la +60, 0,672/0,643 la +120, 0,559/0,517 la +180);
#   - la ≥ 2 mm/h doar până la +60 min (9 km) / +70 min (31 km), iar reflectivitatea ≥ 25 dBZ până la +70 min
#     (9 km: 0,529/0,528; 31 km: 0,681/0,671) → reflectivitatea prognozată se afișează până la +70 min;
#   - raza probabilității cu scorul Brier cel mai mic: 4 km (+10), 8 (+20), 16 (+30), 24 (+40), 32 (+50), 48 km de la
#     +60 (cea mai mare încercată); probabilitatea se afișează unde Brier e cu ≥ 5 % mai bun decât climatologia:
#     ≥ 0,1 și ≥ 0,5 mm/h la toate termenele, ≥ 2 mm/h până la +130 min.
NL_SIGMA = {}
NL_RADIUS = {10: 4, 20: 8, 30: 16, 40: 24, 50: 32, **{L: 48 for L in range(60, 181, 10)}}
NL_BANK_OK = tuple(range(10, 181, 10))
NL_ZH = 70                                      # orizontul reflectivității prognozate (min), din banca de test
# 20.12.2026: orizontul reflectivității se decide acum ca la intensitate, prin verificare continuă: termenul cel mai lung
# până la care reflectivitatea prognozată bate (sau egalează) persistența la FSS pe 31 km, la ZH_THR dBZ. Pragul de
# 18 dBZ este echivalentul a 0,5 mm/h (Marshall–Palmer, Z = 200·R^1,6), pragul garzii intensității: înainte banca de test
# folosea 25 dBZ (~1,3 mm/h), un prag mai sever, de aici orizontul mai scurt (70 min față de 160 min la „Tip la sol”).
# Până se strâng NL_GUARD_MIN cazuri la un termen, rămâne valoarea din banca de test (NL_ZH).
ZH_LEADS = tuple(range(30, 181, 30))
ZH_THR = 18.0
ZH_VPATH = os.path.join(CACHE, "verif_zh.json")
ZH_CUR = NL_ZH
NL_PSKILL = {"pa": 180, "pb": 180, "pc": 130}   # orizontul fiecărei probabilități (min)
# calibrarea probabilității (diagrama de fiabilitate a băncii de test, a doua rulare: 152 de emisii, 10.12 22:30 –
# 14.12 04:00 UTC, cu razele de mai sus): probabilitatea medie prognozată pe clasă (%) → frecvența observată (%).
# Fără calibrare, la +2 h și +3 h procentele mari erau prea sigure (≥ 0,5 mm/h: 85 % prognozat → 76 % / 55 % observat).
# Între termenele tabelului: interpolare liniară; după ultimul termen al tabelului: ultimul tabel.
NL_PCAL = {
    "pa": {10: ([0, 15, 25, 35, 45, 55, 65, 75, 85, 98], [1, 14, 24, 34, 45, 55, 65, 74, 83, 97]),
           30: ([1, 15, 25, 35, 45, 55, 65, 75, 85, 97], [1, 15, 24, 34, 44, 55, 64, 73, 83, 95]),
           60: ([1, 15, 25, 35, 45, 55, 65, 75, 85, 95], [1, 13, 21, 31, 44, 57, 69, 79, 88, 96]),
           120: ([1, 15, 25, 35, 45, 55, 65, 75, 85, 95], [3, 15, 21, 28, 38, 47, 55, 65, 76, 89]),
           180: ([1, 14, 25, 35, 45, 55, 65, 75, 85, 95], [4, 15, 20, 26, 34, 41, 48, 55, 65, 78])},
    "pb": {10: ([0, 15, 25, 35, 45, 55, 65, 75, 85, 97], [0, 15, 25, 35, 45, 55, 64, 73, 83, 95]),
           30: ([0, 15, 25, 35, 45, 55, 65, 75, 85, 96], [1, 15, 24, 34, 44, 54, 63, 73, 82, 93]),
           60: ([1, 14, 25, 35, 45, 55, 65, 75, 85, 94], [1, 13, 22, 34, 47, 60, 71, 80, 89, 95]),
           120: ([1, 14, 25, 35, 45, 55, 65, 75, 85, 93], [2, 13, 21, 29, 38, 47, 55, 65, 76, 82]),
           180: ([1, 14, 25, 35, 45, 55, 65, 75, 85, 93], [2, 13, 20, 25, 31, 38, 43, 48, 55, 59])},
    "pc": {10: ([0, 15, 25, 35, 45, 55, 65, 75, 85, 95], [0, 14, 24, 34, 43, 53, 63, 72, 81, 91]),
           30: ([0, 14, 25, 35, 45, 55, 65, 74, 84, 93], [0, 14, 23, 32, 42, 52, 60, 70, 78, 90]),
           60: ([0, 14, 24, 34, 44, 54, 63, 73], [0, 13, 25, 37, 48, 56, 66, 83]),
           120: ([0, 14, 24, 34, 44, 54, 63, 73], [1, 12, 17, 23, 28, 34, 40, 50])}}


# Calibrarea continuă (21.12.2026, din auditul Nowcast): tabelul fix de mai sus vine din 4 zile de test; acum diagrama
# de fiabilitate se strânge din verificarea continuă (emisiile de la :00 și :30, ultimele NL_CAL_DAYS zile) și se
# calibrează izoton (regresia izotonă prin algoritmul PAV, Zadrozny & Elkan 2002; diagrama de fiabilitate, Wilks 2011,
# cap. 8): probabilitatea brută (fracția din vecinătate) pe clase de 5 % → frecvența observată, făcută monotonă.
# Un tabel calculat înlocuiește tabelul băncii de test doar la termenele cu ≥ NL_CAL_MINW emisii cu precipitații și
# ≥ NL_CAL_MINN pixeli cu probabilitate > 0; clasele cu < NL_CAL_BINN pixeli nu intră. 0 % rămâne 0 % (ca mai sus).
NL_CAL_LEADS = (10, 30, 60, 120, 180)
NL_CAL_DAYS = 14
NL_CAL_MINW = 30
NL_CAL_MINN = 20000
NL_CAL_BINN = 500
NL_RPATH = os.path.join(CACHE, "nl_fiab.json")
NL_PCAL_CUR = {k: dict(v) for k, v in NL_PCAL.items()}
NL_PCAL_SRC = {}                                # (prefix, termen) → [emisii cu precipitații, pixeli] când e calibrat din verificare


def pav(y, w):
    """regresia izotonă (crescătoare) ponderată, algoritmul „pool adjacent violators”"""
    blk = []                                    # [medie, pondere, câte clase]
    for yi, wi in zip(y, w):
        blk.append([float(yi), float(wi), 1])
        while len(blk) > 1 and blk[-2][0] > blk[-1][0]:
            b = blk.pop(); a = blk[-1]
            a[0] = (a[0] * a[1] + b[0] * b[1]) / (a[1] + b[1]); a[1] += b[1]; a[2] += b[2]
    out = []
    for v, _, k in blk:
        out += [v] * k
    return out


def nl_cal_refresh(now):
    """tabelele de calibrare din verificarea continuă (unde sunt destule cazuri), restul din banca de test"""
    global NL_PCAL_CUR
    try:
        R = json.load(open(NL_RPATH, encoding="utf-8"))
    except Exception:
        R = {}
    lim = (now - timedelta(days=NL_CAL_DAYS)).strftime("%Y%m%d")
    acc = {}
    for day, d in (R.get("d") or {}).items():
        if day < lim:
            continue
        for kk, (n, h, s, nw) in d.items():
            a = acc.setdefault(kk, [np.zeros(21), np.zeros(21), np.zeros(21), 0])
            a[0] += np.asarray(n, float); a[1] += np.asarray(h, float); a[2] += np.asarray(s, float); a[3] += nw
    cur = {k: dict(v) for k, v in NL_PCAL.items()}
    src = {}
    for kk, (n, h, s, nw) in acc.items():
        pre, L = kk.split("|"); L = int(L)
        if nw < NL_CAL_MINW or n[1:].sum() < NL_CAL_MINN:
            continue
        ok = [i for i in range(1, 21) if n[i] >= NL_CAL_BINN]
        if len(ok) < 3:
            continue
        xs = [float(s[i] / n[i]) for i in ok]
        ys = pav([100.0 * h[i] / n[i] for i in ok], [n[i] for i in ok])
        cur.setdefault(pre, {})[L] = ([round(x, 1) for x in xs], [round(y, 1) for y in ys])
        src[(pre, L)] = [int(nw), int(n[1:].sum())]
    NL_PCAL_CUR = cur
    NL_PCAL_SRC.clear(); NL_PCAL_SRC.update(src)
    return src


def nl_rel_add(R, k, L, d, O):
    """adaugă la diagrama de fiabilitate emisia k la termenul L (probabilitățile brute salvate în nl_k.npz)"""
    day = k[:8]
    for th, pre in NL_PTH:
        nm = "q_%s_%d" % (pre, L)
        if nm not in d.files:
            continue
        q = d[nm]
        v = (q != 255) & np.isfinite(O)
        if not v.any():
            continue
        qi = q[v].astype(np.int64)
        idx = np.where(qi == 0, 0, (qi + 4) // 5)
        hit = (O[v] >= th).astype(np.float64)
        n = np.bincount(idx, minlength=21)[:21]
        h = np.bincount(idx, weights=hit, minlength=21)[:21]
        s = np.bincount(idx, weights=qi.astype(np.float64), minlength=21)[:21]
        wet = int(hit.sum() >= 50 or (qi >= 50).sum() >= 50)
        e = R.setdefault("d", {}).setdefault(day, {}).setdefault("%s|%d" % (pre, L), [[0] * 21, [0] * 21, [0] * 21, 0])
        e[0] = [int(a + b) for a, b in zip(e[0], n)]
        e[1] = [round(a + b, 1) for a, b in zip(e[1], h)]
        e[2] = [round(a + b, 1) for a, b in zip(e[2], s)]
        e[3] += wet


def nl_calib(pre, L, P):
    """probabilitatea (0…100 %) calibrată: din verificarea continuă unde sunt destule cazuri, altfel din banca de
       test; tabelul e făcut monoton (crescător)"""
    tab = NL_PCAL_CUR.get(pre)
    if not tab:
        return P
    leads = sorted(tab)

    def at(Lk):
        xs, ys = tab[Lk]
        ys = np.maximum.accumulate(np.asarray(ys, float))
        pts = [(0.0, 0.0)] + [(float(x), float(y)) for x, y in zip(xs, ys) if x > 0] + [(100.0, float(ys[-1]))]
        # 0 % rămâne 0 %: fără precipitații în vecinătatea originii, probabilitatea nu se ridică peste toată harta
        return np.interp(P, [q[0] for q in pts], [q[1] for q in pts])
    if L <= leads[0]:
        return at(leads[0])
    if L >= leads[-1]:
        return at(leads[-1])
    a = max(x for x in leads if x <= L); b = min(x for x in leads if x >= L)
    if a == b:
        return at(a)
    w = (L - a) / (b - a)
    return (1 - w) * at(a) + w * at(b)
NL_GUARD_MIN = 6                                # cazuri cu precipitații necesare ca verificarea continuă să decidă
NL_VKEEP_D = 7                                  # zilele păstrate în verificarea continuă
NL_VPATH = os.path.join(CACHE, "nl_verif.json")


def nl_smooth(F, s):
    """netezire gaussiană normalizată: NaN (nevăzut) rămâne NaN și nu trage valorile spre zero"""
    if not s:
        return F
    from scipy.ndimage import gaussian_filter
    M = np.isfinite(F)
    a = gaussian_filter(np.where(M, F, 0.0).astype(np.float64), s, mode="constant")
    b = gaussian_filter(M.astype(np.float64), s, mode="constant")
    return np.where(M, a / np.maximum(b, 1e-6), np.nan).astype(np.float32)


def zh_save(m, nl):
    """reflectivitatea prognozată la :00 și :30 pentru termenele ZH_LEADS (verificarea orizontului reflectivității)"""
    if int(m[10:12]) % 30 or not nl.get("fz"):
        return
    for L in ZH_LEADS:
        k = L // NC_DT - 1
        if k < len(nl["fz"]):
            F = np.where(np.isneginf(nl["fz"][k]), NC_ZZERO, nl["fz"][k])
            np.save(os.path.join(CACHE, "zh_%s_%03d.npy" % (m, L)), np.asarray(F[PSL], np.float16))
    lim = (ts_time(m + "0000") - timedelta(minutes=max(ZH_LEADS) + 20)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"zh_(\d{12})_\d{3}\.npy$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


def zh_verify(m):
    """reflectivitatea prognozată acum L minute față de imaginea de acum: FSS la ZH_THR dBZ pe 31 km, prognoza și
       persistența (imaginea de la emitere); [emitere, termen, are_ecouri, num_f, den_f, num_p, den_p]"""
    try:
        V = json.load(open(ZH_VPATH, encoding="utf-8"))
    except Exception:
        V = {"v": []}
    zo = load_comp(m, "z")
    if zo is None:
        return V
    O = np.asarray(zo[PSL], np.float32)
    t = ts_time(m + "0000")
    done = {(e[0], e[1]) for e in V["v"]}
    added = 0
    for L in ZH_LEADS:
        k = (t - timedelta(minutes=L)).strftime("%Y%m%d%H%M")
        p = os.path.join(CACHE, "zh_%s_%03d.npy" % (k, L))
        zp = load_comp(k, "z")
        if (k, L) in done or not os.path.exists(p) or zp is None:
            continue
        F = np.load(p).astype(np.float32); Pp = np.asarray(zp[PSL], np.float32)
        if F.shape != O.shape or Pp.shape != O.shape:
            continue
        M = np.isfinite(F) & np.isfinite(O) & np.isfinite(Pp)
        bo = (np.nan_to_num(O, nan=-99) >= ZH_THR) & M
        if bo.sum() < 50 and ((np.nan_to_num(Pp, nan=-99) >= ZH_THR) & M).sum() < 50:
            V["v"].append([k, L, 0]); added += 1
            continue
        row = [k, L, 1]
        po = nl_frac(bo, M, 31)
        for X in (F, Pp):
            pf = nl_frac((np.nan_to_num(X, nan=-99) >= ZH_THR) & M, M, 31)
            row += [round(float(((pf - po) ** 2)[M].sum()), 3), round(float((pf ** 2 + po ** 2)[M].sum()), 3)]
        V["v"].append(row); added += 1
    if added:
        lim = (t - timedelta(days=NL_VKEEP_D)).strftime("%Y%m%d%H%M")
        V["v"] = [e for e in V["v"] if e[0] >= lim]
        json.dump(V, open(ZH_VPATH + ".tmp", "w", encoding="utf-8")); os.replace(ZH_VPATH + ".tmp", ZH_VPATH)
    return V


def zh_guard(V=None):
    """orizontul reflectivității: cel mai lung termen H din ZH_LEADS astfel încât la fiecare termen ≤ H prognoza bate
       sau egalează persistența (FSS la ZH_THR dBZ, 31 km), cu ≥ NL_GUARD_MIN cazuri cu ecouri; fără destule cazuri la
       primul termen: NL_ZH (banca de test). Întoarce (orizont, {termen: [FSS prognoză, FSS persistență, cazuri]})"""
    V = V if V is not None else (json.load(open(ZH_VPATH, encoding="utf-8")) if os.path.exists(ZH_VPATH) else {"v": []})
    agg = {}
    for e in V.get("v", []):
        if len(e) < 7 or not e[2]:
            continue
        a = agg.setdefault(e[1], [0.0, 0.0, 0.0, 0.0, 0])
        a[0] += e[3]; a[1] += e[4]; a[2] += e[5]; a[3] += e[6]; a[4] += 1
    info = {}; H = 0
    for L in ZH_LEADS:
        a = agg.get(L)
        if not (a and a[4] >= NL_GUARD_MIN and a[1] > 0 and a[3] > 0):
            # prea puține cazuri la acest termen: decide banca de test (ca la garda intensității)
            info[L] = [None, None, a[4] if a else 0]
            if L > NL_ZH:
                break
            H = L
            continue
        ff, fp = 1 - a[0] / a[1], 1 - a[2] / a[3]
        info[L] = [round(ff, 3), round(fp, 3), a[4]]
        if ff < fp:
            break
        H = L
    # între termenele verificate din 30 în 30 min, banca de test rămâne valabilă până la NL_ZH
    return max(H, NL_ZH) if all(v[0] is None for v in info.values()) else H, info


def nl_frac(B, M, n):
    """fracția punctelor B într-un pătrat de latură n, raportată la punctele văzute M"""
    from scipy.ndimage import uniform_filter
    num = uniform_filter(B.astype(np.float32), n, mode="constant")
    den = uniform_filter(M.astype(np.float32), n, mode="constant")
    return np.where(den > 1e-6, num / np.maximum(den, 1e-6), 0.0).astype(np.float32)


def nowcast_lag(nc, C):
    """prognoza 0–3 h din imaginea afișată (C după evaporare și corecția cu pluviometrele) și câmpul de deplasare din
       nowcast(); întoarce {"fc": [36 × intensitate], "fz": [36 × dBZ], "p": {(prefix, termen): %}, "steps": ...}"""
    mot = nc["mot"]
    steps = sl_steps(mot, NL_STEPS)
    R0 = np.where(np.isfinite(C["rate"]), C["rate"], np.nan).astype(np.float32)
    Mv = np.isfinite(R0)
    E = C["valid"] & (C["cls"] >= 3) & np.isfinite(C["Z"])              # ecourile de precipitații (orice valoare)
    Zw = np.where(E, C["Z"], 0.0).astype(np.float64)
    Ef = E.astype(np.float64); Mf = Mv.astype(np.float64); R0f = np.nan_to_num(R0).astype(np.float64)
    nb = {}
    for th, pre in NL_PTH:
        B = (R0f >= th) & Mv
        for r in sorted(set(NL_RADIUS.values())):
            nb[(pre, r)] = nl_frac(B, Mv, 2 * r + 1) if r else B.astype(np.float32)
    fc, fz, P, praw = [], [], {}, {}
    for n in range(NL_STEPS):
        L = (n + 1) * NC_DT
        oy, ox = steps[n]
        vis = bilinear(Mf, oy, ox) >= 0.5
        F = np.where(vis, bilinear(R0f, oy, ox), np.nan).astype(np.float32)
        e = bilinear(Ef, oy, ox)
        Zf = np.where(np.nan_to_num(e) >= 0.5, bilinear(Zw, oy, ox) / np.maximum(np.nan_to_num(e), 1e-6), -np.inf)
        Zf = np.where(vis, Zf, np.nan).astype(np.float32)
        s = NL_SIGMA.get(L - L % 10 if L % 10 else L, 0)
        if s:
            F = nl_smooth(F, s)
            fin = np.isfinite(Zf)                      # dBZ: netezire pe ecouri, fără să întindă ecoul peste „fără ecou”
            Zs = nl_smooth(np.where(np.isneginf(Zf), np.nan, Zf), s)
            Zf = np.where(fin & ~np.isneginf(Zf), Zs, Zf).astype(np.float32)
        fc.append(F); fz.append(Zf)
        if L in NL_LEADS:
            for th, pre in NL_PTH:
                if L > NL_PSKILL.get(pre, 0):
                    continue
                r = NL_RADIUS.get(L, 0)
                p = bilinear(nb[(pre, r)].astype(np.float64), oy, ox)
                if L in NL_CAL_LEADS:                  # probabilitatea brută, pentru diagrama de fiabilitate
                    praw[(pre, L)] = np.where(vis, np.clip(np.round(100 * np.nan_to_num(p)), 0, 100), np.nan).astype(np.float32)
                pc_ = nl_calib(pre, L, np.clip(100 * np.nan_to_num(p), 0, 100))
                P[(pre, L)] = np.where(vis, np.clip(np.round(pc_), 0, 100), np.nan).astype(np.float32)
    return {"fc": fc, "fz": fz, "p": P, "praw": praw, "steps": steps}


def _nl_load_verif():
    try:
        return json.load(open(NL_VPATH, encoding="utf-8"))
    except Exception:
        return {"v": []}


def nl_save(m, nl, R0):
    """prognozele emise la :00 și :30 (și persistența) pentru verificarea continuă, comprimate, păstrate 3 h 20 min"""
    if int(m[10:12]) % 30:
        return
    arr = {"f%d" % L: nl["fc"][L // NC_DT - 1][PSL].astype(np.float16) for L in NL_LEADS}
    arr["p"] = np.asarray(R0[PSL], np.float16)
    for (pre, L), A in (nl.get("praw") or {}).items():
        a = A[PSL]
        arr["q_%s_%d" % (pre, L)] = np.where(np.isfinite(a), a, 255).astype(np.uint8)
    np.savez_compressed(os.path.join(CACHE, "nl_%s.npz" % m), **arr)
    lim = (ts_time(m + "0000") - timedelta(minutes=200)).strftime("%Y%m%d%H%M")
    for nm in os.listdir(CACHE):
        mm = re.match(r"nl_(\d{12})\.npz$", nm)
        if mm and mm.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))


def nl_verify(m, R_obs):
    """verificarea continuă: prognozele emise acum L minute, comparate cu imaginea afișată de acum; FSS la 0,5 mm/h
       pe ferestre de 9 și 31 km, prognoza și persistența, cu numărătorul și numitorul păstrate pe caz"""
    t = ts_time(m + "0000")
    V = _nl_load_verif()
    O = np.asarray(R_obs[PSL], np.float32)
    done = {(e[0], e[1]) for e in V["v"]}
    added = 0
    try:
        RL = json.load(open(NL_RPATH, encoding="utf-8"))
    except Exception:
        RL = {}
    rel_added = 0
    for L in NL_LEADS:
        k = (t - timedelta(minutes=L)).strftime("%Y%m%d%H%M")
        p = os.path.join(CACHE, "nl_%s.npz" % k)
        if (k, L) in done or not os.path.exists(p):
            continue
        with np.load(p) as d:
            F = d["f%d" % L].astype(np.float32); Pp = d["p"].astype(np.float32)
            if L in NL_CAL_LEADS:
                try:
                    nl_rel_add(RL, k, L, d, O); rel_added += 1
                except Exception as e:
                    log.info("diagrama de fiabilitate: %s +%d nu a putut fi adăugată (%s)", k, L, e)
        M = np.isfinite(F) & np.isfinite(O) & np.isfinite(Pp)
        bo = (np.nan_to_num(O) >= 0.5) & M
        if bo.sum() < 50 and ((np.nan_to_num(Pp) >= 0.5) & M).sum() < 50:
            V["v"].append([k, L, 0]); added += 1                         # caz fără precipitații: nu intră în scor
            continue
        row = [k, L, 1]
        for X in (F, Pp):
            bf = (np.nan_to_num(X) >= 0.5) & M
            for n in (9, 31):
                pf = nl_frac(bf, M, n); po = nl_frac(bo, M, n)
                row += [round(float(((pf - po) ** 2)[M].sum()), 3), round(float((pf ** 2 + po ** 2)[M].sum()), 3)]
        V["v"].append(row); added += 1
    if added:
        lim = (t - timedelta(days=NL_VKEEP_D)).strftime("%Y%m%d%H%M")
        V["v"] = [e for e in V["v"] if e[0] >= lim]
        tmp = NL_VPATH + ".tmp"
        json.dump(V, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, NL_VPATH)
    if rel_added:
        limd = (t - timedelta(days=NL_CAL_DAYS + 1)).strftime("%Y%m%d")
        RL["d"] = {dk: dv for dk, dv in (RL.get("d") or {}).items() if dk >= limd}
        tmp = NL_RPATH + ".tmp"
        json.dump(RL, open(tmp, "w", encoding="utf-8"))
        os.replace(tmp, NL_RPATH)
    return V


def nl_guard(V=None):
    """termenele afișate: cel mai lung orizont H astfel încât la fiecare termen ≤ H prognoza bate (sau egalează)
       persistența la FSS 0,5 mm/h pe 31 km; scorurile din verificarea continuă când are ≥ NL_GUARD_MIN cazuri cu
       precipitații la acel termen, altfel rezultatul băncii de test. Întoarce (orizont, {termen: [FSS prognoză,
       FSS persistență, cazuri, sursa]})"""
    V = V if V is not None else _nl_load_verif()
    agg = {}
    for e in V.get("v", []):
        if len(e) < 11 or not e[2]:
            continue
        a = agg.setdefault(e[1], [0.0, 0.0, 0.0, 0.0, 0])
        a[0] += e[5]; a[1] += e[6]; a[2] += e[9]; a[3] += e[10]; a[4] += 1
    info = {}; H = 0
    for L in NL_LEADS:
        a = agg.get(L)
        if a and a[4] >= NL_GUARD_MIN and a[1] > 0 and a[3] > 0:
            ff, fp = 1 - a[0] / a[1], 1 - a[2] / a[3]
            ok = ff >= fp
            info[L] = [round(ff, 3), round(fp, 3), a[4], "verificare"]
        else:
            ok = L in NL_BANK_OK
            info[L] = [None, None, a[4] if a else 0, "banca de test"]
        if not ok:
            break
        H = L
    return H, info


def _hz_txt(mn):
    """durata în cuvinte: 30 min, 1 oră, 1 oră și 30 min, 2 ore, 3 ore"""
    h, r = divmod(int(mn), 60)
    if not h:
        return "%d min" % r
    hs = "1 oră" if h == 1 else "%d ore" % h
    return hs if not r else "%s și %d min" % (hs, r)


def nl_lines(nc, info):
    """textul buletinului despre prognoza 0–3 h și verificarea ei"""
    if not (nc and nc.get("lag") and nc.get("fc")):
        return []
    H = nc.get("hz", 0)
    L = ["Prognoza radar până la +%s: extrapolarea imaginii de acum pe câmpul de deplasare (fără apariția, întărirea "
         "sau destrămarea precipitațiilor), cu probabilitatea de precipitații pe vecinătate." % _hz_txt(H)]
    ver = [(k, v) for k, v in sorted(info.items()) if v[0] is not None and k <= H and k in (30, 60, 120, 180)]
    if ver:
        L.append("Verificarea pe ultimele %d zile (≥ 0,5 mm/h, FSS pe 31 km; 1 = perfect): " % NL_VKEEP_D +
                 "; ".join("+%s: prognoza %.2f, persistența %.2f (%d cazuri)" % (_hz_txt(k), v[0], v[1], v[2]) for k, v in ver) + ".")
    if H < max(NL_LEADS):
        L.append("Termenele de după +%s nu se afișează: acolo prognoza nu a bătut persistența la verificare." % _hz_txt(H))
    cal = sorted(L_ for (pre, L_) in NL_PCAL_SRC if pre == "pb" and L_ <= H)
    if cal:
        L.append("Probabilitățile sunt calibrate pe verificarea din ultimele %d zile (regresie izotonă) la +%s; "
                 "la celelalte termene, pe banca de test." % (NL_CAL_DAYS, ", +".join(_hz_txt(x) for x in cal)))
    else:
        L.append("Probabilitățile sunt calibrate pe banca de test; calibrarea pe verificarea continuă intră după "
                 "%d emisii cu precipitații la un termen." % NL_CAL_MINW)
    return L


# Întârzierea imaginilor (21.12.2026, din auditul Nowcast): pentru fiecare imagine nouă se notează ora observației,
# ora la care rularea a găsit-o și ora la care a terminat de scris-o; pe pagină: mediana și percentila 90 pe ultimele
# LAT_KEEP_D zile. Nu include publicarea pe GitHub Pages (după terminarea rulării, de obicei 1–2 minute).
LAT_PATH = os.path.join(CACHE, "latenta.json")
LAT_KEEP_D = 7


def lat_record(key, t, t_seen):
    """notează întârzierea imaginii key; întoarce {med, p90, n, acum} în minute (de la ora imaginii la scrierea ei)"""
    fin = datetime.now(timezone.utc)
    try:
        D = json.load(open(LAT_PATH, encoding="utf-8"))
    except Exception:
        D = {"v": []}
    if key not in {e[0] for e in D["v"]}:
        D["v"].append([key, round((t_seen - t).total_seconds() / 60.0, 1), round((fin - t).total_seconds() / 60.0, 1)])
    lim = (fin - timedelta(days=LAT_KEEP_D)).strftime("%Y%m%d%H%M")
    D["v"] = [e for e in D["v"] if e[0] >= lim]
    tmp = LAT_PATH + ".tmp"
    json.dump(D, open(tmp, "w", encoding="utf-8"))
    os.replace(tmp, LAT_PATH)
    x = np.array([e[2] for e in D["v"]], float)
    return {"med": round(float(np.median(x)), 1), "p90": round(float(np.percentile(x, 90)), 1), "n": int(x.size),
            "acum": round((fin - t).total_seconds() / 60.0, 1)}


def lat_line(s):
    if not s:
        return []
    return ["Întârzierea imaginii (de la ora observației la terminarea procesării, fără publicarea pe site): acum "
            "%.0f min; pe ultimele %d zile mediana %.0f min, iar 9 imagini din 10 sub %.0f min (%d %s)."
            % (s["acum"], LAT_KEEP_D, s["med"], s["p90"], s["n"], "imagine" if s["n"] == 1 else "imagini")]


# =====================================================================================================
# ANALIZORUL RADAR (pagina radar_analizor.html, 14.12.2026)
#   - volumele complete ale fiecărui radar ANM pentru imaginea cea mai nouă: toate cele 12 elevații (0,5°–19,5°) ale
#     produselor dBZ, V, ZDR, KDP, RhoHV, cu valorile brute din fișierele ANM (fără controlul calității al compozitului)
#     și gain/offset/nodata/undetect ale fiecărui set: radar/vol_COD.dat = gzip('RVL1' + lungime + antet JSON + matrice);
#   - relieful pe grila de 1 km pentru secțiunea verticală: radar/relief_1km.dat;
#   - celulele convective urmărite: nuclee ≥ CT_DBZ pe ≥ CT_MINPX km² ale compozitului (fără banda strălucitoare),
#     potrivite cu cele de acum 5–15 minute prin suprapunerea măștii mutate pe câmpul de deplasare (TRT, Hering și
#     al. 2004), altfel prin cea mai apropiată poziție prognozată (≤ 10 km, ca SCIT, Johnson și al. 1998); viteza
#     celulei = regresia liniară a pozițiilor din ultimele 30 de minute (cel puțin 3), altfel câmpul de deplasare;
#     pozițiile la +15 … +60 min pe acea viteză; raza conului = percentila 80 a erorilor verificate (≥ 20 de cazuri),
#     altfel CT_R0 + CT_RK·termen (alegere de pornire). radar/celule.js.
VOL_KEEP = 6                                     # volumele păstrate pentru animație (≈ 30–60 min)
VOL_PRODS = (("dBZ", "dbz"), ("V", "v"), ("ZDR", "zdr"), ("KDP", "kdp"), ("RhoHV", "rho"))
CT_DBZ = 40.0
CT_MINPX = 6
CT_LEADS = (15, 30, 45, 60)
CT_R0, CT_RK = 3.0, 0.2                         # km, km/min (raza de pornire a conului)
CT_PATH = os.path.join(CACHE, "celule_stare.npz")
CT_VPATH = os.path.join(CACHE, "celule_verif.json")


def vol_export(code, ts):
    """scrie radar/vol_COD.dat din fișierele ANM ale momentului (citite deja în rulare)"""
    import h5py
    hdr = {"v": 1, "code": code, "name": RADARS.get(code, code), "t": ts_time(ts).strftime("%Y-%m-%dT%H:%M:%SZ"), "f": []}
    blobs = []
    for prod, key in VOL_PRODS:
        try:
            fh = open_src(code, ts, prod)
        except Exception:
            continue
        try:
            f = h5py.File(fh, "r")
            if "lat" not in hdr and "where" in f:
                w0 = _attrs(f["where"])
                hdr.update(lat=float(w0.get("lat")), lon=float(w0.get("lon")), h=float(w0.get("height", 0.0)))
                h0 = _attrs(f["how"]) if "how" in f else {}
                hdr.update(bw=float(h0.get("beamwH", h0.get("beamwidth", 1.0))), wl=float(h0.get("wavelength", 0.0) or 0.0))
            names = sorted([k for k in f.keys() if k.startswith("dataset")], key=lambda x: int(x[7:]))
            for nm in names:
                g = f[nm]
                if "data1" not in g:
                    continue
                w = _attrs(g["where"]) if "where" in g else {}
                gw = _attrs(g["what"]) if "what" in g else {}
                gh_ = _attrs(g["how"]) if "how" in g else {}
                d = g["data1"]
                dw = _attrs(d["what"]) if "what" in d else {}
                raw = d["data"][()]
                if raw.dtype.itemsize == 1:
                    raw = raw.astype("<u1"); dt = "u1"
                else:
                    raw = raw.astype("<u2"); dt = "u2"
                nod = dw.get("nodata", gw.get("nodata")); und = dw.get("undetect", gw.get("undetect"))
                ni = gh_.get("NI", dw.get("NI"))
                hdr["f"].append([key, round(float(w.get("elangle", 0.0)), 2), int(raw.shape[0]), int(raw.shape[1]),
                                 float(w.get("rscale", 250.0)), float(w.get("rstart", 0.0)) * 1000.0,
                                 float(dw.get("gain", gw.get("gain", 1.0))), float(dw.get("offset", gw.get("offset", 0.0))),
                                 None if nod is None else float(nod), None if und is None else float(und), dt,
                                 None if ni is None else float(ni)])
                blobs.append(raw.tobytes())
            f.close()
        finally:
            fh.close()
    if not hdr["f"] or "lat" not in hdr:
        return False
    hj = json.dumps(hdr).encode()
    while (len(hj) + 8) % 2:
        hj += b" "
    data = gzip.compress(b"RVL1" + struct.pack("<I", len(hj)) + hj + b"".join(blobs), 6)
    tmp = os.path.join(OUT, "vol_%s.dat.tmp" % code)
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, os.path.join(OUT, "vol_%s.dat" % code))
    # animația analizorului (19.12.2026): se păstrează și ultimele VOL_KEEP volume ale radarului, cu momentul în nume
    # (radar/ e în memoria rulărilor; publicarea trimite doar fișierele noi, după amprenta lor)
    tag = ts_time(ts).strftime("%Y%m%d%H%M")
    shutil.copyfile(os.path.join(OUT, "vol_%s.dat" % code), os.path.join(OUT, "vol_%s_%s.dat" % (code, tag)))
    old = sorted(nm for nm in os.listdir(OUT) if re.match(r"vol_%s_\d{12}\.dat$" % code, nm))
    for nm in old[:-VOL_KEEP]:
        os.remove(os.path.join(OUT, nm))
    return True


def vol_index():
    """radar/vol_index.js: momentele volumelor păstrate pentru fiecare radar (animația analizorului)"""
    idx = {}
    for nm in sorted(os.listdir(OUT)):
        mm = re.match(r"vol_([A-Z]{3})_(\d{12})\.dat$", nm)
        if mm:
            idx.setdefault(mm.group(1), []).append(mm.group(2))
    with open(os.path.join(OUT, "vol_index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.VOL_INDEX=" + json.dumps(idx) + ";\n")
    os.replace(os.path.join(OUT, "vol_index.js.tmp"), os.path.join(OUT, "vol_index.js"))


def relief_export():
    """relieful pe grila de 1 km a radarului (m, int16), o singură dată: radar/relief_1km.dat (secțiunea verticală a
       analizorului; 19.12.2026: înainte 4 km)"""
    p = os.path.join(OUT, "relief_1km.dat")
    if os.path.exists(p):
        return
    Z = relief_grid()
    la = GLAT[:, 0]; lo = GLON[0, :]
    hdr = {"h": int(Z.shape[0]), "w": int(Z.shape[1]), "lat0": float(la[0]), "dlat": float(la[1] - la[0]),
           "lon0": float(lo[0]), "dlon": float(lo[1] - lo[0])}
    hj = json.dumps(hdr).encode()
    while (len(hj) + 8) % 2:
        hj += b" "
    with open(p, "wb") as fh:
        fh.write(gzip.compress(b"RLF1" + struct.pack("<I", len(hj)) + hj + np.round(np.nan_to_num(Z)).astype("<i2").tobytes(), 6))


def _ct_props(lab, n, Zc, Hz):
    """proprietățile celulelor etichetate 1…n"""
    from scipy import ndimage
    idx = np.arange(1, n + 1)
    Zl = np.where(lab > 0, 10 ** (Zc / 10.0), 0.0)
    cy = ndimage.sum(Zl * np.arange(GH)[:, None], lab, idx) / np.maximum(ndimage.sum(Zl, lab, idx), 1e-9)
    cx = ndimage.sum(Zl * np.arange(GW)[None, :], lab, idx) / np.maximum(ndimage.sum(Zl, lab, idx), 1e-9)
    area = ndimage.sum(np.ones_like(Zc), lab, idx)
    zmax = ndimage.maximum(Zc, lab, idx)
    out = []
    for k in range(n):
        c = {"cy": float(cy[k]), "cx": float(cx[k]), "area": int(area[k]), "zmax": round(float(zmax[k]), 1)}
        if Hz is not None:
            for nm, key, sc in (("vil", "vil", 1), ("mesh", "mesh", 1), ("poh", "poh", 1), ("et18", "et", 0.001), ("wg", "wg", 1)):
                v = ndimage.maximum(np.nan_to_num(Hz[nm]).astype(np.float64), lab, [k + 1])[0]
                c[key] = round(float(v) * sc, 1)
        out.append(c)
    return out


def _ct_hull(lab, k):
    """conturul celulei: înfășurătoarea convexă a pixelilor (lon, lat)"""
    ys, xs = np.nonzero(lab == k)
    pts = np.stack([xs, ys], 1).astype(float)
    if len(pts) >= 3:
        try:
            from scipy.spatial import ConvexHull
            h = ConvexHull(pts + np.random.default_rng(0).normal(0, 1e-6, pts.shape))
            pts = pts[h.vertices]
        except Exception:
            pass
    return [[round(float(GLON[0, int(round(x))]), 4), round(float(GLAT[int(round(y)), 0]), 4)] for x, y in pts]


def cells_track(m, t, C, Hz, mot):
    """celulele urmărite → radar/celule.js; starea (etichetele, istoricul, prognozele) în CT_PATH"""
    from scipy import ndimage
    Zc = np.where(C["valid"] & (C["cls"] >= 3) & (C["cls"] != 4), np.nan_to_num(C["Z"], nan=-99.0, neginf=-99.0), -99.0)
    lab, n = ndimage.label(Zc >= CT_DBZ, structure=np.ones((3, 3)))
    if n:
        sz = ndimage.sum(np.ones_like(Zc), lab, np.arange(1, n + 1))
        keep = np.zeros(n + 1, bool); keep[1:] = sz >= CT_MINPX
        lab = np.where(keep[lab], lab, 0)
        lab, n = ndimage.label(lab > 0, structure=np.ones((3, 3)))
    props = _ct_props(lab, n, Zc, Hz) if n else []
    # starea anterioară
    prev = None
    try:
        with np.load(CT_PATH, allow_pickle=False) as d:
            prev = {"lab": d["lab"], "t": str(d["t"]), "meta": json.loads(str(d["meta"]))}
    except Exception:
        prev = None
    ids = [None] * n
    tracks = {}
    nxt = 1
    if prev is not None:
        nxt = int(prev["meta"].get("next", 1))
        tracks = {int(k): v for k, v in prev["meta"].get("tracks", {}).items()}
        dt = (t - datetime.fromisoformat(prev["t"])).total_seconds() / 60.0
        if 0 < dt <= 15 and n:
            pl = prev["lab"]
            pid = prev["meta"].get("ids", [])
            # masca anterioară mutată pe câmpul de deplasare (cel mai apropiat vecin)
            if mot is not None:
                adv = advect_nearest(pl.astype(np.float32), mot, dt).astype(np.int32)
            else:
                adv = pl
            ov = {}
            both = (adv > 0) & (lab > 0)
            for a, b in zip(adv[both].ravel(), lab[both].ravel()):
                ov[(int(a), int(b))] = ov.get((int(a), int(b)), 0) + 1
            used_p, used_c = set(), set()
            for (a, b), c in sorted(ov.items(), key=lambda x: -x[1]):
                if a in used_p or b in used_c or a - 1 >= len(pid):
                    continue
                psz = int((pl == a).sum()); csz = props[b - 1]["area"]
                if c >= 0.1 * min(psz, csz):
                    ids[b - 1] = pid[a - 1]; used_p.add(a); used_c.add(b)
            # rămase: cea mai apropiată poziție prognozată (≤ 10 km)
            for b in range(n):
                if ids[b] is not None:
                    continue
                best = None
                for a, i_ in enumerate(pid):
                    if (a + 1) in used_p or i_ not in tracks:
                        continue
                    tr = tracks[i_]
                    vy, vx = tr.get("v", [0.0, 0.0])        # pixeli (km) pe minut: rând, coloană
                    py, px = tr["h"][-1][1] + vy * dt, tr["h"][-1][2] + vx * dt
                    dd = math.hypot(py - props[b]["cy"], px - props[b]["cx"])
                    if dd <= 10 and (best is None or dd < best[0]):
                        best = (dd, a, i_)
                if best:
                    ids[b] = best[2]; used_p.add(best[1] + 1)
    tk = t.strftime("%Y-%m-%dT%H:%MZ")
    lim = t - timedelta(minutes=60)
    newtracks = {}
    for b in range(n):
        if ids[b] is None:
            ids[b] = nxt; nxt += 1
        tr = tracks.get(ids[b], {"h": []})
        h = [e for e in tr["h"] if datetime.fromisoformat(e[0].replace("Z", "+00:00")) >= lim and e[0] != tk]
        h.append([tk, props[b]["cy"], props[b]["cx"], props[b]["zmax"]])
        # viteza: regresia pe ultimele 30 de minute (≥ 3 poziții), altfel câmpul de deplasare
        h30 = [e for e in h if datetime.fromisoformat(e[0].replace("Z", "+00:00")) >= t - timedelta(minutes=30)]
        if len(h30) >= 3:
            tt = np.array([(datetime.fromisoformat(e[0].replace("Z", "+00:00")) - t).total_seconds() / 60.0 for e in h30])
            vy = float(np.polyfit(tt, [e[1] for e in h30], 1)[0]); vx = float(np.polyfit(tt, [e[2] for e in h30], 1)[0]); vs = "urmă"
        elif mot is not None:
            i, j = int(round(props[b]["cy"])), int(round(props[b]["cx"]))
            vx = float(mot["u"][i, j]) / 60.0; vy = -float(mot["v"][i, j]) / 60.0; vs = "câmp"
        else:
            vx = vy = 0.0; vs = "–"
        newtracks[ids[b]] = {"h": h, "v": [vy, vx], "vs": vs, "fc": [[(t + timedelta(minutes=L)).strftime("%Y-%m-%dT%H:%MZ"),
                                                                       props[b]["cy"] + vy * L, props[b]["cx"] + vx * L, L] for L in CT_LEADS]}
    # verificarea pozițiilor prognozate: prognozele vechi care țintesc momentul de acum
    V = {}
    try:
        V = json.load(open(CT_VPATH, encoding="utf-8"))
    except Exception:
        V = {}
    pend = prev["meta"].get("pend", []) if prev is not None else []
    keep = []
    for f in pend:                                   # [momentul țintă, celula, rând, coloană, termen]
        if f[0] == tk:
            if f[1] in newtracks:
                cur = newtracks[f[1]]["h"][-1]
                V.setdefault(str(f[4]), []).append(round(math.hypot(f[2] - cur[1], f[3] - cur[2]), 2))
        elif datetime.fromisoformat(f[0].replace("Z", "+00:00")) > t:
            keep.append(f)
    for i_, tr in newtracks.items():
        for f in tr["fc"]:
            keep.append([f[0], i_, f[1], f[2], f[3]])
    for k in list(V):
        V[k] = V[k][-500:]
    json.dump(V, open(CT_VPATH, "w", encoding="utf-8"))
    cone = {}
    for L in CT_LEADS:
        e = V.get(str(L), [])
        cone[L] = (max(1.0, round(float(np.percentile(e, 80)), 1)), len(e), "verificare") if len(e) >= 20 else (round(CT_R0 + CT_RK * L, 1), len(e), "pornire")
    # ieșirea paginii
    def ll(y, x):
        y = min(max(y, 0), GH - 1); x = min(max(x, 0), GW - 1)
        return round(float(GLAT[int(round(y)), 0]), 4), round(float(GLON[0, int(round(x))]), 4)
    cells = []
    for b in range(n):
        tr = newtracks[ids[b]]
        la, lo = ll(props[b]["cy"], props[b]["cx"])
        vy, vx = tr["v"]
        kmh = math.hypot(vx, vy) * 60.0
        c = {"id": int(ids[b]), "lat": la, "lon": lo, **{k: v for k, v in props[b].items() if k not in ("cy", "cx")},
             "kmh": round(kmh, 1), "dir": round((math.degrees(math.atan2(vx, -vy)) + 360) % 360) if kmh > 0.5 else None, "vs": tr["vs"],
             "hist": [[e[0], *ll(e[1], e[2]), e[3]] for e in tr["h"]],
             "fc": [[f[3], *ll(f[1], f[2]), cone[f[3]][0]] for f in tr["fc"]],
             "contur": _ct_hull(lab, b + 1)}
        cells.append(c)
    cells.sort(key=lambda c: -c["zmax"])
    out = {"t": tk, "prag": CT_DBZ, "minkm2": CT_MINPX, "cone": {str(L): list(v) for L, v in cone.items()}, "cells": cells}
    with open(os.path.join(OUT, "celule.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.CELULE=" + json.dumps(out, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(OUT, "celule.js.tmp"), os.path.join(OUT, "celule.js"))
    meta = {"next": nxt, "ids": [int(i) for i in ids], "tracks": {str(k): v for k, v in newtracks.items()}, "pend": keep}
    np.savez_compressed(CT_PATH, lab=lab.astype(np.int32), t=np.array(t.isoformat()), meta=np.array(json.dumps(meta)))
    return len(cells)


def factor_afisat(now, yw):
    """(factorul cu pluviometrele WIS2, raportul față de cel de bază) sau (yw, None) când sunt la fel"""
    yp = yw_factor(now, True)
    if yp is None:
        return yw, None
    Q = (yp[0] / (yw[0] if yw is not None else 1.0)).astype(np.float32)
    return (yw, None) if yw is not None and (Q == 1.0).all() else (yp, Q)


def afisare_wis2(C, nc, ext, yw, now):
    """trece intensitățile afișate de la factorul arhivei de bază (yw) la cel cu pluviometrele WIS2; probabilitățile și reflectivitatea rămân. Nu modifică nimic din
       ce primește: întoarce (C, nc, ext, factorul afișat, valorile de bază pentru evaluare sau None dacă WIS2 nu schimbă nimic), pe care apelantul le ia pe toate
       deodată. O eroare în orice punct lasă deci întreg cadrul de bază, nemarcat"""
    yp, Q = factor_afisat(now, yw)
    if Q is None:
        return C, nc, ext, yw, None
    baza = {"rate": C["rate"], "fc": list(nc["fc"]) if nc and nc.get("fc") else None}
    x = lambda F, q: np.where(np.isfinite(F), F * q, np.nan).astype(np.float32)
    C = dict(C, rate=x(C["rate"], Q))
    if nc and nc.get("fc"):
        if nc.get("lag"):                              # extrapolarea imaginii afișate, ca la factorul de bază
            nc = dict(nc, fc=nowcast_lag(nc, C)["fc"], r0=C["rate"])
        else:
            nc = dict(nc, fc=[x(F, Q) for F in nc["fc"]])
    if ext:
        ext = dict(ext, **{k: {L: x(F, Q[PSL]) for L, F in ext[k].items()} for k in ("f", "C") if ext.get(k)})
    return C, nc, ext, yp, baza


def scrie_baza(key, baza, C, nc, t, Hz, ext):
    """intensitatea și tipul la sol fără WIS2, scrise ca în cadrul publicat: din ele se rețin prognozele evaluate (evaluare.py, drumuri.py)"""
    F = [("rate", baza["rate"][PSL], 100)]
    if baza["fc"]:
        nb = dict(nc, fc=baza["fc"]); ty = fc_surface_types(C, nb, t, Hz, ext)
        for L in range(10, nc.get("hz", 120) + 1, 10):
            if L // NC_DT <= len(baza["fc"]):
                F.append(("f%d" % L, baza["fc"][L // NC_DT - 1][PSL], 100))
                if L in ty:
                    F.append(("t%d" % L, ty[L], 1))
    p = wis2.cale_baza(CACHE, key)
    with open(p + ".tmp", "wb") as fh:
        fh.write(pack(F, 0, 0, PH, PW))
    os.replace(p + ".tmp", p)
    for nm in sorted(nm for nm in os.listdir(CACHE) if re.fullmatch(r"wis2_baza_\d{12}\.dat", nm))[:-N_PASTRATE]:
        os.remove(os.path.join(CACHE, nm))


MG_FIS = ("mg_ultima.dat", "mg_index.js")


def mg_de_baza(d, m=None, pre=""):
    """pagina 0–8 h din dosarul d este fără WIS2 (și, cu m, este a momentului m)"""
    try:
        with open(os.path.join(d, pre + "mg_index.js"), encoding="utf-8") as fh:
            x = json.loads(fh.read().split("=", 1)[1].rstrip().rstrip(";"))
        return not x.get("wis2") and (m is None or x["key"] == m)
    except (OSError, ValueError, IndexError, KeyError):
        return False


def mg_suma(d, pre=""):
    """amprenta celor două fișiere ale paginii 0–8 h, sau None dacă lipsește vreunul"""
    h = hashlib.sha256()
    try:
        for nm in MG_FIS:
            with open(os.path.join(d, pre + nm), "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
    except OSError:
        return None
    return h.hexdigest()


def mg_pastreaza():
    """copia paginii 0–8 h fără WIS2, pentru oprire; amprenta se scrie ultima, deci o copie întreruptă nu este luată drept bună"""
    for nm in MG_FIS:
        shutil.copyfile(os.path.join(OUT, nm), os.path.join(CACHE, "wis2_baza_" + nm))
    with open(os.path.join(CACHE, "wis2_baza_mg.sha256"), "w") as fh:
        fh.write(mg_suma(OUT) or "")


def mg_copie_buna():
    try:
        with open(os.path.join(CACHE, "wis2_baza_mg.sha256")) as fh:
            return mg_de_baza(CACHE, pre="wis2_baza_") and fh.read() == mg_suma(CACHE, "wis2_baza_")
    except (OSError, ValueError):
        return False


def scoate_wis2(state, state_p):
    """după oprirea WIS2: cadrele și pagina 0–8 h corectate cu el dispar imediat, și dacă nu există niciun volum radar nou. Fără urme WIS2 nu face nimic"""
    scos = [f["key"] for f in state["frames"] if f.get("wis2")]
    if scos:
        state["frames"] = [f for f in state["frames"] if not f.get("wis2")]
        with open(state_p + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False)
        os.replace(state_p + ".tmp", state_p)
        with open(os.path.join(OUT, "frames.js.tmp"), "w", encoding="utf-8") as fh:
            fh.write("window.RADAR_STATE=" + json.dumps(state, ensure_ascii=False) + ";\n")
        os.replace(os.path.join(OUT, "frames.js.tmp"), os.path.join(OUT, "frames.js"))
        for nm in os.listdir(OUT):
            if nm[:12] in scos and nm.endswith(".dat"):
                os.remove(os.path.join(OUT, nm))
        log.info("WIS2 oprit: %d cadre corectate cu el au fost scoase", len(scos))
    if not mg_de_baza(OUT):                           # datele înaintea indexului: până la capăt pagina rămâne marcată, iar rularea următoare reia
        buna = mg_copie_buna()
        for nm in MG_FIS:
            if buna:
                shutil.copyfile(os.path.join(CACHE, "wis2_baza_" + nm), os.path.join(OUT, nm + ".tmp")); os.replace(os.path.join(OUT, nm + ".tmp"), os.path.join(OUT, nm))
            elif os.path.exists(os.path.join(OUT, nm)):      # fără o copie de bază întreagă, pagina lipsește până la următoarea prognoză
                os.remove(os.path.join(OUT, nm)); log.info("WIS2 oprit: %s scos, nu există o copie de bază întreagă", nm)


# ---------------- cadre pentru momentele recuperate ----------------
def light_frame(m, C, per):
    """cadrul paginii pentru un moment recuperat după o întrerupere (doar observația: imaginile, buletinul,
       cumulele; fără prognoză, deplasare sau produse de volum complet, care au sens doar pentru momentul curent)"""
    t = ts_time(m + "0000"); cu_wis2 = False
    # intensitatea afișată pe aceeași scară ca imaginea curentă (13.12.2026: cadrele recuperate ieșeau fără evaporare
    # și fără corecția cu pluviometrele, de 2–3 ori mai mari la aceeași reflectivitate, iar intensitatea „sărea” pe pagină)
    if evap_use() and "rate_ev" in C:
        C["rate"] = C["rate_ev"]
    try:
        yw = yw_factor(t); Q = None
        if wis2.MOD == "produse":
            try:
                yw, Q = factor_afisat(t, yw)
            except Exception as e:
                log.warning("cadrul recuperat %s: factorul WIS2 a eșuat (%s); rămâne cel de bază", m, e)
        if yw is not None:
            C["rate"] = np.where(np.isfinite(C["rate"]), C["rate"] * yw[0], np.nan).astype(np.float32); cu_wis2 = Q is not None
    except Exception as e:
        log.warning("cadrul recuperat %s: corecția intensității cu pluviometrele a eșuat (%s)", m, e)
    a1, a1h, _ = accum_1km(1, t)
    a24, a24h, _ = accum_1km(24, t)
    head, lines = bulletin(t, C, per, None, a1, a1h)
    lines = [ro_num(l) for l in lines if not l.startswith(("Deplasarea ecourilor", "Precipitațiile din amonte"))]
    head = ro_num(head)
    write_frame(m, C, per, a1, a24, None)
    return {"key": m, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "head": head, "lines": lines,
            "radars": {k: {"t": ts_time(v["ts"]).strftime("%H:%M"), "lat": v["lat"], "lon": v["lon"], "el": v["elev"],
                           "wl": v["wl"], "ml": v.get("ml"), "fixed": v.get("fixed_km2")} for k, v in per.items()},
            "motion": None, "met": C.get("met_key"), "arrows": [], "nowcast": False,
            "nc_why": "moment recuperat ulterior: prognoza se calculează doar pentru imaginea cea mai nouă",
            "verif": None, "hazard": False, "iso": None, "recovered": True, **({"wis2": True} if cu_wis2 else {}),
            "a1": a1h.strftime("%Y-%m-%dT%H:%MZ") if a1 is not None else None,
            "a24": a24h.strftime("%Y-%m-%dT%H:%MZ") if a24 is not None else None, "q": dict(ACC_ADJ)}


# ---------------- principal ----------------
def _obs_count(store, key):
    """câte stații au temperatura în ora `key` în arhiva orară"""
    return sum(1 for v in store.values() if key in v and len(v[key]) > 2 and v[key][2] is not None)


def obs_page_refresh(newest, store=None):
    """pagina de observații se refăcea doar la :55, iar ora nouă de la stații apare la ~:15–:40, deci pagina putea
       rămâne cu o oră în urmă. Dacă arhiva are o oră mai nouă decât pagina, se pornește obs_harti.py (separat,
       cel mult o dată la 15 minute; obs_harti.py are propriul blocaj contra rulărilor suprapuse)."""
    try:
        if not newest:
            return
        m = json.loads(open(os.path.join(HERE, "data", "meta.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
        run = datetime.strptime(m["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        last = (run + timedelta(hours=max(m["hours"]))).strftime("%Y-%m-%dT%H")
        if last >= newest:
            # ora e pe pagină, dar poate cu doar o parte din stații: măsurătorile întârziate (12.12.2026, ora 22 UTC
            # publicată cu 84 de stații din 158) se aduc pe pagină dacă arhiva are cu cel puțin 3 stații mai mult
            if store is None:
                return
            try:
                sj = open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read()
                sh = json.loads(sj.split("=", 1)[1].rstrip().rstrip(";\n").rstrip(";"))["h"].get(newest)
                npage = sum(1 for v in (sh or {}).get("t", []) if v is not None)
            except Exception:
                return
            if _obs_count(store, newest) - npage < 3:
                return
        mark = os.path.join(CACHE, "obs_pornit.txt")
        if os.path.exists(mark) and time.time() - os.path.getmtime(mark) < 15 * 60:
            return
        open(mark, "w").write(newest)
        if os.environ.get("HARTI_CLOUD"):               # în cloud, cloud_obs.py pornește observațiile după radar
            open(os.path.join(HERE, "_obs_cerere.txt"), "w").write(newest)
            log.info("pagina de observații are ultima oră %s UTC, arhiva %s UTC: actualizarea urmează după radar", last[-2:], newest[-2:])
            return
        import subprocess
        exe = sys.executable
        if os.name == "nt" and exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"
        subprocess.Popen([exe, os.path.join(HERE, "obs_harti.py")], cwd=HERE,
                         creationflags=(0x00000008 | 0x00000200) if os.name == "nt" else 0,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        log.info("pagina de observații are ultima oră %s UTC, arhiva %s UTC: pornită actualizarea", last[-2:], newest[-2:])
    except Exception as e:
        log.warning("pagina de observații nu a putut fi pornită (%s)", e)


def refresh_stations(now):
    """temperatura și punctul de rouă la stații pentru tipul la sol: observațiile orare (rețeaua ANM prin EUMETNET)
       apar la ~15–40 min după ora plină, iar arhiva e actualizată de obs_harti.py doar la :55, deci tipul la sol
       putea folosi temperaturi vechi de până la 2 ore. Dacă ora curentă lipsește din arhivă, se citește aici
       (cel mult o dată la 15 minute, între :15 și :47, ca să nu se suprapună cu obs_harti.py)."""
    try:
        if not (15 <= now.minute <= 47):
            return
        mark = os.path.join(CACHE, "statii_citite.txt")
        if os.path.exists(mark) and time.time() - os.path.getmtime(mark) < 5 * 60:
            return
        store_p = os.path.join(HERE, "arhiva_orara.json")
        store = json.load(open(store_p, encoding="utf-8"))
        def newest_full(stv):            # ultima oră cu T și Td la cel puțin 15 stații (ca în met_points)
            cnt = {}
            for v in stv.values():
                for k, r in v.items():
                    if len(r) > 5 and r[2] is not None and r[5] is not None:
                        cnt[k] = cnt.get(k, 0) + 1
            return max((k for k, n in cnt.items() if n >= 15), default="")
        newest = newest_full(store)
        if newest >= now.strftime("%Y-%m-%dT%H"):
            # ora curentă e în arhivă; se recitește totuși dacă are cu mult mai puține stații decât orele anterioare
            # (măsurătorile întârziate sosesc până la ~:45)
            ref = [_obs_count(store, (now - timedelta(hours=k)).strftime("%Y-%m-%dT%H")) for k in range(1, 7)]
            ref = sorted(ref)[len(ref) // 2] if ref else 0
            if _obs_count(store, newest) >= 0.95 * ref:
                obs_page_refresh(newest, store)
                return
        open(mark, "w").write(now.isoformat())
        import obs_harti
        st = obs_harti.update_store()
        newest2 = newest_full(st)
        _MET.clear()
        log.info("stații: arhiva orară reîmprospătată pentru tipul la sol (ultima oră %s → %s, %d stații)",
                 newest[-5:], newest2[-5:], _obs_count(st, newest2))
        obs_page_refresh(newest2, st)
    except Exception as e:
        log.warning("stațiile nu au putut fi reîmprospătate (%s); rămân datele de la %s", e, "ultima citire")


def spawn_script(name, mark_name, every_min):
    """pornește separat un script din același folder (cel mult o dată la every_min minute)"""
    if os.environ.get("HARTI_CLOUD"):                   # în cloud scripturile sunt pornite de cloud_obs.py, unul după altul
        return
    try:
        mark = os.path.join(CACHE, mark_name)
        if os.path.exists(mark) and time.time() - os.path.getmtime(mark) < every_min * 60:
            return
        open(mark, "w").write(datetime.now(timezone.utc).isoformat())
        import subprocess
        exe = sys.executable
        if os.name == "nt" and exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"
        subprocess.Popen([exe, os.path.join(HERE, name)], cwd=HERE,
                         creationflags=(0x00000008 | 0x00000200) if os.name == "nt" else 0,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        log.info("pornit %s", name)
    except Exception as e:
        log.warning("%s nu a putut fi pornit (%s)", name, e)


# ---------------- trecerea pe grila extinsă (toată țara) ----------------
GRID_SIG = {"XW": XW, "XE": XE, "YS": YS, "YN": YN, "pagina": [PXW, PXE, PYS, PYN]}


def _old_to_new(a_old, fill):
    """matrice (GH_OLD, GW_OLD) de pe grila veche → (GH, GW): aceeași origine și pas, doar decalaj de rânduri/coloane"""
    out = np.full((GH, GW), fill, a_old.dtype)
    dr, dc = YN - YN_OLD, XW_OLD - XW
    out[dr:dr + GH_OLD, dc:dc + GW_OLD] = a_old
    return out


def migreaza_grila():
    """o singură dată, la trecerea de la grila Galați (3 radare) la grila României (7 radare): cumulele orare
       începute și încheiate (1 km), compozitele ultimelor 3 ore și hărțile de ecouri fixe se mută pe grila nouă
       (zonele noi rămân necunoscute până se adună date); prognozele și câmpurile de model decupate pe fereastra
       veche a paginii se șterg (se refac singure)"""
    mark = os.path.join(QPE, "grila.json")
    try:
        prev = json.load(open(mark, encoding="utf-8"))
    except Exception:
        prev = None
    if prev == GRID_SIG:
        return
    # grila de lucru s-a schimbat (sau e prima trecere de pe grila veche): se mută fișierele; altfel s-a schimbat doar
    # fereastra paginii și se șterg doar câmpurile decupate pe ea
    grid_changed = prev is None or any(prev.get(k) != GRID_SIG[k] for k in ("XW", "XE", "YS", "YN"))
    t0 = time.time(); nm_ok = 0; nm_del = 0
    n_old = GH_OLD * GW_OLD
    for nm in sorted(os.listdir(QPE)) if grid_changed else []:
        p = os.path.join(QPE, nm)
        try:
            if re.match(r"h1_\d{10}\.npz$", nm):
                with np.load(p) as d:
                    D = {k: d[k] for k in d.files}
                if D["S"].size != n_old:
                    continue
                for k in ("S", "N", "Se"):
                    if k in D:
                        D[k] = _old_to_new(D[k].reshape(GH_OLD, GW_OLD), 0).ravel()
                np.savez_compressed(p + ".tmp.npz", **D); os.replace(p + ".tmp.npz", p); nm_ok += 1
            elif re.match(r"k1e?_\d{10}\.npz$", nm):
                with np.load(p) as d:
                    D = {k: d[k] for k in d.files}
                if D["mm"].shape != (GH_OLD, GW_OLD):
                    continue
                D["mm"] = _old_to_new(D["mm"], np.nan)
                np.savez_compressed(p + ".tmp.npz", **D); os.replace(p + ".tmp.npz", p); nm_ok += 1
        except Exception as e:
            log.warning("grila nouă: %s nu poate fi mutat (%s) — se șterge", nm, e)
            try:
                os.remove(p); nm_del += 1
            except OSError:
                pass
    geoms = {}
    for nm in os.listdir(CACHE) if grid_changed else []:
        m = re.match(r"geom_([A-Z]{3})_[0-9a-f]+\.npz$", nm)
        if m:
            try:
                with np.load(os.path.join(CACHE, nm)) as d:
                    pix = d["pix"]
                if pix.size and int(pix.max()) < n_old:
                    geoms.setdefault(m.group(1), []).append(pix)
            except Exception:
                pass
    for nm in sorted(os.listdir(CACHE)):
        p = os.path.join(CACHE, nm)
        try:
            if not grid_changed and not nm.startswith(("nwp", "fc", "fx", "sm_", "analiza_t")):
                continue
            if re.match(r"compz?_\d{12}\.npy$", nm):
                a = np.load(p)
                if a.shape == (GH_OLD, GW_OLD):
                    np.save(p, _old_to_new(a, np.nan)); nm_ok += 1
            elif re.match(r"clutter_[A-Z]{3}(_e\d)?\.npz$", nm):
                code = nm[8:11]
                with np.load(p) as d:
                    f, n = d["f"], int(d["n"])
                pix = next((x for x in geoms.get(code, []) if x.size == f.size), None)
                if pix is not None:
                    full = np.zeros(n_old, np.float32); full[pix] = f
                    np.savez(p[:-4] + "_grila.tmp.npz", full=_old_to_new(full.reshape(GH_OLD, GW_OLD), 0.0), n=n)
                    os.replace(p[:-4] + "_grila.tmp.npz", p[:-4] + "_grila.npz"); nm_ok += 1
                else:
                    log.info("grila nouă: harta de ecouri fixe %s rămâne (se folosește doar dacă se potrivește cu punctele noi)", nm)
            elif (re.match(r"(nwp|fc|fcz.?|fx.?)_.*\.npy$", nm) or re.match(r"sm_\d{12}_\d{3}\.npz$", nm)
                  or nm == "analiza_t.npz"):
                os.remove(p); nm_del += 1
        except Exception as e:
            log.warning("grila nouă: %s nu poate fi mutat (%s)", nm, e)
    for nm in os.listdir(CACHE) if grid_changed else []:   # geometriile grilei vechi (mari; cele noi se refac la prima rulare)
        if re.match(r"v?geom_[A-Z]{3}_[0-9a-f]+\.npz$", nm):
            try:
                os.remove(os.path.join(CACHE, nm)); nm_del += 1
            except OSError:
                pass
    json.dump(GRID_SIG, open(mark, "w", encoding="utf-8"))
    log.info("grila nouă (România, %d × %d km): %d fișiere mutate, %d șterse (%.0f s)", GW, GH, nm_ok, nm_del, time.time() - t0)


def main():
    t_start = time.time()
    for d in (OUT, CACHE, QPE):
        os.makedirs(d, exist_ok=True)
    migreaza_grila()
    now = datetime.now(timezone.utc)
    if not os.environ.get("RADAR_SEPARAT"):          # în cloud, stațiile se citesc în fluxul produselor
        refresh_stations(now)
    if os.path.exists(os.path.join(HERE, "drumuri_descarca.py")) and not os.path.exists(os.path.join(HERE, "drumuri_date", "brut", "gata.txt")):
        spawn_script("drumuri_descarca.py", "drumuri_descarca_pornit.txt", 60)
    try:                                   # verificarea modelului de drum: descărcarea datelor la cerere (verif/cerere.txt ≠ 0)
        cq = os.path.join(HERE, "verif", "cerere.txt")
        if os.path.exists(cq) and open(cq).read().strip() not in ("", "0"):
            spawn_script("verif_descarca.py", "verif_pornit.txt", 10)
    except Exception:
        pass
    if os.path.exists(os.path.join(HERE, "drumuri.py")) and os.path.exists(os.path.join(HERE, "drumuri_date", "drumuri_1km.npz")):
        spawn_script("drumuri.py", "drumuri_pornit.txt", 14)
    st_p = os.path.join(QPE, "stare.json")
    try:
        S = json.load(open(st_p, encoding="utf-8"))
    except Exception:
        S = {}
    S.setdefault("done", {}); S.setdefault("ml", {})
    state_p = os.path.join(OUT, "frames.json")
    try:
        state = json.load(open(state_p, encoding="utf-8"))
    except Exception:
        state = {"frames": []}
    if state.get("bounds") and [round(x, 4) for x in state["bounds"]] != [round(x, 4) for x in BOUNDS]:
        state = {"frames": []}
    if state.get("format") != 2:
        state = {"frames": []}
    if wis2.MOD != "produse":                         # după oprire, cadrele corectate cu WIS2 nu mai rămân pe pagină
        scoate_wis2(state, state_p)
    # 1. ce volume există la ANM
    with ThreadPoolExecutor(len(RCODES)) as ex:
        lists = dict(zip(RCODES, ex.map(lambda c: _safe(listing, c, default={}), RCODES)))
    lim = (now - timedelta(hours=LOOKBACK_H)).strftime("%Y%m%d%H%M")
    avail = {}
    for code, found in lists.items():
        for ts, prods in found.items():
            if ts[:12] >= lim and all(p in prods for p in ("dBZ", "ZDR", "KDP", "RhoHV")):
                avail.setdefault(ts[:12], {})[code] = ts
    avail_minutes = set(avail)
    # un moment de timp se procesează când toate radarele au volumul; un radar lipsă nu mai ține pagina pe loc:
    # dacă celelalte au deja și momentul următor (+5 min) iar radarul lipsă nu are nici acel moment, compozitul
    # se face cu radarele disponibile (ca la compozitele operative cu timp-limită, de ex. OPERA), altfel după 15 minute
    def _next(m):
        return (ts_time(m + "0000") + timedelta(minutes=5)).strftime("%Y%m%d%H%M")

    def _late(m):
        n = _next(m)
        if n not in avail:
            return False
        missing = [c for c in RCODES if c not in avail[m]]
        return bool(missing) and all(c not in avail[n] for c in missing) and len(avail[n]) >= len(avail[m])
    ready = [m for m in sorted(avail) if m not in S["done"] and
             (len(avail[m]) == len(RCODES) or _late(m) or now - ts_time(m + "0000") >= timedelta(minutes=15))]
    for m in ready:
        if len(avail[m]) < len(RCODES):
            log.info("momentul %s: fără %s (volum întârziat sau lipsă la ANM)", m[8:], ", ".join(c for c in RCODES if c not in avail[m]))
    if not ready:
        log.info("niciun volum nou")
    newest = ready[-1] if ready else None
    order = ([newest] if newest else []) + [m for m in ready if m != newest]      # întâi cel mai nou (pentru pagină), apoi recuperarea
    hours = Hours()
    shown = None
    recovered = []
    nproc = 0
    for m in order:
        if time.time() - t_start > BUDGET_S:
            log.info("timp epuizat: %d momente rămân pentru rularea următoare", len(order) - nproc)
            break
        # volumul complet (strat de topire + profil vertical) se citește cel mult o dată la 30 de minute pe radar
        tried = S.setdefault("ml_try", {})
        want = {c: (now - datetime.fromisoformat(tried[c]) > timedelta(minutes=29)) if c in tried else True for c in avail[m]}
        want = {c: w and m == newest for c, w in want.items()}
        for c, w in want.items():
            if w:
                tried[c] = now.isoformat()

        def one(code):
            try:
                return code, process_radar(code, avail[m][code], want[code]), None
            except Exception as e:
                return code, None, e
        # ora momentului e deja închisă (cumulul orar scris): nu se mai adaugă nimic, altfel ora s-ar rescrie
        # doar din volumele adăugate acum
        if os.path.exists(os.path.join(QPE, "k1_%s.npz" % hour_end(m).strftime("%Y%m%d%H"))):
            S["done"][m] = []
            nproc += 1
            continue
        with ThreadPoolExecutor(len(avail[m])) as ex:
            got = list(ex.map(one, list(avail[m])))
        # ANM listează volumul înainte să termine de scris fișierul („volum incomplet”, antet HDF5 invalid).
        # Momentul nu se marchează ca procesat: se reîncearcă la rularea următoare, cât timp e mai nou de 30 de
        # minute; abia apoi se face compozitul cu radarele care se pot citi. Înainte (06.12.2026) momentul era
        # marcat ca procesat fără volume, iar orele rămâneau cu 9 din 12 volume → cumulul orar necunoscut.
        bad = [code for code, r, err in got if r is None]
        if bad and now - ts_time(m + "0000") < timedelta(minutes=30):
            log.info("momentul %s: volum încă incomplet la %s — se reîncearcă la rularea următoare", m[8:], ", ".join(bad))
            nproc += 1
            continue
        per = {}
        for code, r, err in got:
            if r is None:
                log.warning("%s %s: volumul nu poate fi citit (%s)", code, m, err)
                continue
            if r.get("ml"):
                S["ml"][code] = {"t": now.isoformat(), "ml": r["ml"]}
            if r.get("vobs") is not None:
                S.setdefault("vpr", {})[code] = vpr_update(S.get("vpr", {}).get(code), r["vobs"], now)
            per[code] = r
        if not per:
            S["done"][m] = []
            nproc += 1
            continue
        # strat de topire: al radarului (≤ 3 ore), altfel media celorlalte
        mlr = {c: v["ml"] for c, v in S["ml"].items() if now - datetime.fromisoformat(v["t"]) <= timedelta(hours=3)}
        try:
            FL = model_fl_grid(ts_time(m + "0000"))
        except Exception as e:
            log.info("izoterma 0 °C din model indisponibilă (%s)", e); FL = None
        for code, r in per.items():
            mlx, mlb_v, note = ml_for_radar(code, r, mlr.get(code), FL)
            r["ml_ok"] = note.startswith("radar")
            if m == newest:
                log.info("%s strat de topire: %s; hybrid scan fără ecouri de sol: %d puncte mutate pe o elevație superioară, %d rămân ecou de sol",
                         code, note, r.get("tilt_up", 0), int(r["fixed"].sum()) if "fixed" in r else -1)
            st = S.get("vpr", {}).get(code)
            if st and now - datetime.fromisoformat(st["t"]) > timedelta(hours=3):
                st = None
            fl = float(np.nanmedian(mlx[2])) if mlx is not None else None
            fl = fl if fl is not None and fl > 0 else None
            prof = vpr_profile(st, fl, r["h0"])
            classify(r, mlx, prof, mlb_v)
            if m == newest:
                d = r["dzv"][r["valid"] & (r["cls"] >= 3)]
                log.info("%s profil vertical: %s", code, "convectiv — fără corecție" if prof and prof.get("conv") else
                         ("corecție la sol medie %+.1f dB (de la %+.1f la %+.1f) pe %d puncte cu precipitații" % (float(d.mean()), float(d.min()), float(d.max()), d.size)
                          if prof and d.size else ("indisponibil" if not prof else "fără precipitații")))
        C = composite(per)
        if m == newest and C.get("vpr_px"):
            pmm = C["cls"] >= 3
            log.info("corecția VPR pe %d puncte: intensitate medie %.2f → %.2f mm/h, maximă %.1f → %.1f mm/h",
                     C["vpr_px"], float(np.nanmean(C["rate_nv"][pmm])), float(np.nanmean(C["rate"][pmm])),
                     float(np.nanmax(C["rate_nv"][pmm])), float(np.nanmax(C["rate"][pmm])))
        hours.add(m, C["rate"].ravel(), C["qvalid"].ravel(), C["rate_ev"].ravel() if "rate_ev" in C else None)
        save_comp(m, C)
        S["done"][m] = sorted(per)
        nproc += 1
        if m == newest:
            shown = (m, C, per)
            try:                                      # analizorul: volumele complete (din octeții deja descărcați)
                t_v = time.time()
                with ThreadPoolExecutor(len(per)) as ex:
                    okv = list(ex.map(lambda c: _safe(vol_export, c, avail[m][c], default=False), list(per)))
                relief_export()
                vol_index()
                log.info("analizor: %d volume complete scrise (%.1f s)", sum(bool(x) for x in okv), time.time() - t_v)
            except Exception as e:
                log.warning("analizor: volumele complete nu au putut fi scrise (%s)", e)
        elif newest and ts_time(newest + "0000") - ts_time(m + "0000") <= timedelta(minutes=FRAME_SPAN_MIN):
            try:
                recovered.append(light_frame(m, C, per))
            except Exception as e:
                log.warning("cadrul recuperat %s nu a putut fi scris (%s)", m, e)
        if nproc % 12 == 0:
            hours.save()
    hours.save()
    fin = finalize_hours(hours, avail_minutes, now, set(S["done"]))
    try:
        evap_verify(now)
    except Exception as e:
        log.warning("verificarea variantei cu evaporare a eșuat (%s)", e)
    S["done"] = {k: v for k, v in S["done"].items() if k >= lim}
    json.dump(S, open(st_p + ".tmp", "w", encoding="utf-8")); os.replace(st_p + ".tmp", st_p)
    log.info("procesate %d momente (%.0f s, %.1f MB descărcați în %d cereri); ore închise: %s",
             nproc, time.time() - t_start, STATS["bytes"] / 1e6, STATS["req"], ", ".join(fin) or "—")
    if shown is None:
        return bool(fin)
    m, C, per = shown
    t = ts_time(m + "0000")
    key = m
    a1, a1h, _ = accum_1km(1, now)
    a24, a24h, n24 = accum_1km(24, now)
    # --- grindină și rafale din volumul complet (doar dacă există nuclee ≥ 40 dBZ) ---
    Hz = None; iso = None; hz_note = None
    if any(np.nanmax(np.append(np.where(r["cls"] >= 3, r["Z"], np.nan), -99)) >= 40 for r in per.values()):
        try:
            iso = isotherms(now)
        except Exception as e:
            hz_note = "izotermele 0 °C / −20 °C din model nu sunt disponibile (%s); grindina nu se poate estima" % e
            log.warning(hz_note)
        if iso is not None:
            for code, r in per.items():
                if np.nanmax(np.append(np.where(r["cls"] >= 3, r["Z"], np.nan), -99)) >= 40:
                    try:
                        r["col"] = column_products(r, iso)
                    except Exception as e:
                        log.warning("%s: volumul complet nu poate fi citit (%s)", code, e)
            Hz = hazards(per, True)
    if Hz is not None:
        # produsele de volum doar unde compozitul vede precipitații (clasă ≥ 3, ≥ 20 dBZ, în cel mult 2 km): 12.12.2026
        # MESH 6–15 mm și POH 58–100 % apăreau pe Carpați fără niciun ecou de precipitații (ecouri de sol la elevațiile
        # superioare); MESH/POH cer ecouri ≥ 40/45 dBZ deasupra izotermei 0 °C (Witt et al. 1998; Waldvogel et al. 1979)
        try:
            from scipy.ndimage import maximum_filter
            prc = C["valid"] & (C["cls"] >= 3) & (np.nan_to_num(C["Z"], nan=-99.0, neginf=-99.0) >= 20)
            okc = maximum_filter(prc.astype(np.uint8), size=5) > 0
            for k in ("vil", "mesh", "poh"):
                Hz[k] = np.where(okc, Hz[k], np.where(np.isfinite(Hz[k]), 0.0, np.nan)).astype(np.float32)
            for k in ("et18", "ett", "wg"):
                if k in Hz:
                    Hz[k] = np.where(okc, Hz[k], np.nan).astype(np.float32)
            # grindina și rafalele din volum doar în celule convective: ecou ≥ 30 dBZ în cel mult 2 km (pragul minim
            # al celulelor SCIT, Johnson et al. 1998); 12.12.2026: MESH 2–6 mm lângă ninsoare de 20–25 dBZ
            cel = maximum_filter((C["valid"] & (C["cls"] >= 3) &
                                  (np.nan_to_num(C["Z"], nan=-99.0, neginf=-99.0) >= 30)).astype(np.uint8), size=5) > 0
            # grindina cere în plus un nucleu ≥ 40 dBZ în cel mult 2 km (SHI/MESH folosesc doar ecourile ≥ 40 dBZ,
            # Witt et al. 1998): 12.12.2026, 19:40 UTC, POH 52–54 % și MESH 3 mm în măzăriche de iarnă de 18–32 dBZ,
            # cu vârful ecoului de 18 dBZ la 1,6 km — imposibil fizic (ecoul de 45 dBZ nu poate fi mai sus)
            hc = maximum_filter((C["valid"] & (C["cls"] >= 3) &
                                 (np.nan_to_num(C["Z"], nan=-99.0, neginf=-99.0) >= 40)).astype(np.uint8), size=5) > 0
            for k in ("mesh", "poh"):
                Hz[k] = np.where(hc, Hz[k], np.where(np.isfinite(Hz[k]), 0.0, np.nan)).astype(np.float32)
            Hz["wg"] = np.where(cel, Hz["wg"], np.nan).astype(np.float32)
            # vârful ecoului: pixelii izolați cu peste 3 km deasupra medianei vecinilor (5×5) sunt artefacte de volum
            # (12.12.2026: 9,1 km lângă vârfuri de 1,7–3,2 km); fără vecini valizi, pixelul izolat se elimină.
            # et18 e în metri: pragurile sunt 3000 m (19.12.2026: erau scrise 3.0, adică 3 m, și eliminau aproape
            # toate vârfurile peste 3 m care difereau cu peste 3 m de vecini)
            e18 = Hz["et18"]
            for rr_, cc_ in zip(*np.where(np.nan_to_num(e18, nan=0.0) > 3000.0)):
                w_ = e18[max(rr_ - 2, 0):rr_ + 3, max(cc_ - 2, 0):cc_ + 3].copy()
                w_[min(rr_, 2), min(cc_, 2)] = np.nan
                nb = w_[np.isfinite(w_)]
                if nb.size < 3 or e18[rr_, cc_] - float(np.median(nb)) > 3000.0:
                    e18[rr_, cc_] = np.nan
            Hz["et18"] = e18
            if "ett" in Hz:                               # temperatura la vârf doar unde vârful a rămas valid
                Hz["ett"] = np.where(np.isfinite(e18), Hz["ett"], np.nan).astype(np.float32)
            core = np.nan_to_num(Hz["vil"]) >= 15
            hail = np.zeros((GH, GW), np.uint8)
            hail[(np.nan_to_num(Hz["poh"]) >= 50) & core] = 1
            hail[(np.nan_to_num(Hz["mesh"]) >= 20) & core] = 2
            hail[(np.nan_to_num(Hz["mesh"]) >= 50) & core] = 3
            wind = np.zeros((GH, GW), np.uint8)
            wind[np.nan_to_num(Hz["wg"]) >= 60] = 1
            wind[np.nan_to_num(Hz["wg"]) >= 90] = 2
            risk = np.zeros((GH, GW), np.uint8)
            risk[hail == 1] = 1
            risk[(hail == 2) | (wind == 1)] = 2
            risk[(hail == 3) | (wind == 2)] = 3
            Hz.update({"hail": hail, "wind": wind, "risk": risk})
        except Exception as e:
            log.info("filtrul produselor de volum fără precipitații a eșuat (%s)", e)
    m24 = None
    try:
        m24 = mesh_swath(Hz, t)
        if m24 is not None:
            log.info("urmele de grindină 24 h: %d km² cu MESH ≥ 5 mm, maxim %.0f mm", int(np.isfinite(m24).sum()), float(np.nanmax(m24)))
    except Exception as e:
        log.warning("urmele de grindină 24 h au eșuat (%s)", e)
    # --- deplasare și prognoză 2 h ---
    nc = None
    try:
        nc = nowcast(m)
    except Exception as e:
        log.exception("prognoza imediată a eșuat (%s)", e)
    mot = None; arrows = []; verif = None
    if nc and nc.get("mot"):
        M = nc["mot"]
        mot = {"vx": M["um"], "vy": M["vm"], "kmh": math.hypot(M["um"], M["vm"]),
               "spre": (math.degrees(math.atan2(M["um"], M["vm"])) + 360) % 360, "n": M["n"], "cc": round(M["ccm"], 2)}
        rain = np.nan_to_num(C["rate"]) >= 0.1
        # săgeți la 20 km, unde există precipitații în 15 km
        for i in range(PR0 + 15, PR0 + PH - 1, 30):
            for j in range(PC0 + 15, PC0 + PW - 1, 30):
                if not INSIDE[i - PR0, j - PC0] or not rain[max(0, i - 15):i + 16, max(0, j - 15):j + 16].any():
                    continue
                arrows.append([round(float(GLON[i, j]), 4), round(float(GLAT[i, j]), 4), round(float(M["u"][i, j]), 1), round(float(M["v"][i, j]), 1)])
    if nc and nc.get("fc"):
        save_forecasts(m, nc["fc"])
        try:
            save_zforecasts(m, nc)
        except Exception as e:
            log.warning("salvarea prognozelor de reflectivitate pentru verificare a eșuat (%s)", e)
    Vz = None
    # verificarea scorurilor e doar un diagnostic: când laptopul e încărcat și rularea a durat deja peste 100 s,
    # se sare peste ea, ca harta să fie publicată la timp (scorurile se adună la rulările următoare)
    if time.time() - RUN_T0 > 100:
        log.info("rulare lentă (%.0f s până aici): verificarea prognozei se sare de data asta", time.time() - RUN_T0)
    else:
     try:
         verif = verify_nowcast(m, C["rate"])
         try:
             Vz = verify_reflectivity(m)
             for ln in zverif_summary(Vz):
                 log.info("verificare reflectivitate (%d cazuri din %s): %s", len(Vz["cases"]), Vz["since"], ln)
         except Exception as e:
             log.warning("verificarea reflectivității a eșuat (%s)", e)
     except Exception as e:
         log.warning("verificarea prognozei a eșuat (%s)", e)
    # --- prognoza 0 … 6 h: radar îmbinat cu modelele calibrate pe radar (ca SINFONY / STEPS) ---
    ext = None
    try:
        ext = seamless(m, t, nc)
        if ext:
            sm_save(m, ext)
            if nc and nc.get("fc"):
                sm_blend_nowcast(nc, ext)
            else:                                     # fără ecouri de extrapolat: primele 2 ore vin din modelele calibrate
                nc = dict(nc or {})
                fcl = []; fzl = []
                for L in SM_NCL:
                    F = np.full((GH, GW), np.nan, np.float32); F[PSL] = ext["f"][L]; fcl.append(F)
                    Z = np.full((GH, GW), np.nan, np.float32); Z[PSL] = ext_dbz(ext["f"][L]); fzl.append(Z)
                nc["fc"] = fcl; nc["fz"] = fzl; nc["from_nwp"] = True
    except Exception as e:
        log.warning("prognoza 0–6 h a eșuat (%s); rămâne prognoza radar de 2 ore", e)
        ext = None
    if time.time() - RUN_T0 > 150:
        log.info("rulare lentă (%.0f s până aici): verificarea prognozei 0–6 h se sare de data asta", time.time() - RUN_T0)
    else:
        try:
            sm_verify(m, C["rate"])
        except Exception as e:
            log.warning("verificarea prognozei 0–6 h a eșuat (%s)", e)
    # intensitatea afișată (acum și în prognoză) corectată cu pluviometrele; verificările de mai sus rămân pe radar
    yw = None
    if evap_use() and "rate_ev" in C:                  # varianta cu evaporare, dacă verificarea a arătat că e mai bună
        C["rate"] = C["rate_ev"]
    try:
        yw = yw_factor(now)
        if yw is not None:
            Fy = yw[0]
            C["rate_raw"] = C["rate"]
            C["rate"] = np.where(np.isfinite(C["rate"]), C["rate"] * Fy, np.nan).astype(np.float32)
            if nc and nc.get("fc"):
                nc["fc"] = [np.where(np.isfinite(F), F * Fy, np.nan).astype(np.float32) for F in nc["fc"]]
            if ext:
                for L in list(ext["f"]):
                    ext["f"][L] = np.where(np.isfinite(ext["f"][L]), ext["f"][L] * Fy[PSL], np.nan).astype(np.float32)
                for L in list(ext.get("C") or {}):
                    ext["C"][L] = np.where(np.isfinite(ext["C"][L]), ext["C"][L] * Fy[PSL], np.nan).astype(np.float32)
    except Exception as e:
        log.warning("corecția intensității cu pluviometrele a eșuat (%s)", e); yw = None
    # --- prognoza radar 0–3 h: extrapolarea imaginii afișate (vezi PROGNOZA RADAR 0–3 h) ---
    nl_h, nl_info = 0, {}
    try:
        nl_verify(m, C["rate"])
    except Exception as e:
        log.warning("verificarea continuă a prognozei 0–3 h a eșuat (%s)", e)
    try:
        src = nl_cal_refresh(t)
        log.info("calibrarea probabilităților: %s", "; ".join("%s +%d: %d emisii cu precipitații" % (k[0], k[1], v[0]) for k, v in sorted(src.items())) or "banca de test (încă prea puține cazuri)")
    except Exception as e:
        log.warning("calibrarea din verificarea continuă a eșuat (%s): banca de test", e)
    try:
        nl_h, nl_info = nl_guard()
    except Exception as e:
        log.warning("garda de calitate a prognozei 0–3 h a eșuat (%s)", e)
    global ZH_CUR
    try:
        zh_verify(m)
        ZH_CUR, zh_info = zh_guard()
        log.info("reflectivitatea prognozată: până la +%d min (%s)", ZH_CUR,
                 "; ".join("+%d: %s/%s, %d cazuri" % (L, v[0], v[1], v[2]) if v[0] is not None else "+%d: banca de test" % L for L, v in sorted(zh_info.items())) or "banca de test")
    except Exception as e:
        log.warning("verificarea orizontului reflectivității a eșuat (%s)", e); ZH_CUR = NL_ZH
    if nc and nc.get("mot"):
        try:
            nl = nowcast_lag(nc, C)
            nc["fc"] = nl["fc"]; nc["fz"] = nl["fz"]; nc["prob"] = nl["p"]; nc["zlag_all"] = None
            nc["from_nwp"] = False; nc["lag"] = True; nc["hz"] = nl_h; nc["r0"] = C["rate"]
            nl_save(m, nl, C["rate"])
            try:
                zh_save(m, nl)
            except Exception as e:
                log.warning("salvarea reflectivității pentru verificare a eșuat (%s)", e)
            if nl_h < 10:
                nc = {"mot": nc["mot"], "fc": None, "why": "verificarea arată că extrapolarea nu bate persistența nici la +10 min"}
            log.info("prognoza 0–3 h: extrapolare lagrangiană; termene afișate până la +%d min (%s)", nl_h,
                     "; ".join("+%d: %s" % (L, "%s/%s, %d cazuri" % (v[0], v[1], v[2]) if v[0] is not None else "banca de test")
                               for L, v in sorted(nl_info.items()) if L in (30, 60, 120, 180)))
        except Exception as e:
            log.exception("prognoza 0–3 h a eșuat (%s)", e)
            nc = {"mot": nc.get("mot"), "fc": None, "why": "prognoza 0–3 h a eșuat"}
    elif nc is not None and nc.get("from_nwp"):
        # fără ecouri de extrapolat: pagina Radar nu mai arată modelele drept „prognoză radar”
        nc = {"mot": None, "fc": None, "why": nc.get("why") or "fără precipitații de extrapolat"}
    # WIS2 intră abia aici: verificările, calibrarea, garda și prognozele salvate pentru ele sunt deja scrise, din arhiva de bază. De aici se schimbă numai
    # intensitățile afișate; probabilitățile rămân cele calibrate. Fără WIS2 (sau cu modul oprit) nu se execută nimic
    baza = None
    if wis2.MOD == "produse":
        try:                                          # pagina 0–8 h fără WIS2, păstrată pentru oprire
            mg_write(m, t, ext, nc, yw)
            if mg_de_baza(OUT, m):
                mg_pastreaza()
        except Exception as e:
            log.warning("pagina „Precipitații 0–8 h” de bază nu a putut fi păstrată (%s)", e)
        try:
            C, nc, ext, yw, baza = afisare_wis2(C, nc, ext, yw, now)
        except Exception as e:
            log.warning("corecția afișată din WIS2 a eșuat (%s); rămâne cea de bază", e)
    try:                                              # pagina „Precipitații 0–8 h” (la :00 și :30)
        mg_write(m, t, ext, nc, yw, bool(baza))
    except Exception as e:
        log.warning("pagina „Precipitații 0–8 h” nu a putut fi scrisă (%s)", e)
    try:                                              # relația Z–R a imaginii de acum, pentru reflectivitatea după +2 h
        globals()["_ZR"] = zr_pmm(C["rate"], C["Z"])
    except Exception as e:
        log.info("relația Z–R din imaginea de acum nu a putut fi calculată (%s): Marshall–Palmer", e)
        globals()["_ZR"] = None
    has_fc = bool(nc and nc.get("fc"))
    head, lines = bulletin(t, C, per, mot, a1, a1h)
    # completări: prognoza pentru Galați, riscuri, verificare
    drop = ("Surse:", "Deplasarea ecourilor") + (("Precipitațiile din amonte",) if nc and nc.get("fc") else ())
    lines = [l for l in lines if not l.startswith(drop)] + extra_lines(C, nc, Hz, mot, None if (nc and nc.get("lag")) else verif, hz_note, iso) + nl_lines(nc, nl_info) + ([] if (nc and nc.get("lag")) else sm_lines(ext)) + doppler_line(per, Hz) + [l for l in lines if l.startswith("Surse:")]
    wx0 = None
    try:
        set_cells(C, Hz)
    except Exception as e:
        log.warning("celulele convective de acum nu au putut fi extrase (%s)", e); _CELLS.clear()
    try:
        ncell = cells_track(key, t, C, Hz, (nc or {}).get("mot"))
        log.info("analizor: %d celule ≥ %.0f dBZ urmărite", ncell, CT_DBZ)
    except Exception as e:
        log.warning("analizor: urmărirea celulelor a eșuat (%s)", e)
    try:                                              # efectul de tren (trenuri.py): celule noi în același loc + vectorii Corfidi
        import trenuri
        _a3 = {}
        def a3_at(la, lo, r):
            if "a" not in _a3:
                _a3["a"] = accum_1km(3, t)[0]
            a = _a3["a"]
            if a is None:
                return None
            i = int(np.argmin(np.abs(GLAT[:, 0] - la))); j = int(np.argmin(np.abs(GLON[0, :] - lo))); k = int(math.ceil(r))
            w = a[max(0, i - k):i + k + 1, max(0, j - k):j + k + 1]
            return float(np.nanmax(w)) if np.isfinite(w).any() else None
        ntr = trenuri.run(t, OUT, CACHE, a3_at)
        if ntr:
            log.info("efect de tren: %d zone cu celule noi formate succesiv în același loc", ntr)
    except Exception as e:
        log.warning("efect de tren: analiza a eșuat (%s)", e)
    try:
        if ext:
            w0 = wx_nowcast(t, ext, nc, None, Hz, now=C, leads=[0])
            if w0 and 0 in w0["T"]:
                wx0 = {k: w0[k].get(0) for k in ("T", "G", "W", "S", "K", "J")}
    except Exception as e:
        log.warning("temperatura / rafala / riscurile de acum au eșuat (%s)", e)
    files = write_frame(key, C, per, a1, a24, Hz, wx0, m24)
    zch = {}
    wx = None
    if has_fc or ext:
        ftyp = None
        try:
            ftyp = fc_surface_types(C, nc, t, Hz, ext)
        except Exception as e:
            log.warning("tipul precipitației în prognoză a eșuat (%s)", e)
        try:
            wx = wx_nowcast(t, ext, nc, ftyp, Hz)
            add = wx_lines(wx)
            try:
                add += inst_lines(t)
            except Exception as e:
                log.warning("textul despre furtuni a eșuat (%s)", e)
            lines = lines[:-1] + add + lines[-1:] if lines and lines[-1].startswith("Surse:") else lines + add
        except Exception as e:
            log.warning("temperatura / rafala / riscurile 0–6 h au eșuat (%s)", e); wx = None
        try:
            if has_fc and nc.get("fz") and nc.get("zlag_all") and Vz is not None and not nc.get("lag"):
                zch = choose_zvariant(Vz)
                for n in range(NC_STEPS):
                    lead = (n + 1) * NC_DT
                    if zch[30 if lead <= 45 else 60] == "L":
                        F = nc["zlag_all"][n]
                        nc["fz"][n] = np.where(np.isfinite(F) & (F >= NC_ZTHR), F, -np.inf).astype(np.float32)
                log.info("prognoza reflectivității: +10…+40 min %s, +50…+120 min %s (FSS S-PROG/extrapolare: %s)",
                         zch[30], zch[60], "; ".join("+%d: %s/%s %s" % (ld, *(("%.3f" % x) if x is not None else "–" for x in zch["%d_scor" % ld][:2]), zch["%d_scor" % ld][2]) for ld in ZV_LEADS))
        except Exception as e:
            log.warning("alegerea variantei de prognoză a eșuat (%s); rămâne S-PROG", e); zch = {}
        try:
            if not (nc and nc.get("lag")):
                sm_blend_z(nc, ext)
        except Exception as e:
            log.warning("îmbinarea reflectivității cu modelele a eșuat (%s)", e)
        try:
            a24ctx = a24_context(a24, a24h, t)
        except Exception as e:
            log.info("cumulul de 24 h în prognoză: contextul nu a putut fi pregătit (%s)", e); a24ctx = None
        write_nowcast(key, nc, Hz, ftyp, ext, wx, a24ctx, nc.get("hz", 120) if nc else 120)
    if baza:
        try:
            scrie_baza(key, baza, C, nc, t, Hz, ext)
        except Exception as e:
            log.warning("valorile de bază pentru evaluare nu au putut fi scrise (%s): prognoza nu va fi evaluată", e)
    lat = None
    try:
        lat = lat_record(key, t, now)
        src_i = next((i for i, l in enumerate(lines) if l.startswith("Surse:")), len(lines))
        lines = lines[:src_i] + lat_line(lat) + lines[src_i:]
    except Exception as e:
        log.info("întârzierea imaginii nu a putut fi notată (%s)", e)
    lines = [ro_num(l) for l in lines]; head = ro_num(head)
    frame = {"key": key, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "head": head, "lines": lines,
             "radars": {k: {"t": ts_time(v["ts"]).strftime("%H:%M"), "lat": v["lat"], "lon": v["lon"], "el": v["elev"],
                            "wl": v["wl"], "ml": v.get("ml"), "fixed": v.get("fixed_km2")} for k, v in per.items()},
             "motion": mot, "met": C.get("met_key"), "arrows": arrows,
             "conv": bool(wx0 and wx0.get("S") is not None),
             "nowcast": has_fc or bool(ext), "nc_why": (nc or {}).get("why"), "verif": verif,
             "leads": (list(range(10, nc.get("hz", 120) + 1, 10)) if has_fc else [])
                      + ([L for L in EXT_LEADS if L > (nc.get("hz", 120) if has_fc else 0)] if ext else []),
             "pl": nc.get("hz", 0) if has_fc and nc.get("lag") else 0,
             "pg": {str(L): v for L, v in nl_info.items()} if nl_info else None,
             "zl": ZH_CUR if has_fc and nc.get("lag") else None, "pk": NL_PSKILL if has_fc and nc.get("lag") else None,
             "pr": {str(L): r for L, r in NL_RADIUS.items()} if has_fc and nc.get("lag") else None,
             "ext": {"run": ext["run"], "w": {str(k): ext["w"][k] for k in list(range(10, 121, 10)) + list(EXT_LEADS) if k in ext["w"]},
                     "src": ext.get("wsrc")} if ext else None,
             "zm": {"s": zch.get(30, "A"), "l": zch.get(60, "A")} if has_fc else None,
             "hazard": Hz is not None, "wx": bool(wx) or bool(wx0), "yw": {"h": yw[1], "n": yw[2]} if yw else None, "iso": iso and {"h0": round(float(np.mean([p[2] for p in iso["pts"]]))), "h20": round(float(np.mean([p[3] for p in iso["pts"]])))},
             "a1": a1h.strftime("%Y-%m-%dT%H:%MZ") if a1 is not None else None,
             "a24": a24h.strftime("%Y-%m-%dT%H:%MZ") if a24 is not None else None, "n24": n24, "q": dict(ACC_ADJ),
             **({"wis2": True} if baza else {}), "lat": lat, "cal": sorted("%s+%d" % k for k in NL_PCAL_SRC)}
    try:                                              # punctualitatea cadrelor, pentru audit
        if lat:
            import audit_local
            audit_local.frames(t, lat["acum"], [ts_time(f["key"] + "0000") for f in recovered])
    except Exception as e:
        log.warning("punctualitatea cadrelor nu a putut fi notată (%s)", e)
    newkeys = {key} | {f["key"] for f in recovered}
    state["frames"] = [f for f in state["frames"] if f["key"] not in newkeys] + recovered + [frame]
    state["frames"].sort(key=lambda f: f["key"])
    # fereastra paginii: ultimele 3 ore față de imaginea cea mai nouă (nu ultimele N cadre: după o întrerupere
    # nu trebuie să apară imagini de acum câteva ore lângă cea de acum)
    lim_f = (t - timedelta(minutes=FRAME_SPAN_MIN)).strftime("%Y%m%d%H%M")
    state["frames"] = [f for f in state["frames"] if f["key"] >= lim_f][-KEEP_FRAMES:]
    if recovered:
        log.info("cadre recuperate: %s", ", ".join(f["key"] for f in recovered))
    keep = {f["key"] for f in state["frames"]}
    for nm in os.listdir(OUT):
        if re.match(r"\d{12}_", nm) and nm[:12] not in keep:
            os.remove(os.path.join(OUT, nm))
    curata_prognoze()
    state.pop("sat_mot", None)            # extrapolarea imaginii de satelit a fost scoasă (la cererea utilizatorului)
    vis = visibility(C) if len(per) == len(RCODES) or not state.get("vis") else state["vis"]
    state.update({"format": 2, "vis": vis, "bounds": BOUNDS, "center": CENTER, "ph": PH, "pw": PW, "gi": GI, "gj": GJ,
                  "radar_pos": RADAR_POS, "range_km": RANGE_KM,
                  "kx": KX, "ky": KY, "classes": CLASSES, "cls_col": CLS_COL, "sfc": SFC, "sfc_col": SFC_COL, "wxc": WX_CLASSES, "wx_col": WX_COL,
                  "radar_names": RADARS, "rcodes": RCODES, "pal": PAL,
                  "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    with open(state_p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(state_p + ".tmp", state_p)
    with open(os.path.join(OUT, "frames.js"), "w", encoding="utf-8") as fh:
        fh.write("window.RADAR_STATE=" + json.dumps(state, ensure_ascii=False) + ";\n")
    for nm in os.listdir(CACHE):          # cache vechi (volume întregi din versiunea anterioară)
        if nm.endswith(".hdf"):
            try:
                os.remove(os.path.join(CACHE, nm))
            except OSError:
                pass
    log.info("%s | %s", head, " ".join(lines))
    return True


def _safe(f, *a, default=None):
    try:
        return f(*a)
    except Exception as e:
        log.warning("%s%s: %s", f.__name__, a, e)
        return default


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "radar_galati.log"), encoding="utf-8")]
                        + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []))
    # paznic: o rulare blocată (de ex. o conexiune care nu se mai termină) ar împiedica pornirea rulărilor următoare
    # din Task Scheduler; după 4 minute și 45 de secunde procesul se oprește singur, iar rularea următoare reia de unde a rămas
    def _watchdog():
        log.error("rularea a depășit 8 minute și 20 de secunde — oprită forțat ca să nu blocheze rulările următoare")
        lasa_lacatul()
        logging.shutdown()
        os._exit(3)
    if not ia_lacatul():
        log.info("rularea anterioară este încă în curs — se reia la rularea următoare")
        sys.exit(0)
    # lacătul împiedică două rulări simultane, deci paznicul poate aștepta mai mult de 5 minute: pe un laptop încărcat
    # rularea se termină și publică (rulările programate între timp ies imediat), în loc să fie oprită înainte de publicare
    # Task Scheduler oprește sarcina la 9 minute, dar doar fereastra care a pornit-o: Python ar rămâne pornit în fundal
    # și s-ar aduna procese care mănâncă procesorul. De aceea scriptul se oprește singur înainte, la 8 minute și 20 s.
    _wd = threading.Timer(500, _watchdog); _wd.daemon = True; _wd.start()
    log.info("pornit")
    RUN_T0 = time.time()
    try:
        changed = main()
        if changed or "--publica" in sys.argv:
            if "--fara-publicare" not in sys.argv:
                publish()
    except Exception:
        log.exception("radarul a eșuat")
        sys.exit(1)
    finally:
        lasa_lacatul()
