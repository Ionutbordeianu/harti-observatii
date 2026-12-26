# -*- coding: utf-8 -*-
"""Pericolul de viituri rapide pe văi și de inundații din ploaie în orașe, pe toată România (celule de 1 km),
pentru următoarele 12 ore. Aceeași metodă ca harta Galațiului (drumuri_inundatii.py), pe grila de 1 km a paginii radar:

  1. Rețeaua de scurgere: direcțiile HydroSHEDS v1.1 la 15" (~460 × 330 m; Lehner, Verdin & Jarvis, 2008, EOS 89:
     relieful SRTM condiționat hidrologic, cu râurile cartate „arse” în relief, deci văile urmează râurile reale și
     în câmpie, unde direcțiile calculate pe un relief neprelucrat ies drepte și false). Din ele: suprafața bazinului
     din amonte și lungimea cursului cel mai lung; cotele (pentru panta cursului): Copernicus DEM GLO-90, media
     punctelor de 90 m din fiecare celulă de 15". Se păstrează și panta versanților pe celulele de 1 km (media și
     partea cu pante ≥ 15° și ≥ 25°), pentru stratul de versanți.
  2. Timpul de concentrare: formula Témez (norma spaniolă 5.2-IC), Tc = 0,3·(L/J^0,25)^0,76 (ore; L în km, J în
     m/m); durata ploii luate în calcul = Tc rotunjită în sus la 1, 2, 3, 4, 6, 9 sau 12 h.
  3. Pericolul de viitură rapidă ca în metoda ERICHA (Corral et al., 2019, Journal of Hydrology 572; sistemul de
     viituri rapide al EFAS): ploaia medie pe tot bazinul din amonte, pe durata Tc, comparată cu ploaia care revine
     o dată la 5, 10, 20, 50 și 100 de ani pentru aceeași durată, mediată la fel pe bazin. Ploile de referință:
     curbele IDF ale României (Sîrbu, Racovițeanu & Drobot, 2026, Climate 14(1):7), cu zona fiecărui punct
     (idf_ro.py). Văile luate în calcul: bazin între 2 și 1000 km² (de la 10 la 2 km² din 23.12.2026: torenții
     și văile scurte de pe versanți, ca pe harta Galațiului), întreg în fereastră (râurile mari: GloFAS, pe
     aceeași pagină). Ploaia de 1 km se ia în fiecare celulă de 15" din celula de 1 km în care cade; pe hartă, în
     fiecare celulă de 1 km se arată valea cu raportul cel mai mare. Se păstrează doar văile confirmate de un curs de
     apă natural cartat în OpenStreetMap (waterway=river sau stream, la cel mult OSM_DIST_M de centrul celulei de 15"),
     doar în câmpie (panta medie a celulei de 1 km sub OSM_PANTA):
     în câmpiile foarte plate (Bărăgan) relieful nu mai arată scurgerea, iar direcțiile HydroSHEDS trasează acolo și
     drumuri prin depresiuni fără niciun curs de apă; canalele de irigații și desecare (canal, drain, ditch) nu contează.
  4. În orașe (gradul de urbanizare Eurostat din GHSL, GHS-SMOD R2023A v2, 1 km: orașe și suburbii, codurile
     21–30): ploaia din fiecare celulă în 15 min, 30 min, 1 h și 3 h, comparată cu aceleași praguri. NP 133-2022
     (vol. II, 3.3.2) cere pentru canalizarea pluvială ploaia de 5 ani în localitățile sub 100.000 de locuitori și de
     10 ani peste, pe durata în care apa ajunge la secțiune, care pornește de la 5 / 10 / 15 min după pantă; de aceea
     duratele sub o oră. Clasa 8 = între ploaia de 2 și de 5 ani: sub norma actuală, dar rețelele vechi, înfundate sau
     mai mici pot să nu facă față (pragul de 2 ani: idf_ro.depth2).
     Pentru fiecare oră se ia cea mai mare valoare din ora care se încheie atunci (din 5 în 5 min): o ploaie
     torențială căzută între două ore întregi nu se mai împarte la jumătate.
  5. Ploaia: cea măsurată (radarele ANM corectate cu pluviometrele) în ultimele 12 ore și prognoza hărții de drumuri
     pe țară (prognoza radar îmbinată cu modelele 0–6 h, apoi modelele, până la 12 h): drumuri.py (DRUM_ZONA=tara)
     scrie drumuri_date/tara/ploaie_flux_tara.npz.
Ce NU intră: umiditatea solului, solul înghețat și topirea zăpezii, capacitatea reală a albiilor și a canalizării,
reducerea areală a ploii pe bazinele mari (curbele IDF sunt pentru un punct, deci pericolul pe bazinele mari poate
fi subestimat). Ieșiri: inundatii/tara/ (index.js, static.dat, f_LLL.dat), publicate de radar_galati.py."""
import io
import os
import sys
import json
import math
import time
import zipfile
import logging
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import radar_galati as rg          # noqa: E402  fereastra implicită = pagina radar (toată țara), ca drumurile pe țară
import drumuri_inundatii as dfl
import inundatii_semnal as sg     # noqa: E402
import idf_ro                       # noqa: E402

log = logging.getLogger("inundatii_tara")
DIR = os.path.join(HERE, "inundatii")
OUT = os.path.join(DIR, "tara")
STATIC = os.path.join(DIR, "hidro_tara.npz")
FLUX = os.path.join(HERE, "drumuri_date", "tara", "ploaie_flux_tara.npz")
VERSION = 2                        # 2: rețeaua de scurgere HydroSHEDS 15" (în locul D8 pe relieful de 1 km)
GL, GO = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]
NY, NX = GL.shape
N = NY * NX
A_MIN, A_MAX = 2.0, 1000.0
URB_D = dfl.URB_D
PAS_MIN = 5                        # fereastra ploii se mută din 5 în 5 minute în ora fiecărui termen
DURS = dfl.DURS
LIPSA_PART, LIPSA_TOT = 0.1, 0.5     # fracția din bazin fără ploaie cunoscută: date incomplete / indisponibile
TS = dfl.TS
MAX_AGE_H = 2.0                    # ploaia prognozată mai veche de atât nu se mai folosește
COP_URL = dfl.COP_URL
SMOD_URL = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_SMOD_GLOBE_R2023A/"
            "GHS_SMOD_E2020_GLOBE_R2023A_54009_1000/V2-0/tiles/GHS_SMOD_E2020_GLOBE_R2023A_54009_1000_V2_0_R%d_C%d.zip")
