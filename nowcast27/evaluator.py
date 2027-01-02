"""Evaluatorul experimental NOWCAST 2027. Nimic nu se exclude pentru că este uscat, fără mișcare sau greu; ce lipsește se numără separat și nu devine zero.
   Un „caz” = o emitere × un termen. Două socoteli separate (B47-1): PERECHE, toate variantele pe aceeași mască, numai în cazurile în care fiecare acoperă destul;
   și SERVICIUL COMPLET, fiecare variantă completată cu referința unde lipsește, pe tot domeniul cu adevăr valid ȘI cu referință. Al treilea, SISTEMUL COMBINAT (reauditul 8223879833): masca este numai observația; unde nu emite nimeni, ploaia observată este ratată,
   iar alarmele candidatului din afara extrapolării se numără. Aceasta este socoteala regulii „fără creșterea alarmelor false”. Cazurile pierdute rămân numărate și opresc verdictul (dovada.py)."""
import collections, os, sys
import numpy as np
from scipy.ndimage import binary_dilation, center_of_mass, label, uniform_filter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dovada
OK, FARA_PROGNOZA, FARA_ADEVAR, PARTIAL = "evaluat", "fără prognoză", "fără adevăr", "acoperire insuficientă"
ACOPERIRE = .95                                              # preînregistrat: partea din pixelii cu adevăr, și din cei cu ploaie observată, pe care fiecare variantă trebuie să o acopere ca să intre în pereche


def masca(obs, variante, domeniu, praguri=(), acop=.5, acop_v=ACOPERIRE):
    """(masca comună, starea, {variantă: acoperirea cea mai mică dintre: toți pixelii cu adevăr; pixelii observați peste fiecare prag}). Adevăr sub `acop` din domeniu: fără adevăr.
       O variantă absentă: fără prognoză. O variantă sub `acop_v`: acoperire insuficientă. În niciunul dintre cazuri lipsa nu devine „corect uscat”"""
    if obs is None or np.isfinite(obs)[domeniu].mean() < acop: return None, FARA_ADEVAR, {}
    N = domeniu & np.isfinite(obs); E = [N] + [e for e in (N & (np.nan_to_num(obs, nan=-1) >= p) for p in praguri) if e.any()]; A = {k: 0. if v is None else float(min(np.isfinite(v)[e].mean() for e in E)) for k, v in variante.items()}
    if any(v is None for v in variante.values()): return None, FARA_PROGNOZA, A
    if min(A.values()) < acop_v: return None, PARTIAL, A
    M = N
    for v in variante.values(): M = M & np.isfinite(v)
    return M, OK, A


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


def obiecte(F, O, M, prag, min_pix=1, dist=0, dmax=None, raport=.25):
    """Obiecte conexe (8 vecini) de cel puțin `min_pix` pixeli; cele mai mici nu există pentru nicio parte. Potrivire UNU LA UNU (B47-2). O pereche este admisă dacă marginile sunt la cel mult `dist` pixeli (0 = se ating),
       centrele la cel mult `dmax` pixeli (dacă se cere) și aria mică este cel puțin `raport` din cea mare. Se aleg perechile în ordinea suprapunerii (IoU), apoi a distanței dintre centre.
       → {"lovite", "ratate", "false", "divizate", "unite"}: divizate = prognozate rămase libere lângă un obiect observat deja potrivit; unite = observate rămase libere lângă unul prognozat deja potrivit. Ele rămân și la false / ratate"""
    S = np.ones((3, 3), int)
    def ob(X):
        L, n = label((np.nan_to_num(X, nan=-1) >= prag) & M, S); s = np.bincount(L.ravel(), minlength=n + 1); k = [i for i in range(1, n + 1) if s[i] >= min_pix]; return [L == i for i in k], [int(s[i]) for i in k], center_of_mass(L > 0, L, k) if k else []
    A, sa, ca = ob(O); B, sb, cb = ob(F); P = []
    for i, a in enumerate(A):
        g = binary_dilation(a, S, iterations=dist) if dist else a
        for j, b in enumerate(B):
            if not (g & b).any(): continue
            d = float(np.hypot(ca[i][0] - cb[j][0], ca[i][1] - cb[j][1])); u = int((a & b).sum())
            if min(sa[i], sb[j]) < raport * max(sa[i], sb[j]) or (dmax is not None and d > dmax): continue
            P.append((-u / (sa[i] + sb[j] - u), d, i, j))
    la, lb = set(), set()
    for _, _, i, j in sorted(P):
        if i not in la and j not in lb: la.add(i); lb.add(j)
    return {"lovite": len(la), "ratate": len(A) - len(la), "false": len(B) - len(lb), "divizate": len({j for _, _, i, j in P if j not in lb and i in la}), "unite": len({i for _, _, i, j in P if i not in la and j in lb})}


