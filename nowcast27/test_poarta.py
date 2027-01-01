"""ADV-03, ADV-08 … ADV-16 și regulile porții. Numai date construite: niciun lot, niciun scor de candidat."""
import datetime as dt, json, math, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import evaluator as ev, poarta as p
C0 = p.config(); n_ = np.nan
def inghetat(f=None):
    """o configurație construită, înghețată numai în memorie, cu toate câmpurile completate; nu este cea din depozit"""
    D = json.loads(C0.octeti); D["stare"] = "inghetat"; D["alarme"]["pofd_referinta_calibrare"] = {"|".join(map(str, x)): 2. for x in STRATE}; D["abatere_episod_calibrare_pp"] = 15.; D["statistica"]["repetari"] = 2000; D["efect_alternativ"]["castig_pod_pp"] = 15.; D["adevar"] = {"sursa": "construit", "calibrare_sha256": "a" * 64, "calibrare_perioada": "construită"}
    if f: f(D)
    return p.Config(json.dumps(D).encode())
def dosar(S, C, **k):
    n = len(next(iter(S.values()))[0]) if S else 0; I = ["ep%d" % x for x in range(n)]; em = ["%04d" % x for x in range(100)]
    return {"config_sha256": C.sha256, "straturi": S, "episoade": {x: (I, list(I)) for x in S}, "emiteri_asteptate": em, "emiteri_evaluate": em, "acoperire": {x: {"toti": 1., "ploaie": 1., "halou": 1., "eticheta": "propriu"} for x in S}, "disponibilitate": "NRT_OBSERVAT", "adevar_sha256": "a" * 64, "lot": "prospectiv", "inghetat_la": "2027-04-01", "inceput_lot": "2027-04-02", "putere": .9, **k}
def jud(S, C, **k): return p.judeca(dosar(S, C, **k), C)
PRIM = ("galati_60", 120, 5.); CONF = [tuple(x) for x in C0["celule"]["confirmare"]]; NER = [(d, t, q) for d in ("galati_60", "galati_100") for t in (120, 180) for q in (.5, 2.)]; STRATE = [PRIM] + CONF + NER
def tabele(pod_a=.4, pod_b=.6, fa_a=100, fa_b=90, n=40, umezi=200, sam=1):
    r = np.random.default_rng(sam); z = r.normal(0, .05, n); A = []; B = []
    for k in range(n): h = lambda q: int(round(umezi * min(max(q + z[k], 0), 1))); A.append([h(pod_a), umezi - h(pod_a), fa_a, 5000 - fa_a]); B.append([h(pod_b), umezi - h(pod_b), fa_b, 5000 - fa_b])
    return np.array(A), np.array(B)
def patrat(n, r, c, l, v=6., l2=None): X = np.zeros((n, n)); X[r:r + l, c:c + (l2 or l)] = v; return X


class Configuratia(unittest.TestCase):
    def test_amprenta_si_nehotarate(s):
        import hashlib; b = open(os.path.join(p.AICI, "poarta.json"), "rb").read(); s.assertEqual(C0.sha256, hashlib.sha256(b).hexdigest()); s.assertTrue({"abatere_episod_calibrare_pp", "alarme.pofd_referinta_calibrare", "adevar.sursa"} <= set(p.nehotarate(C0))); s.assertEqual(C0["stare"], "propunere")
        v, m, _ = jud({k: tabele() for k in STRATE}, C0); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("„propunere”", " ".join(m))
    def test_schema_stricta(s):
        import tempfile; D = json.loads(C0.octeti); D["altceva"] = 1
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f: json.dump(D, f); f.flush(); s.assertRaises(ValueError, p.config, f.name)
    def test_valorile_aprobate(s): s.assertEqual((C0["celule"]["primara"], C0["episoade"]["minim"], C0["episoade"]["ore_uscate"], C0["obiecte"]["arie_min"], C0["obiecte"]["iou_min"], C0["pod_csi_pierdere_pp"], C0["statistica"]["repetari"], C0["alarme"]["marja_pp"], C0["alarme"]["marja_parte_din_referinta"]), (["galati_60", 120, 5.], 30, 12., .5, .2, 1., 10000, .25, .05))


