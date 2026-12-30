import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cape_ajustat as c
NIV = (1000, 925, 850, 700, 600, 500, 400, 300)
def sondaj(td=292., t2=302., rh=(65, 65, 65, 50, 40, 35, 30, 30)): return c.profil(np.array([1010.]), np.array([t2]), np.array([td]), NIV, np.array([[301., 295, 289, 279, 271, 260, 245, 228]]), np.array([rh], float))
class T(unittest.TestCase):
    def test_saturatia(s): s.assertAlmostEqual(float(c.es(np.array(293.15))), 23.4, delta=.2); s.assertAlmostEqual(float(c.qs(np.array(293.15), 1000.)), .0147, delta=.0003)
    def test_coloana(s): p = np.maximum(1000 - np.arange(71) * 10., 300)[None]; s.assertAlmostEqual(float(c.tcwv(p, np.full(p.shape, .01))[0]), .01 * 70000 / c.G, places=6)
    def test_masa_se_pastreaza(s):
        p, T, q = sondaj(); w = c.tcwv(p, q)
        for fel in c.FEL:
            for d in (-4., 0., 4.): Q = c.ajusteaza(p, T, q, w + d, fel); s.assertAlmostEqual(float(c.tcwv(p, Q)[0]), float(w[0] + d), places=3); s.assertTrue((Q >= 0).all() and (Q <= np.maximum(c.qs(T, p), q) * (1 + 1e-6)).all())
        jos = p >= p[:, :1] - 150; s.assertTrue(np.allclose(c.ajusteaza(p, T, q, w + 3, "jos")[~jos], q[~jos])); s.assertTrue(np.allclose(c.ajusteaza(p, T, q, w + 3, "sus")[jos], q[jos]))
    def test_imposibil_nu_devine_zero(s): p, T, q = sondaj(); w = c.tcwv(p, q); s.assertTrue(np.isnan(c.ajusteaza(p, T, q, w + 60, "jos")).all()); s.assertTrue(np.isnan(c.ajusteaza(p, T, q, w * 0 + 1, "jos")).all()); s.assertTrue(np.isnan(c.ajusteaza(p, T, q, w * np.nan, "forma")).all())
    def test_fara_ajustare_identic(s): p, T, q = sondaj(); s.assertTrue(np.allclose(c.ajusteaza(p, T, q, c.tcwv(p, q), "forma"), q))
    def test_cape(s):
        C, I = c.cape_cin(*sondaj()); s.assertTrue(500 < C[0] < 4000); s.assertGreaterEqual(I[0], 0); s.assertGreater(c.cape_cin(*sondaj(td=295.))[0][0], C[0]); X = c.cape_cin(*sondaj(td=268., t2=285., rh=(10,) * 8)); s.assertEqual(X[0][0], 0); s.assertTrue(np.isnan(X[1][0]))
    def test_locul_umezelii_conteaza(s): p, T, q = sondaj(); w = c.tcwv(p, q); a, b = (c.cape_cin(p, T, c.ajusteaza(p, T, q, w + 4, x))[0][0] for x in ("jos", "sus")); s.assertGreater(a, b + 200)
    def test_nivel_lipsa(s): p, T, q = c.profil(np.array([1010.]), np.array([300.]), np.array([290.]), NIV, np.full((1, 8), np.nan), np.full((1, 8), 50.)); s.assertTrue(np.isnan(c.cape_cin(p, T, q)[0]).all())
if __name__ == "__main__": unittest.main()
