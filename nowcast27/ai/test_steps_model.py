import datetime as dt, io, contextlib, os, sys, unittest, warnings
import numpy as np
warnings.simplefilter("ignore"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import steps_model as s
E = dt.datetime(2026, 7, 1, 12, tzinfo=s.UTC)
class T(unittest.TestCase):
    def test_rata_la_mijlocul_orei(s_):
        X = np.zeros((10, 1, 1), np.float32); X[4] = 6; r = E - 4 * dt.timedelta(hours=1); y = s.rata(X, r, E)[:, 0, 0]; s_.assertAlmostEqual(y[6], 6); s_.assertAlmostEqual(y[0], 3); s_.assertAlmostEqual(y[18], 0); s_.assertIsNone(s.rata(X[:5], r, E))
    def test_punctul_cel_mai_apropiat_si_marginea(s_):
        P = np.arange(97 * 177, dtype=np.float32).reshape(1, 97, 177); X, ok = s.pe_radar(P, np.array([45.4375]), np.array([28.0, 31.0])); s_.assertEqual(X[0, 0, 0], P[0, 39, 136]); s_.assertEqual(ok.tolist(), [True, False]); s_.assertEqual(X[0, 0, 1], 0)
    def test_modelul_intra_dar_nu_aduce_singur_o_furtuna(s_):
        """CARACTERIZARE, nu dorință: ploaia modelului schimbă prognoza, dar o celulă care există NUMAI în model, lângă un ecou radar persistent, nu apare cu ponderile „bps” ale metodei. Dacă biblioteca se schimbă, testul o arată"""
        y, x = np.mgrid[:200, :300]; g = np.random.default_rng(3); b = lambda a, c, r, h: h * np.exp(-((y - a) ** 2 + (x - c) ** 2) / (2 * r * r)); R = np.stack([b(100, 60 + k, 14, 12) * (1 + .1 * g.random(y.shape)) for k in range(6)]).astype(np.float32); X = [np.stack([b(100, 65 + k, 14, 12) + b(100, 230, 16, h * min(max(k - 6, 0) / 12, 1)) for k in range(37)])[None].astype(np.float32) for h in (0., 12.)]
        with contextlib.redirect_stdout(io.StringIO()): Y = [np.nan_to_num(s.prognoza(R, q, E, membri=2)) for q in X]
        w = (y - 100) ** 2 + (x - 230) ** 2 < 100; s_.assertEqual(Y[0].shape, (2, 36, 200, 300)); s_.assertGreater(np.abs(Y[0] - Y[1]).max(), .1); s_.assertLess((Y[1][:, 23][:, w] >= .5).mean(), .05)
if __name__ == "__main__": unittest.main()
