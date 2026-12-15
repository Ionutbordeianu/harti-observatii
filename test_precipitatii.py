from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import json
import tempfile
import unittest

import numpy as np
from precipitatii import GALATI, verifica, ajustare, compara, scoruri, total_ora, vecinatati
from radar_galati import bilinear


class TestPloaie(unittest.TestCase):
    def test_vecinatati(self):
        field = np.full((40, 40), 2.)
        field[10, 10] = np.nan
        for f in vecinatati(field):
            np.testing.assert_allclose(f, 2)
        field[:] = 0
        field[20, 20] = 8
        small, large = vecinatati(field)
        self.assertLess(large[20, 20], small[20, 20])
        self.assertLess(small[20, 20], .01)

    def test_lipsa_si_praguri(self):
        values = np.array([0, .05, .06, .85, 5, np.nan])
        a, b = ajustare(60, values, values, values)
        self.assertAlmostEqual(a[2], .1)
        self.assertAlmostEqual(b[1], .1)
        self.assertLess(a[1], .1)
        for f in (a, b):
            self.assertTrue(np.isnan(f[-1]))
            np.testing.assert_allclose(f[[0, 3, 4]], [0, 1, 5])
        with self.assertRaises(ValueError):
            ajustare(130, values, values, values)

    def test_ora(self):
        rate = np.arange(7, dtype=float)
        self.assertEqual(total_ora(rate), 3.)
        rate[1] = np.nan
        self.assertTrue(np.isnan(total_ora(rate)))
        with self.assertRaises(ValueError):
            total_ora(rate[:6])

    def test_scoruri_perechi(self):
        row = scoruri([1, 0, 1, 1, None], [[1, 1, 0, 1, 0]]*2 + [[0, 0, 0, np.nan, 0]])
        self.assertEqual(row["actual"]["n"], 3)
        self.assertEqual(row["A"]["1"], dict(hit=1, false=1, miss=1, POD=.5, FAR=.5, CSI=.33333))
        self.assertIsNone(row["B"]["1"]["FAR"])

    def test_prospectiv(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/"data").mkdir()
            file = folder/"data/stations.js"
            st = [[GALATI, "", 0, 0], ["b", "", 1, 0]]
            def write(rows):
                file.write_text("var s="+json.dumps(dict(st=rows, h={"2026-12-13T02": {"pr": [0, 1]}}))+";")
            write(st)
            radar = SimpleNamespace(CACHE=d, HERE=d, CENTER=(0, 0), YN=1, XW=0, KY=1, KX=1,
                                    NC_DT=5, bilinear=bilinear)
            rate = np.array([[0., 0.], [1., 0.]])
            nl = dict(fc=[rate]*24, steps=[np.indices(rate.shape)]*24)
            t = datetime(2026, 12, 13, 0, 30, tzinfo=timezone.utc)
            self.assertEqual(compara(t, rate, nl, radar, t + timedelta(minutes=5)), {})
            write(st[::-1])
            rate[:] = 0
            self.assertEqual(compara(t, rate, nl, radar, t + timedelta(hours=4)), {})
            result = compara(t, rate, nl, radar, t + timedelta(hours=5))
            self.assertEqual(result[90]["actual"]["1"]["hit"], 1)
            data = json.loads(file.read_text().split("=")[1][:-1])
            history = json.loads((folder/"ploaie_ab_v1.json").read_text())
            local = verifica(history, data, t + timedelta(hours=5), GALATI)
            self.assertEqual(local[90]["actual"]["n"], 1)
            self.assertEqual(local[90]["actual"]["1"]["hit"], 1)
            compara(t.replace(minute=0), rate, nl, radar, t + timedelta(hours=5))
            self.assertEqual(len(json.loads((folder/"ploaie_ab_v1.json").read_text())), 1)
            self.assertEqual(compara(t, rate, nl, radar, t + timedelta(days=4)), {})
