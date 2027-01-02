import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import goluri as g
class T(unittest.TestCase):
    def test_locul_golului(s):
        z = np.full((400, 400), np.nan); z[200:210, 200:210] = 40; ok = np.ones((400, 400), bool); G = np.random.default_rng(1); y, x = g.alege_gol(z, ok, ok, G); d = np.hypot(max(200 - y, y - 209, 0), max(200 - x, x - 209, 0)); s.assertTrue(30 <= d <= 60); s.assertEqual((y, x), g.alege_gol(z, ok, ok, np.random.default_rng(1)), "aceeași sămânță, același loc")
        ok2 = ok.copy(); ok2[::40] = False; s.assertIsNone(g.alege_gol(z, ok2, ok, G)); s.assertIsNone(g.alege_gol(np.full((400, 400), np.nan), ok, ok, G))
    def test_tabele(s):
        """aceiași pixeli la toate variantele; originea în gol nu intră; lipsa uneia scoate pixelul la toate"""
        o = np.array([[5., 5, 0, 5, 5]]); D = np.array([[-3., 5, 5, 5, 15]]); a = np.array([[5., 5, 5, np.nan, 0]]); r = g.tabele(o, {"a": a, "b": o}, D, (2.,)); s.assertEqual(r["a", 0, 2.][:4], [1, 0, 1, 0]); s.assertEqual(r["b", 0, 2.][:4], [1, 0, 0, 1]); s.assertEqual(r["a", 1, 2.][:4], [0, 1, 0, 0])
if __name__ == "__main__": unittest.main()
