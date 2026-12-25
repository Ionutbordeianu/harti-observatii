"""Pasul 1b: prognozele rămase fără măsurătoare se păstrează și se recuperează separat; statisticile oficiale rămân exact cele de azi."""
import collections
import copy
import json
import os
import random
import re
import signal
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

import buletin
import wis2
import evaluare as e
import obs_harti as o
import ogimet as og

IDS = ["0-20000-0-15310", "0-20000-0-15015", "0-20000-0-15999"]                 # a treia nu e pe Ogimet
T0 = datetime(2026, 12, 24, 4, tzinfo=timezone.utc); H = e.hkey(T0)
FULL = [2.0, 5.0, 10.0, 90.0, 0.4, 8.0, None, None, None]
BUL = [2.0, None, 10.0, 90.0, None, 8.0, None, None, None, "buletin"]


def mesaj(st, h, t="10100", p="60045", ir="2", extra=""):
    return "%s,%s,%s,%s,%s,00,AAXX %s%s1 %s %s7480 80902 %s 333 %s %s==" % (st, h[:4], h[5:7], h[8:10], h[11:], h[8:10], h[11:], st, ir, t, p, extra)


def ceas(t):
    class C(datetime):
        @classmethod
        def now(cls, tz=None):
            return t
    return mock.patch.object(e, "datetime", C)


