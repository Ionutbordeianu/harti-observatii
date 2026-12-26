"""Verificare numai prin citire: toate mesajele ANM aflate acum în WIS2, decodate de două ori, de wis2_parametri și de ecCodes (ECMWF), scris separat, după numele
elementelor. Apoi: acoperirea pe stații, corecțiile, sumele recalculate și buletinul ANM. Rezultatul: ACOPERIRE_WIS2.md."""
import base64
import collections
import json
import lzma
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import eccodes as ec

import wis2
import wis2_parametri as wp

SIMPLE = {"airTemperature": ("temperatura", lambda v: v - 273.15), "dewpointTemperature": ("punct_roua", lambda v: v - 273.15), "relativeHumidity": ("umiditate", float), "nonCoordinatePressure": ("presiune_statie", lambda v: v / 100),
          "pressureReducedToMeanSeaLevel": ("presiune_mare", lambda v: v / 100), "3HourPressureChange": ("tendinta_3h", lambda v: v / 100), "24HourPressureChange": ("variatie_24h", lambda v: v / 100), "characteristicOfPressureTendency": ("tendinta_cod", float),
          "horizontalVisibility": ("vizibilitate", float), "presentWeather": ("fenomen", float), "cloudCoverTotal": ("nebulozitate", float), "totalSnowDepth": ("zapada_cm", lambda v: v * 100), "stateOfGround": ("stare_sol", float)}
CU_TIMP = {("maximumWindGustSpeed", -10): "rafala_10min", ("maximumWindGustSpeed", -60): "rafala_1h", ("windSpeed", -10): "vant", ("windDirection", -10): "directie", **{("totalPrecipitationOrTotalWaterEquivalent", -h): "ploaie_%dh" % h for h in (1, 3, 6, 12, 24)},
           **{("totalSunshine", -h): "soare_%dh" % h for h in (1, 24)}, **{("globalSolarRadiationIntegratedOverPeriodSpecified", -h): "radiatie_%dh" % h for h in (1, 24)}}


def eccodes(b):
    """valorile brute, după numele elementelor; un element absent sau lipsă nu apare. Fără nicio regulă din wis2_parametri"""
    h = ec.codes_new_from_message(b); out = {}
    try:
        ec.codes_set(h, "unpack", 1); it = ec.codes_bufr_keys_iterator_new(h); per = un = None; norii = 0
        while ec.codes_bufr_keys_iterator_next(it):
            k = ec.codes_bufr_keys_iterator_get_name(it); q = re.sub(r"^#\d+#", "", k)
            if q not in SIMPLE and q not in ("timePeriod", "cloudAmount", "heightOfBaseOfCloud") and not any(q == a for a, _ in CU_TIMP):
                continue
            v = ec.codes_get(h, k)
            v = None if v in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG) else v
            if q == "timePeriod":
                per = v; un = ec.codes_get(h, k + "->units")
            elif q in SIMPLE:
                n, f = SIMPLE[q]
                if n not in out:
                    out[n] = None if v is None else f(v)
            elif q == "cloudAmount":
                out.setdefault("nori_josi_optimi", v)
            elif q == "heightOfBaseOfCloud":
                out.setdefault("baza_norilor", v)
            elif v is not None and per is not None:
                n = CU_TIMP.get((q, per))
                if n and (un == "min") == (q in ("maximumWindGustSpeed", "windSpeed", "windDirection")):
                    out.setdefault(n, v / 1000 if n.startswith("radiatie") else v)
        ec.codes_bufr_keys_iterator_delete(it)
    finally:
        ec.codes_release(h)
    return out


def acelasi(k, a, e, r):
    """a: wis2_parametri; e: ecCodes; diferența e admisă numai unde regulile o cer explicit"""
    if e is None:
        return a is None
    if a is None:
        return (k in r["respinse"] or k == "fenomen" and e in (508, 509, 510, 511) or k == "zapada_cm" and round(e) in (-1, -2) and r["zapada_text"] is not None or k == "nebulozitate" and e == 113 and r["cer_invizibil"]
                or k == "nori_josi_optimi" and e > 8 or k in ("tendinta_cod",) and e == 15 or k == "stare_sol" and e == 31 or k == "directie" and r["vant"] is None)
    return abs(a - e) < 0.006 or k.startswith("ploaie") and -.11 < e < 0 and a == 0


