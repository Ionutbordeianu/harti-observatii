import datetime as dt, io, contextlib, os, sys, unittest, warnings
import numpy as np
warnings.simplefilter("ignore"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import steps_model as s
E = dt.datetime(2026, 7, 1, 12, tzinfo=s.UTC)
class T(unittest.TestCase):
    def test_rata_pastreaza_ploaia_orei(s_):
        """cazul auditului: 6 mm numai în ora r+4 … r+5. Suma pașilor dă 6 în ora ei și 0 în următoarea"""
        X = np.zeros((10, 1, 1), np.float32); X[4] = 6; r = E - 4 * dt.timedelta(hours=1); y = s.rata(X, r, E)[1:, 0, 0]; s_.assertAlmostEqual(y[:12].sum() / 12, 6); s_.assertEqual(y[12:].sum(), 0); s_.assertIsNone(s.rata(X[:5], r, E)); y = s.rata(X, r, E + 30 * dt.timedelta(minutes=1))[1:, 0, 0]; s_.assertAlmostEqual(y.sum() / 12, 3)
    def test_ora_lipsa_nu_devine_ploaie(s_): X = np.full((10, 1, 1), 10, np.float32); X[3] = np.nan; r = E - 4 * dt.timedelta(hours=1); y = s.rata(X, r, E); s_.assertTrue(np.isnan(y[0, 0, 0])); s_.assertTrue((y[1:] == 10).all())
    def test_in_afara_domeniului_nu_se_inventeaza(s_):
        P = np.full((1, 97, 177), 6, np.float32); X, ok = s.pe_radar(P, np.array([42., 45.4375, 49.5]), np.array([19., 28., 31.])); s_.assertEqual(ok.tolist(), [[False] * 3, [False, True, False], [False] * 3]); s_.assertEqual(X[0, 1, 1], 6); s_.assertTrue(np.isnan(X[0][~ok]).all()); P = np.arange(97 * 177, dtype=np.float32).reshape(1, 97, 177); s_.assertEqual(s.pe_radar(P, np.array([45.4375]), np.array([28.]))[0][0, 0, 0], P[0, 39, 136])
    def test_modelul_intra_dar_nu_aduce_singur_o_furtuna(s_):
        """CARACTERIZARE, nu dorință: ploaia modelului schimbă prognoza, dar o celulă care există NUMAI în model, lângă un ecou radar persistent, nu apare cu ponderile „bps” ale metodei. Dacă biblioteca se schimbă, testul o arată"""
        y, x = np.mgrid[:200, :300]; g = np.random.default_rng(3); b = lambda a, c, r, h: h * np.exp(-((y - a) ** 2 + (x - c) ** 2) / (2 * r * r)); R = np.stack([b(100, 60 + k, 14, 12) * (1 + .1 * g.random(y.shape)) for k in range(6)]).astype(np.float32); X = [np.stack([b(100, 65 + k, 14, 12) + b(100, 230, 16, h * min(max(k - 6, 0) / 12, 1)) for k in range(37)])[None].astype(np.float32) for h in (0., 12.)]
        with contextlib.redirect_stdout(io.StringIO()): Y = [np.nan_to_num(s.prognoza(R, q, E, membri=2)) for q in X]
        w = (y - 100) ** 2 + (x - 230) ** 2 < 100; s_.assertEqual(Y[0].shape, (2, 36, 200, 300)); s_.assertGreater(np.abs(Y[0] - Y[1]).max(), .1); s_.assertLess((Y[1][:, 23][:, w] >= .5).mean(), .05)
if __name__ == "__main__": unittest.main()