class Baza(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name; self.cereri = []
        for x in (mock.patch.object(e, "ED", self.d), mock.patch.object(e, "copie_lim", return_value=0), mock.patch.object(og, "descarca", self.descarca),
                  mock.patch.object(e, "stations", return_value=(IDS, np.array([28.0, 23.9, 23.0]), np.array([45.4, 47.8, 46.0]), IDS))):
            x.start(); self.addCleanup(x.stop)
        self.zile, self.ore = {}, {}; self.txt = "\n".join(mesaj(s, H) for s in ("15310", "15015")); p = mock.patch.object(og, "ACTIV", True); p.start(); self.addCleanup(p.stop)

    def descarca(self, a, b):
        self.cereri.append((a, b)); return og.citeste(self.txt)

    def prognoza(self, issue="1", name="ICON", src="modele", t=T0, lead=3, **v):
        V = {x: np.full((1, 3), 1.0) for x in e.VARS}; V.update({k: np.array([x], float) for k, x in v.items()})
        if e.evid_semn() is None:
            e.evid_porneste()
        e.save_pending(src, name, issue, IDS, [e.ep_h(t)], [lead], V, [1])

    def la(self, h, store):
        """o evaluare la h ore după T0, cu starea citită de pe disc, ca în main"""
        with ceas(T0 + timedelta(hours=h)):
            e.aplica_tranzactia(); self.zile, self.ore = e.load_json(os.path.join(self.d, "zile.json"), {}), e.load_json(os.path.join(self.d, "ore.json"), {})
            return e.verify(store, self.zile, self.ore)

    def rec(self):
        R = e.rec_citeste(); return {(s, k.split("|")[2]): a[0] for z in R.values() for s, x in z.items() for k, a in x.items()}

    def n_(self):
        return sorted(x for x in os.listdir(self.d) if x.startswith("n_"))


GOL = {i: {} for i in IDS}; CUBUL = {i: {H: list(BUL)} for i in IDS}; PLIN = {i: {H: list(FULL)} for i in IDS}
ASTEPTAT = {("ogimet", "T"): 2, ("buletin", "T"): 1, ("ogimet", "W"): 2, ("ogimet", "P"): 2}


class TestRecuperare(Baza):
    def test_separat_si_o_singura_data(self):
        self.prognoza(); self.assertEqual(self.la(29, CUBUL), 0); self.assertEqual((self.n_(), self.rec(), self.cereri), ([], {}, []))
        self.assertEqual(self.la(31, CUBUL), 0); self.assertEqual(self.rec(), ASTEPTAT); self.assertEqual((self.zile, self.ore), ({}, {})); self.assertEqual(len(self.cereri), 1)
        for h in (32, 33, 60):
            self.assertEqual(self.la(h, CUBUL), 0)
        self.assertEqual(self.rec(), ASTEPTAT); self.assertEqual(len(self.cereri), 1); self.assertEqual(len(self.n_()), 1)     # rafala și stația fără sursă așteaptă
        a = e.rec_citeste()["2026-12-24"]["ogimet"]["modele|ICON|P|1–6 h"]; self.assertEqual(a[0], 2); self.assertAlmostEqual(a[3], 2 * (4.0 - 1.0))

    def test_eumetnet_la_timp_nu_lasa_nimic_de_recuperat(self):
        self.prognoza(); self.assertEqual(self.la(20, PLIN), 12); self.la(40, PLIN); self.assertEqual((self.n_(), self.rec(), self.cereri), ([], {}, []))

    def test_eumetnet_tarziu_are_intaietate_si_nu_intra_oficial(self):
        self.prognoza(); self.txt = ""; self.la(31, GOL); self.assertEqual(self.rec(), {}); n = self.la(35, PLIN)
        self.assertEqual((n, self.zile), (0, {})); self.assertEqual(self.rec(), {("eumetnet_tarziu", v): 3 for v in e.VARS}); self.assertEqual(self.n_(), [])

    def test_statie_lipsa_obisnuita_nu_e_oprire(self):
        S = {**PLIN, IDS[2]: {}}; self.prognoza(); self.la(31, S); self.assertEqual((self.n_(), self.cereri), ([], []))

    def test_reintroducerea_nu_dubleaza(self):
        self.prognoza(); self.la(31, CUBUL)
        for h in (32, 34, 50):
            self.prognoza(); self.la(h, CUBUL)
        self.assertEqual(self.rec(), ASTEPTAT); self.assertEqual(self.zile, {})

    def test_ogimet_cazut_apoi_revenit(self):
        self.prognoza(); t, self.txt = self.txt, ""; self.la(31, GOL); self.la(32, GOL); self.assertEqual(len(self.cereri), 2)
        self.txt = t; self.la(33, GOL); self.assertEqual(len(self.cereri), 2)                                    # pauza de 3 ore
        self.la(35, GOL); self.assertEqual(self.rec(), {k: n for k, n in ASTEPTAT.items() if k[0] == "ogimet"}); self.assertEqual(len(self.cereri), 3)
        for h in range(36, 90):
            self.la(h, GOL)
        self.assertEqual(len(self.cereri), 3)                                                                    # tot ce se putea primi s-a primit

    def test_cererile_se_opresc(self):
        self.prognoza(); self.txt = ""; ore = []
        for h in range(31, 100):
            n = len(self.cereri); self.la(h, GOL); ore += [h] * (len(self.cereri) - n)
        self.assertEqual(ore, [31, 32, 35, 41, 53]); self.assertEqual(len(ore), e.REC_CERERI)

    def test_ploaia_venita_mai_tarziu_se_cere_din_nou(self):
        """cazul din audit: stațiile dau întâi numai temperatura și vântul; ora nu este „citită definitiv”"""
        t = self.txt; self.prognoza(); self.txt = "\n".join(mesaj(s, H, p="") for s in ("15310", "15015")); self.la(31, GOL)
        self.assertEqual(self.rec(), {("ogimet", "T"): 2, ("ogimet", "W"): 2}); self.txt = t; self.la(32, GOL)
        self.assertEqual(self.rec(), {("ogimet", "T"): 2, ("ogimet", "W"): 2, ("ogimet", "P"): 2}); self.assertEqual(len(self.cereri), 2)
        self.la(40, GOL); self.assertEqual(len(self.cereri), 2)
        x = e.load_json(os.path.join(self.d, "ogimet.json"), {})[H][IDS[0]]; self.assertEqual(x["n"], {"T": 1, "W": 1, "P": 2}); self.assertEqual(x["v"]["P"], 4.0)

    def test_o_statie_intarziata_nu_repeta_cererea_pentru_celelalte(self):
        t = self.txt; self.prognoza(); self.txt = t.splitlines()[0]; self.la(31, GOL); self.txt = t.replace("60045", "60095").splitlines()[0] + "\n" + t.splitlines()[1]; self.la(32, GOL)
        self.assertEqual(self.rec()["ogimet", "P"], 2); x = e.load_json(os.path.join(self.d, "ogimet.json"), {})[H]
        self.assertEqual((x[IDS[0]]["v"]["P"], x[IDS[0]]["n"]["P"], x[IDS[1]]["n"]["P"]), (4.0, 1, 2))               # prima valoare rămâne

    def test_ogimet_e_oprit_implicit(self):
        import subprocess, sys
        self.assertEqual(subprocess.run([sys.executable, "-c", "import ogimet; print(ogimet.ACTIV)"], capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "OGIMET_ACTIV"},
                                        cwd=os.path.dirname(os.path.abspath(og.__file__))).stdout.strip(), "False")
        with mock.patch.object(og, "ACTIV", False):
            self.prognoza(); self.la(31, CUBUL); self.assertEqual((self.cereri, self.rec()), ([], {("buletin", "T"): 3}))

    def test_o_eroare_la_recuperare_nu_atinge_oficialul(self):
        self.prognoza("1"); self.prognoza("2", t=T0 + timedelta(hours=20)); S = {i: {e.hkey(T0 + timedelta(hours=20)): list(FULL)} for i in IDS}
        with mock.patch.object(e, "rec_numara", side_effect=RuntimeError):
            self.assertEqual(self.la(31, S), 12)
        self.assertEqual(len(self.n_()), 1); self.la(32, S); self.assertEqual(self.rec()["ogimet", "P"], 2)     # păstrată și recuperată mai târziu

    def test_eroare_persistenta_la_un_fisier_auxiliar(self):
        """auditul din PR 31, runda 1, punctul 2: orice fișier de recuperare ar eșua, oficialul se salvează, iar perechile rămân de recuperat"""
        S = {**CUBUL, IDS[0]: PLIN[IDS[0]]}; T = {("buletin", "T"): 2}; js, npz = e.save_json, np.savez_compressed
        for care, ramane in (("recuperat.json", "n_"), ("recuperat_copie.json", "n_"), ("n_", "p_"), ("toate", "p_")):
            for x in os.listdir(self.d):
                q = os.path.join(self.d, x); e.shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
            self.prognoza("1"); self.prognoza("2", W=[np.nan] * 3)

            def rau_js(p, x):
                if os.path.basename(p).startswith(care + ".") or os.path.basename(p) == care or care == "toate" and "recuperat" in p:
                    raise OSError("disc")
                return js(p, x)

            def rau_npz(f, **k):
                if care in ("n_", "toate") and os.path.basename(getattr(f, "name", str(f))).startswith("n_"):
                    raise OSError("disc")
                return npz(f, **k)
            with mock.patch.object(og, "ACTIV", False), mock.patch.object(e, "save_json", rau_js), mock.patch.object(np, "savez_compressed", rau_npz):
                self.assertEqual([self.la(31, S), self.la(32, S), self.la(33, S)], [7, 0, 0], care)                  # eroarea ține trei evaluări
                self.assertEqual(sum(a[0] for z in e.load_json(os.path.join(self.d, "zile.json"), {}).values() for a in z.values()), 7); self.assertEqual(self.rec(), {})
                self.assertEqual({x[:2] for x in os.listdir(self.d) if x[:2] in ("n_", "p_")}, {ramane}, care); self.assertFalse(os.path.exists(os.path.join(self.d, "_tranzactie")))
            with mock.patch.object(og, "ACTIV", False):
                for h in (34, 35, 36):
                    self.assertEqual(self.la(h, S), 0); self.assertEqual(self.rec(), {k: 2 * n for k, n in T.items()}, care)
                self.assertEqual([x for x in os.listdir(self.d) if x.startswith("p_")], []); self.assertEqual(sum(a[0] for z in self.zile.values() for a in z.values()), 7)

    def test_rulare_reintrodusa_cat_asteapta_arhivarea(self):
        npz = np.savez_compressed

        def rau(f, **k):
            if os.path.basename(getattr(f, "name", str(f))).startswith("n_"):
                raise OSError("disc")
            return npz(f, **k)
        with mock.patch.object(og, "ACTIV", False):
            with mock.patch.object(np, "savez_compressed", rau):
                self.prognoza(); self.la(31, CUBUL); self.prognoza(); self.la(32, CUBUL)
            self.prognoza(); self.la(33, CUBUL); self.prognoza(); self.la(34, CUBUL); self.assertEqual(self.rec(), {("buletin", "T"): 3}); self.assertEqual(self.zile, {})

    def test_reimport_dupa_expirarea_evidentei(self):
        """auditul din PR 31, runda 1, punctul 3: la +361 h evidența rulării a expirat; aceeași prognoză reintrodusă nu se mai recuperează"""
        n = [np.nan] * 3; P = lambda: self.prognoza(T=[1, 1, np.nan], W=n, G=n, P=n)
        P(); self.la(31, GOL); self.assertEqual(self.rec(), {("ogimet", "T"): 2}); self.assertEqual(self.n_(), [])
        for h in (24 * e.EVID_ZILE - 1, 24 * e.EVID_ZILE, 24 * e.EVID_ZILE + 1, 360, 361, 500):                    # în jurul expirării și după
            self.la(h, GOL); P(); self.la(h, GOL); self.assertEqual(self.rec(), {("ogimet", "T"): 2}, h); self.assertEqual(self.zile, {})
        with mock.patch.object(og, "ACTIV", False):                                                               # la fel cu temperatura din buletin
            self.prognoza("b"); self.la(31, CUBUL); self.assertEqual(self.rec()["buletin", "T"], 3); self.la(360, CUBUL); self.prognoza("b"); self.la(361, CUBUL); self.assertEqual(self.rec()["buletin", "T"], 3)

    def test_ogimet_oprit_nu_foloseste_nici_valorile_vechi(self):
        self.prognoza("1"); self.la(31, GOL); self.assertEqual(self.rec()["ogimet", "P"], 2); f = open(os.path.join(self.d, "ogimet.json"), "rb").read()
        with mock.patch.object(og, "ACTIV", False):
            self.prognoza("2"); self.la(32, GOL); self.assertEqual(self.rec()["ogimet", "P"], 2); self.assertEqual(open(os.path.join(self.d, "ogimet.json"), "rb").read(), f)
        self.la(33, GOL); self.assertEqual(self.rec()["ogimet", "P"], 4); self.assertEqual(len(self.cereri), 1)

    def test_sume_recuperate_stricate(self):
        self.prognoza("1"); self.la(31, CUBUL); open(os.path.join(self.d, "recuperat.json"), "w").write("{"); self.assertEqual(self.rec(), ASTEPTAT)   # din copie
        open(os.path.join(self.d, "recuperat_copie.json"), "w").write("{"); self.prognoza("2"); self.la(32, CUBUL)
        self.assertIsNone(e.rec_citeste()); self.assertEqual(len(self.n_()), 2)                                   # nu se scrie peste ele; prognoza e păstrată

    def test_fisier_pastrat_stricat(self):
        self.prognoza(); self.la(31, GOL); open(os.path.join(self.d, self.n_()[0]), "wb").write(b"x"); self.la(32, GOL); self.assertEqual(len(self.n_()), 1)

    def test_expira_dupa_30_de_zile(self):
        self.prognoza(); self.txt = ""; self.la(31, GOL); self.assertEqual(len(self.n_()), 1); self.la(24 * 31, GOL); self.assertEqual(self.n_(), [])

    def test_ponderi_clasament_pagina_nu_citesc_recuperatul(self):
        self.prognoza("1"); self.la(31, CUBUL); w = (e.weights(self.zile), e.ranking(self.zile, self.ore), e.summarize(self.zile, self.ore)); R = e.rec_citeste()
        for z in R.values():
            for s in z.values():
                for a in s.values():
                    a[2] *= 1000
        e.save_json(os.path.join(self.d, "recuperat.json"), R); self.la(32, CUBUL)
        self.assertEqual(w, (e.weights(self.zile), e.ranking(self.zile, self.ore), e.summarize(self.zile, self.ore)))

    def test_oprire_la_orice_operatie_pe_disc(self):
        reale = {(m, f): getattr(m, f) for m, f in ((os, "replace"), (os, "remove"), (os, "makedirs"), (e.shutil, "rmtree"), (np, "savez_compressed"), (json, "dump"))}; opriri = 0
        for pas in range(1, 120):
            for x in os.listdir(self.d):
                q = os.path.join(self.d, x); e.shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
            for i in "123":
                self.prognoza(i)
            self.prognoza("4", t=T0 + timedelta(hours=20)); S = copy.deepcopy(CUBUL); k = [0]
            for i in IDS:
                S[i][e.hkey(T0 + timedelta(hours=20))] = list(FULL)

            def cu(f):
                def g(*a, **b):
                    k[0] += 1
                    if k[0] == pas:
                        raise KeyboardInterrupt
                    return f(*a, **b)
                return g
            ps = [mock.patch.object(m, f, cu(r)) for (m, f), r in reale.items()]
            for x in ps:
                x.start()
            try:
                self.la(31, S); oprit = False
            except KeyboardInterrupt:
                oprit = True
            finally:
                for x in ps:
                    x.stop()
            opriri += oprit
            self.la(32, S); self.la(33, S)
            self.assertEqual(self.rec(), {k_: 3 * n for k_, n in ASTEPTAT.items()}, "oprire la pasul %d" % pas); self.assertEqual(sum(a[0] for z in self.zile.values() for a in z.values()), 12)
            if not oprit:
                break
        self.assertFalse(oprit); self.assertGreater(opriri, 20)

    def test_oficialul_e_identic_cu_codul_de_azi(self):
        """secvențe la întâmplare: observații care sosesc, întârzie sau lipsesc; oficialul trebuie să iasă la fel, cu și fără pasul 1b"""
        q = np.random.default_rng(3); gol = lambda *a, **k: ([], [], {})
        for proba in range(12):
            ev = [(h, {i: {e.hkey(T0 + timedelta(hours=j)): (list(FULL) if x < .4 else list(BUL) if x < .7 else None) for j, x in enumerate(q.random(12))} for i in IDS}) for h in range(6, 60, 5)]
            for _, S in ev:
                for r in S.values():
                    for h in [h for h, v in r.items() if v is None]:
                        del r[h]
            val = q.uniform(0, 5, (12, 4, 3)); rez = []
            for fara in (False, True):
                for x in os.listdir(self.d):
                    p = os.path.join(self.d, x); e.shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
                for j in range(12):
                    self.prognoza(str(j), t=T0 + timedelta(hours=j), **{v: val[j, n] for n, v in enumerate(e.VARS)})
                with mock.patch.object(e, "rec_numara", gol) if fara else mock.patch.object(e, "REC_ZILE", 30), mock.patch.object(e, "rec_pastreaza", lambda rl, d, R: (rl, None)) if fara else mock.patch.object(e, "KEEP_DAYS", 400):
                    n = [self.la(h, S) for h, S in ev]
                rez.append((n, self.zile, self.ore, e.load_json(os.path.join(self.d, "evidenta.json"), {}), sorted(x for x in os.listdir(self.d) if x.startswith("p_"))))
            self.assertEqual(rez[0], rez[1])


