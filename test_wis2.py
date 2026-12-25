"""Observațiile ANM din WIS2: mesaje reale (24–25.12.2026), fără rețea."""
import base64
import json
import unittest
from datetime import datetime, timezone
from unittest import mock

import buletin
import evaluare
import wis2 as w

MESAJE = {
    "WIGOS_0-20000-0-15310_20261224T120000.bufr4": (
        "QlVGUgABgAQAABYAAPIAAAEAAAEBJAAH6gwYDAAAAAALAAABgMGWx2AAAVMABOIAAAMTUzMTAAAAAAAAAAAAAAAB6bI6CmIKokgAAAAAAAAAAAAAAAAABP1YwwBnW44nrdPBJSCTBPoAAd53//////"
        "//////////////+d0ny3dd7v////8AyP/22NbY3JAAG37ACm2DAFG0LAMmztAZG1l//4BLf/4Tf///////////////+AAX//8g6hGlW/Af////gP/////////////////////////H7///v9GLE/t/"
        "///9/b///////////////f2/gfR/+J/YKAMff2CoHr4gVA9/////7+3///////vif/////////////+AZH/////////////AIz/f/AEX/QC5/oBAf0//36P/////v///79H//f/AA/R/+///////8A"
        "FAFKABSj///fo///////////////////////7+xP///////////////8A3Nzc3"),
    "WIGOS_0-20000-0-15033_20261225T060000.bufr4": (
        "QlVGUgABgAQAABYAAPIAAAEAAAEBJAAH6gwZBgAAAAALAAABgMGWx2AAAVMABOIAAAMTUwMzMAAAAAAAAAAAAAAB4QpKKtIqkAAAAAAAAAAAAAAAAAAABP1YyYBo+4EnCKDFVaKrZPoAAdXP//////"
        "//////////////9/X//31R3UJoCZgAyP/2hvaEfFAAP//ACv//AFP//AMv//AZP/////////5RT//////////////yeABv//7A7hGjUKAf////gP//////////////////////////j///v9KVE/t/"
        "///9/b///////////////f2/gfR/+J/ZtAH/f2bICz4jZAW/////7+3///////vif/////////////+AZD+kADRpv6QAM/vAJb/f/AAX/QAF/oABf0AAX6AAH///v///79H//f/AA/R/+/////////"
        "/AAAP//////fo///////////////////////7+xP///////////////8A3Nzc3"),
    "WIGOS_0-20000-0-15297_20261224T000000.bufr4": (
        "QlVGUgABgAQAABYAAPIAAAEAAAEBJAAH6gwYAAAAAAALAAABgMGWx2AAAVMABOIAAAMTUyOTcAAAAAAAAAAAAAAB6Up6EXJieqKSqmKqSAAAAAAAAAAAAP1YwABnVD0m1umkRIIi5PoAAd4P//////"
        "////////////////////////////8AyP////////AAP//ACv//AFP//AMv//AZP/////////////////////////////////////////Af////gP//////////////////////////j///v9KVE/t/"
        "///9/b///////////////f2/gfR/+J/b////f2///74n////////7+3///////vif/////////////+AZH/////////////AMj/f///3/f/9/r//f0//36P/////v///79H//f//+/R/+/////////"
        "///////////fo///////////////////////7+xP///////////////8A3Nzc3"),
    "WIGOS_0-642-20000-15343_20261224T000000.bufr4": (
        "QlVGUgABgAQAABYAAPIAAAEAAAEBJAAH6gwYAAAAAAALAAABgMGWx2AAAVMAACgk4gMTUzNDMAAAAAAAAAAAAAAB6rpCepIq0qkBiampgAAAAAAAAAAAAP1YwABnMQym5mkExjJjvPoAAd9///////"
        "//////////////+EA//32KC8JoCcYAyP/2qfap/JAAP//ACv//AFP//AMv//AZP/////////////////////////////////////////Af////gP//////////////////////////r///////E/t/"
        "///9/b///////////////f2/gcJ/+J/YRAEff2FABb4iJAN/////7+3///////vif/////////////+AZH/////////////AMj/f/AAX/QAF/oABf0//36P/////v///79H//f//+/R/+/////////"
        "///////////fo///////////////////////7+xP///////////////8A3Nzc3"),
    "WIGOS_0-20000-0-15010_20261224T000000.bufr4": (
        "QlVGUgABgAQAABYAAPIAAAEAAAEBJAAH6gwYAAAAAAALAAABgMGWx2AAAVMABOIAAAMTUwMTAAAAAAAAAAAAAAAB4FKaCqKpAmoKkigAAAAAAAAAAAAABP1YwABpEromsplhRuCj7PoAAdUX//////"
        "//////////////+dXn8n1KHP////8Avv/20zbQvFAAG0zACm09AFG1HAMv//AZP/////////4cn/////////////////////////////Af////gP/////////////////////////Nz/6/////E/t/"
        "///9/b///////////////f2/gfR/+J/ZYgG/f2XQCT4jhAe/////7+3///////vif/////////////+AX3/////////////AJj/f/AAX/QAF/oABf0//36P/////v///79H//f/AA/QAC/////////"
        "/AAAP//////fo////////gWqH///////////7+xP///////////////8A3Nzc3"),
}
B = {n: base64.b64decode(b) for n, b in MESAJE.items()}
G, FR, GOL, S343, S010 = B
ACUM = datetime(2026, 12, 25, 7, 20, tzinfo=timezone.utc)
EUM = [1.0, None, 5.0, 90.0, 0.0, 3.0, None, None, None]


