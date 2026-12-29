"""ICON-EU din arhiva GRIB publică (source.coop/dynamical), fereastra României, 00 și 12 UTC, pașii 0–30 h. aduna_icon_grib.py PRIMA_ZI ZILE K N DIR. Un npz pe rulare; câmpul lipsă rămâne NaN."""
import bz2, concurrent.futures as cf, datetime as dt, json, os, sys, time
import numpy as np, eccodes as ec
from comun import ia
Z0, N, K, P, D = dt.date.fromisoformat(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; os.makedirs(D, exist_ok=True); B = "https://data.source.coop/dynamical/dwd-icon-grib/icon-eu/regular-lat-lon/"
V = ["tot_prec", "rain_con", "cape_ml", "cin_ml", "htop_con", "tqv", "clcl", "clcm", "relhum_2m", "u_10m", "v_10m"]; LA, LO = (43.0, 49.0), (19.5, 30.5); oct_ = 0
def ore(x):
    """sfârșitul intervalului, în ore; ecCodes îl dă uneori în minute („60m”)"""
    x = str(x).split("-")[-1]; return int(x[:-1]) / 60 if x.endswith("m") else int(x.rstrip("h"))
def unul(a):
    r, v, h = a; s, b = ia("%s%s/%s/icon-eu_europe_regular-lat-lon_single-level_%s_%03d_%s.grib2.bz2" % (B, r.strftime("%Y-%m-%dT%H"), v, r.strftime("%Y%m%d%H"), h, v.upper()), 60)
    if s != 200: return v, h, None, s, 0
    i = ec.codes_new_from_message(bz2.decompress(b)); q = lambda k: ec.codes_get(i, k); nj, ni = q("Nj"), q("Ni"); la0, lo0 = q("latitudeOfFirstGridPointInDegrees"), (q("longitudeOfFirstGridPointInDegrees") + 180) % 360 - 180; assert q("jScansPositively") and "%d%02d" % (q("dataDate"), q("dataTime") // 100) == r.strftime("%Y%m%d%H") and ore(q("stepRange")) == h, (v, h, q("stepRange"))
    ec.codes_set(i, "missingValue", 1e20); x = ec.codes_get_values(i).reshape(nj, ni); ec.codes_release(i); x = np.where(x > 1e19, np.nan, x); j0, j1, i0, i1 = [int(round(c)) for c in ((LA[0] - la0) / .0625, (LA[1] - la0) / .0625, (LO[0] - lo0) / .0625, (LO[1] - lo0) / .0625)]
    return v, h, x[j0:j1 + 1, i0:i1 + 1].astype(np.float32), 200, len(b)
R = [dt.datetime(Z0.year, Z0.month, Z0.day) + dt.timedelta(hours=12 * k) for k in range(2 * N)][K::P]
for r in R:
    t = time.time(); O = {}; L = []
    with cf.ThreadPoolExecutor(12) as ex:
        for v, h, x, s, n in ex.map(unul, [(r, v, h) for v in V for h in range(31)]):
            oct_ += n
            if x is None: L.append((v, h, s)); continue
            O.setdefault(v, np.full((31,) + x.shape, np.nan, np.float32))[h] = x
    np.savez_compressed("%s/icon_%s.npz" % (D, r.strftime("%Y%m%d%H")), lat=LA[0] + .0625 * np.arange(97), lon=LO[0] + .0625 * np.arange(177), lipsa=json.dumps(L), **O); p = O.get("tot_prec")
    print("IG|", r.strftime("%Y%m%d%H"), "lipsă", len(L), L[:3], None if p is None else ("ploaia +30 h: medie %.2f max %.1f" % (np.nanmean(p[30]), np.nanmax(p[30])), "cel mai mare recul al cumulului %.3f" % float(np.nanmin(np.diff(p, axis=0)))), "%.0f s" % (time.time() - t), flush=True)
print("IG| transfer GB %.2f" % (oct_ / 1e9), "păstrat MB %.0f" % (sum(os.path.getsize(D + "/" + f) for f in os.listdir(D)) / 1e6))
