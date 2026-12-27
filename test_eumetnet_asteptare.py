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
        """lista bună venită prea târziu nu se folosește, nici pentru adresa următoare"""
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


if __name__ == "__main__":
    unittest.main()
