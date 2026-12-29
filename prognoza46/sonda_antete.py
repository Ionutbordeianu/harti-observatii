"""Antetele reale: calitatea OPERA (ODIM) la ACRR și RATE, valorile brute; ICON-EU: stepType, unități, geometrie, bitmap la fiecare variabilă. Numai citire."""
import bz2, datetime as dt, io, urllib.parse as P
import h5py, numpy as np, eccodes as ec
from comun import OP, CUT, ia
def at(g): return {k: (v.decode() if isinstance(v, bytes) else v.tolist() if hasattr(v, "tolist") else v) for k, v in g.attrs.items()}
for t in (dt.datetime(2026, 7, 5, 15), dt.datetime(2026, 8, 7, 12), dt.datetime(2026, 9, 20, 3), dt.datetime(2026, 9, 20, 2, 45), dt.datetime(2026, 11, 1, 6)):
    for k in ("ACRR", "RATE", "DBZH"):
        s, b = ia(OP + t.strftime("%Y/%m/%d/OPERA/COMP/") + P.quote(t.strftime("OPERA@%Y%m%dT%H%M@0@") + k + ".h5"))
        if s != 200: print("AN|", t, k, s); continue
        with h5py.File(io.BytesIO(b), "r") as f:
            g = f["dataset1/data1"]; L = []; f.visit(L.append); q = [x for x in L if "quality" in x and not x.endswith(("data", "what", "how"))]
            if t.day == 5: print("AN| structura", L); print("AN| root", at(f), at(f["what"]) if "what" in f else "", "| how", at(f["how"]) if "how" in f else "", "| ds what", at(f["dataset1/what"]) if "dataset1/what" in f else "")
            print("AN|", t, k, "what", at(g["what"]))
            r0, r1, c0, c1 = CUT; a = g["data"][r0:r1, c0:c1]; w = at(g["what"])
            for x in q:
                h = f[x]; d = h["data"]; z = d[r0:r1, c0:c1]; v, n = np.unique(z, return_counts=True); print("AN|   ", x, "what", at(h["what"]) if "what" in h else "FĂRĂ what", "how", at(h["how"]) if "how" in h else "", d.dtype, "brut min/max", np.nanmin(z), np.nanmax(z), "valori distincte", len(v), v[:6].tolist(), v[-4:].tolist())
                for nm, m in (("nodata", a == w["nodata"]), ("undetect", a == w["undetect"]), ("ploaie", (a != w["nodata"]) & (a != w["undetect"]))): m.any() and print("AN|      calitatea la", nm, int(m.sum()), "cuantile", np.nanpercentile(z[m].astype(float), [0, 5, 25, 50, 75, 95, 100]).round(3).tolist())
B = "https://data.source.coop/dynamical/dwd-icon-grib/icon-eu/regular-lat-lon/"; r = dt.datetime(2026, 7, 10, 6)
for v in ["tot_prec", "rain_con", "rain_gsp", "cape_ml", "cin_ml", "htop_con", "tqv", "clcl", "clcm", "relhum_2m", "u_10m", "v_10m"]:
    for h in (0, 1, 7, 42):
        s, b = ia("%s%s/%s/icon-eu_europe_regular-lat-lon_single-level_%s_%03d_%s.grib2.bz2" % (B, r.strftime("%Y-%m-%dT%H"), v, r.strftime("%Y%m%d%H"), h, v.upper()), 60)
        if s != 200: print("AN|", v, h, s); continue
        b = bz2.decompress(b); i = ec.codes_new_from_message(b); q = {}
        for k in ("shortName", "paramId", "discipline", "parameterCategory", "parameterNumber", "units", "stepType", "stepRange", "startStep", "endStep", "typeOfLevel", "Ni", "Nj", "latitudeOfFirstGridPointInDegrees", "longitudeOfFirstGridPointInDegrees", "latitudeOfLastGridPointInDegrees", "longitudeOfLastGridPointInDegrees", "iDirectionIncrementInDegrees", "jScansPositively", "bitmapPresent", "numberOfMissing", "numberOfValues", "bitsPerValue"):
            try: q[k] = ec.codes_get(i, k)
            except Exception as e: q[k] = type(e).__name__
        x = ec.codes_get_values(i); print("AN|", v, h, "mesaje", b.count(b"GRIB\0\0" ) , list(q.values()), "min/max", float(x.min()), float(x.max())); ec.codes_release(i)
