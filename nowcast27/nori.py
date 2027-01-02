"""CI-Guard Next, N2: urmărirea norilor unul câte unul, pe grila nativă FCI (2 km la nadir), din 10 în 10 minute. Întâi se estimează deplasarea, apoi FIECARE nor vechi este mutat cu numele lui; creșterea se măsoară numai între un nor și părintele lui, unul la unu.
   Stări pe pixel, separate (B47-15): LIPSA = scanarea sau produsul nu există; INVALID = există, dar neprelucrat, nedefinit, praf, cenușă sau mască și tip care se contrazic; SENIN = cer senin MĂSURAT; NOR = nor cu temperatură măsurată; ALTNOR = nor măsurat, dar subțire, fragmentat sau fără temperatură.
   Un nor este „nou” numai dacă locul lui de dinainte a fost măsurat în întregime și nu are niciun părinte. Orice altceva este „nemăsurat”, cu motivul scris. Controlul din protocol: un câmp numai mutat dă creștere zero (test_nori.py)."""
import numpy as np
from scipy.ndimage import binary_dilation, distance_transform_edt, label, map_coordinates, median_filter, uniform_filter
CER = 300.; TIP = (5, 6, 7, 8, 9, 12); AMIN = 4; CAUTA = 9; BLOC = 48; LIPSA, INVALID, SENIN, NOR, ALTNOR = range(5); V8 = np.ones((3, 3), bool); MINL, FRL = 2, .1


def stari(masca, tip, T, are=True):
    """starea fiecărui pixel, din masca 0678 (cloud_state), tipul 0680 și temperatura 0681 (K, NaN = umplere)"""
    s = np.full(np.shape(tip), INVALID, np.uint8)
    if not are: return np.zeros_like(s)
    nor = np.isin(masca, (2, 3)); s[np.isin(masca, (1, 8)) & np.isin(tip, (1, 2, 3, 4))] = SENIN; s[nor & np.isin(tip, range(5, 15))] = ALTNOR; s[nor & np.isin(tip, TIP) & np.isfinite(T)] = NOR; return s


