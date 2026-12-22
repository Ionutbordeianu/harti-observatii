"""Prognoza drumurilor: termenele radarului și tipul precipitației verificat cu temperatura (22.12.2026)."""
import unittest
from datetime import datetime, timezone
from unittest import mock

import numpy as np

import drumuri as d

T0 = datetime(2026, 12, 22, 21, tzinfo=timezone.utc)
f = lambda *a: np.array([a], np.float32)


class Prognoza(unittest.TestCase):
    def test_interpolare_fara_salturi(self):
        N = {"f%d" % h: f(float(h)) for h in list(range(10, 181, 10)) + [210, 240]}
        N["frz"] = f(9.0)
        for L in (15, 135, 165, 195, 225):
            self.assertAlmostEqual(float(d.lead_field(N, "f", L)[0, 0]), L, places=4)
        self.assertIsNone(d.lead_field(N, "f", 255))
        self.assertIsNone(d.lead_field(N, "f", 0))
        self.assertIs(d.lead_type({"t130": 1, "t150": 2}, 135), 1)
        self.assertIsNone(d.lead_type({"t130": 1}, 150))

    def faza(self, tip, T, Td, r=5.0, cald=None):
        with mock.patch.object(d, "warm_layer", lambda t: None if cald is None else f(cald)), \
                mock.patch.object(d.rg, "relief_grid", lambda: np.zeros(d.rg.GLAT.shape, np.float32)), \
                mock.patch.object(d.rg, "PSL", np.s_[0:1, 0:1]):
            return [np.asarray(a)[0, 0] for a in d.surface_phase(f(tip), f(T), f(Td), f(r), T0)]

    def test_mazariche_la_9_grade_e_ploaie(self):
        for tip in (2, 3, 5):
            rain, snow, frz = self.faza(tip, 9.2, 8.5)
            self.assertEqual((round(float(rain), 3), float(snow), bool(frz)), (5.0, 0.0, False))

    def test_ninsoarea_ramane(self):
        rain, snow, _ = self.faza(3, 0.3, -0.5)
        self.assertEqual((float(rain), float(snow)), (0.0, 5.0))

    def test_ploaie_la_minus_4_fara_strat_cald_e_ninsoare(self):
        rain, snow, frz = self.faza(1, -4.0, -4.5)
        self.assertEqual((float(rain), float(snow), bool(frz)), (0.0, 5.0, False))

    def test_poleiul_doar_sub_zero(self):
        self.assertTrue(self.faza(4, -1.0, -1.5)[2]); self.assertFalse(self.faza(4, 3.0, 2.0)[2])


if __name__ == "__main__":
    unittest.main()