SMOD_TILES = [(r, c) for r in (3, 4, 5) for c in (19, 20, 21, 22)]
URBAN_MIN = 21                     # GHS-SMOD nivelul 2: 21 suburban, 22–23 orașe mici, 30 centru urban
UA = {"User-Agent": "HartiMeteo-Inundatii/1.0 (pagina publica de informare)"}


def _get(url, tries=3, timeout=120):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            if i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(3 * (i + 1))


# ---------------- datele statice (o singură dată) ----------------
# grila rețelei de scurgere: celulele de 15" ale HydroSHEDS (aliniate la grade întregi) care acoperă fereastra de 1 km
HS = 240                                             # celule pe grad
_LA_N = float(GL[0, 0]) + 0.5 / rg.KY; _LA_S = float(GL[-1, 0]) - 0.5 / rg.KY
_LO_W = float(GO[0, 0]) - 0.5 / rg.KX; _LO_E = float(GO[0, -1]) + 0.5 / rg.KX
TOP = math.ceil(_LA_N * HS) / HS; LEFT = math.floor(_LO_W * HS) / HS
HY = int(round((TOP - math.floor(_LA_S * HS) / HS) * HS)); HX = int(round((math.ceil(_LO_E * HS) / HS - LEFT) * HS))
HN = HY * HX
HS_URL = "https://data.hydrosheds.org/file/hydrosheds-v1-dir/hyd_eu_dir_15s.zip"
DIRS = {1: (0, 1), 2: (1, 1), 4: (1, 0), 8: (1, -1), 16: (0, -1), 32: (-1, -1), 64: (-1, 0), 128: (-1, 1)}
# cursurile de apă cartate (OpenStreetMap, extrasul Geofabrik pentru România; © contribuitorii OpenStreetMap, ODbL)
OSM_URL = "https://download.geofabrik.de/europe/romania-latest.osm.pbf"
OSM_NPZ = os.path.join(DIR, "osm_rauri.npz")
OSM_V = 1
OSM_TIP = ("river", "stream")          # doar cursurile naturale; canalele de irigații / desecare nu confirmă o vale
OSM_DIST_M = 600.0                     # alegere: ~1,5 celule de 15" (460 × 330 m), cât pot diferi traseul HydroSHEDS și cel cartat
OSM_ZILE = 30                          # extrasul se reîmprospătează lunar
OSM_PANTA = 2.0                        # filtrul doar în câmpie: panta medie a celulei de 1 km sub 2° (la deal și la munte
                                       # rețeaua HydroSHEDS e sigură, iar OSM nu are toate pâraiele: prima rulare ar fi
                                       # ascuns 27 % din văile de peste 5°)


def dem():
    """din punctele de 90 m (Copernicus GLO-90): media altitudinii pe fiecare celulă de 15" a rețelei de scurgere și,
       pe fiecare celulă de 1 km, panta versanților (media și partea cu pante ≥ 15° și ≥ 25°)"""
    import tifffile
    KX, KY = rg.KX, rg.KY
    g0la, g0lo = float(GL[0, 0]), float(GO[0, 0])
    tiles = [(la, lo) for la in range(int(math.floor(_LA_S)), int(math.floor(_LA_N)) + 1)
             for lo in range(int(math.floor(_LO_W)), int(math.floor(_LO_E)) + 1)]
    zs = np.zeros(HN); cnt = np.zeros(HN)
    c1 = np.zeros(N); ss = np.zeros(N); s15 = np.zeros(N); s25 = np.zeros(N)
    missing = []

    def dl(t):
        la, lo = t
        n = "Copernicus_DSM_COG_30_%s%02d_00_%s%03d_00_DEM" % ("N" if la >= 0 else "S", abs(la), "E" if lo >= 0 else "W", abs(lo))
        try:
            return t, _get(COP_URL.format(n=n))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):          # placă fără uscat (mare): nu există în arhivă
                return t, None
            raise

    with ThreadPoolExecutor(6) as ex:
        for (la, lo), data in ex.map(dl, tiles):
            if data is None:
                missing.append("%d,%d" % (la, lo)); continue
            t = tifffile.TiffFile(io.BytesIO(data))
            pg = t.pages[0]
            sc = pg.tags[33550].value; tp = pg.tags[33922].value
            a = pg.asarray().astype(np.float64)
            if abs(tp[3] - lo) > 1e-6 or abs(tp[4] - (la + 1)) > 1e-6 or abs(sc[0] - 1.0 / a.shape[1]) > 1e-9 \
                    or abs(sc[1] - 1.0 / a.shape[0]) > 1e-9:
                raise ValueError("placa %d,%d are altă geometrie decât cea așteptată" % (la, lo))
            nr, nc = a.shape
            lat = la + 1 - np.arange(nr) * sc[1]; lon = lo + np.arange(nc) * sc[0]
            valid = np.isfinite(a) & (a > -1000)
            # celulele de 15" (punctul de 90 m e în colțul celulei: se ia celula de la sud-est de el)
            r15 = np.floor((TOP - lat) * HS + 1e-6).astype(np.int64); c15 = np.floor((lon - LEFT) * HS + 1e-6).astype(np.int64)
            okr = (r15 >= 0) & (r15 < HY); okc = (c15 >= 0) & (c15 < HX)
            if okr.any() and okc.any():
                m = valid[np.ix_(okr, okc)]
                ii = (r15[okr][:, None] * HX + c15[okc][None, :])[m]
                zs += np.bincount(ii, weights=a[np.ix_(okr, okc)][m], minlength=HN)
                cnt += np.bincount(ii, minlength=HN)
            # panta versanților, pe celulele de 1 km
            r = np.rint((g0la - lat) * KY).astype(np.int64); c = np.rint((lon - g0lo) * KX).astype(np.int64)
            okr = (r >= 0) & (r < NY); okc = (c >= 0) & (c < NX)
            if not okr.any() or not okc.any():
                continue
            a0 = np.where(valid, a, 0.0)
            dy = sc[1] * 111132.0
            dx = sc[0] * 111320.0 * np.cos(np.radians(lat))[:, None]
            gy = np.gradient(a0, axis=0) / dy; gx = np.gradient(a0, axis=1) / dx
            slope = np.degrees(np.arctan(np.hypot(gx, gy)))
            m = valid[np.ix_(okr, okc)]
            ii = (r[okr][:, None] * NX + c[okc][None, :])[m]
            sl = slope[np.ix_(okr, okc)][m]
            c1 += np.bincount(ii, minlength=N)
            ss += np.bincount(ii, weights=sl, minlength=N)
            s15 += np.bincount(ii, weights=(sl >= 15.0).astype(np.float64), minlength=N)
            s25 += np.bincount(ii, weights=(sl >= 25.0).astype(np.float64), minlength=N)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.where(cnt > 0, zs / cnt, 0.0)
        smean = np.where(c1 > 0, ss / c1, 0.0); f15 = np.where(c1 > 0, s15 / c1, 0.0); f25 = np.where(c1 > 0, s25 / c1, 0.0)
    log.info("relief: %d plăci Copernicus citite, %d fără uscat (%s)", len(tiles) - len(missing), len(missing), " ".join(missing))
    return z, (c1 > 0).reshape(NY, NX), smean.reshape(NY, NX), f15.reshape(NY, NX), f25.reshape(NY, NX)


