"""pluviometre.py PRED TR IESIRE: a doua verificare, față de pluviometre independente de radar (NOAA GHCNh, rapoarte orare SYNOP/METAR).
   Numai stații cu cel puțin 400 de rapoarte orare; fără orele 00, 06, 12, 18 UTC, unde cumulul poate fi pe 6 ore."""
import csv, datetime as dt, glob, io, re, sys, urllib.request as U
import numpy as np, pandas as pd
from evalueaza import scor, tabel, boot
PR, TR, IES = sys.argv[1], sys.argv[2], sys.argv[3]; B = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/"
z = np.load(sorted(glob.glob(f"{TR}/**/tr_*.npz", recursive=True))[0]); PLA, PLO = z["pla"], z["plo"]; G = {}; loc = {}
for k in re.findall(r"<Key>([^<]+)</Key>", U.urlopen(B + "?list-type=2&max-keys=1000&prefix=hourly/access/by-year/2026/parquet/GHCNh_RO", timeout=60).read().decode()):
    d = pd.read_parquet(io.BytesIO(U.urlopen(B + k, timeout=90).read()), columns=["DATE", "LATITUDE", "LONGITUDE", "precipitation"]); d["t"] = pd.to_datetime(d.DATE); d["r"] = pd.to_numeric(d.precipitation, errors="coerce"); d = d[(d.t >= "2026-09-26") & (d.t < "2026-11-12") & d.r.notna() & (d.t.dt.minute == 0)].drop_duplicates("t")
    if len(d) < 400: continue
    la, lo = float(d.LATITUDE.iloc[0]), float(d.LONGITUDE.iloc[0]); q = np.hypot((PLA - la) * 111.2, (PLO - lo) * 111.2 * np.cos(np.radians(la))); i = int(np.argmin(q))
    if q[i] > 8: continue
    loc[i] = k.split("_")[1]; G[i] = {t.strftime("%Y%m%d%H"): r for t, r in zip(d.t, d.r) if t.hour % 6}
print("PV| stații", len(G)); W = csv.writer(open(f"{IES}/pluviometre.csv", "w", newline="")); W.writerow("test,varianta,termen,algoritm,statii,lovituri,ratari,alarme_false,corecte_uscate,POD,FAR,CSI,ETS,BIAS,dPOD,dPOD_lo,dPOD_hi,d_alarme,d_alarme_lo,d_alarme_hi".split(","))
R = ["|Test|Termen|Algoritm|Lovituri|Ratări|Alarme false|POD|FAR|CSI|ETS|", "|" + "---|" * 10]
for te in ("A_inainte_0.5_tot", "B_inainte_0.5_tot", "A_blocuri_0.5_tot", "B_blocuri_0.5_tot"):
    P = [np.load(p) for p in sorted(glob.glob(f"{PR}/**/pr_{te}_[0-9][0-9].npz", recursive=True))]
    if not P: continue
    D = {k: np.concatenate([p[k] for p in P]) for k in ("pct", "t", "L", "ref", "da", "y")}; k = np.isin(D["pct"], list(G)); D = {a: b[k] for a, b in D.items()}
    v = np.array([G[int(p)].get((dt.datetime.strptime(t, "%Y%m%d%H") + dt.timedelta(hours=int(L))).strftime("%Y%m%d%H"), np.nan) for p, t, L in zip(D["pct"], D["t"], D["L"])]); ok = np.isfinite(v); _, zi = np.unique([t[:8] for t in D["t"]], return_inverse=True); nz = zi.max() + 1
    if te == "A_inainte_0.5_tot": print("PV| pluviometru / radar, sume pe aceleași ore: %.2f; ploaie la ambele %d, numai pluviometru %d, numai radar %d" % (v[ok].sum() / D["y"][ok].sum(), ((v >= .5) & (D["y"] >= .5))[ok].sum(), ((v >= .5) & (D["y"] < .5))[ok].sum(), ((v < .5) & (D["y"] >= .5))[ok].sum()))
    for L in (4, 5, 6):
        q = ok & (D["L"] == L); o = v[q] >= .5; T = {"existent": tabel(o, D["ref"][q] >= .5, zi[q], nz), "nou": tabel(o, D["da"][q], zi[q], nz)}; b = boot(T["existent"], T["nou"])
        for n, t in T.items():
            s = t.sum(0); c = scor(*s); ex = ["%.4f" % (c["POD"] - scor(*T["existent"].sum(0))["POD"])] + ["%.4f" % x for x in b["POD"]] + [int(s[2] - T["existent"].sum(0)[2])] + [int(x) for x in b["alarme"]] if n == "nou" else [""] * 6
            W.writerow([te.split("_")[1], te[0], L, n, len(G)] + s.astype(int).tolist() + ["%.4f" % c[a] for a in ("POD", "FAR", "CSI", "ETS", "BIAS")] + ex); R.append(f"|{te[:-8]}|+{L} h|{n}|{int(s[0])}|{int(s[1])}|{int(s[2])}|" + "|".join("%.3f" % c[a] for a in ("POD", "FAR", "CSI", "ETS")) + "|"); print("PV|", R[-1], ex)
open(f"{IES}/PLUVIOMETRE.md", "w", encoding="utf-8").write(f"# Verificarea la {len(G)} pluviometre\n\n" + "\n".join(R) + "\n")
