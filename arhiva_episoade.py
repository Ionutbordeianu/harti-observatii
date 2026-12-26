#!/usr/bin/env python3
"""Arhiva episoadelor meteorologice (experimental, 27.12.2026). Nu este chemată de niciun flux al producției și nu scrie nimic pe site.

De ce: ANM ține volumele și compozitul radar 71 h, WIS2 24–48 h, iar avertizările nowcasting numai cât sunt active. Ce nu se salvează se pierde, iar
îmbunătățirile prognozei nu mai pot fi verificate pe aceleași episoade.

Ce se adună și cum:
  mereu, fiindcă nu se poate recupera mai târziu (veghe):
    - avertizările nowcasting ANM: lista cu toate textele și poligonul, pe care ANM îl dă numai pentru ultima avertizare;
    - prognoza 0–8 h chiar așa cum a fost publicată (radar/mg_ultima.dat), la pozițiile stațiilor;
  mereu, fiindcă sunt mici (inchide): mesajele WIS2 originale, nedecodate;
  numai în ferestrele episoadelor, luate la sfârșit din ce mai ține sursa (inchide): compozitul radar ANM original (dBZ, dBR), poligoanele RDT, prognoza 0–8 h
    pe toată grila.
Episoadele se recunosc din observații și avertizări, cu pragurile din PRAG. O oră fără măsurători NU înseamnă „fără episod”: se notează separat.

Fiecare fișier are în manifest sursa, ora descărcării, mărimea și SHA-256. Valorile lipsă rămân lipsă. Numele meteorologilor din avertizări nu se păstrează."""
import collections
import gzip
import hashlib
import io
import json
import logging
import lzma
import os
import re
import struct
import sys
import tarfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import numpy as np

import wis2

log = logging.getLogger("arhiva")
UTC = timezone.utc
SITE = "https://ionutbordeianu.github.io/harti-observatii/"
ANM = "https://www.meteoromania.ro/"
RADAR = "https://opendata.meteoromania.ro/radar/COMPOSITE/"
WFS = "https://view.eumetsat.int/geoserver/wfs?service=WFS&version=1.0.0&request=GetFeature&typeName=msg_fes:rdt&outputFormat=application/json&maxFeatures=5000&CQL_FILTER="
RO = (20.2, 43.6, 29.9, 48.4)                         # dreptunghiul României (vest, sud, est, nord)
MARJA = timedelta(hours=3)                            # cât se păstrează înainte și după orele cu fenomen
PERSONALE = ("meteorologPrevizionist", "sefTura", "creatDe", "modificatDe")

# Tabelul OMM 0 20 003: codurile observatorului (0–99) și ale stației automate (100–199). Ceața trecută, trecătoare sau „aer cețos” (10, 28, 40) nu intră
COD = {
    "ceață": set(range(41, 50)) | set(range(130, 136)),
    "ploaie înghețată": {24, 48, 49, 56, 57, 66, 67, 125, 135, 147, 148, 154, 155, 156, 164, 165, 166},
    "lapoviță": {23, 68, 69, 83, 84, 167, 168},
    "ninsoare": {22, *range(70, 80), 85, 86, 87, 88, 124, 145, 146, *range(170, 179), 185, 186, 187},
    "grindină": {27, 89, 90, 96, 99, 189, 193, 196},
    "furtună": {17, 29, *range(91, 100), 126, *range(190, 197)},
}
COD["ploaie înghețată"] -= {48, 49, 135}              # ceața cu chiciură rămâne la ceață
COD["ceață"] |= {48, 49, 135}
# de la câte stații, în aceeași oră, fenomenul face episod (o singură stație poate greși); cele rare și periculoase: una
PRAG = {"ceață": 8, "ploaie înghețată": 1, "lapoviță": 2, "ninsoare": 3, "grindină": 1, "furtună": 1, "vijelie": 1, "precipitații": 8, "ploaie puternică": 1}
VIJELIE_MS = 20.0                                     # rafala orei, cel puțin 72 km/h, sub 1 500 m; pe creste vântul de 20 m/s e obișnuit
ALT_MAX = 1500.0


def ia(u, timp=60, incercari=3):
    for k in range(incercari):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=timp) as r:
                return r.read()
        except Exception as e:
            if k == incercari - 1 or getattr(e, "code", 500) in (403, 404):
                raise
            time.sleep(2 * (k + 1))


def acum():
    return datetime.now(UTC)


def eticheta(t):
    return t.strftime("%Y%m%dT%H%MZ")