def hydrosheds_dir():
    """direcțiile de scurgere HydroSHEDS v1.1, 15" (Lehner, Verdin & Jarvis, 2008, EOS 89(10): relieful SRTM
       condiționat hidrologic, cu râurile cartate „arse” în relief), pe fereastră plus o celulă de margine"""
    import tifffile
    data = _get(HS_URL, timeout=900)
    z = zipfile.ZipFile(io.BytesIO(data))
    nm = [n for n in z.namelist() if n.lower().endswith((".tif", ".tiff"))]
    if not nm:
        raise RuntimeError("arhiva HydroSHEDS nu conține GeoTIFF")
    t = tifffile.TiffFile(io.BytesIO(z.read(nm[0])))
    pg = t.pages[0]
    if 33550 in pg.tags and 33922 in pg.tags:
        sc = pg.tags[33550].value; tp = pg.tags[33922].value
        x0, y0, sx, sy = tp[3] - tp[0] * sc[0], tp[4] + tp[1] * sc[1], sc[0], sc[1]
    else:
        m = pg.tags[34264].value
        x0, y0, sx, sy = m[3], m[7], m[0], -m[5]
    if abs(sx - 1.0 / HS) > 1e-9 or abs(sy - 1.0 / HS) > 1e-9:
        raise RuntimeError("HydroSHEDS: pas neașteptat (%s, %s)" % (sx, sy))
    c0 = int(round((LEFT - x0) * HS)) - 1; r0 = int(round((y0 - TOP) * HS)) - 1
    a = pg.asarray()
    if r0 < 0 or c0 < 0 or r0 + HY + 2 > a.shape[0] or c0 + HX + 2 > a.shape[1]:
        raise RuntimeError("HydroSHEDS nu acoperă fereastra")
    return np.array(a[r0:r0 + HY + 2, c0:c0 + HX + 2], dtype=np.int64)


def network(D, z):
    """receptorul fiecărei celule de 15" (−1 = iese din fereastră / mare / depresiune închisă), nivelurile
       (ordinea de la izvoare spre vărsare: algoritmul lui Kahn), suprafața bazinului, lungimea cursului cel mai lung,
       cota izvorului lui și marcajul „bazinul începe în afara ferestrei”"""
    rr, cc = np.divmod(np.arange(HN), HX)
    rec = np.full(HN, -1, np.int64)
    edge = np.zeros(HN, bool)
    inner = D[1:-1, 1:-1].ravel()
    for code, (di, dj) in DIRS.items():
        m = inner == code
        tr, tc = rr[m] + di, cc[m] + dj
        ok = (tr >= 0) & (tr < HY) & (tc >= 0) & (tc < HX)
        idx = np.flatnonzero(m)
        rec[idx[ok]] = tr[ok] * HX + tc[ok]
        # celulele de margine care se varsă în fereastră: bazinul celulei-țintă începe în afara ferestrei
        MR, MC = np.nonzero(D == code)
        border = (MR == 0) | (MR == HY + 1) | (MC == 0) | (MC == HX + 1)
        tr2, tc2 = MR[border] - 1 + di, MC[border] - 1 + dj
        ok2 = (tr2 >= 0) & (tr2 < HY) & (tc2 >= 0) & (tc2 < HX)
        edge[tr2[ok2] * HX + tc2[ok2]] = True
    lat = TOP - (rr + 0.5) / HS
    dy = 111132.0 / HS; dx = 111320.0 / HS * np.cos(np.radians(lat))
    area = dy * dx / 1e6
    Lk = np.zeros(HN); ztop = z.copy(); lvl = np.full(HN, -1, np.int32)
    has = rec >= 0
    indeg = np.bincount(rec[has], minlength=HN)
    front = np.flatnonzero(indeg == 0)
    k = 0
    while front.size:
        lvl[front] = k
        g = front[has[front]]
        if g.size == 0:
            break
        d = rec[g]
        np.add.at(area, d, area[g])
        np.logical_or.at(edge, d, edge[g])
        step = np.hypot((rr[d] - rr[g]) * dy, (cc[d] - cc[g]) * dx[g]) / 1000.0
        cand = Lk[g] + step
        o = np.lexsort((cand, d))                     # pe fiecare receptor, ultimul = cel mai lung curs
        last = np.r_[d[o][1:] != d[o][:-1], True]
        dd, cm, zt = d[o][last], cand[o][last], ztop[g][o][last]
        up = cm > Lk[dd]
        Lk[dd[up]] = cm[up]; ztop[dd[up]] = zt[up]
        cnt = np.bincount(d, minlength=HN)
        indeg -= cnt
        nxt = np.unique(d)
        front = nxt[indeg[nxt] == 0]
        k += 1
    return rec, lvl, area, Lk, ztop, edge, k


def romania_mask():
    """celulele de 1 km din România (reuniunea județelor, INS: romania_contur.py), par / impar pe fiecare contur"""
    from romania_contur import INELE as rings
    la, lo = GL, GO
    inside = np.zeros((NY, NX), bool)
    for r in rings:
        x = np.array([q[0] for q in r]); y = np.array([q[1] for q in r]); c = np.zeros((NY, NX), bool)
        for i in range(len(r) - 1):
            x0, y0, x1, y1 = x[i], y[i], x[i + 1], y[i + 1]
            if y0 == y1:
                continue
            c ^= ((y0 > la) != (y1 > la)) & (lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0)
        inside |= c
    return inside


def mollweide(lat, lon):
    """proiecția Mollweide pe sferă cu raza 6 378 137 m (ESRI:54009, grila GHSL)"""
    R = 6378137.0
    phi = np.radians(lat); lam = np.radians(lon)
    th = phi.copy()
    for _ in range(30):
        th = th - (2 * th + np.sin(2 * th) - np.pi * np.sin(phi)) / (2 + 2 * np.cos(2 * th))
    return R * 2 * math.sqrt(2) / math.pi * lam * np.cos(th), R * math.sqrt(2) * np.sin(th)


