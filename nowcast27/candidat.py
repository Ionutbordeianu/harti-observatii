"""Candidatul 0–3 h ÎNGHEȚAT (PROTOCOL.md, 30.12.2026), o singură definiție pentru banc, hărți și structură (B47-10): S-PROG în regim convectiv, extrapolarea paginii în rest.
   Ordinea face parte din definiție: întâi media pe 2 km a fiecărui câmp și a originii aerului, apoi regimul și alegerea. Invers, alegerea la 1 km și apoi media, dă alt câmp. NEADMIS; nu se mai reglează."""
import numpy as np
def d2(a): H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2; return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))          # NaN dacă unul dintre cei 4 pixeli lipsește


def origine2(pas, y0, x0): return tuple(d2(np.asarray(pas[k]).astype(np.float32)) - o for k, o in ((0, y0), (1, x0)))
def alege2(lag2, y2, conv): return lag2 if y2 is None else np.where(conv & np.isfinite(y2), y2, lag2)
def inghetat2(lag1, sprog1, reg, L, o2):
    """(câmpul înghețat la 2 km, unde s-a luat S-PROG). lag1, sprog1 la 1 km; o2 = origine2(…)"""
    l, s = d2(lag1), d2(sprog1); c = reg.la(L, *o2) == 0; return alege2(l, s, c), c & np.isfinite(s)
def inghetat1(lag1, sprog1, ales2):
    """același candidat, desfășurat la 1 km pentru structură: alegerea rămâne cea de la 2 km, deci d2(inghetat1) = inghetat2"""
    H, W = ales2.shape[0] * 2, ales2.shape[1] * 2; return np.where(np.repeat(np.repeat(ales2, 2, 0), 2, 1), sprog1[:H, :W], lag1[:H, :W])