def cumul(cadre, minute, L0, L1, pas):
    """mm între L0 și L1 din rate (mm/h) la fiecare `pas` minute, regula trapezului. None dacă lipsește un cadru: cumulul nu se completează"""
    t = list(range(L0, L1 + 1, pas))
    if any(x not in minute for x in t): return None
    X = [cadre[minute.index(x)] for x in t]; return sum((a + b) / 2 * pas / 60 for a, b in zip(X, X[1:]))


class Evaluare:
    """Acumulează pe zile. Cheia = (termen, strat, variantă, prag). `straturi`: ale cazului întreg (uscat, organizat …); `pixeli`: straturi pe pixel (fără ecou la emitere). Ambele se fixează din observație și din datele emiterii.
       `referinta` este numele variantei care ține loc unde alta lipsește. Obiectele: min_pix, dist, dmax ca la obiecte()"""
    OB = ("lovite", "ratate", "false", "divizate", "unite")

    def __init__(s, referinta, praguri=(.1, .5, 2., 5.), scari=(1, 5, 11, 21), ob=None):
        s.ref, s.praguri, s.scari, s.ob = referinta, praguri, scari, ob; s.T, s.F, s.Q, s.O, s.B, s.S, s.N, s.R, s.C, s.X = ({} for _ in range(10)); s.stari = collections.Counter(); s.cazuri = collections.defaultdict(set); s.acop = []

    @staticmethod
    def _p(D, k, zi, x):
        q = D.setdefault(k, {}); q[zi] = q[zi] + x if zi in q else np.array(x)

    def adauga(s, emitere, zi, L, obs, variante, domeniu, straturi=("toate",), pixeli=None, prob=None):
        """prob: {variantă: {prag: probabilitatea 0…1}}. Întoarce starea cazului"""
        if s.ref not in variante: raise KeyError("lipsește referința")
        M, st, A = masca(obs, variante, domeniu, s.praguri); s.stari[L, st] += 1; s.acop.append({"emitere": emitere, "zi": zi, "termen": L, "stare": st, "acoperire": A})
        if st == FARA_ADEVAR:                                # emiterea nu intră în niciun scor: se numără ce adevăr se pierde, pe termen (reauditul 8227615205)
            m = np.zeros(domeniu.shape, bool) if obs is None else domeniu & np.isfinite(obs); s._p(s.X, (L, "cazuri"), zi, 1); s._p(s.X, (L, "pixeli măsurați pierduți"), zi, int(m.sum())); [s._p(s.X, (L, "observat ≥ %g pierdut" % p), zi, 0 if obs is None else int((np.nan_to_num(obs, nan=-1.)[m] >= p).sum())) for p in s.praguri]; return st
        N = domeniu & np.isfinite(obs); sb = lambda K, sr: K & pixeli[sr] if pixeli and sr in pixeli else K; r = variante[s.ref]
        for sr in list(straturi) + list(pixeli or {}):
            s._p(s.N, (L, sr), zi, int(sb(N, sr).sum()))                                                     # nominal: adevăr valid, cu sau fără prognoză
            W = sb(N, sr); o_ = np.nan_to_num(obs, nan=-1.)                                                   # sistemul combinat: varianta → referința → nimic
            for v, F in variante.items():
                f = np.full(obs.shape, np.nan) if r is None else r; f = f if F is None else np.where(np.isfinite(F), F, f); are = np.isfinite(f); x = np.where(are, f, -1.)
                for p in s.praguri: P_, O_ = x >= p, o_ >= p; s._p(s.C, (L, sr, v, p), zi, np.array([(W & P_ & O_).sum(), (W & ~P_ & O_).sum(), (W & P_ & ~O_).sum(), (W & ~P_ & ~O_).sum(), (W & ~are & O_).sum(), (W & ~are & ~O_).sum()], np.int64))      # ultimele două: din ratate și din corecte, cele fără nicio emisie
            if r is not None:                                                                                    # serviciul complet
                V = sb(N, sr) & np.isfinite(r)
                for v, F in variante.items():
                    f = r if F is None else np.where(np.isfinite(F), F, r); s._p(s.R, (L, sr, v), zi, int(V.sum()) if F is None else int((V & ~np.isfinite(F)).sum()))
                    for p in s.praguri: s._p(s.S, (L, sr, v, p), zi, contingenta(f, obs, V, p))
            if M is None: continue
            K = sb(M, sr)
            if not K.any(): continue
            s.cazuri[L, sr].add(emitere)
            for v, F in variante.items():
                d = (F - obs)[K]; s._p(s.Q, (L, sr, v), zi, [float(d.sum()), float(np.abs(d).sum()), float(obs[K].sum()), float(K.sum())])
                for p in s.praguri:
                    k = L, sr, v, p; s._p(s.T, k, zi, contingenta(F, obs, K, p))
                    if prob and v in prob and p in prob[v]:
                        if not np.isfinite(prob[v][p][K]).all(): raise ValueError("probabilitate lipsă unde prognoza există")
                        b, n, C = brier(prob[v][p], obs, K, p); s._p(s.B, k, zi, np.r_[b, n, C.ravel()])
                    if sr in straturi:
                        for n in s.scari: s._p(s.F, k + (n,), zi, fss(F, obs, K, p, n))
                        if s.ob is not None: x = obiecte(F, obs, K, p, **s.ob); s._p(s.O, k, zi, [x[q] for q in s.OB])
        return st

    def total(s, *k): return sum(s.T[k].values())
    def fss_total(s, *k): a, b = sum(s.F[k].values()); return 1 - a / b if b else float("nan")
    def obiecte_total(s, *k): return dict(zip(s.OB, (int(x) for x in sum(s.O[k].values()))))
    def brier_total(s, *k): x = sum(s.B[k].values()); return x[0] / x[1], x[2:].reshape(-1, 3)

    def fa_set(s, L, sr, nou, p, zile):
        """tabelele pentru dovada.judeca; o zi fără niciun caz rămâne pe zero cazuri, deci scade acoperirea, nu dispare"""
        g = lambda D, k, z0: np.array([D.get(k, {}).get(z, z0) for z in zile]); o = np.zeros(4); return dovada.Set(list(zile), g(s.T, (L, sr, s.ref, p), o), g(s.T, (L, sr, nou, p), o), g(s.N, (L, sr), 0), g(s.S, (L, sr, nou, p), o), g(s.S, (L, sr, s.ref, p), o), g(s.R, (L, sr, nou), 0))

    def interval(s, fel, L, sr, nou, p, zile, c, n=None, rep=2000, sam=2027):
        """(diferența nou − referință, 2,5 %, 97,5 %, numărul de episoade) pentru fel = "FSS" (scara n), "Brier", "POD obiecte", "CSI obiecte"; aceleași episoade ca la pixeli. NaN sub 5 episoade sau când o măsură este nedefinită"""
        D, f = {"FSS": (s.F, lambda x: 1 - x[..., 0] / x[..., 1]), "Brier": (s.B, lambda x: x[..., 0] / x[..., 1]), "POD obiecte": (s.O, lambda x: x[..., 0] / (x[..., 0] + x[..., 1])), "CSI obiecte": (s.O, lambda x: x[..., 0] / (x[..., 0] + x[..., 1] + x[..., 2]))}[fel]
        cheie = lambda v: (L, sr, v, p) + ((n,) if fel == "FSS" else ()); A, B = D[cheie(s.ref)], D[cheie(nou)]; assert sorted(A) == sorted(B), "alte zile la cele două variante"
        z = [x for x in zile]; R = np.array([s.S.get((L, sr, s.ref, p), {}).get(x, np.zeros(4)) for x in z]); e = dovada.episoade(z, dovada.zi_umeda(R, c)); m = int(e.max()) + 1; w = len(next(iter(A.values()))); X, Y = (np.array([sum((np.asarray(Z[x], float) for x, q in zip(z, e) if q == k and x in Z), np.zeros(w)) for k in range(m)]) for Z in (A, B))
        with np.errstate(all="ignore"): d0 = float(f(Y.sum(0)) - f(X.sum(0))); i = np.random.default_rng(sam).integers(0, m, (rep, m)); d = f(Y[i].sum(1)) - f(X[i].sum(1)); d = d[np.isfinite(d)]
        return (d0,) + (tuple(float(q) for q in np.percentile(d, [2.5, 97.5])) if m >= 5 and len(d) >= .95 * rep else (float("nan"),) * 2) + (m,)
