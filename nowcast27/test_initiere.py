import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import initiere as c
N = 200
class T(unittest.TestCase):
    def film(s, celule, gauri=(), n=20):
        """celule = {cadru: [(rând, coloană, latură, dBZ)]}; gauri = cadre fără măsurători în jurul lui (100, 100)"""
        F = []
        for k in range(n):
            z = np.full((N, N), np.nan); v = np.ones((N, N), bool)
            for y, x, l, d in celule.get(k, []): z[y:y + l, x:x + l] = d
            if k in gauri: v[80:120, 80:120] = False; z[80:120, 80:120] = np.nan
            F.append((z, v))
        return lambda k: F[k] if 0 <= k < n else None
    def toate(s, f): return [(k,) + e for k in range(6, 17) for e in c.nasteri(f, k)]
    def test_celula_noua_o_singura_data(s): o = s.toate(s.film({k: [(100, 100, 5, 42)] for k in range(10, 20)})); s.assertEqual([(x[0], x[3], x[4]) for x in o], [(10, 25, True)])
    def test_celula_care_se_deplaseaza_nu_este_noua(s): s.assertEqual(s.toate(s.film({k: [(100, 20 + 6 * k, 5, 45)] for k in range(20)})), [])                      # 72 km/h
    def test_ecou_de_un_cadru(s): s.assertEqual(s.toate(s.film({10: [(100, 100, 6, 50)]})), [])
    def test_prea_mica(s): s.assertEqual(s.toate(s.film({k: [(100, 100, 3, 50)] for k in range(10, 20)})), [])
    def test_langa_alta_celula(s): s.assertEqual([x for x in s.toate(s.film({k: [(100, 60, 5, 45)] + ([(100, 75, 5, 45)] if k >= 10 else []) for k in range(20)}))], [])
    def test_reaparitie(s): s.assertEqual(s.toate(s.film({k: [(100, 100, 5, 45)] for k in list(range(0, 8)) + list(range(10, 20))})), [])
    def test_lipsa_nu_este_uscat(s): o = s.toate(s.film({k: [(100, 100, 5, 45)] for k in range(20)}, gauri=range(0, 10))); s.assertEqual([(x[0], x[4]) for x in o], [(10, False)])
    def test_clase(s):
        r = np.zeros((N, N)); z = np.full((N, N), np.nan); s.assertEqual(c.clasa(r, z, 60, 100, 100), "noua"); r[100, 125] = .2; s.assertEqual(c.clasa(r, z, 60, 100, 100), "intensificare"); s.assertEqual(c.clasa(r, z, 30, 100, 100), "noua"); z[100, 125] = 40; s.assertEqual(c.clasa(r, z, 60, 100, 100), "adusa")
        r[:] = np.nan; s.assertEqual(c.clasa(r, z, 60, 100, 100), "necunoscut"); s.assertEqual(c.clasa(np.zeros((N, N)), z, 120, 5, 100), "necunoscut"); s.assertEqual(c.clasa(np.zeros((N, N)), z, 60, float("nan"), 5), "necunoscut")
    def test_tara(s): la, lo = np.mgrid[0:10, 0:10] + .5; m = c.tara(la, lo, [[(2, 2), (6, 2), (6, 5), (2, 5)]]); s.assertEqual(m.sum(), 12)
if __name__ == "__main__": unittest.main()
