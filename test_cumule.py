import io, itertools, json, multiprocessing, os, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
import numpy as np
import blocaj, cumule as C, publicare_manifest as M

U = timezone.utc; T = datetime(2026, 12, 27, 9, tzinfo=U)


G = {"nume": "proba", "h": 1, "w": 2, "lat0": 45.0, "lon0": 28.0, "dlat": -0.01, "dlon": 0.01}; ID = C.grid_id(G); CEAS = lambda: T + timedelta(days=30)
PV = {"commit": "a" * 40, "rulare": "123", "metoda": "kedm"}


def scrie(p, b):
    with open(p, "wb") as f: f.write(b)


def g(*v): return np.array([v], np.float32)


class Baza(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = self.t.name; self.a = C.Arhiva(self.d, "anm", G, CEAS)

    def pune(self, h, v, stare="necorectat", dupa=20):
        return self.a.pune(h, g(*v), stare, h + timedelta(minutes=dupa), "anm", ID, PV)

    def umple(self, n, v=(1, 0), stare="corectat", fara=()):
        for i in range(n):
            if i not in fara: self.pune(T - timedelta(hours=i), v, stare)


class Ore(Baza):
    def test_ora_lipsa_nu_devine_zero(self):
        self.umple(3, fara=(1,)); c = self.a.cumul(T, 3)
        self.assertTrue(np.isnan(c["mm"]).all()); self.assertEqual(c["minim"][0, 0], 2); self.assertEqual(c["ore_lipsa"], ["2026122708"]); self.assertEqual(c["acoperire"], "lipsă")

    def test_punct_lipsa_doar_in_el(self):
        self.umple(3); self.pune(T, (np.nan, 0), "corectat", 40); c = self.a.cumul(T, 3)
        self.assertTrue(np.isnan(c["mm"][0, 0])); self.assertEqual(c["mm"][0, 1], 0); self.assertEqual(c["ore_valide"].tolist(), [[2, 3]]); self.assertEqual(c["acoperire"], "incomplet")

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
                a = C.Arhiva(d, "anm", G, CEAS)
                for m in ordine: a.pune(T, g(m, 0), "corectat", T + timedelta(minutes=m), "anm", ID, PV)
                self.assertEqual(a.cumul(T, 1)["mm"][0, 0], 90)

    def test_ora_duplicata_nu_se_aduna(self):
        self.umple(3); self.assertEqual(self.pune(T, (1, 0), "corectat", 20), "identic"); self.assertEqual(self.pune(T, (1, 0), "corectat", 500), "confirmat"); self.assertEqual(self.a.cumul(T, 3)["mm"][0, 0], 3); self.assertEqual(len(self.a.ore()), 3)

    def test_schimbarea_zilei_lunii_si_anului(self):
        s = datetime(2027, 1, 1, 1, tzinfo=U)
        for i in range(3): self.pune(s - timedelta(hours=i), (1, 0), "corectat")
        c = self.a.cumul(s, 3); self.assertEqual(self.a.ore(), ["2026123123", "2027010100", "2027010101"]); self.assertEqual((c["mm"][0, 0], c["inceput"]), (3, "2026123122"))

    def test_ora_locala_si_utc_sunt_aceeasi_ora(self):
        ro = timezone(timedelta(hours=2)); self.pune(T, (1, 0)); self.assertEqual(self.pune(T.astimezone(ro), (1, 0)), "identic")
        with self.assertRaises(C.Refuz): self.a.pune(T.replace(tzinfo=None), g(1, 0), "corectat", T, "anm", ID, PV)

    def test_intrerupere_apoi_reluare(self):
        self.umple(24, fara=range(5, 11)); self.assertTrue(np.isnan(self.a.cumul(T, 24)["mm"]).all()); self.assertEqual(self.a.cumul(T, 3)["mm"][0, 0], 3); self.assertEqual(len(self.a.cumul(T, 24)["ore_lipsa"]), 6)
        for i in range(5, 11): self.pune(T - timedelta(hours=i), (1, 0), "corectat", 900)
        self.assertEqual(self.a.cumul(T, 24)["mm"][0, 0], 24)

    def test_scriere_intrerupta_pastreaza_versiunea_veche(self):
        self.pune(T, (1, 0))
        with mock.patch("blocaj.os.replace", side_effect=OSError("oprit")), self.assertRaises(OSError): self.pune(T, (4, 0), "corectat", 40)
        a = C.Arhiva(self.d, "anm", G, CEAS); self.assertEqual(a.cumul(T, 1)["mm"][0, 0], 1); self.assertFalse([f for f in os.listdir(self.d) if "tmp" in f])
        self.assertEqual(self.pune(T, (4, 0), "corectat", 40), "inlocuit")

    def test_fisier_stricat_este_lipsa(self):
        self.umple(3); p = self.a._cale(T); b = M.open_citit(p); scrie(p, b[:len(b) // 2])
        c = self.a.cumul(T, 3); self.assertTrue(np.isnan(c["mm"]).all()); self.assertEqual(c["ore_lipsa"], ["2026122709"]); self.assertEqual(self.pune(T, (1, 0), "corectat", 60), "reparat")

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
        o = C.Arhiva(self.d, "opera", G, CEAS); o.pune(T, g(7, 7), "necorectat", T + timedelta(minutes=20), "opera", ID, PV); self.pune(T, (1, 0))
        self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 1); self.assertEqual(o.cumul(T, 1)["mm"][0, 0], 7)
        with self.assertRaises(C.Refuz): self.a.pune(T, g(7, 7), "corectat", T + timedelta(hours=1), "opera", ID, PV)
        with self.assertRaises(C.Refuz): C.verifica_monotonia([self.a.cumul(T, 1), o.cumul(T, 1)])

    def test_h40b_nu_are_cumule(self):
        with self.assertRaises(C.Refuz): C.Arhiva(self.d, "h40b", G)


class Monotonie(Baza):
    def test_doar_puncte_complete(self):
        self.umple(6); self.pune(T - timedelta(hours=4), (np.nan, 0), "corectat", 40)
        self.assertEqual(C.verifica_monotonia([self.a.cumul(T, n) for n in (1, 3, 6)]), (1, 0))

    def test_ore_de_sfarsit_diferite_nu_se_compara(self):
        self.umple(8)
        with self.assertRaises(C.Refuz): C.verifica_monotonia([self.a.cumul(T, 3), self.a.cumul(T - timedelta(hours=1), 6)])

    def test_gaseste_greseala(self):
        self.umple(6); a, b = self.a.cumul(T, 3), self.a.cumul(T, 6); b["mm"][0, 0] = 1; self.assertEqual(C.verifica_monotonia([a, b]), (2, 1))


class Versiuni(Baza):
    """B43-1 și B43-2"""
    def v(self, a=None, n=3): return (a or self.a).cumul(T, n)["versiune"]

    def test_b43_1_necorectat_devine_corectat_cu_aceleasi_valori(self):
        self.pune(T, (1, 0)); a = self.a.cumul(T, 1); self.assertEqual(self.pune(T, (1, 0), "corectat", 40), "inlocuit"); b = self.a.cumul(T, 1)
        self.assertEqual((a["provizoriu"], b["provizoriu"]), (True, False)); self.assertNotEqual(a["versiune"], b["versiune"]); self.assertEqual((a["ore_corectate"], b["ore_corectate"]), (0, 1))

    def test_versiunea_cuprinde_metoda_codul_intervalul_si_golurile(self):
        self.umple(3); v = {self.v(), self.v(n=1), self.a.cumul(T - timedelta(hours=1), 1)["versiune"]}
        for p in ({**PV, "metoda": "cm"}, {**PV, "commit": "b" * 40}):
            with tempfile.TemporaryDirectory() as d:
                a = C.Arhiva(d, "anm", G, CEAS); [a.pune(T - timedelta(hours=i), g(1, 0), "corectat", T + timedelta(minutes=20), "anm", ID, p) for i in range(3)]; v.add(self.v(a))
        os.remove(self.a._cale(T - timedelta(hours=1))); v.add(self.v()); self.assertEqual(len(v), 6)

    def test_reconfirmarea_nu_schimba_versiunea(self):
        self.umple(3); v = self.v(); self.assertEqual(self.pune(T, (1, 0), "corectat", 90), "confirmat"); self.assertEqual(self.v(), v)

    def test_b43_2_analiza_intermediara_intarziata(self):
        self.pune(T, (1, 0), "corectat", 20); self.assertEqual(self.pune(T, (1, 0), "corectat", 40), "confirmat"); self.assertEqual(self.pune(T, (2, 0), "corectat", 30), "ignorat"); self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 1)

    def test_conflict_la_acelasi_moment(self):
        self.pune(T, (1, 0), "corectat", 20); self.assertEqual(self.pune(T, (2, 0), "corectat", 20), "conflict"); c = self.a.cumul(T, 1)
        self.assertTrue(np.isnan(c["mm"]).all() and np.isnan(c["minim"]).all()); self.assertEqual((c["ore_conflict"], c["acoperire"]), (["2026122709"], "lipsă"))
        self.assertEqual(self.pune(T, (1, 0), "corectat", 20), "conflict"); self.assertEqual(self.pune(T, (1, 0), "necorectat", 90), "ignorat"); self.assertEqual(self.pune(T, (3, 0), "corectat", 21), "inlocuit"); self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 3)

    def test_orice_ordine_da_acelasi_rezultat(self):
        E = [("necorectat", 20, 5, PV), ("necorectat", 95, 6, PV), ("corectat", 20, 1, PV), ("corectat", 40, 1, PV), ("corectat", 30, 2, PV)]
        for nume, plus, vreau in (("simplu", [], 1), ("conflict la vârf", [("corectat", 40, 7, PV)], None), ("conflict depășit", [("corectat", 30, 8, PV)], 1), ("altă proveniență", [("corectat", 40, 1, {**PV, "metoda": "cm"})], 1)):
            R = set()
            for p in itertools.permutations(E + plus):
                with mock.patch("blocaj.os.fsync"), tempfile.TemporaryDirectory(dir="/dev/shm" if os.path.isdir("/dev/shm") else None) as d:
                    a = C.Arhiva(d, "anm", G, CEAS); [a.pune(T, g(v, 0), s, T + timedelta(minutes=m), "anm", ID, q) for s, m, v, q in p]; c = a.cumul(T, 1); R.add((c["versiune"], float(np.nan_to_num(c["mm"][0, 0], nan=-1)), c["provizoriu"]))
            self.assertEqual(len(R), 1, (nume, R)); self.assertEqual(R.pop()[1], -1 if vreau is None else vreau, nume)

    def test_momentul_din_viitor_nu_blocheaza_corectiile(self):
        a = C.Arhiva(self.d, "anm", G, lambda: T + timedelta(hours=1))
        with self.assertRaises(C.Refuz): a.pune(T, g(1, 0), "corectat", T + timedelta(hours=2), "anm", ID, PV)


