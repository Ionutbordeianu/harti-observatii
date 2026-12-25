"""Doar citește. Lanțul complet ALARO la stații, pe rulările 00 UTC din 13–23.12: fișierele ANM → generatorul paginii (formatul 6 din main și formatul 7 din ramură)
   → valoarea din pagină la stație. S6 = cumulul rafinat (formatul 6), S7 = intervalul rafinat (formatul 7), C = cumulul brut."""
import base64, io, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0, "_harti")
import alaro_harti as a, evaluare as e
IDS, LON, LAT, _ = e.stations(); RUN = ["202612%02d00" % z for z in range(13, 24)]; NS = len(IDS)
ii = np.round((LON - a.FLON0) / a.FDLON).astype(int); jj = np.round((LAT - a.FLAT0) / a.FDLAT).astype(int); I0, J0 = np.round((LON - a.LON1) / a.DLON).astype(int), np.round((LAT - a.LAT1) / a.DLAT).astype(int)
S6, S7, C, V = (np.full((len(RUN), 30, NS), np.nan, np.float32) for _ in "1234"); t0 = time.time(); st = a.STEP["prectot"]; la = lambda f: np.round(f["prectot"]["v"][jj, ii] / st) * st


def ia(x):
    try:
        f = a.fetch_hour(*x); c = np.clip(f["prectot"]["v"][J0, I0], 0, None); return x[1], a.crop(a.derive(f)), c
    except Exception as er:
        return x[1], None, er


for n, run in enumerate(RUN):
    stare = None; ore = list(range(1, 31)) if run == "2026122300" else [6, 12, 18, 24, 30]
    with ThreadPoolExecutor(3) as ex:
        for h, f, c in ex.map(ia, [(run, h) for h in ore]):
            if f is None:
                print(run, h, "lipsă", str(c)[:80]); stare = None; continue
            C[n, h - 1] = c; S6[n, h - 1] = np.maximum(la(a.refine_fields({k: dict(x) for k, x in f.items()})), 0); f7 = {k: dict(x) for k, x in f.items()}; stare = a.pe_interval(stare, f7); g = a.refine_fields(f7); S7[n, h - 1] = np.maximum(la(g), 0); V[n, h - 1] = g["prectot"]["p2"] - g["prectot"]["p1"]
    print(run, "gata, %.0f s, durate %s" % (time.time() - t0, sorted({int(x) for x in np.unique(V[n][np.isfinite(V[n])])})))
f = io.BytesIO(); np.savez_compressed(f, S6=S6, S7=S7, C=C, V=V, IDS=np.array([str(x) for x in IDS]), R=np.array(RUN)); b = base64.b64encode(f.getvalue()).decode()
print("INTRARI_INCEPUT"); [print("I:" + b[k:k + 6000]) for k in range(0, len(b), 6000)]; print("INTRARI_SFARSIT")
