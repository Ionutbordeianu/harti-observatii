"""Pasul cu cheia: autentificarea, GetCapabilities, DescribeCoverage, GetCoverage. Scrie în ./date numai răspunsurile serverului, verificate că nu conțin cheia."""
import collections, json, os, re, sys, time
from client import Client, S005, S01
D = sys.argv[1]; os.makedirs(D, exist_ok=True); C = Client(); P = lambda *a: print("AR|", *[C.curat(x) for x in a], flush=True)
def scrie(n, b):
    if C._k and C._k.encode() in b: raise RuntimeError("răspunsul conține cheia; nu se scrie")
    open(os.path.join(D, n), "wb").write(b)
P(repr(C)); c, b, _ = C.cere(S005, "GetCapabilities", cu_cheie=False, incercari=1); P("fără cheie: cod", c, C.curat(b)[:120])
x = Client("cheie-gresita"); c, b, _ = x.cere(S005, "GetCapabilities", incercari=1); P("cu o cheie greșită: cod", c); R = {}
for s, n in ((S005, "005"), (S01, "01")):
    c, b, t = C.cere(s, "GetCapabilities", [("language", "eng")]); P("GetCapabilities", s, "cod", c, len(b), "octeți, %.1f s" % t)
    if c != 200: P("  ", b[:500]); continue
    scrie("cap_%s.xml" % n, b); ids = sorted(set(re.findall(r"<(?:\w+:)?CoverageId>([^<]+)<", b.decode()))); g = collections.defaultdict(lambda: collections.defaultdict(set)); R[n] = ids
    for i in ids:
        m = re.fullmatch(r"(.+?)___(\d{4}-\d\d-\d\dT\d\d\.\d\d\.\d\dZ)(?:_(P\w+))?", i); m and g[m[1]][m[3] or "instant"].add(m[2])
    r = sorted({z for v in g.values() for q in v.values() for z in q}); P("  acoperiri", len(ids), "| rulări", len(r), r[0], "…", r[-1], "| parametri", len(g), "| exemplu", ids[0])
    for k, v in sorted(g.items()): P("  ", n, k, {a: "%d rulări" % len(q) for a, q in sorted(v.items())})
def desc(s, n, i):
    c, b, t = C.cere(s, "DescribeCoverage", [("coverageid", i)]); 
    if c != 200: P("DescribeCoverage", n, i, "cod", c, C.curat(b)[:300]); return
    scrie("desc_%s_%s.xml" % (n, re.sub(r"\W", "_", i)), b); x = b.decode(); f = lambda p: re.findall(p, x, re.S)
    P("DescribeCoverage", n, i, "| colțuri", f(r"<gml:lowerCorner>([^<]+)")[:1], f(r"<gml:upperCorner>([^<]+)")[:1], "| axe", f(r'axisLabels="([^"]+)"')[:1], "| grila", f(r"<gml:low>([^<]+)")[:1], f(r"<gml:high>([^<]+)")[:1], "| pași", f(r"offsetVector[^>]*>([^<]+)")[:4], "| coeficienți", [q[:260] for q in f(r"coefficients>([^<]+)")[:3]], "| început/sfârșit", f(r"beginPosition>([^<]+)")[:1], f(r"endPosition>([^<]+)")[:1], "| unitate", f(r'uom code="([^"]+)"')[:2])
VREAU = ("TOTAL_PRECIPITATION", "TEMPERATURE__SPECIFIC", "RELATIVE_HUMIDITY__SPECIFIC", "U_COMPONENT_OF_WIND__SPECIFIC", "WIND_SPEED_GUST", "PRESSURE__MEAN", "TOTAL_CLOUD", "CONVECTIVE_AVAILABLE", "PRECIPITATION_TYPE", "TOTAL_SNOW", "LOW_CLOUD")
for s, n in ((S005, "005"), (S01, "01")):
    ids = R.get(n, []); r = sorted({m[1] for i in ids if (m := re.search(r"___(\d{4}-[^_]+Z)", i))}); 
    if not r: continue
    for z in VREAU:
        a = [i for i in ids if i.startswith(z) and "___" + r[-2 if len(r) > 1 else -1] in i]; a.sort(key=lambda i: (not i.endswith("PT1H"), len(i)))
        if not a: P("DescribeCoverage", n, z, "ABSENT"); continue
        desc(s, n, a[0])
# GetCoverage: aceeași rulare, aceeași fereastră, ambele rezoluții
def ultima(n):
    r = collections.Counter(m[1] for i in R.get(n, []) if (m := re.search(r"___(\d{4}-[^_]+Z)", i))); v = sorted(r); mx = max(r.values()) if r else 0; ok = [x for x in v if r[x] >= .95 * mx]; P("coverage pe ultimele rulări", n, {x: r[x] for x in v[-4:]}); return set(ok)
com = sorted(ultima("005") & ultima("01")) if len(R) == 2 else []; P("rulări complete comune:", com[-3:])
if com:
    z = com[-1]; import datetime as dt; t0 = dt.datetime.strptime(z, "%Y-%m-%dT%H.%M.%SZ")
    INST = (("TEMPERATURE__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND", 2), ("RELATIVE_HUMIDITY__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND", 2), ("U_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND", 10), ("V_COMPONENT_OF_WIND__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND", 10), ("PRESSURE__MEAN_SEA_LEVEL", None), ("TOTAL_CLOUD_COVER__GROUND_OR_WATER_SURFACE", None), ("CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY__GROUND_OR_WATER_SURFACE", None), ("PRECIPITATION_TYPE_15_MIN__GROUND_OR_WATER_SURFACE", None))
    for s, n in ((S005, "005"), (S01, "01")):
        L = [(k, h, "", hh) for k, h in INST for hh in (0, 1, 6, 12)] + [(k, None if "GUST" not in k else 10, "_PT1H", hh) for k in ("TOTAL_PRECIPITATION__GROUND_OR_WATER_SURFACE", "WIND_SPEED_GUST__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND") for hh in range(1, 13)]
        for k, nv, per, hh in L:
            i = k + "___" + z + per
            if i not in R[n]: hh in (1,) and P("  absent", n, i); continue
            q = [("coverageid", i), ("subset", "time(%s)" % (t0 + dt.timedelta(hours=hh)).strftime("%Y-%m-%dT%H:%M:%SZ")), ("subset", "lat(43,49)"), ("subset", "long(19,31)"), ("format", "application/wmo-grib")] + ([("subset", "height(%d)" % nv)] if nv else [])
            c, b, t = C.cere(s, "GetCoverage", q, incercari=2); ok = c == 200 and b[:4] == b"GRIB"; ok and scrie("%s_%s_%s_%02d.grib2" % (n, k.split("__")[0], z[:13].replace("-", ""), hh), b); (not ok or hh in (1, 6)) and P("  GetCoverage", n, k.split("__")[0], "+%d" % hh, "cod", c, len(b), "octeți %.1f s" % t, "" if ok else C.curat(b)[:220])
json.dump({k: v for k, v in R.items()}, open(D + "/id.json", "w")); P("consum: cereri", C.cereri, "coduri", dict(C.coduri), "MB %.1f" % (C.octeti / 1e6)); sys.exit(0 if len(R) == 2 else 1)
