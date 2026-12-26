"""Înțelesul parametrilor WIS2: mesaje ANM reale (test_wis2) și cazuri construite. Valorile reale sunt verificate cu ecCodes în verifica_parametri.py."""
import unittest
from unittest import mock

import wis2_parametri as p
from test_wis2 import B, FR, G, GOL, S010

ANTET = [(1001, 15), (1002, 310), (4001, 2026), (4002, 12), (4003, 24), (4004, 12), (4005, 0)]


def din(E):
    with mock.patch.object(p.wis2, "elemente", return_value=ANTET + E):
        return p.parametri(b"")


class Teste(unittest.TestCase):
    def test_galati_real(self):
        r = p.parametri(B[G]); self.assertEqual((r["statie"], r["ora"]), ("15310", "2026-12-24T12"))
        self.assertEqual((r["temperatura"], r["vant"], r["directie"], r["rafala_1h"], r["ploaie_1h"]), (7.3, 2.4, 20, 6.1, 1.6)); self.assertEqual(r["respinse"], {})
        self.assertTrue(980 < r["presiune_statie"] < r["presiune_mare"] < 1040)

    def test_mesaj_gol(self):
        r = p.parametri(B[GOL]); self.assertEqual([k for k in p.MARIMI if r[k] is not None], []); self.assertEqual(r["urme"], [])

    def test_508_509_510(self):
        for ww, t in ((508, "fără fenomen semnificativ"), (509, "neobservat"), (510, "lipsă"), (None, "neraportat"), (0, "raportat"), (100, "raportat"), (61, "raportat")):
            r = din([(20003, ww)]); self.assertEqual(r["fenomen_text"], t); self.assertEqual(r["fenomen"], ww if t == "raportat" else None)

    def test_ploaia_are_nevoie_de_interval(self):
        r = din([(13011, 5.0), (4024, -6), (13011, 2.0), (4024, -1), (13011, None), (4024, -3), (13011, -0.1), (4024, -24), (13011, 0.0)])
        self.assertEqual([r["ploaie_%dh" % h] for h in (1, 3, 6, 12, 24)], [None, 0.0, 2.0, None, 0.0]); self.assertEqual(r["urme"], [3])

    def test_minutele_nu_sunt_ore(self):
        self.assertIsNone(din([(4025, -1), (13011, 3.0)])["ploaie_1h"]); self.assertIsNone(din([(4024, -10), (11002, 3.0)])["vant"])

    def test_rafalele(self):
        r = din([(4025, -10), (11041, 7.0), (4025, -60), (11041, 12.0), (4025, -360), (11041, 20.0)]); self.assertEqual((r["rafala_10min"], r["rafala_1h"]), (7.0, 12.0))

    def test_directia_numai_cu_viteza(self):
        self.assertIsNone(din([(4025, -10), (11001, 90)])["directie"]); self.assertEqual(din([(4025, -10), (11001, 0), (11002, 0.0)])["vant"], 0.0)

    def test_zapada(self):
        for v, cm, t in ((0.12, 12, None), (0.0, 0, None), (-0.01, None, "strat sub 0,5 cm"), (-0.02, None, "strat discontinuu"), (None, None, None)):
            r = din([(13013, v)]); self.assertEqual((r["zapada_cm"], r["zapada_text"]), (cm, t))

    def test_norii(self):
        r = din([(20010, 88), (8002, 7), (20011, 7), (20013, 300.0), (20012, 36), (20012, None), (20012, None), (31001, 2), (8002, 1), (20011, 3), (20012, 7), (33041, None), (20013, 300.0),
                 (8002, 2), (20011, 7), (20012, 6), (33041, None), (20013, 900.0), (31001, 1), (8002, 11), (20011, 4), (20012, 7), (20014, 1500.0), (20017, 2)])
        self.assertEqual((r["nebulozitate"], r["nori_josi_optimi"], r["baza_norilor"]), (88, 7, 300)); self.assertEqual([s.get("baza_m") for s in r["straturi"]], [300.0, 900.0, None]); self.assertTrue(r["straturi"][2]["sub_statie"])

    def test_cer_invizibil(self):
        r = din([(20010, 113), (8002, None), (20011, 9), (20013, None), (20012, None), (20012, None), (20012, None), (31001, 0), (31001, 0)]); self.assertIsNone(r["nebulozitate"]); self.assertTrue(r["cer_invizibil"]); self.assertIsNone(r["nori_josi_optimi"])

    def test_unitati(self):
        r = din([(10004, 101640.0), (10051, 102530.0), (10061, -40.0), (10062, 560.0), (4024, -1), (14028, 1250000.0), (14031, 42), (4024, -24), (14028, 9000000.0), (14031, 400)])
        self.assertEqual([r[k] for k in ("presiune_statie", "presiune_mare", "tendinta_3h", "variatie_24h", "radiatie_1h", "soare_1h", "radiatie_24h", "soare_24h")], [1016.4, 1025.3, -0.4, 5.6, 1250.0, 42, 9000.0, 400])

    def test_valori_imposibile(self):
        r = din([(13003, 140), (12101, 280.0), (12103, 285.0)]); self.assertIsNone(r["umiditate"]); self.assertIsNone(r["punct_roua"]); self.assertEqual(set(r["respinse"]), {"umiditate", "punct_roua"})

    def test_suma(self):
        self.assertEqual(p.suma([1.0, 0.1, 0.2, 0.3], 3), 0.6); self.assertIsNone(p.suma([0.1, None, 0.3], 3)); self.assertIsNone(p.suma([0.1, 0.3], 3))

    def test_la_fel_cu_decodorul_din_productie(self):
        for b in (B[G], B[FR], B[S010]):
            v = p.wis2.rand(b)[2]; r = p.parametri(b)
            for a, k in zip(v[:6], ("vant", "rafala_1h", "temperatura", "directie", "ploaie_1h", "punct_roua")):
                self.assertTrue(a is None and r[k] is None or abs(a - r[k]) < .051, (k, a, r[k]))


if __name__ == "__main__":
    unittest.main()