class TestOgimet(unittest.TestCase):
    def p(self, *m, h="2026-12-24T06"):
        return og.ploaia_orei(og.citeste("\n".join(m)), IDS[0], h)

    def ora(self, p3, p1, p2, ir="2"):
        return self.p(mesaj("15310", "2026-12-24T04", p=p1), mesaj("15310", "2026-12-24T05", p=p2), mesaj("15310", "2026-12-24T06", p=p3, ir=ir))

    def test_exemplul_din_audit(self):
        """3 h = 1 mm, orele 0,5 și 0,8: −0,3 mm nu înseamnă „fără ploaie”"""
        self.assertEqual(self.ora("60017", "69955", "69985"), (None, "neconcordanță"))

    def test_reconstructie(self):
        self.assertEqual(self.ora("69967", "69915", "69925"), (.3, "3h−2h")); self.assertEqual(self.ora("60007", "60005", "60005"), (0.0, "3h=0"))
        self.assertEqual(self.ora("60007", "69925", "60005"), (None, "neconcordanță")); self.assertEqual(self.ora("60017", "69955", "69955"), (None, "sub rotunjire"))
        self.assertEqual(self.ora("60057", "69955", "69955"), (4.0, "3h−2h")); self.assertEqual(self.ora("69937", "69915", "69925"), (0.0, "3h−2h")); self.assertEqual(self.ora("69967", "", "69925")[0], None)

    def test_lipsa_nu_devine_zero(self):
        for ir in "34":
            self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="", ir=ir)), (None, "iR=" + ir))

    def test_iR_contrazis_de_grupe(self):
        """cazul din audit: iR = 3 sau 4 spune că nu există grupă de ploaie; 60045 lângă el nu se acceptă ca 4 mm"""
        for ir in ("3", "4", "/", "7"):
            self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="60045", ir=ir)), (None, "contradictoriu"))
        self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="60045", ir="1")), (None, "contradictoriu"))       # grupa e în secțiunea 3
        self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="60045", ir="2")), (4.0, "1h")); self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="60045", ir="0")), (4.0, "1h"))
        s1 = "15310,2026,12,24,06,00,AAXX 24061 15310 %s7480 80902 10100 60045 333 58005%s=="
        self.assertEqual(self.p(s1 % ("1", "")), (4.0, "1h")); self.assertEqual(self.p(s1 % ("2", "")), (None, "contradictoriu"))
        self.assertEqual(self.p(s1 % ("0", " 60095")), (None, "contradictoriu")); self.assertEqual(self.p(s1 % ("0", " 60045")), (4.0, "1h"))   # două valori diferite / aceeași
        self.assertEqual(og.decodeaza("AAXX 24061 15310 37480 80902 10100 333 60045==")["T"], 10.0)                    # restul mesajului rămâne bun

    def test_urme_990(self):
        self.assertEqual(self.p(mesaj("15310", "2026-12-24T06", p="69905")), (0.0, "urme")); self.assertEqual(self.ora("69907", "60005", "60005"), (0.0, "urme"))
        self.assertEqual(self.ora("69907", "69915", "60005"), (None, "neconcordanță")); self.assertEqual(self.ora("60007", "69905", "60005"), (None, "neconcordanță"))
        r = og.decodeaza("AAXX 24061 15310 27480 80902 10100 333 69905=="); self.assertEqual((r["P"], r["urme"]), ({1: 0.0}, {1}))
        self.assertEqual(self.p()[0], None); self.assertEqual(self.p("15310,2026,12,24,06,00,AAXX 24061 15310 NIL==")[0], None)

    def test_mesaj_real(self):
        r = og.decodeaza("AAXX 23001 15015 01556 81201 10054 20044 39544 42760 51019 69911 71062 885// 333 55005 20226 55300 20000 58033 69917 91002 90710 91102 555 60005==")
        self.assertEqual((r["T"], round(r["W"], 1), r["P"], r["iR"]), (5.4, 3.6, {6: .1, 3: .1}, "0")); self.assertNotIn("G", r)

    def test_alta_statie_sau_alta_ora_in_mesaj(self):
        self.assertEqual(og.citeste("15310,2026,12,24,06,00,AAXX 24051 15310 27480 80902 10100=="), {}); self.assertEqual(og.citeste("15310,2026,12,24,06,00,AAXX 24061 15015 27480 80902 10100=="), {})
        self.assertEqual(og.citeste("<html>eroare</html>"), {})


