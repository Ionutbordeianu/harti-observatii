"""Metoda de inundații: ploi sintetice cu rezultat cunoscut (23.12.2026). Fără date externe."""
import numpy as np
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import idf_ro, drumuri_inundatii as dfl, inundatii_tara as it

N = it.N; T0 = datetime(2027, 6, 1, 12, tzinfo=timezone.utc)


def fals(dur=1, zona=5):
    z = np.full(N, zona); H = SimpleNamespace()
    H.urb = np.zeros(N, bool); H.urb[:3] = True
    H.ci = np.array([0]); H.dur = np.array([dur])
    H.thr = np.array([[[float(idf_ro.depth(zona, T, d)) for T in idf_ro.TS] for d in it.DURS]])
    H.thr_pt = {d: np.stack([dfl.idf_depth(T, d, z) for T in idf_ro.TS], -1) for d in it.URB_D}
    H.thr2 = {d: idf_ro.depth2(z, d) for d in it.URB_D}
    H.basin_mean = lambda X: X[:1].astype(float)
    return H


def serie(mm, start_min, dur_min, pas=5, ore=4):
    """ploaie uniformă de mm în dur_min minute, începând la start_min după T0; 12 ore uscate înainte"""
    obs = [(T0 - timedelta(hours=k), np.zeros(N)) for k in range(11, -1, -1)]; fc = []
    for m in range(0, ore * 60 + 1, pas):
        fc.append((T0 + timedelta(minutes=m), np.full(N, mm * 60.0 / dur_min if start_min < m <= start_min + dur_min else 0.0)))
    pts = dfl.cumulative(None, obs, fc)
    return pts, [(t, c[:1]) for t, c in pts]


def ora(H, s, h):
    c, r, p, u, A = it.hazard_hour(H, *s, T0 + timedelta(hours=h)); return int(c[0]), float(r[0]), int(u[0]), A


def test():
    d5, d10 = (float(idf_ro.depth(5, T, .25)) for T in (5, 10)); H = fals()
    # 15 minute de ploaie torențială, între ploaia de 5 și cea de 10 ani: metoda veche (1 h / 3 h) nu o vedea
    # (prognoza vine din 5 în 5 minute și se interpolează liniar, deci vârful de 15 minute păstrează ~83 % din ploaie)
    mm = 1.2 * (d5 + d10) / 2; s = serie(mm, 20, 15); u = ora(H, s, 1)[2]
    vechi = it.hazard_at(H, *s, T0 + timedelta(hours=1))[5]
    v = max(dfl.classify_thr(vechi[d][:1], H.thr_pt[d][:1])[0] for d in (1, 3))
    print("%.1f mm în 15 min: clasa nouă %d, clasa veche %d" % (mm, u, v)); assert u == 1 and v == 0
    # 1 oră de ploaie de 20 de ani căzută 12:30–13:30: la ore întregi se vedea doar jumătate
    mm = float(idf_ro.depth(5, 20, 1)) * 1.10; s = serie(mm, 30, 60); vp = 0; np_ = 0
    for h in (1, 2):
        vp = max(vp, int(it.hazard_at(H, *s, T0 + timedelta(hours=h))[0][0])); np_ = max(np_, ora(H, s, h)[0])
    print("vale, %.1f mm în 12:30–13:30: clasa nouă %d, clasa veche %d" % (mm, np_, vp)); assert np_ == 3 and vp == 0
    # pragul de 2 ani: între 2 și 5 ani → 8; sub 2 ani → 0
    p2 = float(idf_ro.depth2(5, 1)); assert 18 < p2 < 23
    lent = lambda mm: ora(H, serie(mm, 0, 60), 1)[2]
    assert lent(p2 * 1.1) == 8 and lent(p2 * 0.8) == 0, (lent(p2 * 1.1), lent(p2 * .8))
    for z in range(1, 11):                                    # monotonia pragurilor, toate zonele și duratele
        for d in (.25, .5, 1, 3):
            q = [float(idf_ro.depth2(z, d))] + [float(idf_ro.depth(z, T, d)) for T in idf_ro.TS]; assert np.all(np.diff(q) > 0)
        for T in idf_ro.TS:
            q = [float(idf_ro.depth(z, T, d)) for d in (.25, .5, 1, 2, 3, 6, 12)]; assert np.all(np.diff(q) >= -1e-9)
    # ploaia lipsă
    c, u = np.zeros(1, np.int8), np.zeros(N, np.int8); t = T0 + timedelta(hours=1); m = np.ones(N, bool); t0 = T0 - timedelta(hours=12)
    a = it.lipsa(H, [(T0 + timedelta(minutes=30), m)], t0, t, c, u); assert a[0][0] == 7 and a[1][0] == 7 and a[1][5] == 0
    a = it.lipsa(H, [(T0 - timedelta(hours=8), m)], t0, t, c, u); assert a[0][0] == 0 and a[1][0] == 0   # prea veche pentru 1–3 h
    H12 = fals(12); a = it.lipsa(H12, [], T0 - timedelta(hours=3), t, c, u); assert a[0][0] == 7         # istoric de 3 h la o vale de 12 h
    a = it.lipsa(H12, [], t0, t, c, u); assert a[0][0] == 0


def test_ploaie_necunoscuta():
    import drumuri as d
    r = np.array([1.0, 0.0, 2.0]); k = d.rain_known({"rain": r, "rmiss": np.array([False, True, False])})
    assert np.isnan(k[1]) and k[0] == 1 and np.isfinite(d.rain_known({"rain": r})).all()


def test_recomandare():
    import drumuri as d
    n = 3; z = np.zeros(n)
    s = {"st": np.array([3, 4, 1]), "Ts": np.array([0.0, -0.1, 3.0]), "S": z, "W": np.array([0, 0, .1]), "I": np.array([.03, .03, 0]), "frost": z}
    r = d.recommend([s], [0], route=np.array([[.01, 0, .99], [0, .01, .99], [0, 0, 1.]]))[0]
    print("recomandări:", r); assert r[0] >= 2 and r[1] >= 2 and r[2] == 1


if __name__ == "__main__":
    test(); test_ploaie_necunoscuta(); test_recomandare(); print("OK")
