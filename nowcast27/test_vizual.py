import os, sys, unittest
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, A); import vizual as v
def camp(*c):
    x = np.zeros((120, 120))
    for i, j, a, b, r in c: x[i:i + a, j:j + b] = r
    return x
M = np.ones((120, 120), bool)
class T(unittest.TestCase):
    def test_potrivirea_si_deplasarea(s):
        r = v.celule(camp((20, 25, 5, 5, 10), (90, 90, 5, 5, 8)), camp((20, 20, 5, 5, 20), (60, 60, 5, 5, 8)), M); s.assertEqual(r[:3], [2, 2, 1]); np.testing.assert_allclose(r[3:], [0, 5, 5, 0, -1, -1], atol=1e-9)
    def test_raza_este_un_cerc(s): s.assertEqual(v.celule(camp((35, 35, 5, 5, 9)), camp((20, 20, 5, 5, 9)), M)[2], 0); s.assertEqual(v.celule(camp((32, 32, 5, 5, 9)), camp((20, 20, 5, 5, 9)), M)[2], 1)   # 21,2 km și 17,0 km
    def test_despartire_si_contopire(s):
        una, doua = camp((20, 20, 4, 16, 9)), camp((20, 18, 4, 6, 9), (20, 32, 4, 6, 9)); e = v.evolutie([una, doua, una], M); s.assertEqual(e[:6], [3, 4, 1, 1, 0, 0])
    def test_potrivirea_globala(s):
        """lacom: ia perechea cea mai apropiată și pierde una; global: două perechi"""
        o, f = camp((20, 20, 5, 5, 9), (20, 38, 5, 5, 9)), camp((20, 33, 5, 5, 9), (20, 53, 5, 5, 9)); a, b = v.celule(f, o, M), v.celule(f, o, M, tot=True); s.assertEqual((a[2], b[2]), (1, 2))
    def test_al_doilea_parinte(s):
        """contopire: o celulă mare de lângă părintele A, cu B la 3 km de margine, umbrit de A"""
        a = camp((20, 20, 4, 10, 9), (26, 20, 4, 10, 9)); b = camp((20, 20, 4, 10, 9)); s.assertEqual(v.evolutie([a, b], M)[3], 0); s.assertEqual(v.evolutie([a, b], M, True)[3], 1)
    def test_viteza_si_lipsa_unui_cadru(s): a, b = camp((20, 20, 5, 5, 9)), camp((20, 22, 5, 5, 9)); e = v.evolutie([a, b], M); s.assertEqual(e[6:10], [1, 24, 0, 24]); e = v.evolutie([a, None, b], M); s.assertEqual((e[6], e[4], e[5]), (0, 0, 0))
    def test_neemis_nu_este_uscat(s): f = np.full((120, 120), np.nan); r = v.descrie(f, camp((20, 20, 5, 5, 9)), M); s.assertEqual((r["fara_emisie"], r["ratat_neemis"], r["t2"]), (14400, 25, [0, 25, 0]))
    def test_adevar_lipsa_nu_se_judeca(s): o = camp((20, 20, 5, 5, 9)); o[:60] = np.nan; r = v.descrie(o * 0 + 9, o, M); s.assertEqual((r["px"], r["t2"]), (7200, [0, 0, 7200]))
if __name__ == "__main__": unittest.main()