class Pachet:
    """dosarul unei perioade: fișierele, manifestul lor și jurnalul lipsurilor. Un conținut deja salvat nu se scrie a doua oară"""

    def __init__(self, dosar):
        self.d = dosar; self.m = os.path.join(dosar, "manifest.json"); os.makedirs(dosar, exist_ok=True); self.M = {"fisiere": {}, "lipsuri": []}
        if os.path.exists(self.m):
            with open(self.m, encoding="utf-8") as fh:
                self.M = json.load(fh)

    def pune(self, nume, b, sursa, **alt):
        h = hashlib.sha256(b).hexdigest(); x = self.M["fisiere"].get(nume)
        if x and x["sha256"] == h:
            return False
        if x:
            raise ValueError("%s există deja, cu alt conținut" % nume)
        p = os.path.join(self.d, nume); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "wb") as fh:
            fh.write(b)
        os.replace(p + ".tmp", p); self.M["fisiere"][nume] = {"sha256": h, "octeti": len(b), "sursa": sursa, "luat": acum().strftime("%Y-%m-%dT%H:%M:%SZ"), **alt}; self.scrie(); return True

    def lipsa(self, ce, de_ce):
        self.M["lipsuri"].append({"ora": acum().strftime("%Y-%m-%dT%H:%M:%SZ"), "ce": ce, "motiv": str(de_ce)[:200]}); self.scrie()

    def scrie(self):
        with open(self.m + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(self.M, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(self.m + ".tmp", self.m)

    def verifica(self):
        """fișierele care lipsesc sau diferă de manifest"""
        rele = []
        for n, x in self.M["fisiere"].items():
            try:
                with open(os.path.join(self.d, n), "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() != x["sha256"]:
                        rele.append(n)
            except OSError:
                rele.append(n)
        return rele


# ---------------- avertizările nowcasting ----------------
def ora_anm(s):
    """ora locală din avertizare, sau None dacă nu e o oră posibilă (26.12.2026: ANM a publicat „2026-12-27T50:00”)"""
    for f in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s or "", f)
        except ValueError:
            pass
    return None


def fara_nume(b):
    """XML-ul avertizării fără numele oamenilor"""
    r = ET.fromstring(b)
    for e in r.iter():
        for k in PERSONALE:
            e.attrib.pop(k, None)
    return ET.tostring(r, encoding="utf-8", xml_declaration=True)


def avertizari(P):
    """salvează lista și poligonul, când s-au schimbat. Întoarce câte fișiere noi"""
    noi = 0
    for nume, u in (("lista", "avertizari-nowcasting-xml.php"), ("poligon", "avertizari-nowcasting-xml-gis.php")):
        try:
            b = fara_nume(ia(ANM + u, 30)); h = hashlib.sha256(b).hexdigest()
        except Exception as e:
            P.lipsa("avertizări: " + nume, e); continue
        if not any(x["sha256"] == h for n, x in P.M["fisiere"].items() if n.startswith("avertizari/" + nume)):
            r = ET.fromstring(b); rele = sum(ora_anm(e.get(k)) is None for e in r.iter("avertizare") for k in ("dataInceput", "dataSfarsit"))
            noi += P.pune("avertizari/%s_%s.xml" % (nume, acum().strftime("%Y%m%dT%H%M%SZ")), b, ANM + u, **({"ore_invalide": rele} if rele else {}))
    return noi


CUVINTE = re.compile(r"ploi|ploaie|avers|instabil|desc[aă]rc|grindin|vijel|rafal|v[aâ]nt|nins|z[aă]pad|lapovi|polei|viscol", re.I)


def ore_avertizate(L, t0, t1):
    """orele UTC din [t0, t1] cu o avertizare activă care nu e numai de ceață. L: fișierele XML. O avertizare cu ora stricată contează 3 ore de la început"""
    out = set(); loc = ZoneInfo("Europe/Bucharest")
    for b in L:
        for e in ET.fromstring(b).iter("avertizare"):
            if not CUVINTE.search(re.sub(r"ghe[tț]u[sș]\w*", "", (e.get("semnalare") or "") + " " + (e.get("fenomenAvertizat") or ""))):
                continue
            a, z = ora_anm(e.get("dataInceput")), ora_anm(e.get("dataSfarsit"))
            if a is None:
                continue
            a = a.replace(tzinfo=loc).astimezone(UTC); z = z.replace(tzinfo=loc).astimezone(UTC) if z else a + timedelta(hours=3); t = a.replace(minute=0)
            while t <= min(z, a + timedelta(hours=12)):
                if t0 <= t <= t1:
                    out.add(t.strftime("%Y-%m-%dT%H"))
                t += timedelta(hours=1)
    return sorted(out)


# ---------------- prognoza 0–8 h publicată ----------------
def citeste_rgd(b):
    b = gzip.decompress(b)
    if b[:4] != b"RGD1":
        raise ValueError("format necunoscut")
    n = struct.unpack("<I", b[4:8])[0]; H = json.loads(b[8:8 + n]); o = 8 + n; h, w = H["h"], H["w"]; R = {}
    for nm, sc in H["f"]:
        a = np.frombuffer(b, "<i2", h * w, o).reshape(h, w); o += 2 * h * w; R[nm] = (a, sc)
    return R


def js(b):
    t = b.decode("utf-8"); return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))


