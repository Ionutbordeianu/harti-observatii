import io, os, sys, tempfile, threading, unittest, urllib.error
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]; import inghetat as g
class R(g.Raspuns): pass
class T(unittest.TestCase):
    def setUp(s): s.d = tempfile.mkdtemp(); s.n = 0
    def server(s, req, data=None, timeout=0): s.n += 1; return R(b"versiunea %d" % s.n, {"Last-Modified": "azi"})
    def Z(s, f=None): z = g.Inghetat(s.d, f or s.server, somn=lambda x: None); z.emitere("202612300900"); return z
    def test_model_actualizat_intre_A_si_B(s):
        """auditul B47-6: fișierul se schimbă pe server între cele două citiri; amândouă primesc primii octeți"""
        a, b = s.Z(), s.Z(); x = a.urlopen("http://x/runs.js?x=123").read(); s.assertEqual(x, b.urlopen("http://x/runs.js?x=456").read()); s.assertEqual((x, s.n), (b"versiunea 1", 1)); s.assertEqual(a.citit, b.citit); b.emitere("202612301200"); s.assertEqual(b.urlopen("http://x/runs.js").read(), b"versiunea 2")
    def test_versiunea_ceruta_ramane_distincta(s): a = s.Z(); a.urlopen("http://x/h01.js?r=7-1"); s.assertEqual(a.urlopen("http://x/h01.js?r=7-2").read(), b"versiunea 2"); s.assertNotEqual(a.cheie("u", b"1"), a.cheie("u", b"2"))
    def test_eroarea_este_aceeasi(s):
        def f(req, data=None, timeout=0):
            s.n += 1
            if s.n == 1: raise urllib.error.HTTPError(req, 404, "", None, None)
            return R(b"aparut", {})
        for z in (s.Z(f), s.Z(f)):
            with s.assertRaises(urllib.error.HTTPError): z.urlopen("http://x/a")
        s.assertEqual(s.n, 1)
    def test_concurenta(s): zz = [s.Z() for _ in range(8)]; o = []; t = [threading.Thread(target=lambda z=z: o.append(z.urlopen("http://x/a").read())) for z in zz]; [x.start() for x in t]; [x.join() for x in t]; s.assertEqual((set(o), s.n), ({b"versiunea 1"}, 1))
    def test_lista(s): s.assertEqual(s.Z().lista(lambda: {"BAR": {"1": "2"}}), s.Z().lista(lambda: 1 / 0))
    def test_dat_stricat(s):
        """reauditul 8223879833: fișierul înghețat modificat pe disc nu se mai întoarce în tăcere, iar stările erorilor sunt distincte"""
        a = s.Z(); a.urlopen("http://x/a"); p = [os.path.join(s.d, "202612300900", f) for f in os.listdir(os.path.join(s.d, "202612300900")) if f.endswith(".dat")][0]; b = s.Z(); b.urlopen("http://x/a"); s.assertEqual(set(b.stari.values()), {"bine"})
        for x in (b"versiunea 9", b"vers"):
            open(p, "wb").write(x); b = s.Z()
            with s.assertRaises(g.Stricat): b.urlopen("http://x/a")
            s.assertEqual(list(b.stari.values()), ["stricat"])
        def f404(r, data=None, timeout=0): raise urllib.error.HTTPError(r, 404, "", None, None)
        def cade(r, data=None, timeout=0): raise OSError("rupt")
        for f, u, e in ((f404, "http://x/b", "http"), (cade, "http://x/c", "rețea")):
            c = s.Z(f)
            with s.assertRaises(urllib.error.URLError): c.urlopen(u)
            s.assertEqual(list(c.stari.values()), [e])
