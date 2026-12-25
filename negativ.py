"""De unde venea −170,6 mm în comparația hărților orare: python negativ.py <arbore> [<arbore> …]"""
import json, os, sys
from datetime import datetime, timedelta
import numpy as np
L = [os.path.abspath(x) for x in sys.argv[1:]]; sys.path.insert(0, L[-1]); os.chdir(L[-1]); os.environ["WIS2_MOD"] = "produse"; import radar_galati as rg, obs_harti as o, wis2
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read())); rau = 0
P = js(L[-1] + "/data/stations.js"); la, lo = np.array([x[3] for x in P["st"]], float), np.array([x[2] for x in P["st"]], float)
for d in L:
    m = js(d + "/data/meta.js"); g = m["grid"]; r0 = datetime.strptime(m["run"], "%Y%m%d%H"); jj = np.round((la - g["lat0"]) / g["dlat"]).astype(int); ii = np.round((lo - g["lon0"]) / g["dlon"]).astype(int); vechi = nou = pl = 0.0; n = lipsa = neg = 0; mn = 9e9; ex = []
    for h in m["hours"]:
        k = (r0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H"); p = d + "/data/h%02d.js" % h
        if k < "2026-12-24T03" or k not in P["h"] or not os.path.exists(p): continue
        q = json.loads(open(p).read().split("]=", 1)[1].rstrip().rstrip(";"))["f"].get("pr")
        if not q: continue
        F = (rg._unpack_med(q["d"], g["h"], g["w"]) + q["k0"]) * q["st"]; A = F[jj, ii]; a = np.array([np.nan if z is None else z for z in P["h"][k]["pr"]], float); ok = np.isfinite(a) & (np.abs(A) < 900); ms = A <= o.MISSING + .5
        vechi += A[ok].sum(); nou += A[ok & ~ms].sum(); pl += a[ok & ~ms].sum(); n += int((ok & ~ms).sum()); lipsa += int((ok & ms).sum()); neg += int(((F < 0) & (F > o.MISSING + .5)).sum()); mn = min(mn, float(F[F > o.MISSING + .5].min()))
        ex += [(k, P["st"][i][1], round(float(A[i]), 2)) for i in np.nonzero(ok & ms)[0]][:1]
    print("NEG| %s: suma veche %.1f mm = %.1f mm (%d valori reale) + %d celule fără valoare × (−99); pluviometrele în celulele reale %.1f mm; valori negative reale în toată grila: %d, minimul real %.2f; exemple %s" % (os.path.basename(d), vechi, nou, n, lipsa, pl, neg, mn, ex[:3])); rau += neg or abs(vechi - nou + 99 * lipsa) > .5
print("NEG| REZULTAT:", "PICĂ" if rau else "TOTUL TRECE"); sys.exit(bool(rau))
