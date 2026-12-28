#!/usr/bin/env python3
"""
Hărți cu valorile ÎNREGISTRATE (ANM) pentru compararea cu modelele, pe grila comună ALADIN 2,3 km.

Pentru fiecare zi D (ultimele 10 zile):
  - tx  temperatura maximă a zilei D, ziua calendaristică 00–24 în ora standard a României (UTC+2), cum recomandă
        OMM (Guide to Climatological Practices, WMO-No. 100: extremele se atribuie zilei calendaristice; DAYCLI —
        extreme pe 24 h, nu pe două intervale de 12 h ca în SYNOP, care subestimează extremele), din valorile orare
  - tn  temperatura minimă a aceleiași zile calendaristice (00–24, UTC+2), din valorile orare
  - p24 precipitații 24 h pe aceeași zi calendaristică ca Tmax/Tmin (00–24, UTC+2): suma celor 24 de ore
        (23 UTC D−1 … 22 UTC D) din câmpurile orare ale zilelor climatologice ANM (06–06 UTC) — totalul zilnic
        (gridul ANM sau radar + pluviometre: radar polarimetric propriu, compozitul ANM unde lipsește; factor mediu pe
        sursă + conditional merging, Ehret 2002) împărțit pe ore după radar (Lewis et al. 2018); valorile la stații =
        sumele orare ale pluviometrelor pe aceleași 24 de ore; fără radar: kriging din pluviometre
  - precipitații 1 h: totalul zilei împărțit pe ore după radar (Lewis et al. 2018); ziua curentă: radar provizoriu
  - temperaturi: kriging cu regresie după altitudine, latitudine, longitudine (Hengl et al. 2007), validat zilnic
    prin validare încrucișată și față de gridul ANM (în jurnal); toate hărțile tăiate la granița României
  - wx  vântul maxim (medie 10 min), aceeași zi calendaristică (00–24, UTC+2), din observațiile orare la stații
  - gx  rafala maximă, același interval, din observațiile orare la stații

Surse (CC BY 4.0, Administrația Națională de Meteorologie, portalul opendata.geo.meteoromania.ro):
  - grid zilnic 1 km (COG): /data/grid/cog/{tmax|tmin|precip}/YYYY-MM-DD.tif   (apare cu 2–3 zile întârziere)
  - date zilnice la stații: /data/stations/by_year/YYYY.csv                    (apare a doua zi)
  - observații orare (24 h în urmă): api.meteogate.eu (EUMETNET E-SOH), arhivate local de acest script

Rulează din oră în oră (Task Scheduler). Publică pe GitHub Pages dacă există github.txt.
"""
import base64
import gzip
import hashlib
import json
import logging
import math
import os
import re
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
try:
    import cloud_patch  # noqa: F401  publicare robustă pe GitHub: arbori mari pe bucăți, reîncercări (vezi cloud_patch.py)
except ImportError:
    pass
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import numpy as np

log = logging.getLogger("obs")

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STORE = os.path.join(HERE, "arhiva_orara.json")
PROV = "_ploaie"                   # cheia din arhivă sub care stă proveniența ploii (prov_scoate, prov_pune)
PROV_H = 48                        # EUMETNET păstrează 24 h: o oră mai veche nu mai poate fi nici dedusă din nou, nici contrazisă
FORMAT = "obs1"
DAYS = 10
ODP = "https://opendata.geo.meteoromania.ro"
EDR = "https://api.meteogate.eu/eu-eumetnet-surface-observations/collections/observations"
# a doua adresă a aceluiași serviciu (documentația EUMETNET: github.com/EUMETNET/e-soh-documentation/wiki, pagina 3). Ajută
# când cade poarta api.meteogate.eu, NU când se oprește serviciul: pe 24.12.2026 ambele se opreau la 02 UTC, și în Olanda
EDR2 = "https://observations.meteogate.eu/collections/observations"
EDR_LAG_H = 2                     # o variabilă e „în urmă” la o stație dacă ultima ei oră e mai veche de atât (ca în buletin.py)
EDR_BUDGET_S = 300                # limita citirii stațiilor, numărată DUPĂ găsirea listei: apoi nu se mai cere nicio stație (server blocat); prima adresă are cel
                                  # mult jumătate, ca a doua să aibă timp și când prima răspunde foarte greu
EDR_LISTA_S = 20                  # termen TOTAL pentru lista stațiilor, la fiecare adresă: conectarea, citirea întregului răspuns, pauza și reîncercarea.
                                  # 27.12.2026: serviciul oprit ținea conexiunea deschisă, 228 s la fiecare citire, de două ori pe oră. Când merge, lista
                                  # și toate cele 158 de stații vin împreună în 12–18 s (22–23.12.2026)
EDR_REPEDE_S = 5                  # o eroare venită mai repede de atât poate fi trecătoare: lista se mai cere o dată, în timpul rămas
EDR_PAUZA_S = 3                   # pauza dinaintea reîncercării
EDR_LUNG_S = 60                   # încercarea lungă: aceeași listă, la adresele care au depășit EDR_LISTA_S, amândouă deodată. Un serviciu care răspunde
                                  # mereu în 20–60 s se citește astfel, ca înainte; după o reușită termenul rămâne lung la fiecare rulare
EDR_LUNG_H = (1, 2, 3)            # orele până la încercarea lungă următoare, după 1, 2, 3 sau mai multe eșecuri la rând: cu mult sub cele 24 h păstrate de serviciu
EDR_RISC_H = 18                   # o stație necitită, cu arhiva mai veche de atât, se anunță în jurnal: orele ei se apropie de ieșirea din cele 24 h
EDR_DIRECT = 16                   # până la atâtea stații cu lipsuri se cer direct la a doua adresă (obișnuit sunt 3–5 din 160:
                                  # Obârșia Lotrului închisă, Blaj și Zimnicea fără ploaie, verificat pe 21–24.12.2026)
EDR_PROBE = 8                     # peste EDR_DIRECT: întâi atâtea stații, răspândite pe hartă; restul doar dacă a doua are ceva nou

# grila comună a tuturor hărților (ALADIN 2,3 km)
LON0, LAT0, DLON, DLAT, CW, CH = 19.0, 42.5, 0.03, 0.021, 367, 334
GLON, GLAT = np.meshgrid(LON0 + np.arange(CW) * DLON, LAT0 + np.arange(CH) * DLAT)
MISSING = -99.0
STEP = {"tx": 0.1, "tn": 0.1, "p24": 0.1, "wx": 0.5, "gx": 0.5, "t": 0.1, "pr": 0.1, "w": 0.5, "g": 0.5, "u": 0.1, "v": 0.1}
MIN_ST = 15                       # minimum de stații ca să desenăm o hartă interpolată
HOURLY_H = 72                     # câte ore de observații orare se afișează
FIELDS = ["tx", "tn", "p24", "wx", "gx"]
LAPSE = 0.0065


def http(url, tries=5, timeout=90):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                raise
            if k == tries - 1:
                raise
        except Exception:
            if k == tries - 1:
                raise
        time.sleep(3 * (k + 1))


