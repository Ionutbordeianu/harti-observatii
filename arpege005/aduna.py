"""Pasul cu cheia: descarcă aceleași rulări și termene la 0,05° și 0,1°. python aduna.py <dosar> <rulări: toate | noi> [json cu ce există]. Fereastra 43–49 N, 19–31 E."""
import collections, datetime as dt, json, os, re, sys, time
from client import Client, S005, S01
D, CARE = sys.argv[1:3]; os.makedirs(D, exist_ok=True); C = Client(); P = lambda *a: print("AR|", *[C.curat(x) for x in a], flush=True); T0 = time.time()
SOL, SUS = "__GROUND_OR_WATER_SURFACE", "__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND"
V = {"tp": ("TOTAL_PRECIPITATION" + SOL, "_PT1H", None), "t2m": ("TEMPERATURE" + SUS, "", 2), "rh2m": ("RELATIVE_HUMIDITY" + SUS, "", 2), "u10": ("U_COMPONENT_OF_WIND" + SUS, "", 10), "v10": ("V_COMPONENT_OF_WIND" + SUS, "", 10), "rafala": ("WIND_SPEED_GUST" + SUS, "", 10), "presiune": ("PRESSURE__MEAN_SEA_LEVEL", "", None), "nori": ("TOTAL_CLOUD_COVER" + SOL, "", None), "cape": (None, "", None), "tip": ("PRECIPITATION_TYPE_60_MIN" + SOL, "", None), "zapada": ("TOTAL_SNOW_PRECIPITATION" + SOL, "_PT1H", None)}
CAPE = {"005": "CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY_MAX" + SOL, "01": "CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY" + SOL}
ORE = [int(x) for x in os.environ.get("ORE", "1,2,3,4,5,6,7,8,9,10,11,12").split(",")]; J = {"inceput": dt.datetime.now(dt.timezone.utc).isoformat(), "rulari": {}}; ID = {}
for s, n in ((S005, "005"), (S01, "01")):
    c, b, _ = C.cere(s, "GetCapabilities", [("language", "eng")])
    if c != 200: P("GetCapabilities", n, "cod", c, b[:200]); sys.exit(2)
    ID[n] = set(re.findall(r"<(?:\w+:)?CoverageId>([^<]+)<", b.decode())); e = sorted(i for i in ID[n] if i.startswith("TOTAL_PRECIPITATION")); P("GetCapabilities", n, len(ID[n]), "identificatori; ploaie", len(e), repr(e[:1]), repr(e[-1:]), "PT1H:", sum(i.endswith("_PT1H") for i in e))
R = sorted({m[1] for i in ID["005"] if (m := re.search(r"___(\d{4}-[^_]+Z)", i))}); R = R if CARE == "toate" else [CARE[4:]] if CARE.startswith("una:") else R[-4:]
def ia(n, z, v, h, inc=3):
    nume, per, nv = V[v]; i = (nume or CAPE[n]) + "___" + z + per; f = "%s/%s_%s_%s_%02d.grib2" % (D, z[:13].replace("-", ""), n, v, h)
    if i not in ID[n] and not os.environ.get("CERE_ORICUM"): return "absent"
    t = (dt.datetime.strptime(z, "%Y-%m-%dT%H.%M.%SZ") + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"); q = [("coverageid", i), ("subset", "time(%s)" % t), ("subset", "lat(43,49)"), ("subset", "long(19,31)"), ("format", "application/wmo-grib")] + ([("subset", "height(%d)" % nv)] if nv else [])
    c, b, _ = C.cere({"005": S005, "01": S01}[n], "GetCoverage", q, incercari=inc, termen=45)
    if c != 200 or b[:4] != b"GRIB" or b[-4:] != b"7777": return "cod %s" % c
    if C._k.encode() in b: raise RuntimeError("răspunsul conține cheia")
    open(f, "wb").write(b); return "ok"
for grup in ("ploaie", "restul"):
    for z in reversed(R):
        L = [("tp", h) for h in ORE] if grup == "ploaie" else [(v, h) for v in V if v != "tp" for h in (4, 5, 6)] if z in R[-4:] else []
        for v, h in L:
            for n in os.environ.get("REZ", "005,01").split(","):
                if time.time() - T0 > float(os.environ.get("BUGET_S", 1500)): J["rulari"].setdefault(z, {})["%s %s +%d" % (n, v, h)] = "fără timp"; continue
                J["rulari"].setdefault(z, {})["%s %s +%d" % (n, v, h)] = ia(n, z, v, h)
        L and P(grup, z, dict(collections.Counter(J["rulari"][z].values())), [k for k, x in J["rulari"][z].items() if x != "ok"][:8])
J.update(sfarsit=dt.datetime.now(dt.timezone.utc).isoformat(), cereri=C.cereri, coduri={str(k): v for k, v in C.coduri.items()}, octeti=C.octeti); json.dump(J, open(D + "/stare.json", "w"), indent=0); P("consum: cereri", C.cereri, "coduri", dict(C.coduri), "MB %.1f, %.0f s" % (C.octeti / 1e6, time.time() - T0))
