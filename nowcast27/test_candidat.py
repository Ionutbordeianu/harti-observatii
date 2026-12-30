import os, sys, unittest
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, A); import candidat as c; from regim import Regim
class T(unittest.TestCase):
    def test_contraexemplul_auditului(s):
        """8234746144: 2 origini convective și 2 fără ecou într-un bloc 2 × 2; extrapolare 1, S-PROG 9: la 1 km apoi media ar da 5, înghețat dă 1"""
        N = 200; z = np.full((N, N), np.nan); z[100:102, 100:102] = 45; r = np.where(np.isfinite(z), 20., 0.); R = Regim(r, z); y, x = np.mgrid[:N, :N].astype(np.float32); ox = x.copy(); oy = y.copy(); L = 60; d = c.origine2  # raza 28 km
        ox[100, 100] = ox[101, 100] = 100; ox[100, 101] = ox[101, 101] = 160; lag, sp = np.full((N, N), 1.), np.full((N, N), 9.); f1 = c.d2(np.where(R.la(L, oy, ox) == 0, sp, lag)); f2, a = c.inghetat2(lag, sp, R, L, d((oy, ox), 0, 0)); s.assertEqual((f1[50, 50], f2[50, 50]), (5., 1.)); s.assertTrue(set(np.unique(f2)) <= {1., 9.}); s.assertTrue(a.any())
    def test_desfasurarea_la_1_km(s):
        g = np.random.default_rng(1); l, p = g.random((60, 61)), g.random((60, 61)); p[5, 5] = l[9, 9] = np.nan; a = g.random((30, 30)) < .5; a &= np.isfinite(c.d2(p)); f1 = c.inghetat1(l, p, a); np.testing.assert_allclose(c.d2(f1), np.where(a, c.d2(p), c.d2(l)), rtol=1e-12); s.assertTrue(np.isnan(f1[9, 9]) or a[4, 4])
    def test_o_singura_definitie(s):
        """bancul și hărțile nu mai au voie să aibă alegerea scrisă a doua oară"""
        for f in ("banc_0_3.py", "vizual.py"): t = open(os.path.join(A, f), encoding="utf-8").read(); s.assertIn("candidat", t); s.assertNotIn("== 0) & np.isfinite", t); s.assertNotIn("c0 & np.isfinite", t)
if __name__ == "__main__": unittest.main()
