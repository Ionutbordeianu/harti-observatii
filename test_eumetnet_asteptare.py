"""Lista stațiilor EUMETNET: un server care nu răspunde nu ține rularea pe loc. Cu servere locale adevărate, prin funcția http neschimbată."""
import json
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import obs_harti as o

LISTA = json.dumps({"features": [{"id": "0-20000-0-15310", "geometry": {"type": "Point", "coordinates": [28.0, 45.4]}}]}).encode()


class Server:
    """purtare(numărul cererii) → „tace”, „închide”, un cod HTTP sau „bine”"""
    def __init__(self, purtare):
        self.n = 0; self.gata = threading.Event(); eu = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                eu.n += 1; p = purtare(eu.n)
                if p == "tace":
                    eu.gata.wait(20); return
                if p == "închide":
                    self.connection.close(); return
                self.send_response(200 if p == "bine" else p); self.end_headers(); self.wfile.write(LISTA if p == "bine" else b"")

            def log_message(self, *a):
                pass
        self.s = ThreadingHTTPServer(("127.0.0.1", 0), H); self.s.daemon_threads = True; threading.Thread(target=self.s.serve_forever, daemon=True).start(); self.url = "http://127.0.0.1:%d" % self.s.server_port

    def inchide(self):
        self.gata.set(); self.s.shutdown(); self.s.server_close()


class Teste(unittest.TestCase):
    def cere(self, a, b=lambda n: 404):
        A, B = Server(a), Server(b); self.addCleanup(A.inchide); self.addCleanup(B.inchide); t = time.monotonic(); somn = time.sleep
        with mock.patch.multiple(o, EDR=A.url, EDR2=B.url, EDR_LISTA_S=.6, EDR_REPEDE_S=.3), mock.patch.object(urllib.request, "urlopen", urllib.request.build_opener(urllib.request.ProxyHandler({})).open), mock.patch.object(o.time, "sleep", lambda s: somn(.01)), mock.patch.object(o, "edr_read", return_value=({}, 0)) as c, self.assertLogs("obs", "INFO"):
            r = o.edr_all()
        self.t = time.monotonic() - t; self.n = (A.n, B.n); self.citite = c.call_count; return r

    def test_ambele_tac(self):
        self.assertEqual(self.cere(lambda n: "tace", lambda n: "tace"), ({}, 0)); self.assertEqual(self.n, (1, 1)); self.assertLess(self.t, 3); self.assertEqual(self.citite, 0)

    def test_prima_tace_a_doua_raspunde(self):
        self.assertEqual(self.cere(lambda n: "tace", lambda n: "bine")[1], 1); self.assertEqual(self.n, (1, 1))

    def test_eroare_trecatoare_se_repeta(self):
        self.assertEqual(self.cere(lambda n: "bine" if n == 2 else "închide")[1], 1); self.assertEqual(self.n, (2, 0))
        self.assertEqual(self.cere(lambda n: "bine" if n == 2 else 503)[1], 1); self.assertEqual(self.n, (2, 0))

    def test_404_nu_se_repeta(self):
        self.assertEqual(self.cere(lambda n: 404), ({}, 0)); self.assertEqual(self.n, (1, 1))

    def test_bine_o_singura_cerere(self):
        self.assertEqual(self.cere(lambda n: "bine")[1], 1); self.assertEqual(self.n, (1, 0))

    def test_limita_e_peste_timpul_obisnuit(self):
        self.assertGreaterEqual(o.EDR_LISTA_S, 20)


if __name__ == "__main__":
    unittest.main()