def main():
    P = lambda *x: print("PAR|", *x, flush=True); t = time.time(); L = wis2.lista(time.time() + 240); t1 = time.time(); K = [(s, o, i, i == len(V) - 1, v[2], e) for (s, o), V in L.items() for i, (v, e) in enumerate(V)]
    with ThreadPoolExecutor(24) as ex:
        B = list(ex.map(lambda q: wis2.ia(urllib.parse.quote(q[4]), 40), K))
    t2 = time.time(); R = {}; ver = collections.defaultdict(list); dif = collections.Counter(); comp = collections.Counter(); ex_ = {}; rele = []; resp = collections.Counter(); tp = 0.0
    for q, b in zip(K, B):
        c = time.time()
        try:
            r = wp.parametri(b)
        except ValueError as e:
            rele.append((q[4], str(e))); continue
        tp += time.time() - c; e = eccodes(b)
        for k in wp.MARIMI:
            comp[k] += 1
            if not acelasi(k, r[k], e.get(k), r):
                dif[k] += 1; ex_.setdefault(k, (q[0], q[1], r[k], e.get(k)))
        for k, v in r["respinse"].items():
            resp[k] += 1; ex_.setdefault("respins " + k, (q[0], q[1], v))
        ver[q[0], q[1]].append(r)
        if q[3]:
            R[q[0], q[1]] = r
    P("fișiere", len(K), "stații-ore", len(R), "necitite", len(rele), rele[:2], "; listarea %.1f s, descărcarea %.1f s, interpretarea %.2f s (%.2f ms pe mesaj); octeți %d" % (t1 - t, t2 - t1, tp, 1000 * tp / max(1, len(K)), sum(map(len, B))))
    P("comparații cu ecCodes", sum(comp.values()), "diferențe", dict(dif), "exemple", ex_, "respinse", dict(resp))
    mv = {k: V for k, V in ver.items() if len(V) > 1}; sch = collections.Counter(k for V in mv.values() for k in wp.MARIMI if V[0][k] != V[-1][k]); exs = [(s, o, k, V[0][k], V[-1][k]) for (s, o), V in mv.items() for k in wp.MARIMI if V[0][k] != V[-1][k]]
    P("ore cu mai multe versiuni", len(mv), "din care cu valori schimbate", sum(any(V[0][k] != V[-1][k] for k in wp.MARIMI) for V in mv.values()), "parametri schimbați", dict(sch), "exemple", exs[:8]); P("ajunse din lipsă la valoare", sum(a is None and b is not None for *_, a, b in exs), "din valoare la lipsă", sum(a is not None and b is None for *_, a, b in exs), "zero înlocuit cu altceva", [x for x in exs if x[3] == 0][:6])
    txt = collections.Counter(r["fenomen_text"] for r in R.values()); P("fenomen prezent:", dict(txt)); P("zăpadă:", dict(collections.Counter(r["zapada_text"] or ("grosime" if r["zapada_cm"] else "0 cm" if r["zapada_cm"] == 0 else "neraportat") for r in R.values()))); P("cer invizibil", sum(r["cer_invizibil"] for r in R.values()), "urme de ploaie", sum(bool(r["urme"]) for r in R.values()))
    # 508 / 509: ce mai raportează stația la aceeași oră
    P("strat discontinuu:", sorted({(nm, o) for (nm, o), r in R.items() if r["zapada_text"]})[-20:])
    P("508 pe stații", len({s for (s, o), r in R.items() if r["fenomen_text"] == "fără fenomen semnificativ"}), "509 pe stații", len({s for (s, o), r in R.items() if r["fenomen_text"] == "neobservat"}), "509 cu ploaie orară ≥0,1:", sum(r["fenomen_text"] == "neobservat" and (r["ploaie_1h"] or 0) >= .1 for r in R.values()), "508 cu ploaie orară ≥0,1:", sum(r["fenomen_text"] == "fără fenomen semnificativ" and (r["ploaie_1h"] or 0) >= .1 for r in R.values()))
    # sumele din valorile orare, față de cele raportate
    ore = sorted({o for _, o in R}); from datetime import datetime, timedelta; inapoi = lambda o, k: (datetime.strptime(o, "%Y-%m-%dT%H") - timedelta(hours=k)).strftime("%Y-%m-%dT%H")
    for h in wp.SUME:
        D = [(abs(x - r["ploaie_%dh" % h]), s, o, x, r["ploaie_%dh" % h]) for (s, o), r in R.items() if r["ploaie_%dh" % h] is not None and (x := wp.suma([(R.get((s, inapoi(o, k))) or {}).get("ploaie_1h") for k in range(h - 1, -1, -1)], h)) is not None]
        D and P("suma pe %d h: comparate %d, identice la 0,1 mm %d, peste 0,5 mm %d, cea mai mare %s" % (h, len(D), sum(x[0] < .051 for x in D), sum(x[0] > .5 for x in D), max(D)))
    pr = [r["temperatura"] is not None and r["punct_roua"] is not None and r["umiditate"] is not None and (r["umiditate"], 100 * __import__("math").exp(17.62 * r["punct_roua"] / (243.12 + r["punct_roua"]) - 17.62 * r["temperatura"] / (243.12 + r["temperatura"]))) for r in R.values()]; pr = [abs(a - b) for x in pr if x for a, b in [x]]; P("umiditatea raportată față de cea din T și Td: maxim %.1f puncte, peste 3: %d din %d" % (max(pr), sum(x > 3 for x in pr), len(pr)))
    # buletinul ANM, pe ora comună
    j = json.loads(urllib.request.urlopen(urllib.request.Request("https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii", headers={"User-Agent": "harti-observatii"}), timeout=60).read()); st = json.loads((t_ := open("data_stations.json").read())); from zoneinfo import ZoneInfo; from datetime import timezone; N = {n: s for s, n in st}; c = collections.defaultdict(list); zap = []
    for f in j["features"]:
        p = f["properties"]; m = re.match(r"(\d\d)-(\d\d)-(\d{4}).*?(\d\d):00", p["actualizat"]); s = N.get(re.sub(r"[^A-Z]", "", p["nume"].upper())); o = m and datetime(int(m[3]), int(m[2]), int(m[1]), int(m[4]), tzinfo=ZoneInfo("Europe/Bucharest")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H"); r = R.get((s, o))
        if not r:
            continue
        for k, v in (("temperatura", p["tempe"]), ("umiditate", p["umezeala"]), ("presiune_statie", (re.match(r"[\d.]+", str(p["presiunetext"])) or [None])[0]), ("presiune_mare", (re.match(r"[\d.]+", str(p["presiunetext"])) or [None])[0]), ("vant", (re.match(r"[\d.]+", str(p["vant"])) or [None])[0])):
            if r[k] is not None and re.fullmatch(r"-?[\d.]+", str(v)):
                c[k].append(abs(float(v) - r[k]))
        if p["zapada"] not in ("indisponibil", ""):
            zap.append((p["nume"], s, p["zapada"], next(((o2, R[s, o2]["zapada_cm"], R[s, o2]["zapada_text"]) for o2 in reversed(ore) if (s, o2) in R and (R[s, o2]["zapada_cm"] is not None or R[s, o2]["zapada_text"])), None)))
    P("față de buletinul ANM:", {k: "comparate %d, identice la 0,11: %d, maxim %.1f" % (len(v), sum(x < .11 for x in v), max(v)) for k, v in c.items()}); P("zăpada, buletin / ultima valoare WIS2:", zap[:30])
    S = sorted({s for s, _ in R}); T = collections.Counter(s for s, _ in R); nume = {s: n for n, s in N.items()}; so = {k: ([o for o in ore if int(o[-2:]) in H]) for k, H in {"ploaie_3h": range(0, 24, 3), "ploaie_6h": (0, 6, 12, 18), "ploaie_12h": (6, 18), "ploaie_24h": (6,), "stare_sol": (0, 6, 12, 18), "soare_24h": (0,), "radiatie_24h": (0,)}.items()}
    M = ["# Acoperirea parametrilor WIS2 pe stații", "", "Generat de `verifica_parametri.py`: %s … %s UTC, %d stații, %d stații-ore. „Așteptate”: orele la care parametrul se raportează." % (ore[0], ore[-1], len(S), len(R)), "", "## Pe parametri", "", "|Parametru|Unitate|Stații cu valori|Valori|Din mesajele așteptate|Orele|", "|---|---|---:|---:|---:|---|"]
    for k in wp.MARIMI:
        O = set(so.get(k, ore)); v = [(s, o) for (s, o), r in R.items() if r[k] is not None]; n = sum(o in O for _, o in R); hh = sorted({o[-2:] for _, o in v}); M.append("|%s|%s|%d|%d|%s|%s|" % (k, wp.UNITATI[k][0], len({s for s, _ in v}), len(v), "%d %%" % round(100 * sum(o in O for _, o in v) / n) if n else "–", "toate" if len(hh) >= 24 else ", ".join(hh)))
    M += ["", "## Pe stații", "", "Procentul mesajelor cu valoare, la orele așteptate.", "", "|Stația|Mesaje|" + "|".join(wp.MARIMI) + "|", "|---|---:|" + "---:|" * len(wp.MARIMI)]
    for s in S:
        x = []
        for k in wp.MARIMI:
            Q = [r for (a, o), r in R.items() if a == s and o in set(so.get(k, ore))]; x.append(str(round(100 * sum(r[k] is not None for r in Q) / len(Q))) if Q else "–")
        M.append("|%s %s|%d|%s|" % (s, nume.get(s, ""), T[s], "|".join(x)))
    b = base64.b64encode(lzma.compress("\n".join(M).encode() + b"\n")).decode(); [print("PARB|" + b[i:i + 3000]) for i in range(0, len(b), 3000)]; sys.exit(bool(dif) or bool(rele))


if __name__ == "__main__":
    main()
