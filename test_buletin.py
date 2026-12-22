import copy
import json
import unittest
from datetime import datetime, timedelta, timezone

import buletin as b

ST = [["gl", "Galați", 28.032308, 45.472934, 69], ["br", "Brăila", 27.919706, 45.206594, 14.5], ["tj", "Târgu Jiu", 23.2594, 45.0403, 203]]
ZI = "22-12-2026&nbsp;ora&nbsp;22:00"


def f(nume, x, y, t, rh, vant, ora=ZI):
    return {"type": "feature", "geometry": {"coordinates": [str(x), str(y)]},
            "properties": {"nume": nume, "tempe": t, "umezeala": rh, "vant": vant, "actualizat": ora}}


def data():
    return {"date": "2026-12-22T22:00:00+02:00", "features": [
        f("GALATI", 3120537.62, 5696280.99, "10.1", 95, "3.9 m/s, directia : SSE"),
        f("BRAILA", 3108003.58, 5654104.24, "10.0", "indisponibil", "calm"),
        f("TARGU JIU", 2589216.85, 5627920.61, "indisponibil", 99, "1.0 m/s, directia : N"),
        f("RANCA", 2636973.2, 5667555.9, "1.5", 90, "3.3 m/s, directia : VSV")]}


class TestBuletin(unittest.TestCase):
    now = datetime(2026, 12, 22, 20, 25, tzinfo=timezone.utc)

    def test_citire(self):
        t, rows, miss = b.parse(data(), ST)
        self.assertEqual(t, datetime(2026, 12, 22, 20, tzinfo=timezone.utc))
        self.assertEqual(rows["gl"], [3.9, None, 10.1, 157.5, None, 9.3, None, None, None, b.MARK])
        self.assertEqual(rows["br"], [0.0, None, 10.0, None, None, None, None, None, None, b.MARK])
        self.assertNotIn("tj", rows); self.assertEqual(miss, ["RANCA"])

    def test_ora_veche_si_vant(self):
        D = data(); D["features"][0]["properties"]["actualizat"] = "22-12-2026&nbsp;ora&nbsp;21:00"
        self.assertNotIn("gl", b.parse(D, ST)[1])
        for x in ("indisponibil", None, "99.0 m/s, directia : N", "3.0 m/s, directia : XX"):
            self.assertEqual(b.wind(x), (None, None))
        self.assertEqual(b.wind("2 m/s, directia : V"), (2.0, 270.0)); self.assertEqual(b.wind("2 m/s, directia : SV")[1], 225.0)

    def store(self, ore):
        k = (self.now - timedelta(hours=ore)).strftime("%Y-%m-%dT%H")
        return {"s%d" % i: {k: [1.0, None, 5.0, 90.0, 0.0, 3.0, None, None, None]} for i in range(60)}

    def run_(self, S, D=None, now=None):
        old, b.MIN_ST = b.MIN_ST, 2
        try:
            return b.complete(S, ST, now or self.now, lambda: D or data())
        finally:
            b.MIN_ST = old

    def test_numai_la_intarziere(self):
        def no():
            raise AssertionError("nu trebuia cerut")
        self.assertEqual(b.complete(self.store(1), ST, self.now, no), 0)
        S = self.store(10); self.assertEqual(self.run_(S), 2)
        self.assertEqual(b.last_full(S), "2026-12-22T10")            # rândurile din buletin nu ascund oprirea
        self.assertEqual(self.run_(S), 2)

    def test_eumetnet_are_intaietate(self):
        S = self.store(10); full = [4.0, 8.0, 10.2, 160.0, 0.4, 9.1, None, None, None]; S["gl"] = {"2026-12-22T20": list(full)}
        self.assertEqual(self.run_(S), 1); self.assertEqual(S["gl"]["2026-12-22T20"], full)

    def test_buletin_vechi_sau_incomplet(self):
        S = self.store(10); c = copy.deepcopy(S)
        self.assertEqual(self.run_(S, now=self.now + timedelta(hours=5)), 0)
        self.assertEqual(b.complete(S, ST, self.now, data), 0)        # sub MIN_ST stații
        self.assertEqual(S, c)
        with self.assertRaises(ValueError):
            b.parse(dict(data(), date="2026-12-22T22:00:00"), ST)

    def test_programe(self):
        import drumuri, evaluare, obs_harti
        t = datetime(2026, 12, 22, 20, tzinfo=timezone.utc); S = self.store(10); self.run_(S)
        self.assertEqual(drumuri.an_src(S, t), "buletin"); self.assertEqual(drumuri.an_src(S, t - timedelta(hours=10)), "eumetnet")
        self.assertEqual(obs_harti.hour_src([S["gl"]["2026-12-22T20"], None]), "statii-buletin")
        self.assertEqual(obs_harti.hour_src([[1, 1, 1, 1, 1, 1]]), "statii")
        for v in evaluare.VARS:
            self.assertIsNone(evaluare.obs_value(S["gl"], t, v))
        self.assertAlmostEqual(drumuri.st_uv(S["gl"]["2026-12-22T20"], "v"), 3.6, 1); self.assertIsNone(drumuri.st_uv(S["br"]["2026-12-22T20"], "u"))
        json.dumps(S)


if __name__ == "__main__":
    unittest.main()
