import os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
import numpy as np
import cumule as C, publicare_manifest as M

U = timezone.utc; T = datetime(2026, 12, 27, 9, tzinfo=U)


def g(*v): return np.array([v], np.float32)


class Baza(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = self.t.name; self.a = C.Arhiva(self.d, "anm", (1, 2))

    def pune(self, h, v, stare="necorectat", dupa=20):
        return self.a.pune(h, g(*v), stare, h + timedelta(minutes=dupa), "anm")

    def umple(self, n, v=(1, 0), stare="corectat", fara=()):
        for i in range(n):
            if i not in fara: self.pune(T - timedelta(hours=i), v, stare)


class Ore(Baza):
    def test_ora_lipsa_nu_devine_zero(self):
        self.umple(3, fara=(1,)); c = self.a.cumul(T, 3)
        self.assertTrue(np.isnan(c["mm"]).all()); self.assertEqual(c["minim"][0, 0], 2); self.assertEqual(c["ore_lipsa"], ["2026122708"]); self.assertEqual(c["stare"], "indisponibil")

    def test_punct_lipsa_doar_in_el(self):
        self.umple(3); self.pune(T, (np.nan, 0), "corectat", 40); c = self.a.cumul(T, 3)
        self.assertTrue(np.isnan(c["mm"][0, 0])); self.assertEqual(c["mm"][0, 1], 0); self.assertEqual(c["ore_valide"].tolist(), [[2, 3]]); self.assertEqual(c["stare"], "partial")

    def test_punct_fara_nicio_ora_nu_are_minim(self):
        c = self.a.cumul(T, 3); self.assertTrue(np.isnan(c["minim"]).all())

    def test_corectie_intarziata_inlocuieste_in_toate_cumulele(self):
        self.umple(72, stare="necorectat"); h = T - timedelta(hours=2); a = self.a.cumul(T, 72)
        self.assertEqual(self.pune(h, (4, 0), "corectat", 60 * 9), "inlocuit")
        for n in C.INTERVALE: self.assertEqual(self.a.cumul(T, n)["mm"][0, 0], n + (3 if n >= 3 else 0), n)
        b = self.a.cumul(T, 72); self.assertNotEqual(a["versiune"], b["versiune"]); self.assertEqual(len(b["ore_necorectate"]), 71); self.assertTrue(b["provizoriu"])

    def test_necorectatul_nu_revine(self):
        self.pune(T, (4, 0), "corectat", 30); self.assertEqual(self.pune(T, (1, 0), "necorectat", 600), "ignorat"); self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 4)

    def test_corectia_mai_noua_castiga_in_orice_ordine(self):
        for ordine in ((29, 90), (90, 29)):
            with tempfile.TemporaryDirectory() as d:
                a = C.Arhiva(d, "anm", (1, 2))
                for m in ordine: a.pune(T, g(m, 0), "corectat", T + timedelta(minutes=m), "anm")
                self.assertEqual(a.cumul(T, 1)["mm"][0, 0], 90)

    def test_ora_duplicata_nu_se_aduna(self):
        self.umple(3); self.assertEqual(self.pune(T, (1, 0), "corectat", 500), "identic"); self.assertEqual(self.a.cumul(T, 3)["mm"][0, 0], 3); self.assertEqual(len(self.a.ore()), 3)

    def test_schimbarea_zilei_lunii_si_anului(self):
        s = datetime(2027, 1, 1, 1, tzinfo=U)
        for i in range(3): self.pune(s - timedelta(hours=i), (1, 0), "corectat")
        c = self.a.cumul(s, 3); self.assertEqual(self.a.ore(), ["2026123123", "2027010100", "2027010101"]); self.assertEqual((c["mm"][0, 0], c["inceput"]), (3, "2026123122"))

    def test_ora_locala_si_utc_sunt_aceeasi_ora(self):
        ro = timezone(timedelta(hours=2)); self.pune(T, (1, 0)); self.assertEqual(self.pune(T.astimezone(ro), (1, 0)), "identic")
        with self.assertRaises(C.Refuz): self.a.pune(T.replace(tzinfo=None), g(1, 0), "corectat", T, "anm")

    def test_intrerupere_apoi_reluare(self):
        self.umple(24, fara=range(5, 11)); self.assertTrue(np.isnan(self.a.cumul(T, 24)["mm"]).all()); self.assertEqual(self.a.cumul(T, 3)["mm"][0, 0], 3); self.assertEqual(len(self.a.cumul(T, 24)["ore_lipsa"]), 6)
        for i in range(5, 11): self.pune(T - timedelta(hours=i), (1, 0), "corectat", 900)
        self.assertEqual(self.a.cumul(T, 24)["mm"][0, 0], 24)

    def test_scriere_intrerupta_pastreaza_versiunea_veche(self):
        self.pune(T, (1, 0))
        with mock.patch("cumule.os.replace", side_effect=OSError("oprit")), self.assertRaises(OSError): self.pune(T, (4, 0), "corectat", 40)
        a = C.Arhiva(self.d, "anm", (1, 2)); self.assertEqual(a.cumul(T, 1)["mm"][0, 0], 1); self.assertFalse([f for f in os.listdir(self.d) if "tmp" in f])
        self.assertEqual(self.pune(T, (4, 0), "corectat", 40), "inlocuit")

    def test_fisier_stricat_este_lipsa(self):
        self.umple(3); p = self.a._cale(T); b = open(p, "rb").read(); open(p, "wb").write(b[:len(b) // 2])
        c = self.a.cumul(T, 3); self.assertTrue(np.isnan(c["mm"]).all()); self.assertEqual(c["ore_lipsa"], ["2026122709"]); self.assertEqual(self.pune(T, (1, 0), "corectat", 60), "nou")

    def test_fisier_mutat_la_alta_ora_este_refuzat(self):
        self.pune(T, (1, 0)); h = T - timedelta(hours=1); os.rename(self.a._cale(T), self.a._cale(h)); self.assertIsNone(self.a.citeste(h))

    def test_curatarea_tine_72h(self):
        self.umple(80); self.a.curata(T + timedelta(minutes=59)); self.assertEqual(self.a.cumul(T, 72)["mm"][0, 0], 72); self.assertLess(len(self.a.ore()), 80)

    def test_valori_si_ore_imposibile(self):
        for v in ((-1, 0), (np.inf, 0)):
            with self.assertRaises(C.Refuz): self.pune(T, v)
        with self.assertRaises(C.Refuz): self.pune(T, (1, 0), dupa=-5)
        with self.assertRaises(C.Refuz): self.a.cumul(T, 5)


class Surse(Baza):
    def test_opera_ramane_separat(self):
        o = C.Arhiva(self.d, "opera", (1, 2)); o.pune(T, g(7, 7), "necorectat", T + timedelta(minutes=20), "opera"); self.pune(T, (1, 0))
        self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 1); self.assertEqual(o.cumul(T, 1)["mm"][0, 0], 7)
        with self.assertRaises(C.Refuz): self.a.pune(T, g(7, 7), "corectat", T + timedelta(hours=1), "opera")
        with self.assertRaises(C.Refuz): C.verifica_monotonia([self.a.cumul(T, 1), o.cumul(T, 1)])

    def test_h40b_nu_are_cumule(self):
        with self.assertRaises(C.Refuz): C.Arhiva(self.d, "h40b", (1, 2))


class Monotonie(Baza):
    def test_doar_puncte_complete(self):
        self.umple(6); self.pune(T - timedelta(hours=4), (np.nan, 0), "corectat", 40)
        self.assertEqual(C.verifica_monotonia([self.a.cumul(T, n) for n in (1, 3, 6)]), (1, 0))

    def test_ore_de_sfarsit_diferite_nu_se_compara(self):
        self.umple(8)
        with self.assertRaises(C.Refuz): C.verifica_monotonia([self.a.cumul(T, 3), self.a.cumul(T - timedelta(hours=1), 6)])

    def test_gaseste_greseala(self):
        self.umple(6); a, b = self.a.cumul(T, 3), self.a.cumul(T, 6); b["mm"][0, 0] = 1; self.assertEqual(C.verifica_monotonia([a, b]), (2, 1))


class Manifest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = self.t.name

    def pub(self, b, **k): return M.publica(self.d, {"c3": (b, "bin", {"n": 3})}, T, {"commit": "a" * 40, **k})
    def date(self): m, r = M.ultima_valida(self.d); return open(os.path.join(self.d, m["produse"]["c3"]["fisier"]), "rb").read(), m["versiune"], r

    def test_versiuni_si_rezerva(self):
        self.pub(b"unu"); m = self.pub(b"doi"); self.assertEqual(self.date(), (b"doi", 2, False))
        open(os.path.join(self.d, m["produse"]["c3"]["fisier"]), "wb").write(b"dqi"); self.assertEqual(self.date(), (b"unu", 1, True))

    def test_manifest_trunchiat(self):
        self.pub(b"unu"); p = os.path.join(self.d, "manifest.json"); b = open(p, "rb").read(); open(p, "wb").write(b[:50]); self.assertEqual(self.date(), (b"unu", 1, True))

    def test_intrerupere_la_fiecare_pas(self):
        self.pub(b"unu"); real = os.replace
        for pas in range(3):
            n = [0]
            def cade(a, b):
                n[0] += 1
                if n[0] > pas: raise OSError("oprit")
                real(a, b)
            with mock.patch("publicare_manifest.os.replace", side_effect=cade), self.assertRaises(OSError): self.pub(b"doi%d" % pas)
            m, r = M.ultima_valida(self.d); self.assertEqual((m["versiune"], r), (1, False), pas)
        self.pub(b"trei"); self.assertEqual(self.date()[0], b"trei")

    def test_curatarea_nu_sterge_versiunile_pastrate(self):
        for i in range(6): self.pub(b"v%d" % i)
        self.assertEqual(M._versiuni(self.d), [6, 5, 4]); self.assertEqual(len(os.listdir(os.path.join(self.d, "date"))), 3)

    def test_gol_sau_fara_sha_este_refuzat(self):
        self.pub(b"unu")
        with self.assertRaises(ValueError): M.publica(self.d, {}, T, {"commit": "a" * 40})
        with self.assertRaises(ValueError): self.pub(b"x", commit="main")
        self.assertEqual(self.date()[0], b"unu")


class Izolare(unittest.TestCase):
    def test_nimic_operational_nu_importa(self):
        aici = os.path.dirname(os.path.abspath(__file__))
        for f in os.listdir(aici):
            if f.endswith(".py") and f not in ("cumule.py", "publicare_manifest.py", "test_cumule.py"):
                s = open(os.path.join(aici, f), encoding="utf-8", errors="replace").read()
                for m in ("cumule", "publicare_manifest"): self.assertNotRegex(s, r"(?m)^\s*(import|from)\s+%s\b" % m, f)


if __name__ == "__main__": unittest.main()
