import os, sys, unittest
sys.path[:0] = [os.environ.get("PORTAL", "/tmp/sm2"), os.path.dirname(os.path.abspath(__file__))]; import judeca as j
Z = lambda z, *p: {"zi": z, "produse": list(p)}
class T(unittest.TestCase):
    def test_produs_lipsa_scoate_ziua_la_toti(s): J, L = j.pereche([Z("2026-07-01", "pagina", "irene"), Z("2026-07-03", "pagina")]); s.assertEqual([x["zi"] for x in J], ["2026-07-01"]); s.assertEqual(L["produse lipsă"], {"2026-07-03": ["irene"]}); s.assertEqual(len(L["zile fără rezultat"]), 11)
    def test_complet(s): J, L = j.pereche([Z(z, "pagina") for z in j.ZILE]); s.assertEqual((len(J), L["zile fără rezultat"], L["produse lipsă"]), (13, [], {}))
    def test_produs_cerut_care_lipseste_peste_tot(s):
        os.environ["ASTEPTATE"] = "pagina,dgmr z0"
        try: J, L = j.pereche([Z(z, "pagina") for z in j.ZILE]); s.assertEqual(J, []); s.assertEqual(len(L["produse lipsă"]), 13)
        finally: del os.environ["ASTEPTATE"]
    def test_zi_dubla_este_eroare(s): s.assertRaises(AssertionError, j.pereche, [Z("2026-07-01", "a")] * 2)
if __name__ == "__main__": unittest.main()
