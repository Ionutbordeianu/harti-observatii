"""Observațiile ANM din WIS2: mesaje reale (24–25.12.2026), fără rețea."""
import base64
import copy
import gzip
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import buletin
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
SID, H12 = "0-20000-0-15310", "2026-12-24T12"
VG = [2.4, 6.1, 7.3, 20.0, 1.6, 7.3, 6.1]                                          # Galați, 24.12 12 UTC, verificat cu ecCodes


def mesaj(**k):
    """conținutul Galați cu alte valori: V, R, T, P, U; se aplică la citire (vezi Baza.setUp)"""
    return b"M" + json.dumps(k).encode()


def cache(fis, pagini=1):
    """cache-ul fals: fis = {nume: (LastModified, conținutul)}; excepție = nu se poate citi"""
    K = sorted(fis); cer = []

    def get(rel, *a):
        if rel.startswith("?"):
            i = int(rel.split("token=")[1]) if "token=" in rel else 0
            return ("<R>" + "".join("<Contents><Key>d/%s</Key><LastModified>%s</LastModified><ETag>&quot;%s&quot;</ETag></Contents>" % (n, fis[n][0], hash(fis[n][1]) if len(fis[n]) < 3 else fis[n][2]) for n in K[i::pagini]) +
                    ("<NextContinuationToken>%d</NextContinuationToken>" % (i + 1) if i + 1 < pagini else "") + "</R>").encode()
        n = rel.split("/")[-1]; cer.append(n)
        if isinstance(fis[n][1], Exception):
            raise fis[n][1]
        return fis[n][1]
    get.cer = cer; return get


class Mesaje(unittest.TestCase):
    def test_valori(self):
        self.assertEqual(w.rand(B[G]), ("15310", H12, VG, False)); self.assertEqual(w.rand(B[FR]), ("15033", "2026-12-25T06", [1.5, 2.2, -5.8, 218.0, 0.0, -6.2, 2.2], False))
        self.assertEqual(w.rand(B[S343]), ("15343", "2026-12-24T00", [0.8, 1.3, -0.2, 34.0, 0.0, -0.2, 1.3], False)); self.assertEqual(w.rand(B[GOL]), ("15297", "2026-12-24T00", None, False))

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
                return w.rand(b"")
        self.assertEqual((cu(13011, -.1, -1)[2][4], cu(13011, -.1, -1)[3]), (0.0, True)); self.assertEqual((cu(13011, 0.0, -1)[2][4], cu(13011, 0.0, -1)[3]), (0.0, False))      # urme și zero măsurat se deosebesc
        for v in (None, 400, -5):
            self.assertIsNone(cu(13011, v, -1)[2][4])
        self.assertEqual(cu(12101, 400)[2][1:3], [6.1, None]); self.assertEqual(cu(12101, None)[2][4], 1.6)                                                                     # temperatura lipsă nu ascunde ploaia
        r = cu(11002, 90, -10)[2]; self.assertEqual((r[0], r[3]), (None, None))
        for d, v in ((4005, 30), (1001, 16)):
            with mock.patch.object(w, "elemente", lambda b: [(x, v if x == d else y) for x, y in E]):
                self.assertRaises(ValueError, w.rand, b"")