class TestEumetnetTreiOre(unittest.TestCase):
    def pr(self, p3, a, b):
        def c(per, v):
            return {"domain": {"axes": {"t": {"values": [x for x in v]}}}, "ranges": {"precipitation_amount:1.4:sum:" + per: {"values": list(v.values())}}}
        r, c3 = o.fara_3h(o.edr_parse({"coverages": [c("PT1H", {"2026-12-24T04:00:00Z": a, "2026-12-24T05:00:00Z": b}), c("PT3H", {"2026-12-24T06:00:00Z": p3})]}))
        inv = o.INVALID in r["2026-12-24T06"]; r = {t: o.curat(x) for t, x in r.items()}; n = o.deduce_3h(r, c3); return o.INVALID if n or inv else r["2026-12-24T06"][4]

    def test_diferenta_negativa_ramane_lipsa(self):
        self.assertEqual(self.pr(1.0, .5, .8), o.INVALID); self.assertEqual(self.pr(0.0, .5, 0.0), o.INVALID); self.assertEqual(self.pr(0.0, 0.0, 0.0), 0.0); self.assertEqual(self.pr(1.0, .2, .3), .5); self.assertEqual(self.pr(.5, .2, .3), 0.0)


    def test_valori_brute_negative(self):
        """cazul din audit: −0,2 mm nu este „fără ploaie”. −0,1 este codul OMM pentru urme (B/C 1.10.3.3.2): cantitate 0"""
        for v, x in ((-.2, o.INVALID), (-1.0, o.INVALID), (-.1, 0.0), (0.0, 0.0), (.3, .3)):
            self.assertEqual(o.ploaie_bruta(v), x)
        def ora1(v): return o.edr_parse({"domain": {"axes": {"t": {"values": ["2026-12-24T04:00:00Z"]}}}, "ranges": {"precipitation_amount:1.4:sum:PT1H": {"values": [v]}, "air_temperature:2.0:point:PT0S": {"values": [5.0]}}})["2026-12-24T04"][4]
        self.assertEqual(ora1(-.2), o.INVALID); self.assertEqual(ora1(-.1), 0.0); self.assertEqual(ora1(.4), .4)
        self.assertEqual(self.pr(-.2, 0.0, 0.0), o.INVALID); self.assertEqual(self.pr(-.1, 0.0, 0.0), 0.0); self.assertIsNone(self.pr(1.0, -.2, 0.0)); self.assertEqual(self.pr(-.1, .5, 0.0), o.INVALID)

    def test_diferenta_se_judeca_inainte_de_rotunjire(self):
        """cazul din audit: 0,50 − 0,30 − 0,24 = −0,04 dădea −0,0, luat drept zero"""
        self.assertEqual(self.pr(.50, .30, .24), o.INVALID); self.assertEqual(self.pr(.50, .30, .2001), o.INVALID)
        for p3, a, b, x in ((.3, .1, .2, 0.0), (.7, .1, .6, 0.0), (1.1, .4, .7, 0.0), (.6, .1, .2, .3)):           # erorile de reprezentare nu contează
            self.assertEqual(self.pr(p3, a, b), x); self.assertEqual(str(self.pr(p3, a, b)), str(x))                 # nici „−0,0”
        self.assertIsNone(self.pr(1.0, None, .2))                                                                  # o oră dinainte lipsește: lipsă, nu invalid


class BazaDeducere:
    W = IDS[0]; Z = "2026-12-24T"

    @staticmethod
    def rasp(p1, p3):
        c = lambda per, d: {"domain": {"axes": {"t": {"values": ["2026-12-24T%02d:00:00Z" % h for h in d]}}}, "ranges": {"precipitation_amount:1.4:sum:" + per: {"values": list(d.values())}}}
        return o.edr_parse({"coverages": [c("PT1H", p1), c("PT3H", p3)]})

    @staticmethod
    def rand(p):
        return [2.0, None, 5.0, 90.0, p, 1.0, None, None, None]

    def citeste(self, d, *raspunsuri):
        """o citire completă, cu arhiva pe disc; raspunsuri: adresa principală, apoi a doua"""
        got = {}
        for r in raspunsuri:
            for t, x in r.items():
                got[t] = o.merge_row(x, got[t]) if t in got else x
        c = os.path.join(d, "arhiva_orara.json")
        with mock.patch.object(o, "STORE", c), mock.patch.object(o, "edr_all", lambda *a: ({self.W: got}, 1)), mock.patch.object(o, "reparare", dict), mock.patch.object(o, "HERE", d), \
                mock.patch.object(buletin, "complete", lambda *a, **b: 0), mock.patch.object(wis2, "completeaza", lambda *a: 0), ceas_obs():
            o.update_store()
        S = json.load(open(c)); x = json.dumps({w: r for w, r in S.items() if w != o.PROV}); self.assertNotIn(o.TREI_ORE, x); self.assertNotIn(o.INVALID, x); return S

    def ploaia(self, S):
        return [S[self.W].get(self.Z + str(h), [None] * 5)[4] for h in (13, 14, 15)]


