"""obs_harti.py: a doua adresă EUMETNET, oprirea ambelor, revenirea întârziată și protejarea arhivei. Fără rețea."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import buletin
import wis2
import obs_harti as o

NOW = datetime(2026, 12, 24, 13, 30, tzinfo=timezone.utc)
IDS = ["0-20000-0-153%02d" % i for i in range(40)]
POZ = {w: (20.5 + 9 * (i % 8) / 8, 43.8 + 4 * (i // 8) / 5) for i, w in enumerate(IDS)}
REAL_NEWEST = "2026-12-24T02"


def cov(ore):
    """răspuns în formatul real EUMETNET (Galați, citit la 24.12.2026): {ora: (T, vânt, ploaie 1 h)}"""
    def c(key, col):
        t = [h for h in sorted(ore) if ore[h][col] is not None]
        return {"domain": {"axes": {"t": {"values": [h + ":00:00Z" for h in t]}}}, "ranges": {key: {"values": [ore[h][col] for h in t]}}}
    return {"type": "CoverageCollection", "coverages": [c("air_temperature:2.0:point:PT0S", 0), c("wind_speed:10.0:point:PT10M", 1),
                                                        c("precipitation_amount:1.4:sum:PT1H", 2)]}


def ore(ultima, n=3, v=(7.2, 1.0, 0.0)):
    t = datetime.strptime(ultima, "%Y-%m-%dT%H")
    return {(t - timedelta(hours=k)).strftime("%Y-%m-%dT%H"): v for k in range(n)}


class Retea:
    """adrese: {EDR: {stație: ore} sau None (oprită), EDR2: …}; o stație None = eroare la citire"""
    def __init__(self, a, b):
        self.s = {o.EDR: a, o.EDR2: b}; self.cereri = {o.EDR: 0, o.EDR2: 0}

    def __call__(self, url, tries=5, timeout=90):
        base = next(x for x in self.s if url.startswith(x + "/")); self.cereri[base] += 1; S = self.s[base]
        if S is None:
            raise OSError("oprit")
        if "/locations?" in url:
            return json.dumps({"features": [{"id": i, "geometry": {"type": "Point", "coordinates": list(POZ[i])}} for i in S]}).encode()
        r = S.get(url.rsplit("/", 1)[1], {})
        if isinstance(r, bytes):
            return r
        if r is None:
            raise OSError("eroare")
        return json.dumps(cov(r)).encode()


def toate(ultima, **k):
    return {i: ore(ultima, **k) for i in IDS}


class TestAdrese(unittest.TestCase):
    def cere(self, a, b, cunoscute=()):
        self.r = Retea(a, b)
        with mock.patch.object(o, "http", self.r), self.assertLogs("obs", "INFO") as w:
            r = o.edr_all(cunoscute, NOW)
        self.j = "\n".join(w.output); self.c2 = self.r.cereri[o.EDR2]
        return r

    def ult(self, g, w):
        return o.edr_ultima(g[w])

    def test_principala_la_zi(self):
        g, n = self.cere(toate("2026-12-24T13"), None)
        self.assertEqual((len(g), n, self.c2), (40, 40, 0)); self.assertIn("temperatură 100%, vânt 100%, precipitații 100%", self.j)
        self.assertEqual(g[IDS[0]]["2026-12-24T13"][:5], [1.0, None, 7.2, None, 0.0])

    def test_principala_oprita(self):
        g, n = self.cere(None, toate("2026-12-24T13")); self.assertEqual((len(g), self.c2), (40, 41)); self.assertIn("(înainte de completare 0%)", self.j)

    def test_principala_in_urma(self):
        g, n = self.cere(toate("2026-12-24T02", v=(5.0, 1.0, 0.0)), toate("2026-12-24T13", n=12, v=(6.0, 1.0, 0.3)))
        self.assertTrue(all(self.ult(g, w)["precipitații"] == "2026-12-24T13" for w in IDS)); self.assertEqual(self.c2, 40)
        self.assertEqual((g[IDS[0]]["2026-12-24T02"][2], g[IDS[0]]["2026-12-24T03"][2]), (5.0, 6.0))      # principala are întâietate

    def test_oprire_generala(self):                    # cazul real din 24.12.2026: ambele adrese la 02 UTC
        g, n = self.cere(toate(REAL_NEWEST), toate(REAL_NEWEST))
        self.assertEqual((len(g), self.c2), (40, o.EDR_PROBE)); self.assertIn("nu a găsit nimic mai nou", self.j); self.assertIn("precipitații 0%", self.j)

    # --- observațiile auditului independent (ChatGPT, 24.12.2026) ---
    def test_o_singura_statie_in_urma(self):           # celelalte 39 la zi nu o ascund
        a = toate("2026-12-24T13"); a[IDS[3]] = ore("2026-12-24T02")
        g, n = self.cere(a, toate("2026-12-24T13", n=12))
        self.assertEqual((self.ult(g, IDS[3])["temperatură"], self.c2), ("2026-12-24T13", 1)); self.assertIn("temperatură 100% (înainte de completare 98%)", self.j)

    def test_o_singura_variabila_la_o_statie(self):
        a = toate("2026-12-24T13"); a[IDS[7]] = ore("2026-12-24T13", v=(7.0, 1.0, None))
        g, n = self.cere(a, toate("2026-12-24T13", v=(6.0, 1.0, 0.3)))
        self.assertEqual((g[IDS[7]]["2026-12-24T13"][2], g[IDS[7]]["2026-12-24T13"][4], self.c2), (7.0, 0.3, 1))

    def test_raspuns_gol(self):
        for gol in ({}, b'{"type":"CoverageCollection","coverages":[]}', b"{}"):
            a = toate("2026-12-24T13"); a[IDS[3]] = gol
            g, n = self.cere(a, toate("2026-12-24T13")); self.assertEqual((len(g), self.c2, self.ult(g, IDS[3])["vânt"]), (40, 1, "2026-12-24T13"))
            g, n = self.cere(a, a); self.assertEqual((len(g), n), (39, 40)); self.assertNotIn(IDS[3], g)

    def test_json_neasteptat_izolat(self):
        for rau in (b"<html>", b"null", b"[1]", b'{"coverages":[null]}', b'{"coverages":[{"domain":null,"ranges":{}}]}', b'{"coverages":5}',
                    b'{"coverages":[{"domain":{"axes":{"t":{"values":[1,2]}}},"ranges":{"air_temperature:2":{"values":[1,2]}}}]}',
                    b'{"coverages":[{"domain":{"axes":{"t":{"values":["ieri"]}}},"ranges":{"air_temperature:2":{"values":[1]}}}]}'):
            a = toate("2026-12-24T13"); a[IDS[3]] = rau
            g, n = self.cere(a, toate("2026-12-24T13")); self.assertEqual((len(g), self.c2), (40, 1), rau)

    def test_raspuns_real(self):
        """stația 0-20000-0-15420, răspunsul real din 24.12.2026, 13:42 UTC: ploaia pe 1 h și pe 3 h"""
        c = lambda key, t, v: {"domain": {"axes": {"x": {"values": [26.2111]}, "y": {"values": [44.5008]}, "t": {"values": [x + ":00:00Z" for x in t]}}},
                               "ranges": {key: {"type": "NdArray", "axisNames": ["t", "x", "y"], "shape": [len(v), 1, 1], "values": v}}}
        z, a = "2026-12-23T", "2026-12-24T"
        r = o.edr_parse({"type": "CoverageCollection", "coverages": [
            c("precipitation_amount:1.5:sum:PT1H", [z + "14", z + "16", z + "17", z + "19", z + "20", z + "22", z + "23", a + "01", a + "02"], [0.0] * 7 + [0.4, 0.1]),
            c("precipitation_amount:1.5:sum:PT3H", [z + "15", z + "18", z + "21", a + "00"], [0.0] * 4), c("precipitation_amount:1.5:sum:PT12H", [z + "18"], [0.0])]})
        r, c3 = o.fara_3h(r); self.assertEqual(o.deduce_3h(r, c3), 0); self.assertEqual(len(r), 13); self.assertEqual((r[a + "00"][4], r[a + "01"][4], r[a + "02"][4], r[z + "15"][4]), (0.0, 0.4, 0.1, 0.0))

    def test_valori_nenumerice(self):
        j = cov(ore("2026-12-24T13")); j["coverages"][0]["ranges"]["air_temperature:2.0:point:PT0S"]["values"] = ["x", float("nan"), True]
        r = o.edr_parse(json.loads(json.dumps(j))); self.assertEqual([x[2] for x in r.values()], [None] * 3); self.assertEqual([x[4] for x in r.values()], [0.0] * 3)

    def test_multe_in_urma_proba_apoi_restul(self):
        a = toate("2026-12-24T13"); L = IDS[:20]; a.update({w: ore("2026-12-24T02") for w in L})
        g, n = self.cere(a, toate("2026-12-24T13", n=12)); self.assertEqual(self.c2, 20)
        self.assertTrue(all(self.ult(g, w)["temperatură"] == "2026-12-24T13" for w in IDS))

    def test_necitite_si_oprire_generala(self):        # stația necitită se cere chiar dacă a doua adresă nu are ore mai noi
        a = toate(REAL_NEWEST); a[IDS[3]] = None
        g, n = self.cere(a, toate(REAL_NEWEST)); self.assertEqual((len(g), self.c2), (40, 1 + o.EDR_PROBE))

    def test_proba_raspandita(self):
        for k in range(24):
            p = o.edr_proba(IDS, POZ, k); xy = [POZ[w] for w in p]; self.assertEqual(len(set(p)), o.EDR_PROBE)
            for est in (0, 1):
                for nord in (0, 1):                    # în fiecare sfert de hartă e cel puțin o stație
                    self.assertTrue(any((x > 25) == est and (y > 45.8) == nord for x, y in xy), (k, xy))
        self.assertNotEqual(o.edr_proba(IDS, POZ, 0), o.edr_proba(IDS, POZ, 1))
        self.assertEqual(len(o.edr_proba(IDS, {}, 5)), o.EDR_PROBE); self.assertEqual(o.edr_proba(IDS[:2], POZ, 9), [IDS[1], IDS[0]])

    def test_lista_incompleta(self):                   # serverul listează 30 din 40; arhiva le știe pe toate
        a = {w: ore("2026-12-24T13") for w in IDS[:30]}
        g, n = self.cere(a, toate("2026-12-24T13"), IDS); self.assertEqual((len(g), n, self.c2), (40, 40, 10))

    def test_ambele_oprite(self):
        self.assertEqual(self.cere(None, None, IDS), ({}, 0))

    def test_a_doua_cade_la_proba(self):
        g, n = self.cere(toate("2026-12-24T02"), {i: None for i in IDS}); self.assertEqual((len(g), self.ult(g, IDS[0])["vânt"]), (40, "2026-12-24T02"))

    def test_limita_de_timp(self):
        with mock.patch.object(o, "EDR_BUDGET_S", -1):
            g, n = self.cere(toate("2026-12-24T13"), toate("2026-12-24T13"))
        self.assertEqual((g, n, self.r.cereri), ({}, 40, {o.EDR: 1, o.EDR2: 0}))

    def test_prima_adresa_foarte_lenta(self):          # stațiile nu răspund la prima adresă: a doua mai are timp
        ceas = [0.0]; r = Retea({i: None for i in IDS}, toate("2026-12-24T13"))

        def http(url, **k):
            if url.startswith(o.EDR + "/") and "?" not in url:
                ceas[0] += 63
            return r(url)
        with mock.patch.object(o, "http", http), mock.patch.object(o.time, "time", lambda: ceas[0]):
            g, n = o.edr_all((), NOW)
        self.assertEqual(len(g), 40); self.assertLess(r.cereri[o.EDR], 15)


class TestArhiva(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.p = os.path.join(d.name, "arhiva.json")
        real = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        self.h = lambda k: (real - timedelta(hours=k)).strftime("%Y-%m-%dT%H")
        for x in (mock.patch.object(o, "STORE", self.p), mock.patch.object(o, "HERE", d.name), mock.patch.object(o, "DATA", d.name)):
            x.start(); self.addCleanup(x.stop)
        with open(os.path.join(d.name, "stations.js"), "w") as f:
            f.write('window.OBS_ST={"st":[]};')

    def scrie(self, S):
        with open(self.p, "w") as f:
            json.dump(S, f)

    def ruleaza(self, a, b, bul=None):
        with mock.patch.object(o, "http", Retea(a, b)), mock.patch.object(buletin, "complete", bul or (lambda *x, **_: 0)), mock.patch.object(wis2, "completeaza", lambda *a: 0):
            r = o.update_store()
        with open(self.p) as f:
            self.assertEqual(json.load(f), r)
        return r

    def test_nu_sterge_valori(self):
        self.scrie({IDS[0]: {self.h(3): [2.0, 6.0, 9.0, 90.0, 0.7, 8.0, 6.0, None, None], self.h(30): [1.0] * 9}})
        S = self.ruleaza({IDS[0]: {self.h(3): (9.5, 1.0, None), self.h(1): (9.0, 1.0, 0.0)}}, None)
        self.assertEqual(S[IDS[0]][self.h(3)], [1.0, 6.0, 9.5, 90.0, 0.7, 8.0, 6.0, None, None]); self.assertIn(self.h(30), S[IDS[0]])

    def test_revenirea_inlocuieste_buletinul(self):
        self.scrie({IDS[0]: {self.h(k): [3.0, None, 8.0, 0.0, None, 7.0, None, None, None, "buletin"] for k in range(1, 10)}})
        S = self.ruleaza({IDS[0]: {self.h(k): (8.1, 2.0, 0.2) for k in range(1, 10)}}, None)
        for k in range(1, 10):
            self.assertEqual((len(S[IDS[0]][self.h(k)]), S[IDS[0]][self.h(k)][4]), (9, 0.2))

    def test_ambele_oprite_buletinul_ramane(self):
        A = {IDS[0]: {self.h(3): [2.0, 6.0, 9.0, 90.0, 0.7, 8.0, 6.0, None, None]}}; self.scrie(A); chemat = []
        self.assertEqual(self.ruleaza(None, None, lambda *x, **_: chemat.append(1) or 0), A); self.assertEqual(chemat, [1])


if __name__ == "__main__":
    unittest.main()