class Baza(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name; self.c = os.path.join(d.name, "wis2", "a.json"); vechi = w.rand

        def rand(b):
            if b[:1] != b"M":
                return vechi(b)
            k = json.loads(b[1:]); r = [k.get("V"), k.get("R"), k.get("T"), 20.0 if "V" in k else None, k.get("P"), k.get("U"), k.get("R")]
            return "15310", k.get("h", H12), None if all(x is None for x in r) else r, False
        for p in (mock.patch.object(w, "MOD", "produse"), mock.patch.object(w, "ARHIVA", self.c), mock.patch.object(w, "COMPLETARE", os.path.join(self.d, "completare.json.gz")), mock.patch.object(w, "rand", rand)):
            p.start(); self.addCleanup(p.stop)

    N = "WIGOS_0-20000-0-15310_20261224T120000%s.bufr4"

    def ia(self, *fis, **k):
        """actualizează din cache-ul cu versiunile date: (sufixul, minutul primirii, conținutul)"""
        get = cache({self.N % s: ("2026-12-24T%02d:%02d:00.000Z" % divmod(720 + m, 60), b) for s, m, b in fis}, **k); r = w.actualizeaza(now=ACUM, get=get); self.cer = get.cer; return r

    def v(self, x=None):
        """rândul din vedere pentru Galați, 12 UTC, dacă arhiva EUMETNET are rândul x"""
        S = {SID: {H12: x} if x else {}}; c = copy.deepcopy(S); r = w.vedere(S)[SID].get(H12); self.assertEqual(S, c, "arhiva nu se modifică"); return r


class Completare(Baza):
    """orele salvate înainte ca rețeaua OMM să le șteargă: intră numai unde lipsește tot mesajul"""
    def scrie(self, C, cale=None):
        with gzip.open(cale or w.COMPLETARE, "wt", encoding="utf-8") as fh:
            json.dump(C, fh)

    def m(self, P, lm="2026-12-24T12:05:00.000Z"):
        return {"v": [lm, 0.0, "d/x"], "e": "x", "r": [1.0, 2.0, 3.0, 20.0, P, 1.0, 2.0]}

    def test_numai_ce_lipseste(self):
        self.scrie({H12: {"15310": self.m(9.9), "15033": self.m(0.7)}, "2026-12-24T11": {"15310": self.m(0.5)}, "2026-12-01T00": {"15310": self.m(5.0)}})
        with mock.patch.object(w, "COMPLETARE", self.d + "/nu"):
            self.ia(("", 10, mesaj(T=3.2, P=1.4)))
        self.ia(("", 10, mesaj(T=3.2, P=1.4))); A = w.citeste()
        self.assertEqual((A[H12]["15310"]["r"][4], A[H12]["15033"]["r"][4], A["2026-12-24T11"]["15310"]["r"][4], len(A)), (1.4, 0.7, 0.5, 2))      # mesajul deja luat rămâne; orele mai vechi de 12 zile nu intră
        x = open(self.c, "rb").read(); self.ia(("", 10, mesaj(T=3.2, P=1.4))); self.assertEqual(open(self.c, "rb").read(), x)                       # a doua oară nu schimbă nimic
        self.assertEqual(self.v([None, None, None, None, 0.0, None, None])[4], 0.0)                                                                # EUMETNET, inclusiv 0, rămâne

    def test_corectia_mai_noua_inlocuieste_completarea(self):
        self.scrie({H12: {"15310": self.m(9.9)}}); self.ia(("", 40, mesaj(T=3.2, P=1.4))); self.assertEqual(w.citeste()[H12]["15310"]["r"][4], 1.4)

    def test_oprit_sau_stricat(self):
        self.scrie({H12: {"15310": self.m(9.9)}})
        with mock.patch.object(w, "MOD", "oprit"):
            w.actualizeaza(now=ACUM); self.assertFalse(os.path.exists(self.c))
        for b in (b"", open(w.COMPLETARE, "rb").read()[:-20], gzip.compress(b"[1]"), gzip.compress(b'{"%s": {"15310": {"r": [1]}}}' % H12.encode())):
            with open(w.COMPLETARE, "wb") as fh:
                fh.write(b)
            self.ia(("", 10, mesaj(T=3.2, P=1.4))); self.assertEqual(list(w.citeste()), [H12]); os.remove(self.c)

    def test_fisierul_livrat(self):
        """24.12 03 – 25.12 02 UTC, toate cele 160 de stații; totalul de la Oltenița, verificat cu ecCodes"""
        b = open(os.path.join(os.path.dirname(os.path.abspath(w.__file__)), "wis2_completare.json.gz"), "rb").read(); C = json.loads(gzip.decompress(b))
        self.assertEqual((hashlib.sha256(b).hexdigest()[:16], len(C), min(C), max(C), {len(x) for x in C.values()}), ("28645750c2987081", 24, "2026-12-24T03", "2026-12-25T02", {160}))
        self.assertAlmostEqual(sum(x["15475"]["r"][4] or 0 for t, x in C.items() if t < "2026-12-25"), 18.1)


class Corectii(Baza):
    P1, P2 = mesaj(T=3.2, P=1.4, V=3.0, R=12.0, U=3.0), mesaj(T=3.5, P=0.8, V=2.0, R=9.0, U=3.1)

    def test_corectia_unei_ore_salvate(self):
        """auditul: prima versiune T 3,2 și P 1,4, a doua T 3,5 și P 0,8, sosită după salvare"""
        self.assertEqual(self.ia(("", 10, self.P1)), (1, 0)); self.assertEqual(self.v()[:6], [3.0, 12.0, 3.2, 20.0, 1.4, 3.0]); self.assertEqual(self.ia(("", 10, self.P1)), (0, 0)); self.assertEqual(self.cer, [])
        self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, self.P2)), (0, 1)); self.assertEqual(self.v()[:6], [2.0, 9.0, 3.5, 20.0, 0.8, 3.1])

    def test_retragerile(self):
        """ultima versiune câștigă întreagă: fiecare valoare retrasă dispare, celelalte sunt ale versiunii noi"""
        for nou, asteptat in ((mesaj(P=0.8, V=2.0, R=9.0), [2.0, 9.0, None, 20.0, 0.8, None]), (mesaj(T=3.5, V=2.0, R=9.0), [2.0, 9.0, 3.5, 20.0, None, None]), (mesaj(T=3.5, P=0.8, V=2.0), [2.0, None, 3.5, 20.0, 0.8, None]), (mesaj(), None)):
            if os.path.exists(self.c):
                os.remove(self.c)
            self.ia(("", 10, self.P1)); self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, nou)), (0, 1)); r = self.v(); self.assertEqual(r and r[:6], asteptat)
            b = [3.0, None, 3.2, 22.5, None, 3.0, None, None, None, buletin.MARK]; r = self.v(b)                             # nici buletinul, mai vechi, nu readuce temperatura retrasă
            self.assertEqual(r[2], asteptat[2] if asteptat else None)

    def test_ordinea(self):
        """versiunile vin din listă în orice ordine; o versiune mai veche nu revine peste una nouă, nici după ce fișierul nou a expirat"""
        a, b = ("", 10, self.P1), ("-1798126800.0", 190, self.P2)
        for fis in ((a, b), (b, a)):
            for pagini in (1, 2):
                if os.path.exists(self.c):
                    os.remove(self.c)
                self.ia(*fis, pagini=pagini); self.assertEqual(self.v()[4], 0.8); self.assertEqual(self.cer, [self.N % "-1798126800.0"])
        self.assertEqual(self.ia(a), (0, 0)); self.assertEqual(self.v()[4], 0.8); self.assertEqual(self.ia(), (0, 0)); self.assertEqual(self.v()[4], 0.8)
        x, y = self.N % "-1798126800.0", self.N % "-1798126801.0"; self.assertLess(w.versiune(x, "t"), w.versiune(y, "t")); self.assertLess(w.versiune(self.N % "", "t"), w.versiune(x, "t")); self.assertLess(w.versiune(y, "t1"), w.versiune(x, "t2"))

    def test_retransmisie_identica(self):
        self.ia(("", 10, self.P1)); self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, self.P1)), (0, 0)); self.assertEqual(self.cer, []); self.assertEqual(self.v()[4], 1.4)

    def test_corectie_cu_aceeasi_data(self):
        """conținut schimbat cu aceeași dată și același nume: se citește din nou, o singură dată"""
        self.ia(("", 10, self.P1)); self.assertEqual(self.ia(("", 10, self.P2)), (0, 1)); self.assertEqual(self.v()[4], 0.8); self.assertEqual(self.ia(("", 10, self.P2)), (0, 0))

    def test_retragere_vazuta_dupa_expirarea_primei_versiuni(self):
        """rămâne doar retransmisia fără valori: e corecție, deci valoarea din buletin nu se mai folosește"""
        self.ia(("-1798113600.123456", 30, mesaj())); r = self.v([4, None, 6, 190, None, 4, None, None, None, "buletin"]); self.assertIsNone(r[0]); self.assertIsNone(r[2])

    def test_corectie_necitita(self):
        """corecția care nu se poate citi: rămâne valoarea de dinainte și se cere din nou"""
        self.ia(("", 10, self.P1))
        for rau in (OSError("503"), b"<html>", B[S010]):
            self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, rau)), (0, 0)); self.assertEqual(self.v()[4], 1.4)
        self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, self.P2)), (0, 1)); self.assertEqual(self.v()[4], 0.8)

    def test_lista_neterminata_sau_oprita(self):
        self.ia(("", 10, self.P1)); inainte = open(self.c).read()
        with mock.patch.object(w, "BUGET_S", -1):
            self.assertRaises(TimeoutError, self.ia, ("-1798126800.0", 190, self.P2))
        self.assertEqual(open(self.c).read(), inainte)

        def nu(*a):
            raise AssertionError("nu trebuia cerut")
        with mock.patch.object(w, "MOD", "oprit"):
            self.assertEqual(w.actualizeaza(now=ACUM, get=nu), (0, 0)); S = {SID: {}}; self.assertIs(w.vedere(S), S)
        with mock.patch.object(w, "MOD", "arhiva"):
            self.assertEqual(self.ia(("", 10, self.P1), ("-1798126800.0", 190, self.P2)), (0, 1)); S = {SID: {}}; self.assertIs(w.vedere(S), S)      # adună, dar hărțile nu folosesc

    def test_arhiva_stricata_se_reface(self):
        self.ia(("", 10, self.P1)); open(self.c, "w").write("{"); self.assertEqual(self.v(), None); self.assertEqual(self.ia(("", 10, self.P1)), (1, 0)); self.assertEqual(self.v()[4], 1.4)

    def test_pastrarea(self):
        self.ia(("", 10, self.P1)); w.actualizeaza(now=ACUM + timedelta(days=w.ZILE + 1), get=cache({})); self.assertEqual(w.citeste(), {})


