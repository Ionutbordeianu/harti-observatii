"""Teste de regresie B46-1, B46-2, B46-3, pe un server HTTP real local. Fără cheia adevărată și fără Météo-France."""
import datetime as dt, glob, hashlib, http.server, json, os, struct, subprocess, sys, tempfile, threading, time, unittest, urllib.parse
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import cerut, client, colectare, grib, monitor
Z, K = "2026-12-29T06.00.00Z", "SECRET-DE-PROBA-123"
sg = lambda x, n: (abs(x) | (1 << (8 * n - 1) if x < 0 else 0)).to_bytes(n, "big")


def mesaj(n, z, v, h, **s):
    """GRIB2 construit octet cu octet; s schimbă un singur lucru"""
    c = cerut.CAMPURI[v]; p = s.get("pas", cerut.PAS[n]); ni, nj = round(12 / p) + 1, round(6 / p) + 1; t0 = cerut.ora(s.get("rulare", z)); N = ni * nj; par = s.get("parametru", c[3]); med = s.get("valoare", {"K": 280., "Pa": 101000.}.get(c[4], 1.))
    sec = lambda k, b: struct.pack(">IB", len(b) + 5, k) + b; tm = lambda t: struct.pack(">HBBBBB", t.year, t.month, t.day, t.hour, t.minute, t.second)
    s1 = sec(1, struct.pack(">HHBBB", 85, 0, 4, 0, 1) + tm(t0) + b"\0\1"); la = s.get("la1", 49)
    s3 = sec(3, struct.pack(">BIBBH", 0, N, 0, 0, 0) + b"\6" + b"\xff" * 15 + struct.pack(">II", ni, nj) + b"\0\0\0\0" + b"\xff" * 4 + sg(la * 10**6, 4) + sg(19 * 10**6, 4) + b"\x30" + sg(43 * 10**6, 4) + sg(31 * 10**6, 4) + struct.pack(">II", round(p * 1e6), round(p * 1e6)) + b"\0")
    niv = struct.pack(">BbI", 103, 0, c[2]) if c[2] else struct.pack(">BbI", 101 if v == "presiune" else 1, 0, 0); H = s.get("termen", h); ac = c[5] is not None
    s4 = sec(4, struct.pack(">HHBBBBBHBB", 0, 8 if ac else 0, par[1], par[2], 2, 0, 0, 0, 0, 1) + sg(H - 1 if ac else H, 4) + niv + b"\xff" * 6 + (tm(t0 + dt.timedelta(hours=H)) + struct.pack(">BIBBBIBI", 1, 0, c[5], 2, 1, 1, 255, 0) if ac else b""))
    bit = s.get("bitmap"); nv = N - 1 if bit else N; s5 = sec(5, struct.pack(">IHf", nv, 0, med) + sg(0, 2) + sg(0, 2) + bytes([8, 0])); s6 = sec(6, b"\0" + (int("0" + "1" * (N - 1), 2) << (-N % 8)).to_bytes((N + 7) // 8, "big") if bit else b"\xff"); s7 = sec(7, bytes(nv))
    x = s1 + s3 + s4 + s5 + s6 + s7 + b"7777"; return b"GRIB\0\0" + bytes([par[0], 2]) + struct.pack(">Q", len(x) + 16) + x


class Serviciu(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        S = self.server; q = urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query); d = dict((k, v) for k, v in q if k != "subset"); S.cereri.append((time.time(), self.path, self.headers.get("apikey")))
        if self.path.startswith("/furt"): S.furt.append(dict(self.headers)); self.trimite(200, b"x"); return
        n = "005" if "-005-" in self.path else "01"
        if "GetCapabilities" in self.path: self.trimite(*S.lista(n)); return
        cid = d["coverageid"]; z = cid.split("___")[1][:20]; t = [v for k, v in q if k == "subset" and v.startswith("time")][0][5:-1]; h = round((dt.datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc) - cerut.ora(z)).total_seconds() / 3600)
        v = [k for k, c in cerut.CAMPURI.items() if cid.startswith((c[0][n] if isinstance(c[0], dict) else c[0]) + "___")][0]; k = cerut.cheie(n, v, h); S.camp[k] = S.camp.get(k, 0) + 1; r = S.regula(n, z, v, h, S.camp[k])
        if r == "taie": self.connection.close(); return
        if r == "inceata": time.sleep(1.5); r = None
        if r == "redirect": self.send_response(302); self.send_header("Location", "http://localhost:%d/furt" % S.server_address[1]); self.end_headers(); return
        self.trimite(*(r or (200, mesaj(n, z, v, h))))
    def trimite(self, c, b):
        try: self.send_response(c); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        except OSError: pass


class Baza(unittest.TestCase):
    def setUp(self):
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Serviciu); s.cereri, s.furt, s.camp = [], [], {}; s.regula = lambda *a: None; s.lista = lambda n: (500, b""); threading.Thread(target=s.serve_forever, daemon=True).start(); self.s = s; self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = t.name; self.D = t.name + "/date"
        for a, b in (("GAZDA", "127.0.0.1"), ("BAZA", "http://127.0.0.1:%d/public/arpege/1.0/wcs/%%s/%%s" % s.server_address[1])): m = mock.patch.object(client, a, b); m.start(); self.addCleanup(m.stop)
        # setul cerut scurt, ca testele să fie rapide: ploaia la +4 … +6 și temperatura la +6
        m = mock.patch.object(cerut, "cerute", lambda: [(n, v, h) for v, H in (("tp", (4, 5, 6)), ("t2m", (6,))) for h in H for n in ("005", "01")]); m.start(); self.addCleanup(m.stop); m = mock.patch.object(colectare, "cerute", cerut.cerute); m.start(); self.addCleanup(m.stop); self.somn = []
    def C(self, **k): return client.Client(k.pop("cheie", K), ritm=client.Ritm(self.t + "/ritm", k.pop("pe_minut", 9999)), somn=self.somn.append, **k)
    def fis(self): return sorted(map(os.path.basename, glob.glob(self.D + "/*")))


