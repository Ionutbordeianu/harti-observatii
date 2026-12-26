"""Arhiva episoadelor: fără rețea, cu mesaje ANM reale (din test_wis2)."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

import arhiva_episoade as A
from test_wis2 import B, G

XML = """<?xml version="1.0" encoding="UTF-8"?><avertizare numarAvertizare="1" dataInceput="2026-12-26 23:00" dataSfarsit="%s" fenomenAvertizat="%s"
 meteorologPrevizionist="Ion Exemplu" sefTura="Ana Exemplu" creatDe="x" modificatDe="" coordsGis="MULTIPOLYGON (((1 2, 3 4, 1 2)))"/>"""
T = lambda h, z=26: datetime(2026, 12, z, h, tzinfo=timezone.utc)


def falsa(ww=508, rafala=3.0, ploaie=0.0, alt=70.0):
    return [(7030, alt), (20003, ww), (4024, -1), (13011, ploaie), (4025, -60), (11041, rafala)]


class Teste(unittest.TestCase):
    def test_ora_imposibila(self):
        self.assertIsNone(A.ora_anm("2026-12-27T50:00")); self.assertIsNone(A.ora_anm("")); self.assertIsNone(A.ora_anm(None))
        self.assertEqual(A.ora_anm("2026-12-27T05:00"), datetime(2026, 12, 27, 5))

    def test_fara_numele_oamenilor(self):
        b = A.fara_nume((XML % ("2026-12-27 05:00", "Ploi")).encode()); self.assertNotIn(b"Exemplu", b); self.assertIn(b"MULTIPOLYGON", b); self.assertIn(b"numarAvertizare", b)

    def test_avertizare_de_ceata_nu_cere_radar(self):
        f = lambda t, z="2026-12-27 05:00": A.ore_avertizate([(XML % (z, t)).encode()], T(0), T(23, 27))
        self.assertEqual(f("Ceață, local cu formarea ghețușului"), []); self.assertEqual(len(f("Ninsoare")), 7); self.assertEqual(f("Averse")[0], "2026-12-26T21")   # 23:00 ora României
        self.assertEqual(len(f("Averse", "2026-12-27T50:00")), 4)

    def test_508_nu_e_509(self):
        for ww, asteptat in ((508, set()), (509, None), (510, None), (None, None), (0, set()), (100, set())):
            with mock.patch.object(A.wis2, "elemente", return_value=falsa(ww)):
                self.assertEqual(A.semne(b"")[0], asteptat, ww)

    def test_fenomene(self):
        for k, ww in (("ceață", 45), ("ceață", 135), ("ploaie înghețată", 66), ("lapoviță", 167), ("ninsoare", 71), ("ninsoare", 174), ("grindină", 189), ("furtună", 95)):
            with mock.patch.object(A.wis2, "elemente", return_value=falsa(ww)):
                self.assertIn(k, A.semne(b"")[0])
        with mock.patch.object(A.wis2, "elemente", return_value=falsa(174)):
            self.assertNotIn("grindină", A.semne(b"")[0])          # granulele de gheață nu sunt grindină
        with mock.patch.object(A.wis2, "elemente", return_value=falsa(509, 21.0)):
            self.assertEqual(A.semne(b"")[0], {"vijelie"})
        with mock.patch.object(A.wis2, "elemente", return_value=falsa(508, 30.0, alt=2500.0)):
            self.assertEqual(A.semne(b"")[0], set())               # creastă
        with mock.patch.object(A.wis2, "elemente", return_value=falsa(None, None, None)):
            self.assertIsNone(A.semne(b"")[0])                     # nimic măsurat: nu înseamnă „fără fenomen”

    def test_mesaj_real(self):
        f, p, alt = A.semne(B[G]); self.assertEqual(p, 1.6); self.assertIn("precipitații", f); self.assertAlmostEqual(alt, 69.4, 0)

    def test_episoade_si_ferestre(self):
        U = {("15%03d" % s, "2026-12-26T%02d" % h): b"n" if h in (5, 6) else b"-" for s in range(90) for h in range(24)}
        U.update({("15%03d" % s, "2026-12-27T00"): b"-" for s in range(10)})
        with mock.patch.object(A, "semne", side_effect=lambda b: ({"ninsoare"} if b == b"n" else set(), 0, 70)):
            E, slabe, rele = A.episoade(U)
        self.assertEqual(E, {"ninsoare": [[T(5), T(6), 90]]}); self.assertEqual(slabe, ["2026-12-27T00"]); self.assertEqual(A.ferestre(E), [[T(2), T(9)]])
        self.assertEqual(A.ferestre({"ceață": [[T(1), T(9), 30]]}), [])
        self.assertEqual(A.ferestre({"a": [[T(5), T(6), 1]], "b": [[T(8), T(9), 1]]}), [[T(2), T(12)]])

    def test_pachet(self):
        with tempfile.TemporaryDirectory() as d:
            P = A.Pachet(d); self.assertTrue(P.pune("a/x", b"1", "s")); self.assertFalse(P.pune("a/x", b"1", "s"))
            with self.assertRaises(ValueError):
                P.pune("a/x", b"2", "s")
            self.assertEqual(A.Pachet(d).verifica(), [])
            with open(os.path.join(d, "a/x"), "wb") as fh:
                fh.write(b"3")
            self.assertEqual(A.Pachet(d).verifica(), ["a/x"])

    def test_sursa_cazuta_se_noteaza(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "ia", side_effect=OSError("cade")):
            P = A.Pachet(d); self.assertEqual(A.avertizari(P), 0); self.assertFalse(A.prognoza(P, {"vazute": set(), "mg": {}}))
            self.assertEqual(A.rdt(P, [[T(0), T(3)]], T(0), T(9)), 0); self.assertEqual(len(P.M["lipsuri"]), 4); self.assertEqual(P.M["fisiere"], {})

    def test_din_stare(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as q:
            for n in ("drumuri_date/evaluare/p_radar_radar_202612260500.npz", "drumuri_date/evaluare/zile.json", "qpe/ro_2026122605.npz", "qpe/ro_2026122405.npz"):
                os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True); open(os.path.join(d, n), "wb").close()
            P = A.Pachet(q); self.assertEqual(A.din_stare(P, d, T(0), T(9)), 2); self.assertEqual(sorted(os.listdir(os.path.join(d, "qpe"))), ["ro_2026122405.npz", "ro_2026122605.npz"])
            self.assertEqual(A.din_stare(A.Pachet(q + "/gol"), q, T(0), T(9)), 0)

    def test_avertizarea_neschimbata_nu_se_rescrie(self):
        b = (XML % ("2026-12-27 05:00", "Ploi")).encode()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(A, "ia", return_value=b):
            P = A.Pachet(d); self.assertEqual(A.avertizari(P), 2); self.assertEqual(A.avertizari(P), 0)


if __name__ == "__main__":
    unittest.main()