class TestDeducere3h(BazaDeducere, unittest.TestCase):
    """auditul din PR 31, runda 1, punctul 1: ora sinoptică se deduce și cu orele dinainte aflate numai în arhivă sau la cealaltă adresă"""
    def test_doua_citiri_nicio_comparatie_falsa(self):
        """0,5 mm la 13 numai în arhivă; răspunsul are 14 = 0 și 3 h = 0 la 15. Ora 15 se contrazice: nu devine 0 și nu intră în scor"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(e, "ED", os.path.join(d, "ev")), mock.patch.object(e, "copie_lim", return_value=0):
            os.makedirs(e.ED); json.dump({self.W: {self.Z + "13": self.rand(.5)}}, open(os.path.join(d, "arhiva_orara.json"), "w")); e.evid_porneste(); n = [np.nan]; Z, H_ = {}, {}
            e.save_pending("modele", "ICON", "1", [self.W], [e.ep_h(datetime(2026, 12, 24, 15, tzinfo=timezone.utc))], [3], {"P": np.array([[1.0]]), "T": np.array([n]), "W": np.array([n]), "G": np.array([n])}, [1])
            for p1 in ({14: 0.0}, {13: .5, 14: 0.0}):
                S = self.citeste(d, self.rasp(p1, {15: 0.0})); self.assertEqual(self.ploaia(S), [.5, 0.0, None])
                with ceas(datetime(2026, 12, 24, 18, tzinfo=timezone.utc)):
                    self.assertEqual(e.verify(S, Z, H_), 0)
            self.assertEqual(Z, {})
            S = self.citeste(d, self.rasp({13: .5, 14: 0.0, 15: .2}, {})); self.assertEqual(self.ploaia(S), [.5, 0.0, .2])       # măsurătoarea directă venită apoi se ia și se numără
            with ceas(datetime(2026, 12, 24, 19, tzinfo=timezone.utc)):
                self.assertEqual(e.verify(S, Z, H_), 1)

    def test_orele_dinainte_din_arhiva_fac_deducerea_posibila(self):
        with tempfile.TemporaryDirectory() as d:
            json.dump({self.W: {self.Z + "13": self.rand(.3), self.Z + "14": self.rand(.1)}}, open(os.path.join(d, "arhiva_orara.json"), "w"))
            self.assertEqual(self.ploaia(self.citeste(d, self.rasp({}, {15: .9}))), [.3, .1, .5])

    def test_lipsa_orelor_dinainte_nu_schimba_arhiva(self):
        for vechi in (0.0, .4, None):
            with tempfile.TemporaryDirectory() as d:
                json.dump({self.W: {self.Z + "15": self.rand(vechi)}}, open(os.path.join(d, "arhiva_orara.json"), "w")); self.assertEqual(self.ploaia(self.citeste(d, self.rasp({14: .1}, {15: .9}))), [None, .1, vechi])

    def test_cantitatea_din_arhiva_nu_se_inlocuieste_cu_o_deducere(self):
        """0,6 mm la 15, măsurat direct la citirea dinainte; acum vine numai cantitatea pe 3 ore"""
        for p1, p3, x in (({13: .1, 14: .1}, .9, .6), ({13: 0.0, 14: 0.0}, 0.0, .6), ({13: .5, 14: .5}, .2, .6)):
            with tempfile.TemporaryDirectory() as d:
                json.dump({self.W: {self.Z + "15": self.rand(.6)}}, open(os.path.join(d, "arhiva_orara.json"), "w")); self.assertEqual(self.ploaia(self.citeste(d, self.rasp(p1, {15: p3})))[2], x)
        with tempfile.TemporaryDirectory() as d:                                                       # un 0 scris de regula veche se corectează
            json.dump({self.W: {self.Z + "15": self.rand(0.0)}}, open(os.path.join(d, "arhiva_orara.json"), "w")); self.assertEqual(self.ploaia(self.citeste(d, self.rasp({13: .1, 14: .1}, {15: .9}))), [.1, .1, .7])

    def test_a_doua_adresa(self):
        """ora dinainte și măsurătoarea directă pot veni de la cealaltă adresă; directa are întâietate față de deducere"""
        for a, b, x in ((({14: 0.0}, {15: 0.0}), ({13: .5}, {}), [.5, 0.0, None]), (({13: .1, 14: .1}, {15: .9}), ({15: .6}, {}), [.1, .1, .6]), (({15: .6}, {}), ({13: .1, 14: .1}, {15: .9}), [.1, .1, .6]), (({14: .2}, {}), ({13: .1}, {15: .9}), [.1, .2, .6])):
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(self.ploaia(self.citeste(d, self.rasp(*a), self.rasp(*b))), x)


class TestProvenienta(BazaDeducere, unittest.TestCase):
    """auditul din PR 31, runda 2, punctul B: o oră dedusă se judecă din nou când se schimbă orele dinainte; una măsurată direct, inclusiv 0, rămâne"""
    def pasi(self, *P, arhiva=None, intre=None):
        """citiri succesive, fiecare cu starea luată de pe disc; P: (ploaia pe 1 h, ploaia pe 3 h). Întoarce ploaia orelor 13, 14, 15 după fiecare"""
        with tempfile.TemporaryDirectory() as d:
            if arhiva:
                json.dump({self.W: {self.Z + str(h): self.rand(x) for h, x in arhiva.items()}}, open(os.path.join(d, "arhiva_orara.json"), "w"))
            out = []
            for k, (p1, p3) in enumerate(P):
                if intre and k:
                    intre(d)
                out.append(self.ploaia(self.citeste(d, self.rasp(p1, p3))))
            return out

    def test_exemplul_auditului(self):
        self.assertEqual(self.pasi(*[(p, {15: .9}) for p in ({13: 0, 14: 0}, {13: .5, 14: .4}, {13: .5, 14: .4, 15: 0})]), [[0, 0, .9], [.5, .4, 0], [.5, .4, 0]])

    def test_deducerea_urmareste_intrarile(self):
        T3 = {15: .9}
        for P, x in ((({13: .1, 14: .1}, T3), ({13: .5, 14: .5}, T3)), .7), ((({13: .5, 14: .5}, T3), ({13: .1, 14: .1}, T3)), None), ((({13: .1, 14: .1}, T3), ({13: .1, 14: .1}, {15: 1.2})), .7):
            r = self.pasi(*P); self.assertEqual(r[0][2], x); self.assertEqual(r[1][2], {.7: None if P[1][1] == T3 else 1.0, None: .7}[x])      # diferență negativă ⇄ deducere bună
        self.assertEqual([r[2] for r in self.pasi(({13: .1, 14: .1}, T3), ({13: .2}, {}), ({14: .5}, {}), ({14: .8}, {}))], [.7, .6, .2, None])         # orele dinainte se corectează când cantitatea pe 3 ore nu mai vine
        self.assertEqual([r[2] for r in self.pasi(({14: .1}, T3), ({13: .1}, {}))], [None, .7])                                                       # ora dinainte sosește abia apoi
        self.assertEqual([r[2] for r in self.pasi(({}, {15: 0}), ({13: .5}, {}))], [0, None])
        self.assertEqual([r[2] for r in self.pasi(({13: .1, 14: .1}, T3), ({}, {15: -5.0}))], [.7, None])                                             # cantitatea pe 3 ore devine invalidă

    def test_dedus_direct_apoi_iar_pe_3_ore(self):
        for direct in (.6, 0):
            r = self.pasi(({13: .1, 14: .1}, {15: .9}), ({15: direct}, {}), ({13: .5, 14: .4}, {15: .9}), ({13: 0, 14: 0}, {15: .9}), ({13: .5, 14: .5}, {15: 0}), ({}, {15: -5.0}), ({15: -5.0}, {}))
            self.assertEqual([x[2] for x in r], [.7] + [direct] * 6)
        self.assertEqual([x[2] for x in self.pasi(({15: .6}, {}), ({15: .2}, {}))], [.6, .2])                                                          # o măsurătoare directă corectată se ia

    def test_arhiva_veche_cu_provenienta_necunoscuta(self):
        for vechi, x in ((.6, .6), (0, .7), (None, .7)):
            self.assertEqual(self.pasi(({13: .1, 14: .1}, {15: .9}), arhiva={15: vechi})[0][2], x)

    def test_arhiva_scrisa_intre_timp_de_alt_cod(self):
        """revenire la codul vechi sau la o copie: înregistrarea nu se mai potrivește, deci proveniența e necunoscută"""
        def alta(d):
            p = os.path.join(d, "arhiva_orara.json"); S = json.load(open(p)); S[self.W][self.Z + "15"][4] = .3; json.dump(S, open(p, "w"))
        self.assertEqual([x[2] for x in self.pasi(({13: 0, 14: 0}, {15: .9}), ({13: .5, 14: .4}, {15: .9}), intre=alta)], [.9, .3])

    def test_provenienta_stricata_sau_absenta(self):
        R = lambda x: {self.Z + "15": [None] * 9 + [x]}
        for ce in (5, [], {}, {"x": 5}, R(None), R({}), R({"semn": 1, "st": {}}), None, "tip", "fals"):
            def strica(d):
                p = os.path.join(d, "arhiva_orara.json"); S = json.load(open(p)); r = S[o.PROV][self.Z + "15"][9]
                if ce == "tip":
                    r["st"][self.W] = ["z"]
                elif ce == "fals":
                    r["semn"] = "0"
                else:
                    S.pop(o.PROV); S.update({} if ce is None else {o.PROV: ce})
                json.dump(S, open(p, "w"))
            self.assertEqual([x[2] for x in self.pasi(({13: 0, 14: 0}, {15: .9}), ({13: .5, 14: .4}, {15: .9}), intre=strica)], [.9, .9], ce)

    def cu_eroare(self, d, r, unde, ce):
        """o citire în care operația `unde` cu arhiva eșuează; pe disc trebuie să rămână starea dinainte sau cea nouă, întregi"""
        n = [0]; vechi = {"replace": os.replace, "dump": json.dump}

        def rau(*a, **k):
            if unde == "dump" or a[1].endswith("arhiva_orara.json"):
                n[0] += 1; raise ce("disc")
            return vechi[unde](*a, **k)
        p = os.path.join(d, "arhiva_orara.json"); inainte = open(p, "rb").read()
        with mock.patch.object(os if unde == "replace" else json, unde, rau), self.assertRaises(ce):
            self.citeste(d, r)
        self.assertEqual((n[0], open(p, "rb").read()), (1, inainte))

    def test_eroare_de_scriere_apoi_direct_si_corectie(self):
        """auditul din PR 31, runda 3: dedus → aceeași valoare măsurată direct → PT3H corectat. Valoarea și proveniența nu se pot despărți; scorul oficial e bun"""
        class Oprit(BaseException):
            pass
        for v, p13, p3 in ((0, 0, 0), (.6, .1, .8)):
            for unde, ce in ((None, None), ("replace", OSError), ("dump", OSError), ("replace", Oprit), ("dump", Oprit)):
                with tempfile.TemporaryDirectory() as d, mock.patch.object(e, "ED", os.path.join(d, "ev")), mock.patch.object(e, "copie_lim", return_value=0):
                    os.makedirs(e.ED); e.evid_porneste(); n = [np.nan]; Z, H_ = {}, {}
                    e.save_pending("modele", "ICON", "1", [self.W], [e.ep_h(datetime(2026, 12, 24, 15, tzinfo=timezone.utc))], [3], {"P": np.array([[0.0]]), "T": np.array([n]), "W": np.array([n]), "G": np.array([n])}, [1])
                    self.assertEqual(self.ploaia(self.citeste(d, self.rasp({13: p13, 14: p13}, {15: p3})))[2], v); direct = self.rasp({15: v}, {})
                    if unde:
                        self.cu_eroare(d, direct, unde, ce)
                    self.citeste(d, direct); S = self.citeste(d, self.rasp({13: 0, 14: 0}, {15: .9})); self.assertEqual(self.ploaia(S)[2], v)
                    with ceas(datetime(2026, 12, 24, 18, tzinfo=timezone.utc)):
                        self.assertEqual(e.verify(S, Z, H_), 1)
                    a = next(a for z in Z.values() for k, a in z.items() if "|P|" in k); self.assertAlmostEqual(a[1], -v)                      # eroarea față de valoarea măsurată

    @unittest.skipUnless(hasattr(signal, "SIGXFSZ"), "limita de mărime a fișierelor există numai pe Unix")
    def test_disc_plin_la_inchiderea_fisierului(self):
        """verificarea de după runda 3: ultimii octeți nu încap și eroarea apare abia la golirea bufferului. Eroare reală a sistemului
           (RLIMIT_FSIZE), nu simulată; arhiva veche rămâne identică, iar reluarea merge"""
        import resource
        for n in (0, 300):                                                                       # arhivă mai mică și mai mare decât un buffer
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "arhiva_orara.json"); json.dump({"0-20000-0-159%03d" % k: {self.Z + "%02d" % h: self.rand(.1) for h in range(13)} for k in range(n)}, open(p, "w"))
                self.citeste(d, self.rasp({13: 0, 14: 0}, {15: 0})); vechi = open(p, "rb").read(); direct = self.rasp({15: 0}, {}); self.citeste(d, direct); nou = open(p, "rb").read()
                self.assertTrue((len(nou) > 65536) == bool(n))
                for lim in (len(nou) - 1, len(nou) - 5, len(nou) // 2, 0):
                    with open(p, "wb") as fh:
                        fh.write(vechi)
                    h, r = signal.signal(signal.SIGXFSZ, signal.SIG_IGN), resource.getrlimit(resource.RLIMIT_FSIZE)
                    try:
                        resource.setrlimit(resource.RLIMIT_FSIZE, (lim, r[1]))
                        with self.assertRaises(OSError):
                            self.citeste(d, direct)
                    finally:
                        resource.setrlimit(resource.RLIMIT_FSIZE, r); signal.signal(signal.SIGXFSZ, h)
                    self.assertEqual(open(p, "rb").read(), vechi, lim)
                self.citeste(d, direct); self.assertEqual(open(p, "rb").read(), nou); self.assertEqual(self.ploaia(self.citeste(d, self.rasp({13: 0, 14: 0}, {15: .9})))[2], 0)

    def test_o_singura_scriere(self):
        """arhiva și proveniența: un singur fișier, o singură redenumire; nimic altceva pe disc"""
        with tempfile.TemporaryDirectory() as d:
            rep = os.replace; L = []
            with mock.patch.object(os, "replace", lambda a, b: L.append(os.path.basename(b)) or rep(a, b)):
                self.citeste(d, self.rasp({13: 0, 14: 0}, {15: .9}))
            self.assertEqual((L, os.listdir(d)), (["arhiva_orara.json"],) * 2)

    def test_cititorii_arhivei_sar_provenienta(self):
        """aceleași rezultate cu și fără ea, la toate funcțiile care parcurg stațiile din arhivă"""
        import statii_fuziune
        T0_ = datetime(2026, 12, 23, tzinfo=timezone.utc); ore = [(T0_ + timedelta(hours=h)).strftime("%Y-%m-%dT%H") for h in range(48)]
        S = {w: {t: [3.0, 5.0, 4.0, 90.0, .2, 1.0, 6.0, 7.0, 8.0] for t in ore} for w in IDS}; P = copy.deepcopy(S)
        o.prov_pune(P, {w: {t: ("m",) if k % 2 else ("d", .9) for k, t in enumerate(ore)} for w in IDS}, T0_ + timedelta(hours=47)); self.assertEqual(len(P[o.PROV]), 48); P = json.loads(json.dumps(P))
        for f in (lambda s: o.temp_daily(s, T0_.date()), lambda s: o.wind_daily(s, T0_.date()), lambda s: o.wind_daily(s, T0_.date(), closed=False), buletin.last_full, lambda s: [e.ora_oprita(s, t) for t in ore]):
            self.assertEqual(f(S), f(P))
        for g in (len(IDS) // 2, len(IDS) // 2 + 1):                                             # pragul de jumătate din stații nu se mișcă
            A, B = copy.deepcopy(S), copy.deepcopy(P)
            for w in IDS[:g]:
                A[w][ore[9]][4] = B[w][ore[9]][4] = None
            self.assertEqual(e.ora_oprita(A, ore[9]), e.ora_oprita(B, ore[9]))
        for t in ore:
            self.assertIsNone(e.obs_value(P[o.PROV], datetime.strptime(t, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc), "P")); self.assertFalse(buletin.from_buletin(P[o.PROV][t]))
        self.assertEqual(statii_fuziune.score({o.PROV: [0, 1, 1, 0, 0]}, {o.PROV: None}, {})[0][0], [0] * 7)

    def test_succesiuni_intamplatoare(self):
        """1.500 de citiri: ora 15 = ultima măsurătoare directă, iar dacă nu a fost niciuna, diferența din valorile de acum"""
        q = random.Random(5); fel = collections.Counter()
        for _ in range(250):
            P, t1, t3, asteptat = [], {}, None, []
            for _ in range(6):
                p1 = {h: q.choice((0, 0, .1, .2, .5)) for h in (13, 14) if q.random() < .5}; p1.update({15: q.choice((0, .3, .6))} if q.random() < .15 else {})
                p3 = {15: q.choice((0, .3, .5, .9))} if q.random() < .6 else {}; P.append((p1, p3)); t1.update(p1); t3 = p3.get(15, t3) if 15 not in p1 else None
                z = [t1.get(13), t1.get(14)]
                if 15 in t1:
                    x = t1[15]; fel["direct"] += 1
                elif t3 is None or t3 and None in z:
                    x = None; fel["lipsă"] += 1
                elif t3 == 0:
                    x = None if any(z) else 0; fel["zero"] += 1
                else:
                    x = round(t3 - sum(z), 1); x = None if x < 0 else x; fel["dedus"] += 1
                asteptat.append([*z, x])
            self.assertEqual(self.pasi(*P), asteptat, P)
        self.assertGreater(min(fel.values()), 50, fel)


class TestADouaAdresaCeruta(unittest.TestCase):
    """auditul din PR 31, runda 2, punctul A: selecția reală din edr_all; se simulează numai lista și citirea stațiilor"""
    W = "0-20000-0-15310"; Z = "2026-12-24T"; ACUM = datetime(2026, 12, 24, 17, tzinfo=timezone.utc)

    def rasp(self, p1, p3):
        r = TestDeducere3h.rasp(p1, p3); r.setdefault(self.Z + "15", [None] * 9); r[self.Z + "15"][:3] = [2.0, None, 5.0]; return r

    def cere(self, a, b, arhiva=None, prov=None):
        citiri = []

        def citeste(ids, base, limita):
            citiri.append(base); return {w: {t: list(r) for t, r in (a if base == o.EDR else b).items()} for w in ids}, []
        with mock.patch.object(o, "edr_ids", lambda *x: {self.W: (28.0, 45.4)}), mock.patch.object(o, "edr_read", citeste), self.assertLogs("obs", "INFO") as j:
            got, n = o.edr_all((), self.ACUM, {self.W: arhiva or {}}, {self.W: prov or {}})
        cur, pr = dict(arhiva or {}), dict(prov or {}); o.ploaie_uneste(cur, got[self.W], pr); self.assertEqual(n, 1)
        return len(citiri), cur[self.Z + "15"][4], int(re.search(r"precipitații (\d+)%", j.output[-1]).group(1))

    def test_cantitate_pe_3_ore_nerezolvata(self):
        """exemplul auditului: orele 13 și 14 lipsesc peste tot, a doua adresă are 0,6 mm la 15"""
        a = self.rasp({}, {15: .9}); self.assertEqual(self.cere(a, self.rasp({15: .6}, {})), (2, .6, 100))
        self.assertEqual(self.cere(a, self.rasp({13: .1, 14: .1}, {})), (2, .7, 100))                       # a doua adresă aduce orele dinainte
        self.assertEqual(self.cere(a, a), (2, None, 0)); self.assertEqual(self.cere(self.rasp({}, {15: -5.0}), a), (2, None, 0))
        self.assertEqual(self.cere(self.rasp({13: .5, 14: 0}, {15: 0}), self.rasp({15: .2}, {})), (2, .2, 100))    # contradicție
        self.assertEqual(self.cere(self.rasp({13: .1, 14: .1}, {15: -5.0}), a), (2, .7, 100))               # pe 3 ore invalidă la prima, bună la a doua

    def test_fara_cereri_inutile(self):
        b = self.rasp({15: .6}, {}); R = TestDeducere3h.rand; A = lambda **k: {self.Z + h[1:]: R(x) for h, x in k.items()}
        self.assertEqual(self.cere(self.rasp({13: .1, 14: .1}, {15: .9}), b), (1, .7, 100))                 # se deduce din același răspuns
        self.assertEqual(self.cere(self.rasp({}, {15: .9}), b, A(h13=.1, h14=.1)), (1, .7, 100))            # din arhivă
        self.assertEqual(self.cere(self.rasp({14: .1}, {15: .9}), b, A(h13=.1)), (1, .7, 100)); self.assertEqual(self.cere(self.rasp({}, {15: 0}), b), (1, 0, 100))
        self.assertEqual(self.cere(self.rasp({}, {15: .9}), b, A(h15=.4), {self.Z + "15": ("m",)}), (1, .4, 100))      # ora măsurată direct e deja în arhivă
        self.assertEqual(self.cere(self.rasp({}, {15: .9}), b, A(h15=.4), {self.Z + "15": ("d", .4)}), (2, .6, 100))    # o deducere veche care nu mai stă în picioare

    def test_arhiva_nu_se_schimba_la_alegere(self):
        A = {self.Z + "13": TestDeducere3h.rand(.1), self.Z + "14": TestDeducere3h.rand(.1), self.Z + "15": TestDeducere3h.rand(.2)}; P = {self.Z + "15": ("d", .4)}; a0, p0 = json.dumps(A), dict(P)
        o.edr_ultima(self.rasp({13: .3}, {15: .9}), A, P); self.assertEqual((json.dumps(A), P), (a0, p0))


def ceas_obs():
    """update_store păstrează numai ultimele zile: ora fixată lângă datele testului"""
    class C(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 24, 18, tzinfo=timezone.utc)
    return mock.patch.object(o, "datetime", C)


class TestArhivaInvalidare(unittest.TestCase):
    """lipsa unei observații și invalidarea ei sunt lucruri diferite"""
    R = staticmethod(lambda p, t=5.0: [2.0, None, t, 90.0, p, 1.0, None, None, None])

    def test_merge_row(self):
        for vechi, nou, x in ((0.0, None, 0.0), (0.0, o.INVALID, None), (.4, o.INVALID, .4), (.4, None, .4), (None, o.INVALID, None), (0.0, .3, .3), (.4, 0.0, 0.0)):
            self.assertEqual(o.curat(o.merge_row(self.R(vechi), self.R(nou)))[4], x, (vechi, nou))
        self.assertEqual(o.curat(o.merge_row(self.R(0.0, 7.0), self.R(o.INVALID, None))), self.R(None, 7.0))        # restul rândului rămâne
        self.assertEqual(o.curat(o.merge_row(None, self.R(o.INVALID))), self.R(None)); self.assertEqual(o.curat(o.merge_row(self.R(None) + ["buletin"], self.R(o.INVALID))), self.R(None))
        self.assertEqual(o.merge_row(o.merge_row(self.R(0.0), self.R(o.INVALID)), self.R(.2))[4], .2)               # o valoare bună venită apoi se ia

    def test_drumul_intreg(self):
        """arhiva are 0 pus de regula veche; recitirea găsește neconcordanța; ora devine lipsă și în fișier, iar celelalte rămân"""
        w = "0-20000-0-15310"; now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); t3 = now - timedelta(hours=now.hour % 3 + 3); k = [(t3 - timedelta(hours=i)).strftime("%Y-%m-%dT%H") for i in (2, 1, 0, 3)]
        v = lambda per, d: {"domain": {"axes": {"t": {"values": [h + ":00:00Z" for h in d]}}}, "ranges": {per: {"values": list(d.values())}}}
        rows = o.edr_parse({"coverages": [v("precipitation_amount:1.4:sum:PT1H", {k[0]: .5, k[1]: .8}), v("precipitation_amount:1.4:sum:PT3H", {k[2]: 1.0}), v("air_temperature:2.0:point:PT0S", {k[2]: 3.0})]})
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, "arhiva_orara.json"); json.dump({w: {k[2]: self.R(0.0), k[3]: self.R(0.0)}}, open(c, "w"))
            with mock.patch.object(o, "STORE", c), mock.patch.object(o, "edr_all", lambda *a: ({w: rows}, 1)), mock.patch.object(o, "reparare", dict), mock.patch.object(o, "HERE", d), mock.patch.object(buletin, "complete", lambda *a, **b: 0), mock.patch.object(wis2, "completeaza", lambda *a: 0):
                o.update_store()
            A = json.load(open(c))[w]; self.assertNotIn(o.INVALID, open(c).read())
        self.assertEqual((A[k[2]][4], A[k[2]][2], A[k[3]][4], A[k[0]][4], A[k[1]][4]), (None, 3.0, 0.0, .5, .8))

    def test_a_doua_adresa_nu_ascunde_invalidarea(self):
        self.assertEqual(o.edr_ultima({"2026-12-24T06": self.R(o.INVALID), "2026-12-24T05": self.R(.1)})["precipitații"], "2026-12-24T05")
        self.assertEqual(o.merge_row(self.R(None), self.R(o.INVALID))[4], o.INVALID)                               # se transmite până la arhivă


class TestPrimaOra(unittest.TestCase):
    def test_prima_ora_a_opririi_se_pastreaza(self):
        """EUMETNET se oprește după 02 UTC. Completarea publicată pornește ca până acum, de la 04; temperatura orei 03 se pune deoparte"""
        ST = [["s%d" % i, "S%d" % i, 25.0 + i / 100, 45.0] for i in range(120)]; S = {s[0]: {"2026-12-24T02": list(FULL)} for s in ST}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(buletin, "parse", lambda D, st: (D, {s[0]: [1.0, None, 7.0 + D.hour, 0, None, 1.0, None, None, None, "buletin"] for s in st}, [])):
            c = os.path.join(d, "x", "buletin_ore.json"); n = []
            for h in (2, 3, 4):
                t = datetime(2026, 12, 24, h, tzinfo=timezone.utc); n.append(buletin.complete(S, ST, t + timedelta(minutes=50), lambda: t, arhiva=c))
            B = json.load(open(c)); self.assertEqual(sorted(B), ["2026-12-24T%02d" % h for h in (2, 3, 4)]); self.assertEqual(B["2026-12-24T03"]["s5"], 10.0)
            self.assertEqual(n, [0, 0, 120]); self.assertNotIn("2026-12-24T03", S["s0"])                          # ce se publică nu s-a schimbat
            def cade(): raise OSError("oprit")
            with self.assertRaises(OSError):
                buletin.complete(S, ST, datetime(2026, 12, 24, 5, 50, tzinfo=timezone.utc), cade, arhiva=c)
            self.assertEqual(json.load(open(c)), B)


class TestPrimaOraEvaluare(Baza):
    def test_ora_03_din_fisierul_separat(self):
        e.save_json(os.path.join(self.d, "buletin_ore.json"), {H: {i: 10.0 for i in IDS}}); self.prognoza(); self.txt = ""; self.la(31, GOL); self.assertEqual(self.rec(), {("buletin", "T"): 3})


if __name__ == "__main__":
    unittest.main()
