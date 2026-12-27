import json, multiprocessing, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
import blocaj, retentie as R

U = timezone.utc; G = 1000                                        # regulile se probează cu praguri mici, alese aici; pragurile reale au testele lor (PraguriReale)
MIC = {"GB": G, "AVERTIZARE": 50 * G, "CURATARE": 60 * G, "TINTA": 55 * G, "LIMITA": 70 * G, "REZERVA": G}


class Depozit:
    """depozit în memorie, cu defecte la cerere"""
    def __init__(self): self.d, self.pica_sterge, self.pica_pune, self.dupa_sterge = {}, set(), None, None
    def pune(self, k, b):
        if self.pica_pune == "inainte": raise OSError("oprit înainte de scriere")
        self.d[k] = b
        if self.pica_pune == "dupa": raise TimeoutError("scris, dar fără răspuns")
    def sterge(self, k):
        if k in self.pica_sterge or "*" in self.pica_sterge: raise OSError("ștergere refuzată")
        del self.d[k]
        if self.dupa_sterge: self.dupa_sterge(k)
    def lista(self): return {k: len(b) for k, b in self.d.items()}


class PeDisc(Depozit):
    """depozit comun mai multor procese"""
    def __init__(self, d): self.p = d; os.makedirs(d, exist_ok=True)
    def pune(self, k, b): R.scrie_atomic(os.path.join(self.p, k), b)
    def lista(self): return {k: os.path.getsize(os.path.join(self.p, k)) for k in os.listdir(self.p) if not k.endswith(".tmp")}


def _scriitor(d, k, bar, q):
    c = R.Coordonator(d + "/reg", PeDisc(d + "/dep")); bar.wait(); n = 0
    for i in range(40):
        try: c.scrie("p%d_%d" % (k, i), b"x" * G, "model"); n += 1
        except R.PreaPlin: pass
    q.put(n)


class Baza(unittest.TestCase):
    def setUp(self):
        p = mock.patch.multiple(R, **MIC); p.start(); self.addCleanup(p.stop); t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.dir = t.name; self.t = datetime(2027, 3, 31, 12, tzinfo=U); self.dep = Depozit(); self.c = R.Coordonator(t.name, self.dep, lambda: self.t); self.folosite = set()

    def umple(self, n, clasa="model", zile=5, pre="m", gb=1):
        t = self.t
        for i in range(n): self.t = t - timedelta(days=zile, seconds=-i); self.c.scrie("%s%03d" % (pre, i), os.urandom(int(gb * G)), clasa)
        self.t = t

    def curata(self): return self.c.curata(lambda: self.folosite)
    def gb(self): return self.c.stare()["octeti"] / G


class Praguri(Baza):
    def test_nivelurile_la_50_60_70(self):
        v = []
        for clasa, gb in (("model", 49), ("model", 1), ("model", 9), ("model", 1), ("model", 9)): self.umple(gb, clasa, pre="n%d_" % len(v)); v.append(self.c.stare()["nivel"])
        self.assertEqual(v, ["normal", "avertizare", "avertizare", "curățare", "blocare"]); self.assertEqual(self.gb(), 69)

    def test_scrierea_care_depaseste_se_refuza_inainte_de_trimitere(self):
        self.umple(69); n = dict(self.dep.d); a = self.c.stare()["A"]
        with self.assertRaises(R.PreaPlin): self.c.scrie("x", b"1", "model")
        self.assertEqual(self.dep.d, n); self.assertEqual(self.c.stare()["A"], a)
        self.c.scrie("ora", b"1" * G, "ora_cumul"); self.assertEqual(self.gb(), 70)
        for cl in ("ora_cumul", "manifest", "model"):
            with self.assertRaises(R.PreaPlin): self.c.scrie("y" + cl, b"1", cl)

    def test_un_singur_obiect_mai_mare_decat_spatiul(self):
        self.umple(40)
        with self.assertRaises(R.PreaPlin): self.c.scrie("mare", b"1" * (30 * G), "satelit")
        self.c.scrie("mic", b"1" * (29 * G), "satelit"); self.assertEqual(self.gb(), 69)


