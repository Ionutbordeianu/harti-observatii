import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import codare as c
class T(unittest.TestCase):
    def test_cazul_auditului(s):
        for x in (np.nan, np.inf, -np.inf): s.assertRaises(c.Nevalid, c.cod, [x, 1.25])
    def test_lipsa_se_pastreaza(s): a = c.cod([np.nan, 0, -.2, 1.25], True); s.assertEqual(a.tolist(), [65535, 0, 0, 125]); d = c.decod(a); s.assertTrue(np.isnan(d[0])); s.assertEqual(d[1:].tolist(), [0, 0, 1.25])
    def test_infinitul_nu_trece_nici_cu_lipsa(s): s.assertRaises(c.Nevalid, c.cod, [np.inf], True)
    def test_peste_maxim_nu_se_taie_tacut(s): s.assertRaises(c.Nevalid, c.cod, [601.]); s.assertEqual(c.cod([600.]).tolist(), [60000])
if __name__ == "__main__": unittest.main()
