"""Evaluatorul experimental NOWCAST 2027. Nimic nu se exclude pentru că este uscat, fără mișcare sau greu; ce lipsește se numără separat și nu devine zero.
   Un „caz” = o emitere × un termen. Pentru fiecare variantă, pe aceleași cazuri și aceeași mască: H, M, FA, TN absolute, FSS pe scări, Brier, bias, MAE, pe pixel și pe obiect."""
import collections
import numpy as np
from scipy.ndimage import label, uniform_filter
OK, FARA_PROGNOZA, FARA_ADEVAR = "evaluat", "fără prognoză", "fără adevăr"


def masca(obs, variante, domeniu, acop=0.5):
    """(masca comună, starea). Masca = domeniul ∩ adevăr valid ∩ toate variantele valide. O variantă absentă (None) sau un adevăr cu acoperire sub `acop` fac cazul neevaluabil, cu motivul lui, nu „corect uscat”"""
    if obs is None or np.isfinite(obs)[domeniu].mean() < acop: return None, FARA_ADEVAR
    if any(v is None for v in variante.values()): return None, FARA_PROGNOZA
    M = domeniu & np.isfinite(obs)
    for v in variante.values(): M = M & np.isfinite(v)
    return (M, OK) if M.any() else (None, FARA_PROGNOZA)


def contingenta(F, O, M, prag): f, o = F[M] >= prag, O[M] >= prag; return np.array([(f & o).sum(), (~f & o).sum(), (f & ~o).sum(), (~f & ~o).sum()], np.int64)


def fss(F, O, M, prag, n):
    """(numărător, numitor), însumabile între cazuri. O prognoză de ploaie peste un câmp uscat dă numărător = numitor > 0, deci FSS 0; numai uscat-uscat dă 0/0"""
    m = uniform_filter(M.astype(float), n, mode="constant"); g = lambda X: np.where(m > 1e-9, uniform_filter(((X >= prag) & M).astype(float), n, mode="constant") / np.maximum(m, 1e-9), 0); f, o = g(np.nan_to_num(F, nan=-1)), g(np.nan_to_num(O, nan=-1)); return float(((f - o) ** 2)[M].sum()), float((f ** 2 + o ** 2)[M].sum())


def scoruri(t):
    h, m, f, c = (float(x) for x in t); d = lambda a, b: a / b if b else float("nan"); r = (h + m) * (h + f) / (h + m + f + c) if h + m + f + c else 0; return {"POD": d(h, h + m), "FAR": d(f, h + f), "FPR": d(f, f + c), "CSI": d(h, h + m + f), "ETS": d(h - r, h + m + f - r), "BIAS": d(h + f, h + m)}


def brier(p, O, M, prag, clase=10):
    """(suma pătratelor, n, [clasă: n, suma p, evenimente]) pentru diagrama de fiabilitate; p în 0…1"""
    q, o = p[M], (O[M] >= prag).astype(float)
    if q.size and (q.min() < 0 or q.max() > 1): raise ValueError("probabilitate în afara 0…1")
    k = np.minimum((q * clase).astype(int), clase - 1); return float(((q - o) ** 2).sum()), q.size, np.stack([np.bincount(k, minlength=clase), np.bincount(k, q, clase), np.bincount(k, o, clase)], 1)


def obiecte(F, O, M, prag, min_pix=1, dist=0):
    """evenimente: obiecte conexe (8 vecini). Lovit: obiectul observat atinge (la cel mult `dist` pixeli) unul prognozat. → (lovite, ratate, false)"""
    S = np.ones((3, 3), int); a, na = label((np.nan_to_num(O, nan=-1) >= prag) & M, S); b, nb = label((np.nan_to_num(F, nan=-1) >= prag) & M, S)
    def mari(L, n): s = np.bincount(L.ravel(), minlength=n + 1); return [k for k in range(1, n + 1) if s[k] >= min_pix]
    from scipy.ndimage import binary_dilation
    g = lambda X: binary_dilation(X, iterations=dist, structure=S) if dist else X; fa, ob = g(b > 0), g(a > 0); A, B = mari(a, na), mari(b, nb); h = sum(bool(fa[a == k].any()) for k in A); return h, len(A) - h, sum(not ob[b == k].any() for k in B)


