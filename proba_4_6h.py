"""Doar citește. Prognoza 0–6 h din producție (câmpurile păstrate pentru verificare) față de aceleași câmpuri fără ALARO, pe aceleași cazuri radar."""
import collections, json, os, re, sys
import numpy as np
from datetime import timedelta
from schimb import apply_products
if os.path.exists("_produse/complet"):
    apply_products(os.path.dirname(os.path.abspath(__file__)))
import radar_galati as r
C = r.CACHE; IN = r._d2(r.INSIDE.astype(np.float32)) >= .99; V = r._sm_load_verif(); T = collections.defaultdict(list)
F = sorted(re.findall(r"sm_(\d{12})_(\d{3})\.npz", " ".join(os.listdir(C)))); print("câmpuri", len(F), F[0][0], "…", F[-1][0]); print("fișier:", np.load(os.path.join(C, "sm_%s_%s.npz" % F[0])).files)
for m, L in F:
    L = int(L); t = r.ts_time(m + "0000") + timedelta(minutes=L)
    if L < 120:
        continue
    R = r.load_comp(t.strftime("%Y%m%d%H%M"))
    if R is None:
        continue
    obs = r._d2(R[r.PSL]); d = {k: x.astype(np.float32) for k, x in np.load(os.path.join(C, "sm_%s_%03d.npz" % (m, L))).items()}
    w, src, cur = r.mg_model_weights(V, ["ALADIN", "ALARO", "ICON", "ECMWF"], r.ts_time(m + "0000")); X = {"îmbinarea din producție": d["B"], "modele calibrate (C)": d["C"]}

    def med(L_, egal=False):
        n = [x for x in L_ if "m" + x in d]; ww = [1. if egal else w(x, L) for x in n]; a = np.stack([d["m" + x] for x in n]); W = np.array(ww)[:, None, None] * np.isfinite(a); return np.where(W.sum(0) > 0, (np.nan_to_num(a) * W).sum(0) / np.maximum(W.sum(0), 1e-9), np.nan)
    X["4 modele, ultima rulare"] = med(["ALADIN", "ALARO", "ICON", "ECMWF"]); X["fără ALARO"] = med(["ALADIN", "ICON", "ECMWF"]); X["ICON + ECMWF"] = med(["ICON", "ECMWF"])
    for x in ("ALADIN", "ALARO", "ICON", "ECMWF", "ALARO IMGW"):
        if "m" + x in d:
            X["numai " + x] = d["m" + x]
    ok = IN & np.isfinite(obs) & np.logical_and.reduce([np.isfinite(x) for x in X.values()])
    if ok.sum() < 5000:
        continue
    for k, x in X.items():
        for thr in (.1, .5, 2.):
            o, f = (obs >= thr) & ok, (x >= thr) & ok; po, pf = r._boxmean(o.astype(float), 5), r._boxmean(f.astype(float), 5)
            T[L, thr, k].append([(o & f).sum(), (o & ~f).sum(), (f & ~o).sum(), ((pf - po) ** 2)[ok].sum(), (pf ** 2 + po ** 2)[ok].sum()])
print("ponderi la +300 min:", {x: round(w(x, 300), 2) for x in ("ALADIN", "ALARO", "ICON", "ECMWF")}, src)
for (L, thr, k), x in sorted(T.items(), key=lambda q: (q[0][0], q[0][1])):
    a = np.array(x, float); h, m_, f, n, dd = a.sum(0); print("F|+%d|%g|%-26s|n %d|POD %.3f|FAR %.3f|CSI %.3f|FSS %.3f|obs %d" % (L, thr, k, len(a), h / max(h + m_, 1), f / max(h + f, 1), h / max(h + m_ + f, 1), 1 - n / max(dd, 1e-9), h + m_))
print("BRUT " + json.dumps({"%d|%g|%s" % k: np.round(np.array(x, float), 1).tolist() for k, x in T.items() if k[0] in (240, 360)}, ensure_ascii=False))
