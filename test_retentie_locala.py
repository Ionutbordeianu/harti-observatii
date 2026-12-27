import copy
import itertools
import pathlib
import random
import unittest
from datetime import datetime, timedelta, timezone

import retentie_locala as L

T = datetime(2027, 6, 1, tzinfo=timezone.utc); G = 10 ** 9; _n = itertools.count(1); H = lambda c: c * 64; ISO = lambda zile: (T - timedelta(days=zile)).isoformat()
sup = lambda s, *n, zile=3: [{"suport": x, "sha256": s, "verificat_la": ISO(zile)} for x in n]


def f(clasa, gb=1.0, zile=30, sha=None, **k):
    i = next(_n); return dict({"cale": "d/f%05d%s" % (i, ".part" if clasa == "part" else ".zip"), "octeti": int(gb * G), "sha256": sha or "%064x" % i, "clasa": clasa, "creat": ISO(zile)}, **k)


def refacut(x, *dep):
    x["refacere"] = {"rezultat_sha256": x["sha256"], "verificat_la": ISO(2), "rulare": 5, "algoritm": {"depozit": "a/b", "commit": "c" * 40, "mediu_sha256": H("d")}, "dependente": [{"sha256": o["sha256"], "octeti": o["octeti"]} for o in dep]}; return x


def acoperit(x, *unice):
    x["copii"] = sup(x["sha256"], "F:")
    x["acoperire"] = {"arhiva_sha256": x["sha256"], "inventar_sha256": H("e"), "numar_fisiere": 4000, "numar_unice": len(unice), "restaurare": {"stare": "restaurata", "arhiva_sha256": x["sha256"], "la": ISO(2)},
                      "fisiere_unice": [{"sha256": o["sha256"], "octeti": o["octeti"], "copii": sup(o["sha256"], "F:")} for o in unice]}; return x


def cai(x): return {a["cale"] for a, _ in x}


