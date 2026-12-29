"""Teste fără rețea: cheia nu ajunge în adresă, reprezentare sau text; limita pe minut se respectă; redirecționarea este refuzată."""
import io, os, sys, unittest, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import client as c
K = "SECRET123"
class Raspuns(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): pass
class T(unittest.TestCase):
    def f(self, **k):
        self.r = []; self.t = [0.]; self.somn = []
        def d(r, timeout): self.r.append(r); return Raspuns(b"ok")
        def s(x): self.somn.append(x); self.t[0] += x
        return c.Client(K, ceas=lambda: self.t[0], somn=s, deschide=k.pop("deschide", d), **k)
    def test_cheia_numai_in_antet(self):
        C = self.f(); C.cere(c.S005, "GetCoverage", [("coverageid", "X"), ("subset", "lat(44,46)")]); r = self.r[0]
        self.assertNotIn(K, r.full_url); self.assertEqual(r.unredirected_hdrs["Apikey"], K); self.assertNotIn(K, repr(C) + str(r.headers)); self.assertTrue(r.full_url.startswith("https://public-api.meteofrance.fr/")); self.assertEqual(C.curat(b"a " + K.encode()), "a ***")
    def test_token_oauth2(self):
        import base64, json
        J = lambda q: "a." + base64.urlsafe_b64encode(json.dumps(q).encode()).decode().rstrip("=") + ".b"
        for q, h in (({"exp": 1}, "Authorization"), ({"subscribedAPIs": [1]}, "Apikey")):
            r = []; C = c.Client(J(q), deschide=lambda x, timeout: r.append(x) or Raspuns(b"ok")); C.cere(c.S005, "X"); self.assertEqual(list(r[0].unredirected_hdrs), [h]); self.assertNotIn(J(q), r[0].full_url)
    def test_fara_cheie(self):
        C = self.f(); C.cere(c.S005, "GetCapabilities", cu_cheie=False); self.assertNotIn("Apikey", self.r[0].unredirected_hdrs)
        with self.assertRaises(RuntimeError): c.Client("").cere(c.S005, "GetCapabilities")
    def test_limita_pe_minut(self):
        C = self.f(pe_minut=5); [C.cere(c.S005, "X") for _ in range(11)]; self.assertGreaterEqual(self.t[0], 120); self.assertEqual(C.cereri, 11)
    def test_cheia_refuzata_in_adresa(self):
        with self.assertRaises(RuntimeError): self.f().cere(c.S005, "X", [("coverageid", K)])
    def test_reincercari(self):
        n = []
        def d(r, timeout): n.append(1); raise urllib.error.HTTPError(r.full_url, 429 if len(n) < 2 else 401, "x", {}, io.BytesIO(b"no"))
        C = self.f(deschide=d); self.assertEqual(C.cere(c.S005, "X")[0], 401); self.assertEqual(len(n), 2); self.assertEqual(self.somn, [61])
    def test_monitor(self):
        import monitor as m
        I = lambda z, n: ["P%d___2026-12-%sZ" % (k, z) for k in range(n)]; st = {}
        self.assertEqual(m.pas(st, I("29T00.00.00", 5), "a"), []); self.assertFalse(st["2026-12-29T00.00.00Z"]["masurat"])                     # exista deja: fără latență
        self.assertEqual(m.pas(st, I("29T00.00.00", 5) + I("29T06.00.00", 3), "b"), []); r = st["2026-12-29T06.00.00Z"]; self.assertEqual((r["vazut"], r["complet"]), ("b", None))
        self.assertEqual(m.pas(st, I("29T00.00.00", 5) + I("29T06.00.00", 5), "c"), ["2026-12-29T06.00.00Z"]); self.assertEqual((r["vazut"], r["complet"]), ("b", "c")); self.assertEqual(m.pas(st, I("29T06.00.00", 5), "d"), [])
    def test_redirect(self): self.assertIsNone(c.FaraRedirect().redirect_request(None, None, 302, "", {}, "https://alt.example/"))
unittest.main() if __name__ == "__main__" else None
