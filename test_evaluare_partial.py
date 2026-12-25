"""evaluare.py: fiecare pereche (rulare, termen, variabilă, stație) se numără o singură dată, când îi sosește măsurătoarea."""
import copy
import gzip
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

import evaluare as e

IDS = ["a", "b", "c"]
H0 = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
FULL = [2.0, 5.0, 10.0, 90.0, 0.4, 8.0, None, None, None]        # W, G, T, direcția, P, Td …


def rand(**k):
    r = list(FULL)
    for n, v in k.items():
        r[{"w": 0, "g": 1, "t": 2, "p": 4}[n]] = v
    return r


class Baza(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name
        for x in (mock.patch.object(e, "ED", self.d), mock.patch.object(e, "copie_lim", return_value=0),
                  mock.patch("ogimet.descarca", side_effect=OSError("fără rețea în teste")),
                  mock.patch.object(e, "stations", return_value=(IDS, np.array([28.0, 28.1, 23.0]), np.array([45.4, 45.3, 46.0]), IDS))):
            x.start(); self.addCleanup(x.stop)
        self.t = H0 - timedelta(hours=5); self.k = e.hkey(self.t); self.days, self.hours = {}, {}

    def prognoza(self, src="modele", name="ICON", issue="1", t=None, lead=3, **v):
        V = {x: np.full((1, 3), 1.0) for x in e.VARS}; V.update({x: np.array([y], float) for x, y in v.items()})
        e.save_pending(src, name, issue, IDS, [e.ep_h(t or self.t)], [lead], V, [1])

    def ruleaza(self, store):
        return e.verify(store, self.days, self.hours)

    def n(self, var, name="ICON", lab="1–6 h", src="modele"):
        return self.days.get(self.t.strftime("%Y-%m-%d"), {}).get("%s|%s|%s|%s" % (src, name, var, lab), [0])[0]

    def fisiere(self):
        return sorted(x for x in os.listdir(self.d) if x.startswith("p_"))


class TestPartial(Baza):
    def test_ploaia_vine_mai_tarziu(self):
        self.prognoza()
        S = {i: {self.k: rand(p=None)} for i in IDS}
        self.assertEqual(self.ruleaza(S), 9); self.assertEqual((self.n("T"), self.n("P")), (3, 0)); self.assertEqual(len(self.fisiere()), 1)
        self.assertEqual(self.ruleaza(S), 0)                                   # nimic nou: nimic numărat
        S = {i: {self.k: rand()} for i in IDS}
        self.assertEqual(self.ruleaza(S), 3); self.assertEqual((self.n("T"), self.n("P")), (3, 3))
        self.assertEqual(self.fisiere(), [])                                   # tot ce era de verificat s-a verificat

    def test_statie_intarziata(self):
        self.prognoza()
        S = {"a": {self.k: rand()}}
        self.assertEqual(self.ruleaza(S), 4)
        S["b"] = {self.k: rand()}
        self.assertEqual(self.ruleaza(S), 4); self.assertEqual(self.ruleaza(S), 0); self.assertEqual(self.n("T"), 2)

    def test_variabile_independente(self):
        self.prognoza(G=[np.nan] * 3)                                          # model fără rafală
        S = {"a": {self.k: rand(t=None)}, "b": {self.k: rand(p=None)}, "c": {self.k: rand(w=None)}}
        self.ruleaza(S); self.assertEqual([self.n(v) for v in e.VARS], [2, 2, 0, 2])
        self.ruleaza({i: {self.k: rand()} for i in IDS}); self.assertEqual([self.n(v) for v in e.VARS], [3, 3, 0, 3])
        self.assertEqual(self.fisiere(), [])

    def test_rulari_si_termene_independente(self):
        self.prognoza(issue="1"); self.prognoza(issue="2", lead=9); self.prognoza(name="ALADIN")
        self.ruleaza({i: {self.k: rand(p=None)} for i in IDS}); self.ruleaza({i: {self.k: rand()} for i in IDS})
        self.assertEqual([self.n("P"), self.n("P", lab="7–12 h"), self.n("P", "ALADIN")], [3, 3, 3])

    def test_buletinul_nu_se_numara_si_nu_inchide(self):
        self.prognoza()
        S = {i: {self.k: rand(p=None, g=None) + ["buletin"]} for i in IDS}
        self.assertEqual(self.ruleaza(S), 0); self.assertEqual(len(self.fisiere()), 1)
        self.assertEqual(self.ruleaza({i: {self.k: rand()} for i in IDS}), 12)

    def test_zero_e_masuratoare(self):
        self.prognoza(P=[1.0, 0.0, 0.0])
        self.ruleaza({i: {self.k: rand(p=0.0)} for i in IDS})
        a = self.days[self.t.strftime("%Y-%m-%d")]["modele|ICON|P|1–6 h"]
        self.assertEqual(a[4:8], [0, 1, 0, 2])

    def test_renuntare_dupa_30_h(self):
        self.t = H0 - timedelta(hours=e.GIVE_UP_H + 2); self.k = e.hkey(self.t); self.prognoza()
        self.assertEqual(self.ruleaza({"a": {self.k: rand(p=None)}}), 3)       # ce există se numără, restul se renunță
        self.assertEqual(self.fisiere(), []); self.assertEqual(self.n("P"), 0)

    def test_nu_prea_devreme(self):
        self.t = H0 + timedelta(hours=1); self.k = e.hkey(self.t); self.prognoza()
        self.assertEqual(self.ruleaza({i: {self.k: rand()} for i in IDS}), 0)

    def test_grupele_radar(self):
        self.prognoza("radar", "radar", lead=180, P=[1.0, 0.0, 0.0])
        self.ruleaza({i: {self.k: rand(p=None)} for i in IDS}); self.ruleaza({i: {self.k: rand(p=1.0)} for i in IDS})
        z = self.days[self.t.strftime("%Y-%m-%d")]
        for lb in ("2–6 h", "2–4 h"):
            self.assertEqual(z["radar|radar|P|" + lb][4:8], [1, 0, 2, 0]); self.assertEqual(z["radar|galati|P|" + lb][4:8], [1, 0, 1, 0])

    def test_ordinea_sosirii_nu_conteaza(self):
        rng = np.random.default_rng(7); tot = {i: {self.k: rand(t=float(rng.normal()), p=float(rng.choice([0, 0.2, 3])))} for i in IDS}
        P = {v: rng.uniform(0, 3, 3) for v in e.VARS}
        self.prognoza(**P); self.ruleaza(tot); dintr_o_data = copy.deepcopy(self.days)
        for nr in range(20):
            self.days, self.hours = {}, {}; self.prognoza(issue="r%d" % nr, **P)
            S = {i: {self.k: [None] * 9} for i in IDS}
            for j in rng.permutation(12):                                      # câte o valoare, fiecare rulată de două ori
                i, c = IDS[j // 4], (0, 1, 2, 4)[j % 4]; S[i][self.k][c] = tot[i][self.k][c]
                self.ruleaza(S); self.assertEqual(self.ruleaza(S), 0)
            for kk, a in dintr_o_data[self.t.strftime("%Y-%m-%d")].items():
                np.testing.assert_allclose(self.days[self.t.strftime("%Y-%m-%d")][kk], a, atol=1e-9)


class TestStare(Baza):
    def vechi(self, done):
        nan = np.ones((2, 3))
        np.savez_compressed(os.path.join(self.d, "p_modele_ICON_1.npz"), ids=np.array(IDS), vt=np.array([e.ep_h(self.t)] * 2),
                            lead=np.array([3, 9]), pdur=np.ones(2), done=np.array(done), T=nan, W=nan, G=nan, P=nan)

    def test_fisier_din_versiunea_veche(self):
        self.vechi([True, False])                                              # primul termen a fost numărat de codul vechi
        self.ruleaza({i: {self.k: rand(p=None)} for i in IDS}); self.ruleaza({i: {self.k: rand()} for i in IDS})
        self.assertEqual([self.n("T"), self.n("P"), self.n("T", lab="7–12 h"), self.n("P", lab="7–12 h")], [0, 0, 3, 3])

    def test_oprire_pe_parcurs(self):
        self.prognoza(issue="1"); self.prognoza(issue="2")
        S = {i: {self.k: rand(p=None)} for i in IDS}; real, k = e.add, [0]

        def cade(*a):
            k[0] += 1
            if k[0] == 9:
                raise KeyboardInterrupt
            return real(*a)
        with mock.patch.object(e, "add", cade), self.assertRaises(KeyboardInterrupt):
            self.ruleaza(S)
        self.days, self.hours = {}, {}                                         # sumele parțiale nu au ajuns pe disc
        self.assertEqual(self.ruleaza(S), 18)

    def disc(self):
        return e.load_json(os.path.join(self.d, "zile.json"), {})

    def reporneste(self):
        """ca un proces nou: nu rămâne nimic în memorie, totul se citește de pe disc (ordinea din main)"""
        e.aplica_tranzactia(); self.days, self.hours = self.disc(), e.load_json(os.path.join(self.d, "ore.json"), {})

    def test_oprire_la_orice_pas_al_salvarii(self):
        """oprire simulată înainte de fiecare operație pe disc; după repornire (ca în main) sumele sunt exact cele corecte"""
        S = {i: {self.k: rand(p=None)} for i in IDS}; plin = {i: {self.k: rand()} for i in IDS}; opriri = 0
        reale = {(m, f): getattr(m, f) for m, f in ((os, "replace"), (os, "remove"), (os, "makedirs"), (e.shutil, "rmtree"), (np, "savez_compressed"))}
        for pas in range(1, 60):
            for x in os.listdir(self.d):                                       # stare curată
                q = os.path.join(self.d, x); e.shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
            self.days, self.hours = {}, {}; self.prognoza(issue="1"); self.prognoza(issue="2"); self.prognoza(issue="3", P=[np.nan] * 3)
            k = [0]

            def cu_oprire(f):
                def g(*a, **b):
                    k[0] += 1
                    if k[0] == pas:
                        raise KeyboardInterrupt
                    return f(*a, **b)
                return g
            ps = [mock.patch.object(m, f, cu_oprire(r)) for (m, f), r in reale.items()]
            for x in ps:
                x.start()
            try:
                self.ruleaza(S); oprit = False
            except KeyboardInterrupt:
                oprit = True
            finally:
                for x in ps:
                    x.stop()
            opriri += oprit
            for St in (S, plin, plin):                                         # trei reporniri: stare de pe disc
                self.reporneste(); self.ruleaza(St)
            for issue in "123":                                                # toate rulările reintroduse după încheiere
                self.prognoza(issue=issue); self.reporneste(); self.ruleaza(plin)
            self.days = self.disc()
            self.assertEqual([self.n(v) for v in e.VARS], [9, 9, 9, 9], "oprire la pasul %d" % pas); self.assertEqual(self.fisiere(), [])
            self.assertFalse(os.path.exists(os.path.join(self.d, "_tranzactie")) or os.path.exists(os.path.join(self.d, "tranzactie.json")))
            if not oprit:
                break
        self.assertGreater(opriri, 10); self.assertFalse(oprit)

    def test_rulare_retinuta_din_nou(self):
        self.prognoza(); S = {i: {self.k: rand(p=None)} for i in IDS}; self.ruleaza(S)
        self.prognoza()                                                        # reținerea nu și-a notat progresul și se repetă
        self.assertEqual(self.ruleaza(S), 0); self.assertEqual(self.ruleaza({i: {self.k: rand()} for i in IDS}), 3)
        self.assertEqual([self.n(v) for v in e.VARS], [3, 3, 3, 3])

    def test_rest_de_scriere(self):
        self.prognoza(); p = os.path.join(self.d, self.fisiere()[0])
        with open(p, "rb") as f, open(p + ".tmp.npz", "wb") as g:
            g.write(f.read())
        self.ruleaza({i: {self.k: rand()} for i in IDS}); self.assertEqual(self.n("T"), 3); self.assertEqual(self.fisiere(), [])

    def test_fisier_stricat(self):
        with open(os.path.join(self.d, "p_modele_ICON_9.npz"), "wb") as f:
            f.write(b"x")
        self.prognoza(); self.assertEqual(self.ruleaza({i: {self.k: rand()} for i in IDS}), 12)


class TestReintroducere(TestStare):
    """auditul versiunii 2 (ChatGPT, 24.12.2026): aceeași rulare reținută din nou, în orice formă, se numără o singură dată"""
    test_oprire_la_orice_pas_al_salvarii = test_fisier_din_versiunea_veche = test_oprire_pe_parcurs = None
    test_rest_de_scriere = test_fisier_stricat = test_rulare_retinuta_din_nou = None

    def salveaza(self, ore, ids=IDS, issue="2026122400_001", name="ICON", src="modele", val=1.0, fara=(), t0=20):
        """ore: decalaje față de ora plină de acum; termenul = t0 + decalajul"""
        V = {v: np.full((len(ore), len(ids)), np.nan if v in fara else val) for v in e.VARS}
        e.save_pending(src, name, issue, ids, [e.ep_h(H0) + x for x in ore], [t0 + x for x in ore], V, [1] * len(ore))

    def obs(self, ore, ids=IDS, **k):
        return {i: {e.hkey(H0 + timedelta(hours=x)): rand(**k) for x in ore} for i in ids}

    def ver(self, S):
        self.reporneste(); return self.ruleaza(S)

    def total(self):
        return sum(a[0] for z in self.disc().values() for a in z.values())

    def test_1_ordinea_statiilor(self):
        self.salveaza([-4, -3]); self.assertEqual(self.ver(self.obs([-4])), 12)
        self.salveaza([-4, -3], ["c", "a", "b"]); self.assertEqual(self.ver(self.obs([-4])), 0)
        self.assertEqual(self.ver(self.obs([-4, -3])), 12)
        self.salveaza([-4, -3], ["b", "c", "a"]); self.assertEqual(self.ver(self.obs([-4, -3])), 0); self.assertEqual(self.total(), 24)

    def test_1_valorile_raman_la_statia_lor(self):
        V = {v: np.array([[1.0, 2.0, 3.0]]) for v in e.VARS}; t = [e.ep_h(H0) - 4]
        e.save_pending("modele", "ICON", "1", IDS, t, [16], V, [1]); e.save_pending("modele", "ICON", "1", ["c", "x", "a"], t, [16], {v: np.array([[3.0, 9.0, 1.0]]) for v in e.VARS}, [1])
        with np.load(os.path.join(self.d, self.fisiere()[0])) as d:
            self.assertEqual(dict(zip(d["ids"].tolist(), d["P"][0].tolist())), {"a": 1.0, "b": 2.0, "c": 3.0, "x": 9.0})

    def test_2_dupa_stergerea_fisierului(self):
        self.salveaza([-4, -3]); self.assertEqual(self.ver(self.obs([-4, -3])), 24); self.assertEqual(self.fisiere(), [])
        for ids in (IDS, ["c", "b", "a"], ["b"]):
            self.salveaza([-4, -3], ids); self.assertEqual(self.ver(self.obs([-4, -3])), 0); self.assertEqual(self.fisiere(), [])
        self.salveaza([-3, -4, 5], IDS + ["nou"])                              # doar stația nouă și termenul nou mai au ce număra
        self.assertEqual(self.ver(self.obs([-4, -3], IDS + ["nou"])), 8); self.assertEqual(len(self.fisiere()), 1); self.assertEqual(self.total(), 32)

    def test_3_termene_mai_putine(self):
        self.salveaza([-5, -4, -3]); self.ver(self.obs([-5])); self.salveaza([-5]); self.assertEqual(self.ver(self.obs([-5, -4, -3])), 24)
        self.salveaza([-4]); self.salveaza([-6]); self.assertEqual(self.ver(self.obs(range(-6, 0))), 12); self.assertEqual(self.total(), 48)

    def test_4_alt_nume_de_fisier(self):
        self.salveaza([-5, -4]); self.salveaza([-4, -3], ["b", "a", "c"], issue="2026122400_016"); self.assertEqual(len(self.fisiere()), 2)
        self.assertEqual(self.ver(self.obs([-5, -4], p=None)), 18); self.assertEqual(len(self.fisiere()), 1)      # unite
        self.assertEqual(self.ver(self.obs([-5, -4, -3])), 18); self.salveaza([-3], issue="2026122400_017"); self.assertEqual(self.ver(self.obs([-3])), 0)

    def test_rulari_diferite_raman_diferite(self):
        for iss, name in (("2026122400_001", "ICON"), ("2026122412_001", "ICON"), ("2026122400_001", "ALADIN")):
            self.salveaza([-4], issue=iss, name=name); self.assertEqual(self.ver(self.obs([-4])), 12)
        self.assertEqual([e.rulare(x) for x in ("p_modele_ALARO IMGW GRIB_2026122312_003.npz", "p_radar_radar_202612241300.npz", "p_modele_GFS_494832_012.npz")],
                         ["modele_ALARO IMGW GRIB_2026122312", "radar_radar_202612241300", "modele_GFS_494832"])

    def test_variabila_venita_mai_tarziu(self):
        self.salveaza([-4], fara="P"); self.assertEqual(self.ver(self.obs([-4])), 9); self.assertEqual(self.fisiere(), [])
        self.salveaza([-4]); self.assertEqual(self.ver(self.obs([-4])), 3)     # doar ploaia, care nu avea prognoză
        self.salveaza([-4]); self.assertEqual(self.ver(self.obs([-4])), 0)

    def test_evidenta_se_curata_dupa_ce_nu_mai_are_ce_dubla(self):
        self.salveaza([-24 * 13]); self.salveaza([-24 * 15], issue="2026120100_001"); self.ver({})
        E = e.evid_citeste(); self.assertEqual(list(E["rulari"]), ["modele_ICON_2026122400"]); self.assertEqual(len(E["statii"]), 1)

    def test_evidenta_stricata(self):
        self.salveaza([-4]); self.ver(self.obs([-4]))
        for txt in ("{", "[]", '{"rulari":{"x":{"9":[[1,2,3]]}},"statii":{}}'):
            for nm in e.EVID:                                                  # și fișierul, și copia
                with open(os.path.join(self.d, nm), "w") as f:
                    f.write(txt)
            self.salveaza([-4, 1])
            with self.assertLogs("evaluare", "ERROR"):
                self.assertEqual(self.ver(self.obs([-4])), 0)
        self.assertEqual(len(self.fisiere()), 1)                               # termenul viitor rămâne în așteptare

    def test_operatii_la_intamplare(self):
        """900 de operații la întâmplare, cu repornire la fiecare verificare: stații și termene amestecate, dublate, lipsă, valori
           diferite la fiecare reținere. Comparat pereche cu pereche cu un model independent: ce se numără și cu ce valoare"""
        rng = np.random.default_rng(11); ST = list("abcdefg"); ORE = list(range(-9, -2)); COL = {"W": 0, "G": 1, "T": 2, "P": 4}
        prima, sosite, numarat = {}, {}, {}
        for pas in range(900):
            if rng.random() < .5:
                run, ids, ore = "20261224%02d" % rng.choice([0, 6, 12]), rng.choice(ST, rng.integers(1, 9)).tolist(), rng.choice(ORE, rng.integers(1, 6)).tolist()
                V = {v: np.where(rng.random((len(ore), len(ids))) < .6, rng.integers(0, 50, (len(ore), len(ids))) / 4, np.nan) for v in e.VARS}
                e.save_pending("modele", "ICON", "%s_%03d" % (run, 20 + min(ore)), ids, [e.ep_h(H0) + x for x in ore], [20 + x for x in ore], V, [1] * len(ore))
                for v in e.VARS:
                    for a_, x in enumerate(ore):
                        for b_, i in enumerate(ids):
                            if np.isfinite(V[v][a_, b_]):
                                prima.setdefault((run, x, v, i), V[v][a_, b_])
            else:
                for _ in range(rng.integers(0, 12)):
                    r = sosite.setdefault(str(rng.choice(ST)), {}).setdefault(e.hkey(H0 + timedelta(hours=int(rng.choice(ORE)))), [None] * 9)
                    r[int(rng.choice([0, 1, 2, 4]))] = 1.0
                n0 = len(numarat); n = self.ver(sosite)
                for q, x in prima.items():
                    o = (sosite.get(q[3], {}).get(e.hkey(H0 + timedelta(hours=q[1]))) or [None] * 9)[COL[q[2]]]
                    if o is not None:
                        numarat.setdefault(q, x - (3.6 if q[2] in "WG" else 1.0))
                self.assertEqual(n, len(numarat) - n0, "pasul %d" % pas)
                D = self.disc()
                for v in e.VARS:
                    A = [a_ for z in D.values() for k, a_ in z.items() if k.split("|")[2] == v]; M = [x for q, x in numarat.items() if q[2] == v]
                    np.testing.assert_allclose([sum(a_[j] for a_ in A) for j in range(4)], [len(M), sum(M), sum(x * x for x in M), sum(abs(x) for x in M)], atol=1e-3)
        self.assertGreater(len(numarat), 400)

    # --- auditul versiunii 3 ---
    def abatere(self):
        return self.disc()[(H0 - timedelta(hours=4)).strftime("%Y-%m-%d")]["modele|ICON|T|13–24 h"][:2]

    def test_prima_valoare_in_timp_nu_dupa_nume(self):
        for a, b in (("_016", "_001"), ("_001", "_016")):
            for x in os.listdir(self.d):
                os.remove(os.path.join(self.d, x))
            self.salveaza([-4], issue="2026122400" + a, val=11.0); self.salveaza([-4], issue="2026122400" + b, val=15.0)
            self.ver(self.obs([-4])); self.assertEqual(self.abatere(), [3, 3.0], a)       # 11 − 10, nu 15 − 10

    def test_prima_valoare_pe_pereche(self):
        """x reținut întâi fără ora −4, apoi y o aduce, apoi x o aduce și el: la −4 rămâne valoarea din y"""
        self.salveaza([-3], issue="2026122400_001", val=11.0); self.salveaza([-4], issue="2026122400_016", val=12.0)
        self.salveaza([-4, -3], issue="2026122400_001", val=19.0); self.ver(self.obs([-4])); self.assertEqual(self.abatere(), [3, 6.0])

    def test_prima_valoare_fisiere_vechi(self):       # scrise de codul publicat, fără momentul reținerii: decide data fișierului
        for iss, val, varsta in (("001", 15.0, 100), ("016", 11.0, 9000)):
            p = os.path.join(self.d, "p_modele_ICON_2026122400_%s.npz" % iss); X = {v: np.full((1, 3), val) for v in e.VARS}
            np.savez_compressed(p, ids=np.array(IDS), vt=np.array([e.ep_h(H0) - 4]), lead=np.array([16]), pdur=np.ones(1), done=np.zeros(1, bool), **X)
            os.utime(p, (H0.timestamp() - varsta,) * 2)
        self.ver(self.obs([-4])); self.assertEqual(self.abatere(), [3, 3.0])

    def test_evidenta_exacta_pe_statie_si_variabila(self):
        t, L = [e.ep_h(H0) - 4], [16]; V = {v: np.ones((1, 3)) for v in e.VARS}; V["P"] = np.array([[1.0, np.nan, 1.0]]); V["G"] = np.array([[np.nan, np.nan, 1.0]])
        e.save_pending("modele", "ICON", "2026122400_016", IDS, t, L, V, [1]); self.assertEqual(self.ver(self.obs([-4])), 9); self.assertEqual(self.fisiere(), [])
        for asteptat in (3, 0, 0):                                             # doar P la b și G la a, b nu fuseseră numărate
            self.salveaza([-4], ["c", "b", "a"]); self.assertEqual(self.ver(self.obs([-4])), asteptat); self.assertEqual(self.fisiere(), [])
        self.assertEqual(self.total(), 12); self.assertEqual(len(e.evid_citeste()["rulari"]), 1)

    def test_renuntarea_nu_inchide_ce_nu_a_avut_prognoza(self):
        x = -e.GIVE_UP_H - 5; self.salveaza([x], fara="P", t0=60); self.assertEqual(self.ver(self.obs([x], g=None)), 6); self.assertEqual(self.fisiere(), [])
        self.salveaza([x], t0=60); self.assertEqual(self.ver(self.obs([x])), 3)       # ploaia da; rafala, la care s-a renunțat, nu

    def test_dubluri_in_aceeasi_retinere(self):
        self.salveaza([-4, -4, -3, -4], ["a", "b", "a", "a"]); S = self.obs([-4, -3])
        self.assertEqual(self.ver(S), 16); self.salveaza([-4, -4], ["b", "b"]); self.assertEqual(self.ver(S), 0)

    def test_dubluri_in_fisier_vechi(self):           # și fișierele deja scrise se curăță înainte de evaluare
        X = {v: np.array([[11.0, 12.0, 99.0]] * 2) for v in e.VARS}
        np.savez_compressed(os.path.join(self.d, "p_modele_ICON_2026122400_016.npz"), ids=np.array(["a", "b", "a"]), vt=np.array([e.ep_h(H0) - 4] * 2), lead=np.array([16, 16]),
                            pdur=np.ones(2), done=np.zeros(2, bool), **X)
        self.assertEqual(self.ver(self.obs([-4])), 8); self.assertEqual(self.abatere(), [2, 3.0])


class TestPierdereaEvidentei(TestReintroducere):
    """auditul versiunii 4: evidența dispare, iar zile.json rămâne bun"""
    TOATE = e.EVID + (e.EVID_SEMN,)
    for _n in [x for x in dir(TestReintroducere) if x.startswith("test_")]:
        locals()[_n] = None
    del _n

    def sterge(self, *nume):
        for nm in nume:
            os.remove(os.path.join(self.d, nm))

    def pregatit(self):
        """o rulare încheiată (în evidență) și una în așteptare, cu ora −3 trecută și ora +2 viitoare"""
        self.salveaza([-4]); self.salveaza([-3, 2], issue="2026122406_001"); self.assertEqual(self.ver(self.obs([-4])), 12)

    def test_un_singur_fisier_lipsa_se_reface_din_copie(self):
        """1 → 1 → 1: fără dubluri și fără pierderi, oricare dintre cele trei fișiere ar lipsi"""
        for nm in self.TOATE:
            for x in os.listdir(self.d):
                os.remove(os.path.join(self.d, x))
            self.pregatit(); self.sterge(nm); self.salveaza([-4])
            self.assertEqual(self.ver(self.obs([-4])), 0, nm); self.assertEqual(self.ver(self.obs([-4, -3])), 12, nm)
            self.assertFalse(os.path.exists(os.path.join(self.d, "refacut.json"))); self.assertEqual(sorted(x for x in os.listdir(self.d) if x.startswith("evid")), sorted(self.TOATE))

    def test_evidenta_si_copia_lipsa(self):
        self.pregatit(); self.sterge(*e.EVID); self.salveaza([-4])
        with self.assertLogs("evaluare", "ERROR"):
            self.assertEqual(self.ver(self.obs([-4, -3])), 0)
        for _ in range(3):                                                     # rămâne închis și la reintroducerile următoare
            self.salveaza([-4, -3]); self.assertEqual(self.ver(self.obs([-4, -3])), 0)
        self.assertEqual(self.total(), 12); self.assertIn("p_modele_ICON_2026122406_001.npz", self.fisiere())      # ora +2 se va verifica

    def test_evidenta_veche_sau_goala_dar_valida(self):
        self.salveaza([-5]); self.ver(self.obs([-5])); vechi = {}
        for nm in e.EVID:
            with open(os.path.join(self.d, nm), "rb") as f:
                vechi[nm] = f.read()
        self.salveaza([-4], issue="2026122406_001"); self.assertEqual(self.ver(self.obs([-4])), 12)
        for pune in (vechi, {nm: b'{"rulari":{},"statii":{}}' for nm in e.EVID}):
            for nm, b in pune.items():
                with open(os.path.join(self.d, nm), "wb") as f:
                    f.write(b)
            self.salveaza([-4], issue="2026122406_001")
            with self.assertLogs("evaluare", "ERROR") as w:
                self.assertEqual(self.ver(self.obs([-4])), 0)
            self.assertIn("nu e versiunea salvată ultima", "".join(w.output))

    def test_semn_stricat(self):
        self.pregatit()
        for txt in ("", "[]", "{"):
            with open(os.path.join(self.d, e.EVID_SEMN), "w") as f:
                f.write(txt)
            self.salveaza([-4]); self.assertEqual(self.ver(self.obs([-4])), 0)
            with open(os.path.join(self.d, e.EVID_SEMN), "w") as f:
                f.write(txt)
            self.sterge(*e.EVID); self.salveaza([-4]); self.assertEqual(self.ver(self.obs([-4])), 0)

    def test_tot_ce_tine_de_evidenta_lipseste(self):
        self.pregatit(); self.sterge(*self.TOATE)
        with self.assertLogs("evaluare", "ERROR"):
            e.evid_porneste()
        self.salveaza([-4]); self.assertEqual(self.ver(self.obs([-4])), 0); self.assertEqual(self.total(), 12)

    def test_prima_pornire_nu_pierde_nimic(self):
        """starea lăsată de codul publicat: fișiere fără „cand”, fără evidență; comparațiile întârziate trebuie numărate"""
        X = {v: np.ones((2, 3)) for v in e.VARS}
        np.savez_compressed(os.path.join(self.d, "p_modele_ICON_2026122400_015.npz"), ids=np.array(IDS), vt=np.array([e.ep_h(H0) - 5, e.ep_h(H0) - 4]),
                            lead=np.array([15, 16]), pdur=np.ones(2), done=np.array([True, False]), **X)
        for _ in range(2):                                                     # și dacă programul se oprește între pornire și evaluare
            e.evid_porneste(); self.salveaza([5], issue="2026122412_001")
        self.assertFalse(os.path.exists(os.path.join(self.d, "refacut.json"))); self.assertEqual(self.ver(self.obs([-5, -4])), 12)


class TestCaptura(Baza):
    """situațiile în care fluxurile reale de captură rețin din nou o rulare"""
    slon, slat = np.array([25.0, 26.0, 27.0]), np.array([48.0, 48.2, 48.4])

    def ver(self, ore):
        e.aplica_tranzactia(); D = e.load_json(os.path.join(self.d, "zile.json"), {}); S = {i: {e.hkey(H0 + timedelta(hours=x)): rand() for x in ore} for i in IDS}
        return e.verify(S, D, {})

    def test_imgw_grib_ramas_vechi(self):
        """seria GRIB rămasă la o rulare de acum 5 zile: marcajul „reținut” expiră la 4 zile, deci se reține la fiecare oră"""
        rt = (H0 - timedelta(days=5)).replace(hour=0); run = rt.strftime("%Y%m%d_%H"); F = [["temperature_2m", "C", 1, 0.0, 20.0]]

        def http(url, **k):
            if "index.json" in url:
                return json.dumps({"run": run, "hours": [0, 1, 2]}).encode() if "/AROME/" in url else b""
            h = int(url.split("/")[-1].split(".")[0])
            return gzip.compress(json.dumps({"run": run, "hour": h, "grid": [24.0, 47.0, 28.0, 49.0, 2, 2], "fields": F}).encode() + b"\n" + np.full(4, 32767, "<u2").tobytes())
        ore = [int((rt - H0).total_seconds() // 3600) + h for h in (1, 2)]; n = []
        with mock.patch.object(e, "http", http), mock.patch.object(e, "IMGW_GRID", ()):
            for _ in range(3):
                e.capture_imgw(IDS, self.slon, self.slat, 9e18); n.append(len(self.fisiere())); n.append(self.ver(ore))
        self.assertEqual(n, [1, 6, 1, 0, 1, 0])                                # reținută de trei ori, numărată o dată

    def test_imgw_grila_eroare_la_al_doilea_model(self):
        """antet stricat la al doilea model: primul e deja reținut, dar marcajele nu s-au salvat"""
        run = (H0 - timedelta(hours=8)).strftime("%Y%m%d%H"); acum = [H0 - timedelta(hours=5, minutes=30)]

        class DT(datetime):
            @classmethod
            def now(cls, tz=None):
                return acum[0]

        def http(url, **k):
            if "alaro4k0" not in url:
                return gzip.compress(b"fara antet")
            hd = {"grid": [47.0, 24.0, 1.0, 1.0, 3, 5], "hours": [{"valid": (H0 + timedelta(hours=x)).strftime("%Y%m%d%H"), "run": run} for x in range(-7, -2)]}
            return gzip.compress(json.dumps(hd).encode() + b"\n" + np.zeros(75, np.uint8).tobytes())
        with mock.patch.object(e, "http", http), mock.patch.object(e, "IMGW_GRIB", ()):
            for _ in range(2):
                with mock.patch.object(e, "datetime", DT), self.assertRaises(ValueError):
                    e.capture_imgw(IDS, self.slon, self.slat, 9e18)
                acum[0] += timedelta(hours=1)
        self.assertEqual(len(self.fisiere()), 2)                               # aceeași rulare, două nume: primul termen diferă
        self.assertEqual(self.ver(range(-7, -2)), 9)                           # orele −5, −4, −3 × 3 stații, o singură dată

    def test_modele_captura_oprita(self):
        """marcajele modelelor se salvează la sfârșitul capturii: după o oprire, rularea se reține din nou, uneori mai scurtă"""
        ref = H0 - timedelta(hours=8); run = ref.strftime("%Y%m%d%H"); lim = [5]

        def http(url, **k):
            if "runs.js" in url:
                return ('window.R=[{"run":"%s","h1":5}];' % run).encode()
            if "meta.js" in url:
                return b'window.M={"grid":{"lon0":25,"lat0":48,"dlon":1,"dlat":1,"w":3,"h":3},"hours":[1,2,3,4,5],"pint":[[0,1],[1,2],[2,3],[3,4],[4,5]]};'
            if int(url[-5:-3]) > lim[0]:
                raise OSError("rețea")
            return b'window.H={"f":{"t2m":0,"u10":0,"v10":0,"gust":0,"prectot":0}};'
        with mock.patch.object(e, "http", http), mock.patch.object(e, "field", lambda f, h, w: np.ones((h, w))), mock.patch.object(e, "MODELS", (("ICON", "x"),)):
            e.capture_models(IDS, self.slon, self.slat, 9e18); self.assertEqual(self.ver([-7, -6]), 24)
            os.remove(os.path.join(self.d, "capturat_modele.json")); lim[0] = 2
            e.capture_models(IDS, self.slon, self.slat, 9e18); self.assertEqual(self.ver(range(-7, -2)), 36); self.assertEqual(self.fisiere(), [])

    def test_memoria_pierduta(self):
        """arhiva zilnică refăcută de pe site: ce putea fi numărat în ea nu se mai numără, ce urmează da"""
        self.prognoza(); self.assertEqual(self.ver([-5]), 12)
        for x in os.listdir(self.d):
            os.remove(os.path.join(self.d, x))
        e.noteaza_refacere(); self.prognoza(); self.prognoza(t=H0 - timedelta(hours=1), issue="2"); self.assertEqual(self.ver([-5, -1]), 0)
        self.assertEqual(self.fisiere(), ["p_modele_ICON_2.npz"])              # ora −1 rămâne de verificat


    def test_main_de_la_cap_la_coada(self):
        """main() întreg, cu capturile înlocuite: aceeași rulare reținută la fiecare pornire, apoi memoria pierdută și refăcută"""
        out = tempfile.TemporaryDirectory(); self.addCleanup(out.cleanup); arh = os.path.join(out.name, "arhiva.json"); site = {}
        S = {i: {self.k: rand(p=None)} for i in IDS}
        cap = {f: mock.patch.object(e, f, lambda *a: None) for f in ("capture_radar", "capture_drumuri", "capture_openmeteo", "capture_raw", "capture_imgw")}
        cap["m"] = mock.patch.object(e, "capture_models", lambda *a: self.prognoza()); cap["o"] = mock.patch.object(e, "OUTE", out.name)
        cap["s"] = mock.patch.object(e, "STORE", arh); cap["r"] = mock.patch.object(e, "repara", lambda d, h: (d, h)); cap["h"] = mock.patch.object(e, "http", lambda *a, **k: site["z"])
        for x in cap.values():
            x.start(); self.addCleanup(x.stop)

        def porneste():
            with open(arh, "w") as f:
                json.dump(S, f)
            e.main(); D = e.load_json(os.path.join(out.name, "zile.json"), {})
            return [sum(a[0] for z in D.values() for k, a in z.items() if k.split("|")[2] == v) for v in e.VARS]
        site["z"] = b"{}"
        with mock.patch.dict(os.environ, EVALUARE_ARHIVA_NOUA="1"):
            self.assertEqual(porneste(), [3, 3, 3, 0])
        S = {i: {self.k: rand()} for i in IDS}
        self.assertEqual([porneste(), porneste()], [[3, 3, 3, 3]] * 2)
        with open(os.path.join(out.name, "zile.json"), "rb") as f:
            site["z"] = f.read()
        for x in os.listdir(self.d):
            os.remove(os.path.join(self.d, x))
        self.assertEqual([porneste(), porneste()], [[3, 3, 3, 3]] * 2)

class TestArhivaPublicata(Baza):
    """memoria rulărilor pierdută sau veche: arhiva de pe site nu se scurtează niciodată"""
    def setUp(self):
        super().setUp()
        o = tempfile.TemporaryDirectory(); self.addCleanup(o.cleanup); self.o = o.name; self.retinute = []
        self.azi = H0.strftime("%Y-%m-%d"); a = [5, 0.0, 1.0, 1.0]
        self.site = {(H0 - timedelta(days=k)).strftime("%Y-%m-%d"): {"modele|ICON|T|1–6 h": list(a)} for k in range(0, 9)}
        for x in [mock.patch.object(e, f, lambda *a: None) for f in ("capture_radar", "capture_drumuri", "capture_openmeteo", "capture_raw", "capture_imgw")] + [
                mock.patch.object(e, "capture_models", lambda *a: (self.retinute.append(1), self.prognoza(t=H0 + timedelta(hours=3), issue="v"))),
                mock.patch.object(e, "OUTE", self.o), mock.patch.object(e, "STORE", os.path.join(self.o, "nu"))]:
            x.start(); self.addCleanup(x.stop)

    def main(self, raspuns, cod=0):
        def http(*a, **k):
            if isinstance(raspuns, Exception):
                raise raspuns
            return raspuns if isinstance(raspuns, bytes) else json.dumps(raspuns).encode()
        with mock.patch.object(e, "http", http):
            if cod:
                with self.assertRaises(SystemExit) as x:
                    e.main()
                self.assertEqual(x.exception.code, cod)
            else:
                e.main()
        return e.load_json(os.path.join(self.o, "zile.json"), None)

    def test_copia_nu_se_poate_descarca(self):
        for r in (OSError("rețea"), e.urllib.error.HTTPError("u", 404, "x", {}, None), b"<html>", b"", b"{}", b"[]", b"null", b'{"2026-12-24":5}', b'{"x":{}}',
                  b'{"2026-12-24":{"modele|ICON|T|1-6 h":["a",1,1,1]}}'):
            self.assertIsNone(self.main(r, 1), r); self.assertEqual(os.listdir(self.o), []); self.assertFalse(os.path.exists(os.path.join(self.d, "zile.json")))
        self.assertEqual((len(self.retinute), len(self.fisiere())), (10, 1))   # prognozele de acum s-au reținut totuși
        self.assertEqual(self.main(self.site), self.site); self.assertEqual(len(self.fisiere()), 1)      # la rularea următoare merge

    def test_repararea_veche_nu_calca_arhiva_refacuta(self):
        """repara() real, cu salvarea din 22.12.2026: zilele de după ea trebuie să rămână"""
        z0 = datetime(2026, 12, 5, tzinfo=timezone.utc)
        site = {(z0 + timedelta(days=k)).strftime("%Y-%m-%d"): {"modele|ICON|T|1–6 h": [7, 0.0, 1.0, 1.0]} for k in range((H0 - z0).days + 1)}
        self.assertEqual(sorted(self.main(site)), sorted(site)); self.assertEqual(sorted(self.main(OSError())), sorted(site))

    def test_memorie_veche_readusa(self):
        vechi = {(H0 - timedelta(days=k)).strftime("%Y-%m-%d"): {"modele|ICON|T|1–6 h": [1, 0.0, 1.0, 1.0]} for k in range(5, 9)}
        e.save_json(os.path.join(self.d, "zile.json"), vechi); self.assertIsNone(self.main(OSError(), 1)); self.assertEqual(self.main(self.site), self.site)

    def test_pauza_lunga_fara_masuratori(self):       # local și pe site aceeași ultimă zi: rămâne cea locală, fără oră de blocare
        z = {(H0 - timedelta(days=k)).strftime("%Y-%m-%d"): {"modele|ICON|T|1–6 h": [2, 0.0, 1.0, 1.0]} for k in range(4, 9)}
        open(os.path.join(self.d, "reparat_20261222b.txt"), "w").close()       # repararea din 22.12 făcută deja
        e.save_json(os.path.join(self.d, "zile.json"), z); self.assertEqual(self.main(z), z); self.assertFalse(os.path.exists(os.path.join(self.d, "refacut.json")))

    def test_memorie_buna_nu_cere_nimic(self):
        e.save_json(os.path.join(self.d, "zile.json"), self.site); self.assertEqual(self.main(OSError()), self.site)

    def test_validare_stricta(self):
        T, P = "modele|ICON|T|1–6 h", "modele|ICON|P|1–6 h"; bun = {T: [3, 1.0, 2.0, 2.0], P: [3, 0.5, 1.0, 1.5, 1, 1, 0, 1, 0, 1, 0, 2]}
        cu = lambda k, a: {self.azi: {**bun, k: a}}; p = lambda **m: [m.get("i%d" % n, x) for n, x in enumerate(bun[P])]
        self.assertIsNone(e.arhiva_gresita({self.azi: bun})); nan, inf = float("nan"), float("inf")
        rele = [{}, [], None, {self.azi: {}}, {self.azi: []}, {**{self.azi: bun}, "2026-12-01": {}}] + [{z: bun} for z in (
            "2026-13-01", "2026-02-30", "2026-1-05", "26-12-01", "", "2026-12-01T00", (H0 + timedelta(days=3)).strftime("%Y-%m-%d"))] + [cu(*x) for x in (
                (P, bun[P][:4]), (P, bun[P][:11]), (P, bun[P] + [0]), (T, bun[P]), (T, [3, 1.0, 2.0]), (T, []), (T, None), (T, {"0": 1}),       # mărimea
                (T, [3, nan, 2.0, 2.0]), (T, [3, 1.0, inf, 2.0]), (T, [3, 1.0, "2", 2.0]), (T, [3, None, 2.0, 2.0]), (T, [True, 1.0, 2.0, 2.0]),    # numere
                (T, [0, 0.0, 0.0, 0.0]), (T, [-3, 1.0, 2.0, 2.0]), (T, [2.5, 1.0, 2.0, 2.0]), (P, p(i4=1.5, i5=0.5)), (P, p(i4=2, i6=-1)),         # numărători
                (P, p(i7=2)), (P, p(i11=3)), (P, p(i8=1, i9=2, i11=0)), (P, p(i4=0, i5=2, i9=0, i10=1)),                                          # consistență
                (T, [3, 3.0, 2.0, 2.0]), (T, [3, 1.0, -2.0, 2.0]), (T, [3, 0.0, 1.0, 9.0]), (T, [3, 1.0, 2.0, -2.0]),                       # sume imposibile
                ("modele|ICON|T", bun[T]), ("modele|ICON|X|1–6 h", bun[T]), ("|ICON|T|1–6 h", bun[T]), ("a|b|c|T|d", bun[T]))]
        for D in rele:
            self.assertIsInstance(e.arhiva_gresita(D), str, D)
        json.loads(json.dumps(cu(T, [3, nan, 2.0, 2.0])))                      # NaN trece prin json, deci trebuie prins aici
        self.assertIsNone(self.main(cu(P, bun[P][:4]), 1)); self.assertEqual(os.listdir(self.o), [])
        e.save_json(os.path.join(self.d, "zile.json"), cu(P, bun[P][:4])); self.assertEqual(self.main({self.azi: bun}), {self.azi: bun})     # local stricat, pe site bun

    def test_tot_ce_scrie_programul_trece_de_validare(self):
        rng = np.random.default_rng(3); D = {self.azi: {}}
        for n in range(400):
            v = e.VARS[n % 4]; a = e.blank(v)
            for _ in range(rng.integers(1, 30)):
                o = rng.exponential(1, rng.integers(1, 160)) * (rng.random() < .8); f = o + rng.normal(0, rng.choice([0, 1e-6, 1, 30]), o.size) * (rng.random() < .8)
                e.add(a, v, f - o, f, o)
            D[self.azi]["modele|M%d|%s|1–6 h" % (n, v)] = json.loads(json.dumps(a))
        self.assertIsNone(e.arhiva_gresita(D)); e.summarize(D, {})

    def test_copia_din_22_decembrie_trece(self):
        with gzip.open(os.path.join(e.HERE, "reparare_20261222.json.gz"), "rt", encoding="utf-8") as f:
            self.assertIsNone(e.arhiva_gresita(json.load(f)["evaluare"]))

    def test_ore_stricate(self):
        k = e.hkey(H0 - timedelta(hours=3)); bun = {"modele|ICON|T|1–6 h": [2, 0.0, 1.0, 1.0]}
        H = {k: bun, e.hkey(H0 - timedelta(hours=4)): {"modele|ICON|P|1–6 h": [2, 0.0, 1.0, 1.0]}, "x": bun}
        self.assertEqual(e.ore_bune(H), {k: bun}); self.assertEqual([e.ore_bune(x) for x in ([], None, {})], [{}] * 3)
        e.save_json(os.path.join(self.d, "zile.json"), self.site); e.save_json(os.path.join(self.d, "ore.json"), H); self.assertEqual(self.main(OSError()), self.site)

    def test_zile_stricat(self):
        with open(os.path.join(self.d, "zile.json"), "w") as f:
            f.write('{"2026')
        self.assertIsNone(self.main(OSError(), 1)); self.assertEqual(self.main(self.site), self.site)


class TestValidareSuplimentara(unittest.TestCase):
    """corecțiile propuse la auditul versiunii 5 (validare_v5.patch)"""
    def test_ore(self):
        v = {"modele|ICON|T|1–6 h": [1, 2, 4, 2]}
        k = e.hkey(H0)
        self.assertEqual(e.ore_bune({k: v, "2025-02-31T12": v, "2025-01-01T99": v,
                                     e.hkey(H0 + timedelta(hours=1)): v, e.hkey(H0 - timedelta(hours=1)): {}}), {k: v})

    def test_praguri(self):
        k = "modele|ICON|P|1–6 h"
        for a in ([0,1,1,0,1,0,0,1], [1,0,0,1,0,1,1,0]):
            self.assertTrue(e.suma_gresita(k, [2,0,2,2] + a))
        self.assertIsNone(e.suma_gresita(k, [2,0,0,0,2,0,0,0,1,0,0,1]))


if __name__ == "__main__":
    unittest.main()
