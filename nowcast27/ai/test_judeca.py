import datetime as dt, os, sys, unittest
import numpy as np
sys.path[:0] = [os.environ.get("PORTAL", "/tmp/sm2"), os.path.dirname(os.path.abspath(__file__))]; import judeca as j
H = lambda zi: [(dt.datetime.fromisoformat(zi) + dt.timedelta(hours=6, minutes=30 * k)).strftime("%Y%m%d%H%M") for k in range(48)]; Z = lambda z, *p, **k: {"zi": z, "produse": list(p), "emiteri": H(z), **k}
class T(unittest.TestCase):
    def setUp(s): os.environ["ASTEPTATE"] = "pagina,nowcastnet unic"
    def tearDown(s): os.environ.pop("ASTEPTATE", None)
    P = "pagina", "nowcastnet unic"
    def test_complet(s): J, L, g = j.pereche([Z(z, *s.P) for z in j.ZILE]); s.assertTrue(g); s.assertEqual(len(J), 13)
    def test_zi_straina_nu_tine_locul(s):
        """cazul auditului: 12 zile bune și 01.09 în loc de 27.08"""
        J, L, g = j.pereche([Z(z, *s.P) for z in j.ZILE[:-1]] + [Z("2026-09-01", *s.P)]); s.assertFalse(g); s.assertEqual((len(J), L["zile fără rezultat"], L["zile străine, scoase"]), (12, ["2026-08-27"], ["2026-09-01"]))
    def test_produs_absent_peste_tot(s): J, L, g = j.pereche([Z(z, "pagina") for z in j.ZILE]); s.assertFalse(g); s.assertEqual((J, len(L["produse lipsă"])), ([], 13))
    def test_fara_manifest_nu_exista_complet(s): del os.environ["ASTEPTATE"]; s.assertFalse(j.pereche([Z(z, "pagina") for z in j.ZILE])[2])
    def test_emitere_lipsa(s): Q = [Z(z, *s.P) for z in j.ZILE]; Q[3]["emiteri"] = Q[3]["emiteri"][1:]; J, L, g = j.pereche(Q); s.assertFalse(g); s.assertEqual(L["emiteri lipsă"], {"2026-07-12": ["202607120600"]})
    def test_zi_dubla(s): s.assertRaises(AssertionError, j.pereche, [Z("2026-07-01", *s.P)] * 2)
    def test_rata_constanta_da_ploaia_orei(s):
        """cazul auditului: 12 mm/h dă 12 mm, la pas de 5 și de 10 minute; un pas lipsă dă lipsă"""
        f = lambda k: np.full(3, 12.); s.assertTrue(np.allclose(j.prima_ora(f, 5), 12)); s.assertTrue(np.allclose(j.prima_ora(f, 10), 12)); g = lambda k: np.array([12., np.nan if k == 6 else 12., 12.]); r = j.prima_ora(g, 10); s.assertTrue(np.isnan(r[1])); s.assertEqual(r[0], 12)
if __name__ == "__main__": unittest.main()
