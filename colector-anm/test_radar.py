"""Testele colectorului de radar si prognoze, pe server local. Volume construite, nu date meteo."""
import datetime as dt, http.server, io, os, shutil, sys, tempfile, threading, unittest
import h5py, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import colector_anm as c, colector_radar as r
UTC = dt.timezone.utc


def vol(z, taiat=False):
    """12 elevatii; z = valoarea in dBZ intre portile 80-120 (20-30 km) pe toate azimuturile, sau None"""
    f = io.BytesIO()
    with h5py.File(f, "w") as h:
        for k in range(12):
            v = np.zeros((360, 400), np.uint8)
            if z is not None: v[:, 80:120] = int((z + 32) * 2)
            g = h.create_group("dataset%d" % (k + 1)); g.create_group("where").attrs.update(elangle=.5 + k, rscale=250.); d = g.create_group("data1"); d.create_dataset("data", data=v); d.create_group("what").attrs.update(gain=.5, offset=-32., nodata=255, undetect=0)
    b = f.getvalue(); return b[:len(b) // 2] if taiat else b


class Srv(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        F = s.server.F; p = s.path.split("?")[0][1:]; s.server.cereri.append(p)
        if s.server.inainte: s.server.inainte(p)
        if p.endswith("/"): b = ("<html><h1>Index of /%s</h1><pre>" % p + "".join('<a href="%s">%s</a> 29-Dec-2026 10:00 %d\n' % (k[len(p):], k[len(p):], len(x)) for k, x in sorted(F.items()) if k.startswith(p)) + "</pre></html>").encode()
        elif p in F: b = F[p]
        else: s.send_response(404); s.end_headers(); return
        s.send_response(200); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)


class T(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(); s.S = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv); s.S.F, s.S.cereri, s.S.inainte = {}, [], None; threading.Thread(target=s.S.serve_forever, daemon=True).start(); u = "http://127.0.0.1:%d/" % s.S.server_port; r.RADAR, r.PORTAL = u + "radar/", u + "p/"; s.R = lambda: c.Retea(pauza=0, somn=lambda x: None, incercari=2); s.t = dt.datetime(2027, 1, 10, 6, 30, tzinfo=UTC)
    def tearDown(s): s.S.shutdown(); s.S.server_close(); shutil.rmtree(s.d)
    def ar(s, n="r", b=1e9): return c.Arhiva(os.path.join(s.d, n), b, 1e6)
    def ora(s, cod, h, z, minute=range(0, 60, 5), prod=r.PROD):
        for m in minute:
            for p in prod: s.S.F["radar/%s/%s_%s%02d0000%s.hdf" % (cod, cod, h, m, p)] = vol(z)
    def fa(s, a, **k): return r.ore_radar(a, s.R(), P=lambda *x: None, t=s.t, **k)
    def test_triere(s):
        """puternic: toate radarele; ploaie: Barnova si Medgidia, iarna o ora din trei; uscat: numai ora 12, dar masurat"""
        for cod in r.PRIM + r.SEC: s.ora(cod, "2027011002", 45); s.ora(cod, "2027011003", 25); s.ora(cod, "2027011004", 25); s.ora(cod, "2027011001", None)
        a = s.ar(); st, gata = s.fa(a); self = {(m["radar"], m["ora"][-2:]): (m["clasa"], m["pastrata"], m["fisiere"]) for m in a.M if m["fel"] == "ora"}; s.assertTrue(gata); s.assertEqual(self["BOB", "02"], ("puternic", True, 60)); s.assertEqual(self["MED", "03"], ("ploaie", True, 60)); s.assertEqual(self["MED", "04"], ("ploaie", False, 0)); s.assertEqual(self["BUC", "03"], ("ploaie", False, 0)); s.assertEqual(self["BAR", "01"], ("uscat", False, 0)); s.assertEqual(len(self), 16)
        n = len(s.S.cereri); s.fa(s.ar()); s.assertEqual(len(s.S.cereri) - n, 4, "a doua oara, numai listele"); s.assertFalse(c.verifica(s.ar())[1]); s.assertTrue(r.hotarare("ploaie", "MED", dt.datetime(2027, 7, 1, 4))); s.assertTrue(r.hotarare("uscat", "BAR", dt.datetime(2027, 7, 1, 12))); s.assertFalse(r.hotarare("uscat", "BUC", dt.datetime(2027, 7, 1, 12)))
    def test_ora_neincheiata(s): s.ora("BAR", "2027011005", 45); s.ora("BAR", "2027011006", 45, range(0, 30, 5)); s.t = dt.datetime(2027, 1, 10, 6, 10, tzinfo=UTC); a = s.ar(); s.fa(a); s.assertEqual([m for m in a.M if m["fel"] == "ora"], []); s.t += dt.timedelta(minutes=10); s.fa(a); s.assertEqual([m["ora"] for m in a.M if m["fel"] == "ora"], ["2027011005"])
    def test_lipsa_se_noteaza(s): s.ora("BAR", "2027011002", 45, prod=("dBZ", "V", "ZDR")); s.S.F["radar/BAR/BAR_2027011002050000V.hdf"] = vol(1, True); a = s.ar(); s.fa(a); m = [m for m in a.M if m["fel"] == "ora"][0]; s.assertEqual((m["fisiere"], m["lipsa"]), (35, 25)); s.assertEqual(sum(m["fel"] == "nevalid" for m in a.M), 1)
    def test_buget(s):
        s.ora("BAR", "2027011002", 45); a = s.ar(b=100e3)
        with s.assertRaises(c.Oprire) as e: s.fa(a)
        s.assertEqual(e.exception.cod, 4); s.assertLess(a.folosit, 110e3); s.assertFalse([m for m in a.M if m["fel"] == "ora"], "ora nu este declarata incheiata"); b = s.ar(); s.fa(b); m = [m for m in b.M if m["fel"] == "ora"][0]; s.assertEqual(m["fisiere"], 60); s.assertFalse(c.verifica(b)[1]); s.assertEqual((r.buget_radar(s.t), r.buget_radar(dt.datetime(2027, 5, 1, tzinfo=UTC))), (15e9, 45e9))
    def idx(s, k): return ('window.MERGE={"key": "%s", "run": "ICON"};\n' % k).encode()
    def test_prognoza(s):
        s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A" * 500}); a = s.ar("p"); s.assertEqual(r.prognoza(a, s.R()), "noua"); s.assertEqual(r.prognoza(s.ar("p"), s.R()), "neschimbata"); s.assertEqual(open(a.p("202701", "10", "202701100600_mg_ultima.dat"), "rb").read(), b"A" * 500)
    def test_prognoza_schimbata_in_timpul_citirii(s):
        """datele noi nu se pun sub cheia veche"""
        s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"}); f = [0]
        def inainte(p):
            if p == "p/mg_ultima.dat" and not f[0]: f[0] = 1; s.S.F.update({"p/mg_index.js": s.idx("202701100630"), "p/mg_ultima.dat": b"B"})
        s.S.inainte = inainte; a = s.ar("p"); s.assertEqual(r.prognoza(a, s.R()), "noua"); s.assertEqual([m["cheie"] for m in a.M if m["fel"] == "emitere"], ["202701100630"]); s.assertEqual(open(a.p("202701", "10", "202701100630_mg_ultima.dat"), "rb").read(), b"B")
    def test_raport(s): s.ora("BAR", "2027011002", 45); a, p = s.ar(), s.ar("p"); s.fa(a); s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"}); r.prognoza(p, s.R()); t, bun = r.raport(p, a, "2027-01-10"); s.assertTrue(bun); s.assertIn("BAR: ore masurate 1, pastrate 1", t); open(p.p("202701", "10", "202701100600_mg_ultima.dat"), "wb").write(b"X"); s.assertFalse(r.raport(p, a, "2027-01-10")[1])


if __name__ == "__main__": unittest.main()
