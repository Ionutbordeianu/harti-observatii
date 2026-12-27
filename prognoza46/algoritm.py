"""Algoritmul experimental pentru +4…+6 h: consens cu ponderi dinamice, ramură separată pentru formarea fără ecou, prag fixat numai pe calibrare."""
import numpy as np
from scipy.special import expit, logit
PRAG_MM = 0.5; FARA_ECOU_KM = 50.0; MARJA = 0.85; ZILE_PRIC = 5.0; TALG = (4, 5, 6)
clip = lambda p: np.clip(p, 1e-4, 1 - 1e-4)


def consens(X, nume, Y, t_ore, prag=PRAG_MM):
    """[emitere, termen, punct, 2]: media ponderată a fracțiilor modelelor și abaterea lor. Ponderea = 1/Brier pe ultimele 5 zile, numai din ore
       încheiate până la emitere (t_j + L ≤ t_k). Y: [emitere, termen, punct] mm; NaN = necunoscut"""
    c = [nume.index(k + l + "_fr") for k in "AIE" for l in "01"]; F = X[..., c].astype(np.float32); n, nl, _, m = F.shape; o = np.full(F.shape[:3] + (2,), np.nan, np.float32)
    ok = np.isfinite(Y); E = np.full((n, nl, m), np.nan)
    for k in range(n):
        for l in range(nl):
            e = (F[k, l] - np.where(ok[k, l], Y[k, l] >= prag, np.nan)[:, None]) ** 2; v = np.isfinite(e); E[k, l] = np.where(v.sum(0) > 200, np.where(v, e, 0).sum(0) / np.maximum(v.sum(0), 1), np.nan)
    for k in range(n):
        for l, L in enumerate(TALG):
            j = np.where((t_ore + L <= t_ore[k]) & (t_ore >= t_ore[k] - 24 * ZILE_PRIC))[0]; b = np.full(m, np.nan)
            if j.size >= 8:
                q = E[j, l]; b = np.where(np.isfinite(q).sum(0) >= 8, np.nansum(q, 0) / np.maximum(np.isfinite(q).sum(0), 1), np.nan)
            w = np.where(np.isfinite(b), 1 / np.maximum(b, 1e-3), np.nan); w = np.where(np.isfinite(w), w, np.nanmean(w)) if np.isfinite(w).any() else np.ones(m)
            f = F[k, l]; v = np.isfinite(f); s = (v * w).sum(1); a = np.where(s > 0, (np.where(v, f, 0) * w).sum(1) / np.maximum(s, 1e-9), np.nan); o[k, l, :, 0] = a
            o[k, l, :, 1] = np.where(s > 0, np.sqrt((np.where(v, (f - a[:, None]) ** 2, 0) * w).sum(1) / np.maximum(s, 1e-9)), np.nan)
    return o


class Logistic:
    """regresie logistică L2 pe trăsături transformate; lipsa = mediana calibrării + indicator"""
    def tr(s, X):
        X = X.astype(np.float32).copy(); X[:, s.lg] = np.sign(X[:, s.lg]) * np.log1p(np.abs(X[:, s.lg]) * s.sc); m = np.isnan(X); X = np.where(m, s.med, X); X = np.clip((X - s.mu) / s.sd, -5, 5); return np.hstack([X, m[:, s.ind], X[:, s.k0:s.k0 + 1] * X])

    def fit(s, X, y, nume):
        from sklearn.linear_model import LogisticRegression
        s.lg = np.array([i for i, n in enumerate(nume) if n.split("_")[-1] in ("p0", "p3", "mx", "sh", "cape", "m", "am", "m2", "km")]); s.sc = 10.0; Z = X.astype(np.float32).copy(); Z[:, s.lg] = np.sign(Z[:, s.lg]) * np.log1p(np.abs(Z[:, s.lg]) * s.sc)
        s.med = np.nan_to_num(np.nanmedian(Z, 0)); m = np.isnan(Z); s.ind = np.where((m.mean(0) > .01) & (m.mean(0) < .99))[0]; Z = np.where(m, s.med, Z); s.mu = Z.mean(0); s.sd = np.maximum(Z.std(0), 1e-3); s.k0 = nume.index("consens")
        s.m = LogisticRegression(C=0.003, max_iter=300).fit(s.tr(X), y); return s

    def p(s, X): return s.m.predict_proba(s.tr(X))[:, 1]


class Arbori:
    """arbori cu gradient; coloanele aproape goale în calibrare sunt scoase"""
    def fit(s, X, y):
        from sklearn.ensemble import HistGradientBoostingClassifier as G
        s.k = np.isfinite(X).mean(0) > 0.05; s.m = G(max_iter=200, learning_rate=0.05, max_leaf_nodes=12, min_samples_leaf=500, l2_regularization=20.0, max_features=0.3, early_stopping=False, random_state=46).fit(X[:, s.k], y); return s

    def p(s, X): return s.m.predict_proba(X[:, s.k])[:, 1]


class Prognoza46:
    def fit(s, X, y, zi, nume):
        e = X[:, nume.index("ecou_km")]; s.nume = nume; s.G = (Logistic().fit(X, y, nume), Arbori().fit(X, y)); s.R = {}
        for r, k in (("fara", e > FARA_ECOU_KM), ("cu", ~(e > FARA_ECOU_KM))):
            z = np.unique(zi[k & (y > 0)]).size
            if z >= 5 and (y[k] > 0).sum() >= 300: s.R[r] = (Logistic().fit(X[k], y[k], nume), Arbori().fit(X[k], y[k]))
        return s

    def p(s, X):
        f = lambda M, Z: (logit(clip(M[0].p(Z))) + logit(clip(M[1].p(Z)))) / 2
        o = f(s.G, X); e = X[:, s.nume.index("ecou_km")]
        for r, k in (("fara", e > FARA_ECOU_KM), ("cu", ~(e > FARA_ECOU_KM))):
            if r in s.R and k.any(): o[k] = (o[k] + f(s.R[r], X[k])) / 2
        return expit(o)


def prag(p, y, fa_max):
    """cel mai mic prag la care numărul alarmelor false (p ≥ prag, fără ploaie) este ≤ fa_max"""
    q = np.sort(p[~y])[::-1]; n = int(np.floor(fa_max))
    return 1.0 if n <= 0 else 0.0 if n >= q.size else float(np.nextafter(np.float64(q[n]), 2))
