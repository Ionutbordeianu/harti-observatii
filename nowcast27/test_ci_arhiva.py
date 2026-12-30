import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ci_arhiva as c
class T(unittest.TestCase):
    def test_celula(s): x = c.celula(np.array([42.5, 45.4353, 60, np.nan]), np.array([19., 28.048, 28, 28])); s.assertEqual(x[0], 0); i, j = divmod(x[1], c.FORMA[1]); s.assertTrue(c.LA[i] <= 45.4353 < c.LA[i + 1] and c.LO[j] <= 28.048 < c.LO[j + 1]); s.assertEqual(x[2:].tolist(), [-1, -1])
    def test_numai_ce_era_publicat(s):
        t = lambda m: dt.datetime(2026, 7, 1, 12, tzinfo=dt.timezone.utc) + dt.timedelta(minutes=m); L = [(t(-20), t(-11), "a"), (t(-10), t(1), "b")]; s.assertEqual(c.ultimul(L, t(0), 30)[2], "a"); s.assertEqual(c.ultimul(L, t(1), 30)[2], "b"); s.assertIsNone(c.ultimul(L[:1], t(30), 30))
    def test_lipsa_nu_este_zero(s): q = np.array([0, 0, 1]); x = np.array([250., 240., np.nan]); m = np.ones(3, bool); r = c.extrem(q, x, m); s.assertEqual(r[0, 0], 240); s.assertTrue(np.isnan(r[0, 1])); s.assertEqual(c.medie(q, x, m)[0, 0], 245); s.assertTrue(np.isnan(c.medie(q, x, m)[0, 1])); s.assertEqual(c.numar(q, np.isfinite(x))[0, :2].tolist(), [2, 0])
if __name__ == "__main__": unittest.main()
