"""diagnostic.py PRED TR IESIRE. Analize făcute DUPĂ validare; explică rezultatul, nu îl schimbă și nu intră în verdict.
   1. POD la număr egal de alarme false (pragul fiecărui algoritm ales pe validare, deci optimist pentru toate la fel);
   2. pe blocuri: unde apar alarmele în plus; 3. pluviometre numai la stațiile concordante cu radarul (corelație ≥ 0,4, fără nicio prognoză)."""
import datetime as dt, glob, io, re, sys, urllib.request as U
import numpy as np, pandas as pd
from evalueaza import boot, scor, tabel
PR, TR, IES = sys.argv[1:4]; R = ["# Diagnostic după validare\n", "Făcut după ce rezultatele erau cunoscute. Explică, nu validează.\n"]
def inc(te):
    P = [np.load(p) for p in sorted(glob.glob(f"{PR}/**/pr_{te}_[0-9][0-9].npz", recursive=True))]; D = {k: np.concatenate([p[k] for p in P]) for k in ("p", "da", "ref", "brut", "y", "L", "t", "pct", "ecou")}; D["bloc"] = np.concatenate([np.full(p["p"].size, i) for i, p in enumerate(P)]); return D
A = {t: inc(t) for t in ("A_inainte_0.5_tot", "B_inainte_0.5_tot", "A_blocuri_0.5_tot", "B_blocuri_0.5_tot")}
R += ["## POD la același număr de alarme false ca algoritmul existent\n", "|Test|Termen|Alarme false|Existent|Modele brute|Nou|Δ nou (pp, 95 %)|", "|---|---|---|---|---|---|---|"]
for te, D in A.items():
    _, zi = np.unique([t[:8] for t in D["t"]], return_inverse=True)
    for L in (4, 5, 6):
        k = D["L"] == L; o = D["y"][k] >= .5; r = D["ref"][k] >= .5; n = int((r & ~o).sum()); f = {}
        for a in ("brut", "p"): x = np.nan_to_num(D[a][k].astype(float), nan=-1); q = np.sort(x[~o])[::-1]; f[a] = x > q[n]
        T = [tabel(o, z, zi[k], zi.max() + 1) for z in (r, f["p"])]; b = boot(*T)["POD"]; s = lambda z: (z & o).sum() / o.sum()
        R.append(f"|{te[:-8]}|+{L} h|{n}|{s(r):.3f}|{s(f['brut']):.3f}|{s(f['p']):.3f}|{100 * (s(f['p']) - s(r)):+.1f} [{100 * b[0]:+.1f}; {100 * b[1]:+.1f}]|")
R += ["\n## Pe blocuri, +4…+6 h împreună\n", "|Test|Bloc|Prima zi|Lovituri existent → nou|Alarme false existent → nou|", "|---|---|---|---|---|"]
for te in ("A_inainte_0.5_tot", "B_inainte_0.5_tot"):
    D = A[te]
    for i in np.unique(D["bloc"]): k = D["bloc"] == i; o = D["y"][k] >= .5; r = D["ref"][k] >= .5; d = D["da"][k]; R.append(f"|{te[:-8]}|{i}|{min(D['t'][k])[:8]}|{(r & o).sum()} → {(d & o).sum()}|{(r & ~o).sum()} → {(d & ~o).sum()}|")
# pluviometre concordante
F = sorted(glob.glob(f"{TR}/**/tr_*.npz", recursive=True)); z = np.load(F[0]); PLA, PLO = z["pla"], z["plo"]; Y = {}
for p in F:
    q = np.load(p); tt = q["t"]; yy = q["Y"][:, :, 0]
    for i, t in enumerate(tt):
        for l, L in enumerate(q["term"]): Y[(dt.datetime.strptime(t, "%Y%m%d%H") + dt.timedelta(hours=int(L))).strftime("%Y%m%d%H")] = yy[i, l]
B = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/"; G = {}; toate = 0
for c in re.findall(r"<Key>([^<]+)</Key>", U.urlopen(B + "?list-type=2&max-keys=1000&prefix=hourly/access/by-year/2026/parquet/GHCNh_RO", timeout=60).read().decode()):
    d = pd.read_parquet(io.BytesIO(U.urlopen(B + c, timeout=90).read()), columns=["DATE", "LATITUDE", "LONGITUDE", "precipitation"]); d["t"] = pd.to_datetime(d.DATE); d["r"] = pd.to_numeric(d.precipitation, errors="coerce"); d = d[(d.t >= "2026-09-26") & (d.t < "2026-11-12") & d.r.notna() & (d.t.dt.minute == 0)].drop_duplicates("t")
    if len(d) < 400: continue
    la, lo = float(d.LATITUDE.iloc[0]), float(d.LONGITUDE.iloc[0]); q = np.hypot((PLA - la) * 111.2, (PLO - lo) * 111.2 * np.cos(np.radians(la))); i = int(np.argmin(q))
    if q[i] > 8: continue
    g = {t.strftime("%Y%m%d%H"): r for t, r in zip(d.t, d.r) if t.hour % 6}; a = np.array([(r, Y[t][i]) for t, r in g.items() if t in Y and np.isfinite(Y[t][i])]); toate += 1
    if len(a) > 200 and a[:, 1].max() > .5 and np.corrcoef(np.log1p(a.T))[0, 1] >= .4: G[i] = g
R += [f"\n## Pluviometre: {len(G)} stații concordante cu radarul din {toate}\n", "Restul nu se potrivesc nici cu radarul observat, deci nu pot judeca o prognoză orară.\n", "|Test|Termen|POD existent → nou|Δ (pp, 95 %)|Alarme false|CSI|", "|---|---|---|---|---|---|"]
for te, D in A.items():
    k = np.isin(D["pct"], list(G)); D = {a: b[k] for a, b in D.items()}; v = np.array([G[int(p)].get((dt.datetime.strptime(t, "%Y%m%d%H") + dt.timedelta(hours=int(L))).strftime("%Y%m%d%H"), np.nan) for p, t, L in zip(D["pct"], D["t"], D["L"])]); _, zi = np.unique([t[:8] for t in D["t"]], return_inverse=True)
    for n, ls in (("+4 h", (4,)), ("+5 h", (5,)), ("+6 h", (6,)), ("+4…+6 h", (4, 5, 6))):
        q = np.isfinite(v) & np.isin(D["L"], ls); o = v[q] >= .5; a, b = tabel(o, D["ref"][q] >= .5, zi[q], zi.max() + 1), tabel(o, D["da"][q], zi[q], zi.max() + 1); w = boot(a, b); x, y = scor(*a.sum(0)), scor(*b.sum(0))
        R.append(f"|{te[:-8]}|{n}|{x['POD']:.3f} → {y['POD']:.3f}|{100 * (y['POD'] - x['POD']):+.1f} [{100 * w['POD'][0]:+.1f}; {100 * w['POD'][1]:+.1f}]|{int(a.sum(0)[2])} → {int(b.sum(0)[2])}|{x['CSI']:.3f} → {y['CSI']:.3f}|")
open(f"{IES}/DIAGNOSTIC.md", "w", encoding="utf-8").write("\n".join(R) + "\n"); print("\n".join("DG| " + l for l in R))
