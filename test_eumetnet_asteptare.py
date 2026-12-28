"""Lista stațiilor EUMETNET are un termen total pe adresă. Servere locale adevărate, prin funcția http neschimbată; limitele sunt micșorate de 20 de ori
(20 s → 1 s). Pentru recuperare și proveniență se trece prin update_store, cu arhiva pe disc."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import buletin
import obs_harti as o
from test_eumetnet_rezerva import IDS, Retea, cov, ore, toate

LISTA = json.dumps({"features": [{"id": "0-20000-0-15310", "geometry": {"type": "Point", "coordinates": [28.0, 45.4]}}]}).encode()
LIM = 1.0; MARJA = .35                                 # cât poate întârzia trezirea firului pe o mașină încărcată
deschide = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class Server:
    """purtare(numărul cererii) → „tace”, „închide”, „picură” (antet, apoi câte un octet), „picură antetul”, un cod HTTP, „bine” sau secundele de
       așteptare dinaintea unui răspuns bun"""
    def __init__(self, purtare):
        self.n = 0; self.gata = threading.Event(); eu = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                eu.n += 1; p = purtare(eu.n)
                try:
                    if p == "tace":
                        eu.gata.wait(20); return
                    if p == "închide":
                        self.connection.close(); return
                    if p in ("picură", "picură antetul"):
                        A = b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n" % len(LISTA); T = A + LISTA
                        if p == "picură":
                            self.wfile.write(A); T = LISTA
                        for k in range(len(T)):
                            self.wfile.write(T[k:k + 1]); self.wfile.flush()
                            if eu.gata.wait(.05):
                                return
                        return
                    if isinstance(p, float):
                        eu.gata.wait(p); p = "bine"
                    self.send_response(200 if p == "bine" else p); self.end_headers(); self.wfile.write(LISTA if p == "bine" else b"")
                except OSError:
                    pass

            def log_message(self, *a):
                pass
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H); self.s.daemon_threads = True; threading.Thread(target=self.s.serve_forever, daemon=True).start(); self.url = "http://127.0.0.1:%d" % self.s.server_port

    def inchide(self):
        self.gata.set(); self.s.shutdown(); self.s.server_close()


class Termen(unittest.TestCase):
    """termenul scurt; încercarea lungă nu este încă scadentă"""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); p = mock.patch.object(o, "HERE", d.name); p.start(); self.addCleanup(p.stop)
        o.edr_stare({"lente": {}, "directe": [], "esecuri": 1, "urmatoarea": (o.datetime.now(o.timezone.utc) + o.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")})

    def cere(self, a, b=lambda n: 404):
        A, B = Server(a), Server(b); self.addCleanup(A.inchide); self.addCleanup(B.inchide)
        with mock.patch.multiple(o, EDR=A.url, EDR2=B.url, EDR_LISTA_S=LIM, EDR_REPEDE_S=.25, EDR_PAUZA_S=.15), mock.patch.object(urllib.request, "urlopen", deschide), mock.patch.object(o, "edr_read", return_value=({}, 0)) as c, self.assertLogs("obs", "INFO") as w:
            t = time.monotonic(); r = o.edr_all(); self.t = time.monotonic() - t
        self.n = (A.n, B.n); self.citite = c.call_count; self.j = "\n".join(w.output); return r[1]

    def test_ambele_tac(self):
        self.assertEqual(self.cere(lambda n: "tace", lambda n: "tace"), 0); self.assertEqual((self.n, self.citite), ((1, 1), 0)); self.assertLess(self.t, 2 * LIM + MARJA)

    def test_raspuns_fragmentat(self):
        for p in ("picură", "picură antetul"):
            with self.subTest(p):
                self.assertEqual(self.cere(lambda n: p, lambda n: p), 0); self.assertLess(self.t, 2 * LIM + MARJA); self.assertGreater(self.t, 2 * LIM - .05); self.assertIn("nu a venit întreagă", self.j)

    def test_fragmentat_apoi_a_doua_adresa(self):
        self.assertEqual(self.cere(lambda n: "picură", lambda n: "bine"), 1); self.assertLess(self.t, LIM + MARJA)

    def test_eroare_rapida_apoi_blocat(self):
        for p in ("tace", "picură"):
            for e in ("închide", 503):
                with self.subTest(p=p, e=e):
                    self.assertEqual(self.cere(lambda n: e if n == 1 else p), 0); self.assertEqual(self.n, (2, 1)); self.assertLess(self.t, LIM + MARJA)

    def test_raspuns_aproape_de_limita(self):
        self.assertEqual(self.cere(lambda n: .85 * LIM), 1); self.assertEqual(self.n, (1, 0))                # 17 s din 20
        self.assertEqual(self.cere(lambda n: 503 if n == 1 else .6 * LIM), 1); self.assertEqual(self.n, (2, 0))      # eroare, pauză, răspuns la 15 s din 20

    def test_raspuns_dupa_limita(self):
        """la termenul scurt, lista bună venită prea târziu nu se folosește; o recuperează încercarea lungă (clasa Lunga)"""
        self.assertEqual(self.cere(lambda n: 1.2 * LIM, lambda n: "tace"), 0); self.assertEqual(self.citite, 0); self.assertLess(self.t, 2 * LIM + MARJA)

    def test_eroare_trecatoare_se_repeta(self):
        for e in ("închide", 503):
            self.assertEqual(self.cere(lambda n: "bine" if n == 2 else e), 1); self.assertEqual(self.n, (2, 0))

    def test_404_nu_se_repeta(self):
        self.assertEqual(self.cere(lambda n: 404), 0); self.assertEqual(self.n, (1, 1))

    def test_bine_o_singura_cerere(self):
        self.assertEqual(self.cere(lambda n: "bine"), 1); self.assertEqual(self.n, (1, 0))

    def test_firul_abandonat_nu_tine_programul(self):
        S = Server(lambda n: "picură"); self.addCleanup(S.inchide); t = time.monotonic()
        x = subprocess.run([sys.executable, "-c", "import obs_harti as o\no.EDR_LISTA_S = .5\ntry:\n    o.edr_ids(%r)\nexcept TimeoutError as e:\n    print('expirat', e)" % S.url], capture_output=True, text=True, timeout=60, env={**os.environ, "no_proxy": "*"}, cwd=os.path.dirname(os.path.abspath(o.__file__)))
        self.assertEqual(x.returncode, 0, x.stderr); self.assertIn("expirat", x.stdout); durata = time.monotonic() - t; S.gata.set(); self.assertLess(durata, 5)

    def test_valorile_din_productie(self):
        self.assertEqual((o.EDR_LISTA_S, o.EDR_REPEDE_S, o.EDR_PAUZA_S), (20, 5, 3))


class Lunga(unittest.TestCase):
    """auditul PR #42: un serviciu bun, dar mai lent de 20 s, nu se pierde. Limite de 40 de ori mai mici: 20 s → 0,5; 60 s → 1,5; un răspuns la 22–50 s → 0,55–1,25"""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.t0 = o.datetime(2026, 12, 28, 6, tzinfo=o.timezone.utc)
        p = mock.patch.object(o, "HERE", d.name); p.start(); self.addCleanup(p.stop)

    def stare(self):
        """fișierul brut: adresele serverelor de test sunt „cunoscute” numai în timpul rulării"""
        with open(os.path.join(o.HERE, "drumuri_date", "eumetnet_stare.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def servere(self, a, b):
        self.A, self.B = Server(a), Server(b); self.addCleanup(self.A.inchide); self.addCleanup(self.B.inchide)

    def cere(self, ore):
        self.A.n = self.B.n = 0
        with mock.patch.multiple(o, EDR=self.A.url, EDR2=self.B.url, EDR_LISTA_S=.5, EDR_LUNG_S=1.5, EDR_REPEDE_S=.12, EDR_PAUZA_S=.07), mock.patch.object(urllib.request, "urlopen", deschide), self.assertLogs("obs", "INFO") as w:
            o.log.info("start"); t = time.monotonic(); r = o.edr_liste(self.t0 + o.timedelta(hours=ore)); self.t = time.monotonic() - t
        self.j = "\n".join(w.output); return len(r[0]), r[1]

    def test_lent_de_fiecare_data(self):
        """ambele adrese răspund bine, dar mereu în 22–50 s: prima rulare le citește prin încercarea lungă, următoarele direct, ca pe main"""
        for s in (.55, .9, 1.25):
            with self.subTest(s):
                if os.path.isdir(os.path.join(o.HERE, "drumuri_date")):
                    o.edr_stare({"lente": {}, "directe": [], "esecuri": 0, "urmatoarea": ""})
                self.servere(lambda n: s, lambda n: s); self.assertEqual(self.cere(0), (1, self.A.url)); self.assertIn("încercarea lungă", self.j); self.assertLess(self.t, 2 * .5 + 1.5 + MARJA)
                for h in (.5, 1, 1.5, 2):
                    self.assertEqual(self.cere(h), (1, self.A.url)); self.assertEqual((self.A.n, self.B.n), (1, 0)); self.assertLess(self.t, 1.5 + MARJA)

    def test_oprite(self):
        """pană ca pe 27.12: încercarea lungă costă numai la 1, 2, 3, 3… ore; în rest, două termene scurte"""
        self.servere(lambda n: "tace", lambda n: "tace"); lungi = []
        for k in range(0, 21):
            h = k / 2; self.assertEqual(self.cere(h), (0, None)); lung = self.t > 2 * .5 + .7; self.assertLess(self.t, 2 * .5 + (1.5 if lung else 0) + MARJA)
            if lung:
                lungi.append(h)
        self.assertEqual(lungi, [0, 1, 3, 6, 9])

    def test_revine_lent_dupa_pana(self):
        """pană, apoi serviciu lent: se recuperează la cel mult 3 h, cu mult sub cele 24 h ale serviciului"""
        self.p = "tace"; self.servere(lambda n: self.p, lambda n: "tace")
        for h in (0, 1, 3, 6):
            self.assertEqual(self.cere(h)[0], 0)
        self.p = .9; r = [h for h in (6.5, 7, 7.5, 8, 8.5, 9) if self.cere(h)[0]]; self.assertEqual(r, [9])

    def test_a_doua_rapida_dar_incompleta(self):
        """a doua adresă răspunde repede cu mai puține stații, prima este bună, dar lentă: rămâne adresa principală și se unesc stațiile"""
        self.servere(lambda n: .9, lambda n: "bine")
        with mock.patch.object(o, "edr_ids", wraps=o.edr_ids) as f:
            def alta(b, *t):
                x = f._mock_wraps(b, *t); return {"0-20000-0-15001": None} if b == o.EDR2 else x
            f.side_effect = alta; n, b = self.cere(0)
        self.assertEqual((n, b), (2, self.A.url)); self.assertEqual(self.cere(.5)[1], self.A.url); self.assertEqual(self.B.n, 0)

    def test_redevine_rapida(self):
        self.p = .9; self.servere(lambda n: self.p, lambda n: "tace"); self.cere(0); self.assertIn(self.A.url, self.stare()["lente"]); self.p = "bine"; self.cere(1); self.assertEqual(self.stare(), {"lente": {}, "directe": [], "esecuri": 0, "urmatoarea": ""})

    def test_lenta_apoi_oprita(self):
        """după o reușită lentă, o pană nu costă termenul lung la fiecare rulare"""
        self.p = .9; self.servere(lambda n: self.p, lambda n: "tace"); self.cere(0); self.p = "tace"; self.cere(.5); self.assertEqual(self.stare()["lente"], {}); self.cere(1); self.assertLess(self.t, 1 + MARJA)

    def test_refuz_clar(self):
        """404 sau conexiune închisă imediat: nu este un serviciu lent"""
        for p in (404, "închide"):
            self.servere(lambda n: p, lambda n: p); self.cere(0); self.assertLess(self.t, .5); self.assertNotIn("încercarea lungă", self.j)

    def test_starea_stricata(self):
        """fișier lipsă, stricat sau cu o oră din viitor: încercarea lungă se face, nu se amână la nesfârșit"""
        self.servere(lambda n: .9, lambda n: "tace"); u = lambda **k: json.dumps({**o.STARE_EDR, **k}); f = os.path.join(o.HERE, "drumuri_date", "eumetnet_stare.json"); os.makedirs(os.path.dirname(f))
        for x in ("", "{", "[]", "null", "3", '{"lente":3}', '{"lente":{},"esecuri":1,"urmatoarea":""}', u(esecuri=-99), u(esecuri=-1), u(esecuri=True), u(esecuri=1.5), u(esecuri="2"), u(esecuri=None), u(esecuri=10**9),
                  u(urmatoarea="zzz"), u(urmatoarea=5), u(urmatoarea="2099-01-01T00:00:00Z"), u(urmatoarea="2026-12-28 06:00"), u(lente={"http://alta": "2026-12-28T00:00:00Z"}), u(lente=[]), u(directe=["x"]), u(directe={}), u(altceva=1)):
            with self.subTest(x):
                open(f, "w").write(x); self.assertEqual(self.cere(0)[0], 1); self.assertEqual(json.load(open(f))["esecuri"], 0)

    def test_starea_stricata_si_pana(self):
        """reauditul B42-2: esecuri = −99 și ambele liste oprite dădea IndexError; acum numărătoarea pornește de la 1"""
        self.servere(lambda n: "tace", lambda n: "tace"); os.makedirs(os.path.join(o.HERE, "drumuri_date"))
        for e, asteptat in ((-99, 1), (-1, 1), (True, 1), (0, 1), (5, 6), (999, 999), (1000, 1)):
            with self.subTest(e):
                open(os.path.join(o.HERE, "drumuri_date", "eumetnet_stare.json"), "w").write(json.dumps({**o.STARE_EDR, "esecuri": e})); self.assertEqual(self.cere(0), (0, None)); self.assertEqual(o.edr_stare()["esecuri"], asteptat)

    def test_stare_veche_sau_pierduta(self):
        """cache revenit la o stare veche ori pierdut, sau repornire între cele două citiri ale orei: în plus cel mult o încercare lungă, niciodată amânare peste 3 h"""
        self.servere(lambda n: "tace", lambda n: "tace"); self.cere(0); v = o.edr_stare(); self.cere(1); self.cere(3); o.edr_stare(v); self.cere(3.5); self.assertGreater(self.t, 1 + .7); self.assertLessEqual(o.edr_stare()["urmatoarea"], "2026-12-28T12:30:00Z")
        os.remove(os.path.join(o.HERE, "drumuri_date", "eumetnet_stare.json")); self.cere(4); self.assertGreater(self.t, 1 + .7); self.cere(4.1); self.assertLess(self.t, 1 + MARJA)

    def test_starea_nu_se_poate_scrie(self):
        open(os.path.join(o.HERE, "drumuri_date"), "w").close(); self.servere(lambda n: .9, lambda n: "tace"); self.assertEqual(self.cere(0)[0], 1); self.assertIn("nu poate fi scrisă", self.j)

    def test_valorile_din_productie(self): self.assertEqual((o.EDR_LUNG_S, o.EDR_LUNG_H, o.EDR_BUDGET_S, o.EDR_RISC_H), (60, (1, 2, 3), 300, 18))


def edr_ids_main(base=o.EDR):
    """funcția de pe main (178aeff), pentru comparație"""
    j = json.loads(o.http(base + "/locations?bbox=20.2,43.6,29.9,48.4", tries=2, timeout=60)); out = {}
    for f in j["features"]:
        if str(f.get("id", "")).startswith("0-20000-0-15"):
            try:
                out[f["id"]] = tuple(float(x) for x in f["geometry"]["coordinates"][:2])
            except (KeyError, TypeError, ValueError):
                out[f["id"]] = None
    return out


class ReteaLenta:
    """rețea la scara 1:100, ca în reauditul B42-1: durata listei și a unei stații, la fiecare adresă; None = nu răspunde deloc"""
    def __init__(self, date, lista, statie):
        self.date, self.L, self.S = date, lista, statie; self.lk = threading.Lock(); self.cerute = []

    def __call__(self, url, tries=5, timeout=90):
        b = next(x for x in (o.EDR, o.EDR2) if url.startswith(x + "/")); li = "/locations?" in url; d = (self.L if li else self.S)[b]
        if d is None or (li and d > timeout):
            time.sleep(min(timeout, 1)); raise TimeoutError("nu răspunde")
        time.sleep(d)
        if li:
            return json.dumps({"features": [{"id": w, "geometry": {"type": "Point", "coordinates": [21 + i % 8, 44 + i % 4]}} for i, w in enumerate(sorted(self.date))]}).encode()
        w = url.rsplit("/", 1)[1]
        with self.lk:
            self.cerute.append(w)
        return json.dumps(cov(self.date[w])).encode()


class Buget(unittest.TestCase):
    """reauditul B42-1: timpul stațiilor nu mai depinde de cât a durat lista"""
    N = o.datetime(2026, 12, 28, 6, 30, tzinfo=o.timezone.utc)

    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        for p in (mock.patch.object(o, "HERE", d.name), mock.patch.multiple(o, EDR_BUDGET_S=3, EDR_LISTA_S=.2, EDR_LUNG_S=.6, EDR_REPEDE_S=.05, EDR_PAUZA_S=.03)):
            p.start(); self.addCleanup(p.stop)

    def date(self, n, ultima="2026-12-28T06"):
        return {"0-20000-0-15%03d" % i: ore(ultima, n=24, v=(5.0 + i % 7, 2.0, .1 * (i % 5))) for i in range(n)}

    def cere(self, r, cun=(), arhiva=None, acum=None):
        with mock.patch.object(o, "http", r), self.assertLogs("obs", "INFO") as w:
            o.log.info("start"); t = time.monotonic(); g, n = o.edr_all(cun, acum or self.N, arhiva); self.t = time.monotonic() - t
        self.j = "\n".join(w.output); return g, n

    def test_scenariul_din_reaudit(self):
        """lista la 55 s, a doua adresă oprită, 40 de stații a câte 20 s: 24/40 pe 92e1b0f, 40/40 pe main; acum 40/40, cu aceleași valori"""
        D = self.date(40); r = ReteaLenta(D, {o.EDR: .55, o.EDR2: None}, {o.EDR: .2, o.EDR2: None}); g, n = self.cere(r); self.assertEqual((len(g), n), (40, 40))
        rapid = self.cere(ReteaLenta(D, {o.EDR: 0, o.EDR2: 0}, {o.EDR: 0, o.EDR2: 0}))[0]; self.assertEqual(g, rapid); self.assertEqual(list(g), list(rapid))

    def test_acoperire_cel_putin_ca_main(self):
        """liste și stații lente deodată, la mai multe durate: niciodată mai puține stații decât pe main (edr_ids_main, termenul numărat de la început)"""
        D = self.date(48)

        def ca_main(L, S):
            t0 = time.time()
            with mock.patch.object(o, "http", ReteaLenta(D, L, S)):
                for b in (o.EDR, o.EDR2):
                    for _ in range(2):                        # tries=2, câte 60 s
                        try:
                            json.loads(o.http(b + "/locations?", timeout=.6)); break
                        except TimeoutError:
                            continue
                    else:
                        continue
                    return len(o.edr_read(sorted(D), b, t0 + 1.5 if b == o.EDR else t0 + 3)[0])
            return 0
        for L, S in (((.1, .1), (.1, .1)), ((.25, None), (.25, None)), ((.55, None), (.25, None)), ((.55, .55), (.3, None)), ((None, .3), (None, .2))):
            with self.subTest(L=L, S=S):
                L, S = dict(zip((o.EDR, o.EDR2), L)), dict(zip((o.EDR, o.EDR2), S)); o.edr_stare(dict(o.STARE_EDR)); self.assertGreaterEqual(len(self.cere(ReteaLenta(D, L, S))[0]), ca_main(L, S))

    def test_lista_peste_60_s_statiile_merg(self):
        """lista vine în peste 60 s sau niciodată, dar stațiile răspund: se citesc cele cunoscute din arhivă; main întorcea 0"""
        D = self.date(40); r = ReteaLenta(D, {o.EDR: .9, o.EDR2: None}, {o.EDR: .05, o.EDR2: None}); g, n = self.cere(r, set(D)); self.assertEqual((len(g), n), (40, 40)); self.assertIn("cele 40 cunoscute", self.j); self.assertEqual(o.edr_stare()["directe"], [o.EDR])
        g, n = self.cere(r, set(D), acum=self.N + o.timedelta(minutes=30)); self.assertEqual(len(g), 40); self.assertNotIn("încercarea lungă", self.j)      # rularea următoare nu mai așteaptă termenul lung
        o.edr_stare(dict(o.STARE_EDR)); self.assertEqual(self.cere(r)[1], 0)                                                               # fără arhivă nu există ce cere

    def test_a_doua_adresa_incompleta(self):
        """a doua răspunde repede, dar are numai 10 stații; prima este lentă și le are pe toate"""
        D = self.date(40); mic = {w: D[w] for w in sorted(D)[:10]}; A, B = ReteaLenta(D, {o.EDR: .5, o.EDR2: 0}, {o.EDR: .1, o.EDR2: 0}), ReteaLenta(mic, {o.EDR: .5, o.EDR2: 0}, {o.EDR: .1, o.EDR2: 0})
        g, n = self.cere(lambda u, **k: (A if u.startswith(o.EDR + "/") else B)(u, **k)); self.assertEqual((len(g), n), (40, 40))

    def test_ramasele_sunt_primele(self):
        """158 de stații a câte 25 s nu încap într-o rulare; cele rămase se cer primele, deci toate orele se recuperează în 3 rulări, înainte să iasă din cele 24 h"""
        D = self.date(158); r = ReteaLenta(D, {o.EDR: .5, o.EDR2: None}, {o.EDR: .25, o.EDR2: None}); veche = {w: {"2026-12-27T13": [2.0, None, 5.0, None, 0.0]} for w in D}; A = {w: dict(x) for w, x in veche.items()}; k = 0; citite = []
        while k < 6 and any("2026-12-28T06" not in x for x in A.values()):
            g, _ = self.cere(r, set(D), A, self.N + o.timedelta(minutes=30 * k)); citite.append(len(g)); k += 1
            for w, x in g.items():
                A[w].update(x)
        self.assertLessEqual(k, 4, citite); plin = self.cere(ReteaLenta(D, {o.EDR: 0, o.EDR2: 0}, {o.EDR: 0, o.EDR2: 0}))[0]
        for w in D:                                           # reconcilierea: fiecare stație, oră și variabilă
            for t, x in plin[w].items():
                self.assertEqual(A[w][t], x)

    def test_avertisment_inainte_de_expirare(self):
        D = self.date(8); A = {w: {"2026-12-27T10": [2.0, None, 5.0, None, 0.0]} for w in D}

        def r(u, **k):
            if u.endswith(sorted(D)[0]):
                raise OSError("eroare")
            return ReteaLenta(D, {o.EDR: 0, o.EDR2: 0}, {o.EDR: 0, o.EDR2: 0})(u, **k)
        g, _ = self.cere(r, (), A); self.assertEqual(len(g), 7); self.assertIn("1 stații necitite au ploaia mai veche de 18 h", self.j)

    def test_pana_totala_ramane_scurta(self):
        """nimic nu răspunde: sondarea stațiilor cunoscute merge odată cu lista lungă, nu după ea"""
        D = self.date(40); r = ReteaLenta(D, {o.EDR: None, o.EDR2: None}, {o.EDR: None, o.EDR2: None})
        with mock.patch.object(o, "edr_station", side_effect=lambda w, b: (time.sleep(.6), (w, None, "x"))[1]):
            self.assertEqual(self.cere(r, set(D)), ({}, 0)); self.assertLess(self.t, .4 + .6 + .3); self.assertEqual(self.cere(r, set(D), acum=self.N + o.timedelta(minutes=30))[1], 0); self.assertLess(self.t, .4 + .15)


class Arhiva(unittest.TestCase):
    """prin update_store: ce ajunge pe disc, cu proveniența ploii"""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name; self.f = os.path.join(d.name, "arhiva.json"); acum = o.datetime.now(o.timezone.utc); self.h = lambda k: (acum - o.timedelta(hours=k)).strftime("%Y-%m-%dT%H")
        for p in (mock.patch.object(o, "STORE", self.f), mock.patch.object(o, "HERE", self.d), mock.patch.object(o, "DATA", self.d), mock.patch.object(o, "reparare", return_value={}), mock.patch.object(buletin, "complete"), mock.patch.object(o, "EDR_PAUZA_S", 0)):
            p.start(); self.addCleanup(p.stop)
        with open(os.path.join(self.d, "stations.js"), "w") as fh:
            fh.write('window.X={"st":[]};')

    def ruleaza(self, retea, ids=None):
        with mock.patch.object(o, "http", retea), mock.patch.object(o, "edr_ids", ids or o.edr_ids), self.assertLogs("obs", "INFO"):
            o.update_store()
        with open(self.f, "rb") as fh:
            return fh.read()

    def test_revenire_si_ore_intarziate(self):
        a = json.loads(self.ruleaza(Retea(toate(self.h(8)), None))); w = IDS[0]; self.assertIn(self.h(8), a[w])
        b = json.loads(self.ruleaza(Retea(None, None))); self.assertEqual(a[w], b[w])                                    # oprit: arhiva rămâne
        c = json.loads(self.ruleaza(Retea(toate(self.h(1), n=20), None)))                                              # revine, cu orele pierdute
        self.assertEqual([c[w][self.h(k)][4] for k in range(1, 9)], [0.0] * 8); self.assertEqual(c[w][self.h(8)], a[w][self.h(8)])

    def test_aceleasi_valori_si_provenienta(self):
        S = {w: ore(self.h(1), n=12, v=(5.0 + i, 2.0, .1 * (i % 4))) for i, w in enumerate(IDS)}; S[IDS[3]] = None; S[IDS[4]] = {}; S[IDS[5]] = b"{}"
        t3 = next(self.h(k) for k in range(1, 5) if int(self.h(k)[11:]) % 3 == 0); j = cov({t: (1.0, 1.0, None if t == t3 else .2) for t in S[IDS[6]]})                                # o cantitate pe 3 ore: ora se deduce
        j["coverages"].append({"domain": {"axes": {"t": {"values": [t3 + ":00:00Z"]}}}, "ranges": {"precipitation_amount:1.4:sum:PT3H": {"values": [1.0]}}}); S[IDS[6]] = json.dumps(j).encode(); out = []
        for f in (edr_ids_main, None):
            if os.path.exists(self.f):
                os.remove(self.f)
            x = [self.ruleaza(Retea(S, toate(self.h(0))), f) for _ in range(2)]; out.append(x)                          # a doua rulare pornește din arhiva scrisă de prima
        self.assertEqual(*out); a = json.loads(out[1][1]); self.assertIn(o.PROV, a); self.assertAlmostEqual(a[IDS[6]][t3][4], .6)
        q = {t: r[9]["st"][IDS[6]] for t, r in a[o.PROV].items() if IDS[6] in r[9]["st"]}; self.assertEqual(q[t3], ["d", 1.0]); self.assertIn(["m"], q.values())

    def test_lent_arhiva_identica_cu_main(self):
        """o zi întreagă cu lista mereu în 22–50 s: arhiva (valori și proveniență) este identică octet cu octet cu cea de pe main; cu termenul scurt singur ar fi goală"""
        real = o.edr_ids; out = []; acum = o.datetime.now(o.timezone.utc)

        def lent(b, termen=None):
            if (termen or o.EDR_LISTA_S) < 35:
                time.sleep(o.EDR_REPEDE_S * 1.2); raise TimeoutError("lista nu a venit întreagă")
            return edr_ids_main(b)
        R = [Retea({**toate(self.h(k), n=12, v=(5.0 + k, 2.0, .1 * (k % 4))), IDS[3]: None, IDS[4]: b"{}"}, toate(self.h(k + 1), n=6)) for k in range(20, 0, -4)]
        for f in (edr_ids_main, lent):
            for x in (self.f, os.path.join(self.d, "drumuri_date", "eumetnet_stare.json")):
                if os.path.exists(x):
                    os.remove(x)
            with mock.patch.object(o, "EDR_REPEDE_S", .02):
                out.append([self.ruleaza(r, f) for r in R])
        self.assertEqual(*out); a = json.loads(out[1][-1]); self.assertGreater(sum(len(v) for k, v in a.items() if k != o.PROV), 500); self.assertIn(o.PROV, a); self.assertIs(real, o.edr_ids)


if __name__ == "__main__":
    unittest.main()
