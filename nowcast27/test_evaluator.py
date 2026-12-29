"""Testele evaluatorului. Câmpurile sunt artificiale și verifică numai numărătoarea, nu priceperea."""
import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import evaluator as e
D = np.ones((60, 60), bool); Z = lambda: np.zeros((60, 60))


class Evaluator(unittest.TestCase):
    def test_uscat_cu_alarme_false(s):
        """cazul din mandat: 400 de pixeli prognozați greșit peste un câmp uscat intră cu 400 de alarme false și FSS 0"""
        F = Z(); F[:20, :20] = 2; E = e.Evaluare(); s.assertEqual(E.adauga("a", "z1", 120, Z(), {"nou": F, "pers": Z()}, D), e.OK); s.assertEqual(E.total(120, "toate", "nou", .5).tolist(), [0, 0, 400, 3200]); s.assertEqual(E.total(120, "toate", "pers", .5).tolist(), [0, 0, 0, 3600]); s.assertEqual(E.fss_total(120, "toate", "nou", .5, 5), 0); s.assertTrue(np.isnan(E.fss_total(120, "toate", "pers", .5, 5)))
    def test_celula_mica(s): O = Z(); O[30, 30] = 10; E = e.Evaluare(); E.adauga("a", "z", 60, O, {"x": Z()}, D); s.assertEqual(E.total(60, "toate", "x", 5.).tolist(), [0, 1, 0, 3599])
    def test_lipsa_nu_e_zero(s):
        O = Z(); O[:, :10] = np.nan; F = Z() + 1; F[:, 50:] = np.nan; E = e.Evaluare(); E.adauga("a", "z", 60, O, {"x": F, "y": Z()}, D); s.assertEqual(E.total(60, "toate", "x", .5).sum(), 60 * 40); s.assertEqual(E.total(60, "toate", "y", .5).sum(), 60 * 40, "masca este comună"); E.adauga("b", "z", 60, None, {"x": F, "y": Z()}, D); E.adauga("c", "z", 60, Z(), {"x": None, "y": Z()}, D); O[:, :40] = np.nan; E.adauga("d", "z", 60, O, {"x": Z(), "y": Z()}, D)
        s.assertEqual(dict(E.stari), {(60, e.OK): 1, (60, e.FARA_ADEVAR): 2, (60, e.FARA_PROGNOZA): 1}); s.assertEqual(E.total(60, "toate", "y", .5).sum(), 60 * 40, "abținerea nu este corect uscat")
    def test_strat_pe_pixel(s): O = Z(); O[5, 5] = O[50, 50] = 3; m = np.zeros_like(D); m[:20] = True; E = e.Evaluare(); E.adauga("a", "z", 120, O, {"x": O}, D, pixeli={"fără ecou": m}); s.assertEqual(E.total(120, "fără ecou", "x", 2.).tolist(), [1, 0, 0, 1199]); s.assertEqual(E.total(120, "toate", "x", 2.)[0], 2)
    def test_fss(s):
        O, F = Z(), Z(); O[20:30, 20:30] = 1; F[20:30, 22:32] = 1; x = [1 - a / b for a, b in (e.fss(F, O, D, .5, n) for n in (1, 5, 11, 21))]; s.assertAlmostEqual(x[0], .8); s.assertEqual(x, sorted(x)); s.assertEqual(e.fss(O, O, D, .5, 5)[0], 0)
    def test_brier(s):
        p = np.full((60, 60), .3); O = Z(); O[:18] = 1; b, n, R = e.brier(p, O, D, .5); s.assertAlmostEqual(b / n, .3 * .49 + .7 * .09); s.assertAlmostEqual(R[3, 1] / R[3, 0], .3); s.assertAlmostEqual(R[3, 2] / R[3, 0], .3)
        with s.assertRaises(ValueError): e.brier(p * 100, O, D, .5)
    def test_obiecte(s): O, F = Z(), Z(); O[5:8, 5:8] = 5; O[40:43, 40:43] = 5; F[5:8, 9:12] = 5; F[20:22, 50:52] = 5; s.assertEqual(e.obiecte(F, O, D, 2.), (0, 2, 2)); s.assertEqual(e.obiecte(F, O, D, 2., dist=2), (1, 1, 1))
    def test_cumul(s): c = [Z() + 6] * 13; m = list(range(0, 61, 5)); s.assertAlmostEqual(e.cumul(c, m, 0, 60, 5)[0, 0], 6); s.assertIsNone(e.cumul(c[:-1], m[:-1], 0, 60, 5))
    def test_diferenta(s):
        r = np.random.default_rng(1); E = e.Evaluare(praguri=(.5,), scari=(1,))
        for z in range(12):
            O = (r.random((60, 60)) < .2) * 1.; a = O * (r.random((60, 60)) < .3); b = O * (r.random((60, 60)) < .5); E.adauga(z, "e%d" % (z // 2), 180, O, {"ref": a, "nou": b}, D)
        R, n = E.diferenta(180, "toate", "ref", "nou", .5); s.assertEqual(n, 6); s.assertGreater(R["POD"][1], .1); s.assertEqual(R["FA"][0], 0); R, n = E.diferenta(180, "toate", "ref", "ref", .5); s.assertEqual(R["POD"], (0, 0, 0))


if __name__ == "__main__": unittest.main()
