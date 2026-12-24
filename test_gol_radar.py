"""golul dintre ultima oră analizată și acum: din imaginile de 5 minute, nu dintr-una singură (alerta falsă din 24.12.2026)"""
import os, tempfile
import numpy as np
from datetime import datetime, timedelta, timezone
import drumuri as d, drumuri_inundatii as dfl
rg = d.rg; rg.CACHE = tempfile.mkdtemp(); H = datetime(2026, 12, 24, 9, tzinfo=timezone.utc); tf = H + timedelta(minutes=70)
sh = rg.GLAT.shape; T = np.full((d.NY, d.NX), 8.0); Td = T - 1
d.warm_layer = lambda t: None
def scrie(f):
    for n in os.listdir(rg.CACHE): os.remove(os.path.join(rg.CACHE, n))
    for m in range(0, 71, 5):
        r = f(m)
        if r is not None: np.save(os.path.join(rg.CACHE, "comp_%s.npy" % (H + timedelta(minutes=m)).strftime("%Y%m%d%H%M")), np.full(sh, r, np.float16))
scrie(lambda m: 6.0); G = d.gol_radar(H, tf, T, Td); assert G[-1][0] == tf and abs(sum(g[1][5, 5] for g in G) - 7.0) < .01   # 6 mm/h × 70 min
scrie(lambda m: 105.0 if m == 70 else 6.0); G = d.gol_radar(H, tf, T, Td); s = sum(g[1][5, 5] for g in G); assert 10 < s < 12, s
obs = [(H - timedelta(hours=1), np.array([6.0])), (H, np.array([6.0]))]; fc = [(tf, np.array([105.0])), (tf + timedelta(minutes=10), np.array([6.0]))]
vechi = dfl.accum(dfl.cumulative(None, obs, fc), tf, 1)[0]; nou = dfl.accum(dfl.cumulative(None, obs + [(t, g[5, 5:6]) for t, g in G], fc), tf, 1)[0]
print("ploaia pe ultima oră: fără imaginile din gol %.1f mm (intensitatea unui moment nu se mai întinde), cu ele %.1f mm" % (vechi, nou)); assert vechi < 7 and nou < 12
scrie(lambda m: None if 20 <= m <= 40 else 6.0); assert d.gol_radar(H, tf, T, Td) == []
print("test_gol_radar: în regulă")
