"""Doar citește: ce date independente există pentru validare și cât păstrează ANM volumele radar"""
import collections, json, re, sys, time, urllib.request
sys.path.insert(0, sys.argv[1]); import radar_galati as rg, wis2
g = lambda u, t=60: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii"}), timeout=t).read()
for c in rg.RCODES:
    k = sorted(rg.listing(c)); print("SON|", c, len(k), "volume", k[0][:12], "…", k[-1][:12])
try:
    x = json.loads(g("https://aviationweather.gov/api/data/metar?format=json&hours=60&ids=LROP,LRBS,LRCK,LRTR,LRAR,LROD,LRSM,LRBM,LRCL,LRTM,LRSB,LRSV,LRBC,LRIA,LRTC,LRCV,LRBV,LUKK,LBBG,LBWN,LHDC,LHBP,LYBE")); C = collections.Counter(m["icaoId"] for m in x); print("SON| METAR", dict(C)); print("SON|  ", [m["rawOb"] for m in x if re.search(r" [-+]?(SH)?(RA|DZ|SN)", m["rawOb"])][:6])
except Exception as e: print("SON| METAR", e)
U = wis2.URL
for ct in ("md-meteo", "md-shm", "bg-nimh", "bg-meteo", "hu-met", "hu-omsz", "rs-hidmet", "rs-rhmz", "ua-uhmc", "ua-meteo", "ro-meteoromania"): pass
P = collections.OrderedDict(); r = g(U + "?list-type=2&delimiter=/&prefix=data/&max-keys=1000").decode(); L = re.findall(r"<Prefix>data/([^<]+)/</Prefix>", r); print("SON| centre WIS2 în cache:", len(L), [x for x in L if re.match(r"(md|bg|hu|rs|ua|tr|sk|pl|at|hr|me|mk|gr|int|de)-", x)])
for c in [x for x in L if re.match(r"(md|bg|hu|rs|ua)-", x)]:
    tok = ""; n = 0; fam = collections.Counter(); ex = {}
    while n < 30:
        r = g(U + "?list-type=2&max-keys=1000&prefix=data/%s/" % c + ("&continuation-token=" + urllib.parse.quote(tok, safe="") if tok else "")).decode(); K = re.findall(r"<Key>([^<]+)</Key>", r)
        for k in K: d = "/".join(k.split("/")[:-1]); fam[d] += 1; ex[d] = k.rsplit("/", 1)[1]
        n += 1; m = re.search(r"<NextContinuationToken>([^<]+)<", r)
        if not m: break
        tok = m[1]
    for d, z in fam.most_common(8): print("SON|", d, z, ex[d])
