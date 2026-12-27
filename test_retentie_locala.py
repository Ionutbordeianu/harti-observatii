import copy
import itertools
import pathlib
import random
import unittest
from datetime import datetime, timedelta, timezone

import retentie_locala as L

T = datetime(2027, 6, 1, tzinfo=timezone.utc); G = 10 ** 9; _n = itertools.count(1); H = lambda c: c * 64; ISO = lambda zile: (T - timedelta(days=zile)).isoformat()
E, F_ = "disc:SAMSUNG-00000001", "disc:WD-ELEMENTS-00000002"      # două discuri fizice
sup = lambda o, *n, zile=.5: [{"disc": x, "sha256": o["sha256"], "octeti": o["octeti"], "verificat_la": ISO(zile)} for x in n]


def f(clasa, gb=1.0, zile=30, sha=None, **k):
    i = next(_n); return dict({"cale": "d/f%05d%s" % (i, ".part" if clasa == "part" else ".zip"), "octeti": int(gb * G), "sha256": sha or "%064x" % i, "clasa": clasa, "creat": ISO(zile)}, **k)


def refacut(x, *dep):
    x["refacere"] = {"rezultat_sha256": x["sha256"], "verificat_la": ISO(.5), "rulare": 5, "algoritm": {"depozit": "a/b", "commit": "c" * 40, "mediu_sha256": H("d")}, "dependente": [{"sha256": o["sha256"], "octeti": o["octeti"]} for o in dep]}; return x


def acoperit(x, *unice):
    x["copii"] = sup(x, F_)
    x["acoperire"] = {"arhiva_sha256": x["sha256"], "inventar_sha256": H("e"), "numar_fisiere": 4000, "numar_unice": len(unice), "restaurare": {"stare": "restaurata", "arhiva_sha256": x["sha256"], "la": ISO(.5)},
                      "fisiere_unice": [{"sha256": o["sha256"], "octeti": o["octeti"], "copii": sup(o, F_)} for o in unice]}; return x


def cai(x): return {a["cale"] for a, _ in x}


