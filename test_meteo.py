"""Verificări numerice locale folosind numpy și biblioteca standard."""
from datetime import datetime, timezone
from pathlib import Path
import json
import tempfile
import unittest

import numpy as np
import evaluare
import galati_local


class Verificari(unittest.TestCase):
    def test_decupaj(self):
        a = np.zeros((123, 123))
        a[61, 61] = 2.51
        a[1, 61] = np.nan
        a[61, 121] = 0.1
        g = galati_local.crop(a, 61, 61)
        self.assertEqual(len(g), 14641)
        self.assertEqual((g[0], g[60], g[60*121+60], g[60*121+120], g[-1]), (-1, -1, 251, 10, -1))

    def test_termene(self):
        state = dict(gi=60, gj=60, kx=78, ky=111, center=[45.4353, 28.008])
        frame = dict(t="2026-12-15T07:40Z", key="202612150740")
        a = np.zeros((121, 121))
        with tempfile.TemporaryDirectory() as d:
            for fc, expected in [([(5, a+1), (7, a), (120,a), (125, a)], {"0", "5", "120"}), ([], {"0"})]:
                galati_local.export(d, frame, state, a, fc)
                s = (Path(d)/"galati.js").read_text()
                self.assertEqual(set(json.loads(s.split("=", 1)[1].strip()[:-1])["grids"]), expected)

    def test_integrala(self):
        t = datetime(2026, 12, 15, 7, tzinfo=timezone.utc)
        rate = {m: np.array([m / 30., np.nan]) for m in range(0, 61, 10)}
        _, _, values, _ = evaluare.series_hourly(t, rate, {}, {}, 360, 2)
        self.assertAlmostEqual(values["P"][0, 0], 1.)
        self.assertTrue(np.isnan(values["P"][0, 1]))
        _, _, values, _ = evaluare.series_hourly(t, {0: rate[0], 60: rate[60]}, {}, {}, 360, 2)
        self.assertEqual(values["P"].size, 0)

    def test_precipitatii(self):
        a = evaluare.blank("P")
        f = np.array([1., 0., 1., 0.])
        o = np.array([1., 1., 0., 0.])
        evaluare.add(a, "P", f-o, f, o)
        s = evaluare.scores(a, "P")
        self.assertEqual((s["pod1"], s["far1"], s["csi1"]), (.5, .5, .33))


if __name__ == "__main__":
    unittest.main()