class Identitate(Baza):
    """B43-4: grila, proveniența și metadatele"""
    def test_aceeasi_forma_alta_grila(self):
        for k, v in (("lat0", 46.0), ("dlon", .02), ("nume", "alta")):
            h = {**G, k: v}; b = C.Arhiva(self.d, "anm", h, CEAS); self.assertNotEqual(b.grid_id, ID); self.pune(T, (1, 0)); self.assertIsNone(b.citeste(T))
            with self.assertRaises(C.Refuz): self.a.pune(T, g(1, 0), "corectat", T + timedelta(hours=1), "anm", b.grid_id, PV)
            with self.assertRaises(C.Refuz): C.verifica_monotonia([self.a.cumul(T, 1), b.cumul(T, 3)])

    def test_provenienta_obligatorie(self):
        for p in ({}, {**PV, "commit": "main"}, {**PV, "rulare": ""}, {**PV, "metoda": ""}, {**PV, "altceva": "x"}, None):
            with self.assertRaises(C.Refuz): self.a.pune(T, g(1, 0), "corectat", T + timedelta(hours=1), "anm", ID, p)

    def test_metadate_npz_nevalide_inseamna_lipsa(self):
        self.pune(T, (1, 0), "corectat"); p = self.a._cale(T)
        with np.load(p) as z: mm, m0 = z["mm"], json.loads(str(z["meta"]))
        def rescrie(m, mm=mm, refacut=True, **alt):
            if refacut and isinstance(m, dict): m = {k: v for k, v in m.items() if k != "sha256_meta"}; m["sha256_meta"] = C.hashlib.sha256(C._canonic(m)).hexdigest()
            np.savez_compressed(p, mm=mm, meta=np.array(m if isinstance(m, str) else json.dumps(m)), **alt)
        rescrie(m0); self.assertIsNotNone(self.a.citeste(T))
        rele = [("text", lambda: rescrie("nu e json")), ("listă", lambda: rescrie("[]")), ("null", lambda: rescrie("null")), ("fără sumă", lambda: rescrie({k: v for k, v in m0.items() if k != "sha256_meta"}, refacut=False)),
                ("stare schimbată fără sumă", lambda: rescrie({**m0, "stare": "necorectat"}, refacut=False)), ("câmp în plus", lambda: rescrie(m0, altul=mm)), ("float64", lambda: rescrie(m0, mm.astype("f8"))), ("obiect", lambda: rescrie(m0, np.array([[None, 1]], object))),
                ("negative", lambda: rescrie({**m0, "sha256": C._amprenta(g(-1, 0))}, g(-1, 0))), ("infinit", lambda: rescrie(m0, g(np.inf, 0)))]
        rele += [(k, lambda k=k: rescrie({q: v for q, v in m0.items() if q != k})) for k in m0 if k != "sha256_meta"]
        rele += [("%s=%r" % (k, v), lambda k=k, v=v: rescrie({**m0, k: v})) for k, v in (("schema", 1), ("stare", "bun"), ("calculat", "ieri"), ("calculat", "2026-12-27T09:20:00"), ("calculat", 5), ("calculat", "2026-12-27T08:00:00+00:00"), ("revizie", "1"), ("revizie", True), ("revizie", 0), ("conflict", 0), ("conflict", True), ("sursa", "opera"), ("ora", "2026122708"), ("grid_id", "0" * 64), ("sha256", None), ("proveniente", {}), ("proveniente", None))]
        for nume, f in rele:
            f(); self.assertIsNone(self.a.citeste(T), nume); c = self.a.cumul(T, 1); self.assertTrue(np.isnan(c["mm"]).all(), nume); self.assertEqual(c["ore_lipsa"], ["2026122709"], nume)
        self.assertEqual(self.pune(T, (1, 0), "corectat", 60), "reparat"); self.assertEqual(self.a.cumul(T, 1)["mm"][0, 0], 1)


