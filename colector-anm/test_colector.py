"""Teste pe un server HTTP real, local, cu index ca al ANM. Fisierele sunt construite (date de proba), nu date meteo. Merg pe Windows si Linux."""
import collections, datetime as dt, hashlib, http.server, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import colector_anm as c
UTC = dt.timezone.utc; R0 = c.acum().replace(minute=0, second=0, microsecond=0, hour=0)


def g1(r, h, n=2, plin=3000):
    o = b""
    for k in range(n):
        p = bytearray(28); p[2] = 28; p[8] = 33 + k; p[12], p[13], p[14], p[15] = r.year - 2000, r.month, r.day, r.hour; p[17] = 1; p[18], p[19], p[20] = h >> 8, h & 255, 10; p[24] = 21; L = 8 + 28 + plin + 4; o += b"GRIB" + L.to_bytes(3, "big") + b"\1" + bytes(p) + bytes([k + 1]) * plin + b"7777"
    return o


def g2(r, h, n=2, plin=3000):
    o = b""
    for k in range(n):
        s = lambda t, b: (len(b) + 5).to_bytes(4, "big") + bytes([t]) + b; d = r.year.to_bytes(2, "big") + bytes([r.month, r.day, r.hour, 0, 0]); x = s(1, bytes(7) + d + b"\0\1") + s(3, bytes(20)) + s(4, bytes(4) + bytes([0, 1, 2, 0, 0, 0, 0, 0, 1]) + h.to_bytes(4, "big") + bytes(12)) + s(5, bytes(10)) + s(6, b"\xff") + s(7, bytes([k + 7]) * plin) + b"7777"; o += b"GRIB\0\0\0\2" + (len(x) + 16).to_bytes(8, "big") + x
    return o


def nc(r, plin=5000):
    b = bytearray(b"\x89HDF\r\n\x1a\n" + bytes(88)); b[13] = b[14] = 8; b += r.strftime("%Y-%m-%d_%H:00:00").encode() * 2 + bytes([5]) * plin; b[40:48] = len(b).to_bytes(8, "little"); return bytes(b)