def smod_1km():
    """gradul de urbanizare GHS-SMOD (JRC, R2023A v2, anul 2020) în centrul fiecărei celule de 1 km"""
    import tifffile
    x, y = mollweide(GL, GO)
    out = np.full((NY, NX), -200, np.int16)
    for r, c in SMOD_TILES:
        try:
            data = _get(SMOD_URL % (r, c))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                continue
            raise
        z = zipfile.ZipFile(io.BytesIO(data))
        nm = [n for n in z.namelist() if n.lower().endswith(".tif")]
        if not nm:
            continue
        t = tifffile.TiffFile(io.BytesIO(z.read(nm[0])))
        pg = t.pages[0]
        if 33550 in pg.tags and 33922 in pg.tags:
            sc = pg.tags[33550].value; tp = pg.tags[33922].value
            x0, y0, sx, sy = tp[3] - tp[0] * sc[0], tp[4] + tp[1] * sc[1], sc[0], sc[1]
        else:                                           # ModelTransformationTag: matrice 4×4, fără rotație
            m = pg.tags[34264].value
            x0, y0, sx, sy = m[3], m[7], m[0], -m[5]
        a = pg.asarray()
        col = np.floor((x - x0) / sx).astype(np.int64); row = np.floor((y0 - y) / sy).astype(np.int64)
        ok = (col >= 0) & (col < a.shape[1]) & (row >= 0) & (row < a.shape[0])
        out[ok] = a[row[ok], col[ok]]
    return out


def _download(url, path, timeout=900):
    """descarcă în fișier (pe bucăți), cu 3 încercări"""
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r, open(path, "wb") as fh:
                while True:
                    b = r.read(1 << 22)
                    if not b:
                        break
                    fh.write(b)
            return
        except Exception:
            if i == 2:
                raise
            time.sleep(5 * (i + 1))


def osm_lines(path):
    """liniile waterway=river|stream din fișierul OSM: (lon, lat) pentru fiecare, plus data datelor"""
    try:
        import osmium
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "osmium"], check=True)
        import osmium
    fp = osmium.FileProcessor(path)
    date = fp.header.get("osmosis_replication_timestamp", "")
    fp = (osmium.FileProcessor(path).with_locations()                 # pozițiile nodurilor se rețin înaintea filtrelor
          .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
          .with_filter(osmium.filter.TagFilter(*[("waterway", t) for t in OSM_TIP])))
    lines = []
    for w in fp:
        c = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        if len(c) >= 2:
            lines.append(np.array(c, np.float64))
    return lines, date


def raster_lines(lines):
    """celulele de 15" prin care trece cel puțin o linie (eșantionare la 1/50 de celulă: scapă doar colțuri tăiate
       pe mai puțin de atât)"""
    m = np.zeros(HN, bool)
    if not lines:
        return m.reshape(HY, HX)
    P = np.concatenate(lines); n = np.array([len(l) for l in lines])
    same = np.ones(len(P) - 1, bool); same[np.cumsum(n)[:-1] - 1] = False      # segmentele din aceeași linie
    col = (P[:, 0] - LEFT) * HS; row = (TOP - P[:, 1]) * HS
    I0 = np.flatnonzero(same)
    for a in range(0, I0.size, 200000):                  # pe bucăți, ca memoria să rămână mică
        i0 = I0[a:a + 200000]
        c0, r0, dc, dr = col[i0], row[i0], col[i0 + 1] - col[i0], row[i0 + 1] - row[i0]
        k = np.ceil(50.0 * np.maximum(np.abs(dc), np.abs(dr))).astype(np.int64) + 1
        seg = np.repeat(np.arange(i0.size), k)
        j = np.arange(seg.size) - np.repeat(np.cumsum(k) - k, k)
        f = j / np.maximum(k[seg] - 1, 1)
        cc = np.floor(c0[seg] + f * dc[seg]).astype(np.int64); rr = np.floor(r0[seg] + f * dr[seg]).astype(np.int64)
        ok = (rr >= 0) & (rr < HY) & (cc >= 0) & (cc < HX)
        m[rr[ok] * HX + cc[ok]] = True
    return m.reshape(HY, HX)


def near_mask(m, dist=None):
    """celulele cu centrul la cel mult dist metri de centrul unei celule marcate; pe benzi de latitudine, fiecare cu
       pasul est–vest al centrului ei (în bandă pasul variază cu sub 0,5 %), cu margini cât distanța"""
    from scipy.ndimage import distance_transform_edt
    dist = OSM_DIST_M if dist is None else dist
    dy = 111132.0 / HS
    mg = int(math.ceil(dist / dy)) + 1
    out = np.zeros(m.shape, bool)
    for a in range(0, HY, 64):
        b = min(HY, a + 64); a0 = max(0, a - mg); b0 = min(HY, b + mg)
        dx = 111320.0 / HS * math.cos(math.radians(TOP - (a + b) / 2.0 / HS))
        d = distance_transform_edt(~m[a0:b0], sampling=(dy, dx))
        out[a:b] = d[a - a0:b - a0] <= dist
    return out


def osm_aproape():
    """celulele de 15" aflate la cel mult OSM_DIST_M de un curs de apă natural cartat; păstrat în inundatii/osm_rauri.npz
       și reîmprospătat lunar (dacă reîmprospătarea eșuează, rămâne cel vechi)"""
    old = None
    try:
        S = np.load(OSM_NPZ)
        if int(S["v"]) == OSM_V and tuple(S["hshape"]) == (HY, HX) and float(S["top"]) == TOP and float(S["left"]) == LEFT:
            old = S
    except Exception:
        pass
    if old is not None and time.time() - float(old["t"]) < OSM_ZILE * 86400:
        return old["near"], str(old["date"]), int(old["nlin"])
    try:
        t0 = time.time()
        os.makedirs(DIR, exist_ok=True)
        pbf = os.path.join(DIR, "_romania.osm.pbf")
        _download(OSM_URL, pbf)
        try:
            lines, date = osm_lines(pbf)
        finally:
            try:
                os.remove(pbf)
            except OSError:
                pass
        if len(lines) < 10000:
            raise RuntimeError("prea puține cursuri de apă în extrasul OSM (%d)" % len(lines))
        m = raster_lines(lines)
        near = near_mask(m)
        np.savez_compressed(OSM_NPZ + ".tmp.npz", v=OSM_V, hshape=np.array([HY, HX]), top=TOP, left=LEFT, t=time.time(),
                            date=date, nlin=len(lines), near=near)
        os.replace(OSM_NPZ + ".tmp.npz", OSM_NPZ)
        log.info("OpenStreetMap: %d cursuri de apă (%s), %d celule de 15\" atinse, %.0f s",
                 len(lines), date, int(m.sum()), time.time() - t0)
        return near, date, len(lines)
    except Exception as e:
        if old is not None:
            log.warning("OpenStreetMap: reîmprospătarea a eșuat (%s); rămân datele din %s", e, str(old["date"]))
            return old["near"], str(old["date"]), int(old["nlin"])
        raise


