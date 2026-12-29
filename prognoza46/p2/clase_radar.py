"""Numai numărătoare, fără scoruri: câte emiteri × puncte au ecou, absență confirmată, necunoscut, cu regula corectată (B45-2), și câte se schimbă față de regula auditată. clase_radar.py DIR"""
import collections, glob, os, sys
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]
import reguli as p; from aduna_radar2 import puncte
from scipy.ndimage import convolve


def veche(R, Q, m):
    v = np.isfinite(R) & np.isfinite(Q) & (np.nan_to_num(Q) >= m); e = v & (np.nan_to_num(R) >= p.ECOU_MM); e &= convolve(e.astype(int), np.ones((3, 3), int), mode="constant") >= 2; return np.where(p.suma_disc(e, p.RAZA_KM) > 0, p.ECOU, np.where(p.suma_disc(v, p.RAZA_KM) / p.disc(p.RAZA_KM).sum() >= p.ACOP_MIN, p.FARA, p.NECUNOSCUT))


J, I, GL = puncte(); T = collections.Counter(); n = 0; NUME = {1: "ecou", 0: "fara_ecou", -1: "necunoscut"}
for f in sorted(glob.glob(sys.argv[1] + "/**/radar2_*.npz", recursive=True)):
    z = np.load(f); n += 1
    for h in range(8):
        R = z["rate"][h, 0].astype(np.float32); q = z["qi_rate"][h, 0]; Q = np.where(q == 255, np.nan, q / 100.0)
        for m in (.3, .5, .7):
            for reg, C in (("auditata", veche(R, Q, m)), ("corectata", p.clase(R, Q, m)[0]), ("izolat=ecou", p.clase(R, Q, m, izolat_este_ecou=True)[0])):
                c = C[J, I]
                for d, k in (("Romania", np.ones(J.size, bool)), ("Galati", GL)):
                    for v in NUME: T[d, m, reg, NUME[v]] += int((c[k] == v).sum())
print("CR| zile", n)
for d in ("Romania", "Galati"):
    for m in (.3, .5, .7):
        for reg in ("auditata", "corectata", "izolat=ecou"): s = sum(T[d, m, reg, v] for v in NUME.values()); print("CR|", d, "QI >=", m, reg, {v: "%d (%.2f %%)" % (T[d, m, reg, v], 100 * T[d, m, reg, v] / max(s, 1)) for v in NUME.values()})
sys.exit(n != 99)
