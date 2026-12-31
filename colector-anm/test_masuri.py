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
        b = {"fel": "stare", "radar": "BAR", "mod": "tot", "asteptate": 60, "lipsa": ["05V"], "scanari_nemasurate": ["10"], "fara_volum_la_sursa": ["55"]}; L = u.radar_asteptat([{**b, "ora": "2027010500"}, {"fel": "ora", "radar": "MED", "ora": "2027010500"}], H(2027, 1, 5, 2, 30)); x = [y for y in L if "BAR" in y][0]
        s.assertIn("2, 1 | 24, 10, 1, 13 | 1 | 60, 59, 1", x, "ora neexaminata inseamna 12 scanari nemasurate"); s.assertIn("NUMAI de versiunea veche (doua scanari pe ora) si neverificate de cea noua: 1", L[-1]); s.assertTrue(any("MED    NICIO ORA" in y for y in L))
    def copie(s, *a):
        with redirect_stdout(io.StringIO()) as f: k = copie.main([s.x, "--radacina", s.r, *a])
        return k, f.getvalue()
    def test_copie_si_restaurare(s):
        s.arhiva(); k, t = s.copie(); s.assertEqual(k, 0, t); s.assertIn("REZULTAT: BUN", t); s.assertIn("SHA-256 bune 6, gresite 0", t); d = [x for x in os.listdir(s.t) if x.startswith("Restaurare_proba_")]; s.assertEqual(len(d), 1); s.assertEqual(open(os.path.join(s.t, d[0], "ANM_OpenData_2027/alaro4/2026123100/f3"), "rb").read(), b"\3" * 1000)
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


if __name__ == "__main__": unittest.main()