class Revenirea(Baza):
    """auditul: revenirea EUMETNET. Vederea se reface din cele două arhive, deci fiecare pas de mai jos este și o repornire"""
    def setUp(self):
        super().setUp(); self.ia(("", 10, mesaj(V=3.0, R=12.0, T=5.0, P=1.4, U=4.0)))

    def test_partiala(self):
        """EUMETNET revine fără rafală și ploaie: ale lui rămân, cele lipsă vin din WIS2, cu proveniență pe variabilă"""
        r = self.v([4, None, 6, 190, None, 4, None, None, None]); self.assertEqual(r, [4, 12.0, 6, 190, 1.4, 4, 12.0, None, None, "wis2:RPM"])
        self.assertEqual([w.din_wis2(r, q) for q in "VRTPUM"], [False, True, False, True, False, True])

    def test_succesiva(self):
        pasi = (([3, None, 5, 22.5, None, 4, None, None, None, buletin.MARK], [3.0, 12.0, 5.0, 20.0, 1.4, 4.0]), ([None, None, 6, None, None, 4, None, None, None], [3.0, 12.0, 6, 20.0, 1.4, 4]), ([4, None, 6, 190, None, 4, None, None, None], [4, 12.0, 6, 190, 1.4, 4]),
                ([4, 9, 6, 190, None, 4, 9, None, None], [4, 9, 6, 190, 1.4, 4]), ([4, 9, 6, 190, 1.0, 4, 9, None, None], [4, 9, 6, 190, 1.0, 4]))
        for x, asteptat in pasi:
            self.assertEqual(self.v(x)[:6], asteptat)
        self.assertEqual(self.v(pasi[-1][0]), pasi[-1][0]); self.assertEqual(self.v(pasi[1][0])[:6], pasi[1][1])      # totală: rândul EUMETNET neatins; din nou parțială: revin valorile WIS2

    def test_zero_masurat(self):
        r = self.v([0, 0, 0, None, 0.0, 0, 0, None, None]); self.assertEqual(r, [0, 0, 0, None, 0.0, 0, 0, None, None])      # 0 este o măsurătoare; direcția lipsă la calm nu se ia din altă sursă

    def test_corectie_dupa_revenirea_partiala(self):
        x = [4, None, 6, 190, None, 4, None, None, None]; self.v(x); self.ia(("", 10, b"-"), ("-1798126800.0", 190, mesaj(V=3.0, T=5.0, P=0.8))); r = self.v(x); self.assertEqual(r, [4, None, 6, 190, 0.8, 4, None, None, None, "wis2:P"])

    def test_24_de_ore_fara_pierderi_sau_dublari(self):
        """auditul: 24 h cu 1,4 mm din WIS2, apoi EUMETNET fără ploaie: suma rămâne; apoi zero măsurat: o înlocuiește. Orele deduse din cantitatea pe 3 h nu se adună a doua oară"""
        import obs_harti as o
        t0 = datetime(2026, 12, 24, tzinfo=timezone.utc); ore = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(1, 25)]; n = "WIGOS_0-20000-0-15310_%s0000.bufr4"
        w.actualizeaza(now=ACUM, get=cache({n % h.replace("-", ""): ("2026-12-25T03:00:00.000Z", mesaj(h=h, V=3.0, R=12.0, T=5.0, P=1.4 if h[-2:] == "07" else 0.1)) for h in ore})); os.path.join(self.d, "e.json")
        suma = lambda S: round(sum(w.vedere(S)[SID][h][4] for h in ore), 6)
        self.assertEqual(suma({SID: {}}), 3.7)
        e = lambda p: [4, None, 6, 190, p, 4, None, None, None]; S = {SID: {h: e(None) for h in ore}}; self.assertEqual(suma(S), 3.7)
        S[SID]["2026-12-24T07"] = e(0.0); self.assertEqual(suma(S), 2.3)
        S = {SID: {}}; prov = {}                                                                                       # EUMETNET revine cu orele 7 și 8 și cu totalul pe 3 ore la 09: ora 9 se deduce o singură dată
        o.ploaie_uneste(S[SID], {"2026-12-24T07": e(1.0), "2026-12-24T08": e(0.5), "2026-12-24T09": e((o.TREI_ORE, 1.7))}, prov); self.assertEqual(S[SID]["2026-12-24T09"][4], 0.2); self.assertEqual(suma(S), round(21 * .1 + 1.7, 6))
        S = {SID: {}}; o.ploaie_uneste(S[SID], {"2026-12-24T08": e(0.5), "2026-12-24T09": e((o.TREI_ORE, 1.7))}, {}); self.assertIsNone(S[SID]["2026-12-24T09"][4])            # ora 7 lipsește la EUMETNET: totalul pe 3 ore nu se amestecă cu ora din WIS2
        self.assertEqual(w.vedere(S)[SID]["2026-12-24T09"][4], 0.1); self.assertEqual(suma(S), round(3.7 - .1 + .5, 6))

    def test_conflictul_pe_3_ore(self):
        """ploaia EUMETNET contradictorie rămâne lipsă în arhiva oficială; hărțile folosesc ora măsurată din WIS2"""
        import obs_harti as o
        e = lambda p: [4, None, 6, 190, p, 4, None, None, None]; S = {SID: {}}; o.ploaie_uneste(S[SID], {"2026-12-24T10": e(1.0), "2026-12-24T11": e(1.0), H12: e((o.TREI_ORE, 0.0))}, {})
        self.assertIsNone(S[SID][H12][4]); self.assertEqual(w.vedere(S)[SID][H12][4], 1.4); self.assertIsNone(S[SID][H12][4])


