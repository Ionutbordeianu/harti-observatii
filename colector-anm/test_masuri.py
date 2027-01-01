"""Pragurile, memoria, intreruperile, completitudinea, a doua copie si restaurarea. Date construite, nu meteo."""
import datetime as dt, hashlib, io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import colector_anm as c, copie, masuri as u
UTC = dt.timezone.utc; H = lambda *a: dt.datetime(*a, tzinfo=UTC)


class T(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.r = os.path.join(t.name, "Meteo_Arhiva"); s.x = os.path.join(t.name, "extern"); os.makedirs(s.x); s.t = t.name; os.environ["COLECTOR_PROBA"] = "structura"; s.addCleanup(os.environ.pop, "COLECTOR_PROBA", None); os.environ["COLECTOR_FARA_PAUZA"] = "1"; p = mock.patch.object(shutil, "disk_usage", lambda x: shutil._ntuple_diskusage(3e11, 1, 2e11)); p.start(); s.addCleanup(p.stop)
    def ar(s, d="ANM_OpenData_2027", b=1e6): return c.Arhiva(os.path.join(s.r, d), b, 1)
    def fis(s, a, cale, b, la=None, **m):
        f = a.p(*cale.split("/")); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "wb").write(b)
        with mock.patch.object(c, "acum", lambda: la) if la else mock.MagicMock(): return a.noteaza(fel="arhivat", cale=cale, sha256=hashlib.sha256(b).hexdigest(), octeti=len(b), **m)
    def arhiva(s, n=5):
        a = s.ar(); [s.fis(a, "alaro4/2026123100/f%d" % k, bytes([k]) * 1000, url="u%d" % k, model="alaro4", rulare=None, termen_h=k) for k in range(n)]; p = s.ar("Prognoze_Operationale_2027"); s.fis(p, "202612/31/x_mg_index.js", b'x={"key":"202612310000"};', url="mg_index.js"); return a, p

    def test_praguri(s):
        a = s.ar(b=1000); a.folosit = 690; s.assertEqual(u.praguri(a, "X"), []); a.folosit = 700; N = u.praguri(a, "X"); s.assertEqual(len(N), 1); s.assertIn("70 %", N[0]); s.assertEqual(u.praguri(a, "X"), []); a.folosit = 960; s.assertIn("95 %", u.praguri(a, "X")[0]); s.assertEqual([m["prag"] for m in a.M if m["fel"] == "prag"], [70, 85, 95])
        a.buget = 1300; a.folosit = 950; s.assertIn("70 %", u.praguri(a, "X")[0], "alta limita: pragurile se anunta din nou"); os.makedirs(a.p("rapoarte")); u.anunta(a, N); s.assertIn("70 %", open(a.p("rapoarte", "ALERTA.txt")).read())
    def test_disc_aproape_plin_o_data_pe_zi(s):
        a = s.ar(); a.liber = 50e9
        with mock.patch.object(u.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(3e11, 1, 59e9)): s.assertIn("59.0 GB", u.praguri(a, "X")[0]); s.assertEqual(u.praguri(a, "X"), [])
    def test_validare_degradata(s):
        a = s.ar(); s.fis(a, "a/b", b"1", url="u", verificat_cu="structura")
        with mock.patch.dict(os.environ): os.environ.pop("COLECTOR_PROBA"); s.assertIn("VALIDARE DEGRADATA", u.praguri(a, "X")[0]); s.assertEqual(u.praguri(a, "X"), [])
    def test_ram(s): x = bytearray(60_000_000); s.assertGreater(u.ram_mb(), 60); del x; s.assertTrue(u.la(u.pornit_la()) < c.acum())
    def test_intreruperi(s):
        z = H(2027, 1, 5); f = lambda m, k, **q: {"fel": k, "program": "anm", "la": c.iso(z + dt.timedelta(minutes=m)), **q}; M = []
        for m in (0, 30, 60, 240, 270): M += [f(m, "inceput", sistem_pornit=c.iso(z - dt.timedelta(hours=1) if m < 200 else z + dt.timedelta(minutes=235))), f(m + 5, "masura", cod=0, ram_varf_mb=100)]
        A, D, I = u.intreruperi(M, "anm", 30, z + dt.timedelta(minutes=280)); s.assertEqual((len(A), len(D), len(I)), (5, 5, 1)); s.assertEqual(I[0][2:], (175, True, 0))
        lung = [f(0, "inceput"), f(170, "masura", cod=0), f(180, "inceput")]; s.assertEqual(u.intreruperi(lung, "anm", 30, z + dt.timedelta(minutes=181))[2], [], "o pornire lunga nu este o intrerupere")
    def test_emiteri(s):
        M = [{"fel": "emitere", "cheie": "202701050%d%s" % (h, m)} for h in range(4) for m in ("00", "30") if (h, m) != (2, "00")]; L = u.emiteri_asteptate(M, H(2027, 1, 5, 4, 20)); s.assertIn("asteptate 8, pastrate 7, pierdute 1", L[0]); s.assertIn("lipsesc 0200", L[1])
    def test_alaro(s):
        S = {"modele": {"alaro4": {"pana_la": 2}}}; M = [{"fel": "arhivat", "model": "alaro4", "rulare": "2027-01-%02dT00:00:00Z" % d, "termen_h": h} for d, n in ((4, 3), (6, 2)) for h in range(n)]; L = "\n".join(u.modele_asteptate(M, S, H(2027, 1, 7, 10)))
        s.assertIn("2027-01-04T00: asteptate 3, arhivate 3, lipsa 0", L); s.assertIn("2027-01-05T00: asteptate 3, arhivate 0, lipsa 3 INCOMPLETA", L, "o zi intreaga lipsa se vede"); s.assertIn("2027-01-06T00: asteptate 3, arhivate 2, lipsa 1 INCOMPLETA", L); s.assertIn("lipsa 3 (inca in termen", L)
    def test_radar(s):
        b = {"fel": "stare", "radar": "BAR", "mod": "tot", "stare": "incomplet", "asteptate": 60, "lipsa": ["05V", "15dBZ!"], "scanari_nemasurate": ["10"], "fara_volum_la_sursa": ["55"]}; N = {**b, "mod": "nimic", "stare": "incomplet definitiv", "asteptate": 0, "lipsa": []}
        L = u.radar_asteptat([{**b, "ora": "2027010501"}, {**N, "ora": "2027010502"}, {**b, "radar": "BUC", "ora": "2027010503", "lipsa": ["10dBZ"], "scanari_nemasurate": ["10", "15"], "fara_volum_la_sursa": []}, {"fel": "ora", "radar": "MED", "ora": "2027010500"}], H(2027, 1, 5, 4, 30)); x = [y for y in L if "  BAR " in y][0]
        s.assertIn("BUC   | 48 | 11 | 11 | 0 | 0 | 0 | 36 | 1 |", "\n".join(L), "volumul adus inaintea triajului este arhivat, nu 'de luat'")
        # 4 ore = 48: ora 00 dinaintea primei examinate (12 iesite); 01: 10 arhivate, 1 ceruta nepastrata, 1 imagine; 02: omise; 03: neexaminata inca
        s.assertIn("| 48 | 21 | 10 | 10 | 1 | 2 | 13 | 12 | 60, 58", x); s.assertIn("NUMAI de versiunea veche", L[-1])
        for r in L: 
            if " BAR " in r or "TOTAL" in r: q = [int(k) for k in r.split("|")[1:9]]; s.assertEqual(q[0], sum(q[2:])); s.assertEqual(q[1], sum(q[2:5]))
    def copie(s, *a):
        for _, d in u.DOSARE:
            x = s.ar(d)
            if not os.path.isfile(x.man): x.noteaza(fel="proba")
        with redirect_stdout(io.StringIO()) as f: k = copie.main([s.x, "--radacina", s.r, *a])
        return k, f.getvalue()
    def test_copie_si_restaurare(s):
        s.arhiva(); k, t = s.copie(); s.assertEqual(k, 0, t); s.assertIn("REZULTAT: PASS_RESTORE_FULL", t); s.assertIn("SHA-256 bune 6, gresite 0", t); d = [x for x in os.listdir(s.t) if x.startswith("Restaurare_proba_")]; s.assertEqual(len(d), 1); s.assertEqual(open(os.path.join(s.t, d[0], "ANM_OpenData_2027/alaro4/2026123100/f3"), "rb").read(), b"\3" * 1000)
        a = s.ar(); s.fis(a, "alaro4/2027010100/g", b"nou", url="g", model="alaro4", rulare=None); k, t = s.copie(); s.assertEqual(k, 0); s.assertIn("copiate si recitite 1", t); s.assertNotIn("RESTAURARE", t); s.assertIn("RESTAURARE", u.dovezi(s.r))
    def test_copia_stricata_se_vede_si_se_reface(s):
        s.arhiva(); s.copie(); q = os.path.join(s.x, "Meteo_Arhiva_COPIE/ANM_OpenData_2027/alaro4/2026123100/f2"); open(q, "wb").write(b"x" * 1000); k, t = s.copie(); s.assertIn("copii stricate, pastrate sub alt nume 1", t); s.assertEqual(open(q, "rb").read(), b"\2" * 1000); s.assertTrue(any(".stricat_" in x for x in os.listdir(os.path.dirname(q))))
    def test_restaurarea_citeste_copia_nu_originalul(s):
        a, _ = s.arhiva(); s.copie("--fara-restaurare"); q = os.path.join(s.x, "Meteo_Arhiva_COPIE/ANM_OpenData_2027/alaro4/2026123100/f1"); open(q, "wb").write(b"y"); un = os.path.join(s.t, "r"); os.makedirs(un); n, _, er, _, _ = copie.restaureaza(os.path.join(s.x, "Meteo_Arhiva_COPIE"), un); s.assertEqual((n, er), (6, ["ANM_OpenData_2027/alaro4/2026123100/f1"]))
        shutil.rmtree(os.path.join(s.r, "ANM_OpenData_2027")); open(q, "wb").write(b"\1" * 1000); u2 = os.path.join(s.t, "r2"); os.makedirs(u2); s.assertEqual(copie.restaureaza(os.path.join(s.x, "Meteo_Arhiva_COPIE"), u2)[2], [], "se reface si fara arhiva de pe D:")
    def test_sursa_stricata_nu_devine_copie(s):
        a, _ = s.arhiva(); open(a.p("alaro4/2026123100/f0"), "wb").write(b"z" * 1000); k, t = s.copie(); s.assertEqual(k, 5); s.assertIn("alt SHA-256 decat manifestul", t); s.assertFalse(os.path.exists(os.path.join(s.x, "Meteo_Arhiva_COPIE/ANM_OpenData_2027/alaro4/2026123100/f0")))
    def test_acelasi_disc_se_refuza(s):
        s.arhiva()
        for a, b, m in (((7, 0), (7, 0), "ACELASI disc fizic"), (None, (7, 1), "Nu pot dovedi")):
            with mock.patch.dict(os.environ), mock.patch.object(copie, "disc_fizic", lambda x, a=a, b=b: a if x == s.r else b): os.environ.pop("COLECTOR_PROBA"); k, t = s.copie(); s.assertEqual(k, 2); s.assertIn(m, t); s.assertEqual(os.listdir(s.x), [])
    def test_dovezi_si_arhiva_de_trimis(s):
        s.arhiva()
        with redirect_stdout(io.StringIO()) as f: s.assertEqual(u.main(["--radacina", s.r]), 0)
        s.assertIn("versiunea noua nu a pornit", f.getvalue()); s.assertIn("NU EXISTA. T2-7", f.getvalue()); import zipfile; s.assertIn("ANM_OpenData_2027/manifest.jsonl", zipfile.ZipFile(os.path.join(s.r, "DOVEZI_AUDIT.zip")).namelist())

    def linie(s, k, h="0" * 64, o=1): return json.dumps({"fel": "arhivat", "cale": k, "sha256": h, "octeti": o}).encode() + b"\n"
    def test_manifest_ostil(s):
        for k in ("../x", "/etc/x", "C:/x", "a\\b", "a//b", "a/./b", "a/nul.txt", "a/b.", "a:flux", ""): F, r = copie.citeste_manifest(s.linie(k)); s.assertEqual((F, len(r)), ({}, 1), k)
        for A, m in ((s.linie("a/B") + s.linie("A/b"), "acelasi fisier"), (s.linie("\u0219") + s.linie("s\u0326"), "acelasi fisier"), (s.linie("a") + s.linie("a", "1" * 64), "doua inregistrari"), (s.linie("a", "xyz"), "nevalida"), (b"{taiat\n", "nu se citeste")): s.assertTrue(any(m in x for x in copie.citeste_manifest(A)[1]), m)
        s.assertEqual(copie.citeste_manifest(s.linie("a") * 2)[1], [], "aceeasi inregistrare de doua ori nu este conflict")
    def test_marimi_nume_si_un_bit(s):
        a = s.ar(); z = bytes(9_000_001); s.fis(a, "d \u0219\u021b/gol", b"", url="1", model="x"); s.fis(a, "d \u0219\u021b/mare fisier", z, url="2", model="x"); k, t = s.copie(); s.assertEqual(k, 0, t); s.assertIn("SHA-256 bune 2", t); q = os.path.join(s.x, "Meteo_Arhiva_COPIE/ANM_OpenData_2027/d \u0219\u021b/mare fisier"); y = bytearray(z); y[8_999_999] ^= 1; open(q, "wb").write(y); s.assertIn("pastrate sub alt nume 1", s.copie()[1])
        m = s.rez("copie"); s.assertEqual((m["fisiere"], m["verificate"]), (2, 2)); s.assertEqual(len(m["manifeste"]["ANM_OpenData_2027"]), 64); s.assertIn("2 din 2 fisiere au SHA-256", u.dovezi(s.r)); s.assertEqual([x for r, _, N in os.walk(s.x) for x in N if x.endswith(".part")], [])
    def test_eroare_la_un_fisier_nu_opreste_restul(s):
        s.arhiva(); v = copie.pune
        def f(a, b, h):
            if b.endswith("f1"): raise OSError(1117, "I/O")
            return v(a, b, h)
        with mock.patch.object(copie, "pune", f): k, t = s.copie("--fara-restaurare")
        s.assertEqual(k, 5); s.assertIn("f1: nu s-a putut citi", t); s.assertIn("copiate si recitite 5", t); k, t = s.copie(); s.assertEqual(k, 0); s.assertIn("copiate si recitite 1", t)
    def test_dosarele_vechi(s):
        s.arhiva(); d = os.path.join(s.t, "ArhivaRadar"); os.makedirs(d); [open(os.path.join(d, n), "wb").write(n.encode()) for n in ("a.hdf", ".env", "x.key")]; k, t = s.copie(); s.assertEqual(k, 0, t); s.assertIn("SHA-256 bune 7", t); s.assertEqual(sorted(os.listdir(os.path.join(s.x, "Meteo_Arhiva_COPIE/Altele/ArhivaRadar"))), ["_amprente.jsonl", "a.hdf"])
        open(os.path.join(d, "a.hdf"), "wb").write(b"alta"); k, t = s.copie(); s.assertEqual(k, 0, t); s.assertIn("variante vechi, pastrate 1", t)
    def test_jurnalul_altui_program(s):
        """cazul real de pe laptop, 01.01.2027: ArhivaRadar/jurnal.txt si ultima.txt, scrise in timpul copierii"""
        s.arhiva(); d = os.path.join(s.t, "ArhivaRadar"); os.makedirs(d); j = os.path.join(d, "jurnal.txt"); open(j, "w").write("1"); v = copie.amprente; n = []
        def a(q): x = v(q); open(j, "a").write("2"); return x
        with mock.patch.object(copie, "amprente", a): k, t = s.copie()
        s.assertEqual(k, 0, t); s.assertIn("luate din nou, se schimbau in timpul copierii 1", t); s.assertEqual(open(os.path.join(s.x, "Meteo_Arhiva_COPIE/Altele/ArhivaRadar/jurnal.txt")).read(), "12"); s.assertEqual(s.rez("restaurare")["rezultat"], "PASS_RESTORE_FULL")
        w = copie.sha
        def mereu(f): x = w(f); f == j and open(j, "a").write("3"); return x
        with mock.patch.object(copie, "sha", mereu): k, t = s.copie()
        s.assertEqual(k, 6, t); s.assertIn("se schimbau continuu", t)
    def test_automat(s):
        a, _ = s.arhiva(); k, t = s.copie0("--automat"); s.assertEqual(k, 2); s.assertIn("porneste intai", t); s.copie(); s.fis(a, "alaro4/g", b"nou", url="g", model="x")
        with mock.patch.dict(os.environ, COLECTOR_DISCURI=s.x): k, t = s.copie0("--automat"); s.assertEqual(k, 0, t); s.assertIn("copiate si recitite 1", t); s.assertIn("pornita: automat", u.dovezi(s.r))
        with mock.patch.dict(os.environ, COLECTOR_DISCURI=os.path.join(s.t, "nimic")):
            k, t = s.copie0("--automat"); s.assertEqual(k, 3); s.assertNotIn("AVERTIZARE", t)
            with mock.patch.object(copie, "acum", lambda: c.acum() + dt.timedelta(days=3)): k, t = s.copie0("--automat"); s.assertIn("AVERTIZARE", t); s.assertNotIn("AVERTIZARE", s.copie0("--automat")[1], "o data pe zi")
    def copie0(s, *a):
        with redirect_stdout(io.StringIO()) as f: k = copie.main(["--radacina", s.r, *a])
        return k, f.getvalue()
    def test_actualizarea_nu_atinge_arhiva(s):
        import verifica_actualizarea as v; a, _ = s.arhiva(); I = v.inainte(s.r); s.fis(a, "alaro4/n", b"venit intre timp", url="n"); r, rau = v.dupa(s.r, I); s.assertEqual((r["fisiere"], rau), (7, []))
        open(a.p("alaro4/2026123100/f0"), "wb").write(b"z" * 1000); s.assertIn("alt SHA-256", v.dupa(s.r, I)[1][0]); b = open(a.man, "rb").read(); open(a.man, "wb").write(b.replace(b"f1", b"f9", 1)); s.assertTrue(any("istoricul manifestului" in x for x in v.dupa(s.r, I)[1]))
    def test_versiunea(s):
        n = json.load(open(os.path.join(c.AICI, "versiuni.json"), encoding="utf-8")); s.assertIn(u.amprenta(), n, "programul s-a schimbat: scrie amprenta noua in versiuni.json"); a = s.ar(); u.inceput(a, "anm"); s.assertEqual(a.M[-1]["versiune"], u.amprenta()); s.assertIn("%s de 1 ori" % u.amprenta(), u.dovezi(s.r))

    def test_actualizeaza(s):
        import actualizeaza as z; A = lambda a: "<Arguments>%s</Arguments>" % a
        s.assertEqual(os.path.basename(z.dosar(A("&quot;/d/colector meu/colector_anm.py&quot; --jurnal")) or ""), "colector meu"); s.assertEqual(z.dosar(A("/d/c/colector_radar.py --jurnal")), "/d/c"); s.assertIsNone(z.dosar(A("altceva"))); s.assertIsNone(z.dosar(None))
        x = "<Interval>PT15M</Interval><StartBoundary>2026-12-29T00:12:00</StartBoundary>"; s.assertEqual(z.pana_la_pornire(x, dt.datetime(2027, 1, 1, 12, 26, 50)), (10, 890)); s.assertEqual(z.pana_la_pornire("", dt.datetime(2027, 1, 1)), (1e9, 1e9))
        d = os.path.join(s.t, "inst"); os.makedirs(d); [open(os.path.join(d, f), "w").write("vechi") for f in ("masuri.py", "copie.py")]; v = os.path.join(d, "v1"); z.schimba(d, v); s.assertEqual(z.octeti(os.path.join(d, "masuri.py")), z.octeti(os.path.join(z.AICI, "masuri.py"))); s.assertEqual(sorted(os.listdir(v)), ["copie.py", "masuri.py"])
        open(os.path.join(d, "masuri.py"), "w").write("vechi"); m = z.muta
        def pica(a, b):
            if b.endswith("surse.json"): raise OSError("disc")
            return m(a, b)
        with mock.patch.object(z, "muta", pica): s.assertRaises(OSError, z.schimba, d, os.path.join(d, "v2"))
        s.assertEqual(open(os.path.join(d, "masuri.py")).read(), "vechi", "la eroare revine programul vechi")

    def rez(s, fel): return [m for m in u.jsonl(os.path.join(s.r, "copie.jsonl")) if m["fel"] == fel][-1]
    def test_pass_full(s):
        s.arhiva(); k, t = s.copie(); s.assertEqual(k, 0, t); s.assertEqual((s.rez("verificare")["rezultat"], s.rez("restaurare")["rezultat"]), ("PASS_VERIFY_FULL", "PASS_RESTORE_FULL")); s.assertEqual(s.rez("restaurare")["fisiere"], s.rez("copie")["fisiere"]); s.assertIn("T2-7: PASS_VERIFY_FULL; restaurare: PASS_RESTORE_FULL", u.dovezi(s.r))
    def test_manifest_lipsa_sau_taiat(s):
        a, _ = s.arhiva(); k, t = s.copie0(s.x, "--fara-restaurare"); s.assertEqual(k, 5); s.assertIn("Radar_Polarimetric_2027: lipseste manifestul", t)
        with mock.patch.object(copie.time, "sleep"):
            open(a.man, "ab").write(b'{"la":"2027-01-01T00:00:00Z","fel":"arh'); k, t = s.copie0(s.x, "--fara-restaurare"); s.assertIn("se termina cu o linie taiata", t)
        n = []; s.assertEqual(copie.octeti_si_rest(a.man, lambda x: (n.append(x), open(a.man, "ab").write(b'ivat"}\n')) if not n else None)[1], False, "un append in curs nu este o eroare")
    def test_neexplicat(s):
        a, _ = s.arhiva(); open(a.p("alaro4", "strain"), "wb").write(b"x"); open(a.p("rapoarte.txt"), "w").write("x"); k, t = s.copie(); s.assertEqual(k, 6); s.assertIn("FARA INREGISTRARE: ANM_OpenData_2027/alaro4/strain", t); s.assertEqual(s.rez("verificare")["rezultat"], "VERIFICARE PARTIALA"); s.assertNotEqual(s.rez("restaurare")["rezultat"], "PASS_RESTORE_FULL"); s.assertEqual(len(s.rez("verificare")["neexplicate"]), 2)
    def test_partial_si_cache(s):
        s.arhiva(); s.copie()
        with mock.patch.object(copie, "RECITIRE", 2000): k, t = s.copie(); s.assertEqual(k, 6); s.assertIn("nerecitite acum", t)
        def prin_cache(f): copie.FARA_CACHE["prin memoria sistemului"] += 1; return copie.sha(f)
        with mock.patch.object(copie, "sha_disc", prin_cache): k, t = s.copie("--restaurare"); s.assertEqual(k, 6); s.assertIn("prin memoria sistemului", t); s.assertEqual(s.rez("restaurare")["rezultat"], "RESTAURARE INTREAGA, DOVADA INCOMPLETA")
    def test_esantion_numai_fara_loc_si_niciodata_full(s):
        a, _ = s.arhiva(); s.fis(a, "mare", b"1" * 1000, url="m", model="x"); s.copie("--fara-restaurare"); v = copie.citeste_manifest
        def mare(b): F, q = v(b); return {k: (h, o if k != "mare" else 12 * 10**9, m) for k, (h, o, m) in F.items()}, q      # o arhiva de peste 10 GB, fara sa o scriem
        for liber, asteptat in ((55e9, "PASS_RESTORE_SAMPLE"), (2e11, "RESTAURARE INTREAGA, DOVADA INCOMPLETA")):
            with mock.patch.object(copie, "disc_fizic", lambda x: (7, 0) if x == s.r else (7, 1)), mock.patch.object(shutil, "disk_usage", lambda x: shutil._ntuple_diskusage(3e11, 1, liber)), mock.patch.dict(os.environ), mock.patch.object(copie, "citeste_manifest", mare), mock.patch.object(copie.os.path, "getsize", lambda p, g=os.path.getsize: 12 * 10**9 if p.endswith("mare") else g(p)), mock.patch.object(copie, "sha_disc", copie.sha), mock.patch.object(copie, "RECITIRE", 1e12):
                del os.environ["COLECTOR_PROBA"]; k, t = s.copie0(s.x, "--restaurare"); m = s.rez("restaurare"); s.assertEqual(m["rezultat"] if liber < 1e11 else m["intreaga"], asteptat if liber < 1e11 else True, t); s.assertEqual(k, 6 if liber < 1e11 else 0, t)
    def test_original_stricat_dupa_copiere(s):
        a, _ = s.arhiva(); s.copie("--fara-restaurare"); open(a.p("alaro4/2026123100/f0"), "wb").write(b"z" * 1000); k, t = s.copie("--restaurare"); s.assertEqual(k, 5); s.assertEqual(s.rez("restaurare")["originale_gresite"], ["ANM_OpenData_2027/alaro4/2026123100/f0"]); s.assertIn("gresite 0; originale recitite cu probleme 1", t)
    @unittest.skipIf(os.name == "nt", "legatura se probeaza separat pe Windows, cu mklink /J")
    def test_legaturi(s):
        a, _ = s.arhiva(); d = os.path.join(s.t, "altundeva"); os.makedirs(d); os.symlink(d, a.p("alaro4", "lg")); k, t = s.copie(); s.assertEqual(k, 5); s.assertIn("alaro4/lg este o legatura", t); z = os.path.join(s.t, "rad2"); os.symlink(s.r, z); k, t = [(copie.main([s.x, "--radacina", z])), ""]; s.assertEqual(k, 2)
    def test_pana_de_curent(s):
        for rest in (b'{"la":"2027-01-01T0', b"\0" * 300, b'{"la":"2027","fel":"x","cale":"a'):
            a = s.ar("p%d" % len(rest)); a.noteaza(fel="x"); open(a.man, "ab").write(rest)
            for k in range(3): a = s.ar("p%d" % len(rest)); a.noteaza(fel="dupa"); s.assertEqual((len(a.M), a.taiate), (k + 2, 1), rest)
        open(a.man, "ab").write(b'{"la":"2027"}}\n'); s.assertRaises(c.Oprire, s.ar, "p%d" % len(rest))


if __name__ == "__main__": unittest.main()
