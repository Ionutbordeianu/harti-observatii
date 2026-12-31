"""Teste de regresie. Datele de aici sunt artificiale și verifică numai mecanica, nu priceperea."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun, trasaturi as T, algoritm as A, antreneaza as N
import radar_galati as g


class Mecanica(unittest.TestCase):
    def test_grila_opera(s):                                          # colțurile din antetul OPERA
        for la, lo, j, i in ((67.0228327624372, -39.5357864125034, -.5, -.5), (31.7462153182675, -10.4345768386404, 2199.5, -.5), (67.6210371071631, 57.8119647501499, -.5, 1899.5)):
            a, b = comun.opera_ij(la, lo); s.assertAlmostEqual(float(a), j, 2); s.assertAlmostEqual(float(b), i, 2)

    def test_puncte_in_decupaj(s): s.assertTrue(T.NP > 2000 and T.QJ.min() > 60 and T.QI.min() > 60 and T.QJ.max() < 540 - 60 and T.QI.max() < 630 - 60)

    def test_aladin(s):                                               # colțul SV al domeniului este rândul 0, coloana 0
        import pyproj; x, y = pyproj.Transformer.from_crs("+proj=longlat +R=6371229", "+proj=lcc +lat_0=46.244 +lon_0=17 +lat_1=46.244 +lat_2=46.244 +R=6371229 +units=m", always_xy=True).transform(34.322952, 56.153156)
        s.assertAlmostEqual((x + 1364243.11) / 2325, 1052, 2); s.assertAlmostEqual((y + 717416.587) / 2325, 836, 2)

    def test_lipsa_nu_devine_zero(s):
        a = np.full((30, 30), np.nan); a[:, :10] = 1.0; p = T.prop(a, 5); s.assertTrue(np.isnan(p[15, 20])); s.assertAlmostEqual(p[15, 5], 1.0); s.assertTrue(np.isnan(T.mediana3(a)[15, 20]))

    def test_ecou_izolat(s): a = np.zeros((9, 9)); a[4, 4] = 300; s.assertEqual(T.mediana3(a)[4, 4], 0)

    def test_potrivirea_ca_in_productie(s):
        """K și Q din părțile liniare = funcția originală sm_apply_q, inclusiv peste ultima cuantilă"""
        r = np.random.default_rng(1)
        for y0 in (0.02, 0.6):
            F = np.maximum(r.gamma(.3, 2, (120, 120)) - .5, 0).astype(np.float32); R0 = F * y0; Q = g.sm_qmap(F, R0, np.ones(F.shape, bool)); s.assertIsNotNone(Q); fc = 0.77; Fv = F * 1.7; xq, yq = Q[0], Q[1]; hi = Fv > xq[-1]
            a = np.interp(Fv, xq, yq); b = np.zeros(F.shape)
            if xq[-1] >= .1: a = np.where(hi, max(yq[-1], 0) + (Fv - xq[-1]) * min(max(yq[-1] / xq[-1], .2), 2), a)
            BM = np.full((1, 6, 6, 4, F.size), np.nan); BM[0, 0, 1] = [a.ravel(), b.ravel(), Fv.ravel(), np.ones(F.size)]
            for c, tau in (("K", None), ("Q", g.SM_TAU)): np.testing.assert_allclose(N.referinta(BM, np.array([fc]), [3, 4, 5, 6, 7, 8], c)[0, 1], g.sm_apply_q(Fv, Q, 240, fc, tau).ravel(), rtol=2e-3, atol=2e-3)

    def test_ponderi_fara_viitor(s):
        """consensul la emiterea k nu se schimbă dacă se schimbă observațiile de după ea"""
        r = np.random.default_rng(2); nm = [k + l + "_fr" for k in "AIE" for l in "01"]; X = r.random((40, 3, 300, 6)); Y = r.random((40, 3, 300)); t = np.arange(40) * 3.0; a = A.consens(X, nm, Y, t); k = 25; Y2 = Y.copy()
        for l, L in enumerate(A.TALG): Y2[t + L > t[k], l] = 9 * r.random()
        b = A.consens(X, nm, Y2, t); np.testing.assert_array_equal(a[k], b[k]); s.assertFalse(np.array_equal(a[-1], b[-1]))

    def test_fclim_fara_viitor(s):
        r = np.random.default_rng(3); t = np.arange(30) * 3.0; tm = [3, 4, 5, 6, 7, 8]; Y = r.random((30, 6, 200)); BM = r.random((30, 6, 6, 4, 200)); a = N.fclim_cauzal(t, Y, BM, tm); Y2 = Y.copy(); k = 15
        for l, L in enumerate(tm): Y2[t + L > t[k], l] *= 5
        s.assertEqual(a[k], N.fclim_cauzal(t, Y2, BM, tm)[k])

    def test_prag(s):
        r = np.random.default_rng(4); p = r.random(5000); y = r.random(5000) < p
        for n in (0, 1, 37, 400): h = A.prag(p, y, n); s.assertLessEqual(int(((p >= h) & ~y).sum()), n); s.assertTrue(n == 0 or int(((p >= h) & ~y).sum()) == n)

    def test_prag_cu_egalitati(s): p = np.array([.5] * 10 + [.2] * 10); y = np.zeros(20, bool); s.assertLessEqual(int((p >= A.prag(p, y, 5)).sum()), 5)

    def test_calendar(s):
        for b in range(8): z0 = N.VAL0 + dt.timedelta(days=4 * b); s.assertLessEqual(z0, comun.ZI1)
        s.assertGreaterEqual((comun.ZI1 - N.VAL0).days + 1, 30); s.assertGreater(N.VAL0 + dt.timedelta(days=32), comun.ZI1)


if __name__ == "__main__": unittest.main()
