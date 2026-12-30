import datetime as dt, os, sys, unittest
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]; import ci_antrenare as t, ci_arhiva as ca
class T(unittest.TestCase):
    def test_numai_rulari_publicate(s):
        P = {"202607010000_%d" % h: "2026-07-01T07:%02d:00+00:00" % (30 + h) for h in (6, 9, 12, 15, 18)}; f = lambda h, m: t.rulare(P, dt.datetime(2026, 7, 1, h, m, tzinfo=t.UTC)); s.assertIsNone(f(7, 40)); s.assertEqual(f(8, 0), "202607010000"); P.pop("202607010000_9"); s.assertIsNone(f(9, 0))
    def test_biliniar(s): la, lo = np.arange(50, 40, -.25), np.arange(18, 34, .25); C = la[:, None] * 2 + lo; np.testing.assert_allclose(t.biliniar(C, la, lo, np.array([45.43, 45.]), np.array([28.05, 28.])), [118.91, 118]); s.assertTrue(np.isnan(t.biliniar(C, la, lo, np.array([60.]), np.array([28.]))[0]))
    def test_invatarea_nu_vede_ziua(s): X = np.array([[1.], [3.], [1000.], [np.nan]]); a = t.pregateste(X, np.array([True, True, False, True])); s.assertEqual(a[:2, 0].tolist(), [-1, 1]); s.assertEqual(a[3].tolist(), [0, 1])
    def test_pragul(s): s.assertEqual(t.prag_csi(np.array([.9, .8, .7, .1]), np.array([1, 1, 0, 0])), .8)
    def test_nor_fara_temperatura_este_necunoscut(s):
        F_ = ca.FORMA; o = np.ones((2, *F_)) * 25; n = o * 0; Z = {"n_pix": o, "n_nor": n, "n_sub_273": n, "n_sub_253": n, "m_pix": o, "m_calit_1": o, "m_stare_2": n, "m_stare_3": o, "g_k_index": n + np.nan, "g_lifted_index": n}; e = dt.datetime(2026, 7, 1, 12, tzinfo=t.UTC); a = lambda: t.din_satelit(Z, ([], []), 1, e, np.array([45.]), np.array([26.])); x = a(); s.assertTrue(np.isnan([x["sub0"][0], x["fulgere30"][0], x["k"][0]]).all()); s.assertAlmostEqual(x["acoperire"][0], 1); Z["m_stare_3"] = n; x = a(); s.assertEqual((x["sub0"][0], x["crestere"][0]), (0, 0))
if __name__ == "__main__": unittest.main()
