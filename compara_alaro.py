"""Doar citește. Aceleași rulări reale publicate, citite de codul din main și de ramura alaro-ploaie: ICON, ECMWF, ALADIN trebuie să fie identice; la ALARO, ora = diferența cumulului."""
import json, os, pickle, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
if len(sys.argv) > 1:
    os.chdir(sys.argv[1]); sys.path.insert(0, "."); import numpy as np, radar_galati as r, drumuri as d, instabilitate as ins
    r.CACHE = tempfile.mkdtemp(); d.rg.CACHE = r.CACHE; t = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); O = {}
    for mi in range(4):
        for k in r.sm_runs(mi, t):
            R = r._SMR[k]; nm = r.SM_MODELS[mi][0]
            for h in (1, 3, 6, 9):
                v = t + timedelta(hours=h); L = int((v - R["base"]).total_seconds() // 3600)
                O[nm, k[1], h, "radar"] = r.sm_rate(k, v - timedelta(minutes=30))
                for n in ("prectot", "lssnow"):
                    O[nm, k[1], h, "drumuri " + n] = d.m_at(k, v, n)
                O[nm, k[1], h, "instabilitate"] = ins.precip_hour(*k, v, R["base"])
            O[nm, k[1], 0, "meta"] = (R["meta"].get("format"), R["meta"]["pint"][:3])
    pickle.dump(O, open(sys.argv[2], "wb")); sys.exit()
import numpy as np
A, B = [], []
for p, o in (("_main", "a.pkl"), ("_ramura", "b.pkl")):
    subprocess.run([sys.executable, __file__, p, os.path.abspath(o)], check=True)
A, B = (pickle.load(open(x, "rb")) for x in ("a.pkl", "b.pkl")); rau = 0
print("chei egale:", A.keys() == B.keys(), len(A))
for q in sorted(A, key=str):
    a, b = A[q], B[q]
    if q[3] == "meta":
        print("R|", q[:2], a); continue
    if a is None or b is None:
        print("R|", q, a is None, b is None); rau += (a is None) != (b is None); continue
    if q[0] != "ALARO":
        e = np.array_equal(a, b, equal_nan=True); rau += not e
        if not e: print("R| DIFERIT", q, float(np.nanmax(abs(a - b))))
    else:
        print("R| %s medie main %.4f ramura %.4f; max %.2f / %.2f; negative %d" % (q, np.nanmean(a), np.nanmean(b), np.nanmax(a), np.nanmax(b), (b < 0).sum())); rau += bool((b < 0).any())
print("REZULTAT", "ICON, ECMWF, ALADIN identice" if not rau else "DIFERENȚE %d" % rau, "| câmpuri comparate în afara ALARO:", sum(q[0] != "ALARO" and q[3] != "meta" and A[q] is not None for q in A)); sys.exit(bool(rau))