def raspuns(fis, pagini=1):
    """cache-ul fals: fis = {nume: (ora publicării, conținutul)}"""
    K = sorted(fis); cer = []

    def get(rel, *a):
        cer.append(rel)
        if rel.startswith("?"):
            i = int(rel.split("token=")[1]) if "token=" in rel else 0; k = K[i::pagini]
            return ("<R>" + "".join("<Contents><Key>d/%s</Key><LastModified>%s</LastModified></Contents>" % (n, fis[n][0]) for n in k) + ("<NextContinuationToken>%d</NextContinuationToken>" % (i + 1) if i + 1 < pagini else "") + "</R>").encode()
        x = fis[rel.split("/")[-1]][1]
        if isinstance(x, Exception):
            raise x
        return x
    get.cer = cer; return get


class Mesaje(unittest.TestCase):
    def test_valori(self):
        """verificate cu ecCodes; la Galați, 24.12 12 UTC: 7,3 °C, 1,6 mm, rafală 6,1 m/s"""
        self.assertEqual(w.rand(B[G]), ("15310", "2026-12-24T12", [2.4, 6.1, 7.3, 20.0, 1.6, 7.3, 6.1, None, None, "wis2"]))
        self.assertEqual(w.rand(B[FR]), ("15033", "2026-12-25T06", [1.5, 2.2, -5.8, 218.0, 0.0, -6.2, 2.2, None, None, "wis2"]))
        self.assertEqual(w.rand(B[S343]), ("15343", "2026-12-24T00", [0.8, 1.3, -0.2, 34.0, 0.0, -0.2, 1.3, None, None, "wis2"]))

    def test_mesaj_fara_masuratori(self):
        self.assertEqual(w.rand(B[GOL]), ("15297", "2026-12-24T00", None))

    def test_mesaje_stricate(self):
        b = B[G]
        for x in (b[:-1], b[:200] + b[201:], b"BUFR", b"", b"<html>", b[:7] + b"\3" + b[8:]):
            self.assertRaises((ValueError, IndexError), w.rand, x)
        with mock.patch.object(w, "SABLON", (307080,)):
            self.assertRaisesRegex(ValueError, "alt șablon", w.rand, b)

    def test_limitele_si_urmele(self):
        E = w.elemente(B[G])

        def cu(d, v, per=None):
            out, p = [], None
            for x, y in E:
                p = y if x in (4024, 4025) else p; out.append((x, v if x == d and (per is None or p == per) else y))
            with mock.patch.object(w, "elemente", lambda b: out):
                return w.rand(b"")[2]
        self.assertEqual(cu(13011, -.1, -1)[4], 0.0); self.assertIsNone(cu(13011, None, -1)[4]); self.assertIsNone(cu(13011, 400, -1)[4])      # urme; lipsă rămâne lipsă, nu 0
        self.assertIsNone(cu(12101, 400)); self.assertIsNone(cu(12101, None)); self.assertIsNone(cu(11002, 90, -10)[0]); self.assertIsNone(cu(11041, None, -60)[1])
        with mock.patch.object(w, "elemente", lambda b: [(x, 30 if x == 4005 else y) for x, y in E]):
            self.assertRaisesRegex(ValueError, "oră fixă", w.rand, b"")