class Curatare(Baza):
    def test_sub_60_nu_se_sterge_nimic_neexpirat(self):
        self.umple(59); r = self.curata(); self.assertEqual((r["sterse"], r["alerta"]), (0, False))

    def test_la_60_se_opreste_la_tinta_in_ordinea_claselor_si_vechimii(self):
        self.umple(20, "radar_istoric", 20, "r"); self.umple(20, "satelit", 10, "s"); self.umple(3, "model", 5, "m"); self.umple(17, "validare", 300, "v"); r = self.curata()
        self.assertEqual((r["motiv"], r["dupa"] / G, r["sterse"], r["alerta"]), ("ținta atinsă", 55, 5, False)); self.assertEqual({k for k in self.dep.d if k[0] == "m"}, set()); self.assertNotIn("s000", self.dep.d); self.assertNotIn("s001", self.dep.d); self.assertIn("s002", self.dep.d); self.assertEqual(sum(k[0] == "r" for k in self.dep.d), 20)

    def test_expiratele_se_sterg_la_orice_ocupare(self):
        self.umple(3, "model", 15, "e"); self.umple(3, "model", 13, "p"); self.umple(2, "radar_istoric", 59, "r"); self.assertEqual(self.curata()["sterse"], 3); self.assertEqual(len(self.dep.d), 5)

    def test_datele_protejate_nu_se_sterg_niciodata(self):
        for i, cl in enumerate(("manifest", "ora_cumul", "cumul", "episod", "validare")): self.umple(12, cl, 900, "p%d_" % i)
        self.umple(5, "model", 5); r = self.curata(); self.assertEqual((r["sterse"], r["dupa"] / G, r["motiv"], r["alerta"]), (5, 60, "nu mai există date eligibile", True)); self.assertEqual(len(self.dep.d), 60); self.assertTrue(any("protejate" in a for a in self.c.stare()["alerte"]))

    def test_stergerile_se_impart_pe_rulari(self):
        self.umple(62)
        with mock.patch.object(R, "MAX_STERGERI", 3): r = [self.curata() for _ in range(4)]
        c = "continuă la rularea următoare"; self.assertEqual([(x["sterse"], x["motiv"], x["alerta"]) for x in r], [(3, c, False), (3, c, False), (1, "ținta atinsă", False), (0, "nimic de făcut", False)])

    def test_nimic_eligibil(self):
        self.umple(62, "model", 1); r = self.curata(); self.assertEqual((r["sterse"], r["motiv"], r["alerta"]), (0, "nu mai există date eligibile", True)); self.assertEqual(self.gb(), 62)

    def test_ce_foloseste_un_manifest_pastrat_ramane_chiar_expirat(self):
        self.umple(61, "model", 40); self.folosite = {"m000", "m001"}; self.curata(); self.assertEqual(set(self.dep.d), self.folosite)

    def test_manifest_necitibil_opreste_curatarea(self):
        self.umple(61, "model", 40); r = self.c.curata(lambda: None); self.assertEqual((r["sterse"], r["alerta"], len(self.dep.d)), (0, True, 61))

    def test_episodul_marcat_se_pastreaza_iar_lipsa_se_anunta(self):
        self.umple(61, "radar_istoric", 90, "r"); self.c.protejeaza_episod(["r000", "r001"]); self.curata(); self.assertEqual(set(self.dep.d), {"r000", "r001"})
        with self.assertRaises(KeyError): self.c.protejeaza_episod(["r000", "r050"])

    def test_obiect_refolosit_intinereste(self):
        self.umple(1, "model", 20); b = self.dep.d["m000"]; self.assertEqual(self.c.scrie("m000", b, "model"), "exista"); self.curata(); self.assertIn("m000", self.dep.d)
        with self.assertRaises(ValueError): self.c.scrie("m000", b"alt", "model")

    def test_manifest_schimbat_in_timpul_curatarii(self):
        with mock.patch.object(R, "LOT", 5):
            self.umple(61, "model", 40); self.dep.dupa_sterge = lambda k: self.folosite.update({"m040"}); self.curata()
        self.assertEqual(set(self.dep.d), {"m040"})