def _scrie_ore(d, k, bar):
    a = C.Arhiva(d, "anm", G, CEAS); bar.wait()
    for m in range(20, 60): a.pune(T, g(m, 0), "corectat", T + timedelta(minutes=m + 60 * (k % 2)), "anm", ID, PV)


def _publica(d, k, bar, q):
    bar.wait(); n = 0
    while n < 8:
        baza = (M.ultima_valida(d)[0] or {"versiune": 0})["versiune"]
        try: M.publica(d, "flux%d" % k, {"p%d" % k: (b"%d-%d" % (k, n), "bin", META)}, T + timedelta(minutes=30), PM, baza); n += 1
        except M.VersiuneSchimbata: q.put(k)


class Concurenta(Baza):
    def porneste(self, f, n, *arg):
        x = multiprocessing.get_context("fork"); bar = x.Barrier(n); q = x.Queue(); P = [x.Process(target=f, args=(self.d, k, bar, *([q] if arg else []))) for k in range(n)]; [p.start() for p in P]; [p.join(60) for p in P]; self.assertEqual([p.exitcode for p in P], [0] * n)

    def test_mai_multi_scriitori_ai_aceleiasi_ore(self):
        self.porneste(_scrie_ore, 4); c = self.a.cumul(T, 1); self.assertEqual(c["mm"][0, 0], 59); self.assertEqual(self.a.citeste(T)[1]["calculat"], (T + timedelta(minutes=119)).isoformat()); self.assertFalse([f for f in os.listdir(self.d) if f.endswith(".tmp")])

    def test_publicari_simultane_nu_pierd_produse(self):
        self.porneste(_publica, 4, True); m, r = M.ultima_valida(self.d); self.assertFalse(r); self.assertEqual(m["versiune"], 32)
        self.assertEqual({x["id"]: M.open_citit(os.path.join(self.d, x["fisier"])) for x in m["produse"]}, {"p%d" % k: b"%d-7" % k for k in range(4)})

    def test_blocajul_tinut_de_altul_refuza(self):
        with blocaj.scriitor(self.d), self.assertRaises(blocaj.Ocupat):
            with blocaj.scriitor(self.d, .1): pass


