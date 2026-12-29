"""Doar citește. O rulare BOLAM (MeteoHub) la stații; plus ALARO brut (ANM). python extrage.py <indicele rulării> -> /tmp/bolam_<rulare>.json"""
import json, os, sys, urllib.request as U
import numpy as np, eccodes as ec
from datetime import datetime
G = lambda u, t=180: U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=t); H = "https://meteohub.agenziaitaliameteo.it/api/"
J = json.loads(G(H + "datasets/BOLAM/opendata").read()); J.sort(key=lambda x: str(x["date"])); print("BO| rulări la sursă:", [(x["date"], x.get("run")) for x in J]); k = int(sys.argv[1])
if k >= len(J): print("BO| fără rulare la acest indice"); sys.exit(0)
t = open("_stare/data/stations.js", encoding="utf-8").read(); ST = json.loads(t[t.index("{"):].strip().rstrip(";"))["st"]; LO = np.array([s[2] for s in ST], float); LA = np.array([s[3] for s in ST], float)
f = "/tmp/b.grb"
for inc in range(4):
    try:
        with G(H + "opendata/" + J[k]["filename"], 300) as r, open(f, "wb") as o:
            L = int(r.headers.get("Content-Length") or 0)
            while c := r.read(1 << 20): o.write(c)
        assert not L or os.path.getsize(f) == L; break
    except Exception as x: print("BO| reîncercare", repr(x)[:100])
else: sys.exit("BOLAM nu s-a descărcat")
P = {}; ix = None; run = None
with open(f, "rb") as fh:
    while (i := ec.codes_grib_new_from_file(fh)) is not None:
        q = lambda a: ec.codes_get(i, a); run = run or "%d%02d" % (q("dataDate"), q("dataTime") // 100); assert run == "%d%02d" % (q("dataDate"), q("dataTime") // 100)
        if ix is None:
            la, lo = ec.codes_get_array(i, "latitudes"), ec.codes_get_array(i, "longitudes"); lo = (lo + 180) % 360 - 180; ix = [int(np.argmin(((lo - a) * np.cos(np.radians(b))) ** 2 + (la - b) ** 2)) for a, b in zip(LO, LA)]
            print("BO| distanța până la nod, km: maxim %.1f" % (111.2 * max(np.hypot((lo[n] - a) * np.cos(np.radians(b)), la[n] - b) for n, a, b in zip(ix, LO, LA))))
        if q("shortName") == "tp":
            a, b = q("startStep"), q("endStep"); P[(a, b)] = ec.codes_get_values(i)[ix]; un = (q("units"), q("stepType"))
        ec.codes_release(i)
os.remove(f); print("BO| rularea", run, "câmpuri de ploaie", len(P), un, sorted(P)[:3], sorted(P)[-2:])
S = sorted(P); BO = np.full((72, len(ST)), np.nan)
if all(b - a == 1 for a, b in S):
    for a, b in S:
        if 1 <= b <= 72: BO[b - 1] = P[(a, b)]
elif all(a == 0 for a, b in S):
    print("BO| cumul de la începutul rulării"); C = {b: P[(a, b)] for a, b in S}; C[0] = np.zeros(len(ST))
    for b in range(1, 73):
        if b in C and b - 1 in C: BO[b - 1] = np.maximum(C[b] - C[b - 1], 0)
else: sys.exit("intervale neprevăzute: %s" % S[:6])
AL = np.full((72, len(ST)), np.nan); m = np.zeros(len(ST))
try:
    for h in range(1, 73):
        b = G("https://opendata.geo.meteoromania.ro/nwp/alaro4/alaro4_grib_%s_%02d" % (run, h)).read(); o = 0; v = None
        while (o := b.find(b"GRIB", o)) >= 0:
            L = int.from_bytes(b[o + 4:o + 7], "big"); i = ec.codes_new_from_message(b[o:o + L])
            if ec.codes_get(i, "indicatorOfParameter") == 61: v = ec.codes_get_values(i).reshape(373, 501)
            ec.codes_release(i); o += L
        x = v[np.round((LA - 37.99) / .035).astype(int), np.round((LO - 16.5) / .05).astype(int)]; s = np.maximum(x, m); AL[h - 1] = s - m; m = s
except Exception as x: print("BO| ALARO", run, repr(x)[:100])
N = lambda a: [[None if not np.isfinite(z) else round(float(z), 3) for z in y] for y in a]
json.dump({"run": run, "st": [s[0] for s in ST], "lon": LO.tolist(), "lat": LA.tolist(), "alt": [s[4] if len(s) > 4 else None for s in ST], "BOLAM": N(BO), "ALARO": N(AL)}, open("/tmp/bolam_%s.json" % run, "w")); print("BO| gata", run, "ore BOLAM", int(np.isfinite(BO).all(1).sum()), "ALARO", int(np.isfinite(AL).all(1).sum()), "medie 72 h: %.1f / %.1f mm" % (np.nansum(BO, 0).mean(), np.nansum(AL, 0).mean()))
