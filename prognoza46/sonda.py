"""Potrivirea în timp dintre pluviometre (GHCNh) și cumulul radar OPERA, fără nicio prognoză: corelație și concordanță la decalaje de −3…+3 h."""
import glob, io, re, sys, urllib.request as U, datetime as dt
import numpy as np, pandas as pd
sys.path.insert(0, "prognoza46"); from comun import CUT, opera_ij
B = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/"; R = {}
for p in glob.glob("date/**/radar_*.npz", recursive=True):
    a = np.load(p)["acrr"]; d = dt.datetime.strptime(p[-12:-4], "%Y%m%d")
    for h in range(24): R[d + dt.timedelta(hours=h)] = a[h]
S = []
for k in re.findall(r"<Key>([^<]+)</Key>", U.urlopen(B + "?list-type=2&max-keys=1000&prefix=hourly/access/by-year/2026/parquet/GHCNh_RO", timeout=60).read().decode()):
    d = pd.read_parquet(io.BytesIO(U.urlopen(B + k, timeout=90).read()), columns=["DATE", "LATITUDE", "LONGITUDE", "precipitation"]); d["t"] = pd.to_datetime(d.DATE); d["r"] = pd.to_numeric(d.precipitation, errors="coerce"); d = d[(d.t >= "2026-09-26") & (d.t < "2026-11-12") & d.r.notna() & (d.t.dt.minute == 0)].drop_duplicates("t")
    if len(d) < 400: continue
    j, i = opera_ij(float(d.LATITUDE.iloc[0]), float(d.LONGITUDE.iloc[0])); j, i = int(round(float(j))) - CUT[0], int(round(float(i))) - CUT[2]
    for t, r in zip(d.t.dt.to_pydatetime(), d.r):
        S.append((k.split("_")[1][-5:], t.hour, r) + tuple(float(np.nanmean(R[q][j - 1:j + 2, i - 1:i + 2])) if (q := t + dt.timedelta(hours=l)) in R else np.nan for l in range(-3, 4)))
D = pd.DataFrame(S, columns=["st", "h", "g"] + [f"r{l:+d}" for l in range(-3, 4)]); print("SD| rânduri", len(D), "stații", D.st.nunique())
for n, q in (("ore obișnuite", D.h % 6 != 0), ("00/06/12/18", D.h % 6 == 0)):
    for l in range(-3, 4):
        x = D[q & D[f"r{l:+d}"].notna()]; a, b = x.g >= .5, x[f"r{l:+d}"] >= .5; print("SD|", n, "radar la %+d h:" % l, "corelație log %.3f" % np.corrcoef(np.log1p(x.g), np.log1p(np.minimum(x[f"r{l:+d}"], 50)))[0, 1], "ambele", int((a & b).sum()), "numai pluv.", int((a & ~b).sum()), "numai radar", int((~a & b).sum()), "sumă pluv./radar %.2f" % (x.g.sum() / np.minimum(x[f"r{l:+d}"], 50).sum()))
q = D[(D.h % 6 != 0) & D["r+0"].notna()]; o = q.groupby("st").apply(lambda x: pd.Series({"n": len(x), "g": x.g.sum(), "r": np.minimum(x["r+0"], 50).sum(), "cor": np.corrcoef(np.log1p(x.g), np.log1p(x["r+0"]))[0, 1], "ambele": ((x.g >= .5) & (x["r+0"] >= .5)).sum(), "gp": (x.g >= .5).sum(), "rp": (x["r+0"] >= .5).sum()})); print("SD| pe stații\nSD| " + o.round(2).to_string().replace("\n", "\nSD| "))
