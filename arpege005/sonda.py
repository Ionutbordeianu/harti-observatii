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
json.dump({k: v for k, v in R.items()}, open(D + "/id.json", "w")); P("consum: cereri", C.cereri, "coduri", dict(C.coduri), "MB %.1f" % (C.octeti / 1e6)); sys.exit(0 if len(R) == 2 else 1)