class Ora(unittest.TestCase):
    """câmpul termenului L = intervalul modelului care conține L; adevărul = 12 cadre de 5 minute. Rampă și impuls la capătul orei"""
    def test_rampa_si_impuls(s):
        import ablatie_nwp as an
        for minut in (0, 30):                                # emitere la fix și la jumătate; orele modelului sunt la fix
            for ploaie in (lambda q: q / 60., lambda q: 12. * (q % 60 >= 55), lambda q: 12. * (q % 60 < 5)):
                r = np.array([ploaie(q) for q in range(0, 900, 5)]); model = lambda L: r[(minut + L) // 60 * 12:][:12].mean()
                for h in range(180, 481, 60):
                    y = r[(minut + h - 60) // 5:][:12].mean(); x = an.cumul_ora(model, h); s.assertAlmostEqual(x, y, delta=1e-9 if minut == 0 else .26)
        r = np.zeros(200); r[59] = 12; model = lambda L: r[L // 60 * 12:][:12].mean(); s.assertEqual([an.cumul_ora(model, h) for h in (240, 300, 360)], [0, 1, 0]); s.assertIsNone(an.cumul_ora(lambda L: None, 240))
    def test_reuniunea_volumelor(s):
        """reauditul 8227615205: un volum dBZ sau V văzut numai de A nu mai trece; numai polarimetria este ablația"""
        import ablatie_nwp as an; f = an.volume_radar; c = {"BAR_1dBZ|d1,d2": "7", "BAR_1V|d1": "8"}; x = f({**c, "BAR_1ZDR|d1": "1", "BAR_1RhoHV|d1": "2", "BAR_1dBZ|d1": "5"}, c); s.assertEqual((x["comune"], x["polarimetrice"], x["alte_seturi"], x["numai_A"], x["numai_B"], x["diferite"]), (2, 2, 1, [], [], []))
        M = {"u": ["1"]}; g = lambda ra, rb: an.aceleasi_intrari({"intrari": M, "radar": {"necitite": [], "cadre": {}, "sha": ra}}, {"intrari": M, "radar": {"necitite": [], "cadre": {}, "sha": rb}})["valid"]; s.assertTrue(g({**c, "BAR_1KDP|d": "1"}, c))
        for ra, rb in (({**c, "BAR_2dBZ|d1": "9"}, c), ({**c, "BAR_2V|d1": "9"}, c), (c, {**c, "BAR_2dBZ|d1": "9"}), (c, {**c, "BAR_1ZDR|d1": "9"}), ({**c, "BAR_1V|d1": "x"}, c), ({"BAR_1dBZ|d1": "1"}, {"BAR_1dBZ|d2": "1"})): s.assertFalse(g(ra, rb))
        b, o = {"valid": False}, {"valid": True}; f = an.lant; pl = lambda *h: ["20261230" + x for x in h]; L3 = pl("1600", "1800", "2000"); s.assertEqual(f([(L3, dict.fromkeys(L3, o))], spin=180), dict.fromkeys(L3))
        x = f([(L3[:2], dict.fromkeys(L3[:2], o))]); s.assertEqual((x[L3[0]], x[L3[1]]), ("istoric scurt: 60 min din 180", None)); s.assertIsNone(f([(L3[:1], {L3[0]: o})], spin=180)[L3[0]]); s.assertTrue(f([(L3[:1], {L3[0]: o})], spin=175)[L3[0]].startswith("istoric scurt"))
        for pas in (30, 180, 185):                               # ruptura rămâne și după 3 ore: profilul este recursiv
            q = [(an.dt.datetime(2026, 12, 30) + an.dt.timedelta(minutes=pas * k)).strftime("%Y%m%d%H%M") for k in range(3)]; x = f([(q, {q[0]: b, q[1]: o, q[2]: o})], spin=180); s.assertEqual([v is None for v in x.values()], [False] * 3); s.assertEqual(x[q[2]], "istoric rupt la " + q[0])
        s.assertIsNone(f([(L3[:1], {L3[0]: b}), (L3[1:2], {L3[1]: o})], spin=180)[L3[1]], "alt proces pornește curat")
        R1, R2 = ({"necitite": [], "cadre": {"BAR": k}, "sha": c} for k in ("1", "2")); y = an.aceleasi_intrari({"intrari": M, "radar": R1}, {"intrari": M, "radar": R2}); s.assertEqual((y["valid"], y["momente_diferite"], y["volume_diferite"], y["cadre"]), (False, ["BAR"], [], [])); s.assertIsNotNone(f([(pl("1600", "1630"), dict(zip(pl("1600", "1630"), (y, o))))], spin=180)["202612301630"], "cazul reauditului 8230396098")
    def test_planul_nu_se_deduce_din_fisiere(s):
        """reauditul 8234746144, B47-6c: A și B lipsesc împreună, la mijloc, la început sau la sfârșit; planul necunoscut nu validează nimic"""
        import ablatie_nwp as an, json, tempfile; o = {"valid": True}; P = ["202612300000", "202612300200", "202612300400"]; f = lambda X, plan=P, **k: an.lant([(plan, dict.fromkeys(X, o))], spin=180, **k)
        s.assertEqual(f(P[::2]), {P[0]: None, P[1]: "absentă sau fără pereche", P[2]: "istoric rupt la " + P[1]}); s.assertEqual(f(P[1:]), {P[0]: "absentă sau fără pereche, chiar la începutul procesului", P[1]: "istoric rupt la " + P[0], P[2]: "istoric rupt la " + P[0]}); s.assertEqual(f(P[:2]), {P[0]: None, P[1]: None, P[2]: "absentă sau fără pereche"}); s.assertEqual(set(f([]).values()) & {None}, set())
        s.assertEqual(set(f(P, None).values()), {"plan necunoscut: nevalidată"}); s.assertEqual(f(P + ["202612300100"])[P[1]], "istoric rupt la 202612300100"); s.assertEqual(f(P, receptie={P[0], P[2]}), {P[0]: None, P[1]: an.FARA_REC, P[2]: None}); s.assertEqual(an.lant([(P[:1], {P[0]: o})], receptie=set())[P[0]], "istoric scurt: 60 min din 180; " + an.FARA_REC)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/j/x"); json.dump({"emiteri": ["2026-12-30T00:00:00+00:00", "2026-12-30T02:00:00+00:00"]}, open(d + "/j/x/plan.json", "w")); s.assertEqual(an.planuri(d), {d + "/j/x": P[:2]})
            json.dump({"inghetata_07": "2026-12-30T04:00:00+00:00"}, open(d + "/lot.json", "w")); os.environ["PLAN_LOT"] = d + "/lot.json"
            try: s.assertEqual(an.planuri(d)[d + "/inghetata_07"], P[2:])
            finally: del os.environ["PLAN_LOT"]
    def test_functia_operationala(s):
        """cumulul orei față de sm_rate, funcția neschimbată a motorului, cu ore cunoscute: 1, 2, 3 … mm/h; emitere la fix și la jumătate"""
        import datetime as dt, radar_galati as rg, ablatie_nwp as an
        b = dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc); k = (0, "proba", ""); meta = {"grid": None, "pint": [(h - 1, h) for h in range(1, 25)], "hours": list(range(1, 25))}; rg._SMR[k] = {"meta": meta, "base": b, "h": {h: np.full((1, 1), float(h)) for h in range(1, 25)}}
        try:
            for t0, h, asteptat in ((3, 240, 7.), (3, 300, 8.), (3.5, 240, 7.5), (3.5, 480, 11.5)): t = b + dt.timedelta(hours=t0); s.assertAlmostEqual(float(an.cumul_ora(lambda L: rg.sm_rate(k, t + dt.timedelta(minutes=L)), h)[0, 0]), asteptat)
        finally: rg._SMR.pop(k)
    def test_intrari(s):
        import ablatie_nwp as an; R = {"necitite": [], "cadre": {"BAR": "1"}, "sha": {"BAR_1dBZ|d": "7"}}; a = {"intrari": {"u": ["1"], "v": ["2"], "x/BAR_1ZDR.hdf": ["9"]}, "radar": R}; b = {"intrari": {"u": ["1"], "v": ["2"]}, "radar": R}; f = an.aceleasi_intrari; x = f(a, b); s.assertTrue(x["valid"]); s.assertEqual((x["comune"], x["intentionate"]), (2, 1)); s.assertIsNone(f({}, a))
        I = lambda q, **k: {"intrari": {**q["intrari"], **k}, "radar": R}
        for p, q in ((I(a, v=["3"]), b), (I(a, w=["3"]), b), (a, I(b, w=["3"])), (a, {**b, "radar": {**R, "necitite": ["1BAR"]}}), (a, {**b, "radar": {**R, "cadre": {"BAR": "2"}}}), (b, a), (a, {**b, "radar": {**R, "sha": {"BAR_1dBZ|d": "8"}}}), (a, {**b, "radar": {**R, "sha": {}}}), (a, {**b, "stari_intrari": {"q": "stricat"}}), ({"intrari": {}, "radar": R}, {"intrari": {}, "radar": R})): s.assertFalse(f(p, q)["valid"])
if __name__ == "__main__": unittest.main()