class Judecata(unittest.TestCase):
    def j(s, S=None, C=None, **k): return jud({**{x: tabele() for x in STRATE}, **(S or {})}, C or inghetat(), **k)
    def test_admis_numai_cu_toate(s): v, m, d = s.j(); s.assertEqual((v, m), (p.ADMIS, [])); s.assertEqual(len(d["config_sha256"]), 64)
    def test_A1_fiecare_lipsa_din_dosar_opreste(s):
        for k in p.DOSAR: v, m, _ = s.j(**{k: None}); s.assertNotEqual(v, p.ADMIS, k); s.assertIn("lipsește din dosar: " + k, m)
    def test_A1_dosar_nesustinut(s):
        C = inghetat(); I = ["ep%d" % x for x in range(40)]; em = ["%04d" % x for x in range(100)]; E = {x: (I, I) for x in STRATE}; A = dosar({x: tabele() for x in STRATE}, C)["acoperire"]
        for k, q in ((dict(config_sha256="b" * 64), "înghețată pentru lot"), (dict(episoade={**E, PRIM: (I, I[::-1])}), "identice"), (dict(episoade={**E, PRIM: (["x"] * 40,) * 2}), "identice"), (dict(episoade={**E, PRIM: (["z%d" % x for x in range(40)],) * 2}), "aceleași episoade"), (dict(emiteri_evaluate=em[:90]), "90 din 100"), (dict(emiteri_asteptate=[]), "din 0"),
                     (dict(acoperire={**A, PRIM: {"eticheta": "FARA_ADEVAR"}}), "FARA_ADEVAR"), (dict(acoperire={**A, PRIM: {"toti": 1., "ploaie": .5, "halou": 1., "eticheta": "propriu"}}), "nu susține"), (dict(disponibilitate="APPROX_AVAILABILITY"), "APPROX"), (dict(lot="retrospectiv"), "prospectiv"), (dict(inceput_lot="2027-03-01"), "prospectiv"), (dict(adevar_sha256="c" * 64), "calibrat"), (dict(putere=.79), "0.79")):
            v, m, _ = s.j(C=C, **k); s.assertEqual(v, p.NECONCLUDENT, k); s.assertIn(q, " ".join(m))
    def test_A1_configuratia_schimbata_in_memorie(s): C = inghetat(); C["castig_pod_pp"] = 1.; v, m, _ = s.j(C=C); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("nu este cea citită", " ".join(m)); v, m, _ = p.judeca(dosar({x: tabele() for x in STRATE}, inghetat()), dict(inghetat())); s.assertEqual(v, p.NECONCLUDENT)
    def test_alarme_intr_un_singur_strat(s): v, m, _ = s.j({NER[3]: tabele(fa_b=101)}); s.assertEqual(v, p.RESPINS); s.assertIn("mai multe alarme false", m[0])
    def test_alarme_resping_si_la_putine_episoade(s): v, _, _ = s.j({x: tabele(fa_b=120, n=6) for x in STRATE}); s.assertEqual(v, p.RESPINS)
    def test_castig_prea_mic(s): v, m, _ = s.j({PRIM: tabele(pod_b=.45)}); s.assertEqual(v, p.RESPINS); s.assertIn("celula primară", m[0])
    def test_regresie_la_prag_mic(s): v, m, _ = s.j({NER[0]: tabele(pod_b=.39)}); s.assertEqual(v, p.RESPINS); s.assertTrue(any("scade" in x for x in m))
    def test_putine_episoade(s): v, m, _ = s.j({x: tabele(n=29) for x in STRATE}); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("29 episoade umede din 30", " ".join(m))
    def test_strat_lipsa(s): v, m, _ = jud({x: tabele() for x in STRATE[:-1]}, inghetat()); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("lipsesc straturi", " ".join(m))
    def test_identic_cu_referinta(s):
        A, _ = tabele(); v, m, d = s.j({x: (A, A) for x in STRATE}); s.assertEqual(v, p.RESPINS); s.assertEqual([x for x in m if "alarme" in x or "scade" in x], [], "fără câștig, dar nu este regresie")
    def test_pixeli_umezi_putini(s):
        A, B = tabele(); A[0, :2] = (0, 10); B[0, :2] = (10, 0); d = p.diferente(A, B, inghetat()); A2, B2 = A.copy(), B.copy(); A2[0, :2] = B2[0, :2] = (5, 5); s.assertEqual(d["POD"][0], p.diferente(A2, B2, inghetat())["POD"][0], "nu intră la POD"); B[0, 2:] = (1000, 4000); s.assertGreater(p.diferente(A, B, inghetat())["FA"][0], d["FA"][0], "dar intră la alarme")
    def test_tabele_nevalide(s):
        A, B = tabele(); X = B.astype(float); X[0, 1] += 5; Y = B.astype(float); Y[0, 0] = -1; Z = B.astype(float); Z[0, 0] = n_
        for q in (X, Y, Z, B[:5], B[:0]): s.assertRaises(ValueError, p.diferente, A, q, inghetat()); s.assertEqual(s.j({PRIM: (A, q)})[0], p.NECONCLUDENT)
    def test_holm(s): s.assertEqual(p.holm({"a": .01, "b": .02, "c": .04}, .05), {"a": True, "b": True, "c": True}); s.assertEqual(p.holm({"a": .01, "b": .03, "c": .04}, .05), {"a": True, "b": False, "c": False})
    def test_un_singur_episod(s): A, B = tabele(pod_b=.4); B[0, 0] = 200; B[0, 1] = 0; a, b = p.fara_un_episod(A, B); s.assertLess(a, .01); s.assertGreater(b, .5)
    def test_marja_alarmelor(s):
        def f(D): D["alarme"]["pofd_referinta_calibrare"] = {k: 0. for k in D["alarme"]["pofd_referinta_calibrare"]}
        A, B = tabele(fa_b=100); B[:20, 2] -= 30; B[:20, 3] += 30; B[20:, 2] += 30; B[20:, 3] -= 30; v, m, _ = s.j({PRIM: (A, B)}, inghetat(f)); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("limita de sus a POFD", " ".join(m))
    def test_A2_puterea_portii_intregi(s):
        """la un efect real de exact +10 pp, cerința „câștig punctual ≥ 10 pp” ține singură puterea la cel mult jumătate, deși testul simplu pare suficient"""
        s.assertAlmostEqual(p.putere(15., 30, C0), .9774, 2)
        def f(D): D["statistica"]["repetari"] = 200; D["statistica"]["simulari_putere"] = 60
        C = inghetat(f); A = {x: tabele(pod_a=.4, umezi=2000 if x[2] >= 5 else 20000, fa_a=100)[0] for x in STRATE}; R = {}
        for ner in (0., 2.):
            q = json.loads(C.octeti); q["efect_alternativ"]["neregresie_pp"] = ner; Cq = p.Config(json.dumps(q).encode())
            for e in (10., 20.): R[ner, e] = tuple(p.putere_poarta(A, 30, Cq, e, .5, legate=g) for g in (False, True))
        print("PUTERE| (efect real la 0,5 și 2 mm/h; la 5 mm/h): (straturi independente, legate)", R)
        s.assertLess(max(R[2., 10.]), .7); s.assertGreater(min(R[2., 20.]), .9); s.assertLess(max(R[0., 20.]), .8, "fără un câștig real la pragurile mici, regula «Δ ≥ 0 în fiecare strat» lasă puterea mică")