def prognoza(P, stare):
    """prognoza 0–8 h la pozițiile stațiilor, o dată la fiecare emitere; grila întreagă rămâne în stare["mg"] până se știe dacă e episod"""
    from evaluare import cells_radar
    try:
        ib = ia(SITE + "radar/mg_index.js?t=%d" % time.time(), 30); I = js(ib); k = I["key"]
        if k in stare["vazute"]:
            return False
        if "st" not in stare:
            stare["st"] = js(ia(SITE + "data/stations.js", 60))["st"]
        fr = js(ia(SITE + "radar/frames.js?t=%d" % time.time(), 60)); b = ia(SITE + "radar/mg_ultima.dat?t=%s" % k, 90); I2 = js(ia(SITE + "radar/mg_index.js?t=%d" % time.time(), 30))
        if I2["key"] != k:                             # s-a publicat altă prognoză între timp: valorile și indexul pot fi din emiteri diferite
            return False
        S = stare["st"]; lon, lat = np.array([s[2] for s in S], float), np.array([s[3] for s in S], float); r, c = cells_radar(lon, lat, fr); R = citeste_rgd(b); out = {}
        for nm, (a, sc) in R.items():
            if nm[0] == "q" or a.shape != (fr["ph"], fr["pw"]):
                continue
            v = a[np.clip(r, 0, a.shape[0] - 1), np.clip(c, 0, a.shape[1] - 1)]; out[nm] = [None if x <= -32767 or q < 0 else round(float(x) / sc, 3) for x, q in zip(v, r)]
    except Exception as e:
        P.lipsa("prognoza 0–8 h", e); return False
    P.pune("prognoza/statii_%s.json.xz" % k, lzma.compress(json.dumps({"emisa": I["issue"], "ids": [s[0] for s in S], "f": out, "index": I}, ensure_ascii=False, separators=(",", ":")).encode()), SITE + "radar/mg_ultima.dat")
    stare["vazute"].add(k); stare["mg"][k] = b; return True


# ---------------- WIS2, episoadele, radarul, RDT ----------------
def mesaje_wis2(P, t0, t1):
    """toate versiunile mesajelor ANM cu orele din [t0, t1], originale, într-o arhivă pe zi. Întoarce {(stația, ora): octeții ultimei versiuni}"""
    a, z = t0.strftime("%Y-%m-%dT%H"), t1.strftime("%Y-%m-%dT%H"); L = wis2.lista(time.time() + 180); cer = [(o, s, v[2], i == len(V) - 1) for (s, o), V in L.items() if a <= o <= z for i, (v, _) in enumerate(V)]

    def una(q):
        try:
            return ia(wis2.URL + urllib.parse.quote(q[2]), 30)
        except Exception as e:
            P.lipsa("WIS2 " + q[2].rsplit("/", 1)[1], e)
    with ThreadPoolExecutor(16) as ex:
        B = list(ex.map(una, cer))
    zile = collections.defaultdict(list); ult = {}
    for (o, s, k, u), b in zip(cer, B):
        if b is None:
            continue
        zile[o[:10]].append((k.rsplit("/", 1)[1], b))
        if u:
            ult[s, o] = b
    for zi, F in zile.items():
        P.pune("wis2/%s_%s.tar.xz" % (zi, eticheta(t1)), tar_xz(sorted(F)), wis2.URL + wis2.PREFIX, mesaje=len(F))
    return ult


def tar_xz(F):
    io_ = io.BytesIO()
    with tarfile.open(fileobj=io_, mode="w:xz") as t:
        for n, b in F:
            i = tarfile.TarInfo(n); i.size = len(b); t.addfile(i, io.BytesIO(b))
    return io_.getvalue()


