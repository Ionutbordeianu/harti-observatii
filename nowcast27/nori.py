"""CI-Guard Next, N2: urmărirea norilor unul câte unul, pe grila nativă FCI (2 km la nadir), din 10 în 10 minute. Întâi se estimează deplasarea, apoi se leagă norul după poziția MUTATĂ; creșterea se măsoară numai pe norul legat.
   Controlul cerut de protocol: un câmp numai mutat dă creștere zero (test_nori.py). Fără el, nimic de aici nu se judecă."""
import numpy as np
from scipy.ndimage import binary_dilation, label, map_coordinates, median_filter, uniform_filter
CER = 300.; TIP = (5, 6, 7, 8, 9, 12); AMIN = 4; CAUTA = 9; BLOC = 48


def deplasare(A, B, bloc=BLOC, cauta=CAUTA):
    """(dy, dx) pe pixel, de la A la B: minimul diferenței pătratice pe ferestre de `bloc` pixeli, cu vârf subpixel, apoi filtru median. Ferestrele fără contrast primesc NaN, apoi mediana scenei"""
    H, W = A.shape; Y, X = np.arange(bloc // 2, H - bloc // 2 + 1, bloc // 2), np.arange(bloc // 2, W - bloc // 2 + 1, bloc // 2); V = np.full((2, len(Y), len(X)), np.nan); a, b = (uniform_filter(np.minimum(x, 290.), 3) for x in (A, B)); n = 2 * cauta + 1; Bp = np.pad(b, cauta, mode="edge"); C = np.empty((n, n, len(Y), len(X)), np.float32)
    for i in range(n):
        for j in range(n): d = uniform_filter((Bp[i:i + H, j:j + W] - a) ** 2, bloc, mode="nearest"); C[i, j] = d[np.ix_(Y, X)]
    v0 = uniform_filter(a * a, bloc) - uniform_filter(a, bloc) ** 2; con = v0[np.ix_(Y, X)]
    for p in range(len(Y)):
        for q in range(len(X)):
            c = C[:, :, p, q]; i, j = np.unravel_index(c.argmin(), c.shape)
            if con[p, q] < 4. or not (0 < i < n - 1 and 0 < j < n - 1): continue
            s = lambda m, z, u: 0. if m + u - 2 * z <= 0 else np.clip((m - u) / (2 * (m + u - 2 * z)), -.5, .5); V[:, p, q] = i - cauta + s(c[i - 1, j], c[i, j], c[i + 1, j]), j - cauta + s(c[i, j - 1], c[i, j], c[i, j + 1])
    bun = np.isfinite(V[0]); O = []
    for k in range(2): v = np.where(bun, V[k], np.nanmedian(V[k]) if bun.any() else 0.); v = median_filter(v, 3, mode="nearest"); O.append(map_coordinates(v, np.meshgrid((np.arange(H) - Y[0]) / (bloc // 2), (np.arange(W) - X[0]) / (bloc // 2), indexing="ij"), order=1, mode="nearest"))
    return O[0], O[1], float(bun.mean())


def obiecte(tip): L, n = label(np.isin(tip, TIP), np.ones((3, 3))); s = np.bincount(L.ravel(), minlength=n + 1); bun = np.r_[False, s[1:] >= AMIN]; return np.where(bun[L], np.cumsum(bun)[L], 0)
def muta(x, dy, dx, ordin=1): H, W = x.shape; y, k = np.mgrid[:H, :W]; return map_coordinates(x.astype(float), (y - dy, k - dx), order=ordin, mode="constant", cval=np.nan)      # x, dus cu deplasarea


def perechi(T0, tip0, faza0, T1, tip1, faza1, L1=None):
    """norii din B cu proprietățile lor și schimbarea față de ACEIAȘI pixeli de aer din A: [{aria, tmin, rece (percentila 10), nou, dT, darie, dgheata, dy, dx}]. T în K, NaN = fără nor sau nemăsurat; câmpul A este întâi mutat, deci mișcarea nu intră în creștere"""
    a, b = np.where(np.isfinite(T0), T0, CER), np.where(np.isfinite(T1), T1, CER); dy, dx, acop = deplasare(a, b); L1 = obiecte(tip1) if L1 is None else L1; Tm = muta(a, dy, dx); nm = muta(np.isin(tip0, TIP).astype(float), dy, dx); gm = muta((faza0 == 2).astype(float), dy, dx); R = []
    for k in range(1, L1.max() + 1):
        # aria de dinainte se numără și pe marginea de un pixel: mutarea cu fracții de pixel duce acolo o parte din ea
        w = L1 == k; y, x = np.where(w); s = np.s_[max(y.min() - 1, 0):y.max() + 2, max(x.min() - 1, 0):x.max() + 2]; W = np.pad(w[s], 0); z = Tm[s][W]
        if not np.isfinite(z).all(): R.append({"k": k, "aria": len(y), "nemasurat": True}); continue
        p1, p0 = np.percentile(b[s][W], 10), np.percentile(z, 10); era = float(np.nansum(nm[s][binary_dilation(W, np.ones((3, 3))) & (W | (L1[s] == 0))])); R.append({"k": k, "aria": len(y), "nemasurat": False, "y": y.mean(), "x": x.mean(), "rece": p1, "nou": era < .2 * len(y), "dT": p1 - p0, "darie": len(y) - era, "dgheata": float((faza1[s][W] == 2).mean() - np.nanmean(gm[s][W])), "dy": float(dy[w].mean()), "dx": float(dx[w].mean())})
    return R, acop