def deplasare(A, B, M=None, bloc=BLOC, cauta=CAUTA):
    """(dy, dx) pe pixel, de la A la B: minimul diferenței pătratice pe ferestre de `bloc` pixeli, cu vârf subpixel, apoi filtru median. Ferestrele fără contrast sau cu peste un sfert din pixeli nemăsurați (M fals) nu dau deplasare; ele iau mediana scenei și sunt marcate. → (dy, dx, partea ferestrelor măsurate, distanța în pixeli până la cea mai apropiată fereastră măsurată)"""
    H, W = A.shape; Y, X = np.arange(bloc // 2, H - bloc // 2 + 1, bloc // 2), np.arange(bloc // 2, W - bloc // 2 + 1, bloc // 2); V = np.full((2, len(Y), len(X)), np.nan); a, b = (uniform_filter(np.minimum(x, 290.), 3) for x in (A, B)); n = 2 * cauta + 1; Bp = np.pad(b, cauta, mode="edge"); C = np.empty((n, n, len(Y), len(X)), np.float32)
    for i in range(n):
        for j in range(n): d = uniform_filter((Bp[i:i + H, j:j + W] - a) ** 2, bloc, mode="nearest"); C[i, j] = d[np.ix_(Y, X)]
    v0 = uniform_filter(a * a, bloc) - uniform_filter(a, bloc) ** 2; con = v0[np.ix_(Y, X)]; plin = np.ones((len(Y), len(X)), bool) if M is None else uniform_filter(M.astype(float), bloc, mode="constant")[np.ix_(Y, X)] >= .75
    for p in range(len(Y)):
        for q in range(len(X)):
            c = C[:, :, p, q]; i, j = np.unravel_index(c.argmin(), c.shape)
            if not plin[p, q] or con[p, q] < 4. or not (0 < i < n - 1 and 0 < j < n - 1): continue
            s = lambda m, z, u: 0. if m + u - 2 * z <= 0 else np.clip((m - u) / (2 * (m + u - 2 * z)), -.5, .5); V[:, p, q] = i - cauta + s(c[i - 1, j], c[i, j], c[i + 1, j]), j - cauta + s(c[i, j - 1], c[i, j], c[i, j + 1])
    bun = np.isfinite(V[0]); O = []
    for k in range(2): v = np.where(bun, V[k], np.nanmedian(V[k]) if bun.any() else 0.); v = median_filter(v, 3, mode="nearest"); O.append(map_coordinates(v, np.meshgrid((np.arange(H) - Y[0]) / (bloc // 2), (np.arange(W) - X[0]) / (bloc // 2), indexing="ij"), order=1, mode="nearest"))
    c = np.full((H, W), np.inf)
    if bun.any(): z = np.ones((H, W), bool); p, q = np.where(bun); z[Y[p], X[q]] = False; c = distance_transform_edt(z)
    return O[0], O[1], float(bun.mean()), c


def obiecte(tip, stare=None): m = np.isin(tip, TIP) if stare is None else stare == NOR; L, n = label(m, V8); s = np.bincount(L.ravel(), minlength=n + 1); bun = np.r_[False, s[1:] >= AMIN]; return np.where(bun[L], np.cumsum(bun)[L], 0)
def muta(x, dy, dx, ordin=1, gol=np.nan): H, W = x.shape; y, k = np.mgrid[:H, :W]; return map_coordinates(x.astype(float), (y - dy, k - dx), order=ordin, mode="constant", cval=gol)      # x, dus cu deplasarea


def perechi(T0, s0, faza0, T1, s1, faza1):
    """toți norii din B: {k, aria, y, x, rece, stare, motiv, parinti, frati, …}. stare: „continuare” (un părinte, un urmaș: singura cu dT, darie, dgheata), „nou”, „divizare”, „contopire”, „amestec”, „nemasurat”.
       T în K; s0, s1 = stările de mai sus. Câmpul necunoscut nu devine niciodată cer senin"""
    H, W = s0.shape; L0, L1 = obiecte(None, s0), obiecte(None, s1); n0, n1 = int(L0.max()), int(L1.max()); m0, m1 = s0 >= SENIN, s1 >= SENIN; a, b = np.where(s0 == NOR, T0, CER), np.where(s1 == NOR, T1, CER); dy, dx, acop, dist = deplasare(a, b, m0 & m1); Lm = np.nan_to_num(muta(L0, dy, dx, 0)).astype(int); sm = muta(s0, dy, dx, 0, LIPSA).astype(np.uint8)
    A0, A1 = np.bincount(L0.ravel(), minlength=n0 + 1), np.bincount(L1.ravel(), minlength=n1 + 1); w = (Lm > 0) & (L1 > 0); u, c = np.unique(np.stack([Lm[w], L1[w]], 1), axis=0, return_counts=True) if w.any() else (np.zeros((0, 2), int), np.zeros(0, int)); leg = [(int(p), int(k)) for (p, k), x in zip(u, c) if x >= max(MINL, FRL * min(A0[p], A1[k]))]; PAR, FII = {}, {}; [(PAR.setdefault(k, []).append(p), FII.setdefault(p, []).append(k)) for p, k in leg]
    mar = lambda L, m: set(np.unique(L[binary_dilation(~m, V8) | (np.pad(np.zeros((H - 2, W - 2), bool), 1, constant_values=True))]).tolist()); t0, t1 = mar(L0, m0), mar(L1, m1); R = []        # norii tăiați de margine sau de un gol: aria lor adevărată nu se știe
    for k in range(1, n1 + 1):
        y, x = np.where(L1 == k); P = PAR.get(k, []); r = {"k": k, "aria": len(y), "y": float(y.mean()), "x": float(x.mean()), "rece": float(np.percentile(T1[y, x], 10)), "parinti": P, "urmasi": sorted({f for p in P for f in FII[p]}), "nemasurat": False, "nou": False, "motiv": ""}; R.append(r); s = np.s_[max(y.min() - 1, 0):y.max() + 2, max(x.min() - 1, 0):x.max() + 2]; G = binary_dilation(L1[s] == k, V8); inainte = sm[s][G]; d = float(dist[y, x].min())
        def nem(m): r.update(stare="nemasurat", nemasurat=True, motiv=m)
        senin = s0[max(y.min() - CAUTA, 0):y.max() + CAUTA + 1, max(x.min() - CAUTA, 0):x.max() + CAUTA + 1]; larg = y.min() >= CAUTA and x.min() >= CAUTA and y.max() < H - CAUTA and x.max() < W - CAUTA
        if k in t1: nem("atinge marginea sau un gol, acum"); continue
        if larg and (senin == SENIN).all(): r.update(stare="nou", nou=True, din_altnor=0.); continue                 # cer senin măsurat peste tot de unde putea veni: nu mai trebuie deplasarea
        if d > BLOC: nem("fără deplasare măsurată în apropiere"); continue
        if (inainte < SENIN).any(): nem("locul de dinainte: " + ("lipsă" if (inainte == LIPSA).any() else "produs invalid")); continue
        if not P:
            if (np.isin(Lm[s][L1[s] == k], range(1, n0 + 1))).any(): nem("atinge un nor vechi, sub pragul de legătură"); continue
            r.update(stare="nou", nou=True, din_altnor=float((inainte == ALTNOR).mean())); continue
        if any(p in t0 for p in P): nem("părintele atingea marginea sau un gol"); continue
        F = r["urmasi"]; r["stare"] = "continuare" if len(P) == 1 and len(F) == 1 else "divizare" if len(P) == 1 else "contopire" if len(F) == 1 else "amestec"
        if any(f in t1 for f in F): nem("un urmaș al aceluiași părinte atinge marginea sau un gol"); continue
        if r["stare"] == "continuare": p = L0 == P[0]; r.update(dT=r["rece"] - float(np.percentile(T0[p], 10)), darie=len(y) - int(A0[P[0]]), dgheata=float((faza1[y, x] == 2).mean() - (faza0[p] == 2).mean()), dy=float(dy[y, x].mean()), dx=float(dx[y, x].mean()))
    return R, acop