class Episoade(unittest.TestCase):
    def e(s, pauza, ac=1., doc=True):
        o = list(range(40)); u = [x < 3 or x >= 3 + pauza for x in o]; return p.episoade(o, u, [1. if x else ac for x in u], C0, {3 + pauza} if doc else ())
    def test_separare(s):
        s.assertEqual(max(s.e(12)), 1); s.assertEqual(max(s.e(11)), 0, "11 ore uscate nu ajung (A2)"); s.assertEqual(max(s.e(12, ac=.9)), 0, "date lipsă: se unesc"); s.assertEqual(max(s.e(12, ac=None)), 0); s.assertEqual(max(s.e(12, doc=False)), 0, "fără documentare sinoptică: se unesc"); s.assertEqual(s.e(12)[5], -1)
    def test_A2_grila_cu_goluri(s):
        s.assertRaises(ValueError, p.episoade, [0, 24], [True, True], [1, 1], C0, {24}); s.assertRaises(ValueError, p.episoade, [1, 0], [True, True], [1, 1], C0); s.assertRaises(ValueError, p.episoade, [0, 1], [True], [1, 1], C0)
        u = [True] + [False] * 6 + [None] + [False] * 6 + [True]; s.assertEqual(max(p.episoade(list(range(15)), u, [1.] * 15, C0, {14})), 0, "o oră nemăsurată în pauză unește")