META = {"nume": "Precipitații 3 h", "categorie": "radar", "stare": "experimental", "tip": "estimat", "sursa": "radar ANM", "licenta": "CC BY 4.0", "mentiune": "Date: ANM", "unitate": "mm", "activ": True, "valabil": "2026-12-27T09:00:00Z"}
PM = {"commit": "a" * 40, "rulare": "123", "sursa_date": "stare"}


class Manifest(unittest.TestCase):
    """B43-4 și B43-5"""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = self.t.name; self.baza = 0

    def pub(self, b, t=0, flux="cumule", i="c3", **k):
        m = M.publica(self.d, flux, {i: (b, "bin", META)}, T + timedelta(minutes=t), PM, k.pop("baza", self.baza), **k); self.baza = m["versiune"]; return m

    def date(self, i="c3"):
        m, r = M.ultima_valida(self.d); x = {x["id"]: x for x in m["produse"]}[i]; return M.open_citit(os.path.join(self.d, x["fisier"])), m["versiune"], r

    def cale(self, m, i="c3"): return os.path.join(self.d, {x["id"]: x for x in m["produse"]}[i]["fisier"])

    def test_fisier_corupt_cu_aceeasi_dimensiune(self):
        self.pub(b"unu"); m = self.pub(b"doi"); scrie(self.cale(m), b"dqi"); self.assertEqual(self.date(), (b"unu", 1, True))
        self.pub(b"trei", baza=1); self.assertEqual(self.date(), (b"trei", 3, False)); self.assertEqual(M._indicator(self.d, "index.anterior.json")["versiune"], 1)

    def test_indicator_absent_trunchiat_sau_gresit(self):
        self.pub(b"unu"); self.pub(b"doi"); p = os.path.join(self.d, "index.json"); b = M.open_citit(p)
        for q in (None, b"", b[:40], b"[]", b"null", b.replace(b'"versiune": 2', b'"versiune": 9')):
            if q is None: os.remove(p)
            else: scrie(p, q)
            self.assertEqual(self.date(), (b"unu", 1, True))

    def test_intrerupere_la_fiecare_inlocuire(self):
        self.pub(b"unu"); real = os.replace; pas = 0
        while True:
            n = [0]
            def cade(a, b):
                n[0] += 1
                if n[0] > pas: raise OSError("oprit")
                real(a, b)
            with mock.patch("blocaj.os.replace", side_effect=cade):
                try: self.pub(b"doi%d" % pas); break
                except OSError: pass
            self.assertEqual(self.date()[0], b"unu", pas); self.assertIsNotNone(M._indicator(self.d, "index.json"), pas); pas += 1
        self.assertEqual(pas, 5); self.assertEqual(self.date()[0], b"doi5"); self.assertFalse([f for _, _, F in os.walk(self.d) for f in F if f.endswith((".tmp", ".proba"))])

    def test_o_sursa_nu_elimina_alte_produse(self):
        self.pub(b"unu"); a = self.pub(b"li", 5, "fulgere", "li"); b = self.pub(b"doi", 10); x = lambda m, i: {x["id"]: x for x in m["produse"]}[i]
        self.assertEqual(x(a, "li"), x(b, "li")); self.assertEqual(self.date("li")[0], b"li")
        with self.assertRaises(M.Invalid): self.pub(b"x", 11, "cumule", "li")
        with self.assertRaises(M.Invalid): M.publica(self.d, "cumule", {}, T + timedelta(minutes=12), PM, self.baza, {"li": "oprit"})
        m = M.publica(self.d, "fulgere", {}, T + timedelta(minutes=12), PM, self.baza, {"li": "Sursa este oprită"}); self.assertEqual((x(m, "li")["activ"], x(m, "li")["motiv"], "fisier" in x(m, "li")), (False, "Sursa este oprită", False)); self.assertEqual(self.date()[0], b"doi")

    def test_versiunea_de_baza_schimbata(self):
        self.pub(b"unu"); self.pub(b"doi")
        with self.assertRaises(M.VersiuneSchimbata): self.pub(b"trei", baza=1)
        with self.assertRaises(M.Invalid): self.pub(b"trei", -60)
        self.assertEqual(self.date()[0], b"doi")

    def test_cititorul_in_curs_isi_termina_descarcarea(self):
        ceas = T.timestamp(); m = [self.pub(b"v%d" % i, 5 * i) for i in range(40)]; vechi = [self.cale(x) for x in m]
        for p, x in zip(vechi, range(40)):
            if os.path.exists(p): os.utime(p, (ceas + 300 * x, ceas + 300 * x))
        self.pub(b"v40", 200); exista = [os.path.exists(p) for p in vechi]; self.assertTrue(all(exista[-24:])); self.assertFalse(any(exista[:14])); self.assertLess(len(M._numere(self.d)), 28)

    def test_toate_versiunile_stricate_cer_interventie(self):
        for f in (self.pub(b"unu"), self.pub(b"doi")): scrie(self.cale(f), b"xxx")
        self.assertEqual(M.ultima_valida(self.d), (None, False))
        with self.assertRaises(M.Invalid): self.pub(b"trei", baza=0)

    def test_produse_si_provenienta_neconforme(self):
        self.pub(b"unu")
        for k, v in (("stare", "bun"), ("tip", "măsurat"), ("activ", False), ("activ", 1), ("valabil", "2026-12-27T09:00Z"), ("valabil", "2026-13-27T09:00:00Z"), ("nume", ""), ("scara", 0), ("scara", float("nan")), ("lipsa", -1.5), ("grid_id", "1x2"), ("interval_h", 3), ("necunoscut", 1), ("sha256", "0" * 64), ("id", "alt"), ("grid_id", ID), ("grila", G), ("domeniu", [29, 43, 20, 48]), ("domeniu", "România")):
            with self.assertRaises(M.Invalid, msg=(k, v)): M.publica(self.d, "cumule", {"c3": (b"x", "bin", {**META, k: v})}, T, PM, 1)
        with self.assertRaises(M.Invalid): M.publica(self.d, "cumule", {"c3": (b"x", "bin", {**META, "grid_id": ID, "grila": {**G, "lat0": 46.0}})}, T, PM, 1)
        for p in ({**PM, "commit": "main"}, {**PM, "rulare": "x"}, {**PM, "sursa_date": ""}, {"commit": "a" * 40}, None):
            with self.assertRaises(M.Invalid): M.publica(self.d, "cumule", {"c3": (b"x", "bin", META)}, T, p, 1)
        with self.assertRaises(M.Invalid): M.publica(self.d, "cumule", {}, T, PM, 1)
        with self.assertRaises(M.Invalid): M.publica(self.d, "cumule", {"../c3": (b"x", "bin", META)}, T, PM, 1)
        self.assertEqual(self.date(), (b"unu", 1, False))

    def test_schema_publicata_este_cea_verificata(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest_schema.json"), "rb") as f: self.assertEqual(json.load(f), M.schema())

    def test_cumulul_intra_in_manifest_cu_aceleasi_nume(self):
        with tempfile.TemporaryDirectory() as d:
            a = C.Arhiva(d, "anm", G, CEAS); a.pune(T, g(1, 0), "necorectat", T + timedelta(minutes=20), "anm", ID, PV); x = M.meta_cumul(a.cumul(T, 1)); a.pune(T, g(1, 0), "corectat", T + timedelta(minutes=40), "anm", ID, PV); y = M.meta_cumul(a.cumul(T, 1))
        for z in (x, y): m = M.publica(self.d, "cumule", {"a1": (b"aceiasi octeti", "bin", z)}, T, PM, self.baza); self.baza += 1; self.assertEqual({k: v for k, v in m["produse"][0].items() if k in z}, z)
        self.assertEqual((x["provizoriu"], y["provizoriu"]), (True, False)); self.assertNotEqual(x["versiune_continut"], y["versiune_continut"])


class Izolare(unittest.TestCase):
    def test_nimic_operational_nu_importa(self):
        aici = os.path.dirname(os.path.abspath(__file__)); ale = ("blocaj", "cumule", "publicare_manifest", "retentie", "retentie_locala")
        for f in os.listdir(aici):
            if f.endswith((".py", ".html", ".yml")) and f[:-3] not in ale + ("test_cumule", "test_retentie", "test_retentie_locala"):
                with open(os.path.join(aici, f), encoding="utf-8", errors="replace") as h: s = h.read()
                for m in ale: self.assertNotRegex(s, r"(?m)^\s*(import|from)\s+%s\b" % m, f)
                self.assertNotIn("manifest_client", s, f)


if __name__ == "__main__": unittest.main()
