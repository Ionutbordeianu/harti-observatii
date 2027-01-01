"""Testele colectorului de radar si prognoze, pe server local. Volume construite, nu date meteo."""
import datetime as dt, http.server, io, os, shutil, sys, tempfile, threading, unittest
import h5py, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import colector_anm as c, colector_radar as r
UTC = dt.timezone.utc


def vol(z, taiat=False, prod="dBZ", moment="202701100000", porti=(80, 120), az=360):
    """12 elevatii la Barnova; z = valoarea in dBZ intre portile date (20-30 km) pe primele az azimuturi, sau None"""
    f = io.BytesIO()
    with h5py.File(f, "w") as h:
        h.create_group("what").attrs.update(date=np.bytes_(moment[:8]), time=np.bytes_(moment[8:] + "00"), object=np.bytes_("PVOL")); h.create_group("where").attrs.update(lat=47.012, lon=27.583)
        for k in range(12):
            v = np.zeros((360, 1000), np.uint8)
            if z is not None: v[:az, porti[0]:porti[1]] = int((z + 32) * 2)
            g = h.create_group("dataset%d" % (k + 1)); g.create_group("where").attrs.update(elangle=.5 + k, rscale=250.); d = g.create_group("data1"); d.create_dataset("data", data=v, compression=1); d.create_group("what").attrs.update(gain=.5, offset=-32., nodata=255, undetect=0, quantity=np.bytes_(r.MARIME[prod]))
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
    def nume(s, cod, k, p): return "radar/%s/%s_%s0000%s.hdf" % (cod, cod, k, p)
    def ora(s, cod, h, z, minute=range(0, 60, 5), prod=r.PROD, **k):
        for m in minute:
            for p in prod: s.S.F[s.nume(cod, "%s%02d" % (h, m), p)] = vol(z, prod=p, moment="%s%02d" % (h, m), **k)
    def fa(s, a, **k): return r.ore_radar(a, s.R(), P=lambda *x: None, t=s.t, **k)
    def st(s, a): return {(m["radar"], m["ora"][-2:]): m for m in a.M if m["fel"] == "stare" and m["ora"][:8] == "20270110"}
    def fis(s, a, cod, h): return sum(m["fel"] == "arhivat" and m["url"].startswith("%s_20270110%s" % (cod, h)) for m in a.M)
    def tot(s, z=None, ore=range(0, 6), **k):
        for cod in r.PRIM + r.SEC:
            for h in ore: s.ora(cod, "20270110%02d" % h, z, **k)
    def test_triere(s):
        """puternic: toate radarele; ploaie: Barnova si Medgidia, iarna o ora din trei; istoricul si contextul episodului"""
        s.tot()
        for cod in r.PRIM + r.SEC: s.ora(cod, "2027011003", 45); s.ora(cod, "2027011000", 25)
        a = s.ar(); st, gata = s.fa(a); x = s.st(a); s.assertTrue(gata); s.assertEqual({m["stare"] for m in x.values()}, {"complet"}); s.assertEqual([x[k, "03"]["mod"] for k in r.PRIM + r.SEC], ["tot"] * 4); s.assertEqual([x[k, "00"]["mod"] for k in r.PRIM + r.SEC], ["tot", "tot", "reflectivitate", "reflectivitate"]); s.assertEqual([x["BAR", h]["mod"] for h in ("01", "02", "04", "05")], ["tot", "tot", "reflectivitate", "reflectivitate"]); s.assertEqual((s.fis(a, "BOB", "03"), s.fis(a, "BAR", "04")), (60, 12))
        n = len(s.S.cereri); s.fa(s.ar()); s.assertEqual(len(s.S.cereri) - n, 4, "a doua oara, numai listele"); s.assertFalse(c.verifica(s.ar())[1])
    def test_kdp_intarziat(s):
        """auditul B47-7: KDP 12:25 apare dupa prima trecere si trebuie adus, singur"""
        s.ora("BAR", "2027011003", 45); n = s.nume("BAR", "202701100325", "KDP"); b = s.S.F.pop(n); a = s.ar(); s.fa(a); m = s.st(a)["BAR", "03"]; s.assertEqual((m["stare"], m["lipsa"], s.fis(a, "BAR", "03")), ("incomplet", ["25KDP"], 59))
        s.S.F[n] = b; s.S.cereri.clear(); s.fa(s.ar()); s.assertEqual([x for x in s.S.cereri if x.endswith(".hdf")], [n]); a = s.ar(); s.assertEqual((s.st(a)["BAR", "03"]["stare"], s.fis(a, "BAR", "03")), ("complet", 60))
    def test_moment_intreg_lipsa_si_expirare(s):
        s.ora("BAR", "2027011003", 45, [m for m in range(0, 60, 5) if m != 25]); s.ora("BAR", "2027011004", None); a = s.ar(); s.fa(a); m = s.st(a)["BAR", "03"]; s.assertEqual((m["stare"], len(m["lipsa"]), m["scanari_nemasurate"], m["asteptate"]), ("incomplet", 5, ["25"], 60))
        for k in [k for k in s.S.F if "BAR_2027011003" in k]: del s.S.F[k]
        s.fa(a); m = s.st(s.ar())["BAR", "03"]; s.assertEqual((m["stare"], len(m["lipsa"])), ("incomplet definitiv", 5)); n = len(a.M); s.fa(a); s.assertEqual(len(a.M), n)
    def test_ora_fara_niciun_fisier(s): s.ora("BAR", "2027011002", None); s.ora("BAR", "2027011004", None); a = s.ar(); s.fa(a); m = s.st(a)["BAR", "03"]; s.assertEqual((m["stare"], m["clasa"], len(m["scanari_nemasurate"])), ("incomplet", "netriat", 12))
    def test_fisa_veche_se_reexamineaza(s): s.ora("BAR", "2027011003", 45); a = s.ar(); a.noteaza(fel="ora", radar="BAR", ora="2027011003", clasa="puternic", pastrata=True, momente=12, fisiere=59, lipsa=1, km2_20dBZ=1, km2_40dBZ=1); s.fa(a); s.assertEqual(s.fis(a, "BAR", "03"), 60)
    def test_celula_rapida(s): s.ora("BAR", "2027011003", None); s.ora("BAR", "2027011003", 45, [15]); a = s.ar(); s.fa(a); m = s.st(a)["BAR", "03"]; s.assertEqual((m["clasa"], m["mod"]), ("puternic", "tot"))
    def test_celula_mica_la_galati(s):
        """5 km2 la 182 km sud-sud-est de Barnova, langa Galati, se pastreaza; aceeasi celula spre nord, nu"""
        s.ora("BAR", "2027011003", None); s.ora("BAR", "2027011004", None)
        for h, a0 in (("03", 168), ("04", 348)):
            for m in (20,):
                b = io.BytesIO(vol(None, moment="20270110%s20" % h))
                with h5py.File(b, "r+") as f:
                    for x in range(12): f["dataset%d/data1/data" % (x + 1)][a0:a0 + 2, 700:704] = 160
                s.S.F[s.nume("BAR", "20270110%s20" % h, "dBZ")] = b.getvalue()
        a = s.ar(); s.fa(a); x = s.st(a); s.assertEqual((x["BAR", "03"]["clasa"], x["BAR", "04"]["clasa"]), ("celula mica", "fara ecou")); s.assertGreaterEqual(x["BAR", "03"]["maxime"][4], 4)
    def test_martor(s):
        """esantionul fix nu depinde de ecou: o ora pe zi, la un radar, raspandit pe toate orele"""
        Z = [dt.datetime(2027, 1, 1, tzinfo=UTC) + dt.timedelta(days=k) for k in range(365)]; M = [r.martor(z) for z in Z]; s.assertEqual(len({h for _, h in M}), 24); s.assertGreater(min(sum(m[0] == k for m in M) for k in r.PRIM), 150); cod, h = M[9]; s.t = dt.datetime(2027, 1, 11, 6, tzinfo=UTC); s.ora(cod, "20270110%02d" % h, None); a = s.ar(); s.fa(a); m = s.st(a)[cod, "%02d" % h]; s.assertEqual((m["mod"], m["motiv"], m["clasa"]), ("tot", "martor", "fara ecou"))
        for cl in ("puternic", "ploaie", "ecou slab", "fara ecou", "netriat", "celula mica"): s.assertTrue(r.hotarare(cl, cod, Z[9].replace(hour=h)))
    def test_marimea_si_momentul(s):
        s.ora("BAR", "2027011003", 45); s.S.F[s.nume("BAR", "202701100305", "V")] = vol(45, prod="ZDR", moment="202701100305"); s.S.F[s.nume("BAR", "202701100310", "V")] = vol(45, prod="V", moment="202701100300"); s.S.F[s.nume("BAR", "202701100315", "V")] = vol(45, True, "V", "202701100315"); a = s.ar(); s.fa(a); s.assertEqual(s.st(a)["BAR", "03"]["lipsa"], ["05V", "10V", "15V"]); s.assertEqual(len([m for m in a.M if m["fel"] == "nevalid"]), 3)
        for _ in range(8): s.fa(a)
        s.assertEqual(len([m for m in a.M if m["fel"] == "nevalid"]), 18, "cel mult 6 incercari"); s.S.F[s.nume("BAR", "202701100320", "V")]; s.assertEqual(s.fis(a, "BAR", "03"), 57)
    def test_imaginea_de_la_23_55(s):
        """ANM: la 23:55 fisierul are obiectul IMAGE. Nu se cere la nesfarsit, nu trece drept volum si ora nu ramane vesnic incompleta"""
        s.ora("BAR", "2027010923", 45)
        for p in r.PROD:
            b = io.BytesIO(vol(None, prod=p, moment="202701092355"))
            with h5py.File(b, "r+") as f: f["what"].attrs["object"] = np.bytes_("IMAGE"); del f["where"]
            s.S.F[s.nume("BAR", "202701092355", p)] = b.getvalue()
        a = s.ar(); s.fa(a); m = [m for m in a.M if m["fel"] == "stare" and m["ora"] == "2027010923"][-1]; s.assertEqual((m["stare"], m["fara_volum_la_sursa"], m["lipsa"], m["scanari_nemasurate"], sum(x["fel"] == "arhivat" and "10923" in x["url"] for x in a.M)), ("complet", ["55"], [], [], 60)); s.assertEqual(sum(bool(x.get("imagine")) for x in a.M), 5); s.S.cereri.clear(); s.fa(s.ar()); s.assertFalse([x for x in s.S.cereri if x.endswith(".hdf")])
    def test_imagine_la_alta_ora(s):
        """exceptia este numai pentru 23:55; in rest imaginea este fisier nevalid si se cere din nou"""
        s.ora("BAR", "2027011003", 45); n = s.nume("BAR", "202701100325", "KDP"); bun = s.S.F[n]; b = io.BytesIO(bun)
        with h5py.File(b, "r+") as f: f["what"].attrs["object"] = np.bytes_("IMAGE")
        s.S.F[n] = b.getvalue(); a = s.ar(); s.fa(a); s.assertEqual((s.st(a)["BAR", "03"]["lipsa"], s.st(a)["BAR", "03"]["stare"]), (["25KDP"], "incomplet")); s.S.F[n] = bun; a = s.ar(); s.fa(a); s.assertEqual(s.st(a)["BAR", "03"]["stare"], "complet")
    def test_manifestul_nu_ajunge(s):
        """un fisier sters si unul stricat pe disc se gasesc si se refac; cel stricat ramane neatins, alaturi"""
        s.ora("BAR", "2027011003", 45); a = s.ar(); s.fa(a); M = [m for m in a.M if m["fel"] == "arhivat"]; p, q = a.p(M[0]["cale"]), a.p(M[1]["cale"]); os.remove(p); b = open(q, "rb").read(); open(q, "wb").write(b[:-1] + b"?")
        os.remove(a.p("verificare.json")) if os.path.exists(a.p("verificare.json")) else None; a = s.ar(); s.fa(a); D = [m for m in a.M if m["fel"] == "defect"]; s.assertEqual({m["motiv"] for m in D}, {"lipseste de pe disc", "alt continut pe disc"}); a = s.ar(); s.assertEqual(len(r.integritate(a)), 60); s.assertTrue(open(q, "rb").read().endswith(b"?")); s.assertEqual(s.st(a)["BAR", "03"]["stare"], "complet"); n = len(a.M); s.fa(a); s.assertEqual(len(a.M), n)
    def test_defect_dupa_expirare(s):
        s.ora("BAR", "2027011003", 45); s.ora("BAR", "2027011004", None); a = s.ar(); s.fa(a); m = next(m for m in a.M if m["fel"] == "arhivat" and "11003" in m["url"]); os.remove(a.p(m["cale"])); [s.S.F.pop(k) for k in list(s.S.F) if "BAR_2027011003" in k]; a = s.ar(); st, gata = s.fa(a); s.assertFalse(gata); s.assertEqual(st["fisiere defecte pe disc, inca nerefacute"], 1); s.assertEqual(s.st(a)["BAR", "03"]["stare"], "incomplet definitiv"); t, k = r.raport(s.ar("p"), a, "2027-01-10"); s.assertIn("integritate, radar: 71 fisiere active, defecte nerefacute 1", t); s.assertIn("defecte istorice, deja refacute 0", t); s.assertEqual(k, 5)
    def test_fara_h5py(s):
        from unittest import mock
        s.ora("BAR", "2027011003", 45); a = s.ar()
        with mock.patch.dict(sys.modules, {"h5py": None}): st, gata = s.fa(a)
        s.assertFalse(gata); s.assertIn("oprit, lipseste h5py", st); s.assertEqual(a.M, [])
    def test_ora_neincheiata(s): s.ora("BAR", "2027011004", 45); s.ora("BAR", "2027011005", 45); s.t = dt.datetime(2027, 1, 10, 6, 5, tzinfo=UTC); a = s.ar(); s.fa(a); s.assertEqual([k[1] for k in s.st(a)], ["04"]); s.t += dt.timedelta(minutes=5); s.fa(a); s.assertIn(("BAR", "05"), s.st(a))
    def test_timp_putin(s):
        """fara timp nu se pierde nimic: ora ramane incompleta si se reia"""
        s.ora("BAR", "2027011003", 45); a = s.ar(); T = [0.]
        def ceas(): T[0] += 1; return T[0]
        s.t = dt.datetime(2027, 1, 10, 4, 30, tzinfo=UTC); n = 0
        while s.fa(a, minute=.5, ceas=ceas) and s.st(a).get(("BAR", "03"), {}).get("stare") != "complet": n += 1; s.assertLess(n, 30)
        s.assertGreater(n, 1); s.assertEqual(s.fis(a, "BAR", "03"), 60)
    def test_buget(s):
        s.ora("BAR", "2027011003", 45); a = s.ar(b=100e3)
        with s.assertRaises(c.Oprire) as e: s.fa(a)
        s.assertEqual(e.exception.cod, 4); s.assertLess(a.folosit, 110e3); s.assertFalse([m for m in a.M if m["fel"] == "stare"], "ora nu este declarata incheiata"); b = s.ar(); s.fa(b); s.assertEqual((s.fis(b, "BAR", "03"), s.st(b)["BAR", "03"]["stare"]), (60, "complet")); s.assertFalse(c.verifica(b)[1]); s.assertEqual((r.buget_radar(s.t), r.buget_radar(dt.datetime(2027, 5, 1, tzinfo=UTC))), (15e9, 45e9))
    def idx(s, k): return ('window.MERGE={"key": "%s", "run": "ICON"};\n' % k).encode()
    def test_prognoza(s):
        s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A" * 500}); a = s.ar("p"); s.assertEqual(r.prognoza(a, s.R()), "noua"); s.assertEqual(r.prognoza(s.ar("p"), s.R()), "neschimbata"); s.assertEqual(open(a.p("202701", "10", "202701100600_mg_ultima.dat"), "rb").read(), b"A" * 500)
    def test_prognoza_schimbata_in_timpul_citirii(s):
        """datele noi nu se pun sub cheia veche"""
        s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"}); f = [0]
        def inainte(p):
            if p == "p/mg_ultima.dat" and not f[0]: f[0] = 1; s.S.F.update({"p/mg_index.js": s.idx("202701100630"), "p/mg_ultima.dat": b"B"})
        s.S.inainte = inainte; a = s.ar("p"); s.assertEqual(r.prognoza(a, s.R()), "noua"); s.assertEqual([m["cheie"] for m in a.M if m["fel"] == "emitere"], ["202701100630"]); s.assertEqual(open(a.p("202701", "10", "202701100630_mg_ultima.dat"), "rb").read(), b"B")
    def test_raport(s): s.ora("BAR", "2027011003", 45); s.S.F.pop(s.nume("BAR", "202701100325", "KDP")); a, p = s.ar(), s.ar("p"); s.fa(a); s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"}); r.prognoza(p, s.R()); t, bun = r.raport(p, a, "2027-01-10"); s.assertEqual(bun, 1); s.assertIn("BAR: ore 3 (complete 0, incomplete 3", t); s.assertIn("BAR 2027011003 25KDP", t); s.assertIn("liber pe disc", t); open(p.p("202701", "10", "202701100600_mg_ultima.dat"), "wb").write(b"X"); s.assertEqual(r.raport(p, a, "2027-01-10")[1], 5)
    def test_radarul_blocat_nu_opreste_prognoza(s):
        """radarul picat: prognoza se pastreaza, iar raportul se scrie"""
        from unittest import mock
        s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"})
        def cade(*x, **k): raise RuntimeError("proba")
        with mock.patch.object(r, "ore_radar", cade), mock.patch.dict(os.environ, COLECTOR_PROBA="1"), mock.patch("builtins.print"): cod = r.main(["--radacina", s.d, "--liber-gb", "0.001"])
        s.assertEqual(cod, 8, "nicio ora de radar: nu exista dovada"); s.assertTrue(os.path.isfile(os.path.join(s.d, "Prognoze_Operationale_2027", "202701", "10", "202701100600_mg_ultima.dat")))

    def test_refacut_nu_mai_este_defect(s):
        """auditul B47-7a: dupa refacere, versiunea veche se trece la istoric, iar raportul si verificarea nu o mai socotesc"""
        s.ora("BAR", "2027011003", 45); a = s.ar(); s.fa(a); m = next(m for m in a.M if m["fel"] == "arhivat"); open(a.p(m["cale"]), "wb").write(b"X"); s.assertEqual(r.stare(s.ar("p"), a, s.t)[0][0], 5)
        a = s.ar(); s.fa(a); A, V, N = r.versiuni(a.M); s.assertEqual((len(V), len(N)), (1, 0)); t, k = r.raport(s.ar("p"), a, "2027-01-10"); s.assertIn("defecte nerefacute 0; defecte istorice, deja refacute 1", t); s.assertNotIn(5, [x for x, _ in r.stare(s.ar("p"), a, s.t)]); s.assertNotEqual(k, 5); s.assertEqual(c.verifica(a)[1:], ([], []))
    def test_defect_dincolo_de_esantion(s):
        """manifest cu mult peste 20 de fisiere: un singur fisier disparut da cod, oricare ar fi esantionul"""
        s.ora("BAR", "2027011003", 45); a = s.ar(); s.fa(a); F = [m for m in a.M if m["fel"] == "arhivat"]; s.assertGreaterEqual(len(F), 60)
        for m in F[::17]: f = a.p(m["cale"]); os.rename(f, f + "x"); s.assertEqual(r.raport(s.ar("p"), a, "2027-01-10")[1], 5); os.rename(f + "x", f)
        s.assertNotEqual(r.raport(s.ar("p"), a, "2027-01-10")[1], 5)
    def test_codul_cel_mai_grav(s):
        s.assertEqual([r.grav(1, 5), r.grav(5, 3), r.grav(3, 4), r.grav(4, 2, 5), r.grav(0, 6), r.grav(1, 6), r.grav(0, 0)], [5, 5, 4, 2, 6, 1, 0])
        from unittest import mock
        s.ora("BAR", "2027011003", 45); a = c.Arhiva(os.path.join(s.d, "Radar_Polarimetric_2027"), 1e9, 1e6); s.fa(a); os.remove(a.p(next(m for m in a.M if m["fel"] == "arhivat")["cale"])); s.S.F.clear()          # defect si, in acelasi timp, server gol
        def cade(*x, **k): raise ConnectionError("proba")
        with mock.patch.object(r, "ore_radar", cade), mock.patch.object(r, "prognoza", cade), mock.patch.dict(os.environ, COLECTOR_PROBA="1"), mock.patch("builtins.print"): s.assertEqual(r.main(["--radacina", s.d, "--liber-gb", "0.001"]), 5); s.assertEqual(r.main(["--radacina", s.d, "--liber-gb", "0.001", "--raport"]), 5); s.assertEqual(r.main(["--radacina", s.d, "--liber-gb", "0.001", "--verifica"]), 5)
    def test_prognoza_stricata_si_emiteri_pierdute(s):
        p = s.ar("p"); s.S.F.update({"p/mg_ultima.dat": b"A"})
        for k in ("202701100300", "202701100600"): s.S.F["p/mg_index.js"] = s.idx(k); r.prognoza(p, s.R())
        t = dt.datetime(2027, 1, 10, 6, 20, tzinfo=UTC); s.assertEqual(r.emiteri_pierdute(p, t), ["202701100330", "202701100400", "202701100430", "202701100500", "202701100530"]); s.assertEqual([x for x, _ in r.stare(p, s.ar(), t)], [8, 6])
        os.remove(p.p("202701", "10", "202701100300_mg_ultima.dat")); r.integritate(p, cheie="cale"); s.assertEqual(sorted(x for x, _ in r.stare(p, s.ar(), t)), [5, 5, 6, 8]); s.assertEqual(len(r.versiuni(p.M)[2]), 1)
    def test_zi_martor(s):
        """din 8 in 8 zile, fara ecou: reflectivitatea celor 24 de ore ramane"""
        s.assertEqual([d for d in range(4, 32) if r.zi_martor(dt.date(2027, 1, d))], [4, 12, 20, 28]); s.t = dt.datetime(2027, 1, 12, 6, 10, tzinfo=UTC); s.ora("BAR", "2027011203", None); a = s.ar(); s.fa(a); m = next(m for m in a.M if m["fel"] == "stare" and m["ora"] == "2027011203"); s.assertEqual((m["mod"], m["motiv"], m["stare"]), ("reflectivitate", "zi martor, oricare ar fi vremea", "complet"))

    def test_arhiva_goala_nu_este_bine(s):
        """reauditul 8227615205: fara nicio emitere si fara nicio ora de radar nu exista dovada ca merge"""
        t, k = r.raport(s.ar("p"), s.ar(), "2027-01-10"); s.assertEqual(k, 8); s.assertIn("nicio pereche intreaga pe disc", t); s.assertIn("NIMIC PASTRAT", r.rezumat(s.d, s.ar("p"), s.ar(), k))
    def test_emiterea_stricata_se_reface_cat_este_publicata(s):
        p = s.ar("p"); s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"ABC"}); s.assertEqual(r.prognoza(p, s.R()), "noua"); f = p.p("202701", "10", "202701100600_mg_ultima.dat"); open(f, "wb").write(b"AXC"); s.assertEqual(r.pereche(p, "202701100600")[0], None)
        s.assertEqual(r.prognoza(p, s.R()), "refacuta"); s.assertEqual(open(f, "rb").read(), b"AXC", "originalul ramane"); s.assertEqual(open(p.p("202701", "10", "refacut_1", "202701100600_mg_ultima.dat"), "rb").read(), b"ABC"); a, v, n = r.versiuni(p.M); s.assertEqual((len(a), len(v), len(n)), (2, 1, 0)); s.assertEqual(r.prognoza(s.ar("p"), s.R()), "neschimbata"); s.assertEqual(sum(m["fel"] == "emitere" for m in p.M), 1); s.assertEqual(c.verifica(p)[1:], ([], [])); s.assertEqual(r.pereche(p, "202701100600")[0], "originala")
        os.remove(p.p("202701", "10", "refacut_1", "202701100600_mg_ultima.dat")); s.S.F["p/mg_index.js"] = s.idx("202701100630"); p = s.ar("p"); s.assertEqual(r.prognoza(p, s.R()), "noua"); r.integritate(p, cheie="cale"); s.assertEqual({k for k, _ in r.stare(p, s.ar())}, {5, 8, 6} if r.emiteri_pierdute(p) else {5, 8}); s.assertEqual(len(r.versiuni(p.M)[2]), 1)
    def test_republicare_nu_amesteca_versiunile(s):
        """auditul B47-7b: datele originale lipsesc, serverul republica aceeasi cheie cu alt index si alte date: perechea noua, intreaga, separata; niciodata index vechi cu date noi"""
        K = "202701100600"; v = s.idx(K); n = v.replace(b"ICON", b"NOU!"); D = lambda p, *x: p.p("202701", "10", *x)
        for lipsa, idx2, dat2 in (("mg_ultima.dat", n, b"NOI"), ("mg_ultima.dat", v, b"NOI"), ("mg_index.js", n, b"ABC")):
            shutil.rmtree(os.path.join(s.d, "q"), ignore_errors=True); p = s.ar("q"); s.S.F.update({"p/mg_index.js": v, "p/mg_ultima.dat": b"ABC"}); r.prognoza(p, s.R()); os.remove(D(p, K + "_" + lipsa)); s.S.F.update({"p/mg_index.js": idx2, "p/mg_ultima.dat": dat2}); s.assertEqual(r.prognoza(p, s.R()), "revizie pastrata, original nerecuperabil")
            fel, P = r.pereche(p, K); s.assertEqual(fel, "revizie"); s.assertEqual([open(p.p(*P[u]["cale"].split("/")), "rb").read() for u in r.PER], [idx2, dat2]); s.assertEqual(len({P[u]["pereche"] for u in r.PER}), 1); ev = [m for m in p.M if m["fel"] == "revizie"]; s.assertEqual((len(ev), ev[0]["sha_index"], ev[0]["sha_date"]), (1, P["mg_index.js"]["sha256"], P["mg_ultima.dat"]["sha256"])); s.assertTrue(ev[0]["captat"]); s.assertFalse(os.path.exists(D(p, "refacut_1")))
            s.assertEqual(r.prognoza(s.ar("q"), s.R()), "neschimbata", "revizia nu se dubleaza"); s.assertIn(5, [k for k, _ in r.stare(p, s.ar())]); s.assertEqual(len(r.versiuni(p.M)[2]), 1, "originalul ramane pierdut")
        p = s.ar("q9"); s.S.F.update({"p/mg_index.js": v, "p/mg_ultima.dat": b"ABC"}); r.prognoza(p, s.R()); os.remove(D(p, K + "_mg_ultima.dat")); s.S.F["p/mg_index.js"] = n; s.assertEqual(r.prognoza(p, s.R()), "refacuta", "datele sunt aceiasi octeti: originalul se intregeste, cu indexul LUI"); fel, P = r.pereche(p, K); s.assertEqual((fel, open(p.p(*P["mg_index.js"]["cale"].split("/")), "rb").read()), ("originala", v))
    def test_oprire_intre_cele_doua_scrieri(s):
        """reauditul 8234746144: procesul moare in timpul unei revizii sau al primei capturi, inainte sau dupa notarea in manifest; pornirea urmatoare nu se blocheaza si nu amesteca versiunile"""
        from unittest import mock
        K = "202701100600"; v = s.idx(K); w = v.replace(b"ICON", b"NOU!"); x = v.replace(b"ICON", b"ALT!"); zero = r.scrie
        class Moarte(BaseException): pass
        def taie(la, notat):
            n = [0]
            def f(ar, cale, b, **m):
                n[0] += 1
                if n[0] == la:
                    if notat: zero(ar, cale, b, **m)
                    else: g = ar.p(*cale.split("/")); os.makedirs(os.path.dirname(g), exist_ok=True); open(g, "wb").write(b)      # pe disc, dar nenotat
                    raise Moarte()
                zero(ar, cale, b, **m)
            return f
        i = 0
        for revizie in (True, False):
            for la in (1, 2):
                for notat in (True, False):
                    for schimbat in (False, True):
                        i += 1; nume = "z%d" % i; p = s.ar(nume); D = lambda *a: p.p("202701", "10", *a)
                        if revizie: s.S.F.update({"p/mg_index.js": v, "p/mg_ultima.dat": b"ABC"}); r.prognoza(p, s.R()); os.remove(D(K + "_mg_ultima.dat")); s.S.F.update({"p/mg_index.js": w, "p/mg_ultima.dat": b"NOI"})
                        else: s.S.F.update({"p/mg_index.js": w, "p/mg_ultima.dat": b"NOI"})
                        with mock.patch.object(r, "scrie", taie(la, notat)), s.assertRaises(Moarte): r.prognoza(p, s.R())
                        inainte = {os.path.join(a, f): open(os.path.join(a, f), "rb").read() for a, _, F in os.walk(p.d) for f in F if "mg_" in f}
                        if schimbat: s.S.F.update({"p/mg_index.js": x, "p/mg_ultima.dat": b"ALTE"})
                        p = s.ar(nume); r.prognoza(p, s.R()); fel, P = r.pereche(p, K); caz = (revizie, la, notat, schimbat); s.assertEqual(fel, "revizie" if revizie or schimbat and not (la == 2 and notat) else "originala", caz)
                        ce = [open(p.p(*P[u]["cale"].split("/")), "rb").read() for u in r.PER]; s.assertIn(ce, ([x, b"ALTE"],) if schimbat and fel == "revizie" else ([w, b"NOI"],), caz); s.assertEqual({f: open(f, "rb").read() for f in inainte}, inainte, "nimic nu se rescrie"); s.assertEqual(r.prognoza(s.ar(nume), s.R()), "neschimbata", caz); s.assertEqual(sum(m["fel"] == "emitere" for m in s.ar(nume).M), 1, caz)
                        if revizie and la == 1 and notat: s.assertEqual(r.intrerupte(p), ["202701/10/revizie_1/" + K]); s.assertIn("Revizii intrerupte", r.raport(p, s.ar(), "2027-01-10")[0])
    def test_identificatorul_comun(s):
        """doua fisiere bune din acelasi dosar, dar din capturi diferite, nu sunt o pereche"""
        p = s.ar("p"); K = "202701100600"
        for u, b, q in zip(r.PER, (b"i", b"d"), ("a", "b")): r.scrie(p, "202701/10/revizie_1/%s_%s" % (K, u), b, url=u, pereche=q)
        s.assertEqual(r.pereche(p, K), (None, {})); s.assertEqual(len(r.intrerupte(p)), 1)
    def test_triajul_nu_este_dovada(s):
        """auditul B47-7c: o emitere si o ora completa fara niciun fisier arhivat nu dau cod 0"""
        p, a = s.ar("p"), s.ar(); p.noteaza(fel="emitere", cheie="202701100600"); a.noteaza(fel="stare", radar="BAR", ora="2027011003", mod="nimic", clasa="fara ecou", motiv=None, stare="complet", lipsa=[], scanari_nemasurate=[]); t = dt.datetime(2027, 1, 10, 6, 20, tzinfo=UTC); x = r.stare(p, a, t); s.assertEqual(sorted(k for k, _ in x), [5, 8, 8]); s.assertTrue(any("1 ore triate, fara fisier de pastrat" in y for _, y in x)); s.assertIn("NICIUNUL PASTRAT", r.rezumat(s.d, p, a, 8))
        p = s.ar("p2"); s.S.F.update({"p/mg_index.js": s.idx("202701100600"), "p/mg_ultima.dat": b"A"}); r.prognoza(p, s.R()); s.ora("BAR", "2027011003", 45); a = s.ar("r2"); s.fa(a); s.assertEqual({k for k, _ in r.stare(p, a, t)}, {1}); s.assertIn("recitire buna", r.rezumat(s.d, p, a, 1)); m = [m for m in a.M if m["fel"] == "arhivat"][-1]; f = a.p(*m["cale"].split("/")); b = open(f, "rb").read(); open(f, "wb").write(b[:-1] + b"?"); s.assertIn(5, [k for k, _ in r.stare(p, a, t)])
    def test_incident_trecator_se_raporteaza(s):
        """un incident grav urmat de o citire buna ramane in jurnal si in manifest"""
        from unittest import mock
        class F:
            n = 0
            def __init__(s, target, daemon): s.t = target
            def start(s): s.t()
            def join(s, x): pass
            def is_alive(s): F.n += 1; return F.n < 2
        x = iter([ConnectionError("cazut"), "neschimbata"])
        def pr(*a):
            y = next(x)
            if isinstance(y, Exception): raise y
            return y
        with mock.patch.object(r.threading, "Thread", F), mock.patch.object(r, "ore_radar", lambda *a, **k: ({}, True)), mock.patch.object(r, "prognoza", pr), mock.patch.dict(os.environ, COLECTOR_PROBA="1"), mock.patch("builtins.print") as w: k = r.main(["--radacina", s.d, "--liber-gb", "0.001"])
        s.assertEqual(k, 8); s.assertTrue(any("INCIDENTE" in str(q) for q in w.call_args_list)); a = c.Arhiva(os.path.join(s.d, "Prognoze_Operationale_2027"), 1e9, 1e6); s.assertEqual([y[1] for m in a.M if m["fel"] == "incidente" for y in m["lista"]], [3])


if __name__ == "__main__": unittest.main()