def build_static():
    t0 = time.time()
    z, has, smean, f15, f25 = dem()
    ro = romania_mask()
    if (ro & ~has).sum() > 0.001 * ro.sum():
        raise RuntimeError("relieful lipsește în %d celule din România" % int((ro & ~has).sum()))
    smod = smod_1km()
    nurb = int(((smod >= URBAN_MIN) & ro).sum())
    if nurb < 2000 or (smod[ro] == -200).mean() > 0.01:
        raise RuntimeError("gradul de urbanizare (GHS-SMOD) nu a putut fi citit corect (%d celule urbane)" % nurb)
    D = hydrosheds_dir()
    rec, lvl, area, Lk, ztop, edge, nlev = network(D, z)
    if (lvl < 0).any():
        log.warning("rețeaua de scurgere: %d celule într-un ciclu (ignorate)", int((lvl < 0).sum()))
    J = np.maximum((ztop - z) / np.maximum(Lk * 1000.0, 1.0), 1e-4)
    tc = 0.3 * (np.maximum(Lk, 0.2) / J ** 0.25) ** 0.76
    # fiecare celulă de 15" → celula de 1 km în care cade centrul ei
    rr, cc = np.divmod(np.arange(HN), HX)
    lat = TOP - (rr + 0.5) / HS; lon = LEFT + (cc + 0.5) / HS
    r1 = np.rint((float(GL[0, 0]) - lat) * rg.KY).astype(np.int64); c1 = np.rint((lon - float(GO[0, 0])) * rg.KX).astype(np.int64)
    inside = (r1 >= 0) & (r1 < NY) & (c1 >= 0) & (c1 < NX)
    win = np.where(inside, r1 * NX + c1, -1)
    os.makedirs(DIR, exist_ok=True)
    np.savez_compressed(STATIC + ".tmp.npz", v=VERSION, shape=np.array([NY, NX]), pr0=rg.PR0, pc0=rg.PC0,
                        hshape=np.array([HY, HX]), top=TOP, left=LEFT,
                        rec=rec.astype(np.int32), area=area.astype(np.float32), tc=tc.astype(np.float32), edge=edge, lvl=lvl,
                        win=win.astype(np.int32), ro=ro, smod=smod, slope=smean.astype(np.float32), f15=f15.astype(np.float32),
                        f25=f25.astype(np.float32),
                        src="HydroSHEDS v1.1 15\" (direcțiile de scurgere); Copernicus DEM GLO-90 (relieful); GHS-SMOD R2023A v2, 2020 (orașele)")
    os.replace(STATIC + ".tmp.npz", STATIC)
    log.info("date statice: rețeaua HydroSHEDS (%d×%d celule de 15\", %d niveluri), relieful și orașele (%d celule urbane în România), %.0f s",
             HY, HX, nlev, nurb, time.time() - t0)


class HidroTara:
    def __init__(self):
        try:
            S = np.load(STATIC)
            ok = int(S["v"]) == VERSION and tuple(S["shape"]) == (NY, NX) and int(S["pr0"]) == rg.PR0 and int(S["pc0"]) == rg.PC0 \
                and tuple(S["hshape"]) == (HY, HX)
        except Exception:
            ok = False
        if not ok:
            build_static()
            S = np.load(STATIC)
        self.src = str(S["src"])
        self.rec = S["rec"].astype(np.int64); self.area = S["area"].astype(np.float64); self.tc = S["tc"].astype(np.float64)
        self.edge = S["edge"]; self.win = S["win"].astype(np.int64)
        self.ro = S["ro"].ravel(); self.smod = S["smod"].ravel()
        self.slope, self.f15, self.f25 = S["slope"].ravel(), S["f15"].ravel(), S["f25"].ravel()
        self.urb = (self.smod >= URBAN_MIN) & self.ro
        ins = self.win >= 0
        winc = np.where(ins, self.win, 0)
        # văile: celulele de 15" cu bazinul de 2–1000 km², întreg în fereastră, cu centrul în România
        self.chan = (self.area >= A_MIN) & (self.area <= A_MAX) & ~self.edge & ins & self.ro[winc]
        # doar văile confirmate de un curs de apă natural cartat în OpenStreetMap
        n0 = self.chan.copy()
        try:
            near, date, nlin = osm_aproape()
            sl = self.slope[winc]
            self.chan &= near.ravel() | (sl >= OSM_PANTA)
            cls = [("sub 2°", sl < 2), ("2–5°", (sl >= 2) & (sl < 5)), ("peste 5°", sl >= 5)]
            self.osm = {"data": date, "cursuri": nlin, "tip": list(OSM_TIP), "dist_m": OSM_DIST_M,
                        "vai_15s_toate": int(n0.sum()), "panta_max": OSM_PANTA,
                        "pe_panta": [[nm, int((n0 & c).sum()), int((self.chan & c).sum())] for nm, c in cls]}
            log.info("văi confirmate de OpenStreetMap: %d din %d celule de 15\" (panta medie pe 1 km: %s)", int(self.chan.sum()),
                     int(n0.sum()), "; ".join("%s %d→%d" % tuple(x) for x in self.osm["pe_panta"]))
        except Exception as e:
            log.exception("OpenStreetMap indisponibil (%s): văile nu sunt filtrate", e)
            self.osm = {"eroare": "%s: %s" % (type(e).__name__, str(e)[:200]), "vai_15s_toate": int(n0.sum())}
        self.ci = np.flatnonzero(self.chan)
        self.dur = np.array([next((d for d in DURS if d >= t), DURS[-1]) for t in self.tc[self.ci]])
        self.winc = winc
        rr = np.arange(HN) // HX
        self.w = np.cos(np.radians(TOP - (rr + 0.5) / HS)).astype(np.float32)
        lvl = S["lvl"].astype(np.int64)
        has = (self.rec >= 0) & (lvl >= 0)
        o = np.argsort(lvl, kind="stable"); o = o[has[o]]
        cut = np.nonzero(np.diff(lvl[o]))[0] + 1
        self.groups = [(g, self.rec[g]) for g in np.split(o, cut)]
        self.wacc = self.accumulate(self.w[:, None])[:, 0]
        # zona IDF a fiecărei celule de 15" și pragul fiecărei văi = media pragurilor punctuale pe bazinul din amonte
        lat = TOP - (rr + 0.5) / HS; lon = LEFT + (np.arange(HN) % HX + 0.5) / HS
        zone15 = idf_ro.zone_at(lat, lon)
        self.thr = np.zeros((self.ci.size, len(DURS), len(TS)), np.float32)
        for kd, d in enumerate(DURS):
            pt = np.stack([dfl.idf_depth(T, d, zone15) for T in TS], axis=-1).astype(np.float32)
            self.thr[:, kd, :] = (self.accumulate(pt * self.w[:, None])[self.ci] / self.wacc[self.ci, None])
        del pt
        self.zone = idf_ro.zone_at(GL, GO).ravel()
        self.zone_v = zone15[self.ci]
        self.thr_pt = {d: np.stack([dfl.idf_depth(T, d, self.zone) for T in TS], axis=-1) for d in URB_D}
        self.thr2 = {d: idf_ro.depth2(self.zone, d) for d in URB_D}

    def accumulate(self, x):
        y = np.array(x, copy=True)
        for g, d in self.groups:
            np.add.at(y, d, y[g])
        return y

    def basin_mean(self, X):
        """X: (celule de 1 km, k) → media pe bazinul din amonte al fiecărei văi (ci), (len(ci), k); pe bucăți de 8 coloane"""
        out = np.zeros((self.ci.size, X.shape[1]), np.float64)
        for a in range(0, X.shape[1], 8):
            x = X[self.winc, a:a + 8].astype(np.float64) * self.w[:, None]      # dublă precizie: ploaia pe o durată
            # e diferența a două cumulate mari
            out[:, a:a + 8] = self.accumulate(x)[self.ci] / self.wacc[self.ci, None]
        return out


