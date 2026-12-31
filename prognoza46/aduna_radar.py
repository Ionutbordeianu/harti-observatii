"""Radar OPERA (arhiva publică openradar-archive, CC BY 4.0): ACRR orar (adevăr + ploaia deja căzută) și RATE la emitere, −15 și −30 min.
   aduna_radar.py K N DIR — partea K din N a zilelor. Un fișier npz pe zi; termenul lipsă rămâne NaN și este numărat."""
import concurrent.futures as cf, datetime as dt, json, os, sys, urllib.parse as P
import numpy as np
from comun import OP, UTC, ZI0, ZI1, ia, opera_citeste, zile, CUT
K, N, D = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; os.makedirs(D, exist_ok=True)


def unul(a):
    k, t = a; s, b = ia(OP + t.strftime("%Y/%m/%d/OPERA/COMP/") + P.quote(t.strftime("OPERA@%Y%m%dT%H%M@0@") + k + ".h5"))
    if s != 200:
        return a, None, s
    try: return a, opera_citeste(b), s
    except Exception as e: return a, None, repr(e)[:80]


Z = [z for i, z in enumerate(zile(ZI0 - dt.timedelta(days=1), ZI1)) if i % N == K]
for z in Z:
    t0 = dt.datetime(z.year, z.month, z.day, tzinfo=UTC); q = [("ACRR", t0 + dt.timedelta(hours=h)) for h in range(24)]
    q += [("RATE", t0 + dt.timedelta(hours=h, minutes=-m)) for h in range(0, 24, 3) for m in (0, 15, 30)]
    f = (CUT[1] - CUT[0], CUT[3] - CUT[2]); AC = np.full((24,) + f, np.nan, np.float16); QA = np.zeros((24,) + f, np.uint8); RA = np.full((8, 3) + f, np.nan, np.float16); L = []
    with cf.ThreadPoolExecutor(8) as ex:
        for (k, t), r, s in ex.map(unul, q):
            if r is None: L.append([k, t.strftime("%Y%m%d%H%M"), str(s)]); continue
            if k == "ACRR": h = t.hour; AC[h] = r[0]; QA[h] = np.clip(np.nan_to_num(r[1]) * 100, 0, 100)
            else:
                e = t + dt.timedelta(minutes=(-t.minute) % 60); RA[e.hour // 3, int((e - t).total_seconds() // 900)] = r[0]
    np.savez_compressed(f"{D}/radar_{z:%Y%m%d}.npz", acrr=AC, qi=QA, rate=RA, lipsa=json.dumps(L)); w = AC[np.isfinite(AC)]
    print("RD|", z, "lipsă", len(L), L[:3], "valid %.2f" % np.isfinite(AC).mean(), "≥0,5: %.4f" % float((w >= .5).mean()) if w.size else "", "max", float(w.max()) if w.size else None, flush=True)