class Completare(unittest.TestCase):
    ID = "0-20000-0-15310"; T = "2026-12-24T12"

    def test_numai_unde_lipseste_eumetnet(self):
        for vechi, pus in ((None, 1), ([3.0, None, 7.3, 22.5, None, 7.3, None, None, None, buletin.MARK], 1), (EUM, 0), ([None] * 9, 0)):
            S = {self.ID: {self.T: vechi} if vechi else {"2026-12-24T01": EUM}}; get = raspuns({G: ("2026-12-24T12:10:00.000Z", B[G])})
            self.assertEqual(w.completeaza(S, [self.ID], ACUM, get), pus); self.assertEqual(S[self.ID][self.T], w.rand(B[G])[2] if pus else vechi)
            if pus:
                self.assertEqual(w.completeaza(S, [self.ID], ACUM, get), 0)                                       # luat deja: nu se mai cere
        S = {self.ID: {}}; self.assertEqual(w.completeaza(S, [], ACUM, None), 0)

    def test_eumetnet_la_zi_nu_cere_nimic(self):
        h = lambda i: "2026-12-2%dT%02d" % divmod(5 * 24 + 7 - i, 24)
        S = {"0-20000-0-%d" % (15000 + i): {h(k): EUM for k in range(0, w.ORE + 1)} for i in range(60)}

        def nu(*a):
            raise AssertionError("nu trebuia cerut")
        self.assertEqual(w.completeaza(S, sorted(S), ACUM, nu), 0)
        for r in S.values():                                                                                      # ultima oră întârzie, ca de obicei: încă se așteaptă
            del r[h(0)]
        self.assertEqual(w.completeaza(S, sorted(S), ACUM, nu), 0)

    def test_ultima_versiune(self):
        """24.12, stația 15010: ora retrimisă, corectată; pe mai multe pagini ale listei"""
        n = "WIGOS_0-20000-0-15310_20261224T120000%s.bufr4"; a, z = n % "", n % "-1798081813.0"
        for pagini in (1, 2):
            for t0, t1, cine in (("2026-12-24T12:10:00.000Z", "2026-12-24T15:10:00.000Z", z), ("2026-12-24T16:10:00.000Z", "2026-12-24T15:10:00.000Z", a)):
                get = raspuns({a: (t0, B[G]), z: (t1, B[G])}, pagini); w.completeaza({self.ID: {}}, [self.ID], ACUM, get); self.assertEqual([x.split("/")[-1] for x in get.cer if x[0] != "?"], [cine])

    def test_nume_si_continut_diferit(self):
        """mesajul altei stații sau al altei ore nu intră în arhivă; restul da"""
        S = {self.ID: {}, "0-20000-0-15343": {}, "0-20000-0-15010": {}}
        f = {G.replace("T12", "T13"): ("2026-12-24T13:10:00.000Z", B[G]), G: ("2026-12-24T12:10:00.000Z", B[S010]), S343: ("2026-12-24T00:10:00.000Z", B[S343]), S010: ("2026-12-24T00:10:00.000Z", OSError("503")), "altceva.json": ("x", b"")}
        self.assertEqual(w.completeaza(S, sorted(S), ACUM, raspuns(f)), 1); self.assertEqual(S, {self.ID: {}, "0-20000-0-15343": {"2026-12-24T00": w.rand(B[S343])[2]}, "0-20000-0-15010": {}})

    def test_bugetul_de_timp(self):
        with mock.patch.object(w, "BUGET_S", -1):
            self.assertRaises(TimeoutError, w.completeaza, {self.ID: {}}, [self.ID], ACUM, raspuns({}))