# ---------------- pericolul ----------------
def _t(s):
    return datetime.strptime(str(s), "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def read_flux():
    F = np.load(FLUX)
    if tuple(F["shape"]) != (NY, NX):
        raise RuntimeError("ploaia drumurilor pe țară e pe altă grilă")
    # ploaia lipsă (radar / model indisponibil) se ține minte separat: în cumul intră ca 0, dar celulele afectate
    # se marchează „date incomplete / indisponibile”, nu „sub prag” (auditul din 21.12.2026)
    obs, fc, miss = [], [], []
    for key, out in (("obs", obs), ("fc", fc)):
        for k, t in enumerate(F[key + "_t"]):
            a = F[key][k].astype(np.float64).ravel()
            out.append((_t(t), np.nan_to_num(a))); miss.append((_t(t), ~np.isfinite(a)))
    return _t(F["tf"]), obs, fc, str(F["src"]), miss


def cu_wis2(pagina=False):
    """True dacă ploaia primită de la drumuri (sau pagina publicată) a fost calculată cu WIS2 pornit"""
    try:
        if pagina:
            with open(os.path.join(OUT, "index.js"), encoding="utf-8") as fh:
                return json.loads(fh.read().split("=", 1)[1].rstrip().rstrip(";")).get("wis2") is True
        with np.load(FLUX) as F:
            return "wis2" in F.files
    except (OSError, ValueError, IndexError):
        return False


def hazard_at(H, pts, pts_b, t):
    """văile (pe celulele de 15" ale rețelei): clasa (0 sub ploaia de 5 ani … 5 peste ploaia de 100 de ani), raportul
       față de ploaia de 5 ani pe aceeași durată și ploaia medie pe bazin; orașele (celule de 1 km): clasa și ploaia
       în 1 h / 3 h"""
    nv = H.ci.size
    ratio = np.zeros(nv); dep = np.zeros(nv); cls = np.zeros(nv, np.int8)
    for kd, d in enumerate(DURS):
        sel = H.dur == d
        if not sel.any():
            continue
        bm = dfl.accum(pts_b, t, d)[sel]
        thr = H.thr[sel, kd, :]
        ratio[sel] = bm / thr[:, 0]; dep[sel] = bm
        cls[sel] = dfl.classify_thr(bm, thr)
    u = H.urb
    A = {d: dfl.accum(pts, t, d) for d in URB_D}
    ucls = np.zeros(N, np.int8); a2 = np.zeros(N, bool)
    for d in URB_D:
        ucls[u] = np.maximum(ucls[u], dfl.classify_thr(A[d][u], H.thr_pt[d][u]))
        a2[u] |= A[d][u] >= H.thr2[d][u]
    return cls, ratio, dep, ucls, a2, A


def hazard_hour(H, pts, pts_b, t):
    """cel mai mare pericol din ora încheiată la t (ferestre din PAS_MIN în PAS_MIN minute)"""
    out = None
    for m in range(0, 60, PAS_MIN):
        c, r, p, uc, a2, A = hazard_at(H, pts, pts_b, t - timedelta(minutes=m))
        if out is None:
            out = [c, r, p, uc, a2, A]
            continue
        b = r > out[1]
        out[0] = np.maximum(out[0], c); out[2] = np.where(b, p, out[2]); out[1] = np.where(b, r, out[1])
        out[3] = np.maximum(out[3], uc); out[4] = out[4] | a2
        out[5] = {d: np.maximum(out[5][d], A[d]) for d in URB_D}
    c, r, p, uc, a2, A = out
    uc = np.where((uc == 0) & a2, 8, uc).astype(np.int8)
    return c, r, p, uc, A


def lipsa(H, miss, t0, t, cls, ucls):
    """marchează ce nu se poate evalua: ploaie necunoscută (nici radar, nici model) sau ore fără istoric (înainte de t0),
       pe durata fiecărei văi: 6 = date incomplete (≥ LIPSA_PART), 7 = indisponibile (≥ LIPSA_TOT)"""
    cls = cls.copy(); ucls = ucls.copy()
    for d in sorted(set(DURS) | {3}):
        a = t - timedelta(hours=d)
        gol = min(max((t0 - a).total_seconds() / 3600.0 / d, 0.0), 1.0)           # partea din durată fără istoric
        mc = np.zeros(N, bool)
        for tm, m in miss:
            if a < tm <= t:
                mc |= m
        if mc.any() or gol > 0:
            sel = H.dur == d
            fb = (H.basin_mean(mc[:, None].astype(np.float64))[:, 0] if mc.any() else np.zeros(cls.size)) + gol
            cls = np.where(sel & (cls == 0) & (fb >= LIPSA_TOT), 7, np.where(sel & (cls == 0) & (fb >= LIPSA_PART), 6, cls)).astype(np.int8)
            if d == 3:
                ucls = np.where(H.urb & (ucls == 0) & (mc | (gol >= LIPSA_PART)), 7, ucls).astype(np.int8)
    return cls, ucls


IAZ_NPZ = os.path.join(DIR, "osm_iazuri.npz")


def iazuri():
    """iazurile din OpenStreetMap (lon, lat, ha), păstrate în inundatii/osm_iazuri.npz și reîmprospătate lunar"""
    old = None
    try:
        S = np.load(IAZ_NPZ); old = S["P"], str(S["date"])
        if time.time() - float(S["t"]) < OSM_ZILE * 86400:
            return old
    except Exception:
        pass
    try:
        t0 = time.time(); os.makedirs(DIR, exist_ok=True); pbf = os.path.join(DIR, "_romania_iaz.osm.pbf")
        try:
            import osmium
        except ImportError:
            import subprocess
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "osmium"], check=True)
            import osmium
        _download(OSM_URL, pbf)
        try:
            date = osmium.FileProcessor(pbf).header.get("osmosis_replication_timestamp", "")
            P = sg.osm_iazuri(pbf)
        finally:
            try:
                os.remove(pbf)
            except OSError:
                pass
        if len(P) < 1000:
            raise RuntimeError("prea puține iazuri în extrasul OSM (%d)" % len(P))
        np.savez_compressed(IAZ_NPZ + ".tmp.npz", P=P, date=date, t=time.time())
        os.replace(IAZ_NPZ + ".tmp.npz", IAZ_NPZ)
        log.info("OpenStreetMap: %d iazuri și lacuri (%s), %.0f s", len(P), date, time.time() - t0)
        return P, date
    except Exception as e:
        if old is not None:
            log.warning("iazurile OSM: reîmprospătarea a eșuat (%s); rămân cele vechi", e)
            return old
        raise