class Reguli(unittest.TestCase):
    def s(self, F, liber=500 * G, complet=True, disc=E): return L.simuleaza({"complet": complet, "disc": disc, "fisiere": F}, liber, T)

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
        x = [f("copie_completa", 25, z, acoperita=True) for z in (50, 40, 30, 20)]; r = self.s(x); self.assertEqual((r["nivel"], r["propuse"], r["alerta"]), ("blocare", [], True))
        d = f("derivat", 95, sursa=H("a"), refacere_verificata=True); self.assertEqual(self.s([d])["propuse"], [])
        for k in (dict(refacere=True), dict(acoperire=True), dict(copii=True)): self.nevalid([f("copie_completa", 25, 50, **k)])

    def test_L3_acoperirea(self):
        o = f("original", 1); v = acoperit(f("copie_completa", 25, 50), o); alte = [f("copie_completa", 35, z) for z in (20, 10)]; F = [o, v] + alte
        self.assertEqual(cai(self.s(F)["propuse"]), {v["cale"]})
        def fara(schimba):
            g = copy.deepcopy(F); schimba(g[1], g[0]); return self.s(g)
        A = lambda v: v["acoperire"]
        for i, s in enumerate((lambda v, o: v.pop("copii"), lambda v, o: v.update(copii=sup(v, E)), lambda v, o: v.update(copii=sup(v, E.upper().replace("DISC", "disc"))), lambda v, o: v["copii"][0].update(sha256=H("9")), lambda v, o: v["copii"][0].update(octeti=5), lambda v, o: v.update(copii=sup(v, F_, zile=1.1)),
                  lambda v, o: A(v).update(arhiva_sha256=H("9")), lambda v, o: A(v)["restaurare"].update(stare="netestata"), lambda v, o: A(v)["restaurare"].update(arhiva_sha256=H("9")), lambda v, o: A(v)["restaurare"].update(la=ISO(1.1)),
                  lambda v, o: A(v)["fisiere_unice"][0].update(copii=[]), lambda v, o: A(v)["fisiere_unice"][0].update(octeti=1), lambda v, o: A(v)["fisiere_unice"][0].update(sha256=H("9")), lambda v, o: o.update(clasa="temporar", creat=ISO(1)))):
            q = fara(s); self.assertEqual((q["stare"], q["propuse"]), ("simulare", []), i)
        for i, s in enumerate((lambda v, o: A(v).pop("inventar_sha256"), lambda v, o: A(v).update(numar_unice=2), lambda v, o: A(v).update(numar_fisiere=0), lambda v, o: v.update(copii=[{"suport": "F:", "sha256": v["sha256"], "verificat_la": ISO(.1)}]), lambda v, o: A(v)["fisiere_unice"].append(None),
                  lambda v, o: A(v).update(restaurare="da"), lambda v, o: v["copii"][0].update(disc="F:\\"), lambda v, o: v["copii"][0].update(verificat_la=ISO(-3)))): self.assertEqual(fara(s)["stare"], "nevalid", i)
        for d in (None, "E:", "", 5): self.assertEqual((self.s(F, disc=d)["stare"], self.s(F, disc=d)["propuse"]), ("nevalid", []))
        q = L.simuleaza({"complet": True, "fisiere": F}, 500 * G, T); self.assertEqual((q["stare"], q["propuse"]), ("simulare", []))      # discul arhivei necunoscut: nimic nu este independent

    def test_L3_refacerea(self):
        o, o2 = f("original", 1), f("ora_ploaie", 1); d = refacut(f("derivat", 90), o, o2); F = [o, o2, d]; self.assertEqual(cai(self.s(F)["propuse"]), {d["cale"]}); self.assertEqual(self.s([o, o2, dict(d, octeti=50 * G)])["propuse"], [])
        for i, s in enumerate((lambda r: r.update(rezultat_sha256=H("9")), lambda r: r["algoritm"].update(commit="main"), lambda r: r["algoritm"].pop("mediu_sha256"), lambda r: r.update(dependente=[]), lambda r: r["dependente"].append({"sha256": H("9"), "octeti": 1}),
                  lambda r: r.pop("rulare"), lambda r: r["dependente"][0].update(octeti=3))):
            g = copy.deepcopy(F); s(g[2]["refacere"]); self.assertEqual(self.s(g)["propuse"], [], i)
        g = copy.deepcopy(F); g[0].update(clasa="derivat"); self.assertEqual(self.s(g)["propuse"], [])

    def test_L3_part_activ(self):
        bun = dict(activ=False, modificat=ISO(3)); self.assertEqual(len(self.s([f("part", 1, 9, **bun)])["propuse"]), 1)
        for k in (dict(bun, activ=True), dict(modificat=ISO(3)), dict(activ=False), dict(bun, modificat=ISO(1))):
            for cu in L.CLASE - {"part"}:                  # și lângă un exemplar identic, de orice clasă
                r = self.s([f("part", 1, 9, H("a"), **k), f(cu, 1, 1, H("a")), f("copie_completa"), f("copie_completa")]); self.assertEqual((r["propuse"], r["cu_acord"], r["stare"]), ([], [], "simulare"), (k, cu))
        self.nevalid([f("part", 1, 9, **dict(bun, activ=0))]); self.nevalid([f("part", 1, 9, **dict(bun, modificat="ieri"))])
        a, b = f("part", 1, 9, H("a"), activ=True), f("part", 1, 9, H("a"), activ=True); self.assertEqual(self.s([a, b])["propuse"], [])

    # --- rămase de dinainte
    def test_protejatele_nu_se_propun_niciodata(self):
        F = [f(c, 20, 3000) for c in sorted(L.PROTEJATE)]; r = self.s(F); self.assertEqual((r["propuse"], r["nivel"], r["alerta"], r["ocupat_dupa"]), ([], "blocare", True, r["ocupat"]))
        a, b = f("evaluare", sha=H("a"), zile=9), f("evaluare", sha=H("a"), zile=3); r = self.s([b, a]); self.assertEqual((r["propuse"], cai(r["cu_acord"])), ([], {b["cale"]}))

    def test_praguri(self):
        for gb, liber, n, mai in ((79, 60, "normal", 21), (80, 60, "avertizare", 20), (90, 60, "curățare", 10), (100, 60, "blocare", 0), (30, 20, "blocare", 0), (95, 23, "curățare", 3)):
            r = self.s([f("original", gb)], liber * G); self.assertEqual((r["nivel"], r["mai_pot_scrie"], r["autorizata"]), (n, mai * G, False), gb)

    def test_singura_copie(self):
        a, b, c = f("ora_ploaie"), f("ora_ploaie"), f("ora_ploaie", a_doua_copie=True); b["copii"] = sup(b, F_); self.assertEqual({x["cale"] for x in self.s([a, b, c])["singura_copie"]}, {a["cale"], c["cale"]})

    # --- B44-L4: cazurile reproduse de audit și vecinătatea lor
    def test_L4_dublura_unei_copii_complete_vechi(self):
        a, b = f("copie_completa", 1, 40, H("a")), f("copie_completa", 1, 30, H("a")); c, d = f("copie_completa", 1, 2), f("copie_completa", 1, 1); r = self.s([a, b, c, d], 50 * G)
        self.assertEqual((r["propuse"], cai(r["cu_acord"]), len(r["singura_copie"])), ([], {b["cale"]}, 4)); self.assertIn("cere acord", r["cu_acord"][0][1])
        for x in (a, b, c, d): x["octeti"] = 24 * G
        self.assertEqual(self.s([a, b, c, d])["propuse"], [])      # nici la presiune de spațiu, fără dovezi
        acoperit(a); acoperit(b); r = self.s([a, b, c, d]); self.assertEqual((len(r["propuse"]), r["cu_acord"]), (1, []))      # cu dovezi pleacă una; cealaltă nu mai este „dublură”

    def test_L4_part_activ_langa_original(self):
        r = self.s([f("original", 1, 40, H("a")), f("part", 1, 30, H("a"), activ=True, modificat=ISO(3))]); self.assertEqual((r["propuse"], r["cu_acord"]), ([], []))

    def test_L4_acelasi_disc_nu_este_al_doilea_suport(self):
        o = f("original")
        for d in (E, E.lower().replace("samsung", "Samsung")): self.assertEqual(len(self.s([dict(o, copii=sup(o, d))])["singura_copie"]), 1)
        self.assertEqual(self.s([dict(o, copii=sup(o, F_))])["singura_copie"], []); self.assertEqual(len(self.s([dict(o, copii=sup(o, F_, zile=2))])["singura_copie"]), 1)      # confirmare veche
        for x in ("E:\\NOWCAST_ARHIVA", "F:", "F", "al doilea disc", "disc:", "disc:F", "", None, 7): self.nevalid([dict(o, copii=[{"disc": x, "sha256": o["sha256"], "octeti": o["octeti"], "verificat_la": ISO(0)}])])

    def test_L4_metadate_nevalide_blocheaza_controlat(self):
        for c in ([], {}, None, 5, ["original"], ("original",)): self.nevalid([dict(f("original"), clasa=c)])
        gunoi = (None, True, 0, -1, 1.5, float("nan"), "", "x", [], {}, [[]], [{}], {"a": []}, b"a", {"sha256": []}, [{"disc": []}]); z = random.Random(4); st = set()
        for _ in range(6000):
            o = f("original"); g = [o, acoperit(f("copie_completa", 25, 50), o), refacut(f("derivat", 30, 9), o), f("part", 1, 9, activ=False, modificat=ISO(3)), f("copie_completa", 30, 2), f("copie_completa", 30, 1)]; x = z.choice(g)
            while True:                                   # strică o valoare la o adâncime oarecare
                k = z.choice(list(x) if isinstance(x, dict) else range(len(x)))
                if isinstance(x[k], (dict, list)) and x[k] and z.random() < .8: x = x[k]; continue
                x[k] = z.choice(gunoi); break
            r = self.s(g); st.add(r["stare"]); self.assertIn(r["stare"], ("nevalid", "simulare")); self.assertFalse(r["autorizata"])
            if r["stare"] == "nevalid": self.assertEqual((r["propuse"], r["mai_pot_scrie"]), ([], 0))
        self.assertEqual(st, {"nevalid", "simulare"})
        for inv in (None, [], 5, {"complet": True, "fisiere": {}}, {"complet": True, "fisiere": [None]}): self.assertEqual(L.simuleaza(inv, 5, T)["stare"], "nevalid")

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
            for x, m in r["propuse"] + r["cu_acord"]: self.assertFalse(x["clasa"] == "part" and (x["activ"] or x["modificat"] == ISO(0)))
            for x, m in r["propuse"]:
                self.assertFalse(x["clasa"] == "copie_completa" and (r["nivel"] not in ("curățare", "blocare") or "acoperire" not in x))
                if m.startswith("dublură a "): self.assertIn((m[10:], x["sha256"]), [(y["cale"], y["sha256"]) for y in ram])
            self.assertEqual(r["ocupat_dupa"], sum(x["octeti"] for x in ram))
        self.assertGreater(propuse, 300)


if __name__ == "__main__":
    unittest.main()