class Colectarea(Baza):
    def test_set_complet(self):
        M = colectare.colecteaza(self.C(), self.D, Z); self.assertEqual((colectare.lipsuri(M), M["complet"], len(self.fis())), ([], True, 9)); r = M["campuri"]["005 tp +4"]; self.assertEqual(r["sha256"], hashlib.sha256(open(self.D + "/20261229T06_005_tp_04.grib2", "rb").read()).hexdigest())
        n = len(self.s.cereri); colectare.colecteaza(self.C(), self.D, Z); self.assertEqual(len(self.s.cereri), n)                  # nimic de reluat
    def test_defecte(self):
        """fiecare defect lasă câmpul lipsă, fără fișier; a doua trecere cere numai câmpul lipsă și îl completează"""
        ok = mesaj("005", Z, "tp", 5); rau = {"404": (404, b"<x/>"), "500": (500, b"x"), "gol": (200, b""), "xml cu 200": (200, b"<ServiceException/>"), "trunchiat": (200, ok[:-900]), "sfârșit pus": (200, ok[:-900] + b"7777"), "rest": (200, ok + b"zz"), "conexiune tăiată": "taie", "parametru": (200, mesaj("005", Z, "tp", 5, parametru=(0, 1, 8))), "alt termen": (200, mesaj("005", Z, "tp", 6)),
              "altă rulare": (200, mesaj("005", "2026-12-29T00.00.00Z", "tp", 5)), "altă rezoluție": (200, mesaj("01", Z, "tp", 5)), "alt colț": (200, mesaj("005", Z, "tp", 5, la1=50)), "valori lipsă": (200, mesaj("005", Z, "tp", 5, bitmap=True)), "negativ": (200, mesaj("005", Z, "tp", 5, valoare=-1.)), "prea mare": (200, mesaj("005", Z, "tp", 5, valoare=9000.)), "alt câmp": (200, mesaj("005", Z, "t2m", 5)), "conține cheia": (200, ok[:300] + K.encode() + ok[300 + len(K):])}
        for nume, r in rau.items():
            with self.subTest(nume):
                self.D = self.t + "/" + nume.replace(" ", "_"); self.s.camp = {}; self.s.regula = lambda n, z, v, h, k: r if (n, v, h) == ("005", "tp", 5) else None
                M = colectare.colecteaza(self.C(), self.D, Z); asteptat = ["005 tp +5"] + (["005 tp +6"] if nume == "404" else []); self.assertEqual(colectare.lipsuri(M), asteptat); self.assertFalse(M["complet"]); self.assertNotIn("20261229T06_005_tp_05.grib2", self.fis()); self.assertFalse([f for f in self.fis() if f.endswith(".tmp")]); self.assertTrue(M["campuri"]["005 tp +5"]["motiv"]); self.assertNotIn(K, json.dumps(M))
                n = len(self.s.cereri); self.s.regula = lambda *a: None; M = colectare.colecteaza(self.C(), self.D, Z); self.assertTrue(M["complet"]); self.assertEqual(len(self.s.cereri) - n, len(asteptat))
    def test_timeout_si_reluare(self):
        self.s.regula = lambda n, z, v, h, k: "inceata" if (n, v, h, k) == ("01", "tp", 4, 1) else None; C = self.C(); f = C.cere; C.cere = lambda *a, **k: f(*a, **dict(k, termen=.5)); M = colectare.colecteaza(C, self.D, Z); self.assertTrue(M["complet"]); self.assertEqual((C.coduri[0], C.erori["TimeoutError"]), (1, 1))
    def test_429(self):
        self.s.regula = lambda n, z, v, h, k: (429, b"") if (n, v, h, k) == ("005", "tp", 4, 1) else None; C = self.C(); self.assertTrue(colectare.colecteaza(C, self.D, Z)["complet"]); self.assertEqual((C.coduri[429], self.somn), (1, [61])); self.assertEqual(C.cereri, 9)
    def test_401(self):
        self.s.regula = lambda *a: (401, b"no"); 
        with self.assertRaises(colectare.CheieRespinsa): colectare.colecteaza(self.C(), self.D, Z)
        M = json.load(open(self.D + "/manifest_2026-12-29T06.json")); self.assertFalse(M["complet"]); self.assertEqual(len(self.s.cereri), 1)
    def test_intrerupere(self):
        """oprire în mijlocul scrierii: niciun fișier pe jumătate cu nume final; reluarea păstrează ce era valid"""
        r = os.replace; n = []
        def rupe(a, b): n.append(b); 1 if len(n) != 3 else (_ for _ in ()).throw(KeyboardInterrupt()); r(a, b)
        with mock.patch.object(colectare.os, "replace", rupe), self.assertRaises(KeyboardInterrupt): colectare.colecteaza(self.C(), self.D, Z)
        self.assertEqual(self.fis(), ["20261229T06_005_tp_04.grib2", "20261229T06_01_tp_04.grib2", "manifest_2026-12-29T06.json"]); k = len(self.s.cereri); self.assertTrue(colectare.colecteaza(self.C(), self.D, Z)["complet"]); self.assertEqual(len(self.s.cereri) - k, 6)
    def test_fisier_stricat_sau_disparut(self):
        colectare.colecteaza(self.C(), self.D, Z); open(self.D + "/20261229T06_005_tp_04.grib2", "ab").write(b"x"); os.remove(self.D + "/20261229T06_01_t2m_06.grib2"); self.assertEqual(colectare.lipsuri(colectare.manifest(self.D, Z)), ["005 tp +4", "01 t2m +6"]); k = len(self.s.cereri); self.assertTrue(colectare.colecteaza(self.C(), self.D, Z)["complet"]); self.assertEqual(len(self.s.cereri) - k, 2)
    def test_fara_timp(self):
        M = colectare.colecteaza(self.C(), self.D, Z, buget=0); self.assertFalse(M["complet"]); self.assertEqual({r["motiv"] for r in M["campuri"].values()}, {"fără timp"}); self.assertEqual(self.s.cereri, [])
    def test_cod_de_iesire(self):
        """cazul din audit: niciun GRIB valid → cod nenul"""
        p = "import sys; sys.path.insert(0,%r); import client; client.GAZDA='127.0.0.1'; client.BAZA=%r; client.RITM=%r; import colectare, runpy; client.Client.__init__.__defaults__; sys.argv=['colectare.py',%r,%r]; runpy.run_path(%r, run_name='__main__')"
        a = os.path.dirname(os.path.abspath(client.__file__))
        for regula, cod in ((lambda *x: (404, b""), 3), (lambda *x: (401, b""), 4)):
            self.s.regula = regula; r = subprocess.run([sys.executable, "-c", p % (a, client.BAZA, self.t + "/r2", self.D, Z, a + "/colectare.py")], env=dict(os.environ, METEOFRANCE_API_KEY=K), capture_output=True, text=True); self.assertEqual(r.returncode, cod, r.stderr[-600:]); self.assertNotIn(K, r.stdout + r.stderr)