class Esecuri(Baza):
    def test_stergere_esuata_partial(self):
        self.umple(62); self.dep.pica_sterge = {"m000", "m003"}; r = self.curata(); self.assertEqual((r["dupa"] / G, r["esecuri"], r["sterse"], r["alerta"]), (55, 2, 7, True)); self.assertEqual(self.c.stare()["octeti"], sum(map(len, self.dep.d.values())))

    def test_nicio_stergere_nu_reuseste(self):
        self.umple(69); self.dep.pica_sterge = {"*"}; r = self.curata(); self.assertEqual((r["motiv"], r["dupa"] / G, r["sterse"]), ("ștergeri eșuate", 69, 0))
        with self.assertRaises(R.PreaPlin): self.c.scrie("x", b"1", "model")
        self.dep.pica_sterge = set(); self.assertEqual(self.curata()["motiv"], "ținta atinsă"); self.c.scrie("x", b"1", "model")

    def test_scriere_intrerupta_ramane_rezervata_pana_la_reconciliere(self):
        for mod, ramane in (("inainte", 0), ("dupa", 1)):
            k = "k" + mod; self.dep.pica_pune = mod
            with self.assertRaises(OSError): self.c.scrie(k, b"1" * G, "model")
            self.dep.pica_pune = None; a = self.gb()
            with self.assertRaises(R.Nesigur): self.c.scrie(k, b"1" * G, "model")
            self.t += timedelta(hours=3); self.c.reconciliaza(); self.assertEqual(a - self.gb(), 1 - ramane, mod); self.assertEqual(self.c.scrie(k, b"1" * G, "model"), "exista" if ramane else "scris")

    def test_reconcilierea_nu_atinge_o_scriere_in_curs(self):
        self.dep.pica_pune = "inainte"
        with self.assertRaises(OSError): self.c.scrie("k", b"1" * G, "model")
        self.t += timedelta(minutes=5); self.c.reconciliaza(); self.assertEqual(self.gb(), 1)

    def test_oprire_in_mijlocul_curatarii(self):
        self.umple(62); n = [0]
        def cade(k):
            n[0] += 1
            if n[0] == 3: raise KeyboardInterrupt
        self.dep.dupa_sterge = cade
        with self.assertRaises(KeyboardInterrupt): self.curata()
        self.dep.dupa_sterge = None; self.assertEqual(self.gb(), 62); self.assertEqual(len(self.dep.d), 59)           # registrul supraestimează, niciodată invers
        self.assertEqual(self.c.reconciliaza()["lipsa"], 3); self.assertEqual(self.gb(), 59)

    def test_obiecte_straine_ocupa_loc_dar_nu_se_sterg(self):
        self.umple(1); self.dep.d["strain"] = b"1" * (61 * G); self.assertEqual(self.c.reconciliaza()["necunoscute"], 1); self.t += timedelta(days=400); self.curata(); self.assertEqual(set(self.dep.d), {"strain"})

    def test_registru_stricat(self):
        self.umple(3, "validare"); p = self.c.cale; b = open_(p)
        for q in (b[:50], b.replace(b'"octeti": 1000', b'"octeti": 1', 1), b"[]"):
            with open(p, "wb") as f: f.write(q)
            for g in (lambda: self.c.scrie("x", b"1", "model"), self.curata, self.c.stare, self.c.reconciliaza): self.assertRaises(R.Nesigur, g)
        self.c.reconciliaza(True); self.assertEqual((self.gb(), len(self.dep.d)), (3, 3))
        with self.assertRaises(R.PreaMulteOperatiuni): self.c.scrie("x", b"1", "model")                               # numărătoarea pierdută nu se ia drept zero


def open_(p):
    with open(p, "rb") as f: return f.read()


class Simultan(Baza):
    def test_patru_procese_nu_trec_impreuna_de_limita(self):
        x = multiprocessing.get_context("fork"); bar = x.Barrier(4); q = x.Queue(); P = [x.Process(target=_scriitor, args=(self.dir, k, bar, q)) for k in range(4)]; [p.start() for p in P]; n = sum(q.get(timeout=120) for _ in P); [p.join(60) for p in P]
        self.assertEqual([p.exitcode for p in P], [0] * 4); d = PeDisc(self.dir + "/dep").lista(); self.assertEqual((n, sum(d.values()) / G), (69, 69)); self.assertEqual(R.Coordonator(self.dir + "/reg", None).stare()["octeti"], 69 * G)

    def test_publicare_in_timpul_curatarii_asteapta(self):
        self.umple(62)
        vazut = []
        def incearca(k):
            with self.assertRaises(blocaj.Ocupat):
                with R.scriitor(self.dir, .02): pass
            vazut.append(k)
        self.dep.dupa_sterge = incearca; self.assertEqual(self.curata()["motiv"], "ținta atinsă"); self.assertEqual(len(vazut), 7)


class Operatiuni(Baza):
    def op(self, a):
        r = self.c._citeste(); self.c._luna(r)["A"] = a; self.c._scrie(r)

    def test_scrierile_se_opresc_inainte_de_pragul_cu_plata(self):
        self.op(799_999); self.c.scrie("a", b"1", "model")
        with self.assertRaises(R.PreaMulteOperatiuni): self.c.scrie("b", b"1", "model")
        self.c.scrie("c", b"1", "ora_cumul"); self.op(950_000)
        with self.assertRaises(R.PreaMulteOperatiuni): self.c.scrie("d", b"1", "manifest")
        self.t += timedelta(days=1); self.c.scrie("e", b"1", "model"); self.assertEqual(self.c.stare()["A"], 1)       # 1 aprilie: lună nouă

    def test_incercarile_esuate_se_numara(self):
        self.dep.pica_pune = "inainte"
        for i in range(3):
            with self.assertRaises(OSError): self.c.scrie("k%d" % i, b"1", "model")
        self.assertEqual(self.c.stare()["A"], 3); self.dep.d = {str(i): b"1" for i in range(2500)}; self.c.reconciliaza(); self.assertEqual(self.c.stare()["A"], 6)

    def test_citirile_publice(self):
        self.assertEqual((self.c.stare()["citiri"], self.c.stare()["cost"]), ("necunoscut", None))
        for n, v in ((0, "normal"), (5_000_000, "avertizare"), (8_000_000, "restrânge accesul"), (9_000_000, "oprește accesul public")): self.c.raporteaza_citiri(n, self.t); self.assertEqual(self.c.stare()["citiri"], v)
        self.t += timedelta(hours=27); self.assertEqual(self.c.stare()["citiri"], "necunoscut")


