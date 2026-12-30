"""Regimul fiecărui pixel ȚINTĂ, stabilit numai din datele emiterii (B47-5): ce se afla, la emitere, în jurul locului de unde vine aerul, după deplasarea estimată.
   Raza de proveniență crește cu termenul: 10 km + 18 km/h × termen (o eroare a deplasării de 5 m/s). Praguri fixate înaintea rundei a treia.
     necunoscut   sub 90 % din vecinătate are măsurători valabile (și marginea domeniului): nu se poate spune că nu era ecou
     convectiv    în vecinătate este un nucleu convectiv (criteriul Steiner, Houze și Yuter 1995: ≥ 40 dBZ sau vârf față de fondul de 11 km), de cel puțin 30 dBZ și 4 km²
     moderat      fără nucleu convectiv, dar cu ≥ 0,5 mm/h („stratiform” numai prin excludere, fără confirmare din profil vertical)
     slab         numai ecou de 0,1 … 0,5 mm/h
     fără ecou    niciun ecou ≥ 0,1 mm/h în vecinătate: aici extrapolarea nu are ce muta; ploaia de aici este apariție NOUĂ PROBABILĂ, nu dovedită"""
import numpy as np
from scipy.ndimage import distance_transform_edt, label, uniform_filter
REGIM = ("convectiv", "moderat", "slab", "fara ecou", "necunoscut"); raza = lambda L: 10. + 18. * L / 60


def nuclee(z):
    """z în dBZ, pe 1 km, NaN unde nu este ecou sau măsurătoare"""
    a = np.where(np.isfinite(z), 10 ** (np.nan_to_num(z) / 10), 0.); b = 10 * np.log10(np.maximum(uniform_filter(a, 23, mode="constant"), 1e-3)); Z = np.nan_to_num(z, nan=-99.); v = np.where(b < 0, 10., np.where(b < 42.43, 10 - b * b / 180, 0.)); L, n = label((Z >= 30) & ((Z >= 40) | (Z - b >= v)), np.ones((3, 3))); s = np.bincount(L.ravel()); s[0] = 0; return s[L] >= 4


class Regim:
    def __init__(s, rate, z):
        """rate: mm/h, NaN = fără măsurătoare; ambele pe 1 km"""
        d = lambda m: distance_transform_edt(~m) if m.any() else np.full(m.shape, 1e9); r = np.nan_to_num(rate, nan=0.); s.v = np.isfinite(rate).astype(np.float32); s.d = [d(m) for m in (nuclee(z), r >= .5, r >= .1)]

    def la(s, L, oy, ox):
        """codul 0…4 (REGIM) la pixelii ale căror origini, în indicii grilei, sunt oy, ox"""
        R = raza(L); H, W = s.v.shape; n = int(round(2 * R * .8862)) | 1; u = uniform_filter(s.v, n, mode="constant", cval=0.); iy, ix = (np.where(np.isfinite(q), np.round(np.nan_to_num(q)), -1).astype(int) for q in (oy, ox)); ok = (iy >= 0) & (iy < H) & (ix >= 0) & (ix < W); i = np.clip(iy, 0, H - 1), np.clip(ix, 0, W - 1); c, m, w = (q[i] <= R for q in s.d); k = np.select([c, m, w], [0, 1, 2], 3)
        return np.where(ok & (u[i] >= .9), k, 4)
