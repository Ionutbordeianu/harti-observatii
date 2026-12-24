"""Semnalele timpurii: rețea mică, cu rezultat cunoscut."""
import numpy as np
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import idf_ro, drumuri_inundatii as dfl, inundatii_semnal as s
D = (1, 2, 3, 6, 9, 12); T0 = datetime(2027, 6, 1, 12, tzinfo=timezone.utc)
def retea():
    H = SimpleNamespace(); H.rec = np.array([1, 2, 3, 4, -1]); H.area = np.array([90., 100., 300., 900., 9000.]); H.tc = np.array([5., 6., 9., 14., 30.])
    H.ci = np.arange(5); H.dur = np.array([6, 6, 9, 12, 12])
    H.thr = np.tile(np.array([[float(idf_ro.depth(5, T, d)) for T in idf_ro.TS] for d in D])[None], (5, 1, 1)); return H
def pts(rate):   # rate: mm/h pe ultimele ore, aceeași pe toate văile
    c = np.zeros(5); p = [(T0 - timedelta(hours=len(rate)), c)]
    for k, r in enumerate(rate): c = c + r; p.append((T0 - timedelta(hours=len(rate) - 1 - k), c))
    return p
H = retea(); z = [0] * 12
c, r = s.scenariu(H, pts(z + [8] * 4), T0, D); print("32 mm în 4 h, ritm 8:", c, r.round(2)); assert c[0] >= 1 and c[3] >= 1          # 32+24=56 > 49,3
assert (dfl.classify_thr(dfl.accum(pts(z + [8] * 4), T0, 12), H.thr[:, 5, :]) == 0).all()                                      # fără scenariu: nimic
assert s.scenariu(H, pts(z + [32, 0, 0]), T0, D)[0].max() == 0 and s.scenariu(H, pts(z + [0, 0, 20]), T0, D)[0].max() == 0        # o singură aversă nu declanșează
assert s.scenariu(H, pts(z + [10, 10, 10, 10, 0]), T0, D)[0].max() == 0                                                         # ploaia s-a oprit
a = s.din_amonte(H, np.array([4, 0, 0, 0, 0], np.int8)); print("din amonte:", a); assert a.tolist() == [0, 4, 4, 0, 0]   # 90/900 < 0,2
assert s.din_amonte(H, np.array([6, 7, 0, 0, 0], np.int8)).max() == 0                                                             # „fără date” nu se transmite
e = s.ploaie_echivalenta(np.array([0, 5, 30, 50, 100.])); print("echivalent pe sol îmbibat:", e.round(1)); assert (np.diff(e) > 0).all() and (e >= [0, 5, 30, 50, 100]).all()
s2 = 25400 / 75 - 254; s3 = 25400 / s.cn3() - 254; q = lambda P, S: (P - .2 * S) ** 2 / (P + .8 * S); assert abs(q(e[3], s2) - q(50, s3)) < 1e-6
u = s.sol(H, np.full(5, 40.), np.array([60, 60, 10, 60, 60.]), 6, D); assert u[0] >= 1 and u[2] == 0 and s.sol(H, np.full(5, 40.), np.full(5, 40.), 6, D).max() == 0
st = [[str(i), "s", 24 + i * .05, 45 + (i % 9) * .1, 0] for i in range(90)]
K = [(T0 - timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(130)]
sto = {str(i): {k: [1, 2, 3, 4, .5, 6] for k in K} for i in range(90)}
p, n, a = s.ploaie5(st, sto, T0, np.array([45.4]), np.array([26.])); assert abs(p[0] - 60) < 1e-6 and n == 90 and a == 1
for i in range(20): sto[str(i)] = {k: v for k, v in list(sto[str(i)].items())[:50]}                                # 20 de stații cu goluri
assert s.ploaie5(st, sto, T0, np.array([45.4]), np.array([26.])) == (None, 70, 0.0)
for i in range(20): sto[str(i)] = {k: [1, 2, 3, 4, .5, 6] for k in K[:90]}
p, n, a = s.ploaie5(st, sto, T0, np.array([45.4]), np.array([24.5])); assert 45 - 1e-6 <= p[0] <= 60 and n == 90 and a < 1   # fără completare
print("OK")
