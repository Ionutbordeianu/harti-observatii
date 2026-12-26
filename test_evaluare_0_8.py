"""Comparația pereche 0–8 h: regulile care nu trebuie încălcate."""
import unittest

import numpy as np

import evaluare_0_8 as E


class Fals:
    """trei stații × 12, o emitere, trei modele cu câte două rulări"""
    def __init__(self):
        n = 36; self.gal = np.arange(n) < 5; self.obs = {10: np.linspace(0, 2, n)}; v = lambda x: np.full(n, float(x)); t = lambda h: h * 3600
        self.F = {"radar": {(t(8), 10): (v(1), 0)}, "drumuri": {}}; self.mg = {}
        for i, m in enumerate(E.MODELE):
            self.F[m] = {(t(0), 10): (v(i), t(5)), (t(6), 10): (v(9), t(8) + 1)}      # a doua rulare a fost reținută după emitere

    model = E.Date.model


class Teste(unittest.TestCase):
    def test_nu_se_folosesc_rulari_din_viitor(self):
        D = Fals(); self.assertEqual(D.model("ICON", 8 * 3600, 10)[0], 1.0); self.assertEqual(D.model("ICON", 9 * 3600, 10)[0], 9.0); self.assertIsNone(D.model("ICON", 3600, 10))

    def test_aceleasi_perechi(self):
        D = Fals(); D.F["ICON"][0, 10][0][3] = np.nan; D.obs[10][4] = np.nan; X = E.perechi(D, "radar", E.MODELE, (60, 120))
        self.assertEqual({X[k].shape[-1] for k in ("obs", "radar", "ICON", "ECMWF", "membri", "media modelelor")}, {34}); self.assertFalse(np.isnan(X["obs"]).any())
        self.assertEqual(E.perechi(D, "radar", E.MODELE, (60, 120), "galati")["obs"].size, 3)

    def test_model_absent_scoate_ora(self):
        D = Fals(); D.F["ICON"].clear(); self.assertIsNone(E.perechi(D, "radar", E.MODELE, (60, 120)))

    def test_scor(self):
        s = E.scor(np.array([0, 1, 1, 0.]), np.array([0, 1, 0, 1.])); self.assertEqual((s[1.0]["POD"], s[1.0]["FAR"], s[1.0]["BIAS"], s["MAE"]), (.5, .5, 1.0, .5)); self.assertAlmostEqual(s[1.0]["CSI"], 1 / 3); self.assertIsNone(s[5.0]["POD"]); self.assertIsNone(s[5.0]["CSI"])

    def test_distributia_membrilor(self):
        M = np.random.default_rng(0).gamma(.3, 1, (3, 300)); p, m = E.media_distributie(M), E.media(M)
        self.assertGreater(p.max(), m.max()); self.assertTrue((np.diff(p[np.argsort(m, kind="stable")]) >= 0).all()); self.assertAlmostEqual(p.mean(), M.mean(), 1)
        q = np.arange(9.); np.testing.assert_array_equal(E.media_distributie([q, q, q]), q)

    def test_ora_din_pagina(self):
        c = {"f%d" % L: np.array([1.0 + L / 60]) for L in [*range(10, 121, 10), *range(150, 481, 30)]}; c["a60"] = np.array([7.0])
        o = E.orar(c, 0); self.assertEqual(sorted(o), list(range(60, 481, 60))); self.assertEqual(o[60][0], 7.0); self.assertAlmostEqual(o[120][0], 2.5); self.assertAlmostEqual(o[480][0], 8.5)
        self.assertEqual(sorted(E.orar(c, 30)), list(range(90, 451, 60)))                # prima jumătate de oră nu e acoperită: lipsește, nu e zero

    def test_brier(self):
        M = np.array([[1, 0], [1, 0.]]); self.assertEqual(E.brier(M, np.array([1, 0.]), 1.0), (0.0, 1.0)); self.assertIsNone(E.brier(M, np.zeros(2), 1.0)[1])

    def test_datele_din_depozit(self):
        D = E.Date("date_proba/prognoze_0_8.npz.xz"); self.assertEqual(len(D.ids), 160); self.assertEqual(int(D.gal.sum()), 14)
        for n in E.MODELE + E.IMGW:
            self.assertTrue(D.F[n])


if __name__ == "__main__":
    unittest.main()