class Cheia(Baza):
    def test_redirect_real(self):
        self.s.regula = lambda *a: "redirect"; C = self.C(); c, b, _ = C.cere(client.S005, "GetCoverage", cerut.cerere("005", Z, "tp", 4)); self.assertEqual((c, self.s.furt), (302, []))
    def test_reflectare(self):
        self.s.regula = lambda *a: (400, ("cheia ta: " + K).encode()); C = self.C(); c, b, _ = C.cere(client.S005, "GetCoverage", cerut.cerere("005", Z, "tp", 4)); self.assertEqual(C.curat(b), "cheia ta: ***"); self.assertEqual(self.s.cereri[0][2], K); self.assertNotIn(K, self.s.cereri[0][1])


class Limita(Baza):
    def test_fereastra(self):
        t = [1000.]; s = lambda x: t.__setitem__(0, t[0] + x); A, B = (client.Ritm(self.t + "/r", 5, lambda: t[0], s) for _ in range(2)); L = []
        for k in range(23): (A if k % 2 else B).rand(); L.append(t[0])
        self.assertLessEqual(max(sum(x <= y < x + 60 for y in L) for x in L), 5); self.assertLessEqual(max(A.maxim, B.maxim), 5)     # două instanțe, un singur plafon
    def test_procese(self):
        """trei procese deodată, plafon comun 12: primele 12 cereri trec, celelalte așteaptă"""
        p = "import sys,time; sys.path.insert(0,%r); import client\nr=client.Ritm(%r,12,somn=lambda x:(_ for _ in ()).throw(SystemExit(7)))\nfor k in range(8): r.rand(); print(k,flush=True)" % (os.path.dirname(os.path.abspath(client.__file__)), self.t + "/r3"); X = [subprocess.Popen([sys.executable, "-c", p], stdout=subprocess.PIPE) for _ in range(3)]; self.assertEqual(sum(len(x.communicate()[0].split()) for x in X), 12); self.assertLessEqual({x.returncode for x in X}, {0, 7})
    def test_fisier_de_ritm_stricat(self): open(self.t + "/r4", "w").write("{"); r = client.Ritm(self.t + "/r4", 5); r.rand(); self.assertEqual(r.maxim, 1)
    def test_un_singur_grup(self):
        for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(client.__file__)), "..", ".github", "workflows", "arpege005_*.yml")):
            t = open(f, encoding="utf-8").read()
            if "secrets." in t: self.assertIn("concurrency: {group: arpege005-api, cancel-in-progress: false}", t, f)


