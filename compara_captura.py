"""Doar citește. Reținerea oficială a modelelor: codul din main și cel din ramură, pe aceleași pagini reale; ALARO, ICON, ECMWF, ALADIN trebuie să fie identice."""
import glob, os, subprocess, sys, tempfile, time
import numpy as np
if len(sys.argv) > 1:
    os.chdir(sys.argv[1]); sys.path.insert(0, "."); import evaluare as e
    e.ED = sys.argv[2]; ids, lon, lat, _ = e.stations(); e.capture_models(ids, lon, lat, time.time() + 900)
    if hasattr(e, "capture_alaro_orar"):
        e.capture_alaro_orar(ids, lon, lat, time.time() + 900)
    sys.exit()
A, B = tempfile.mkdtemp(), tempfile.mkdtemp()
for p, d in (("_main", A), ("_ramura", B)):
    subprocess.run([sys.executable, os.path.abspath(__file__), p, d], check=True)
x, y = ({os.path.basename(f) for f in glob.glob(d + "/p_*")} for d in (A, B)); rau = sorted(x - y); n = 0; print("R| fișiere main", len(x), "ramură", len(y), "| numai în ramură:", sorted(y - x))
for f in sorted(x & y):
    with np.load(os.path.join(A, f)) as p, np.load(os.path.join(B, f)) as q:
        ok = all(np.array_equal(p[k], q[k], equal_nan=k in "TWGP") for k in ("ids", "vt", "lead", "pdur", "T", "W", "G", "P")); n += 1; P = p["P"]; print("R| %s %s; termene %d, cu ploaie oficială %d" % (f, "identic" if ok else "DIFERIT", len(P), np.isfinite(P).any(1).sum())); rau += [] if ok else [f]
for f in sorted(y - x):
    with np.load(os.path.join(B, f)) as q:
        print("R| %s: termene %d…%d (%d), maximul orar %.2f mm" % (f, q["lead"].min(), q["lead"].max(), len(q["lead"]), np.nanmax(q["P"]))); rau += [] if "ALARO orar" in f else [f]
print("REZULTAT captura oficială", "identică, %d fișiere" % n if not rau else "DIFERITĂ %s" % rau); sys.exit(bool(rau) or not n)