class Srv(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(s, *a): pass
    def da(s, cod, b, **h):
        s.send_response(cod); [s.send_header(k.replace("_", "-"), v) for k, v in h.items()]; s.send_header("Content-Length", str(h.pop("lung", len(b)))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        S = s.server; p = s.path[5:]; S.cereri.append((p, s.headers.get("Range")))
        if S.strica and (x := S.strica(p, s, len([1 for q, _ in S.cereri if q == p]))): return
        if p == "" or p.endswith("/"):
            n = sorted({k[len(p):].split("/")[0] + ("/" if "/" in k[len(p):] else "") for k in S.F if k.startswith(p)}); t = "<html><head><title>Index</title></head>\n<body>\n<h1>Index of /nwp/%s</h1><hr><pre><a href=\"../\">../</a>\n" % p
            for q in n: t += '<a href="%s">%s</a>%s %s\n' % (q, q, " " * 8, "29-Dec-2026 10:00 -" if q.endswith("/") else "%s %d" % (S.F[p + q][1], len(S.F[p + q][0])))
            return s.da(200, (t + "</pre><hr></body>\n</html>\n").encode())
        if p not in S.F: return s.da(404, b"nu")
        b, z = S.F[p]; et = '"%s"' % hashlib.md5(b).hexdigest(); h = {"ETag": et, "Last_Modified": "Tue, 29 Dec 2026 12:45:22 GMT"}; r = s.headers.get("Range")
        if r and s.headers.get("If-Range") == et: d = int(r[6:-1]); return s.da(206, b[d:], Content_Range="bytes %d-%d/%d" % (d, len(b) - 1, len(b)), **h)
        s.da(200, b, **h)


def marime(f):
    """fisierele din temp pot disparea intre listare si masurare: cel disparut nu are marime"""
    try: return os.path.getsize(f)
    except OSError: return 0


class Colector(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.t = t.name; s.d = os.path.join(t.name, "Arhiva ANM"); s.s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Srv); s.s.F, s.s.cereri, s.s.strica = {}, [], None; threading.Thread(target=s.s.serve_forever, daemon=True).start(); s.addCleanup(s.s.server_close); s.addCleanup(s.s.shutdown)
        s.S = json.load(open(os.path.join(c.AICI, "surse.json"), encoding="utf-8")); s.S["radacina"] = "http://127.0.0.1:%d/nwp/" % s.s.server_address[1]; m = mock.patch.object(c, "adanc", lambda b, f: ("structura", {})); m.start(); s.addCleanup(m.stop); s.somn = []; r = R0
        for h in (0, 1, 2): s.pune("alaro4/alaro4_grib_%s_%02d" % (r.strftime("%Y%m%d%H"), h), g1(r, h)); s.pune("icon2.8km/00/icon_%02d%02d_00" % (h // 24, h), g2(r, h)); s.pune("wrf3km/wrf_3km_00_%02d.nc" % h, nc(r, 5000 + h)); s.pune("cosmo2.8km/06/cosmo_2.8km_00%02d_06" % h, g1(r + dt.timedelta(hours=6), h))
        for m in ("cosmo7km/12/cosmo_7km_0000_12", "wrf1km/wrf_1km_00_00.nc", "wrf7km/wrf_7km_00_00.nc"): s.pune(m, nc(r, 700 + sum(m.encode())) if m.endswith("nc") else g1(r + dt.timedelta(hours=12), 0))
    def pune(s, p, b, z="29-Dec-2026 10:00"): s.s.F[p] = (b, z)
    def ar(s, buget=1e9, liber=1e6): return c.Arhiva(s.d, buget, liber)
    def ia(s, **k): a = s.ar(**k); R = c.Retea(0, somn=s.somn.append, termen=5); return (a,) + c.colecteaza(a, R, s.S, P=lambda *x: None)
    def fisiere(s): return sorted(os.path.relpath(os.path.join(a, f), s.d).replace(os.sep, "/") for a, _, F in os.walk(s.d) for f in F if f not in ("manifest.jsonl", c.MARCAJ))
    def nr(s, st, fel): return sum(x[fel] for x in st["modele"].values())

    def test_aduce_tot_si_nu_repeta(s):
        a, st, gata = s.ia(); s.assertTrue(gata); s.assertEqual(s.nr(st, "nou"), 15); F = s.fisiere(); s.assertEqual(len(F), 15); z = R0.strftime("%Y%m%d"); s.assertIn("icon2.8km/%s00/00_icon_0001_00" % z, F); s.assertIn("cosmo2.8km/%s06/06_cosmo_2.8km_0002_06" % z, F); s.assertIn("wrf3km/%s00/wrf_3km_00_02.nc" % z, F)
        m = [x for x in a.M if x["fel"] == "arhivat" and x["cale"].endswith("icon_0002_00")][0]; b = s.s.F["icon2.8km/00/icon_0002_00"][0]; s.assertEqual((m["sha256"], m["octeti"], m["rulare"], m["termen_h"], m["scris_pe_server"], m["mesaje"], m["format"]), (hashlib.sha256(b).hexdigest(), len(b), c.iso(R0), 2, "2026-12-29T12:45:22Z", 2, "GRIB2")); s.assertEqual(open(os.path.join(s.d, m["cale"]), "rb").read(), b); s.assertLessEqual(m["prima_observare"], m["receptie"])
        n = len(s.s.cereri); a, st, gata = s.ia(); s.assertTrue(gata); s.assertEqual(s.nr(st, "neschimbat"), 15); s.assertFalse([x for x in s.s.cereri[n:] if not x[0].endswith("/") and x[0]], "a doua oara citeste numai indexurile"); s.assertEqual(s.fisiere(), F)
    def test_rularea_urmatoare_cu_acelasi_nume(s):
        """la ANM numele nu are data: noua rulare inlocuieste fisierul pe server; in arhiva raman amandoua"""
        s.ia(); F = s.fisiere(); r = R0 + dt.timedelta(days=1); s.pune("icon2.8km/00/icon_0001_00", g2(r, 1), "30-Dec-2026 03:00"); a, st, _ = s.ia(); s.assertEqual(s.nr(st, "nou"), 1); s.assertEqual(set(s.fisiere()) - set(F), {"icon2.8km/%s/00_icon_0001_00" % r.strftime("%Y%m%d%H")}); s.assertLessEqual(set(F), set(s.fisiere()))
    def test_revizie_si_duplicat(s):
        s.ia(); p = "alaro4/alaro4_grib_%s_01" % R0.strftime("%Y%m%d%H"); v = s.s.F[p][0]; f = "alaro4/%s/alaro4_grib_%s_01" % ((R0.strftime("%Y%m%d%H"),) * 2); s.pune(p, g1(R0, 1, 3), "30-Dec-2026 10:00"); a, st, _ = s.ia(); s.assertEqual(s.nr(st, "revizie"), 1); s.assertEqual(open(os.path.join(s.d, f), "rb").read(), v, "originalul nu se inlocuieste"); s.assertEqual(len([x for x in s.fisiere() if "__rev_" in x]), 1)
        s.pune(p, v, "31-Dec-2026 10:00"); a, st, _ = s.ia(); s.assertEqual(s.nr(st, "duplicat"), 1); s.assertEqual(len([x for x in s.fisiere() if "_01" in x and "alaro" in x]), 2)
    def test_fisiere_rele(s):
        r = R0; b = g2(r, 1); q = "icon2.8km/00/icon_0001_00"; rele = {"gol": b"", "taiat": b[:-500], "la limita de mesaj, dar alt sfarsit": b[:-4] + b"0000", "alt termen": g2(r, 2, 3), "alta rulare": g2(r + dt.timedelta(hours=6), 1), "pagina de eroare": b"<html>eroare</html>", "octeti straini": b + b"abc", "doua rulari": g2(r, 1, 1) + g2(r - dt.timedelta(days=1), 1, 1)}
        for n, x in rele.items():
            with s.subTest(n):
                shutil.rmtree(s.d, ignore_errors=True); s.pune(q, x); a, st, gata = s.ia(); s.assertFalse(gata); s.assertEqual(s.nr(st, "nevalid"), 1); s.assertFalse([f for f in s.fisiere() if f.endswith("icon_0001_00") or f.endswith(".part")]); s.assertEqual(s.nr(st, "nou"), 14)
                s.pune(q, b, "29-Dec-2026 11:00"); a, st, gata = s.ia(); s.assertTrue(gata); s.assertEqual(s.nr(st, "nou"), 1)
        w = "wrf3km/wrf_3km_00_01.nc"; x = nc(r, 9000); s.pune(w, x[:-100], "29-Dec-2026 12:00"); a, st, _ = s.ia(); s.assertIn("HDF5 taiat", list(st["motive"])[0])
        for _ in range(5): a, st, _ = s.ia()
        s.assertEqual(sum(m["fel"] == "nevalid" and w in m["url"] for m in a.M), 3, "acelasi fisier stricat se cere de cel mult trei ori")
    def test_alaro_alta_rulare_decat_in_nume(s): s.pune("alaro4/alaro4_grib_%s_01" % R0.strftime("%Y%m%d%H"), g1(R0 - dt.timedelta(days=1), 1)); a, st, _ = s.ia(); s.assertIn("alta rulare decat in nume", list(st["motive"])[0])
    def test_intrerupere_si_reluare(s):
        q = "icon2.8km/00/icon_0002_00"; b = g2(R0, 2, 2, 1_500_000); s.pune(q, b)
        def taie(p, h, k):
            if p == q and k == 1: h.send_response(200); h.send_header("Content-Length", str(len(b))); h.send_header("ETag", '"%s"' % hashlib.md5(b).hexdigest()); h.end_headers(); h.wfile.write(b[:2_000_000]); h.wfile.flush(); h.connection.close(); return True
        s.s.strica = taie; a, st, gata = s.ia(); s.assertTrue(gata); r = [x[1] for x in s.s.cereri if x[0] == q]; s.assertEqual(len(r), 2); s.assertTrue(r[1].startswith("bytes=") and int(r[1][6:-1]) > 0); m = [x for x in a.M if x["fel"] == "arhivat" and "icon_0002" in x["cale"]][0]; s.assertEqual(m["sha256"], hashlib.sha256(b).hexdigest())
    def test_partea_ramasa_se_numara(s):
        """dupa toate reincercarile, partea adusa si eticheta raman in temp, se numara in spatiul folosit si apar in raport; pornirea urmatoare reia de la ea"""
        q = "icon2.8km/00/icon_0002_00"; b = g2(R0, 2, 2, 1_500_000); s.pune(q, b); f = lambda a: sum(os.path.getsize(os.path.join(x, y)) for x, _, F in os.walk(a.d) for y in F if y != "lacat")
        def taie(p, h, k):
            if p != q: return
            if h.headers.get("Range"): h.send_response(503); h.send_header("Content-Length", "0"); h.end_headers(); return True
            h.send_response(200); h.send_header("Content-Length", str(len(b))); h.send_header("ETag", '"%s"' % hashlib.md5(b).hexdigest()); h.end_headers(); h.wfile.write(b[:2_000_000]); h.wfile.flush(); h.connection.close(); return True
        s.s.strica = taie; a, st, gata = s.ia(); s.assertFalse(gata); T_ = os.listdir(a.p("temp")); s.assertEqual(sorted(x.rsplit(".", 1)[1] for x in T_), ["etag", "part"]); s.assertEqual(a.folosit, f(a) ); s.assertIn("Fisiere temporare: 2", c.raport(a, s.S)[0]); n = len(s.s.cereri); s.s.strica = None
        a, st, gata = s.ia(); s.assertTrue(gata); s.assertTrue([x for x in s.s.cereri[n:] if x[0] == q][0][1].startswith("bytes=")); s.assertEqual(os.listdir(a.p("temp")), []); s.assertEqual(a.folosit, f(a)); s.assertNotIn("Fisiere temporare", c.raport(a, s.S)[0])
    def test_inlocuit_in_timpul_descarcarii(s):
        """intre intrerupere si reluare serverul primeste rularea noua: nu se lipesc jumatati din doua fisiere"""
        q = "icon2.8km/00/icon_0002_00"; b, n = g2(R0, 2, 2, 1_500_000), g2(R0 + dt.timedelta(days=1), 2, 2, 1_500_000); s.pune(q, b)
        def taie(p, h, k):
            if p == q and k == 1: h.send_response(200); h.send_header("Content-Length", str(len(b))); h.send_header("ETag", '"%s"' % hashlib.md5(b).hexdigest()); h.end_headers(); h.wfile.write(b[:2_000_000]); h.wfile.flush(); h.connection.close(); s.pune(q, n, "30-Dec-2026 03:00"); return True
        s.s.strica = taie; a, st, gata = s.ia(); m = [x for x in a.M if x["fel"] == "arhivat" and "icon_0002" in x["cale"]]; s.assertEqual([x["sha256"] for x in m], [hashlib.sha256(n).hexdigest()])
    def test_429_503_si_server_cazut(s):
        s.s.strica = lambda p, h, k: (h.da(429, b"", Retry_After="120"), True)[1] if p.endswith("icon_0001_00") and k == 1 else (h.da(503, b""), True)[1] if p.endswith("icon_0002_00") and k == 1 else None
        a, st, gata = s.ia(); s.assertTrue(gata); s.assertIn(120, s.somn); s.s.strica = lambda p, h, k: (h.da(500, b""), True)[1]; F = s.fisiere(); a = s.ar(); R = c.Retea(0, somn=s.somn.append)
        with s.assertRaises((ConnectionError, c.Oprire)): c.colecteaza(a, R, s.S, P=lambda *x: None)
        s.assertEqual(s.fisiere(), F)
    def test_index_taiat(s):
        def f(p, h, k):
            if p == "icon2.8km/00/": h.da(200, b"<h1>Index of /nwp/</h1><pre>"); return True
        s.s.strica = f; a, st, gata = s.ia(); s.assertFalse(gata); s.assertEqual(st["modele"]["icon2.8km"]["index necitit"], 1); s.assertEqual(s.nr(st, "nou"), 12, "celelalte modele merg mai departe")
    def test_model_nou(s):
        for k in range(9): s.pune("arome1km/00/arome_%02d" % k, g2(R0, k, 3)) 
        s.pune("arome1km/citeste.txt", b"text"); a, st, _ = s.ia(); s.assertEqual(st["modele"]["arome1km (NOU)"]["fisiere pe server"], 10); s.assertEqual(st["modele"]["arome1km (NOU)"]["nou"], 10); s.assertIn("MODELE NOI, arhivate in limita a 400 MB pe zi fiecare: arome1km", c.raport(a, s.S)[0]); s.assertEqual([len(m["fisiere"]) for m in a.M if m["fel"] == "inventar"], [10])
        a, st, _ = s.ia(); s.assertEqual(st["modele"]["arome1km (NOU)"]["nou"], 0); s.assertEqual(sum(m["fel"] == "inventar" for m in a.M), 1, "inventarul, o data pe zi")
    def test_model_nou_peste_limita(s):
        """limita pe zi si model se tine; termenele mici intra intai, restul se numara; a doua pornire a zilei nu o depaseste"""
        for k in (0, 1, 2, 10): s.pune("arome1km/00/arome_%d" % k, g2(R0, k, 3))
        n = len(g2(R0, 1, 3)); s.S["necunoscute"] = {"mb_pe_zi_si_model": 2.5 * max(n, 1024) / 1e6, "gb_in_total": 8}
        for _ in range(2): a, st, _ = s.ia(); s.assertEqual(sorted(m["url"].rsplit("_", 1)[1] for m in a.M if m["fel"] == "arhivat" and m["model"] == "arome1km"), ["0", "1"]); s.assertEqual(st["modele"]["arome1km (NOU)"]["peste limita zilei"], 2)
    def test_plafonul_tine_si_cu_marime_lipsa(s):
        """reauditul 8227615205: indexul nu da marimea ori o da prea mica; plafonul se judeca dupa marimea reala anuntata la descarcare"""
        for k in range(4): s.pune("arome1km/00/arome_%d" % k, g2(R0, k, 3))
        n = len(g2(R0, 1, 3)); lista = c.Retea.lista
        for fals in ("-", "1"):
            s.S["necunoscute"] = {"mb_pe_zi_si_model": 2.5 * n / 1e6, "gb_in_total": 8}
            with mock.patch.object(c.Retea, "lista", lambda q, u: [(x, i if "arome" not in x or x.endswith("/") else "10-Jan-2027 10:00 " + fals) for x, i in lista(q, u)]): a, st, _ = s.ia()
            A = [m for m in a.M if m["fel"] == "arhivat" and m["model"] == "arome1km"]; s.assertEqual(len(A), 2); s.assertLessEqual(sum(m["octeti"] for m in A), 2.5 * n); s.assertGreaterEqual(st["modele"]["arome1km (NOU)"]["peste limita zilei"], 2)
        s.S["necunoscute"] = {"mb_pe_zi_si_model": 400, "gb_in_total": 3.5 * n / 1e9}; a, st, _ = s.ia(); q = sum(m["octeti"] for m in a.M if m["fel"] == "arhivat" and m["model"] == "arome1km"); s.assertTrue(2 * n - 9 <= q <= 3.5 * n, "limita tuturor modelelor noi")
    def test_plafonul_pe_octetii_primiti(s):
        """auditul 8230396098: raspuns fara marime, trunchiat sau mai mare decat plafonul: refuz controlat, fara fisiere temporare ramase"""
        x = g2(R0, 0, 3); n = len(x); s.pune("arome1km/00/arome_0", x); s.S["necunoscute"] = {"mb_pe_zi_si_model": 1.5 * n / 1e6, "gb_in_total": 8}; T = lambda a: [f for f in os.listdir(a.p("temp")) if "arome" in f or f.endswith((".part", ".etag"))] if os.path.isdir(a.p("temp")) else []
        def fara(p, h, k):
            if "arome_0" not in p: return
            h.send_response(200); h.send_header("Connection", "close"); h.end_headers(); h.wfile.write(x * 50); h.close_connection = True; return True
        s.s.strica = fara; a, st, _ = s.ia(); s.assertEqual(st["modele"]["arome1km (NOU)"]["nevalid"], 1); s.assertEqual(T(a), []); s.assertFalse([m for m in a.M if m["fel"] == "arhivat" and m["model"] == "arome1km"])
        s.s.strica = lambda p, h, k: "arome_0" in p and (h.da(200, x * 50), True)[1]; a = s.ar(); q = c.loc_nou(a, s.S, "arome1km", c.iso(c.acum())[:10]); s.assertEqual(q, int(1.5 * n)); f = a.p("temp", "z.part"); s.assertRaises(c.Plafon, c.Retea(0, somn=lambda z: None).adu, s.S["radacina"] + "arome1km/00/arome_0", f, a, q); s.assertFalse(os.path.exists(f), "nimic scris")
        def taiat(p, h, k):
            if "arome_0" in p and k == 1: h.send_response(200); h.send_header("Content-Length", str(n)); h.end_headers(); h.wfile.write(x[:n // 2]); h.wfile.flush(); h.close_connection = True; return True
        s.s.strica = taiat; s.s.cereri.clear(); shutil.rmtree(s.d); a, st, _ = s.ia(); A = [m for m in a.M if m["fel"] == "arhivat" and m["model"] == "arome1km"]; s.assertEqual([m["sha256"] for m in A], [hashlib.sha256(x).hexdigest()]); s.assertEqual(T(a), [])
    def test_model_disparut(s): [s.s.F.pop(k) for k in list(s.s.F) if k.startswith("wrf1km")]; a, st, gata = s.ia(); s.assertTrue(gata); s.assertEqual(s.nr(st, "nou"), 14)
    def test_buget_si_rezerva(s):
        n = len(s.s.F); a = s.ar(buget=40000)
        with s.assertRaises(c.Oprire) as e: c.colecteaza(a, c.Retea(0, somn=s.somn.append), s.S, P=lambda *x: None)
        s.assertEqual(e.exception.cod, 4); s.assertLess(len([m for m in a.M if m["fel"] == "arhivat"]), n); u = sum(os.path.getsize(os.path.join(x, f)) for x, _, F in os.walk(s.d) for f in F); s.assertLess(u, 44000); F = [f for f in s.fisiere() if not f.startswith("temp/")]; s.ia(); s.assertLessEqual(set(F), set(s.fisiere()), "nimic sters")
        shutil.rmtree(s.d); U = collections.namedtuple("U", "total used free")
        with mock.patch.object(c.shutil, "disk_usage", lambda p: U(2e11, 1e11, 5e10 + 1e6)), s.assertRaises(c.Oprire) as e: c.Arhiva(s.d, 3e10, 5e10)
        s.assertEqual(e.exception.cod, 4); s.assertFalse(os.path.exists(s.d))
    def test_limita_aprobata(s):
        """90 GB (31.12.2026): valoarea implicita, folosita si de sarcina programata si de raport; peste ea se refuza"""
        s.assertEqual(c.BUGET_GB, 90); U = collections.namedtuple("U", "total used free"); s.ia(); vazut = []; real = c.Arhiva
        with mock.patch.dict(os.environ), mock.patch.object(c.shutil, "disk_usage", lambda p: U(5e11, 1e11, 2e11)), mock.patch.object(c, "Arhiva", lambda d, b, l: vazut.append((b, l)) or real(d, b, l)):
            os.environ.pop("COLECTOR_PROBA", None); s.assertEqual(c.main(["--dosar", s.d, "--buget-gb", "91", "--raport"]), 2); s.assertEqual(c.main(["--dosar", s.d, "--liber-gb", "49", "--raport"]), 2); s.assertFalse(vazut); s.assertIn(c.main(["--dosar", s.d, "--raport"]), (0, 1)); s.assertEqual(set(vazut), {(90e9, 50e9)})
        r = [f for f in os.listdir(os.path.join(s.d, "rapoarte")) if f.startswith("RAPORT_")][0]; s.assertIn("din bugetul de 90 GB", open(os.path.join(s.d, "rapoarte", r), encoding="utf-8").read())
    def test_discul_se_umple_in_timpul_descarcarii(s):
        q = "icon2.8km/00/icon_0000_00"; s.pune(q, g2(R0, 0, 2, 3_000_000)); a = s.ar(); n = [0]; real = shutil.disk_usage; U = collections.namedtuple("U", "total used free")
        def du(p): n[0] += os.path.exists(os.path.join(s.d, "temp")) and any(os.path.getsize(os.path.join(s.d, "temp", f)) > 2e6 for f in os.listdir(os.path.join(s.d, "temp"))); return U(1, 1, 5e5 if n[0] else 1e10)
        with mock.patch.object(c.shutil, "disk_usage", du), s.assertRaises(c.Oprire): c.colecteaza(a, c.Retea(0, somn=s.somn.append), s.S, P=lambda *x: None)
        s.assertFalse([f for f in s.fisiere() if f.endswith("icon_0000_00")]); s.assertEqual(shutil.disk_usage, real); a, st, gata = s.ia(); s.assertTrue(gata); s.assertTrue([x for x in s.s.cereri if x[0] == q and x[1]], "reia de unde a ramas")
    def test_dosar_strain_si_manifest_stricat(s):
        os.makedirs(s.d); open(os.path.join(s.d, "al_meu.txt"), "w").write("x")
        with s.assertRaises(c.Oprire): s.ar()
        s.assertEqual(os.listdir(s.d), ["al_meu.txt"]); os.remove(os.path.join(s.d, "al_meu.txt")); s.ia(); p = os.path.join(s.d, "manifest.jsonl"); b = open(p, "rb").read(); open(p, "ab").write(b'{"la":"2027-01-0'); a, st, gata = s.ia(); s.assertTrue(gata); s.assertEqual(s.nr(st, "neschimbat"), 15); open(p, "wb").write(b"{stricat\n" + b)
        with s.assertRaises(c.Oprire): s.ar()
    def test_verificare_si_raport(s):
        a, st, _ = s.ia(); t, bun = c.raport(a, s.S); s.assertTrue(bun); s.assertIn("icon2.8km", t); s.assertIn("lipsesc niciunul", t); s.assertEqual(c.verifica(a)[1:], ([], [])); f = os.path.join(s.d, [m for m in a.M if m["fel"] == "arhivat"][0]["cale"]); open(f, "r+b").write(b"X"); s.assertEqual(len(c.verifica(a)[1]), 1); s.assertFalse(c.raport(a, s.S)[1]); del s.s.F["icon2.8km/00/icon_0001_00"]
        shutil.rmtree(s.d); a, _, _ = s.ia(); s.assertRegex(c.raport(a, s.S)[0], r"icon2.8km .*lipsesc 1;")
    def proces(s, *x): q = os.path.join(s.t, "surse.json"); json.dump(s.S, open(q, "w")); return [sys.executable, os.path.join(c.AICI, "colector_anm.py"), "--dosar", s.d, "--surse", q, *x]
    def test_proces_omorat_si_doua_porniri(s):
        E = {**os.environ, "COLECTOR_PROBA": "structura"}; q = "icon2.8km/00/icon_0002_00"; b = g2(R0, 2, 2, 2_500_000); s.pune(q, b)
        def incet(p, h, k):
            if p == q and k == 1:
                h.send_response(200); h.send_header("Content-Length", str(len(b))); h.send_header("ETag", '"%s"' % hashlib.md5(b).hexdigest()); h.end_headers()
                try:
                    for i in range(0, len(b), 100000): h.wfile.write(b[i:i + 100000]); time.sleep(.2)
                except OSError: pass
                return True
        s.s.strica = incet; P = subprocess.Popen(s.proces("--liber-gb", "0.001"), env=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT); t = time.time(); T = os.path.join(s.d, "temp")
        while time.time() - t < 60 and not (os.path.isdir(T) and any(marime(os.path.join(T, f)) > 1e6 for f in os.listdir(T))): time.sleep(.1)
        r = subprocess.run(s.proces("--liber-gb", "0.001"), env=E, capture_output=True, text=True); s.assertEqual(r.returncode, 7, r.stdout + r.stderr); P.kill(); P.communicate(); r = subprocess.run(s.proces("--liber-gb", "0.001"), env=E, capture_output=True, text=True); s.assertIn(r.returncode, (0, 1), r.stdout + r.stderr); a = s.ar(); s.assertEqual(sum(m["fel"] == "arhivat" and m["sha256"] == hashlib.sha256(b).hexdigest() for m in a.M), 1); s.assertFalse(c.verifica(a)[1]); s.assertTrue([f for f in s.fisiere() if f.startswith("rapoarte/RAPORT_")])
    def test_praguri(s): self = subprocess.run(s.proces("--liber-gb", "20"), env={k: v for k, v in os.environ.items() if k != "COLECTOR_PROBA"}, capture_output=True, text=True); s.assertEqual(self.returncode, 2); s.assertFalse(os.path.exists(s.d))


if __name__ == "__main__": unittest.main()