class Monitorul(Baza):
    def xml(self, R): return ("<wcs:Capabilities>" + "".join("<wcs:CoverageId>%s</wcs:CoverageId>" % (a[:-5] + "___" + z + "_PT1H" if a.endswith("_PT1H") else a + "___" + z) for z, A in R.items() for a in A) + "</wcs:Capabilities>\n").encode()
    def test_5_3_3(self):
        """cazul din audit: 5, 3, 3 identificatori când sunt așteptați 5: ultimul nu este complet"""
        X = {"P%d" % k for k in range(5)}; S = {"ultima_buna": {}, "rulari": {}}; c = lambda k: set(sorted(X)[:k])
        with mock.patch.object(monitor, "ASTEPTAT", {"005": X}):
            for t, R in (("a", {"z1": c(5)}), ("b", {"z1": c(5), "z2": c(3)}), ("c", {"z1": c(5), "z2": c(3), "z3": c(3)})): monitor.noteaza(S, "005", R, t)
            self.assertEqual([S["rulari"][z]["005"]["lista"] for z in ("z1", "z2", "z3")], [[None, "a"], None, None]); self.assertEqual(S["rulari"]["z3"]["005"]["prima"], ["b", "c"]); monitor.noteaza(S, "005", {"z3": c(5)}, "d"); self.assertEqual(S["rulari"]["z3"]["005"]["lista"], ["c", "d"])
    def test_lista_asteptata(self): self.assertEqual({n: len(x) for n, x in monitor.ASTEPTAT.items()}, cerut.LISTA)
    def test_lista_trunchiata(self):
        b = self.xml({Z: {"P1", "TP_PT1H"}}); self.assertEqual(monitor.lista(b), {Z: {"P1", "TP_PT1H"}})
        for x in (b[:-30], b"<wcs:Capabilities></wcs:Capabilities>", b""):
            with self.assertRaises(ValueError): monitor.lista(x)
    def test_timp_efectiv(self):
        t = lambda m: dt.datetime.fromtimestamp(1.8e9 + 60 * m, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"); e, G = monitor.efectiv([[t(0), 1], [t(10), 1], [t(20), 0], [t(24), 1], [t(60), 1], [t(70), 1]]); self.assertEqual((e / 60, [(b - a) / 60 for a, b in G]), (34, [36]))
    def test_reluare_intre_joburi(self):
        """primul job: un câmp corupt și unul nepublicat, deci incomplet; al doilea job, din aceeași stare, îl completează; nimic nu este marcat gata înainte"""
        A = {"P1"}; ceas = [1.8e9]; s = lambda x: ceas.__setitem__(0, ceas[0] + max(x, 1)); self.s.lista = lambda n: (200, self.xml({Z: A})); self.s.regula = lambda n, z, v, h, k: (200, b"GRIBrau7777") if (n, v, h) == ("005", "tp", 4) else (404, b"") if (n, v, h) == ("01", "tp", 6) else None
        with mock.patch.object(monitor, "ASTEPTAT", {"005": A, "01": A}), mock.patch.object(monitor, "acum", lambda: dt.datetime.fromtimestamp(ceas[0], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")):
            L = []; self.assertEqual(monitor.ruleaza(self.C(), self.D, .5, s, lambda: ceas[0], lambda *a: L.append(a)), 0); S = json.load(open(self.D + "/monitor.json")); self.assertEqual((S["rulari"][Z]["set"], S["rulari"][Z]["lipsa_set"], len(S["citiri"])), (None, 2, 3)); c1 = S["consum"]["cereri"]; self.assertEqual(c1, len(self.s.cereri))
            self.s.regula = lambda *a: None; monitor.ruleaza(self.C(), self.D, .4, s, lambda: ceas[0], lambda *a: L.append(a)); S = json.load(open(self.D + "/monitor.json")); self.assertTrue(S["rulari"][Z]["set"]); self.assertEqual(S["consum"]["cereri"], len(self.s.cereri)); self.assertEqual(S["consum"]["coduri"]["200"] + S["consum"]["coduri"]["404"], len(self.s.cereri))
            self.s.lista = lambda n: (401, b""); self.assertEqual(monitor.ruleaza(self.C(), self.D, .4, s, lambda: ceas[0], lambda *a: None), 4)


if __name__ == "__main__":
    unittest.main()