def cumul(cadre, minute, L0, L1, pas):
    """mm între L0 și L1 din rate (mm/h) la fiecare `pas` minute, regula trapezului. None dacă lipsește un cadru: cumulul nu se completează"""
    t = list(range(L0, L1 + 1, pas))
    if any(x not in minute for x in t): return None
    X = [cadre[minute.index(x)] for x in t]; return sum((a + b) / 2 * pas / 60 for a, b in zip(X, X[1:]))


class Evaluare:
    """acumulează; cheia = (termen, strat, variantă, prag). `strat` = lista de straturi ale cazului (uscat, fără ecou inițial …), fixată din observație și din datele emiterii"""
    def __init__(s, praguri=(.1, .5, 2., 5.), scari=(1, 5, 11, 21)):
        s.praguri, s.scari = praguri, scari; s.T = {}; s.F = {}; s.stari = collections.Counter(); s.cazuri = collections.defaultdict(set); s.Q = {}

    def adauga(s, emitere, episod, L, obs, variante, domeniu, straturi=("toate",), pixeli=None):
        """pixeli: {strat: mască} pentru straturi care se definesc pe pixel (de ex. fără ecou la emitere)"""
        M, st = masca(obs, variante, domeniu); s.stari[L, st] += 1
        if M is None: return st
        for sr in list(straturi) + list(pixeli or {}):
            K = M & pixeli[sr] if pixeli and sr in pixeli else M
            if not K.any(): continue
            s.cazuri[L, sr].add(emitere)
            for v, F in variante.items():
                q = s.Q.setdefault((L, sr, v), {}).setdefault(episod, np.zeros(4)); d = (F - obs)[K]; q += [d.sum(), np.abs(d).sum(), obs[K].sum(), K.sum()]
                for p in s.praguri:
                    k = L, sr, v, p; s.T.setdefault(k, {}).setdefault(episod, np.zeros(4, np.int64)); s.T[k][episod] += contingenta(F, obs, K, p)
                    if sr in straturi:
                        for n in s.scari: x = s.F.setdefault(k + (n,), {}).setdefault(episod, np.zeros(2)); x += fss(F, obs, K, p, n)
        return st

    def total(s, *k): return sum(s.T[k].values())
    def fss_total(s, *k): a, b = sum(s.F[k].values()); return 1 - a / b if b else float("nan")

    def diferenta(s, L, sr, a, b, p, rep=2000, sam=27):
        """b − a, pereche, reeșantionând episoade întregi: {măsură: (valoare, 2,5 %, 97,5 %)}; și numărul de episoade"""
        A, B = s.T[L, sr, a, p], s.T[L, sr, b, p]; E = sorted(A); assert E == sorted(B); X, Y = (np.array([Z[e] for e in E]) for Z in (A, B)); assert np.array_equal(X.sum(1), Y.sum(1)) and np.array_equal(X[:, 0] + X[:, 1], Y[:, 0] + Y[:, 1]), "alte cazuri la cele două variante"
        i = np.random.default_rng(sam).integers(0, len(E), (rep, len(E))); R = {}; f = lambda t: {**scoruri(t), "FA": float(t[2])}; x0, y0 = f(X.sum(0)), f(Y.sum(0)); S = [(f(X[j].sum(0)), f(Y[j].sum(0))) for j in i]
        for m in ("POD", "FAR", "CSI", "FA"):
            d = np.array([v[m] - u[m] for u, v in S]); R[m] = (y0[m] - x0[m],) + (tuple(np.nanpercentile(d, [2.5, 97.5])) if np.isfinite(d).any() and len(E) >= 5 else (float("nan"),) * 2)
        return R, len(E)