class Izolarea(Baza):
    def test_evaluarea_nu_foloseste_wis2(self):
        """buletin.py și instabilitate.py nu știu de WIS2, evaluare.py îl ocolește; chiar și un rând al vederii, dat din greșeală, nu este numărat oficial"""
        d = os.path.dirname(os.path.abspath(__file__)); citit = lambda f: open(os.path.join(d, f), encoding="utf-8").read()
        for f in ("buletin.py", "instabilitate.py"):
            self.assertNotIn("wis2", citit(f))
        self.assertNotIn("import wis2", citit("evaluare.py"))
        import evaluare
        self.ia(("", 10, mesaj(V=3.0, R=12.0, T=5.0, P=1.4))); T = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)
        for x in (None, [4, None, 6, 190, None, 4, None, None, None]):
            r = {H12: self.v(x)}
            for v in "TWGP":
                self.assertIsNone(evaluare.obs_value(r, T, v))
            S = {SID: {H12: x} if x else {}}
            for v in "TWGP":
                self.assertEqual(evaluare.rec_valoare(S, {}, {}, SID, T, v), (6, "eumetnet_tarziu") if x and v == "T" else (14.4, "eumetnet_tarziu") if x and v == "W" else (None, None))

    def test_update_store(self):
        """arhiva EUMETNET se scrie fără să aștepte WIS2; o eroare WIS2 nu oprește produsul"""
        import obs_harti as o
        h = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1); hk = h.strftime("%Y-%m-%dT%H"); r = [4, None, 6, 190, None, 4, None, None, None]
        c = os.path.join(self.d, "arhiva.json"); json.dump({SID: {}}, open(c, "w")); open(os.path.join(self.d, "stations.js"), "w").write('window.OBS_ST={"st":[]};')
        with mock.patch.multiple(o, STORE=c, HERE=self.d, DATA=self.d, edr_all=lambda *a: ({SID: {hk: list(r)}}, 1), reparare=dict), mock.patch.object(buletin, "complete", lambda *a, **k: 0), mock.patch.object(w, "actualizeaza", side_effect=OSError("oprit")) as m:
            S = o.update_store(); m.assert_not_called(); self.assertIsNone(w.incearca()); m.assert_called_once()
        self.assertEqual(json.load(open(c)), S); self.assertEqual(S[SID], {hk: r})

    def test_fisierele_de_stare(self):
        """produsele cu WIS2 au fișierele lor; la oprire se citesc cele de bază, neatinse, iar la repornire nu se reia o stare mai veche decât cea de bază"""
        p = os.path.join(self.d, "stare.npz"); q = os.path.join(self.d, "wis2_stare.npz"); self.assertEqual((w.cale_stare(p), w.cale_stare(p, True)), (q, p))
        for f, t in ((p, 100), (q, 200)):
            open(f, "w").close(); os.utime(f, (t, t))
        self.assertEqual(w.cale_stare(p, True), q); w.sterge_starile(p); self.assertEqual((os.path.exists(p), w.cale_stare(p, True)), (True, p)); w.sterge_starile(p)
        for m in ("oprit", "arhiva"):
            with mock.patch.object(w, "MOD", m):
                self.assertEqual((w.cale_stare(p), w.cale_stare(p, True), w.cale_ora(self.d, "x")), (p, p, os.path.join(self.d, "ora_x.npz")))

    def test_radarul_invata_din_baza(self):
        """WIS2 schimbă numai intensitatea afișată: probabilitățile, reflectivitatea și valorile de bază rămân; la același factor nu se schimbă nimic"""
        import numpy as np
        import radar_galati as g
        F = lambda v: np.full(g.GLAT.shape, v, np.float32); prob = {("p", 30): F(40)}; C = {"rate": F(2)}
        for lag in (False, True):
            C = {"rate": F(2)}; nc = {"fc": [F(1)], "prob": prob, "fz": [F(20)], "lag": lag, "r0": C["rate"]}
            with mock.patch.object(g, "yw_factor", lambda now, produse=False: (F(.25 if produse else .5), "h", 5, 1)), mock.patch.object(g, "nowcast_lag", lambda nc, C: {"fc": [C["rate"] / 2], "p": None}):
                C, nc, _, y, b = g.afisare_wis2(C, nc, None, (F(.5), "h", 3, 1), ACUM)
            self.assertEqual((C["rate"].max(), nc["fc"][0].max(), b["rate"].min(), b["fc"][0].min(), y[2]), (1, .5, 2, 1, 5)); self.assertIs(nc["prob"], prob); self.assertEqual(nc["fz"][0].max(), 20)
        with mock.patch.object(g, "yw_factor", lambda now, produse=False: (F(.5), "h", 3, 1)):
            self.assertIsNone(g.afisare_wis2(C, nc, None, (F(.5), "h", 3, 1), ACUM)[4])

    def test_corectia_afisata_este_totul_sau_nimic(self):
        """o excepție injectată la fiecare linie executată de afisare_wis2 și factor_afisat, prin chiar blocul din main(): rămân obiectele și valorile de bază, nemarcate"""
        import inspect
        import sys
        import textwrap
        import numpy as np
        import radar_galati as g
        sursa = inspect.getsource(g.main); i = sursa.index("    baza = None\n    if wis2.MOD"); bloc = compile(textwrap.dedent(sursa[i:sursa.index("\n    try:  ", i)]), "main", "exec")
        F = lambda v: np.full(g.GLAT.shape, v, np.float32); f = lambda v: np.full(g.GLAT[g.PSL].shape, v, np.float32); n = 0
        coduri = {g.afisare_wis2.__code__, g.factor_afisat.__code__}; coduri |= {c for x in list(coduri) for c in x.co_consts if inspect.iscode(c)}

        def ruleaza(la, lag, ce):
            C = {"rate": F(2), "Z": F(30)}; nc = {"fc": [F(1), F(3)], "prob": {}, "fz": [], "lag": lag, "r0": C["rate"]}; ext = {"f": {150: f(4), 180: f(5)}, "C": {10: f(6)}, "w": {}}; yw = (F(.5), "h", 3, 1)
            inainte = [(d, dict(d), {k: list(x) if isinstance(x, list) else dict(x) if isinstance(x, dict) else x for k, x in d.items()}) for d in (C, nc, ext)]; L = [0]

            def urma(fr, ev, arg):
                if fr.f_code in coduri:
                    if ev == ce:
                        L[0] += 1
                        if L[0] == la:
                            raise MemoryError("injectat la %d" % fr.f_lineno)
                    return urma
            N = {**vars(g), "C": C, "nc": nc, "ext": ext, "yw": yw, "now": ACUM, "m": "x", "t": ACUM}; v = sys.gettrace(); sys.settrace(urma)
            try:
                exec(bloc, N)
            finally:
                sys.settrace(v)
            for (d, d0, adanc) in inainte:              # argumentele nu sunt atinse niciodată, nici la reușită
                self.assertEqual(d.keys(), d0.keys()); self.assertTrue(all(d[k] is d0[k] for k in d)); self.assertTrue(all(len(d[k]) == len(x) and all(a is b for a, b in zip(d[k] if isinstance(x, list) else d[k].values(), x if isinstance(x, list) else x.values())) for k, x in adanc.items() if isinstance(x, (list, dict))))
            self.assertEqual((C["rate"].max(), nc["fc"][1].max(), ext["f"][180].min(), ext["C"][10].min()), (2, 3, 5, 6)); return (C, nc, ext, yw), N, L[0]
        with mock.patch.object(g, "yw_factor", lambda now, produse=False: (F(.25), "h", 5, 1)), mock.patch.object(g, "nowcast_lag", lambda nc, C: {"fc": [C["rate"] / 2, C["rate"]]}), mock.patch.object(g, "mg_write", lambda *a: None), self.assertLogs(g.log, "WARNING"):
            for lag in (False, True):
                for ce in ("line", "return"):
                    _, N, tot = ruleaza(0, lag, ce); self.assertIsNotNone(N["baza"]); self.assertEqual((N["C"]["rate"].max(), N["ext"]["f"][180].max(), N["ext"]["C"][10].max(), N["yw"][2]), (1, 2.5, 3, 5)); self.assertGreater(tot, 2)
                    for la in range(1, tot + 1):
                        O, N, _ = ruleaza(la, lag, ce); n += 1; self.assertIsNone(N["baza"], la); self.assertTrue(all(N[k] is x for k, x in zip(("C", "nc", "ext", "yw"), O)), la)
        self.assertGreater(n, 40)

    def test_oprirea_fara_volum_nou(self):
        """la prima rulare după oprire, fără nicio imagine nouă: cadrele cu WIS2 dispar din stare și de pe disc, iar pagina 0–8 h revine la varianta de bază a aceluiași moment"""
        import radar_galati as g
        O, C = os.path.join(self.d, "radar"), os.path.join(self.d, "cache"); os.makedirs(O); os.makedirs(C); sp = os.path.join(O, "frames.json"); js = lambda k: "window.MERGE=" + json.dumps(k) + ";\n"; scrie = lambda *p, t="": open(os.path.join(*p), "w").write(t)
        K = [("202612241200", False), ("202612241205", True), ("202612241210", True)]; st = {"format": 2, "frames": [{"key": k, **({"wis2": True} if w_ else {})} for k, w_ in K]}; json.dump(st, open(sp, "w")); scrie(O, "frames.js", t="window.RADAR_STATE=" + json.dumps(st) + ";\n")
        for k, _ in K:
            for x in ("C", "N", "MED"):
                scrie(O, "%s_%s.dat" % (k, x))
        scrie(O, "mg_index.js", t=js({"key": "202612241200", "wis2": True})); scrie(O, "mg_ultima.dat", t="wis2"); scrie(C, "wis2_baza_mg_index.js", t=js({"key": "202612241200"})); scrie(C, "wis2_baza_mg_ultima.dat", t="baza")
        with mock.patch.multiple(g, OUT=O, CACHE=C):
            scrie(C, "wis2_baza_mg.sha256", t=g.mg_suma(C, "wis2_baza_"))
            for _ in range(2):                         # a doua oară nu mai are ce schimba
                g.scoate_wis2(st, sp); self.assertEqual([f["key"] for f in st["frames"]], ["202612241200"]); self.assertEqual(json.load(open(sp)), st); self.assertEqual(json.loads(open(os.path.join(O, "frames.js")).read().split("=", 1)[1].rstrip().rstrip(";")), st)
                self.assertEqual(sorted(x for x in os.listdir(O) if x[0] == "2"), ["202612241200_%s.dat" % x for x in ("C", "MED", "N")]); self.assertEqual(open(os.path.join(O, "mg_ultima.dat")).read(), "baza"); self.assertTrue(g.mg_de_baza(O, "202612241200"))
            os.utime(sp, (1, 1)); g.scoate_wis2(st, sp); self.assertEqual(os.path.getmtime(sp), 1, "fără urme WIS2 nu se scrie nimic")
        import inspect
        self.assertIn("if wis2.MOD != \"produse\":", (m := inspect.getsource(g.main))); self.assertLess(m.index("scoate_wis2(state, state_p)"), m.index("ready = ["), "înainte de a ști dacă există volume noi")

    def pagina_0_8h(self):
        """(modulul, dosarele, scrie(valoare, cu_wis2), stare() → (mm/h, marcat WIS2) sau None fără pagină)"""
        import numpy as np
        import radar_galati as g
        O, C = os.path.join(self.d, "radar"), os.path.join(self.d, "cache"); os.makedirs(O); os.makedirs(C); p = mock.patch.multiple(g, PH=4, PW=4); p.start(); self.addCleanup(p.stop); f = lambda v: np.full((g.PH, g.PW), v, np.float32)

        def scrie(v, cu):
            L = list(g.SM_NCL) + list(range(150, 481, 30)); g.mg_write("202612241200", ACUM, {"mg": True, "f": {k: f(v) for k in L}, "w": {}, "wl": {}, "run": "x"}, None, None, cu)

        def stare():
            d, i = (os.path.join(O, x) for x in g.MG_FIS)
            if not os.path.exists(i):
                return None
            v = None
            if os.path.exists(d):
                x = gzip.decompress(open(d, "rb").read()); n = int.from_bytes(x[4:8], "little"); v = int.from_bytes(x[8 + n:10 + n], "little") / 100
            return v, bool(json.loads(open(i, encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";")).get("wis2"))
        return g, O, C, scrie, stare

    def injecteaza(self, functii, fa, la):
        """rulează fa() cu o eroare la a la-a linie executată din funcții → dacă linia a existat"""
        import sys
        coduri = {x.__code__ for x in functii}; L = [0]; v = sys.gettrace()

        def urma(fr, ev, arg):
            if fr.f_code in coduri:
                if ev == "line":
                    L[0] += 1
                    if L[0] == la:
                        raise OSError("injectat la %d" % fr.f_lineno)
                return urma
        sys.settrace(urma)
        try:
            fa()
        except OSError as e:
            if "injectat" not in str(e):
                raise
        finally:
            sys.settrace(v)
        return L[0] >= la

    def test_pagina_0_8h_nu_ramane_cu_valori_wis2_nemarcate(self):
        """eroare la fiecare linie a scrierii, a copiei de bază și a opririi: niciodată 9 mm/h (WIS2) fără marcaj, iar după oprire rămâne 1 mm/h (baza) sau nicio pagină"""
        g, O, C, scrie, stare = self.pagina_0_8h(); st = {"frames": []}; n = 0; vazut = set()

        def curat():
            for d in (O, C):
                for x in os.listdir(d):
                    os.remove(os.path.join(d, x))

        def verifica(la):
            x = stare(); vazut.add(x); self.assertIn(x, (None, (1.0, False), (1.0, True), (9.0, True), (None, True)), la); g.scoate_wis2(st, ""); self.assertIn(stare(), (None, (1.0, False)), la); return stare()
        with mock.patch.multiple(g, OUT=O, CACHE=C):
            for dinainte in (False, True):             # înainte: nicio pagină, sau una cu WIS2
                for pas in range(4):
                    la = 0
                    while True:
                        curat(); la += 1
                        if dinainte:
                            scrie(9, True)
                        P = [(lambda: scrie(1, False), [g.mg_write]), (g.mg_pastreaza, [g.mg_pastreaza, g.mg_suma]), (lambda: scrie(9, True), [g.mg_write]), (lambda: g.scoate_wis2(st, ""), [g.scoate_wis2, g.mg_copie_buna, g.mg_suma])]
                        for fa, _ in P[:pas]:
                            fa()
                        er = self.injecteaza(P[pas][1], P[pas][0], la); r = verifica((dinainte, pas, la)); n += er
                        if pas > 1:
                            self.assertEqual(r, (1.0, False), "copia de bază este întreagă")
                        if not er:
                            break
        self.assertGreater(n, 150); self.assertIn((9.0, True), vazut)

    def test_oprirea_fara_copie_de_baza_intreaga(self):
        """copia de bază lipsă, incompletă, trunchiată, amestecată sau ea însăși cu WIS2: pagina cu WIS2 dispare, fără eroare; următoarea prognoză o reface"""
        g, O, C, scrie, stare = self.pagina_0_8h(); c = lambda x: os.path.join(C, x); D, I, S = c("wis2_baza_mg_ultima.dat"), c("wis2_baza_mg_index.js"), c("wis2_baza_mg.sha256")
        rau = {"tot": lambda: [os.remove(x) for x in (D, I, S)], "datele": lambda: os.remove(D), "indexul": lambda: os.remove(I), "amprenta": lambda: os.remove(S), "date trunchiate": lambda: os.truncate(D, 20), "date goale": lambda: os.truncate(D, 0),
               "index trunchiat": lambda: os.truncate(I, 20), "date din altă copie": lambda: shutil.copyfile(os.path.join(O, g.MG_FIS[0]), D), "index cu WIS2": lambda: shutil.copyfile(os.path.join(O, g.MG_FIS[1]), I)}
        with mock.patch.multiple(g, OUT=O, CACHE=C):
            for k, f in {"nimic": lambda: None, **rau}.items():
                scrie(1, False); g.mg_pastreaza(); scrie(9, True); self.assertEqual(stare(), (9.0, True)); f()
                for _ in range(2):
                    g.scoate_wis2({"frames": []}, ""); self.assertEqual(stare(), None if k in rau else (1.0, False), k); self.assertEqual(sorted(os.listdir(O)), [] if k in rau else sorted(g.MG_FIS), k)
                scrie(1, False); self.assertEqual(stare(), (1.0, False))

    def test_rezerva_radarului_nu_ia_harta_cu_wis2(self):
        """wx_analysis (rezerva temperaturii și rafalei) citește harta observațiilor numai dacă nu folosește WIS2"""
        import radar_galati as g
        os.makedirs(os.path.join(self.d, "data")); m = {"hours": [], "run": "2026122400", "grid": {"lat0": 43, "lon0": 20, "dlat": .1, "dlon": .1}}
        with mock.patch.object(g, "HERE", self.d), mock.patch.object(g, "json", mock.Mock(wraps=json)) as j:
            for x, n in (({}, False), ({"wis2": True}, True)):
                open(os.path.join(self.d, "data", "meta.js"), "w").write("window.ALARO_META=" + json.dumps({**m, **x, **({"hours": [5]} if n else {})}) + ";\n"); self.assertIsNone(g.wx_analysis())      # ora 5 nu are fișier: fără marcaj citit la timp, ar da eroare
            open(os.path.join(self.d, "data", "meta.js"), "w").write("window.ALARO_META=" + json.dumps({**m, "hours": [5]}) + ";\n"); self.assertRaises(FileNotFoundError, g.wx_analysis)

    def test_analiza_orara_distinge_distributia(self):
        """două distribuții diferite ale ploii, cu același număr de stații și aceleași sume. Cu WIS2, analiza păstrată a uneia nu este dată pentru cealaltă, nici din fișierul de bază"""
        import numpy as np
        import obs_harti as o
        r = np.random.default_rng(3); lon, lat = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); R = np.full(o.GLON.shape, 1.0, np.float32); G1 = np.zeros(40); G1[:10] = 2.0; G2 = G1[::-1].copy(); T = np.full(40, 8.0)
        with mock.patch.object(o, "RES_DIR", self.d):
            b1 = o.hourly_qpe(R, lon, lat, G1, "2026-12-24T12", T=T, baza=True)[0]; b2 = o.hourly_qpe(R, lon, lat, G2, "2026-12-24T12", T=T, baza=True)[0]; self.assertFalse(np.allclose(b1, b2, equal_nan=True))
            w2 = o.hourly_qpe(R, lon, lat, G2, "2026-12-24T12", T=T)[0]; w1 = o.hourly_qpe(R, lon, lat, G1, "2026-12-24T12", T=T)[0]; self.assertFalse(np.allclose(w1, w2, equal_nan=True)); self.assertTrue(np.array_equal(w1, b1, equal_nan=True))
            with mock.patch.object(o, "Kriging", side_effect=AssertionError("recalculat")):
                self.assertTrue(np.array_equal(o.hourly_qpe(R, lon, lat, G1, "2026-12-24T12", T=T)[0], w1, equal_nan=True)); self.assertRaises(AssertionError, o.hourly_qpe, R, lon, lat, G2, "2026-12-24T12", T=T)

    def test_analiza_orara_invechita_dispare(self):
        """pluviometrele valide scad de la 40 la 11, sau recalcularea ori salvarea eșuează: analiza WIS2 veche nu mai corectează radarul; cea de bază rămâne neatinsă"""
        import numpy as np
        import obs_harti as o
        import radar_galati as g
        r = np.random.default_rng(3); lon, lat = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); R = np.full(o.GLON.shape, 1.0, np.float32); G = np.full(40, .5); T = np.full(40, 8.0); K = "2026-12-24T12"; G11 = np.where(np.arange(40) < 11, G, np.nan)
        a = np.ones(g.GLAT.shape, np.float32); q = os.path.join(self.d, "wis2_ora_2026122412.npz"); p = os.path.join(self.d, "ora_2026122412.npz"); radar = lambda: float(np.nanmedian(g.adjust_hour_1km(a, "2026122412")[0]))
        with mock.patch.object(o, "RES_DIR", self.d), mock.patch.object(g, "RES", self.d):
            for caz in ("11 pluviometre", "recalcularea", "salvarea"):
                o.hourly_qpe(R, lon, lat, G, K, T=T); self.assertAlmostEqual(radar(), .5, 2)
                if caz == "11 pluviometre":
                    self.assertIsNone(o.hourly_qpe(R, lon, lat, G11, K, T=T))
                elif caz == "recalcularea":
                    with mock.patch.object(o, "Kriging", side_effect=ValueError):
                        self.assertRaises(ValueError, o.hourly_qpe, R, lon, lat, G * 3, K, T=T)
                else:
                    with mock.patch.object(o.np, "savez_compressed", side_effect=OSError):
                        self.assertIsNotNone(o.hourly_qpe(R, lon, lat, G * 3, K, T=T))
                self.assertFalse(os.path.exists(q), caz); self.assertEqual(radar(), 1.0, caz)
            o.hourly_qpe(R, lon, lat, G * 2, K, T=T, baza=True); x = open(p, "rb").read(); o.hourly_qpe(R, lon, lat, G, K, T=T); o.hourly_qpe(R, lon, lat, G11, K, T=T); self.assertEqual((os.path.exists(q), open(p, "rb").read()), (False, x)); o.hourly_qpe(R, lon, lat, G11, K, T=T, baza=True); self.assertEqual(open(p, "rb").read(), x, "arhiva de bază: comportamentul din main")

    def test_inundatiile_dupa_oprire(self):
        """pagina viiturilor calculată cu WIS2 nu rămâne publicată fiindcă ploaia prognozată e veche: se reface o dată din ploaia de bază, nu din cea cu WIS2"""
        import numpy as np
        import inundatii_tara as it
        fl, ix = os.path.join(self.d, "flux.npz"), os.path.join(self.d, "index.js"); vechi = ACUM - timedelta(hours=9)
        class Calcul(Exception):
            pass
        for mod, pag, flux, calculeaza in (("oprit", False, False, False), ("oprit", True, False, True), ("oprit", True, True, False), ("arhiva", True, False, True), ("produse", True, True, False)):
            np.savez(fl, **({"wis2": True} if flux else {})); open(ix, "w").write("window.INUNDT=" + json.dumps({"wis2": True} if pag else {}) + ";\n")
            with self.subTest((mod, pag, flux)), mock.patch.multiple(it, FLUX=fl, OUT=self.d, read_flux=lambda: (vechi, [], [(vechi, 0)], "", []), HidroTara=mock.Mock(side_effect=Calcul)), mock.patch.object(w, "MOD", mod):
                self.assertRaises(Calcul, it.main) if calculeaza else self.assertIsNone(it.main())

    def test_captura_stricata(self):
        """fișierul de bază al radarului sau captura drumurilor: lipsă, trunchiat, cu un octet schimbat, incomplet sau de la altă rulare. Nimic nu se reține, nimic nu se întrerupe"""
        import numpy as np
        import evaluare as e
        import drumuri as dr
        n = 2 * e.HALF + 1; P = lambda **k: dr.pack([(a, np.full((n, n), v, float), 100) for a, v in k.items()], n, n); js = lambda k: ("window.X=" + json.dumps(k) + ";").encode(); f = {"f%d" % k: 9 for k in range(10, 121, 10)}
        L = [{"t": "2026-12-24T%02d:00Z" % h, "f": "d_%d.dat" % h} for h in (12, 13, 14)]; bun = P(ta=1, u=1, g=1, rain=1, snow=0); Lb = [dict(x, sha256=hashlib.sha256(bun).hexdigest()) for x in L]; rb = P(rate=1, **{k: 1 for k in f}); schimbat = lambda b: b[:len(b) // 2] + bytes([b[len(b) // 2] ^ 255]) + b[len(b) // 2 + 1:]
        baza = {"radar/frames.js": js({"frames": [{"key": "202612241200", "t": "2026-12-24T12:00Z", "nowcast": True, "wis2": True}]}), "radar/202612241200_N.dat": P(**f), "radar/202612241200_C.dat": P(rate=9), "drumuri/index.js": js({"updated": "u1", "wis2": True, "leads": L}),
                "radar_cache/wis2_baza_202612241200.dat": rb, "drumuri_date/wis2_captura/index.js": js({"updated": "u1", "leads": Lb}), **{"drumuri_date/wis2_captura/" + x["f"]: bun for x in L}, **{"drumuri/" + x["f"]: P(ta=9, u=9, g=9, rain=9, snow=0) for x in L}}
        R, D = "radar_cache/wis2_baza_202612241200.dat", "drumuri_date/wis2_captura/"
        for nume, schimb, vrut in (("întregi", {}, {"radar", "drumuri"}), ("radar lipsă", {R: None}, {"drumuri"}), ("radar trunchiat", {R: rb[:-20]}, {"drumuri"}), ("radar gol", {R: b""}, {"drumuri"}), ("radar schimbat", {R: schimbat(rb)}, {"drumuri"}),
                                   ("radar fără un termen", {R: P(rate=1, **{k: 1 for k in list(f)[:-1]})}, {"drumuri"}), ("radar fără acum", {R: P(**{k: 1 for k in f})}, {"drumuri"}), ("cuprins lipsă", {D + "index.js": None}, {"radar"}), ("cuprins trunchiat", {D + "index.js": js({"updated": "u1", "leads": Lb})[:-30]}, {"radar"}),
                                   ("cuprins vechi", {D + "index.js": js({"updated": "u0", "leads": Lb})}, {"radar"}), ("cuprins fără un termen", {D + "index.js": js({"updated": "u1", "leads": Lb[:2]})}, {"radar"}), ("termen lipsă", {D + "d_13.dat": None}, {"radar"}), ("termen trunchiat", {D + "d_13.dat": bun[:-9]}, {"radar"}),
                                   ("termen de la altă rulare", {D + "d_13.dat": P(ta=2, u=1, g=1, rain=1, snow=0)}, {"radar"})):
            with tempfile.TemporaryDirectory() as d, self.subTest(nume):
                for p, b in {**baza, **schimb}.items():
                    if b is not None:
                        os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True); open(os.path.join(d, p), "wb").write(b)
                os.makedirs(os.path.join(d, "ev")); S = []
                with mock.patch.multiple(e, HERE=d, ED=os.path.join(d, "ev"), save_pending=lambda *a: S.append(a), cells_radar=lambda *a: (np.array([5]), np.array([5]))):
                    e.capture_radar(["a"], np.array([28.0]), np.array([45.4])); e.capture_drumuri(["a"], np.array([28.0]), np.array([45.4]))
                self.assertEqual({x[0] for x in S}, vrut); self.assertTrue(all(np.nanmax(y) < 5 for x in S for y in x[6].values() if np.isfinite(y).any()))
                self.assertEqual(set(os.listdir(os.path.join(d, "ev"))), {"capturat_%s.txt" % x for x in vrut})      # ce nu s-a reținut nu e marcat ca reținut

    def test_prognoza_evaluata_este_cea_de_baza(self):
        """un cadru radar sau o prognoză de drum cu WIS2 nu intră în evaluare; intră valorile fără WIS2 sau, dacă lipsesc, nimic"""
        import numpy as np
        import evaluare as e
        import drumuri as dr
        cadru = {"key": "202612241200", "t": "2026-12-24T12:00Z", "nowcast": True, "wis2": True}; n = 2 * e.HALF + 1; G = lambda v: np.full((n, n), v, float)
        for x in ("radar", "radar_cache", "drumuri", "drumuri_date/wis2_captura", "ev"):
            os.makedirs(os.path.join(self.d, x))
        scrie = lambda f, t: open(os.path.join(self.d, f), "wb").write(t if isinstance(t, bytes) else t.encode())
        P = lambda **k: dr.pack([(a, G(v), 100) for a, v in k.items()], n, n); js = lambda k: "window.X=" + json.dumps(k) + ";"
        scrie("radar/frames.js", js({"frames": [cadru]})); scrie("radar/202612241200_N.dat", P(**{"f%d" % k: 9 for k in range(10, 121, 10)})); scrie("radar/202612241200_C.dat", P(rate=9))
        L = [{"t": "2026-12-24T%02d:00Z" % h, "f": "d_%d.dat" % h} for h in (12, 13)]; scrie("drumuri/index.js", js({"updated": "u1", "wis2": True, "leads": L}))
        for x in L:
            scrie("drumuri/" + x["f"], P(ta=9, u=9, g=9, rain=9, snow=0)); scrie("drumuri_date/wis2_captura/" + x["f"], P(ta=1, u=1, g=1, rain=1, snow=0))
        S = []; lon, lat = np.array([28.0]), np.array([45.4])
        with mock.patch.multiple(e, HERE=self.d, ED=os.path.join(self.d, "ev"), save_pending=lambda *a: S.append(a), cells_radar=lambda *a: (np.array([5]), np.array([5]))):
            e.capture_radar(["a"], lon, lat); e.capture_drumuri(["a"], lon, lat); self.assertEqual(S, [])
            scrie("radar_cache/wis2_baza_202612241200.dat", P(rate=1, **{"f%d" % k: 1 for k in range(10, 121, 10)})); scrie("drumuri_date/wis2_captura/index.js", js({"updated": "u1", "leads": [dict(x, sha256=hashlib.sha256(open(os.path.join(self.d, "drumuri_date/wis2_captura", x["f"]), "rb").read()).hexdigest()) for x in L]}))
            e.capture_radar(["a"], lon, lat); e.capture_drumuri(["a"], lon, lat)
        self.assertEqual([x[0] for x in S], ["radar", "drumuri"])
        for x in S:
            for v, y in x[6].items():
                y = y[np.isfinite(y)]; self.assertTrue(set(np.round(y, 3)) <= {1.0, 3.6}, (x[0], v, y))
            self.assertTrue(np.isfinite(x[6]["P"]).any())

    def test_sursa_afisata(self):
        import drumuri
        import obs_harti as o
        self.ia(("", 10, mesaj(V=3.0, R=12.0, T=5.0, P=1.4))); T = datetime(2026, 12, 24, 12, tzinfo=timezone.utc)
        for x, a, b in ((None, "statii-wis2", "wis2"), ([4, None, 6, 190, None, 4, None, None, None], "statii", "eumetnet")):
            S = w.vedere({SID: {H12: x} if x else {}}); self.assertEqual((o.hour_src([S[SID][H12]]), drumuri.an_src(S, T)), (a, b))


if __name__ == "__main__":
    unittest.main()