def semne(b):
    """(fenomenele observate, ploaia orei, altitudinea) dintr-un mesaj; mulțimea goală = observat, fără fenomen; None = fenomen neraportat"""
    E = wis2.elemente(b); una = lambda d: next((v for x, v in E if x == d), None); per = None; raf = pl = None
    for d, v in E:
        if d in (4024, 4025):
            per = v
        elif d == 11041 and per == -60 and raf is None:
            raf = v
        elif d == 13011 and per == -1 and pl is None:
            pl = v
    ww = una(20003); alt = una(7030); f = None if ww is None or ww in (509, 510) else {k for k, C in COD.items() if ww in C}
    if raf is not None and raf >= VIJELIE_MS and alt is not None and alt < ALT_MAX:
        f = (f or set()) | {"vijelie"}
    if pl is not None and pl >= 0.1:
        f = (f or set()) | {"precipitații"} | ({"ploaie puternică"} if pl >= 10 else set())
    return f, pl, alt


def episoade(ult, avert=()):
    """{fenomen: [(prima oră, ultima oră, numărul maxim de stații)]} și orele fără destule observații. avert: orele UTC cu avertizare nowcasting activă"""
    N = collections.defaultdict(collections.Counter); cate = collections.Counter(); rele = 0
    for (s, o), b in ult.items():
        try:
            f, _, _ = semne(b)
        except ValueError:
            rele += 1; continue
        if f is not None:
            cate[o] += 1
            for k in f:
                N[k][o] += 1
    H = {k: {o: n for o, n in c.items() if n >= PRAG[k]} for k, c in N.items()}; H["avertizare ANM"] = {o: 1 for o in avert}; out = {}
    for k, c in H.items():
        L = []
        for o in sorted(c):
            t = datetime.strptime(o, "%Y-%m-%dT%H").replace(tzinfo=UTC)
            if L and t - L[-1][1] <= 2 * MARJA:
                L[-1][1] = t; L[-1][2] = max(L[-1][2], c[o])
            else:
                L.append([t, t, c[o]])
        if L:
            out[k] = L
    return out, sorted(o for o in {o for _, o in ult} if cate[o] < 80), rele


def ferestre(E, fara=("ceață",)):
    """perioadele de păstrat pentru radar și RDT, unite; episoadele numai de ceață nu cer radar"""
    F = sorted((a - MARJA, b + MARJA) for k, L in E.items() if k not in fara for a, b, _ in L); out = []
    for a, b in F:
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def radar(P, F, t0, t1):
    """compozitul ANM original (dBZ și dBR) din ferestre"""
    L = re.findall(r'href="(COMPOSITE_(\d{12})\d*(dBZ|dBR)\.hdf)"', ia(RADAR).decode("latin-1")); n = 0
    cer = [x for x in L for t in [datetime.strptime(x[1], "%Y%m%d%H%M").replace(tzinfo=UTC)] if t0 <= t <= t1 and any(a <= t <= b for a, b in F)]
    for zi in sorted({x[1][:8] for x in cer}):
        G = []
        for nm, _, _ in [x for x in cer if x[1][:8] == zi]:
            try:
                G.append((nm, ia(RADAR + nm, 60)))
            except Exception as e:
                P.lipsa("radar " + nm, e)
        if G:
            P.pune("radar/compozit_%s_%s.tar" % (zi, eticheta(t1)), tar(G), RADAR, cadre=len(G)); n += len(G)
    return n


def tar(F):
    io_ = io.BytesIO()
    with tarfile.open(fileobj=io_, mode="w") as t:        # HDF5-ul ANM este deja comprimat
        for n, b in F:
            i = tarfile.TarInfo(n); i.size = len(b); t.addfile(i, io.BytesIO(b))
    return io_.getvalue()


def rdt(P, F, t0, t1):
    """poligoanele furtunilor în dezvoltare (EUMETSAT, RDT) peste România, din ferestre"""
    n = 0
    for a, b in F:
        a, b = max(a, t0), min(b, t1)
        if a >= b:
            continue
        q = "time DURING %s/%s AND BBOX(the_geom,%g,%g,%g,%g)" % (a.strftime("%Y-%m-%dT%H:%M:%SZ"), b.strftime("%Y-%m-%dT%H:%M:%SZ"), *RO)
        try:
            x = ia(WFS + urllib.parse.quote(q), 120); L = json.loads(x)["features"]
        except Exception as e:
            P.lipsa("RDT %s" % eticheta(a), e); continue
        if len(L) >= 5000:
            P.lipsa("RDT %s" % eticheta(a), "răspuns tăiat la 5000 de poligoane")
        P.pune("rdt/%s_%s.json.xz" % (eticheta(a), eticheta(b)), lzma.compress(x), WFS + q, poligoane=len(L)); n += len(L)
    return n