class Legaturi(unittest.TestCase):
    R = w.rand(B[G])[2]; T = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)

    def test_evaluarea_oficiala_nu_numara_wis2(self):
        for v in "TWGP":
            self.assertIsNone(evaluare.obs_value({"2026-12-24T12": self.R}, self.T, v)); self.assertIsNotNone(evaluare.obs_value({"2026-12-24T12": self.R[:9]}, self.T, v))

    def test_in_update_store(self):
        """WIS2 vine după buletin; o eroare a lui nu oprește salvarea arhivei"""
        import os
        import tempfile
        import obs_harti as o
        for eroare in (None, OSError("oprit")):
            ord_ = []
            with tempfile.TemporaryDirectory() as d:
                open(os.path.join(d, "stations.js"), "w").write('window.OBS_ST={"st":[]};'); h = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H"); c = os.path.join(d, "a.json"); json.dump({"0-20000-0-15310": {h: EUM}}, open(c, "w"))

                def pune(S, st):
                    ord_.append("wis2"); self.assertEqual(st, ["0-20000-0-15310"])
                    if eroare:
                        raise eroare
                    S[st[0]]["2099-01-01T00"] = self.R; return 1
                with mock.patch.multiple(o, STORE=c, HERE=d, DATA=d, edr_all=lambda *a: ({}, 1), reparare=dict), mock.patch.object(buletin, "complete", lambda *a, **k: ord_.append("buletin")), mock.patch.object(w, "completeaza", pune):
                    o.update_store()
                S = json.load(open(c)); self.assertEqual(ord_, ["buletin", "wis2"]); self.assertEqual(S["0-20000-0-15310"].get("2099-01-01T00"), None if eroare else self.R); self.assertEqual(S["0-20000-0-15310"][h], EUM)

    def test_eumetnet_inlocuieste_wis2(self):
        import obs_harti
        self.assertEqual(obs_harti.merge_row(self.R, EUM), EUM); json.dumps(self.R)

    def test_buletinul_nu_scrie_peste_wis2_si_vede_oprirea(self):
        S = {"s%d" % i: {"2026-12-24T12": list(self.R), "2026-12-24T02": EUM} for i in range(60)}; self.assertEqual(buletin.last_full(S), "2026-12-24T02")
        D = {"date": "2026-12-24T14:00:00+02:00", "features": [{"geometry": {"coordinates": ["3120537.62", "5696280.99"]}, "properties": {"nume": "GALATI", "tempe": "1.0", "umezeala": 95, "vant": "calm", "actualizat": "24-12-2026&nbsp;ora&nbsp;14:00"}}]}
        S["gl"] = {"2026-12-24T12": list(self.R)}
        with mock.patch.object(buletin, "MIN_ST", 1):
            self.assertEqual(buletin.complete(S, [["gl", "Galați", 28.032308, 45.472934, 69]], datetime(2026, 12, 24, 12, 25, tzinfo=timezone.utc), lambda: D), 0)
        self.assertEqual(S["gl"]["2026-12-24T12"], self.R)


if __name__ == "__main__":
    unittest.main()
