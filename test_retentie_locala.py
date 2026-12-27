import pathlib
import unittest
from datetime import datetime, timedelta, timezone

import retentie_locala as L

T = datetime(2027, 6, 1, tzinfo=timezone.utc); G = 10 ** 9; _n = iter(range(10 ** 9))


def f(clasa, gb=1.0, zile=30, sha=None, **k):
    i = next(_n); return dict({"cale": "f%05d" % i, "octeti": int(gb * G), "sha256": sha or "%064x" % (i + 1), "clasa": clasa, "creat": (T - timedelta(days=zile)).isoformat()}, **k)


def cai(x): return {a["cale"] for a, _ in x}


class Reguli(unittest.TestCase):
    def s(self, F, liber=500 * G): return L.simuleaza(F, liber, T)

    def test_protejatele_nu_se_propun_niciodata(self):
        F = [f(c, 20, 3000) for c in sorted(L.PROTEJATE)]; r = self.s(F); self.assertEqual((r["propuse"], r["nivel"], r["alerta"], r["ocupat_dupa"]), ([], "blocare", True, r["ocupat"]))
        a = f("evaluare", sha="a" * 64, zile=9); b = f("evaluare", sha="a" * 64, zile=3); r = self.s([b, a]); self.assertEqual((r["propuse"], cai(r["cu_acord"])), ([], {b["cale"]}))

    def test_date_neclare_se_pastreaza(self):
        x = f("temporar"); rele = [dict(x, creat=None), dict(x, creat="2027-01-01T00:00:00"), dict(x, sha256=None), dict(x, octeti=None), dict(x, clasa="ceva"), dict(x, octeti=-5)]
        r = self.s(rele); self.assertEqual((r["propuse"], len(r["neclare_pastrate"])), ([], 6))

    def test_copii_complete(self):
        F = [f("copie_completa", 25, z, acoperita=a) for z, a in ((50, True), (40, False), (30, True), (20, True), (10, True))]; r = self.s(F)      # 125 GB
        self.assertEqual(cai(r["propuse"]), {F[0]["cale"], F[2]["cale"]}); self.assertEqual((r["ocupat_dupa"], r["alerta"]), (75 * G, False)); F[2]["acoperita"] = "da"; r = self.s(F); self.assertEqual((cai(r["propuse"]), r["alerta"]), ({F[0]["cale"]}, True))

    def test_derivatele(self):
        o = f("original", 1); buna = f("derivat", 30, 60, sursa=o["sha256"], refacere_verificata=True); rele = [f("derivat", 30, 60, sursa=o["sha256"]), f("derivat", 31, 60, sursa="b" * 64, refacere_verificata=True)]
        r = self.s([o, buna] + rele); self.assertEqual((r["nivel"], cai(r["propuse"]), r["ocupat_dupa"]), ("curățare", {buna["cale"]}, 62 * G))
        self.assertEqual(self.s([o, buna])["propuse"], [])      # sub 90 GB derivatele rămân

    def test_temporare_part_dubluri(self):
        t, t2, p, p2 = f("temporar", 1, 8), f("temporar", 1, 6), f("part", 1, 3), f("part", 1, 1); d, d2 = f("derivat", 1, 9, "c" * 64), f("derivat", 1, 5, "c" * 64); r = self.s([t, t2, p, p2, d2, d])
        self.assertEqual((r["nivel"], cai(r["propuse"])), ("normal", {t["cale"], p["cale"], d2["cale"]}))

    def test_praguri(self):
        for gb, liber, n, mai in ((79, 60, "normal", 21), (80, 60, "avertizare", 20), (90, 60, "curățare", 10), (100, 60, "blocare", 0), (30, 20, "blocare", 0), (95, 23, "curățare", 3)):
            r = self.s([f("original", gb)], liber * G); self.assertEqual((r["nivel"], r["mai_pot_scrie"]), (n, mai * G), gb)

    def test_nu_poate_sterge(self):
        s = pathlib.Path(L.__file__).read_text(encoding="utf-8")
        for x in ("import os", "shutil", "unlink", "remove(", "rmtree", "open("): self.assertNotIn(x, s)

    def test_singura_copie(self):
        a, b = f("ora_ploaie"), f("ora_ploaie", a_doua_copie=True); self.assertEqual([x["cale"] for x in self.s([a, b])["singura_copie"]], [a["cale"]])


if __name__ == "__main__":
    unittest.main()