class Reguli(unittest.TestCase):
    def s(self, F, liber=500 * G, complet=True): return L.simuleaza({"complet": complet, "fisiere": F}, liber, T)

    def nevalid(self, F, **k):
        r = self.s(F, **k); self.assertEqual((r["stare"], r["propuse"], r["cu_acord"], r["mai_pot_scrie"], r["nivel"], r["ocupat"], r["autorizata"]), ("nevalid", [], [], 0, "blocare", None, False)); return r["motiv"]

    # --- B44-L1
    def test_L1_sume_care_nu_sunt_hex(self):
        for x in ("x" * 64, "a" * 63, "a" * 65, "", None, 5, "а" * 64, "a" * 64 + "\n"): self.nevalid([f("temporar", sha="0" * 64), f("temporar", 1, 9, x) if x else dict(f("temporar"), sha256=x)])
        a, b = f("derivat", sha="AB" * 32), f("derivat", sha="ab" * 32, zile=2); self.assertEqual(cai(self.s([a, b])["propuse"]), {b["cale"]})      # aceeași sumă, scrisă altfel

    def test_L1_cai(self):
        for c in (None, "", 5, "/a.zip", "\\a.zip", "E:/a.zip", "a/../b.zip", "../b", "a//b", "a/./b", "a/b.", "a/b ", "a/con", "a/NUL.zip", "a:b", "a/b?", "a\x00b"): self.nevalid([dict(f("original"), cale=c)])
        x = f("temporar", 30, 9); self.assertIn("repetată", self.nevalid([x, dict(x)]))
        self.assertIn("repetată", self.nevalid([dict(x, cale="A/b.zip"), dict(x, cale="a\\B.ZIP")]))      # Windows nu deosebește literele mari
        y = {k: v for k, v in x.items() if k != "cale"}; self.nevalid([y])

    def test_L1_marimea_absenta_nu_da_loc_liber(self):
        for o in (None, -1, 1.5, True, "5"): self.nevalid([f("original", 30), dict(f("original"), octeti=o)], liber=50 * G)

    def test_L1_date_clase_inventar(self):
        for c in (None, "2027-01-01T00:00:00", "ieri", ISO(-2)): self.nevalid([dict(f("temporar"), creat=c)])
        self.nevalid([f("ceva")]); self.nevalid([f("temporar")], complet=False); self.nevalid([f("temporar")], complet="da"); self.nevalid(None); self.nevalid(["a"])
        self.nevalid([f("temporar", 1, sha=H("a")), f("temporar", 2, sha=H("a"))]); self.nevalid([dict(f("part"), cale="a.zip")]); self.nevalid([dict(f("temporar"), cale="a.PART")])
        for l in (None, -1, 5.0): self.nevalid([f("original")], liber=l)

    # --- B44-L2
    def test_L2_exemplarul_pastrat_exista(self):
        a, b = f("temporar", 1, 9, H("a")), f("temporar", 1, 1, H("a")); r = self.s([a, b]); self.assertEqual([(x["cale"], m) for x, m in r["propuse"]], [(a["cale"], "temporar, peste 7 zile")])
        a, b = f("temporar", 1, 9, H("a")), f("temporar", 1, 8, H("a")); r = self.s([a, b]); self.assertEqual({m for _, m in r["propuse"]}, {"temporar, peste 7 zile"}); self.assertEqual(len(r["propuse"]), 2)
        a, b = f("temporar", 1, 5, H("a")), f("derivat", 1, 2, H("a")); r = self.s([a, b]); self.assertEqual([(x["cale"], m) for x, m in r["propuse"]], [(a["cale"], "dublură a " + b["cale"])])

    def test_L2_protejat_cu_nume_de_temporar(self):
        for c in sorted(L.PROTEJATE):
            a, b = f(c, 1, 50, H("a")), f("temporar", 1, 90, H("a")); r = self.s([a, b]); self.assertEqual((r["propuse"], cai(r["cu_acord"])), ([], {b["cale"]}), c)

    def test_L2_ultimele_doua_copii_invariante(self):
        a, b = f("copie_completa", 45, 2, H("a")), f("copie_completa", 45, 1, H("a")); r = self.s([a, b]); self.assertEqual((r["propuse"], r["cu_acord"], {x["cale"] for x in r["singura_copie"]}), ([], [], {a["cale"], b["cale"]}))
        v = acoperit(f("copie_completa", 5, 9)); r = self.s([a, b, v]); self.assertEqual((r["propuse"], r["cu_acord"]), ([], []))      # al doilea conținut distinct rămâne și el
        v2 = acoperit(f("copie_completa", 5, 12)); r = self.s([a, b, v, v2]); self.assertEqual(cai(r["propuse"]), {v2["cale"]})

    # --- B44-L3
    def test_L3_boolean_nu_este_dovada(self):
        x = [f("copie_completa", 25, z, acoperita=True, acoperire=True) for z in (50, 40, 30, 20)]; r = self.s(x); self.assertEqual((r["nivel"], r["propuse"], r["alerta"]), ("blocare", [], True))
        d = f("derivat", 95, sursa=H("a"), refacere_verificata=True, refacere=True); self.assertEqual(self.s([d])["propuse"], [])

    def test_L3_acoperirea(self):
        o = f("original", 1); v = acoperit(f("copie_completa", 25, 50), o); alte = [f("copie_completa", 35, z) for z in (20, 10)]; F = [o, v] + alte
        self.assertEqual(cai(self.s(F)["propuse"]), {v["cale"]})
        def fara(schimba):
            g = copy.deepcopy(F); schimba(g[1], g[0]); return self.s(g)["propuse"]
        A = lambda v: v["acoperire"]
        for i, s in enumerate((lambda v, o: v.pop("copii"), lambda v, o: v.update(copii=sup(v["sha256"], "E:")), lambda v, o: v.update(copii=sup(H("9"), "F:")), lambda v, o: v.update(copii=sup(v["sha256"], "F:", zile=400)),
                  lambda v, o: A(v).update(arhiva_sha256=H("9")), lambda v, o: A(v).pop("inventar_sha256"), lambda v, o: A(v)["restaurare"].update(stare="netestata"), lambda v, o: A(v)["restaurare"].update(arhiva_sha256=H("9")),
                  lambda v, o: A(v).update(numar_unice=2), lambda v, o: A(v).update(numar_fisiere=0), lambda v, o: A(v)["fisiere_unice"][0].update(copii=[]), lambda v, o: A(v)["fisiere_unice"][0].update(octeti=1),
                  lambda v, o: A(v)["fisiere_unice"][0].update(sha256=H("9")), lambda v, o: o.update(clasa="temporar", creat=ISO(1)))): self.assertEqual(fara(s), [], i)

    def test_L3_refacerea(self):
        o, o2 = f("original", 1), f("ora_ploaie", 1); d = refacut(f("derivat", 90), o, o2); F = [o, o2, d]; self.assertEqual(cai(self.s(F)["propuse"]), {d["cale"]}); self.assertEqual(self.s([o, o2, dict(d, octeti=50 * G)])["propuse"], [])
        for i, s in enumerate((lambda r: r.update(rezultat_sha256=H("9")), lambda r: r["algoritm"].update(commit="main"), lambda r: r["algoritm"].pop("mediu_sha256"), lambda r: r.update(dependente=[]), lambda r: r["dependente"].append({"sha256": H("9"), "octeti": 1}),
                  lambda r: r.pop("verificat_la"), lambda r: r.pop("rulare"), lambda r: r["dependente"][0].update(octeti=3))):
            g = copy.deepcopy(F); s(g[2]["refacere"]); self.assertEqual(self.s(g)["propuse"], [], i)
        g = copy.deepcopy(F); g[0].update(clasa="derivat"); self.assertEqual(self.s(g)["propuse"], [])

    def test_L3_part_activ(self):
        bun = dict(activ=False, modificat=ISO(3)); self.assertEqual(len(self.s([f("part", 1, 9, **bun)])["propuse"]), 1)
        for k in (dict(bun, activ=True), dict(modificat=ISO(3)), dict(activ=False), dict(bun, modificat=ISO(1)), dict(bun, activ=0)): self.assertEqual(self.s([f("part", 1, 9, **k)])["propuse"], [], k)
        a, b = f("part", 1, 9, H("a"), activ=True), f("part", 1, 9, H("a"), activ=True); self.assertEqual(self.s([a, b])["propuse"], [])

    # --- rămase de dinainte
    def test_protejatele_nu_se_propun_niciodata(self):
        F = [f(c, 20, 3000) for c in sorted(L.PROTEJATE)]; r = self.s(F); self.assertEqual((r["propuse"], r["nivel"], r["alerta"], r["ocupat_dupa"]), ([], "blocare", True, r["ocupat"]))
        a, b = f("evaluare", sha=H("a"), zile=9), f("evaluare", sha=H("a"), zile=3); r = self.s([b, a]); self.assertEqual((r["propuse"], cai(r["cu_acord"])), ([], {b["cale"]}))

    def test_praguri(self):
        for gb, liber, n, mai in ((79, 60, "normal", 21), (80, 60, "avertizare", 20), (90, 60, "curățare", 10), (100, 60, "blocare", 0), (30, 20, "blocare", 0), (95, 23, "curățare", 3)):
            r = self.s([f("original", gb)], liber * G); self.assertEqual((r["nivel"], r["mai_pot_scrie"], r["autorizata"]), (n, mai * G, False), gb)

    def test_singura_copie(self):
        a, b, c = f("ora_ploaie"), f("ora_ploaie"), f("ora_ploaie", a_doua_copie=True); b["copii"] = sup(b["sha256"], "F:"); self.assertEqual({x["cale"] for x in self.s([a, b, c])["singura_copie"]}, {a["cale"], c["cale"]})

    def test_nu_poate_sterge(self):
        s = pathlib.Path(L.__file__).read_text(encoding="utf-8")
        for x in ("import os", "shutil", "unlink", "remove(", "rmtree", "open("): self.assertNotIn(x, s)

    def test_invariante_pe_inventare_aleatoare(self):
        z = random.Random(44); propuse = 0
        for _ in range(3000):
            F = []
            for _ in range(z.randint(1, 14)):
                x = f(z.choice(sorted(L.CLASE)), 0, z.choice((0, 1, 5, 8, 9, 40)), H(z.choice("abcdef"))); x["octeti"] = int(x["sha256"][0], 16) * G * 2
                if x["clasa"] == "part": x.update(activ=z.choice((True, False)), modificat=ISO(z.choice((0, 3))))
                if x["clasa"] == "derivat" and z.random() < .5: refacut(x, *[y for y in F if y["clasa"] in L.PROTEJATE][:1])
                if x["clasa"] == "copie_completa" and z.random() < .5: acoperit(x)
                F.append(x)
            z.shuffle(F); r = self.s(F, z.choice((15, 60, 300)) * G); self.assertEqual(r["stare"], "simulare"); p = cai(r["propuse"]); propuse += len(p); ram = [x for x in F if x["cale"] not in p]
            cop = sorted((x for x in F if x["clasa"] == "copie_completa"), key=lambda x: (x["creat"], x["cale"]))
            self.assertFalse(p & {x["cale"] for x in F if x["clasa"] in L.PROTEJATE} or p & cai(r["cu_acord"]) or (p | cai(r["cu_acord"])) & {x["cale"] for x in cop[-2:]})
            for x, m in r["propuse"]:
                if m.startswith("dublură a "): self.assertIn((m[10:], x["sha256"]), [(y["cale"], y["sha256"]) for y in ram])
            self.assertEqual(r["ocupat_dupa"], sum(x["octeti"] for x in ram))
        self.assertGreater(propuse, 500)


if __name__ == "__main__":
    unittest.main()