class Obiecte(unittest.TestCase):
    M = np.ones((60, 60), bool)
    def c(s, O, F): return p.celule(F, O, s.M, 5., 1., C0)
    def test_arii(s):
        a4, a8, a16 = patrat(60, 20, 20, 2), patrat(60, 20, 20, 2, l2=4), patrat(60, 19, 19, 4)
        for O, F, l in ((a4, a4, 1), (a4, a16, 0), (a16, a4, 0), (a4, a8, 1), (a8, a4, 1)): s.assertEqual(s.c(O, F)["lovite"], l)
    def test_deplasare_disjunct_alungit(s):
        O = patrat(60, 20, 20, 10); s.assertEqual(s.c(O, patrat(60, 20, 24, 10))["lovite"], 1); r = s.c(O, patrat(60, 20, 27, 10)); s.assertEqual((r["lovite"], r["ratate"], r["false"]), (0, 1, 1))
        L1, L2 = patrat(60, 20, 5, 3, l2=40), patrat(60, 24, 5, 3, l2=40); r = s.c(L1, L2); s.assertEqual((r["lovite"], r["aproape"]), (0, 1), "centre apropiate, dar fără suprapunere: aproape, nu lovit")
    def test_divizat_unit(s):
        O = patrat(60, 20, 10, 10, l2=30); F = O.copy(); F[:, 30:32] = 0; r = s.c(O, F); s.assertEqual((r["lovite"], r["false"], r["divizate"]), (1, 1, 1)); s.assertEqual(s.c(F, O)["unite"], 1)
    def test_sub_4_km2(s): O = np.zeros((60, 60)); O[5, 5:8] = 6; s.assertEqual(s.c(O, O)["lovite"], 0)