class Cost(unittest.TestCase):
    def test_reguli_de_facturare(self):
        g = 10 ** 9; c = lambda gb, a=0, b=0, **k: R.cost_luna([gb * g] * 30, a, b, zile=30, tva=0, domeniu_an=0, **k)["total_cu_tva"]
        self.assertEqual([c(x) for x in (0, 10, 70, 100)], [0, 0, 1.11, 1.67]); self.assertEqual(R.cost_luna([10.1 * g], 0, 0, zile=30)["stocare"], .0185); self.assertEqual(R.cost_luna([0], 0, 0, domeniu_an=12)["domeniu"], 1)
        self.assertEqual([c(0, a) for a in (1_000_000, 1_000_001, 2_000_001)], [0, 4.5, 9]); self.assertEqual([c(0, 0, b) for b in (10_000_000, 10_000_001)], [0, .36])

    def test_cel_mai_rau_caz_permis_costa_zero(self):
        c = R.cost_luna([R.LIMITA] * 31, R.A_OPRIRE, R.B_OPRIRE); self.assertEqual((c["stocare"], c["operatiuni_A"], c["operatiuni_B"], c["total_cu_tva"]), (0, 0, 0, 0))
        self.assertGreater(R.cost_luna([0], 1_000_001, 0)["total_cu_tva"], 3); self.assertGreater(R.cost_luna([10 * R.GB] * 31, 0, 0)["total_cu_tva"], 0)      # chiar 10 GB într-o lună de 31 de zile nu mai este gratuit


class PraguriReale(unittest.TestCase):
    def test_7_8_9_gb(self):
        with tempfile.TemporaryDirectory() as d:
            T = datetime(2027, 3, 31, 12, tzinfo=U); dep = Depozit(); c = R.Coordonator(d, dep, lambda: T); v = []
            def pune(gb, clasa="model"):
                r = c._citeste(); r["obiecte"] = {"o%d" % i: {"octeti": 10 ** 7, "sha256": "0", "clasa": clasa, "creat": "", "folosit": (T - timedelta(days=5)).isoformat()} for i in range(round(gb * 100))}; dep.d = {k: b"" for k in r["obiecte"]}; c._scrie(r)
            for gb in (6.99, 7, 7.99, 8, 8.74, 8.75): pune(gb); v.append(c.stare()["nivel"])
            self.assertEqual(v, ["normal", "avertizare", "avertizare", "curățare", "curățare", "blocare"])
            with self.assertRaises(R.PreaPlin): c.scrie("x", b"1", "model")
            c.scrie("ora", b"1", "ora_cumul"); pune(9)
            with self.assertRaises(R.PreaPlin): c.scrie("ora2", b"1", "ora_cumul")
            pune(8); r = c.curata(lambda: set()); self.assertEqual((r["dupa"] / 1e9, r["sterse"], r["alerta"]), (7, 100, False)); pune(8, "cumul"); r = c.curata(lambda: set()); self.assertEqual((r["sterse"], r["alerta"]), (0, True))

    def test_arhiva_locala(self):
        g = R.GB
        for a, l, vreau in ((0, 200, 100), (0, 110, 90), (90, 60, 10), (95, 22, 2), (50, 20, 0), (50, 5, 0), (100, 500, 0), (120, 500, 0)): self.assertEqual(R.loc_local(a * g, l * g), vreau * g, (a, l))
        for a, l, n in ((79.9, 40, "normal"), (80, 40, "avertizare"), (89.9, 40, "avertizare"), (90, 40, "curățare"), (99.9, 40, "curățare"), (100, 40, "blocare"), (10, 20, "blocare"), (10, 20.1, "normal")): self.assertEqual(R.nivel_local(int(a * g), int(l * g)), n, (a, l))
        self.assertEqual(R.nivel_local(None, None), "blocare")
        for a, l in ((None, 10 * g), (0, None), (-1, 50 * g)): self.assertEqual(R.loc_local(a, l), 0)


if __name__ == "__main__": unittest.main()