def per_cell(H, ratio):
    """pe fiecare celulă de 1 km: valea (celula de 15") cu raportul cel mai mare (la egalitate, cu bazinul cel mai mare)"""
    w = H.win[H.ci]
    o = np.lexsort((H.area[H.ci], ratio, w))            # la egalitate (ex. fără ploaie): valea cu bazinul cel mai mare
    last = np.r_[w[o][1:] != w[o][:-1], True]
    return o[last], w[o][last]


def main():
    t_start = time.time()
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now(timezone.utc)
    tf, obs, fc, src, miss = read_flux()
    import wis2
    w2 = wis2.MOD == "produse" or cu_wis2()
    # după oprirea WIS2, pagina calculată cu el se reface o dată din ploaia de bază, chiar dacă aceasta e veche (ora ei rămâne scrisă pe pagină)
    if not fc or (now - tf).total_seconds() > MAX_AGE_H * 3600 and (w2 or not cu_wis2(pagina=True)):
        log.warning("ploaia prognozată lipsește sau e veche (%s); nu calculez", tf.strftime("%d.%m %H:%M"))
        return
    H = HidroTara()
    t_h = time.time()
    pts = dfl.cumulative(None, obs, fc)
    Cb = H.basin_mean(np.stack([p[1] for p in pts], axis=1))
    pts_b = [(pts[k][0], Cb[:, k]) for k in range(len(pts))]
    vlat = TOP - (H.ci // HX + 0.5) / HS; vlon = LEFT + (H.ci % HX + 0.5) / HS
    varea = H.area[H.ci]
    # celulele de 1 km cu cel puțin o vale (fundalul hărții: bazinul cel mai mare din celulă)
    vcell = np.zeros(N, bool); vcell[H.win[H.ci]] = True
    amax = np.full(N, np.nan); np.fmax.at(amax, H.win[H.ci], varea)
    # semnalele timpurii (inundatii_semnal.py); fiecare lipsește singur dacă datele lui nu sunt disponibile
    wv = H.win[H.ci]
    sem = {}
    p5b = None; luna = (now + timedelta(hours=2)).month
    try:
        S = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
        store = wis2.arhiva_produse(os.path.join(HERE, "arhiva_orara.json"))
        t5 = max((o[0] for o in obs), default=tf).replace(minute=0)
        p5, ns, acop = sg.ploaie5(S["st"], store, t5, GL.ravel(), GO.ravel())
        if p5 is not None:
            p5b = H.basin_mean(p5[:, None])[:, 0]
            sem["sol"] = {"pana": t5.strftime("%Y-%m-%dT%H:%MZ"), "statii": ns, "acoperire": round(100 * acop), "prag": sg.prag_umed(luna), "max": round(float(p5b.max()), 1),
                          "mediana": round(float(np.median(p5b)), 1), "vai": int(np.unique(wv[p5b >= sg.prag_umed(luna)]).size)}
        else:
            sem["sol"] = {"eroare": "doar %d stații au măcar jumătate din ore în ultimele 5 zile" % ns}
    except Exception as e:
        log.warning("semnalul de sol: %s", e); sem["sol"] = {"eroare": str(e)[:160]}
    iaz = None
    try:
        P, dz = iazuri()
        inn, iha, leg = sg.iazuri_pe_vai(H, P, TOP, LEFT, HS, HX, HY, A_MAX)
        iaz = inn, iha
        sem["iazuri"] = {"data": dz, "n": int(len(P)), "legate": leg}
    except Exception as e:
        log.warning("iazurile: %s", e); sem["iazuri"] = {"eroare": str(e)[:160]}

    def pec(v):                                        # maximul pe celula de 1 km
        a = np.full(N, np.nan, np.float32); np.fmax.at(a, wv, v.astype(np.float32)); return a.reshape(NY, NX)

    def vcount(v):
        return np.bincount(np.nan_to_num(pec(v)).astype(int).ravel()[np.unique(wv)], minlength=6).tolist()
    leads = []
    files = []
    for t, _ in fc:
        L = int(round((t - tf).total_seconds() / 60.0))
        if L % 60 == 0 and 0 <= L <= 720:
            leads.append((L, t))
    rez = []
    for L, t in leads:
        cls, ratio, dep, ucls, A = hazard_hour(H, pts, pts_b, t)
        a1, a3 = A[1], A[3]
        cls, ucls = lipsa(H, miss, pts[0][0], t, cls, ucls)
        sv, cells = per_cell(H, ratio)

        def fv(v):
            a = np.full(N, np.nan, np.float32); a[cells] = v[sv]; return a.reshape(NY, NX)

        def fu(v):
            a = np.full(N, np.nan, np.float32); a[H.urb] = v[H.urb]; return a.reshape(NY, NX)
        fields = [("ff", fv(cls.astype(np.float32)), 1), ("ffr", fv(np.minimum(np.round(ratio * 100.0), 9999)), 1),
                  ("ffp", fv(dep), 10), ("ffa", fv(np.round(varea)), 1), ("ffd", fv(H.dur.astype(np.float32)), 1),
                  ("pl", fu(ucls.astype(np.float32)), 1), ("plp", fu(a1), 10), ("pl3", fu(a3), 10), ("p15", fu(A[0.25]), 10), ("p30", fu(A[0.5]), 10)]
        am = sg.din_amonte(H, cls)
        so = sg.sol(H, dep, p5b, luna, DURS) if p5b is not None else np.zeros(cls.size, np.int8)
        fields += [("am", pec(am), 1), ("so", pec(so), 1)]
        semn = {"am": vcount(am), "so": vcount(so)}
        if L == 0:
            sc, scr = sg.scenariu(H, pts_b, t, DURS)
            fields += [("sc", pec(sc), 1), ("scr", pec(np.minimum(np.round(scr * 100.0), 9999)), 1)]
            if p5b is not None:
                fields.append(("p5", pec(np.round(p5b, 1)), 10))
            semn["sc"] = vcount(sc)
            sw, sce = per_cell(H, scr)
            q = sw[sc[sw] >= 1]; q = q[np.argsort(-scr[q])][:20]
            semn["top"] = [[round(float(vlat[k]), 3), round(float(vlon[k]), 3), int(sc[k]), int(round(scr[k] * 100)), int(round(varea[k])),
                            int(H.dur[k]), int(cls[k]) if cls[k] <= 5 else 0, int(iaz[0][k]) if iaz else None] for k in q]
        nm = "f_%03d.dat" % L
        open(os.path.join(OUT, nm + ".tmp"), "wb").write(rg.pack(fields, 0, 0, NY, NX))
        os.replace(os.path.join(OUT, nm + ".tmp"), os.path.join(OUT, nm))
        files.append({"L": L, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "f": nm})
        cs = cls[sv]
        top = sv[(cs >= 1) & (cs <= 5)]
        top = top[np.argsort(-ratio[top])][:20]
        rez.append({"L": L, "semnal": semn, "vai": np.bincount(cs, minlength=9).tolist(),
                    "orase": np.bincount(ucls[H.urb], minlength=9).tolist(),
                    "r_max": int(np.max(np.r_[ratio, 0]) * 100),
                    "top": [[round(float(vlat[k]), 3), round(float(vlon[k]), 3), int(cls[k]), int(round(ratio[k] * 100)),
                             int(round(varea[k])), int(H.dur[k]), round(float(dep[k]), 1), int(H.zone_v[k])] for k in top]})
    for nm in os.listdir(OUT):
        if nm.startswith("f_") and nm.endswith(".dat") and nm not in {x["f"] for x in files}:
            try:
                os.remove(os.path.join(OUT, nm))
            except OSError:
                pass
    # câmpurile care nu se schimbă: celulele cu văi (bazinul cel mai mare din celulă), zona IDF, orașele
    st = [("ffa", np.round(amax).reshape(NY, NX), 1),
          ("zona", np.where(H.ro, H.zone, np.nan).reshape(NY, NX), 1),
          ("urb", np.where(H.urb, H.smod, np.nan).reshape(NY, NX), 1)]
    if iaz is not None:
        st += [("iaz", pec(iaz[0]), 1), ("iazha", pec(np.minimum(np.round(iaz[1]), 30000)), 1)]
    open(os.path.join(OUT, "static.dat.tmp"), "wb").write(rg.pack(st, 0, 0, NY, NX))
    os.replace(os.path.join(OUT, "static.dat.tmp"), os.path.join(OUT, "static.dat"))
    KX, KY = rg.KX, rg.KY
    north = float(GL[0, 0]) + 0.5 / KY; west = float(GO[0, 0]) - 0.5 / KX
    meta = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "frame": tf.strftime("%Y-%m-%dT%H:%MZ"),
            "obs": [obs[0][0].strftime("%Y-%m-%dT%H:00Z"), obs[-1][0].strftime("%Y-%m-%dT%H:%MZ")] if obs else None,
            "ploaie": src, **({"wis2": True} if w2 else {}), "leads": files, "h": NY, "w": NX, "north": north, "west": west, "kx": KX, "ky": KY,
            "bounds": [west, north - NY / KY, west + NX / KX, north], "durate": DURS, "durate_oras": list(URB_D), "T": TS,
            "a_min": A_MIN, "a_max": A_MAX, "vai_n": int(vcell.sum()), "vai_15s": int(H.ci.size), "orase_n": int(H.urb.sum()),
            "relief": H.src, "osm": H.osm, "semnale": sem, "rezumat": rez}
    with open(os.path.join(OUT, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.INUNDT=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(OUT, "index.js.tmp"), os.path.join(OUT, "index.js"))
    log.info("inundații pe țară: %d termene, %d celule de vale (%d de 15\"), %d urbane; static %.0f s, pericol %.0f s; acum: văi %s, orașe %s",
             len(files), int(vcell.sum()), int(H.ci.size), int(H.urb.sum()), t_h - t_start, time.time() - t_h,
             rez[0]["vai"] if rez else "-", rez[0]["orase"] if rez else "-")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(os.path.join(HERE, "inundatii_tara.log"), encoding="utf-8")])
    ok, msg = True, ""
    try:
        main()
    except Exception as e:
        log.exception("inundații pe țară: eroare (%s)", e)
        ok, msg = False, "%s: %s" % (type(e).__name__, e)
    # starea ultimei rulări (publicată lângă hartă, ca o eroare să se vadă și de pe pagină)
    try:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "stare.js.tmp"), "w", encoding="utf-8") as fh:
            fh.write("window.INUNDT_STARE=" + json.dumps({"t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                         "ok": ok, "msg": msg[:400]}, ensure_ascii=False) + ";\n")
        os.replace(os.path.join(OUT, "stare.js.tmp"), os.path.join(OUT, "stare.js"))
    except Exception:
        pass
    sys.exit(0 if ok else 1)