class Adversariale(unittest.TestCase):
    def test_ADV_03_rezerva(s):
        O = patrat(60, 20, 20, 10); F = O.copy(); F[20:25, 20:30] = n_; a = p.acoperire(O, F, np.ones(O.shape, bool), 5., 1., C0); s.assertEqual((a["rezerva_pe_ploaie"], a["eticheta"]), (.5, "FALLBACK_DOMINATED"))
        C = inghetat(); S = {x: tabele() for x in STRATE}; v, m, _ = jud(S, C, acoperire={**dosar(S, C)["acoperire"], PRIM: a}); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("nu se poate atribui candidatului", " ".join(m)); s.assertEqual(p.acoperire(O * n_, O, np.ones(O.shape, bool), 5., 1., C0)["eticheta"], "FARA_ADEVAR"); G = np.where(np.isfinite(F), F, 0.); G[0, 0] = n_; s.assertEqual(p.acoperire(O, G, np.ones(O.shape, bool), 5., 1., C0)["eticheta"], "propriu")
    def test_ADV_08_totul_uscat(s):
        O = np.zeros((100, 20, 20)); O[95:, 5:9, 5:9] = 8; M = np.ones((20, 20), bool); pr = np.zeros((20, 20)); b = [ev.brier(pr, o, M, 5.) for o in O]; cl = (O >= 5).mean(); br = sum(x[0] for x in b) / sum(x[1] for x in b); s.assertLess(br, .01, "Brier brut pare foarte bun"); s.assertLess(1 - br / (cl * (1 - cl)), 0, "dar BSS față de climatologie este negativ")
        T = sum(ev.contingenta(np.zeros((20, 20)), o, M, 5.) for o in O); r = ev.scoruri(T); s.assertEqual((r["POD"], r["CSI"]), (0, 0)); v, m, _ = jud({x: tabele(pod_b=0, fa_b=0) for x in STRATE}, inghetat()); s.assertEqual(v, p.RESPINS, "zero alarme nu ajunge"); s.assertEqual(p.scari_efective(1., (5, 10, 20, 40, 80)), {5: 5, 10: 11, 20: 21, 40: 41, 80: 81})
    def test_ADV_09_fss(s):
        r = np.random.default_rng(3); O = np.zeros((80, 80)); O[30:42, 30:42] = 6; F = np.roll(O, 3, 1); M = np.ones(O.shape, bool); X = p.fss(F, O, M, 5., 1., (1, 5, 11)); v = [p.fss_val(X[k]) for k in (1, 5, 11)]; s.assertTrue(v[0] < v[1] < v[2])
        try: from pysteps.verification.spatialscores import fss as ps
        except ImportError: ps = None; s.assertNotEqual(os.environ.get("CERE_PYSTEPS"), "1", "pysteps lipsește din probă")
        if ps: [s.assertAlmostEqual(a, float(ps(F, O, 5., k)), delta=1e-6) for a, k in zip(v, (1, 5, 11))]; print("ADV-09| comparat cu pysteps:", v)
        def lent(k): h = k // 2; g = lambda Y, i, j: (Y[max(i - h, 0):i + h + 1, max(j - h, 0):j + h + 1]); N = D = 0.; B = np.where(np.isfinite(F2) & np.isfinite(O), 1, 0); W = lambda Y: np.array([[g((np.nan_to_num(Y, nan=-1) >= 5) * B, i, j).sum() / max(g(B, i, j).sum(), 1e-9) for j in range(80)] for i in range(80)]); f, o = W(F2), W(O); return 1 - ((f - o) ** 2)[B > 0].sum() / (f ** 2 + o ** 2)[B > 0].sum()
        F2 = F.copy(); F2[r.random(F.shape) < .1] = n_; s.assertAlmostEqual(p.fss_val(p.fss(F2, O, M, 5., 1., (5,))[5]), lent(5), delta=1e-9); Z = np.zeros_like(O); s.assertIsNone(p.fss_val(p.fss(Z, Z, M, 5., 1., (5,))[5])); s.assertEqual(p.fss_val(p.fss(F, Z, M, 5., 1., (5,))[5]), 0); s.assertAlmostEqual(p.fss_uniform(O, M, 5.), .5 + 144 / 6400 / 2)
    def test_ADV_10_initiere(s):
        V = patrat(100, 10, 10, 10); e = [np.roll(V, -k, 1) for k in (2, 1, 0)]; N, G = patrat(100, 60, 60, 6), patrat(100, 60, 20, 6); M = np.ones((100, 100), bool); O = np.roll(V, 4, 1) + N; r = p.initiere(np.roll(V, 4, 1) + N + G, O, M, e, 5., 1., C0); s.assertEqual((r["lovite"], r["ratate"], r["false"], r["POD"], r["FAR"], r["CSI"], r["bias_arie"]), (1, 0, 1, 1., .5, .5, 2.)); r = p.initiere(np.roll(V, 4, 1), O, M, e, 5., 1., C0); s.assertEqual(r["POD"], 0, "advecția perfectă nu ascunde nașterea ratată")
    def test_ADV_11_episoade(s):
        r = np.random.default_rng(5); ep = np.repeat(np.arange(10), 50); bine = [0, 0]; L = [[], []]; C = inghetat(lambda D: D["statistica"].update(repetari=400))
        for k in range(60):
            x = 2 + math.sqrt(.9) * r.normal(size=10)[ep] + math.sqrt(.1) * r.normal(size=500)
            for q, f in enumerate((True, False)): a, b = p.interval_medie(x, ep, C, f); bine[q] += a <= 2 <= b; L[q].append(b - a)
        s.assertGreater(np.mean(L[0]), 4 * np.mean(L[1])); s.assertGreater(bine[0], 48); s.assertLess(bine[1], 25); print("ADV-11| acoperirea reală: episoade %d din 60, naiv %d din 60" % tuple(bine))
    def test_ADV_12_lipsuri(s): x = p.limite_lipsa(1000, 12672, 1893); s.assertEqual(round(x["acoperire"], 3), .87); s.assertTrue(x["jos"] < x["masurat"] < x["sus"]); s.assertIn("stații–zile", x["ce"])
    def test_ADV_13_miscare(s): r = np.random.default_rng(1); from scipy.ndimage import gaussian_filter as g; A = np.maximum(g(r.normal(size=(128, 128)), 4) * 40, 0); B = np.roll(A, (3, -5), (0, 1)); s.assertEqual(p.deplasare(A, 2.21 * B), (3, -5)); s.assertAlmostEqual((2.21 * B).mean() / A.mean(), 2.21, 6)
    def test_ADV_14_15_viitorul(s):
        u = lambda h, m=0: dt.datetime(2026, 12, 29, h, m); z = dt.timedelta(minutes=5)
        with s.assertRaises(p.Scurgere): p.disponibil(u(6), u(12, 52), z, scris_pe_server=u(5, 50), valabil=u(8))
        with s.assertRaises(p.Scurgere): p.disponibil(u(6), None, z, scris_pe_server=u(5, 50))
        scan = u(11, 55); v = scan + dt.timedelta(minutes=14)
        with s.assertRaises(p.Scurgere): p.disponibil(u(12), v, dt.timedelta(minutes=2))
        s.assertTrue(p.disponibil(u(12, 11), v, dt.timedelta(minutes=2)))
        with s.assertRaisesRegex(p.Scurgere, "NON_NRT_WARNING"): p.disponibil(u(13), v, dt.timedelta(minutes=2), reprocesat=True)
    def test_ADV_16_cumul(s):
        a = dict(rulare="00", de=0, pana=3, unitate="kg m-2", val=[1., 4.]); b = dict(a, pana=6, val=[3., 4.5]); s.assertEqual(p.cumul_intre(a, b).tolist(), [2., .5]); np.testing.assert_allclose(p.cumul_intre(a, dict(b, unitate="m", val=[.003, .0045])), [2., .5]); s.assertEqual(p.cumul_intre(a, dict(b, de=3, val=[2., .5])).tolist(), [2., .5], "contor resetat")
        for x in (dict(b, unitate="mm/h"), dict(b, unitate="unknown"), dict(b, rulare="06"), dict(b, de=1), dict(b, val=[.5, 4.5]), dict(b, pana=3), dict(b, de=3, pana=2), dict(b, de=3, val=[-4., 1.]), dict(b, val=[n_, 1.]), dict(b, val=[3.]), dict(b, val=[])): s.assertRaises(p.Ambiguu, p.cumul_intre, a, x)
    def test_sal(s):
        O = patrat(60, 20, 20, 10); M = np.ones(O.shape, bool); x = p.sal(O, O, M, 5., 1., C0); s.assertEqual((x["S"], x["A"], x["L"]), (0, 0, 0)); x = p.sal(np.roll(O, 10, 1), O, M, 5., 1., C0); s.assertEqual((x["S"], x["A"]), (0, 0)); s.assertAlmostEqual(x["L"], 10 / math.hypot(59, 59)); Z = np.zeros_like(O); s.assertEqual(p.sal(O, Z, M, 5., 1., C0), {"S": None, "A": 2., "L": None}); s.assertEqual(p.sal(Z, Z, M, 5., 1., C0)["A"], None); s.assertEqual(p.sal(O, O, M & False, 5., 1., C0), {"S": None, "A": None, "L": None}); s.assertAlmostEqual(p.sal(2 * O, O, M, 5., 1., C0)["A"], 2 / 3)


if __name__ == "__main__": unittest.main()
