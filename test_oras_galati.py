import numpy as np
from datetime import datetime, timedelta, timezone
import oras_galati as o, drumuri_inundatii as dfl
T0 = datetime(2027, 6, 1, 12, tzinfo=timezone.utc); n = 40; P = o.praguri(np.full(n, 45.45), np.full(n, 28.03))
print({d: P[d][0].round(1).tolist() for d in o.D}); assert np.all([np.diff(P[d]).min() > 0 for d in o.D])
def seria(obs, fc, cel=n):       # obs: mm/h pe orele dinainte; fc: [(minut, mm/h)]
    w = np.zeros(n); w[:cel] = 1
    return dfl.cumulative(None, [(T0 - timedelta(hours=len(obs) - 1 - k), w * r) for k, r in enumerate(obs)], [(T0 + timedelta(minutes=m), w * r) for m, r in fc]), w
L = [(m, T0 + timedelta(minutes=m)) for m in range(0, 241, 10)]
def nivel(obs, fc, cel=n, r0=None):
    p, w = seria(obs, fc, cel); x = o.calcul(p, L, P, w * (fc[0][1] if r0 is None else r0)); return max(r["niv"] for r in x["rows"]), x
const = lambda mm, minute: [(m, mm * 60 / minute if m <= minute else 0) for m in range(0, 241, 5)]
# episoadele cu ploaie și durată cunoscute aproximativ
for nume, mm, mi, asteptat in (("18.06.2021, 34,5 mm în 2 h", 34.5, 120, 2), ("18.06.2021, 34,5 mm în 4 h", 34.5, 240, 1), ("23.06.2021, 80 mm în 1 h", 80, 60, 3),
                               ("11.09.2024, 25 mm în 30 min", 25, 30, 2), ("20.06.2021, 60 mm în 3 h", 60, 180, 3), ("ploaie obișnuită, 10 mm în 3 h", 10, 180, 0)):
    k, _ = nivel([0] * 12, const(mm, mi)); print(nume, "→ treapta", k); assert k == asteptat, k
assert nivel([0] * 12, const(80, 60), cel=2)[0] == 0                       # două celule izolate nu declanșează
x = nivel([0] * 11 + [15], [(m, 30 if m == 0 else 0) for m in range(0, 241, 10)])[1]; print("continuă:", x["continua"]); assert x["continua"]["niv"] >= 2 and x["rows"][0]["niv"] == 0
assert nivel([0] * 12, [(m, 0) for m in range(0, 241, 10)])[1]["continua"]["niv"] == 0
P2 = {d: np.vstack([P[d][:20] * 1.1, P[d][20:]]) for d in o.D}; q, w = seria([0] * 12, [(m, 0) for m in range(0, 241, 10)])
assert o.calcul(q, L, P2, w * 0)["praguri"][0] == [12.8, 18.6, 26.2]        # pe pagină: pragurile orașului, nu ale primei celule
print("OK")
