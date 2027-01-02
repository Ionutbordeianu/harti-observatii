import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import regim as g
def camp(n=300): return np.zeros((n, n)), np.full((n, n), np.nan)
class T(unittest.TestCase):
    def la(s, r, z, L, dy=0, dx=0): y, x = np.mgrid[:r.shape[0], :r.shape[1]].astype(float); return g.Regim(r, z).la(L, y - dy, x - dx)
    def test_un_singur_pixel_uscat_nu_inseamna_fara_ecou(s): r, z = camp(); r[:] = np.nan; r[150, 150] = 0; s.assertTrue((s.la(r, z, 60) == 4).all())
    def test_ecou_la_30_km_care_poate_ajunge(s):
        """auditul B47-5: celulă la 30 km; la +120 nu este „fără ecou”"""
        r, z = camp(); r[148:153, 178:183] = 30; z[148:153, 178:183] = 48; s.assertEqual(s.la(r, z, 120)[150, 150], 0); s.assertEqual(s.la(r, z, 15)[150, 150], 3)
    def test_transport(s): r, z = camp(); r[148:153, 48:53] = 30; z[148:153, 48:53] = 48; k = s.la(r, z, 60, dx=100); s.assertEqual((k[150, 150], k[150, 50], k[150, 230]), (0, 4, 3))
    def test_din_afara_domeniului(s): r, z = camp(); k = s.la(r, z, 60, dx=60); s.assertTrue((k[:, :60] == 4).all()); s.assertEqual(k[150, 200], 3)
    def test_slab_si_moderat(s): r, z = camp(); r[140:160, 40:60] = .3; r[140:160, 200:220] = 3; z[140:160, 200:220] = 30; k = s.la(r, z, 15); s.assertEqual((k[150, 50], k[150, 210], k[60, 120]), (2, 1, 3))
    def test_ploaie_intinsa_nu_este_convectiva(s): r, z = camp(); r[50:250, 50:250] = 4; z[50:250, 50:250] = 34; s.assertFalse(g.nuclee(z)[70:230, 70:230].any()); z[150:153, 150:153] = 46; s.assertTrue(g.nuclee(z)[151, 151])
    def test_qvalid(s):
        """auditul 30.12: valoare numerică prezentă, dar fără qvalid = nemăsurat, nu „fără ecou”; un ecou nevalid nu face regimul convectiv"""
        r, z = camp(); q = np.ones(r.shape, bool); q[100:200, 100:200] = False; y, x = np.mgrid[:300, :300].astype(float); s.assertEqual(g.Regim(r, z).la(15, y, x)[150, 150], 3); s.assertEqual(g.Regim(r, z, q).la(15, y, x)[150, 150], 4)
        r[30, 30] = 30; z[28:33, 28:33] = 50; q[:] = True; q[25:36, 25:36] = False; s.assertEqual(g.Regim(r, z).la(120, y, x)[70, 70], 4 if 70 < g.raza(120) * .8 else 3); k = g.Regim(r, z, q).la(30, y, x)[60, 47]; s.assertEqual(k, 3)
    def test_aceeasi_geometrie(s):
        """ecou în colțul pătratului, dar în afara discului: nu intră nici la căutare, nici la acoperire; pe disc, intră la amândouă"""
        y, x = np.mgrid[:300, :300].astype(float); R = g.raza(60)
        for dy, dx in ((24, 24), (0, 28), (19, 19)):
            r, z = camp(); r[150 + dy, 150 + dx] = 1.; v = g.Regim(r, z); s.assertEqual(v.la(60, y, x)[150, 150] == 1, np.hypot(dy, dx) <= R); r[150 + dy, 150 + dx] = np.nan; s.assertEqual(g.Regim(r, z).acoperire(R)[150, 150] < 1, np.hypot(dy, dx) <= R)
    def test_fa_zero(s): import banc_0_3 as b; s.assertEqual((b.schimbare(0, 0, (0, 0)), b.schimbare(0, 5, (1, 2))), ("nicio alarmă", "+5, fără procent: referința are 0")); s.assertTrue(b.schimbare(100, 90, (.8, .95)).startswith("-10 % [-20, -5]"))
    def test_origine_nan(s): r, z = camp(); y = np.full(r.shape, np.nan); s.assertTrue((g.Regim(r, z).la(30, y, y) == 4).all())
if __name__ == "__main__": unittest.main()
