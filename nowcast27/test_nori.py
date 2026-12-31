import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import nori as n
def scena(dy=0., dx=0., rac=0., mare=1., samanta=3):
    """nori gaussieni pe fond de 300 K; deplasarea și creșterea se cunosc"""
    g = np.random.default_rng(samanta); y, x = np.mgrid[:200, :300].astype(float); T = np.full(y.shape, 300.)
    for _ in range(45): a, b, s, h = g.uniform(15, 185), g.uniform(15, 285), g.uniform(3, 7), g.uniform(20, 60); T = np.minimum(T, 300 - (h + rac) * np.exp(-((y - a - dy) ** 2 + (x - b - dx) ** 2) / (2 * (s * mare) ** 2)))
    return np.where(T < 288, T, np.nan), np.where(T < 288, 7, 1), np.where(T < 253, 2, np.where(T < 288, 1, 0))
def rez(A, B): R, c = n.perechi(*A, *B); return [r for r in R if not r["nemasurat"] and 12 < r["y"] < 188 and 12 < r["x"] < 288]
class T(unittest.TestCase):
    def test_numai_mutat_nu_creste(s):
        """controlul obligatoriu: 5,4 și −3,7 pixeli în 10 minute (circa 78 km/h), fără nicio creștere"""
        R = rez(scena(), scena(5.4, -3.7)); s.assertGreater(len(R), 12); d = np.array([r["dT"] for r in R]); s.assertLess(abs(np.median(d)), .5); s.assertLess(np.percentile(abs(d), 90), 2.); s.assertLess(abs(np.median([r["darie"] / r["aria"] for r in R])), .05); s.assertEqual(sum(r["nou"] for r in R), 0); s.assertAlmostEqual(np.median([r["dy"] for r in R]), 5.4, delta=.4); s.assertAlmostEqual(np.median([r["dx"] for r in R]), -3.7, delta=.4)
    def test_fara_mutare_metoda_veche_greseste(s):
        """aceeași scenă, judecată pe loc: pixelii par să se răcească mult, deși norii doar trec"""
        A, B = scena(), scena(5.4, -3.7); a, b = (np.where(np.isfinite(x[0]), x[0], 300.) for x in (A, B)); w = np.isfinite(B[0]); s.assertLess(np.percentile((b - a)[w], 25), -8)
    def test_cresterea_se_vede_si_in_miscare(s): R = rez(scena(), scena(5.4, -3.7, rac=8)); s.assertAlmostEqual(np.median([r["dT"] for r in R]), -8, delta=1.8)
    def test_nor_nou(s):
        A, B = scena(), [x.copy() for x in scena(2, 2)]; y, x = np.mgrid[:200, :300]; liber = [(a, b) for a in range(20, 180, 10) for b in range(20, 280, 10) if not np.isfinite(B[0][a - 9:a + 10, b - 9:b + 10]).any() and not np.isfinite(A[0][a - 13:a + 14, b - 13:b + 14]).any()]; a, b = liber[0]; w = (y - a) ** 2 + (x - b) ** 2 <= 9; B[0][w], B[1][w], B[2][w] = 270., 7, 1; R = rez(A, B); k = [r for r in R if abs(r["y"] - a) < 1 and abs(r["x"] - b) < 1]; s.assertEqual([r["nou"] for r in k], [True]); s.assertEqual(sum(r["nou"] for r in R), 1)
    def test_marginea_este_nemasurata(s): A, B = scena(), scena(8, 0); R, _ = n.perechi(*A, *B); s.assertTrue(all(r["nemasurat"] or r["y"] > 2 for r in R))
if __name__ == "__main__": unittest.main()