# ---------------- citire GeoTIFF (COG) ANM: float32, tile-uri 256, deflate ----------------
def read_cog(buf):
    le = buf[:2] == b"II"
    e = "<" if le else ">"
    ifd = struct.unpack(e + "I", buf[4:8])[0]
    n = struct.unpack(e + "H", buf[ifd:ifd + 2])[0]
    size = {1: 1, 2: 1, 3: 2, 4: 4, 12: 8, 16: 8}
    tags = {}
    for i in range(n):
        p = ifd + 2 + 12 * i
        tag, typ, cnt = struct.unpack(e + "HHI", buf[p:p + 8])
        sz = size.get(typ, 1) * cnt
        off = p + 8 if sz <= 4 else struct.unpack(e + "I", buf[p + 8:p + 12])[0]
        if typ == 3:
            v = struct.unpack(e + "%dH" % cnt, buf[off:off + 2 * cnt])
        elif typ == 4:
            v = struct.unpack(e + "%dI" % cnt, buf[off:off + 4 * cnt])
        elif typ == 12:
            v = struct.unpack(e + "%dd" % cnt, buf[off:off + 8 * cnt])
        elif typ == 2:
            v = buf[off:off + cnt].rstrip(b"\0").decode("latin-1")
        else:
            v = None
        tags[tag] = v
    w, h = tags[256][0], tags[257][0]
    tw, th = tags[322][0], tags[323][0]
    if tags.get(259, (1,))[0] != 8 or tags.get(339, (1,))[0] != 3 or tags.get(258, (32,))[0] != 32:
        raise RuntimeError("format GeoTIFF neașteptat (compresie %s, tip %s)" % (tags.get(259), tags.get(339)))
    pred = tags.get(317, (1,))[0]
    offs, cnts = tags[324], tags[325]
    ntx = (w + tw - 1) // tw
    out = np.full((((h + th - 1) // th) * th, ntx * tw), np.nan, np.float32)
    for i, (o, c) in enumerate(zip(offs, cnts)):
        raw = zlib.decompress(buf[o:o + c])
        if pred == 3:
            raise RuntimeError("predictor 3 nesuportat")
        a = np.frombuffer(raw, dtype=e + "f4").reshape(th, tw)
        ty, tx = divmod(i, ntx)
        out[ty * th:(ty + 1) * th, tx * tw:(tx + 1) * tw] = a
    out = out[:h, :w]
    nod = tags.get(42113)
    if nod:
        try:
            out[out == float(nod)] = np.nan
        except ValueError:
            pass
    out[out < -9000] = np.nan
    scale = tags[33550]
    tie = tags[33922]
    return out, tie[3], tie[4], scale[0], scale[1]          # tablou, lon stânga, lat sus, pași


def cog_to_grid(url):
    a, lonL, latT, dx, dy = read_cog(http(url, tries=2))
    h, w = a.shape
    # media celulelor de 1 km din jurul fiecărui punct al grilei comune (≈ 3x3)
    fx = (GLON - lonL) / dx - 0.5
    fy = (latT - GLAT) / dy - 0.5
    ix = np.round(fx).astype(int); iy = np.round(fy).astype(int)
    s = np.zeros(GLON.shape); n = np.zeros(GLON.shape)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            x = ix + di; y = iy + dj
            ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
            v = np.full(GLON.shape, np.nan)
            v[ok] = a[y[ok], x[ok]]
            good = np.isfinite(v)
            s[good] += v[good]; n[good] += 1
    out = np.where(n >= 3, s / np.maximum(n, 1), np.nan)
    return out.astype(np.float32)


# ---------------- stații ----------------
def relief():
    for q in (os.path.join(HERE, "relief_aladin.npy"), os.path.join(HERE, "..", "HartiICON", "relief_aladin.npy"),
              os.path.join(HERE, "..", "HartiAladin4", "orog_aladin.npy")):
        if os.path.exists(q):
            a = np.load(q)
            if a.shape == (CH, CW):
                return a.astype(np.float32)
    raise RuntimeError("lipsește relieful comun (relief_aladin.npy)")


def stations():
    j = json.loads(http(ODP + "/data/stations/stations.geojson"))
    st = []
    for f in j["features"]:
        p = f["properties"]
        st.append({"id": f["id"], "name": p.get("name_display") or p.get("name"), "lon": float(p["lon"]),
                   "lat": float(p["lat"]), "z": float(p.get("elevation_m") or 0)})
    return st


def daily_csv(years):
    out = {}
    for y in years:
        try:
            txt = http(ODP + "/data/stations/by_year/%d.csv" % y, timeout=180).decode("utf-8", "replace")
        except Exception as e:
            log.warning("datele zilnice %d nu sunt disponibile (%s)", y, e)
            continue
        lines = txt.splitlines()
        hdr = lines[0].split(",")
        ix = {k: hdr.index(k) for k in ("wsi", "date", "r", "tn", "tx")}
        qi = hdr.index("qc") if "qc" in hdr else None
        for ln in lines[1:]:
            a = ln.split(",")
            if len(a) < len(hdr):
                continue
            d = a[ix["date"]]
            # doar înregistrările validate (qc = 0, ca în exemplele ANM); -999 = lipsă
            if qi is not None and a[qi].strip() not in ("0", ""):
                continue
            rec = {}
            for k in ("r", "tn", "tx"):
                try:
                    v = float(a[ix[k]])
                    rec[k] = None if (not np.isfinite(v) or v <= -99) else v
                except ValueError:
                    rec[k] = None
            if rec["r"] is not None and rec["r"] < 0:
                rec["r"] = None
            out[(a[ix["wsi"]], d)] = rec
    return out


def edr_ids(base=EDR, termen=None):
    """{stație: (lon, lat)} pentru stațiile din România, sau o eroare după cel mult `termen` secunde în total (implicit EDR_LISTA_S).
       http() are limită numai pe fiecare citire din rețea: un server care trimite câte puțin o poate ocoli. De aceea lista se cere într-un fir
       separat, iar aici se așteaptă până la termen; un fir întârziat se abandonează (este „daemon”, deci nu ține programul deschis) și
       răspunsul lui nu se mai folosește"""
    termen = termen or EDR_LISTA_S
    url = base + "/locations?bbox=20.2,43.6,29.9,48.4"; t0 = time.monotonic(); rez = []

    def cere():
        try:
            try:
                b = http(url, tries=1, timeout=termen)
            except Exception as e:
                trecut = time.monotonic() - t0; rest = termen - trecut - EDR_PAUZA_S
                if getattr(e, "code", None) in (400, 404) or trecut > EDR_REPEDE_S or rest <= 0:
                    raise                              # refuz clar sau server care nu răspunde: se trece la adresa următoare
                time.sleep(EDR_PAUZA_S)
                b = http(url, tries=1, timeout=rest)
            rez.append((b, None))
        except Exception as e:
            rez.append((None, e))
    fir = threading.Thread(target=cere, name="lista EUMETNET", daemon=True); fir.start(); fir.join(termen)
    if not rez:
        raise TimeoutError("lista nu a venit întreagă în %g s" % termen)
    b, e = rez[0]
    if e is not None:
        raise e
    j = json.loads(b)
    out = {}
    for f in j["features"]:
        if str(f.get("id", "")).startswith("0-20000-0-15"):
            try:
                out[f["id"]] = tuple(float(x) for x in f["geometry"]["coordinates"][:2])
            except (KeyError, TypeError, ValueError):
                out[f["id"]] = None                    # fără poziție: stația se citește, dar nu ajută la alegerea probei
    return out


STARE_EDR = {"lente": {}, "directe": [], "esecuri": 0, "urmatoarea": ""}


def edr_stare(noua=None):
    """starea încercărilor lungi, păstrată între rulări: {"lente": {adresa: ora ultimei liste venite greu}, "directe": [adresele care dau stații, dar nu lista],
       "esecuri": câte la rând, "urmatoarea": ora}. Un fișier lipsă, stricat sau cu valori fără sens se ia de la zero: încercarea lungă se face acum"""
    p = os.path.join(HERE, "drumuri_date", "eumetnet_stare.json")
    ora = lambda x: isinstance(x, str) and bool(datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ"))
    if noua is None:
        gol = json.loads(json.dumps(STARE_EDR))
        if not os.path.exists(p):
            return gol
        try:
            with open(p, encoding="utf-8") as fh:
                j = json.load(fh)
            n = j["esecuri"]; bun = (isinstance(j, dict) and set(j) == set(STARE_EDR) and isinstance(j["lente"], dict) and isinstance(j["directe"], list) and set(j["lente"]) | set(j["directe"]) <= {EDR, EDR2}
                                     and isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 999 and all(ora(t) for t in j["lente"].values()) and (j["urmatoarea"] == "" or ora(j["urmatoarea"])))
            if bun:
                return j
            raise ValueError("valori nevalide")
        except Exception as e:
            log.warning("EUMETNET: starea încercărilor nu este valabilă (%s: %s); se ia de la zero", type(e).__name__, e)
            return gol
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(noua, fh)
        os.replace(p + ".tmp", p)
    except OSError as e:
        log.warning("EUMETNET: starea încercărilor nu poate fi scrisă (%s)", e)


def edr_vii(base, cun, now):
    """True dacă măcar una din EDR_PROBE stații cunoscute, altele la fiecare oră, răspunde la adresa dată"""
    k = int(now.timestamp() // 3600) * EDR_PROBE % len(cun); P = (cun[k:] + cun[:k])[:EDR_PROBE]
    return bool(edr_read(P, base, time.time() + EDR_LUNG_S)[0])


def edr_liste(now, cunoscute=()):
    """({stație: poziție}, adresa de la care se citesc stațiile). Fără nicio listă, dar cu stații care răspund, întoarce stațiile cunoscute, fără poziție. Întâi termenul scurt, la prima adresă, apoi la a doua. Adresele care l-au depășit
       primesc rar o încercare lungă, chiar dacă a doua a răspuns: poate avea mai puține stații"""
    S = edr_stare(); S0 = json.dumps(S, sort_keys=True); ora = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ"); poz, base, grele = {}, None, []

    def lista(b, termen):
        """(lista sau None, eroarea, secundele)"""
        t0 = time.monotonic()
        try:
            return (edr_ids(b) if termen is None else edr_ids(b, termen)), None, time.monotonic() - t0
        except Exception as e:
            return None, e, time.monotonic() - t0
    esec = lambda b, e: log.warning("lista stațiilor nu poate fi citită de la %s (%s)", b.split("/")[2], e)
    for b in (EDR, EDR2):
        lenta = b in S["lente"]; x, e, dt = lista(b, EDR_LUNG_S if lenta else None)
        if x:
            poz, base = x, b
            if lenta:                                      # din nou rapidă: termenul scurt; altfel rămâne cel lung
                if dt < .75 * EDR_LISTA_S:
                    del S["lente"][b]
                else:
                    S["lente"][b] = ora(now)
            break
        esec(b, e if e is not None else "nicio stație")
        if lenta:                                          # nici termenul lung nu mai ajunge: tocmai a fost încercarea lungă
            del S["lente"][b]; S["esecuri"] = min(S["esecuri"] + 1, 999); S["urmatoarea"] = ora(now + timedelta(hours=EDR_LUNG_H[min(S["esecuri"], len(EDR_LUNG_H)) - 1]))
        elif e is not None and dt > EDR_REPEDE_S and getattr(e, "code", None) not in (400, 404):
            grele.append(b)
    if S["urmatoarea"] > ora(now + timedelta(hours=EDR_LUNG_H[-1])):          # oră greșită în fișier: nu poate amâna la nesfârșit
        S["urmatoarea"] = ""
    cun = sorted(cunoscute); directa_ = [b for b in S["directe"] if b in grele]
    if poz:
        S["directe"] = [b for b in S["directe"] if b in grele]
    if not poz and directa_ and cun:                       # se știe că stațiile merg, chiar dacă lista nu
        if edr_vii(directa_[0], cun, now):
            poz, base = dict.fromkeys(cun), directa_[0]
        else:
            S["directe"].remove(directa_[0])
    if grele and ora(now) >= S["urmatoarea"]:
        with ThreadPoolExecutor(max_workers=2 * len(grele)) as ex:
            V = [ex.submit(edr_vii, b, cun, now) for b in grele] if cun and not poz else []
            R = list(ex.map(lambda b: lista(b, EDR_LUNG_S), grele)); vii = [b for b, f in zip(grele, V) if f.result()]
        bune = [(b, x) for b, (x, e, dt) in zip(grele, R) if x]
        for b, (x, e, dt) in zip(grele, R):
            if x:
                S["lente"][b] = ora(now); log.info("EUMETNET: lista de la %s a venit în %.0f s, la încercarea lungă", b.split("/")[2], dt)
            else:
                esec(b, "încercarea lungă: %s" % e)
        if bune:
            for b, x in bune:
                poz = {**x, **{w: q for w, q in poz.items() if q is not None or w not in x}}
            S["directe"] = [b for b in S["directe"] if b not in dict(bune)]
            base = EDR if EDR in (base, bune[0][0]) else EDR2; S["esecuri"] = 0; S["urmatoarea"] = ""
        else:
            if vii:                                        # lista nu vine nici în termenul lung, dar stațiile răspund: se citesc cele cunoscute
                poz, base = dict.fromkeys(cun), vii[0]; S["directe"] = [vii[0]]; log.warning("EUMETNET: nicio listă, dar stațiile răspund la %s; se citesc cele %d cunoscute", base.split("/")[2], len(cun))
            S["esecuri"] = min(S["esecuri"] + 1, 999); S["urmatoarea"] = ora(now + timedelta(hours=EDR_LUNG_H[min(S["esecuri"], len(EDR_LUNG_H)) - 1]))
            log.warning("EUMETNET: următoarea încercare lungă după %s UTC", S["urmatoarea"][:16])
    elif poz and not grele:
        S["esecuri"] = 0; S["urmatoarea"] = ""
    if json.dumps(S, sort_keys=True) != S0:
        edr_stare(S)
    return poz, base


def edr_station(wsi, base=EDR):
    """(stația, rândurile, None) sau (stația, None, motivul). Un răspuns gol sau de neînțeles înseamnă stație necitită și nu
       le oprește pe celelalte"""
    try:
        rows = edr_parse(json.loads(http(base + "/locations/" + wsi, tries=2, timeout=30)))
    except Exception as e:
        return wsi, None, "%s: %s" % (type(e).__name__, e)
    return (wsi, rows, None) if rows else (wsi, None, "răspuns gol")


def _nr(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and np.isfinite(v)


INVALID = "invalid"                # ploaia orei a venit, dar se contrazice: altceva decât lipsa ei (None). Nu ajunge în arhivă: vezi curat()
TREI_ORE = "3h"                    # (TREI_ORE, mm) în locul ploii orei: s-a primit numai cantitatea pe 3 ore; se rezolvă în deduce_3h
EPS_MM = 1e-6                      # numai eroarea de reprezentare (0,3 − 0,1 − 0,2 = −5·10⁻¹⁷), nu o toleranță de măsurare


def ploaie_bruta(v):
    """cantitatea din EUMETNET (BUFR, 0 13 011) sau INVALID. −0,1 este codul OMM pentru urme de precipitații, deci o cantitate sub 0,1 mm: se
       ține 0. Orice altă valoare negativă nu are sens: ora e invalidă, nu „fără ploaie”."""
    if v >= 0:
        return v
    return 0.0 if abs(v + 0.1) < 0.005 else INVALID


def edr_parse(j):
    """răspunsul CoverageJSON al unei stații → {ora: rând de 9 coloane}"""
    # răspunsul are mai multe „coverages” (fiecare cu propria axă de timp: parametrii orari, cei la 10 minute,
    # precipitațiile pe 1/3/6/12/24 h) — se citesc toate, nu doar prima
    ser = {}
    for cov in (j.get("coverages") or [j]):
        tv = cov.get("domain", {}).get("axes", {}).get("t", {}).get("values", [])
        for k, r in cov.get("ranges", {}).items():
            vv = r.get("values", [])
            d = ser.setdefault(k, {})
            for i, t in enumerate(tv):
                if i < len(vv) and _nr(vv[i]) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d", t[:13]):
                    d[t[:13]] = vv[i]
    times = sorted({t for d in ser.values() for t in d})

    def vals(prefix, t):
        return [d[t] for k, d in ser.items() if k.startswith(prefix) and t in d]

    def vals_sum(period, t):
        # precipitațiile vin cu înălțimea pluviometrului în cheie (ANM: 1,4 m), deci nu se caută o înălțime anume
        return [d[t] for k, d in ser.items() if k.startswith("precipitation_amount:") and k.endswith(":sum:" + period) and t in d]
    rows = {}
    p3 = {}
    for t in times:
        ws = vals("wind_speed:10.0", t)
        # rafala orei = rafala maximă pe ultima oră (PT1H); dacă lipsește, cea pe ultimele 10 minute (PT10M).
        # La orele sinoptice ANM raportează și maximele pe 3 / 6 ore (PT3H, PT6H): ele NU sunt rafala orei
        # (ar umfla valoarea orară), dar intră în rafala maximă a zilei (coloana 6)
        g1 = vals("wind_speed_of_gust:10.0:point:PT1H", t)
        gs = g1 or vals("wind_speed_of_gust:10.0:point:PT10M", t)
        gp = [v for per in ("PT10M", "PT1H", "PT3H", "PT6H") for v in vals("wind_speed_of_gust:10.0:point:" + per, t)]
        g3 = vals("wind_speed_of_gust:10.0:point:PT3H", t)
        g6 = vals("wind_speed_of_gust:10.0:point:PT6H", t)
        ta = vals("air_temperature:", t)
        td = vals("dew_point_temperature:", t)
        wd = vals("wind_from_direction:10.0", t)
        pr = vals_sum("PT1H", t)
        q3 = vals_sum("PT3H", t)
        if q3:
            p3[t] = ploaie_bruta(q3[0])
        if ws or gs or gp or ta or pr or q3:
            rows[t] = [max(ws) if ws else None, max(gs) if gs else None, ta[0] if ta else None,
                       wd[0] if wd else None, ploaie_bruta(pr[0]) if pr else None, td[0] if td else None,
                       max(gp) if gp else None, max(g3) if g3 else None, max(g6) if g6 else None]
    # la orele sinoptice (00, 03, … UTC) stațiile ANM raportează cantitatea pe 3 ore în locul celei orare. Ora se deduce abia în
    # deduce_3h, după ce răspunsul s-a unit cu a doua adresă și cu arhiva: orele dinainte pot lipsi din răspunsul de acum
    for k3, v3 in p3.items():
        if k3 in rows and rows[k3][4] is None:
            rows[k3][4] = (TREI_ORE, v3)
    return rows


def reparare():
    """copia din 22.12.2026, 17:20 UTC, a valorilor publicate (după preluarea greșită a unui set vechi de produse)"""
    p = os.path.join(HERE, "reparare_20261222.json.gz")
    try:
        import gzip
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("copia din 22.12.2026 nu poate fi citită (%s)", e)
        return {}


EDR_VAR = {"temperatură": 2, "vânt": 0, "precipitații": 4}     # rafala nu: multe stații ANM nu o dau în fiecare oră


def edr_ultima(rows, arh=None, prov=None):
    """ultima oră primită de o stație, pe fiecare variabilă („” = niciuna). O ploaie venită numai pe 3 ore contează doar dacă ora se poate
       afla din ea, cu orele dinainte din răspuns sau din arhiva stației (arh, prov)"""
    rows = rows or {}; p3 = [t for t, r in rows.items() if isinstance(r[4], tuple)]
    if p3:                                             # aceeași regulă ca la scrierea în arhivă, pe o copie
        c = {t: list((arh or {})[t]) for t in {ora_minus(k, h) for k in p3 for h in (0, 1, 2)} if t in (arh or {})}
        ploaie_uneste(c, rows, dict(prov or {})); rows = {t: r[:4] + [c[t][4]] + r[5:] if t in p3 else r for t, r in rows.items()}
    return {v: max((t for t, r in rows.items() if r[c] not in (None, INVALID)), default="") for v, c in EDR_VAR.items()}


def edr_acoperire(got, ids, lim, ultima=lambda rows, w: edr_ultima(rows)):
    """procentul stațiilor din listă care au o valoare de la ora lim încoace, pe fiecare variabilă"""
    u = [ultima(got.get(w), w) for w in ids]
    return {v: round(100.0 * sum(x[v] >= lim for x in u) / len(u)) if u else 0 for v in EDR_VAR}


def edr_proba(cand, poz, start, n=EDR_PROBE):
    """n stații cât mai răspândite pe hartă: prima se schimbă de la o oră la alta (start), următoarele sunt mereu cele mai
       depărtate de cele alese (farthest-point sampling, Gonzalez 1985)"""
    cu = sorted(w for w in cand if poz.get(w)); fara = sorted(w for w in cand if not poz.get(w))
    out = []
    if cu:
        xy = np.array([(poz[w][0] * math.cos(math.radians(46)), poz[w][1]) for w in cu])
        k = start % len(cu); d = np.full(len(cu), np.inf)
        while len(out) < min(n, len(cu)):
            out.append(cu[k]); d = np.minimum(d, np.hypot(*(xy - xy[k]).T)); d[k] = -1.0; k = int(np.argmax(d))
    return out + fara[:n - len(out)]


def edr_read(ids, base, limita):
    """({stație: rânduri}, [stații necitite]) de la o adresă; după momentul `limita` stațiile rămase nu se mai cer"""
    got, bad = {}, []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for wsi, rows, err in ex.map(lambda w: edr_station(w, base) if time.time() < limita else (w, None, "timp epuizat"), ids):
            if rows is None:
                bad.append(wsi)
            else:
                got[wsi] = rows
    return got, bad


def directa(x):
    """True dacă x este o cantitate orară primită ca atare, nu lipsă, invalidă sau „pe 3 ore”"""
    return x is not None and x != INVALID and not isinstance(x, tuple)


def fara_3h(rows):
    """(rândurile fără marcajul „pe 3 ore”, {ora: mm pe 3 ore})"""
    c = {t: r[4][1] for t, r in rows.items() if isinstance(r[4], tuple)}
    return {t: r[:4] + [None] + r[5:] if t in c else r for t, r in rows.items()}, c


def ora_minus(t, h):
    return (datetime.strptime(t, "%Y-%m-%dT%H") - timedelta(hours=h)).strftime("%Y-%m-%dT%H")


def deduce_3h(rows, cereri, prov=None):
    """Ploaia orelor sinoptice = cantitatea pe 3 ore − cele două ore dinainte. rows: rândurile stației din arhivă, deja unite cu răspunsul;
       cereri: {ora: mm pe 3 ore sau INVALID}; prov: {ora: ("m",) = măsurată direct, ("d", mm pe 3 ore) = dedusă}; o oră absentă are
       proveniență necunoscută. Orele deduse se judecă din nou la fiecare citire, cu orele dinainte de acum: valoarea se schimbă sau devine
       lipsă. O măsurătoare directă, inclusiv 0, rămâne. La proveniență necunoscută rămâne o cantitate pozitivă, iar un 0 se poate corecta
       (regula veche scria 0 în locul unei neconcordanțe). Întoarce câte ore s-au contrazis."""
    prov = {} if prov is None else prov; n = 0
    for k3, v3 in sorted({**{t: q[1] for t, q in prov.items() if q[0] == "d" and t in rows}, **cereri}.items()):
        z = [(rows.get(ora_minus(k3, h)) or [None] * 5)[4] for h in (1, 2)]; x = rows[k3][4]; fel = prov.get(k3, ("?",))[0]
        nou, rau = None, False
        if v3 == INVALID:
            rau = True
        elif v3 == 0.0:                                # 0 pe 3 h: și ora e 0, dacă nicio oră dinainte nu a avut ploaie
            rau = any(z); nou = None if rau else 0.0
        elif None not in z:
            d = v3 - sum(z)                            # se judecă înainte de rotunjire: 0,50 − 0,30 − 0,24 nu este zero
            rau = d < -EPS_MM; nou = None if rau else round(max(d, 0.0), 1)
        if fel == "m" or fel == "?" and x:
            n += bool(rau or v3 == 0.0 and x); continue
        n += rau
        if fel == "?" and x == 0.0 and nou is None and not rau:
            continue                                   # nu se poate deduce; rămâne ce era în arhivă
        rows[k3][4] = nou; prov[k3] = ("d", v3)
    return n


def ploaie_uneste(cur, rows, prov):
    """pune răspunsul unei stații (rows) în arhiva ei (cur) și ține la zi proveniența ploii (prov). Întoarce câte ore s-au contrazis"""
    n = 0; brut = rows; rows, trei = fara_3h(rows)
    for t, r in rows.items():
        v = (cur.get(t) or [None] * 5)[4]; x = merge_row(cur.get(t), r); n += INVALID in x; cur[t] = curat(x)
        if directa(brut[t][4]):
            prov[t] = ("m",)
        elif r[4] == INVALID and t in prov:
            if prov[t][0] == "m":
                cur[t][4] = v                          # o măsurătoare bună, primită înainte, nu se șterge
            else:
                cur[t][4] = None; del prov[t]
    return n + deduce_3h(cur, trei, prov)              # după ce toate rândurile sunt în arhivă


def semn(store):
    return hashlib.sha256(json.dumps(store, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prov_scoate(store):
    """scoate din arhiva abia citită proveniența ploii: {stație: {ora: ("m",) sau ("d", mm pe 3 ore)}}. Ea stă chiar în fișierul arhivei, deci
       valoarea și proveniența se salvează împreună sau deloc. E valabilă numai dacă de atunci arhiva nu a fost scrisă de alt cod (semnul ei
       se potrivește); altfel, sau la o arhivă veche, proveniența e necunoscută"""
    prov, x = {}, store.pop(PROV, None)
    if x is None:
        return prov
    try:
        P = [(t, r[9]) for t, r in x.items()]
        if {p["semn"] for _, p in P} != {semn(store)}:
            log.info("arhiva a fost scrisă de alt cod: proveniența ploii se ia ca necunoscută"); return {}
        for t, p in P:
            for w, q in p["st"].items():
                prov.setdefault(w, {})[t] = {"m": lambda: ("m",), "d": lambda: ("d", q[1])}[q[0]]()
    except Exception as e:
        log.warning("proveniența ploii nu poate fi citită (%s: %s); se ia ca necunoscută", type(e).__name__, e); return {}
    return prov


def prov_pune(store, prov, now):
    """adaugă proveniența ca o stație fără măsurători: rânduri de 10 coloane, primele 9 goale, ca un rând de buletin din care lipsește tot.
       Așa o sar toți cititorii arhivei, inclusiv codul de dinainte"""
    lim = (now - timedelta(hours=PROV_H)).strftime("%Y-%m-%dT%H"); s = semn(store); x = {}
    for w, ore in prov.items():
        for t, q in ore.items():
            if t >= lim and t in store.get(w, {}):
                x.setdefault(t, [None] * 9 + [{"semn": s, "st": {}}])[9]["st"][w] = list(q)
    if x:
        store[PROV] = x


def merge_row(old, new):
    """rândul nou completează arhiva, nu o șterge: o valoare deja primită rămâne dacă răspunsul nou nu o mai are. Rândul
       din buletinul ANM (10 coloane, incomplet) se înlocuiește întreg, ca până acum.
       INVALID (ploaia orei se contrazice) scoate din arhivă numai un 0: atât scria regula veche în locul unei neconcordanțe. O cantitate
       pozitivă deja primită rămâne."""
    if not old or len(old) > 9:
        return list(new)
    n = max(len(old), len(new))
    a, b = list(old) + [None] * (n - len(old)), list(new) + [None] * (n - len(new))
    r = [y if y not in (None, INVALID) else INVALID if y == INVALID and x in (None, 0.0) else x for x, y in zip(a, b)]
    if isinstance(r[4], tuple) and directa(a[4]):      # între două răspunsuri: măsurătoarea orei are întâietate față de cea pe 3 ore
        r[4] = a[4]
    if r[4] == (TREI_ORE, INVALID) and isinstance(a[4], tuple):
        r[4] = a[4]                                    # cantitatea pe 3 ore bună de la cealaltă adresă
    return r


def curat(r):
    """rândul de scris în arhivă: ce e invalid devine lipsă"""
    return [None if x == INVALID else x for x in r]


def edr_all(cunoscute=(), now=None, arhiva=None, prov=None):
    """observațiile EUMETNET, judecate pe stație și pe variabilă: adresa principală pentru toate stațiile, apoi a doua doar
       pentru cele necitite și pentru cele rămase în urmă la temperatură, vânt sau precipitații, chiar dacă restul sunt la zi.
       cunoscute: stațiile din arhivă, ca o listă incompletă de la server să nu ascundă stații. arhiva, prov: ce se știe deja, ca să se
       vadă dacă o ploaie venită numai pe 3 ore ajunge pentru ora ei sau trebuie cerută la a doua adresă.
       Întoarce ({stație: rânduri}, câte stații se așteaptă)"""
    now = now or datetime.now(timezone.utc)
    lim = (now - timedelta(hours=EDR_LAG_H)).strftime("%Y-%m-%dT%H")
    poz, base = edr_liste(now, cunoscute)
    limita = time.time() + EDR_BUDGET_S                 # după liste: o listă lentă nu mai ia din timpul stațiilor
    if not poz:
        log.warning("EUMETNET: ambele adrese sunt oprite; arhiva rămâne neschimbată")
        return {}, 0
    ids = sorted(set(poz) | set(cunoscute))
    # Serviciul ține 24 h, iar o stație citită o dată le aduce pe toate. De aceea, când timpul nu ajunge, se cer întâi stațiile cu arhiva cea mai veche:
    # cele rămase necitite acum sunt primele la rularea următoare
    veche = {w: max((t for t, x in ((arhiva or {}).get(w) or {}).items() if len(x) > 4 and x[4] is not None and not (len(x) > 9 and x[9])), default="") for w in ids}

    def citeste(L, b, pana):
        """citește în ordinea vechimii, întoarce în ordinea cerută (arhiva rămâne identică la aceleași date)"""
        g = edr_read(sorted(L, key=lambda w: (veche.get(w, ""), w)), b, pana)[0]
        return {w: g[w] for w in L if w in g}
    got = citeste(ids, EDR, limita - EDR_BUDGET_S / 2) if base == EDR else {}
    ultima = lambda rows, w: edr_ultima(rows, (arhiva or {}).get(w), (prov or {}).get(w))
    a1 = edr_acoperire(got, ids, lim, ultima)
    urma = lambda w: [v for v, t in ultima(got.get(w), w).items() if t < lim]
    grupe = (("necitite", [w for w in ids if w not in got]), ("în urmă", [w for w in ids if w in got and urma(w)]))
    n2 = 0

    def adauga(g2):
        """pune în got ce aduce a doua adresă; întoarce câte stații au primit o oră mai nouă la o variabilă rămasă în urmă"""
        nou = 0
        for w, rows in g2.items():
            u0, lip, cur = ultima(got.get(w), w), urma(w), got.setdefault(w, {})
            for t, r in rows.items():
                cur[t] = merge_row(r, cur[t]) if t in cur else r        # adresa principală are întâietate
            u1 = ultima(cur, w)
            nou += any(u1[v] > u0[v] for v in lip)
        return nou
    for nume, L in grupe:
        if not L:
            continue
        pr = L if len(L) <= EDR_DIRECT else edr_proba(L, poz, int(now.timestamp() // 3600))
        g2 = citeste(pr, EDR2, limita); n2 += len(g2); nou = adauga(g2)
        if len(pr) < len(L):
            if nou:
                g2 = citeste([w for w in L if w not in pr], EDR2, limita); n2 += len(g2); nou += adauga(g2)
            else:
                log.warning("EUMETNET: %d stații %s, iar proba de %d stații nu a găsit nimic mai nou la a doua adresă", len(L), nume, len(pr))
        log.info("EUMETNET, a doua adresă: %d stații %s, %d cu date mai noi", len(L), nume, nou)
    a2 = edr_acoperire(got, ids, lim, ultima)
    log.info("EUMETNET: stații la zi (de la %s UTC): %s; %d citiri de la a doua adresă", lim,
             ", ".join("%s %d%%%s" % (v, a2[v], " (înainte de completare %d%%)" % a1[v] if a1[v] != a2[v] else "") for v in EDR_VAR), n2)
    risc = (now - timedelta(hours=EDR_RISC_H)).strftime("%Y-%m-%dT%H"); R = [w for w in ids if w not in got and "" < veche[w] < risc]
    if R:
        log.warning("EUMETNET: %d stații necitite au ploaia mai veche de %d h; serviciul păstrează 24 h: %s", len(R), EDR_RISC_H, ", ".join(x[-5:] for x in R[:12]))
    return got, len(ids)


def update_store():
    try:
        store = json.load(open(STORE, encoding="utf-8"))
    except Exception:
        store = {}
    prov = prov_scoate(store)
    # arhiva veche (6 coloane): rafala orei putea fi maxima pe 3 / 6 ore la orele sinoptice — se mută în coloana
    # „maxima perioadei” (folosită doar la rafala maximă a zilei), iar rafala orei rămâne necunoscută la acele ore
    nmig = 0
    for rows_ in store.values():
        for t_, r_ in rows_.items():
            if len(r_) == 6:
                r_.append(r_[1])
                if int(t_[11:13]) % 3 == 0 and r_[1] is not None:
                    r_[1] = None; nmig += 1
    if nmig:
        log.info("arhiva: %d rafale orare de la orele sinoptice (posibil maxime pe 3/6 ore) mutate la rafala maximă a zilei", nmig)
    # completare din arhiva orară a laptopului (05.12.2026): după repornirea stării în cloud lipseau orele
    # 29.11–05.12; EUMETNET păstrează doar ultimele 24 h, deci se adaugă doar orele care lipsesc, fără a le
    # înlocui pe cele existente
    seed = os.path.join(HERE, "arhiva_orara_completare.js")
    if os.path.exists(seed):
        try:
            nadd = 0
            for wsi, rows_ in json.load(open(seed, encoding="utf-8")).items():
                cur = store.setdefault(wsi, {})
                for t_, r_ in rows_.items():
                    if t_ not in cur:
                        cur[t_] = r_; nadd += 1
            if nadd:
                log.info("arhiva: %d ore-stație adăugate din completarea de pe laptop", nadd)
        except Exception as e:
            log.warning("completarea arhivei orare nu poate fi citită (%s)", e)
    copie = reparare()                               # 22.12.2026: orele pierdute 19–22.12, din copia publicată
    nadd = 0
    for wsi, rows_ in copie.get("ore", {}).items():
        cur = store.setdefault(wsi, {})
        for t_, r_ in rows_.items():
            if t_ not in cur:
                cur[t_] = r_; nadd += 1
    if nadd:
        log.info("arhiva: %d ore-stație refăcute din copia publicată la 22.12.2026", nadd)
    got, n_ids = edr_all([w for w, r in store.items() if r and w.startswith("0-20000-0-15")], None, store, prov)
    ninv = 0
    for wsi, rows in got.items():
        ninv += ploaie_uneste(store.setdefault(wsi, {}), rows, prov.setdefault(wsi, {}))
    if ninv:
        log.warning("EUMETNET: ploaia a %d ore-stație se contrazice; rămâne lipsă, nu 0", ninv)
    try:                                              # EUMETNET oprit: ultima oră din buletinul ANM (buletin.py)
        import buletin
        s_ = open(os.path.join(DATA, "stations.js"), encoding="utf-8").read()
        buletin.complete(store, json.loads(s_.split("=", 1)[1].rstrip().rstrip(";\n"))["st"],
                         arhiva=os.path.join(HERE, "drumuri_date", "evaluare", "buletin_ore.json"))
    except Exception as e:
        log.warning("buletinul ANM nu a putut fi folosit (%s)", e)
    lim = (datetime.now(timezone.utc) - timedelta(days=DAYS + 2)).strftime("%Y-%m-%dT%H")
    for wsi in list(store):
        store[wsi] = {t: v for t, v in store[wsi].items() if t >= lim}
    prov_pune(store, prov, datetime.now(timezone.utc))
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:       # închis înainte de redenumire: o eroare la golirea bufferului oprește înlocuirea arhivei
        json.dump(store, fh, separators=(",", ":"))
    os.replace(tmp, STORE)
    log.info("observații orare: %d stații citite din %d", len(got), n_ids)
    return store


# ziua calendaristică pentru extreme (OMM): 00–24 în ora standard a României (UTC+2, fără ora de vară),
# adică 22 UTC din ziua D−1 până la 22 UTC din ziua D; valorile orare de la 23 UTC (D−1) … 22 UTC (D) = 24 de ore
def gust_ok(g, w):
    """controlul de plauzibilitate al rafalei (m/s): peste 150 km/h rafala trebuie să fie în acord cu vântul mediu
       (cel mult 2,5 × vântul mediu + 30 km/h); orice rafală peste 270 km/h e eronată. Pe 06.12.2026 Călimani a raportat
       227 km/h la un vânt mediu de 58 km/h, cu 54–65 km/h în orele vecine."""
    if g is None or not np.isfinite(g):
        return False
    if g > 75.0:
        return False
    if g > 41.7 and (w is None or not np.isfinite(w) or g > 2.5 * w + 8.33):
        return False
    return True


CAL_OFFSET_H = 2
CAL_MIN_H = 21               # ore cu temperatură cerute pentru Tmax/Tmin ale zilei (cel mult 3 lipsă)


def cal_t0(d):
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc) - timedelta(hours=CAL_OFFSET_H)


def temp_daily(store, d, utc=False):
    """temperatura maximă și minimă a zilei d din valorile orare la stații, doar pentru stațiile cu cel puțin
       CAL_MIN_H ore; utc=True: ziua ANM 00–24 UTC (valorile orare 01 … 24 UTC), altfel ziua 00–24 UTC+2.
       Valorile sunt instantanee la ora fixă, deci extremele reale pot fi puțin mai mari / mai mici (13.12.2026:
       maxima ANM a ieșit în medie cu 0,3 °C, cel mult 1,8 °C, peste maxima valorilor orare) — de aceea se afișează
       extremele oficiale ANM imediat ce sunt publicate, iar acestea sunt doar provizorii până atunci"""
    t0 = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) if utc else cal_t0(d)
    keys = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(1, 25)]
    res = {}
    for wsi, rows in store.items():
        ts = [rows[k][2] for k in keys if k in rows and rows[k][2] is not None]
        if len(ts) >= CAL_MIN_H:
            res[wsi] = (max(ts), min(ts), len(ts))
    return res


def wind_daily(store, d, closed=True):
    """vânt maxim și rafală maximă (km/h) pe ziua calendaristică d (00–24, UTC+2); și numărul de ore acoperite.
       Rafala: ANM nu raportează rafala în fiecare oră (12.12.2026: lipsă în 46 % din orele cu vânt, chiar la 15 m/s),
       dar la orele sinoptice dă maximele pe 3 și 6 ore. O oră e „acoperită” dacă are rafala orei sau intră în
       fereastra unei maxime pe 3 / 6 ore; o maximă pe 3 / 6 ore intră în ziua d doar dacă toată fereastra ei e în zi
       (altfel ar putea aduce rafala din ziua anterioară)."""
    t0 = cal_t0(d)
    keys = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(1, 25)]
    res = {}
    for wsi, rows in store.items():
        ws = [rows[k][0] for k in keys if k in rows and rows[k][0] is not None]
        gs, cov = [], set()
        for i, k in enumerate(keys):
            r = rows.get(k)
            if not r:
                continue
            w0 = r[0]
            cand = [(r[1], 1)]
            if len(r) > 8:
                cand += [(r[7], 3), (r[8], 6)]
            elif len(r) > 6:
                cand += [(r[6], 1)]                 # arhiva veche: perioada maximei nu e cunoscută
            for v, per in cand:
                if v is None or not gust_ok(v, w0) or i + 1 - per < 0:
                    continue
                gs.append(v)
                cov.update(range(i + 1 - per, i + 1))
        nh = sum(1 for k in keys if k in rows)
        # ca la temperatură: pe o zi încheiată, maximul se dă doar cu cel mult 3 ore lipsă (altfel ar fi subestimat);
        # ziua în curs se arată provizoriu, marcată „parțial”
        if closed:
            if len(ws) < CAL_MIN_H:
                ws = []
            if len(cov) < CAL_MIN_H:
                gs = []
        if ws or gs:
            res[wsi] = (max(ws) * 3.6 if ws else None, max(max(gs), max(ws) if ws else 0) * 3.6 if gs else None, nh)
    # 18–21.12.2026: maximele zilei publicate înainte de pierderea orelor (orele refăcute nu au maximele pe 3 / 6 ore)
    salvat = reparare().get("zile", {}).get(d.isoformat()) if "2026-12-18" <= d.isoformat() <= "2026-12-21" else None
    if salvat:
        for wsi in set(salvat["wx"]) | set(salvat["gx"]):
            res[wsi] = (salvat["wx"].get(wsi), salvat["gx"].get(wsi), res.get(wsi, (None, None, 24))[2])
    return res



# ---------------- radar ANM (compozit la 10 minute, ultimele 48 h) ----------------
RADAR = ODP + "/data/radar/composite.zarr/"
RCACHE = os.path.join(HERE, "radar_ore2")         # cumulate orare ale compozitului ANM pe grila comună (mm)
_RM = 6378137.0


def zstd_dec(b):
    try:
        from compression import zstd             # Python 3.14+
        return zstd.decompress(b)
    except ImportError:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(b, max_output_size=50_000_000)


def _radar_index(meta):
    a = meta.get("attributes", {})
    tr = a.get("spatial:transform", [1600, 0, 1780800, 0, -1600, 6505600])
    ny, nx = a.get("spatial:shape", [1028, 1209])
    X = _RM * np.radians(GLON)
    Y = _RM * np.log(np.tan(np.pi / 4 + np.radians(GLAT) / 2))
    col = np.floor((X - tr[2]) / tr[0]).astype(int)
    row = np.floor((Y - tr[5]) / tr[4]).astype(int)
    ok = (col >= 0) & (row >= 0) & (col < nx) & (row < ny)
    return row, col, ok, ny, nx


def radar_update():
    """cumulează radarul pe ore (ora se încheie la HH:00) și le salvează în radar_ore/"""
    os.makedirs(RCACHE, exist_ok=True)
    meta = json.loads(http(RADAR + "zarr.json"))
    am = json.loads(http(RADAR + "dbr/zarr.json"))
    att = am.get("attributes", {})
    sf, ao = float(att.get("scale_factor", 0.2)), float(att.get("add_offset", -20.2))
    times = np.frombuffer(zstd_dec(http(RADAR + "time/c/0")), dtype="<i8")
    n = int(am["shape"][0])
    times = times[:n]
    row, col, ok, ny, nx = _radar_index(meta)
    have = {f[:10] for f in os.listdir(RCACHE) if f.endswith(".npy")} | processed_hours()
    if not os.path.exists(os.path.join(RCACHE, "frecventa.npz")):
        fs = sorted(f for f in os.listdir(RCACHE) if f.endswith(".npy"))[-48:]
        for f_ in fs:
            clutter_freq_update(np.load(os.path.join(RCACHE, f_)).astype(np.float32))
        mark_processed([f_[:10] for f_ in fs])
    hours = {}
    for i, t in enumerate(times):
        if t <= 0:
            continue
        H = int(-(-int(t) // 3600) * 3600)                       # ora (UTC) la care se încheie intervalul
        hours.setdefault(H, []).append(i)
    now = time.time()
    done = 0
    for H in sorted(hours):
        key = datetime.fromtimestamp(H, timezone.utc).strftime("%Y%m%d%H")
        idx = hours[H]
        if key in have or H > now or len(idx) < 5:
            continue
        acc = np.zeros(GLON.shape); cnt = np.zeros(GLON.shape)
        for i in idx:
            try:
                raw = np.frombuffer(zstd_dec(http(RADAR + "dbr/c/%d/0/0" % i, tries=3)), dtype=np.uint8).reshape(ny, nx)
            except Exception as e:
                log.warning("radar: cadrul %d nu poate fi citit (%s)", i, e)
                continue
            v = np.full(GLON.shape, 255, np.uint8)
            v[ok] = raw[row[ok], col[ok]]
            R = np.where(v == 0, 0.0, 10 ** ((v.astype(float) * sf + ao) / 10.0))
            R = np.minimum(R, 103.8)          # plafonul de grindină NEXRAD (53 dBZ în Z = 300 R^1.4, Fulton et al. 1998)
            good = v != 255
            acc[good] += R[good]; cnt[good] += 1
        if cnt.max() < 5:
            continue
        mm = np.where(cnt >= 5, acc / np.maximum(cnt, 1), np.nan)        # medie mm/h (≥ 5 din 6 cadre) = mm în acea oră
        mm[mm < 0.05] = 0.0
        np.save(os.path.join(RCACHE, key + ".npy"), mm.astype(np.float16))
        clutter_freq_update(mm)
        mark_processed([key])
        done += 1
    lim = (datetime.now(timezone.utc) - timedelta(days=DAYS + 2)).strftime("%Y%m%d%H")
    for f in os.listdir(RCACHE):
        if f.endswith(".npy") and f[:10] < lim:
            os.remove(os.path.join(RCACHE, f))
    log.info("radar: %d ore noi cumulate (%d cadre în arhiva ANM)", done, len(times))


_CLUTTER = None


def processed_hours():
    try:
        return set(json.load(open(os.path.join(RCACHE, "procesate.json"), encoding="utf-8")))
    except Exception:
        return set()


def mark_processed(keys):
    lim = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y%m%d%H")
    s = {k for k in processed_hours() | set(keys) if k >= lim}
    json.dump(sorted(s), open(os.path.join(RCACHE, "procesate.json"), "w", encoding="utf-8"))


def clutter_freq_update(mm):
    """frecvența orelor cu „ploaie” în fiecare punct (medie glisantă pe ~2 zile), păstrată separat de datele radar,
       ca să rămână disponibilă după ștergerea orelor"""
    p = os.path.join(RCACHE, "frecventa.npz")
    wet = (np.nan_to_num(mm) > 0.1).astype(np.float32)
    try:
        with np.load(p) as d:
            f, n = d["f"].astype(np.float32), int(d["n"])
        if f.shape != wet.shape:
            raise ValueError
    except Exception:
        f, n = wet.copy(), 0
    n += 1
    a = max(1.0 / n, 1.0 / 48)
    f = (1 - a) * f + a * wet
    np.savez(p + ".tmp.npz", f=f, n=n)
    os.replace(p + ".tmp.npz", p)


_CLUTTER = None


def clutter_mask():
    """pixeli cu „ploaie” în peste jumătate din ore (ultimele ~2 zile) și mult mai des decât împrejurimile (~30 km)
       = ecouri fixe (sol, mare), nu precipitații"""
    global _CLUTTER
    if _CLUTTER is None:
        _CLUTTER = np.zeros(GLON.shape, bool)
        try:
            with np.load(os.path.join(RCACHE, "frecventa.npz")) as d:
                wet, n = d["f"].astype(np.float32), int(d["n"])
        except Exception:
            wet, n = None, 0
        if wet is None or n < 24:
            fs = sorted(f for f in os.listdir(RCACHE) if f.endswith(".npy"))[-48:] if os.path.isdir(RCACHE) else []
            if len(fs) >= 24:
                wet = np.mean([np.nan_to_num(np.load(os.path.join(RCACHE, f)).astype(np.float32)) > 0.1 for f in fs], axis=0)
                n = len(fs)
        if wet is not None and n >= 24:
            from numpy.lib.stride_tricks import sliding_window_view as swv
            p = 7
            med = np.median(swv(np.pad(wet, p, mode="edge"), (2 * p + 1, 2 * p + 1)), axis=(-1, -2))
            _CLUTTER = (wet > 0.5) & (wet - med > 0.3)
            log.info("radar: %d pixeli cu ecouri fixe excluși (%.1f%% din grilă)", int(_CLUTTER.sum()), 100 * _CLUTTER.mean())
    return _CLUTTER


def _ring(b):
    from numpy.lib.stride_tricks import sliding_window_view as swv
    r = swv(np.pad(b, 2, mode="constant"), (5, 5)).copy()
    return r


def speckle_mask(a, protect=None):
    """puncte cu > 1 mm, iar pe inelul de la ~2 celule (~5 km) totul sub 20 % din valoarea lor; „protect” = celulele
       din jurul pluviometrelor care au măsurat precipitații (acolo un punct ud izolat e real: pluviometrul l-a văzut)"""
    b = np.nan_to_num(a, nan=0.0).astype(np.float32)
    ring = _ring(b)
    ring[..., 1:4, 1:4] = -1.0
    bad = (b > 1.0) & (ring.max(axis=(-1, -2)) < 0.2 * b)
    return bad & ~protect if protect is not None else bad


def gauge_protect(slon, slat, G, rad=3):
    """celulele la cel mult `rad` celule (~7 km) de un pluviometru cu ≥ 0,1 mm"""
    m = np.zeros(GLON.shape, bool)
    G = np.asarray(G, dtype=np.float64)
    j, i = gauge_cells(slon, slat)
    for jj, ii, g in zip(j, i, G):
        if np.isfinite(g) and g >= 0.1:
            m[max(0, jj - rad):jj + rad + 1, max(0, ii - rad):ii + rad + 1] = True
    return m


def ring_fill(a, bad):
    """valoarea punctelor marcate = media inelului din jur (doar puncte cu valoare)"""
    b = np.nan_to_num(a, nan=0.0).astype(np.float32)
    ring = _ring(b)
    m = np.ones((5, 5), bool); m[1:4, 1:4] = False
    avg = ring[..., m].mean(axis=-1)
    out = a.copy(); out[bad] = avg[bad]
    return out


def despeckle(a):
    """ecouri izolate (un punct de ~2 km cu ploaie, iar la ~5 km în jur aproape nimic) = ecouri fixe / interferențe,
       nu precipitații: o celulă reală de ploaie are câțiva km. Pe 05.12.2026 un singur punct lângă Petroșani a strâns
       109,5 mm în 24 h (câte 2–24 mm pe oră), cu 0 mm în jur și 3,5 mm maximum la pluviometre. Punctul devine
       necunoscut (NaN), iar acolo valoarea vine din pluviometre."""
    if a is None:
        return a
    from numpy.lib.stride_tricks import sliding_window_view as swv
    b = np.nan_to_num(a, nan=0.0).astype(np.float32)
    ring = swv(np.pad(b, 2, mode="constant"), (5, 5)).copy()
    ring[..., 1:4, 1:4] = -1.0                                   # doar inelul de la ~2 celule (fără vecinii imediați)
    rmax = ring.max(axis=(-1, -2))
    bad = (b > 1.0) & (rmax < 0.2 * b)
    if bad.any():
        a = a.copy(); a[bad] = np.nan
    return a


def radar_hour(T):
    p = os.path.join(RCACHE, T.strftime("%Y%m%d%H") + ".npy")
    if not os.path.exists(p):
        return None
    a = np.load(p).astype(np.float32)
    a[clutter_mask()] = np.nan
    return despeckle(a)


def radar_sum(t0, t1):
    """mm de la t0 la t1 (ore întregi, UTC); None dacă lipsește vreo oră"""
    out = None
    T = t0 + timedelta(hours=1)
    while T <= t1:
        a = radar_hour(T)
        if a is None:
            return None
        out = a if out is None else out + a
        T += timedelta(hours=1)
    return out



# ---------------- interpolare geostatistică ----------------
KXC = np.cos(np.radians(46.0)) * 111.32


def _km(lon, lat):
    return np.asarray(lon, dtype=np.float64) * KXC, np.asarray(lat, dtype=np.float64) * 110.57


class Kriging:
    """kriging ordinar (Journel & Huijbregts 1978) cu variogramă exponențială ajustată pe date (pepită, prag, rază)"""

    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z
        D = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])
        iu = np.triu_indices(len(z), 1)
        d = D[iu]; g = 0.5 * (z[iu[0]] - z[iu[1]]) ** 2
        bins = np.linspace(0, 250, 16)
        cls = np.digitize(d, bins)
        hd = np.array([d[cls == k].mean() for k in range(1, 16) if (cls == k).sum() >= 10])
        hg = np.array([g[cls == k].mean() for k in range(1, 16) if (cls == k).sum() >= 10])
        var = float(np.var(z))
        self.const = var <= 1e-9 or len(hd) < 4
        if self.const:
            return
        best = None
        for rng in (10, 20, 30, 45, 60, 80, 110, 150, 200, 300):
            for nug in (0.0, 0.05, 0.1, 0.2, 0.35, 0.5):
                for sill in (0.6, 0.8, 1.0, 1.2, 1.5):
                    m = var * (nug + (sill - nug) * (1 - np.exp(-3 * hd / rng)))
                    err = float(((m - hg) ** 2).sum())
                    if best is None or err < best[0]:
                        best = (err, rng, nug * var, sill * var)
        _, self.rng, self.c0, self.c1 = best
        n = len(z)
        A = np.ones((n + 1, n + 1)); A[:n, :n] = self.gam(D); A[n, n] = 0.0
        self.Ainv = np.linalg.pinv(A)

    def gam(self, h):
        return np.where(h > 0, self.c0 + (self.c1 - self.c0) * (1 - np.exp(-3 * h / self.rng)), 0.0)

    def predict(self, px, py):
        if self.const:
            return np.full(np.shape(px), float(np.mean(self.z))), None
        px = np.asarray(px, dtype=np.float64).ravel(); py = np.asarray(py, dtype=np.float64).ravel()
        n = len(self.z)
        out = np.empty(px.size); dmin = np.empty(px.size)
        for k0 in range(0, px.size, 20000):
            dd = np.hypot(px[k0:k0 + 20000, None] - self.x[None, :], py[k0:k0 + 20000, None] - self.y[None, :])
            b = np.ones((dd.shape[0], n + 1)); b[:, :n] = self.gam(dd)
            w = b @ self.Ainv.T
            out[k0:k0 + 20000] = w[:, :n] @ self.z
            dmin[k0:k0 + 20000] = dd.min(1)
        return out, dmin

    def loo(self):
        """valorile prezise în fiecare stație fără acea stație (formula lui Dubrule 1983, exactă pentru kriging)"""
        if self.const:
            n = len(self.z)
            return (self.z.sum() - self.z) / max(n - 1, 1)
        n = len(self.z)
        b = np.append(self.z, 0.0)
        e = self.Ainv @ b
        return self.z - e[:n] / np.diag(self.Ainv)[:n]


def ok_grid(lon, lat, vals, maxd=None):
    v = np.asarray(vals, dtype=np.float64); ok = np.isfinite(v)
    if ok.sum() < 12:
        return None
    x, y = _km(np.asarray(lon)[ok], np.asarray(lat)[ok])
    K = Kriging(x, y, v[ok])
    gx, gy = _km(GLON, GLAT)
    out, dmin = K.predict(gx, gy)
    if maxd and dmin is not None:
        out[dmin > maxd] = np.nan
    return out.reshape(GLON.shape).astype(np.float32)


def rk_fit(lon, lat, z, vals):
    """kriging cu regresie (Hengl et al. 2007; Odeh et al. 1995): tendința liniară după altitudine, latitudine și
       longitudine, ajustată în fiecare zi (deci și gradientul termic, inclusiv inversiunile), plus kriging ordinar
       pe reziduuri"""
    v = np.asarray(vals, dtype=np.float64); ok = np.isfinite(v)
    if ok.sum() < 15:
        return None
    lo, la, zz = np.asarray(lon)[ok], np.asarray(lat)[ok], np.asarray(z, dtype=np.float64)[ok]
    X = np.column_stack([np.ones(ok.sum()), zz / 1000.0, la - 46.0, lo - 25.0])
    beta, *_ = np.linalg.lstsq(X, v[ok], rcond=None)
    res = v[ok] - X @ beta
    x, y = _km(lo, la)
    return {"beta": beta, "K": Kriging(x, y, res), "ok": ok, "X": X, "v": v[ok], "x": x, "y": y}


def rk_grid(m, zf):
    X = np.column_stack([np.ones(GLON.size), zf.ravel() / 1000.0, GLAT.ravel() - 46.0, GLON.ravel() - 25.0])
    gx, gy = _km(GLON, GLAT)
    r, _ = m["K"].predict(gx, gy)
    return (X @ m["beta"] + r).reshape(GLON.shape).astype(np.float32)


def rk_loo(m):
    """validare încrucișată „lasă una afară”: regresia și krigingul refăcute fără stația respectivă"""
    X, v, x, y = m["X"], m["v"], m["x"], m["y"]
    n = len(v); pred = np.empty(n)
    K = m["K"]
    for i in range(n):
        keep = np.arange(n) != i
        b, *_ = np.linalg.lstsq(X[keep], v[keep], rcond=None)
        res = v[keep] - X[keep] @ b
        if K.const:
            pred[i] = X[i] @ b + res.mean(); continue
        D = np.hypot(x[keep][:, None] - x[keep][None, :], y[keep][:, None] - y[keep][None, :])
        A = np.ones((n, n)); A[:n - 1, :n - 1] = K.gam(D); A[n - 1, n - 1] = 0.0
        bb = np.ones(n); bb[:n - 1] = K.gam(np.hypot(x[keep] - x[i], y[keep] - y[i]))
        w = np.linalg.solve(A, bb)
        pred[i] = X[i] @ b + w[:n - 1] @ res
    return pred


def idw_loo(lon, lat, vals, z=None, lapse=0.0):
    v = np.asarray(vals, dtype=np.float64); ok = np.isfinite(v)
    lo, la = np.asarray(lon)[ok], np.asarray(lat)[ok]; vv = v[ok]
    if lapse:
        vv = vv + lapse * np.asarray(z, dtype=np.float64)[ok]
    x, y = _km(lo, la)
    D = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :]); np.fill_diagonal(D, np.inf)
    k = min(8, len(vv) - 1)
    idx = np.argpartition(D, k - 1, axis=1)[:, :k]
    dd = np.take_along_axis(D, idx, 1); w = 1.0 / np.maximum(dd, 1.0) ** 2
    p = (w * vv[idx]).sum(1) / w.sum(1)
    if lapse:
        p = p - lapse * np.asarray(z, dtype=np.float64)[ok]
    return p, v[ok]


def stats(pred, obs):
    e = np.asarray(pred) - np.asarray(obs)
    return "EMA %.2f, eroare medie %+.2f, RMSE %.2f (n=%d)" % (np.mean(np.abs(e)), np.mean(e), np.sqrt(np.mean(e ** 2)), len(e))


# ---------------- granița României ----------------
_MASK = None


def ro_mask():
    """punctele grilei din România: aceleași cu ale gridului oficial ANM (unde gridul are valori); salvată local"""
    global _MASK
    if _MASK is not None:
        return _MASK
    p = os.path.join(HERE, "masca_romania.npy")
    if os.path.exists(p):
        m = np.load(p)
        if m.shape == GLON.shape:
            _MASK = m
            return m
    today = datetime.now(timezone.utc).date()
    for k in range(2, 15):
        try:
            g = cog_to_grid(ODP + "/data/grid/cog/tmax/%s.tif" % (today - timedelta(days=k)).isoformat())
            if np.isfinite(g).sum() > 30000:
                _MASK = np.isfinite(g)
                np.save(p, _MASK)
                log.info("masca României: %d puncte ale grilei (din gridul ANM)", int(_MASK.sum()))
                return _MASK
        except Exception:
            continue
    raise RuntimeError("masca României nu poate fi construită (gridul ANM nu e disponibil)")


_ST_CELLS = None          # celulele stațiilor ANM: rămân pe hartă chiar dacă masca gridului ANM le lasă afară


def set_station_cells(st):
    """12.12.2026: Sulina și Constanța Dig cădeau în afara măștii (celule de mare în gridul ANM), deci harta nu arăta
       în punctul lor valoarea măsurată (câmpul era gol acolo)"""
    global _ST_CELLS
    m = np.zeros(GLON.shape, bool)
    for s in st:
        i = int(round((s["lon"] - LON0) / DLON)); j = int(round((s["lat"] - LAT0) / DLAT))
        if 0 <= i < CW and 0 <= j < CH:
            m[j, i] = True
    _ST_CELLS = m


def clip_ro(a):
    if a is None:
        return None
    m = ro_mask() if _ST_CELLS is None else (ro_mask() | _ST_CELLS)
    return np.where(m, a, np.nan).astype(np.float32)


# ---------------- precipitații radar: estimarea polarimetrică proprie + compozitul ANM ----------------
QPE_DIR = os.path.join(HERE, "qpe")        # cumulul orar polarimetric scris de radar_galati.py (Medgidia, Bârnova, București)


def qpe_hour(T):
    """mm în ora încheiată la T, din estimarea polarimetrică proprie (NaN unde nu e validă); None dacă lipsește ora"""
    p = os.path.join(QPE_DIR, "ro_%s.npz" % T.strftime("%Y%m%d%H"))
    if not os.path.exists(p):
        return None
    try:
        with np.load(p) as d:
            a = d["mm"].astype(np.float32)
        return despeckle(a) if a.shape == GLON.shape else None
    except Exception:
        return None


def radar_pair(T):
    """(estimarea proprie, compozitul ANM) pentru ora încheiată la T"""
    return qpe_hour(T), radar_hour(T)


def day_radar(t0):
    """24 de ore (06–06 UTC): suma radar și sursa în fiecare punct — 1 = estimarea polarimetrică proprie (toate cele 24
       de ore valide), 2 = compozitul ANM (toate cele 24 de ore), 0 = necunoscut; plus orele, pentru împărțirea pe ore"""
    own, anm = [], []
    for k in range(1, 25):
        a, b = radar_pair(t0 + timedelta(hours=k))
        own.append(a); anm.append(b)
    nan = np.full(GLON.shape, np.nan, np.float32)
    O = np.stack([a if a is not None else nan for a in own])
    A = np.stack([b if b is not None else nan for b in anm])
    o24 = O.sum(0); a24 = A.sum(0)                                  # NaN dacă lipsește vreo oră
    src = np.where(np.isfinite(o24), 1, np.where(np.isfinite(a24), 2, 0)).astype(np.uint8)
    R24 = np.where(src == 1, o24, np.where(src == 2, a24, np.nan)).astype(np.float32)
    H = np.where((src == 1)[None], O, np.where((src == 2)[None], A, np.nan)).astype(np.float32)
    return R24, src, H


def gauge_cells(slon, slat):
    j = np.clip(np.round((np.asarray(slat) - LAT0) / DLAT).astype(int), 0, CH - 1)
    i = np.clip(np.round((np.asarray(slon) - LON0) / DLON).astype(int), 0, CW - 1)
    return j, i


def source_factors(R, src, slon, slat, G):
    """factorul mediu pluviometre/radar (Wilson & Brandes 1979), separat pentru fiecare sursă radar,
       din perechile în care măcar unul are > 0,1 mm; nevoie de ≥ 10 perechi și ≥ 5 mm radar"""
    G = np.asarray(G, dtype=np.float64)
    j, i = gauge_cells(slon, slat)
    Rs = R[j, i].astype(np.float64); Ss = src[j, i]
    out = {}
    for s in (1, 2):
        ok = (Ss == s) & np.isfinite(G) & np.isfinite(Rs) & ((G > 0.1) | (Rs > 0.1))
        if ok.sum() >= 10 and Rs[ok].sum() >= 5:
            out[s] = float(G[ok].sum() / Rs[ok].sum())
    return out


def merge_cm(R, src, slon, slat, G, ds="", lab="p24", verbose=True):
    """îmbinare radar–pluviometre: 1) factorul mediu pe fiecare sursă radar; 2) „conditional merging”
       (Ehret 2002; Sinclair & Pegram 2005): câmp = kriging(pluviometre) + [radar − kriging(radar în punctele
       pluviometrelor)] — pluviometrele dau nivelul, radarul structura dintre ele; unde nu e radar: kriging(pluviometre)"""
    G = np.asarray(G, dtype=np.float64)
    f = source_factors(R, src, slon, slat, G)
    Ra = R.copy()
    for s, v in f.items():
        Ra = np.where(src == s, R * v, Ra)
    j, i = gauge_cells(slon, slat)
    Rs = Ra[j, i].astype(np.float64)
    okg = np.isfinite(G)
    if okg.sum() < 12:
        return None, f, 0
    lo, la = np.asarray(slon)[okg], np.asarray(slat)[okg]
    x, y = _km(lo, la)
    KG = Kriging(x, y, G[okg])
    gx, gy = _km(GLON, GLAT)
    Gk = KG.predict(gx, gy)[0].reshape(GLON.shape)
    okr = okg & np.isfinite(Rs)
    out = np.maximum(Gk, 0.0)
    n = int(okr.sum())
    if n >= 12:
        xr, yr = _km(np.asarray(slon)[okr], np.asarray(slat)[okr])
        KR = Kriging(xr, yr, Rs[okr])
        Rk = KR.predict(gx, gy)[0].reshape(GLON.shape)
        out = np.where(np.isfinite(Ra), np.maximum(Gk + (Ra - Rk), 0.0), np.maximum(Gk, 0.0))
        # validare „lasă una afară” în punctele pluviometrelor cu radar (Dubrule 1983 pentru ambele kriginguri)
        if not verbose:
            return out.astype(np.float32), f, n
        try:
            KG2 = Kriging(xr, yr, G[okr])
            cm = np.maximum(KG2.loo() + Rs[okr] - KR.loo(), 0.0)
            log.info("%s %s — validare încrucișată la %d pluviometre: îmbinare radar+stații %s | doar stații (kriging) %s | doar radar %s; factori pluviometre/radar %s",
                     lab, ds, n, stats(cm, G[okr]), stats(np.maximum(KG2.loo(), 0), G[okr]), stats(Rs[okr], G[okr]),
                     ", ".join("%s %.2f" % ({1: "polarimetric", 2: "compozit ANM"}[s], v) for s, v in f.items()) or "–")
        except Exception as e:
            log.info("validarea încrucișată nu a putut fi făcută (%s)", e)
    return out.astype(np.float32), f, n


# ---------------- interpolare din stații (până apare gridul ANM) ----------------
def idw(st_lon, st_lat, vals, zf=None, st_z=None, lapse=0.0, maxd=70.0):
    v = np.asarray(vals, dtype=np.float64)
    ok = np.isfinite(v)
    if ok.sum() < 8:
        return None
    lo = np.asarray(st_lon)[ok]; la = np.asarray(st_lat)[ok]; v = v[ok]
    if lapse:
        v = v + lapse * np.asarray(st_z)[ok]
    kx = np.cos(np.radians(46.0)) * 111.32
    gx = GLON.ravel()[:, None]; gy = GLAT.ravel()[:, None]
    d = np.hypot((gx - lo[None, :]) * kx, (gy - la[None, :]) * 110.57)
    k = min(8, len(v))
    idx = np.argpartition(d, k - 1, axis=1)[:, :k]
    dd = np.take_along_axis(d, idx, axis=1)
    w = 1.0 / np.maximum(dd, 1.0) ** 2
    out = (w * v[idx]).sum(1) / w.sum(1)
    out[dd.min(1) > maxd] = np.nan
    out = out.reshape(GLON.shape)
    if lapse:
        out = out - lapse * zf
    return out.astype(np.float32)


# ---------------- scriere ----------------
HONOR_L_KM = 5.0          # raza corecției locale din jurul stațiilor (funcție gaussiană)


def honor_stations(F, slon, slat, vals, lo=None, hi=None, label=""):
    """Câmpul interpolat trece exact prin valorile înregistrate la stații, în celula în care cade fiecare stație
    (aceeași celulă pe care o citește pagina: rotunjirea la cel mai apropiat punct de grilă). Krigingul cu pepită
    și regresia după altitudinea celulei netezesc câmpul, iar fără această corecție harta putea arăta lângă stație
    altă valoare decât cea înregistrată (ex. Focșani: -9,6 °C pe hartă față de -8,6 °C la stație).
    Corecția = interpolare RBF gaussiană (rază HONOR_L_KM) a diferențelor stație − câmp, exactă în celulele
    stațiilor; dincolo de ~2,5 raze nu schimbă nimic. vals trebuie să fie exact valorile afișate (rotunjite)."""
    if F is None:
        return None
    F = np.array(F, dtype=np.float64)
    cells = {}
    for lo_, la_, v in zip(slon, slat, vals):
        if v is None or not np.isfinite(v):
            continue
        i = int(round((lo_ - LON0) / DLON)); j = int(round((la_ - LAT0) / DLAT))
        if 0 <= i < CW and 0 <= j < CH and np.isfinite(F[j, i]):
            cells.setdefault((j, i), []).append(float(v))
    if not cells:
        return F.astype(np.float32)
    keys = list(cells)
    tgt = np.array([np.mean(cells[k]) for k in keys])
    shared = sum(1 for k in keys if len(cells[k]) > 1)
    jj = np.array([k[0] for k in keys]); ii = np.array([k[1] for k in keys])
    x, y = _km(GLON[jj, ii], GLAT[jj, ii])
    d = tgt - F[jj, ii]
    phi = lambda r: np.exp(-(r / HONOR_L_KM) ** 2)
    A = phi(np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :]))
    a = np.linalg.solve(A, d)
    gx, gy = _km(GLON, GLAT)
    corr = np.zeros_like(F)
    rad = 4.0 * HONOR_L_KM
    wi = int(np.ceil(rad / (DLON * KXC))) + 1; wj = int(np.ceil(rad / (DLAT * 110.57))) + 1
    for n in range(len(keys)):
        j0, j1 = max(0, jj[n] - wj), min(CH, jj[n] + wj + 1); i0, i1 = max(0, ii[n] - wi), min(CW, ii[n] + wi + 1)
        corr[j0:j1, i0:i1] += a[n] * phi(np.hypot(gx[j0:j1, i0:i1] - x[n], gy[j0:j1, i0:i1] - y[n]))
    out = F + corr
    if lo is not None or hi is not None:
        out = np.clip(out, lo, hi)
    out[jj, ii] = tgt                                    # exact (fără erori de rotunjire)
    if label:
        log.info("%s: câmpul ajustat să treacă exact prin %d stații (diferență maximă înainte %.2f, medie %.2f)%s",
                 label, len(keys), float(np.abs(d).max()), float(np.abs(d).mean()),
                 "; %d celule cu mai multe stații (media lor)" % shared if shared else "")
    return out.astype(np.float32)


def med_residual(x):
    a = np.zeros_like(x); b = np.zeros_like(x); c = np.zeros_like(x)
    a[:, 1:] = x[:, :-1]; b[1:, :] = x[:-1, :]; c[1:, 1:] = x[:-1, :-1]
    mx = np.maximum(a, b); mn = np.minimum(a, b)
    p = np.where(c >= mx, mn, np.where(c <= mn, mx, a + b - c))
    p[0, 1:] = x[0, :-1]; p[1:, 0] = x[:-1, 0]; p[0, 0] = 0
    return x - p


def pack_residual(r):
    z = (r << 1) ^ (r >> 63)
    if z.max() >= 65536:
        raise ValueError("valori în afara intervalului")
    z = z.astype(np.uint16).ravel()
    return np.concatenate([(z & 255).astype(np.uint8), (z >> 8).astype(np.uint8)]).tobytes()


def enc_field(v, st):
    v = np.where(np.isfinite(v), v, MISSING).astype(np.float64)
    k = np.round(v / st).astype(np.int64)
    k0 = int(k.min())
    return k0, st, base64.b64encode(gzip.compress(pack_residual(med_residual(k - k0)), 9)).decode()


def write_js(path, var, key, obj):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("window.%s=window.%s||{};window.%s[%s]=" % (var, var, var, json.dumps(key))
                 + json.dumps(obj, separators=(",", ":")) + ";\n")


def r1(x, n=1):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


# ---------------- rezultatele păstrate și ștergerea datelor radar ----------------
RES_DIR = os.path.join(HERE, "rezultate_precipitatii")


# ---------------- precipitațiile orare: radar + pluviometre orare ANM ----------------
#   ca INCA (Haiden et al. 2011) și RADOLAN (DWD), radarul e corectat la fiecare oră cu pluviometrele. Metoda nu e
#   fixă: pentru fiecare oră se compară, prin validare încrucișată „lasă una afară” la pluviometre, metodele standard
#   din literatură (Goudenhoofdt & Delobbe 2009, HESS 13; Sideris et al. 2014, QJRMS 140):
#     radar singur · radar × factorul mediu (mean field bias) · „conditional merging” (Ehret 2002) ·
#     kriging cu derivă externă radar (regresie pe radar + kriging pe reziduuri) · kriging doar din pluviometre;
#   se păstrează cea cu eroarea medie absolută cea mai mică. Rezultatul (și componentele lui netede, ca pagina radar
#   să aplice aceeași corecție pe grila de 1 km) se salvează în rezultate_precipitatii/ora_AAAALLZZHH.npz.
HQ_METHODS = ("radar", "factor", "cm", "ked", "kedm", "kriging", "krigingm")
HQ_NAMES = {"radar": "doar radar", "factor": "radar × factor mediu", "cm": "conditional merging",
            "ked": "kriging cu derivă radar", "kedm": "kriging cu derivă radar + masca uscată a radarului",
            "kriging": "doar pluviometre (kriging)", "krigingm": "kriging + masca uscată a radarului"}
HQ_DRY = 0.05                    # mm/h: sub acest prag radarul spune „fără precipitații” (masca ploaie/fără ploaie)
HQ_WET_MM = 0.1                  # masca uscată a radarului nu se aplică la mai puțin de HQ_WET_KM de un pluviometru care
HQ_WET_KM = 3.0                  # a măsurat precipitații (≥ 0,1 mm): radarul poate să nu vadă ninsoarea / ploaia joasă
                                 # de departe (fasciculul trece pe deasupra), iar în punctul pluviometrului acesta are
                                 # întâietate. Raza e mică intenționat: verificat pe 28.11 (13 ore, 1 930 de pluviometre),
                                 # o rază de 10 km sau krigingul indicatorului (Haberlandt 2007) răspândesc precipitații
                                 # false peste pluviometrele uscate vecine (eroarea la cele uscate de 6 ori mai mare)


def hourly_qpe(R, slon, slat, G, key, verbose=False, T=None, baza=False):
    """R = radarul orar (mm) pe grila comună, G = pluviometrele (mm, NaN = lipsă) → (câmp, metodă) sau None"""
    G = np.asarray(G, dtype=np.float64)
    import wis2
    p0 = os.path.join(RES_DIR, "ora_%s.npz" % key.replace("-", "").replace("T", "")); p = p0 if baza else wis2.cale_stare(p0)
    j, i = gauge_cells(slon, slat)
    Rs = R[j, i].astype(np.float64)
    ok = np.isfinite(G) & np.isfinite(Rs)
    n = int(ok.sum())
    if n < 12:
        if p != p0:                                   # analiza WIS2 mai veche, din alte pluviometre, nu mai este valabilă
            wis2.sterge_starile(p0)
        return None
    # ninsoare plauzibilă: temperatura mediană la stațiile unde radarul vede precipitații ≤ +1 °C (pragul de 50 %
    # ploaie/ninsoare, Jennings et al. 2018, Nat. Commun. 9:1148); doar atunci pluviometrele neîncălzite pot rata ninsoarea
    Ta = np.full(G.shape, np.nan) if T is None else np.asarray(T, dtype=np.float64)
    wr_ = ok & (Rs >= HQ_DRY) & np.isfinite(Ta)
    cold = bool(wr_.sum() >= 3 and np.median(Ta[wr_]) <= 1.0)
    # amprenta valorilor, nu sumele lor: două distribuții diferite ale ploii pot avea aceleași sume și primeau aceeași analiză păstrată
    h = hashlib.sha256(b"rece" if cold else b"")
    for a in (R, slon, slat, G):
        h.update(np.asarray(a, dtype=np.float64).tobytes() + b"|")
    sig = "v4 " + h.hexdigest()
    try:
        with np.load(p) as d:
            if str(d["sig"]) == sig:
                P0 = d["P"].astype(np.float32)
                bad = speckle_mask(P0, gauge_protect(slon, slat, G))   # analize păstrate dinainte de filtrul de ecouri izolate
                return (ring_fill(P0, bad) if bad.any() else P0), str(d["method"])
    except Exception:
        pass
    if p != p0:                                       # din alte valori: nu mai rămâne pe disc nici dacă recalcularea sau salvarea eșuează
        wis2.sterge_starile(p0)
    g, r = G[ok], Rs[ok]
    x, y = _km(np.asarray(slon)[ok], np.asarray(slat)[ok])
    KG = Kriging(x, y, g); KR = Kriging(x, y, r)
    loo = {"radar": r}
    tg, tr = g.sum(), r.sum()
    wetg = g >= HQ_WET_MM
    # factorul pluviometre/radar limitat simetric la 0,2–5 (×/÷ 5): un factor 0 ar șterge tot cumulul orar
    # (ninsoare în pluviometre neîncălzite, averse între stații); limitele simetrice nu favorizează creșterea
    f_all = float(np.clip(tg / tr, 0.2, 5.0)) if tr > 0.05 else 1.0
    loo["factor"] = r * np.clip(np.where(tr - r > 0.05, (tg - g) / np.maximum(tr - r, 1e-9), 1.0), 0.2, 5.0)
    loo["cm"] = np.maximum(KG.loo() + r - KR.loo(), 0.0)
    if r.std() > 1e-6:
        b, a = np.polyfit(r, g, 1)
        b = max(float(b), 0.0); a = float(g.mean() - b * r.mean()) if b == 0.0 else float(a)
    else:
        b, a = 0.0, float(g.mean())
    KE = Kriging(x, y, g - (a + b * r))
    loo["ked"] = np.maximum(a + b * r + KE.loo(), 0.0)
    loo["kriging"] = np.maximum(KG.loo(), 0.0)
    # variantele cu masca „ploaie / fără ploaie” a radarului (radarul decide unde nu plouă, pluviometrele cât plouă;
    # ca indicatorul de ploaie din Haberlandt 2007, J. Hydrol. 332, și Sideris et al. 2014)
    dry = r < HQ_DRY            # alegerea metodei: neschimbată (excepția din jurul pluviometrelor e doar pe harta finală)
    loo["kedm"] = np.where(dry, 0.0, loo["ked"]); loo["krigingm"] = np.where(dry, 0.0, loo["kriging"])
    mae = {m: float(np.mean(np.abs(loo[m] - g))) for m in HQ_METHODS}
    if cold and int(wetg.sum()) < 3 and tg < 0.5 and tr > 0.2:
        best = "radar"          # ninsoare plauzibilă și pluviometrele (neîncălzite) aproape goale: nu anula harta radar;
                                # în aer cald, stațiile uscate arată ecouri false / virga, deci decide validarea încrucișată
    else:
        best = min(HQ_METHODS, key=lambda m: (mae[m], HQ_METHODS.index(m)))
    gx, gy = _km(GLON, GLAT)
    Gk = KG.predict(gx, gy)[0].reshape(GLON.shape)
    Rk = KR.predict(gx, gy)[0].reshape(GLON.shape)
    Ek = KE.predict(gx, gy)[0].reshape(GLON.shape)
    fin = np.isfinite(R)
    wz = np.zeros(GLON.shape, bool)                               # în jurul pluviometrelor cu precipitații
    for xw, yw in zip(x[wetg], y[wetg]):
        wz |= np.hypot(gx - xw, gy - yw) <= HQ_WET_KM
    drym = (R < HQ_DRY) & ~wz
    P = {"radar": np.where(fin, R, np.nan),
         "factor": np.where(fin, R * f_all, np.nan),
         "cm": np.where(fin, np.maximum(Gk + R - Rk, 0.0), np.maximum(Gk, 0.0)),
         "ked": np.where(fin, np.maximum(a + b * R + Ek, 0.0), np.maximum(Gk, 0.0)),
         "kedm": np.where(fin, np.where(drym, 0.0, np.maximum(a + b * R + Ek, 0.0)), np.maximum(Gk, 0.0)),
         "kriging": np.maximum(Gk, 0.0),
         "krigingm": np.where(fin & drym, 0.0, np.maximum(Gk, 0.0))}[best].astype(np.float32)
    if verbose:
        log.info("p1h %s — validare încrucișată la %d pluviometre: %s; aleasă: %s", key, n,
                 " | ".join("%s %s" % (HQ_NAMES[m], stats(loo[m], g)) for m in HQ_METHODS), HQ_NAMES[best])
    try:
        os.makedirs(RES_DIR, exist_ok=True)
        np.savez_compressed(p + ".tmp.npz", P=P, method=np.array(best), sig=np.array(sig), f=np.array(f_all),
                            a=np.array(a), b=np.array(b), Gk=Gk.astype(np.float32), Dk=(Gk - Rk).astype(np.float32),
                            Ek=Ek.astype(np.float32), mae=np.array([mae[m] for m in HQ_METHODS]), wz=wz,
                            lon0=LON0, lat0=LAT0, dlon=DLON, dlat=DLAT)
        os.replace(p + ".tmp.npz", p)
    except Exception as e:
        log.info("ora %s: rezultatul nu a putut fi salvat (%s)", key, e)
    return P, best



def disaggregate(P, R24, RH):
    """totalul zilei P împărțit pe cele 24 de ore după ponderile radar RH/R24 (Lewis et al. 2018); unde radarul
       nu are precipitații dar P > 0: uniform; unde nu e radar: necunoscut"""
    H = np.where((np.isfinite(R24) & (R24 > 0.05))[None], P[None] * RH / np.maximum(R24, 0.05)[None],
                 np.where(np.isfinite(R24)[None], P[None] / 24.0, np.nan))
    return np.maximum(H, 0).astype(np.float32)


def load_result(ds):
    p = os.path.join(RES_DIR, "zi_%s.npz" % ds)
    if not os.path.exists(p):
        return None
    try:
        with np.load(p, allow_pickle=False) as d:
            r = {"P": d["P"].astype(np.float32), "H": d["H"].astype(np.float32), "src": str(d["src"]),
                 "rsrc": d["rsrc"].astype(np.uint8), "fac": {int(k): float(v) for k, v in json.loads(str(d["fac"])).items()}}
        return r
    except Exception as e:
        log.warning("rezultatul zilei %s nu poate fi citit (%s)", ds, e)
        return None


def save_result(ds, P, H, src_, rsrc, fac):
    os.makedirs(RES_DIR, exist_ok=True)
    p = os.path.join(RES_DIR, "zi_%s.npz" % ds)
    fac = {int(k): float(v) for k, v in (fac or {}).items()}
    np.savez_compressed(p + ".tmp.npz", P=P, H=H, src=np.array(src_), rsrc=rsrc, fac=np.array(json.dumps(fac)))
    os.replace(p + ".tmp.npz", p)
    log.info("precipitații %s: rezultatul (%s) păstrat — total zilnic și cele 24 de ore", ds, src_)
    return {"P": P, "H": H, "src": src_, "rsrc": rsrc, "fac": fac}


def drop_radar_hours(t0, ds):
    """după îmbinarea cu pluviometrele, orele radar ale zilei nu mai sunt necesare: se șterg (rămâne rezultatul)"""
    n = 0
    for k in range(1, 25):
        key = (t0 + timedelta(hours=k)).strftime("%Y%m%d%H")
        for p in (os.path.join(QPE_DIR, "ro_%s.npz" % key), os.path.join(RCACHE, key + ".npy")):
            if os.path.exists(p):
                try:
                    os.remove(p); n += 1
                except OSError as e:
                    log.warning("nu pot șterge %s (%s)", p, e)
        mark_processed([key])
    log.info("precipitații %s: %d fișiere radar orare șterse după îmbinare", ds, n)


def cleanup_results(days):
    keep = {d.isoformat() for d in days}
    if os.path.isdir(RES_DIR):
        for nm in os.listdir(RES_DIR):
            m = re.match(r"zi_(\d{4}-\d{2}-\d{2})\.npz$", nm)
            if m and m.group(1) not in keep and m.group(1) < min(keep):
                os.remove(os.path.join(RES_DIR, nm))
    # nicio oră radar mai veche de 48 h nu se păstrează; analizele orare radar+pluviometre: 4 zile
    lim = (datetime.now(timezone.utc) - timedelta(hours=48)).strftime("%Y%m%d%H")
    lim4 = (datetime.now(timezone.utc) - timedelta(hours=96)).strftime("%Y%m%d%H")
    if os.path.isdir(RES_DIR):
        for nm in os.listdir(RES_DIR):
            m = re.match(r"(?:wis2_)?ora_(\d{10})\.npz$", nm)
            if m and m.group(1) < lim4:
                os.remove(os.path.join(RES_DIR, nm))
    for d_, pre in ((QPE_DIR, "ro_"), (RCACHE, "")):
        if os.path.isdir(d_):
            for nm in os.listdir(d_):
                m = re.match(pre + r"(\d{10})\.np[yz]$", nm)
                if m and m.group(1) < lim:
                    os.remove(os.path.join(d_, nm))


def hour_src(rows):
    """sursa valorilor de la stații ale unei ore: „statii” sau, dacă vin mai ales din buletinul ANM, „statii-buletin”"""
    from buletin import from_buletin
    import wis2
    ok = [x for x in rows if x and len(x) > 2 and x[2] is not None]
    if wis2.majoritar(ok):
        return "statii-wis2"
    return "statii-buletin" if ok and 2 * sum(map(from_buletin, ok)) > len(ok) else "statii"


def quick_hours(store, st, zf, cu_wis2=False):
    """Ora nouă de la stații se publică imediat (temperatura, vântul, rafala și valorile stațiilor), fără să aștepte
       calculele lungi (radarul, precipitațiile, zilele). Rularea completă de după o refăcută oricum, cu precipitațiile."""
    try:
        meta = json.loads(open(os.path.join(DATA, "meta.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";\n"))
        sjs = open(os.path.join(DATA, "stations.js"), encoding="utf-8").read()
        sobj = json.loads(sjs.split("=", 1)[1].rstrip().rstrip(";\n"))
    except Exception as e:
        log.info("publicarea rapidă a orei noi: datele existente nu pot fi citite (%s)", e)
        return False
    if [x[0] for x in sobj["st"]] != [s["id"] for s in st]:
        return False                                   # lista stațiilor s-a schimbat: doar rularea completă
    run0 = datetime.strptime(meta["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
    sth = sobj["h"]
    last = max(sth) if sth else ""
    now = datetime.now(timezone.utc)
    slon = [s["lon"] for s in st]; slat = [s["lat"] for s in st]; sz = [s["z"] for s in st]
    added = []
    for k in range(3, -1, -1):
        T = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=k)
        key = T.strftime("%Y-%m-%dT%H")
        rows = [store.get(s["id"], {}).get(key) for s in st]
        nst_ = sum(1 for x in rows if x and len(x) > 2 and x[2] is not None)
        if key <= last:
            # ora e deja pe pagină: se republică doar dacă între timp au sosit măsurătorile întârziate ale altor
            # stații (12.12.2026: ora 22 UTC publicată la 22:19 cu 84 de stații din 158, restul au sosit după)
            old_ = sth.get(key)
            nold = sum(1 for v in (old_ or {}).get("t", []) if v is not None) if old_ else 0
            if key not in sth or nst_ - nold < 3:
                continue
        if nst_ < 20:
            continue
        col = lambda n: [(x[n] if x and len(x) > n and x[n] is not None else np.nan) for x in rows]
        ta, ws, gs, wd = col(2), col(0), col(1), col(3)
        gs = [g if gust_ok(g, w) else np.nan for g, w in zip(gs, ws)]          # rafale imposibile (vezi gust_ok)
        h = int((T - run0).total_seconds() // 3600)
        e = {"h": h, "time": key, "f": {}, "src": {}}
        m = rk_fit(slon, slat, sz, ta)
        if m is not None:
            try:
                pi, ob = idw_loo(slon, slat, ta, sz, LAPSE)
                use_rk = np.mean(np.abs(rk_loo(m) - m["v"])) <= np.mean(np.abs(pi - ob))
            except Exception:
                use_rk = True
            g = rk_grid(m, zf) if use_rk else idw(slon, slat, ta, zf, sz, LAPSE, maxd=1e9)
            g = honor_stations(g, slon, slat, [r1(v) for v in ta], label="t %s" % key)
            e["f"]["t"] = clip_ro(g); e["src"]["t"] = hour_src(rows)
        kmh = [v * 3.6 for v in ws]
        if sum(1 for v in kmh if np.isfinite(v)) >= MIN_ST:
            e["f"]["w"] = clip_ro(honor_stations(idw(slon, slat, kmh, maxd=60.0), slon, slat, [r1(v, 0) for v in kmh], lo=0))
            e["src"]["w"] = hour_src(rows)
            uu = [(-s_ * np.sin(np.radians(d_)) if np.isfinite(s_) and np.isfinite(d_) else np.nan) for s_, d_ in zip(ws, wd)]
            vv = [(-s_ * np.cos(np.radians(d_)) if np.isfinite(s_) and np.isfinite(d_) else np.nan) for s_, d_ in zip(ws, wd)]
            if sum(1 for v in uu if np.isfinite(v)) >= MIN_ST:
                e["f"]["u"] = clip_ro(idw(slon, slat, uu, maxd=60.0)); e["f"]["v"] = clip_ro(idw(slon, slat, vv, maxd=60.0))
        gk = [v * 3.6 for v in gs]
        if sum(1 for v in gk if np.isfinite(v)) >= MIN_ST:
            e["f"]["g"] = clip_ro(honor_stations(idw(slon, slat, gk, maxd=60.0), slon, slat, [r1(v, 0) for v in gk], lo=0))
            e["src"]["g"] = "statii"
        if not e["f"]:
            continue
        out = {"h": h, "day": None, "time": key, "src": e["src"], "f": {}}
        for fk, arr in e["f"].items():
            k0, stp, dd = enc_field(arr, STEP[fk])
            out["f"][fk] = {"k0": k0, "st": stp, "d": dd}
        hp_ = os.path.join(DATA, "h%02d.js" % h)
        if os.path.exists(hp_):
            # la republicarea unei ore se păstrează câmpurile calculate de rularea completă (precipitațiile radar +
            # pluviometre, valorile zilei), care aici nu se recalculează
            try:
                txt_ = open(hp_, encoding="utf-8").read()
                prev_ = json.loads(txt_[txt_.index("]=") + 2:].rstrip().rstrip(";"))
                for fk, fv in (prev_.get("f") or {}).items():
                    if fk not in out["f"]:
                        out["f"][fk] = fv
                        if fk in (prev_.get("src") or {}):
                            out["src"][fk] = prev_["src"][fk]
                if prev_.get("day"):
                    out["day"] = prev_["day"]
            except Exception as ex_:
                log.info("ora %s: fișierul publicat nu poate fi citit pentru completare (%s)", key, ex_)
        write_js(hp_, "ALARO_DATA", h, out)
        gp = col(4)
        sth[key] = {"t": [r1(v) for v in ta], "w": [r1(v * 3.6, 0) for v in ws], "g": [r1(v * 3.6, 0) for v in gs],
                    "wd": [r1(v, 0) for v in wd], "pr": [r1(v) for v in gp]}
        if h not in meta["hours"]:
            meta["hours"] = sorted(meta["hours"] + [h])
            meta["pint"] = [[x - 1, x] for x in meta["hours"]]
        added.append(key)
    if not added:
        return False
    meta["updated"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if cu_wis2:                                       # marcajul rămâne până la rularea completă, care reface toate orele
        meta["wis2"] = True
    with open(os.path.join(DATA, "stations.js"), "w", encoding="utf-8") as fh:
        fh.write("window.OBS_ST=" + json.dumps(sobj, separators=(",", ":"), ensure_ascii=False) + ";\n")
    with open(os.path.join(DATA, "meta.js"), "w", encoding="utf-8") as fh:
        fh.write("window.ALARO_META=" + json.dumps(meta) + ";\n")
    log.info("ora nouă de la stații publicată imediat (fără precipitații, care vin la rularea completă): %s", ", ".join(added))
    try:
        publish()
    except Exception:
        log.exception("publicarea rapidă a eșuat (se publică la sfârșitul rulării)")
    return True


def update():
    zf = relief()
    st = stations()
    set_station_cells(st)
    now = datetime.now(timezone.utc)
    today = now.date()
    days = [today - timedelta(days=k) for k in range(DAYS - 1, -1, -1)]
    store = {}
    try:
        store = update_store()
    except Exception as e:
        log.warning("observațiile orare nu pot fi citite acum (%s)", e)
        try:
            store = json.load(open(STORE, encoding="utf-8"))
        except Exception:
            store = {}
    baza = store
    import wis2
    try:
        wis2.incearca()
        store = wis2.vedere(store)                    # hărțile: valorile lipsă din WIS2; arhiva de pe disc rămâne numai EUMETNET și buletin
    except Exception as e:
        log.warning("WIS2 nu a putut fi folosit (%s: %s)", type(e).__name__, e)
    try:
        quick_hours(store, st, zf, store is not baza)
    except Exception:
        log.exception("publicarea rapidă a orei noi a eșuat")
    try:
        radar_update()
    except Exception as e:
        log.warning("compozitul radar ANM nu poate fi citit acum (%s)", e)
    ro_mask()
    daily = daily_csv(sorted({d.year for d in days} | {(days[-1] + timedelta(days=1)).year}))
    slon = [s["lon"] for s in st]; slat = [s["lat"] for s in st]; sz = [s["z"] for s in st]
    run0 = datetime(days[0].year, days[0].month, days[0].day, tzinfo=timezone.utc)
    tmp = DATA + "_nou"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    entries, srcs, stv, sth = {}, {}, {}, {}
    dayP = {}                # ziua climatologică → (P24 îmbinat, R24, sursa, orele radar), pentru împărțirea pe ore
    last_f = {}              # factorii pluviometre/radar ai ultimei zile încheiate (pentru orele provizorii)
    for d in days:
        ds = d.isoformat()
        f = {}
        src = {}
        rec = {s["id"]: daily.get((s["id"], ds)) or {} for s in st}
        jj, ii = gauge_cells(slon, slat)
        # gridul ANM: Tmax/Tmin poartă data zilei; precipitațiile poartă data de SFÂRȘIT a intervalului 06–06 UTC
        # (verificat: gridul din ziua D+1 = pluviometrele din ziua D, care acoperă 06 UTC D – 06 UTC D+1).
        # Gridul e folosit doar dacă se potrivește cu propriile stații ANM (control al calității).
        # Tmax/Tmin: ziua calendaristică (OMM), din valorile orare — gridul ANM (ziua lui ANM) nu se mai folosește
        for key, var, col, gd, lim in (("p24", "precip", "r", d + timedelta(days=1), None),):
            try:
                g = cog_to_grid(ODP + "/data/grid/cog/%s/%s.tif" % (var, gd.isoformat()))
            except Exception:
                continue
            if np.isfinite(g).sum() <= 10000:
                continue
            sv_ = np.array([rec[s["id"]].get(col) if rec[s["id"]].get(col) is not None else np.nan for s in st], float)
            gv = g[jj, ii]
            ok_ = np.isfinite(sv_) & np.isfinite(gv)
            if ok_.sum() >= MIN_ST:
                mae = float(np.mean(np.abs(gv[ok_] - sv_[ok_])))
                thr = lim if lim is not None else max(1.0, 0.25 * float(np.mean(sv_[ok_])))
                if mae > thr:
                    log.warning("%s %s: gridul ANM diferă de stațiile ANM cu %.2f în medie (prag %.2f) — nu îl folosesc, interpolez din stații",
                                key, ds, mae, thr)
                    continue
                log.info("%s %s: gridul ANM față de stațiile ANM — diferență medie absolută %.2f (n=%d)", key, ds, mae, int(ok_.sum()))
            f[key] = g; src[key] = "grid"
        t0 = datetime(d.year, d.month, d.day, 6, tzinfo=timezone.utc)
        g_r = [rec[s["id"]].get("r") if rec[s["id"]].get("r") is not None else np.nan for s in st]
        ng = sum(1 for v in g_r if np.isfinite(v))
        res = load_result(ds)
        if res is not None:
            # rezultatele păstrate dinainte de filtrul de ecouri izolate (ex. 05.12.2026, 109,5 mm într-un punct lângă
            # Petroșani, cu 0 mm în jur): punctul primește media inelului din jur, în total și în fiecare oră
            prot = gauge_protect(slon, slat, g_r)
            nb = 0
            # întâi fiecare oră (un ecou fix poate apărea doar în câteva ore, iar totalul zilei să nu mai pară izolat:
            # 05.12.2026, 47,31° N 27,04° E: 6,2 mm într-o oră, 0–0,2 mm în jur), apoi totalul zilei
            if res["H"].ndim == 3:
                H = res["H"]
                for k in range(H.shape[0]):
                    bk = speckle_mask(H[k], prot)
                    if bk.any():
                        H[k] = ring_fill(H[k], bk); nb += int(bk.sum())
                if nb:
                    res["P"] = np.where(np.isfinite(H).all(0), H.sum(0), res["P"]).astype(np.float32)
            bad = speckle_mask(res["P"], prot)
            if bad.any():
                res["P"] = ring_fill(res["P"], bad)
                if res["H"].ndim == 3:
                    res["H"] = np.stack([ring_fill(h, bad) for h in res["H"]])
                nb += int(bad.sum())
            if nb:
                log.info("precipitații %s: %d puncte-oră izolate (ecouri fixe) înlocuite cu valoarea din jur", ds, nb)
        closed_p = now >= t0 + timedelta(days=1, minutes=20)
        R24 = rsrc = RH = None
        if closed_p and (res is None or (res["src"] == "radar-provizoriu" and ng >= MIN_ST)):
            R24, rsrc, RH = day_radar(t0)
            if not np.isfinite(R24).any():
                R24 = rsrc = RH = None
            if R24 is None and res is not None:            # orele radar au fost deja șterse: rezultatul provizoriu e câmpul radar
                R24, rsrc, RH = res["P"], res["rsrc"], res["H"]
        if R24 is not None:
            if ng >= MIN_ST:
                m, fac, n = merge_cm(R24, rsrc, slon, slat, g_r, ds)
                if m is not None:
                    res = save_result(ds, clip_ro(m), disaggregate(clip_ro(m), R24, RH), "radar+statii", rsrc, fac)
                    drop_radar_hours(t0, ds)
            elif now >= t0 + timedelta(days=2):
                # pluviometrele întârzie peste 24 h de la sfârșitul zilei: păstrez câmpul radar corectat cu ultimul factor,
                # înainte ca orele radar să depășească 48 h (se reîmbină când apar pluviometrele)
                Rp = np.where(rsrc == 1, R24 * last_f.get(1, 1.0), R24 * last_f.get(2, 1.0)).astype(np.float32)
                res = save_result(ds, clip_ro(Rp), disaggregate(clip_ro(Rp), R24, RH), "radar-provizoriu", rsrc, {})
                drop_radar_hours(t0, ds)
        if res is not None and res.get("fac"):
            last_f = res["fac"]
        if "p24" in f:
            if res is not None:                            # gridul ANM, împărțit pe ore după rezultatul păstrat
                dayP[ds] = (clip_ro(f["p24"]), disaggregate(clip_ro(f["p24"]), res["P"], res["H"]))
        elif res is not None and res["src"] == "radar+statii":
            f["p24"] = res["P"]; src["p24"] = "radar+statii"; dayP[ds] = (res["P"], res["H"])
        elif ng >= MIN_ST:
            g = ok_grid(slon, slat, g_r)
            if g is not None:
                f["p24"] = np.maximum(g, 0); src["p24"] = "statii"
        # Tmax/Tmin: extremele oficiale ANM (măsurate continuu, ziua 00–24 UTC; date zilnice opendata, validate qc = 0),
        # imediat ce ANM publică ziua; până atunci, provizoriu, extremele valorilor orare pe aceeași zi 00–24 UTC.
        # Verificat 13.12.2026 pe 10–11.12 (158 de stații): fereastra valorilor orare 01…24 UTC e singura în care nicio
        # valoare orară nu depășește maxima oficială și nu coboară sub minima oficială
        anm_t = {s["id"]: (rec[s["id"]].get("tx"), rec[s["id"]].get("tn")) for s in st}
        use_anm = sum(1 for v in anm_t.values() if v[0] is not None and v[1] is not None) >= MIN_ST
        if use_anm:
            # control: extrema oficială trebuie să cuprindă valorile orare ale aceleiași zile (măsurate de același
            # senzor); o depășire de peste 1 °C înseamnă o valoare oficială greșită → se ia extrema orară
            hrly = temp_daily(store, d, utc=True)
            td_, nbad = {}, 0
            for k, (tx_, tn_) in anm_t.items():
                hx = hrly.get(k)
                if hx is not None:
                    if tx_ is not None and hx[0] > tx_ + 1.0:
                        tx_ = hx[0]; nbad += 1
                    if tn_ is not None and hx[1] < tn_ - 1.0:
                        tn_ = hx[1]; nbad += 1
                if tx_ is not None or tn_ is not None:
                    td_[k] = (tx_, tn_)
            if nbad:
                log.warning("%s: %d extreme oficiale ANM contrazise de valorile orare (> 1 °C) — înlocuite cu extrema orară", ds, nbad)
            cal_closed = True
        else:
            td_ = temp_daily(store, d, utc=True)
            cal_closed = now >= datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(days=1, minutes=30)
        for key, col in (("tx", 0), ("tn", 1)):
            if not cal_closed:
                continue                          # ziua nu s-a încheiat: extremele nu sunt definitive
            vals = [td_[s["id"]][col] if s["id"] in td_ and td_[s["id"]][col] is not None else np.nan for s in st]
            if sum(1 for v in vals if np.isfinite(v)) < MIN_ST:
                continue
            m = rk_fit(slon, slat, sz, vals)
            if m is None:
                continue
            # metoda se alege zilnic prin validare încrucișată „lasă una afară”: kriging cu regresie sau IDW + 6,5 °C/km
            best = "rk"
            try:
                pr = rk_loo(m)
                pi, ob = idw_loo(slon, slat, vals, sz, LAPSE)
                best = "rk" if np.mean(np.abs(pr - m["v"])) <= np.mean(np.abs(pi - ob)) else "idw"
                gr = rk_grid(m, zf) if best == "rk" else idw(slon, slat, vals, zf, sz, LAPSE, maxd=1e9)
                extra = ""
                if key in f:
                    both = ro_mask() & np.isfinite(f[key]) & np.isfinite(gr)
                    extra = "; metoda aleasă față de gridul ANM: diferență medie absolută %.2f °C, medie %+.2f °C" % (
                        float(np.mean(np.abs(gr[both] - f[key][both]))), float(np.mean(gr[both] - f[key][both])))
                log.info("%s %s — validare încrucișată: kriging cu regresie %s | IDW+6,5 °C/km %s; gradient zilnic %.1f °C/km; aleasă: %s%s",
                         key, ds, stats(pr, m["v"]), stats(pi, ob), m["beta"][1], "kriging cu regresie" if best == "rk" else "IDW", extra)
            except Exception as e:
                log.info("%s %s: validarea nu a putut fi făcută (%s)", key, ds, e)
                gr = rk_grid(m, zf)
            if key not in f:
                f[key] = gr; src[key] = "anm" if use_anm else "statii"
        wd = wind_daily(store, d, closed=now >= cal_t0(d) + timedelta(days=1, hours=1))
        for key, n in (("wx", 0), ("gx", 1)):
            vals = [(wd[s["id"]][n] if s["id"] in wd and wd[s["id"]][n] is not None else np.nan) for s in st]
            if sum(1 for v in vals if np.isfinite(v)) >= MIN_ST:
                f[key] = idw(slon, slat, vals, maxd=60.0)
        closed = now >= cal_t0(d) + timedelta(days=1, hours=1)
        if wd:
            src["wx"] = src["gx"] = "statii" + ("" if closed else "-partial")
        sv = {"tx": [], "tn": [], "r": [], "wx": [], "gx": []}
        for s in st:
            r = rec[s["id"]]
            tt = td_.get(s["id"]) if cal_closed else None
            sv["tx"].append(r1(tt[0]) if tt and tt[0] is not None else None)
            sv["tn"].append(r1(tt[1]) if tt and tt[1] is not None else None)
            sv["r"].append(r1(r.get("r")))
            w = wd.get(s["id"])
            sv["wx"].append(r1(w[0], 0) if w and w[0] is not None else None)
            sv["gx"].append(r1(w[1], 0) if w and w[1] is not None else None)
        if not f and not wd:
            continue
        h = int((datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc) - run0).total_seconds() // 3600)
        e = entries.setdefault(h, {"h": h, "f": {}, "src": {}})
        e["day"] = ds; e["src"].update(src)
        for key in ("tx", "tn", "wx", "gx"):
            if key in f:
                f[key] = honor_stations(f[key], slon, slat, sv[key],
                                        lo=0 if key in ("wx", "gx") else None, label="%s %s" % (key, ds))
            e["f"][key] = clip_ro(f[key]) if key in f else np.full((CH, CW), np.nan, np.float32)
        e["f"]["p24"] = np.full((CH, CW), np.nan, np.float32)       # se completează mai jos, pe ziua calendaristică
        src.pop("p24", None)
        srcs[ds] = src; stv[ds] = sv
        log.info("%s: %s", ds, ", ".join("%s=%s" % (k, src.get(k, "–")) for k in FIELDS))
    # precipitații 24 h pe aceeași zi calendaristică ca Tmax/Tmin (00–24 în ora standard a României, UTC+2; OMM,
    # WMO-No. 100: valorile zilnice se atribuie zilei calendaristice): orele 23 UTC D−1 … 22 UTC D. Ziua D = ultimele
    # 8 ore ale zilei climatologice D−1 (06 UTC D−1 – 06 UTC D) + primele 16 ore ale zilei climatologice D; fiecare oră
    # vine din totalul zilnic validat (gridul ANM sau radar + pluviometre) împărțit pe ore după radar (Lewis et al.
    # 2018) — aceleași câmpuri ca precipitațiile de 1 h, deci suma orelor zilei = totalul afișat.
    # La stații: suma orară a pluviometrelor pe aceleași 24 de ore, doar dacă nu lipsește nicio oră.
    for d in days:
        ds = d.isoformat(); dp = (d - timedelta(days=1)).isoformat()
        t0c = cal_t0(d)
        keys = [(t0c + timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(1, 25)]
        sums = []
        for s_ in st:
            rows = store.get(s_["id"], {})
            v = [rows[k][4] if k in rows and len(rows[k]) > 4 and rows[k][4] is not None else None for k in keys]
            sums.append(float(sum(v)) if all(x is not None for x in v) else np.nan)
        P = None; how = None
        if ds in dayP and dp in dayP and dayP[ds][1].ndim == 3 and dayP[dp][1].ndim == 3:
            Hc = np.concatenate([dayP[dp][1][16:24], dayP[ds][1][0:16]])
            P = Hc.sum(0).astype(np.float32)                         # NaN unde lipsește vreo oră
            how = "ore-zi"
            if not np.isfinite(P).any():
                P = None
        if P is None and now >= t0c + timedelta(days=1, minutes=30) and sum(1 for v in sums if np.isfinite(v)) >= MIN_ST:
            g = ok_grid(slon, slat, sums)                            # provizoriu: doar pluviometrele orare
            if g is not None:
                P = np.maximum(g, 0).astype(np.float32); how = "statii"
        h = int((datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc) - run0).total_seconds() // 3600)
        if ds in stv:
            stv[ds]["r"] = [r1(v) if np.isfinite(v) else None for v in sums]
        if P is None:
            continue
        P = honor_stations(P, slon, slat, [r1(v) if np.isfinite(v) else None for v in sums], lo=0, label="p24 %s" % ds)
        e = entries.setdefault(h, {"h": h, "f": {}, "src": {}})
        e["day"] = ds
        for key in ("tx", "tn", "wx", "gx"):
            e["f"].setdefault(key, np.full((CH, CW), np.nan, np.float32))
        e["f"]["p24"] = clip_ro(P); e["src"]["p24"] = how
        srcs.setdefault(ds, {})["p24"] = how
        if ds not in stv:
            stv[ds] = {"tx": [None] * len(st), "tn": [None] * len(st), "wx": [None] * len(st), "gx": [None] * len(st),
                       "r": [r1(v) if np.isfinite(v) else None for v in sums]}
        ok = np.isfinite(sums)
        log.info("p24 %s (ziua calendaristică 00–24, UTC+2): %s; %d stații cu toate cele 24 de ore", ds,
                 "orele zilelor climatologice %s și %s" % (dp, ds) if how == "ore-zi" else "kriging din pluviometrele orare (provizoriu)",
                 int(ok.sum()))
    # observații orare: temperatura (kriging cu regresie), vântul, rafala; precipitațiile 1 h din radar
    t_end = now.replace(minute=0, second=0, microsecond=0)
    for k in range(HOURLY_H - 1, -1, -1):
        T = t_end - timedelta(hours=k)
        if T < run0:
            continue
        key = T.strftime("%Y-%m-%dT%H")
        rows = [store.get(s["id"], {}).get(key) for s in st]
        own, anm = radar_pair(T)
        D = (T - timedelta(hours=6, minutes=1)).date().isoformat()
        if store is not baza and sum(1 for x in rows if x and len(x) > 4 and x[4] is not None) < 12:      # ora nu mai are analiză cu WIS2: nu rămâne nici cea veche
            wis2.sterge_starile(os.path.join(RES_DIR, "ora_%s.npz" % T.strftime("%Y%m%d%H")))
        # ora apare pe hartă doar după ce ANM a publicat măsurătorile ei (cel puțin 20 de stații cu temperatură);
        # altfel ultima oră ar apărea goală („Nu există observații orare…”) până la rularea următoare
        if sum(1 for x in rows if x and len(x) > 2 and x[2] is not None) < 20 and D not in dayP:
            continue
        col = lambda n: [(x[n] if x and len(x) > n and x[n] is not None else np.nan) for x in rows]
        ta, ws, gs, wd = col(2), col(0), col(1), col(3)
        gs = [g if gust_ok(g, w) else np.nan for g, w in zip(gs, ws)]          # rafale imposibile (vezi gust_ok)
        h = int((T - run0).total_seconds() // 3600)
        e = entries.setdefault(h, {"h": h, "f": {}, "src": {}})
        m = rk_fit(slon, slat, sz, ta)
        if m is not None:
            try:
                pi, ob = idw_loo(slon, slat, ta, sz, LAPSE)
                use_rk = np.mean(np.abs(rk_loo(m) - m["v"])) <= np.mean(np.abs(pi - ob))
            except Exception:
                use_rk = True
            g = rk_grid(m, zf) if use_rk else idw(slon, slat, ta, zf, sz, LAPSE, maxd=1e9)
            g = honor_stations(g, slon, slat, [r1(v) for v in ta], label="t %s" % key)
            e["f"]["t"] = clip_ro(g); e["src"]["t"] = hour_src(rows)
        # precipitații 1 h: ziua încheiată și îmbinată cu pluviometrele → împărțită pe ore după radar (Lewis et al. 2018,
        # CEH-GEAR1hr); altfel radar × factorul pluviometre/radar al ultimei zile (provizoriu)
        gp = col(4)                                                   # pluviometrele, ora încheiată la T
        if D in dayP:
            hi = int(round((T - datetime.fromisoformat(D).replace(tzinfo=timezone.utc) - timedelta(hours=6)).total_seconds() / 3600)) - 1
            e["f"]["pr"] = clip_ro(dayP[D][1][hi]); e["src"]["pr"] = "radar+statii-zi"
        elif (own is not None or anm is not None) and sum(1 for v in gp if np.isfinite(v)) >= 12:
            # ca INCA (Haiden et al. 2011) / RADOLAN: radarul corectat orar cu pluviometrele, metoda aleasă prin
            # validare încrucișată (vezi hourly_qpe)
            nan = np.full(GLON.shape, np.nan, np.float32)
            o = own if own is not None else nan; a = anm if anm is not None else nan
            srcm = np.where(np.isfinite(o), 1, np.where(np.isfinite(a), 2, 0)).astype(np.uint8)
            R = np.where(srcm == 1, o, np.where(srcm == 2, a, np.nan)).astype(np.float32)
            try:
                la_fel = True
                if store is not baza:                  # și analiza de bază, ca fără WIS2: la ea se întorc produsele după oprire
                    rb = [baza.get(s["id"], {}).get(key) for s in st]; cb = lambda n: [(x[n] if x and len(x) > n and x[n] is not None else np.nan) for x in rb]
                    la_fel = np.array_equal(cb(4), gp, equal_nan=True) and np.array_equal(cb(2), ta, equal_nan=True)
                    if la_fel:                         # aceleași pluviometre: fișierul de bază este și al produselor
                        wis2.sterge_starile(os.path.join(RES_DIR, "ora_%s.npz" % key.replace("-", "").replace("T", "")))
                    else:
                        hourly_qpe(R, slon, slat, cb(4), key, T=cb(2), baza=True)
                hq = hourly_qpe(R, slon, slat, gp, key, verbose=k <= 3, T=ta, baza=la_fel)
            except Exception as ex_:
                log.warning("ora %s: îmbinarea cu pluviometrele a eșuat (%s)", key, ex_)
                hq = None
            Pm = hq[0] if hq else None
            if Pm is not None:
                e["f"]["pr"] = clip_ro(Pm); e["src"]["pr"] = "radar+statii-ora"
            else:
                e["f"]["pr"] = clip_ro(np.where(srcm == 1, o * last_f.get(1, 1.0), a * last_f.get(2, 1.0))); e["src"]["pr"] = "radar-provizoriu"
        elif own is not None or anm is not None:
            nan = np.full(GLON.shape, np.nan, np.float32)
            o = own if own is not None else nan; a = anm if anm is not None else nan
            R = np.where(np.isfinite(o), o * last_f.get(1, 1.0), a * last_f.get(2, 1.0))
            e["f"]["pr"] = clip_ro(R); e["src"]["pr"] = "radar-provizoriu"
        if "pr" in e["f"]:
            e["f"]["pr"] = clip_ro(honor_stations(e["f"]["pr"], slon, slat, [r1(v) for v in gp], lo=0))
        kmh = [v * 3.6 for v in ws]
        if sum(1 for v in kmh if np.isfinite(v)) >= MIN_ST:
            e["f"]["w"] = clip_ro(honor_stations(idw(slon, slat, kmh, maxd=60.0), slon, slat, [r1(v, 0) for v in kmh], lo=0))
            e["src"]["w"] = hour_src(rows)
            uu = [(-s_ * np.sin(np.radians(d_)) if np.isfinite(s_) and np.isfinite(d_) else np.nan) for s_, d_ in zip(ws, wd)]
            vv = [(-s_ * np.cos(np.radians(d_)) if np.isfinite(s_) and np.isfinite(d_) else np.nan) for s_, d_ in zip(ws, wd)]
            if sum(1 for v in uu if np.isfinite(v)) >= MIN_ST:
                e["f"]["u"] = clip_ro(idw(slon, slat, uu, maxd=60.0)); e["f"]["v"] = clip_ro(idw(slon, slat, vv, maxd=60.0))
        gk = [v * 3.6 for v in gs]
        if sum(1 for v in gk if np.isfinite(v)) >= MIN_ST:
            e["f"]["g"] = clip_ro(honor_stations(idw(slon, slat, gk, maxd=60.0), slon, slat, [r1(v, 0) for v in gk], lo=0))
            e["src"]["g"] = "statii"
        e["time"] = key
        sth[key] = {"t": [r1(v) for v in ta], "w": [r1(v * 3.6, 0) for v in ws], "g": [r1(v * 3.6, 0) for v in gs],
                    "wd": [r1(v, 0) for v in wd], "pr": [r1(v) for v in gp]}
    # verificare: suma orelor = totalul zilnic, pentru zilele împărțite pe ore
    for D, (P, _H) in dayP.items():
        hs = []
        t0 = datetime.fromisoformat(D).replace(tzinfo=timezone.utc) + timedelta(hours=6)
        for k in range(1, 25):
            hh = int((t0 + timedelta(hours=k) - run0).total_seconds() // 3600)
            if hh in entries and "pr" in entries[hh]["f"] and entries[hh]["src"].get("pr") == "radar+statii-zi":
                hs.append(entries[hh]["f"]["pr"])
        if len(hs) == 24:
            S24 = np.sum(hs, 0); ok = np.isfinite(S24) & np.isfinite(P)
            log.info("verificare %s: suma celor 24 de ore față de totalul zilnic — diferență maximă %.3f mm pe %d puncte",
                     D, float(np.max(np.abs(S24[ok] - P[ok]))) if ok.any() else 0.0, int(ok.sum()))
    cleanup_results(days)
    copie = reparare() if any("2026-12-18" <= ds <= "2026-12-21" for ds in stv) else {}
    for ds, z in copie.get("zile", {}).items():       # valorile zilnice pierdute la 22.12.2026: doar unde lipsesc acum
        for key in ("tx", "tn", "r"):
            if ds in stv:
                stv[ds][key] = [z[key].get(s["id"]) if v is None else v for s, v in zip(st, stv[ds][key])]
    p24_copie = {ds: q for ds, q in copie.get("p24", {}).items()
                 if ds in srcs and q["src"] == "ore-zi" and srcs[ds].get("p24") != "ore-zi"}
    for ds in p24_copie:
        srcs[ds]["p24"] = "ore-zi"
        log.info("p24 %s: harta publicată înainte de 22.12.2026, 17:20 UTC", ds)
    hours = sorted(entries)
    for h in hours:
        e = entries[h]
        if e.get("day") in p24_copie:
            e["src"]["p24"] = "ore-zi"
        out = {"h": h, "day": e.get("day"), "time": e.get("time"), "src": e["src"], "f": {}}
        for key, arr in e["f"].items():
            k0, stp, dd = enc_field(arr, STEP[key])
            out["f"][key] = {"k0": k0, "st": stp, "d": dd}
        if e.get("day") in p24_copie and "p24" in e["f"]:
            out["f"]["p24"] = p24_copie[e["day"]]["f"]
        write_js(os.path.join(tmp, "h%02d.js" % h), "ALARO_DATA", h, out)
    log.info("observații orare: %d ore (%s … %s)", len(sth), min(sth) if sth else "-", max(sth) if sth else "-")
    if not hours:
        raise RuntimeError("nu există încă date")
    with open(os.path.join(tmp, "stations.js"), "w", encoding="utf-8") as fh:
        fh.write("window.OBS_ST=" + json.dumps({"st": [[s["id"], s["name"], s["lon"], s["lat"], s["z"]] for s in st],
                                                "d": stv, "h": sth}, separators=(",", ":"), ensure_ascii=False) + ";\n")
    k0, stp, dd = enc_field(zf, 1)
    with open(os.path.join(tmp, "orog.js"), "w", encoding="utf-8") as fh:
        fh.write("window.ALARO_OROG=" + json.dumps({"w": CW, "h": CH, "k0": k0, "st": stp, "d": dd}) + ";\n")
    meta = {"format": FORMAT, "model": "anm", "run": run0.strftime("%Y%m%d%H"), "hours": hours, "pint": [[h - 1, h] for h in hours],
            "levels": [], "days": [d.isoformat() for d in days if d.isoformat() in srcs], "src": srcs,
            "grid": {"w": CW, "h": CH, "lon0": LON0, "lat0": LAT0, "dlon": DLON, "dlat": DLAT},
            "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), **({"wis2": True} if store is not baza else {})}
    sig = json.dumps([meta["days"], srcs, stv, sth], sort_keys=True)
    with open(os.path.join(tmp, "meta.js"), "w", encoding="utf-8") as fh:
        fh.write("window.ALARO_META=" + json.dumps(meta) + ";\n")
    with open(os.path.join(tmp, "runs.js"), "w", encoding="utf-8") as fh:   # pagina comună o cere; observațiile n-au rulări
        fh.write("window.ALARO_RUNS=[];\n")
    old = None
    try:
        old = open(os.path.join(DATA, "semnatura.txt"), encoding="utf-8").read()
    except Exception:
        pass
    import hashlib
    sig = hashlib.md5(sig.encode()).hexdigest()
    if old == sig and "--force" not in sys.argv:
        shutil.rmtree(tmp, ignore_errors=True)
        log.info("nimic nou")
        return
    with open(os.path.join(tmp, "semnatura.txt"), "w", encoding="utf-8") as fh:
        fh.write(sig)
    old_dir = DATA + "_vechi"
    shutil.rmtree(old_dir, ignore_errors=True)
    if os.path.isdir(DATA):
        os.rename(DATA, old_dir)
    os.rename(tmp, DATA)
    shutil.rmtree(old_dir, ignore_errors=True)
    # verificare: gridul ANM față de stații
    for s in st:
        if s["id"] == "0-20000-0-15420":
            j = int(round((s["lat"] - LAT0) / DLAT)); i = int(round((s["lon"] - LON0) / DLON))
            log.info("verificare București-Băneasa: %s", "; ".join(
                "%s tx stație %s" % (ds, stv[ds]["tx"][st.index(s)]) for ds in list(stv)[-3:]))
    log.info("gata: %d zile", len(hours))


# ---------------- publicare pe GitHub Pages (doar fișierele schimbate) ----------------
GH_API = os.environ.get("ALARO_GH_API", "https://api.github.com")
GH_CONF = os.path.join(HERE, "github.txt")
GH_MARK = os.path.join(HERE, "github_publicat.txt")


def gh_config():
    if not os.path.exists(GH_CONF):
        return None
    conf = {}
    with open(GH_CONF, encoding="utf-8-sig") as fh:
        for line in fh:
            if "=" in line:
                k, v = line.split("=", 1)
                conf[k.strip().lower()] = v.strip()
    return conf if conf.get("repo") and conf.get("token") else None


def _gh_req(conf, method, url, data=None, ok404=False):
    body = json.dumps(data).encode() if data is not None else None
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
        raise RuntimeError("GitHub %s %s -> %s %s" % (method, url.split("github.com", 1)[-1], e.code, msg))


def gh(conf, method, path, data=None, ok404=False):
    url = "%s/repos/%s%s" % (GH_API, conf["repo"], path)
    for i in range(5):
        try:
            return _gh_req(conf, method, url, data, ok404)
        except RuntimeError:
            raise
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
            if i == 4:
                raise
            log.warning("GitHub: conexiune întreruptă (%s), reîncerc...", e)
            time.sleep(5 * (i + 1))


def publish(force=False):
    from publicare import inventar, pastreaza
    conf = gh_config()
    if not conf or not os.path.exists(os.path.join(DATA, "meta.js")):
        return
    import hashlib
    files = [(n, os.path.join(HERE, n)) for n in ("index.html", "portal.html") if os.path.exists(os.path.join(HERE, n))]
    for root, _d, names in os.walk(DATA):
        for name in sorted(names):
            if name.endswith(".js"):
                full = os.path.join(root, name)
                files.append(("data/" + os.path.relpath(full, DATA).replace(os.sep, "/"), full))
    stamp = hashlib.md5(b"".join(open(p, "rb").read() for _n, p in files)).hexdigest()
    if not force and os.path.exists(GH_MARK) and open(GH_MARK, encoding="utf-8").read().strip() == stamp:
        # publicat deja — dar se verifică pe GitHub că fișierul stațiilor publicat e chiar acesta
        # (o publicare simultană a radarului l-ar fi putut înlocui cu unul vechi)
        try:
            ref = gh(conf, "GET", "/git/refs/heads/gh-pages", ok404=True)
            com = gh(conf, "GET", "/git/commits/" + ref["object"]["sha"])
            t = gh(conf, "GET", "/git/trees/%s?recursive=1" % com["tree"]["sha"])
            pub = inventar(t)
            ok_all = True
            for n_, p_ in files:
                if n_ in ("data/stations.js", "data/meta.js"):
                    d_ = open(p_, "rb").read()
                    ok_all &= pub.get(n_) == hashlib.sha1(b"blob %d\0" % len(d_) + d_).hexdigest()
            if ok_all:
                return
            log.info("pe GitHub sunt fișiere de observații mai vechi decât cele locale: republic")
        except Exception as e:
            raise RuntimeError("Nu pot verifica pagina publicată") from e
    log.info("public pe GitHub (%s)...", conf["repo"])
    first = gh(conf, "POST", "/git/blobs", {"content": "", "encoding": "utf-8"}, ok404=True)
    if first.get("_status") == 409:
        gh(conf, "PUT", "/contents/README.md", {"message": "init", "content": base64.b64encode(
            "Valori înregistrate ANM (CC BY 4.0) pentru compararea cu modelele\n".encode()).decode()})
    # gh-pages e scris și de radar_galati.py: ramura se mută doar dacă e încă la versiunea citită la început
    # (altfel cele două publicări simultane s-ar suprascrie reciproc cu fișiere vechi); la conflict se reia
    sent = 0
    nojk = gh(conf, "POST", "/git/blobs", {"content": "", "encoding": "utf-8"})["sha"]
    for attempt in range(5):
        ref = gh(conf, "GET", "/git/refs/heads/gh-pages", ok404=True)
        if ref.get("_status") == 404:
            publicat = {}
        else:
            com = gh(conf, "GET", "/git/commits/" + ref["object"]["sha"])
            publicat = inventar(gh(conf, "GET", "/git/trees/%s?recursive=1" % com["tree"]["sha"]))
        existing = set(publicat.values())
        tree = pastreaza(publicat, files, observatii=True)
        tree += [{"path": ".nojekyll", "mode": "100644", "type": "blob", "sha": nojk}]
        for path, local in files:
            data = open(local, "rb").read()
            sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            if sha not in existing:
                sha = gh(conf, "POST", "/git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"})["sha"]
                sent += 1; existing.add(sha)
            tree.append({"path": path, "mode": "100644", "type": "blob", "sha": sha})
        tsha = gh(conf, "POST", "/git/trees", {"tree": tree})["sha"]
        csha = gh(conf, "POST", "/git/commits", {"message": "observatii " + stamp[:10], "tree": tsha, "parents": []})["sha"]
        if ref.get("object"):
            cur = gh(conf, "GET", "/git/refs/heads/gh-pages", ok404=True)
            if (cur.get("object") or {}).get("sha") != ref["object"]["sha"]:
                log.info("publicare: între timp s-a publicat radarul; reiau cu versiunea nouă")
                time.sleep(2)
                continue
            gh(conf, "PATCH", "/git/refs/heads/gh-pages", {"sha": csha, "force": True})
        else:
            gh(conf, "POST", "/git/refs", {"ref": "refs/heads/gh-pages", "sha": csha})
        break
    else:
        raise RuntimeError("Conflict repetat la publicarea observațiilor")
    pg = gh(conf, "GET", "/pages", ok404=True)
    if pg.get("_status") in (403, 404):
        r = gh(conf, "POST", "/pages", {"source": {"branch": "gh-pages", "path": "/"}}, ok404=True)
        if r.get("_status"):
            log.warning("activează GitHub Pages manual: Settings > Pages > Branch: gh-pages / (root)")
    with open(GH_MARK, "w", encoding="utf-8") as fh:
        fh.write(stamp)
    owner, name = conf["repo"].split("/", 1)
    log.info("publicat: https://%s.github.io/%s/ (%d fișiere trimise)", owner.lower(), name, sent)


def main():
    # o singură rulare odată: pagina e pornită și de radar_galati.py când apare o oră nouă de la stații
    lock = os.path.join(HERE, "obs_ruleaza.txt")
    try:
        if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 20 * 60:
            log.info("o altă actualizare rulează deja; ies")
            return
        open(lock, "w").write(str(os.getpid()))
    except Exception:
        pass
    try:
        update()
        publish("--publica" in sys.argv)
    finally:
        try:
            os.remove(lock)
        except Exception:
            pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "obs_harti.log"), encoding="utf-8")]
                        + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []))
    try:
        main()
    except Exception:
        log.exception("actualizarea a eșuat")
        sys.exit(1)