def inchide(P, t0, t1, stare):
    """sfârșitul perioadei: WIS2, episoadele, apoi radarul, RDT și grila prognozei numai pentru ferestrele lor"""
    T = {}; c = time.time(); ult = mesaje_wis2(P, t0 - MARJA, t1); T["wis2"] = time.time() - c
    X = []
    for n in sorted(P.M["fisiere"]):
        if n.startswith("avertizari/"):
            with open(os.path.join(P.d, n), "rb") as fh:
                X.append(fh.read())
    av = ore_avertizate(X, t0 - MARJA, t1)
    E, slabe, rele = episoade(ult, av); F = ferestre(E); c = time.time(); nr = radar(P, F, t0, t1); T["radar"] = time.time() - c; c = time.time(); np_ = rdt(P, F, t0, t1); T["rdt"] = time.time() - c
    for k, b in stare["mg"].items():
        t = datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC)
        if any(a <= t + timedelta(hours=8) and t <= z for a, z in F):
            P.pune("prognoza/grila_%s.dat" % k, b, SITE + "radar/mg_ultima.dat")
    P.M["perioada"] = [eticheta(t0), eticheta(t1)]; P.M["episoade"] = {k: [[eticheta(a), eticheta(b), n] for a, b, n in L] for k, L in E.items()}
    P.M["ore_cu_prea_putine_observatii"] = slabe; P.M["mesaje_necitite"] = rele; P.M["timpi_s"] = {k: round(v, 1) for k, v in T.items()}; P.scrie()
    return {"episoade": P.M["episoade"], "cadre_radar": nr, "poligoane_rdt": np_, "timpi_s": P.M["timpi_s"]}


def din_stare(P, d, t0, t1):
    """din copia de citire a stării producției: prognozele reținute la stații (radar, drumuri, toate modelele, IMGW) și estimarea radar orară. Fișierele p_ se șterg după
       verificare, deci fără copie comparația pe aceleași perechi nu se mai poate reface. Se păstrează întregi, neschimbate"""
    import glob
    a, z = t0.strftime("%Y%m%d%H"), t1.strftime("%Y%m%d%H"); G = []
    for p in sorted(glob.glob(os.path.join(d, "drumuri_date", "evaluare", "[pn]_*.npz")) + glob.glob(os.path.join(d, "qpe", "ro_*.npz"))):
        n = os.path.basename(p)
        if n.startswith("ro_") and not a <= n[3:13] <= z:
            continue
        with open(p, "rb") as fh:
            G.append((n, fh.read()))
    if not G:
        P.lipsa("prognozele reținute", "copia stării nu le are"); return 0
    P.pune("prognoza/retinute_%s.tar" % eticheta(t1), tar(G), "memoria rulărilor (numai citită)", fisiere=len(G)); return len(G)


def marimi(P):
    d = collections.Counter(); n = collections.Counter()
    for k, x in P.M["fisiere"].items():
        g = "/".join(k.split("/")[:1]) + ("/" + k.split("/")[1].split("_")[0] if k.startswith("prognoza") else ""); d[g] += x["octeti"]; n[g] += 1
    return {k: (n[k], round(d[k] / 1e6, 3)) for k in d}


def main(dosar, minute):
    logging.basicConfig(level=logging.INFO, format="ARH| %(message)s", stream=sys.stdout)
    P = Pachet(dosar); t0 = acum(); sfarsit = time.time() + 60 * minute; stare = {"vazute": set(), "mg": {}}; pas = 0; ocupat = 0.0
    while True:
        c = time.time(); a = avertizari(P); m = prognoza(P, stare); ocupat += time.time() - c; pas += 1
        if a or m:
            log.info("%s: avertizări noi %d, prognoză nouă %s", eticheta(acum()), a, m)
        if time.time() + 300 > sfarsit:
            break
        time.sleep(max(5, 300 - (time.time() - c)))
    R = inchide(P, t0 if minute >= 60 else t0 - timedelta(hours=6), acum(), stare)
    log.info("%s", json.dumps(R, ensure_ascii=False)); log.info("mărimi (fișiere, MB): %s", json.dumps(marimi(P), ensure_ascii=False))
    log.info("pași %d, timp activ în veghe %.0f s, lipsuri %d, fișiere stricate %d", pas, ocupat, len(P.M["lipsuri"]), len(P.verifica()))
    for x in P.M["lipsuri"][:10]:
        log.info("lipsă: %s", x)


if __name__ == "__main__" and sys.argv[1] == "stare":
    P_ = Pachet(sys.argv[2]); print("ARH| fișiere din stare", din_stare(P_, sys.argv[3], acum() - timedelta(hours=float(sys.argv[4])), acum()), marimi(P_), "lipsuri", P_.M["lipsuri"], "stricate", P_.verifica())
elif __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]))
