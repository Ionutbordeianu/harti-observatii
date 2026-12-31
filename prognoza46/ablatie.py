"""ablatie.py PRED ABL IESIRE: varianta B, test înainte în timp, fără câte un grup de informații. POD la număr egal de alarme false cu algoritmul existent. După validare; explică, nu validează."""
import glob, sys
import numpy as np
from evalueaza import boot, tabel
G = {"complet": f"{sys.argv[1]}/**/pr_B_inainte_0.5_tot_*.npz", "fără satelit H40B": f"{sys.argv[2]}/**/pr_B_inainte_0.5_sat_[0-9]*.npz", "fără radar la emitere": f"{sys.argv[2]}/**/pr_B_inainte_0.5_or-*.npz", "fără umiditate, instabilitate, ascendență, convergență, nori": f"{sys.argv[2]}/**/pr_B_inainte_0.5_E-I-A_*.npz"}
R = ["# Ce informație contează\n", "Varianta B, înainte în timp. POD la același număr de alarme false ca algoritmul existent. „Fără ecou”: punctele fără ecou la 50 km, cu același prag. Diferențele au intervale de 95 % pe blocuri de 2 zile.\n", "|Termen|Informații|POD|Δ față de complet (pp)|POD fără ecou|Alarme fără ecou|", "|---|---|---|---|---|---|"]; T = {}; base = None
for n, g in G.items():
    P = [np.load(p) for p in sorted(glob.glob(g, recursive=True), key=lambda p: p[-6:])]; assert len(P) == 8, (n, len(P)); T[n] = {k: np.concatenate([p[k] for p in P]) for k in ("p", "ref", "y", "L", "t", "ecou")}; assert base is None or np.array_equal(base["y"], T[n]["y"]); base = base or T[n]
_, zi = np.unique([t[:8] for t in base["t"]], return_inverse=True)
for L in (4, 5, 6):
    k = base["L"] == L; o = base["y"][k] >= .5; fe = base["ecou"][k] > 50; nf = int(((base["ref"][k] >= .5) & ~o).sum()); c = None
    for n, D in T.items():
        p = D["p"][k].astype(float); f = p > np.sort(p[~o])[::-1][nf]; t = tabel(o, f, zi[k], zi.max() + 1); s = (f & o).sum() / o.sum()
        d = "" if c is None else f"{100 * (s - c[1]):+.1f} [{100 * boot(c[0], t)['POD'][0]:+.1f}; {100 * boot(c[0], t)['POD'][1]:+.1f}]"; c = c or (t, s); R.append(f"|+{L} h|{n}|{s:.3f}|{d}|{(f & o & fe).sum() / (o & fe).sum():.3f}|{(f & ~o & fe).sum()}|")
open(f"{sys.argv[3]}/ABLATIE.md", "w", encoding="utf-8").write("\n".join(R) + "\n"); print("\n".join("DG| " + l for l in R))
