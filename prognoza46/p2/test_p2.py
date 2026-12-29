"""Teste ale regulilor protocolului 2. Datele artificiale verifică numai mecanica, nu priceperea."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import reguli as p
T = lambda *a: dt.datetime(2026, *a, tzinfo=p.UTC)
TOATE = [T(7, 1) + k * 6 * p.H for k in range(40)]


class Timpul(unittest.TestCase):
    def test_nimic_din_viitor(s):
        """toate emiterile, modelele și întârzierile de sensibilitate: rularea aleasă era disponibilă, iar orizontul acoperă +6 h"""
        for m in p.INTARZ:
            for plus in (0, 1, 3):
                for c in ((0, 12), (0, 6, 12, 18)):
                    for k in range(24):
                        t = T(7, 5) + k * p.H; R, ex = p.alege(m, t, TOATE, c, plus); s.assertEqual(len(R), 2, (m, plus, c, k))          # cazul auditului: 19 UTC, 12 UTC încă indisponibilă, precedenta de 12 UTC
                        for r in R: s.assertLessEqual(p.disponibila_de(m, r, plus), t); s.assertGreaterEqual(r + p.ORIZONT * p.H, t + 6 * p.H); s.assertIn(r.hour, c)
    def test_rularea_mai_noua_lipsa(s): t = T(7, 5, 20); a = p.alege("ecmwf_ifs", t, TOATE)[0]; b = p.alege("ecmwf_ifs", t, [r for r in TOATE if r != a[0]])[0]; s.assertEqual((a[0], b[0]), (T(7, 5, 12), a[1]))
    def test_ecmwf_025_refuzat(s):
        with s.assertRaises(KeyError): p.alege("ecmwf_ifs025", T(7, 5), TOATE)
    def test_manifest(s):
        t = T(7, 5, 12); i = dict(run_time=T(7, 5), valid_start=T(7, 5, 15), valid_end=T(7, 5, 16), first_available_at=T(7, 5, 11)); s.assertTrue(p.verifica_intrare(i, t)); s.assertFalse(p.verifica_intrare(dict(i, first_available_at=T(7, 5, 12, 1)), t)); s.assertFalse(p.verifica_intrare(dict(i, first_available_at=None), t))
    def test_interval(s): s.assertEqual(p.interval(T(9, 30, 21), 6), (T(10, 1, 2), T(10, 1, 3)))
    def test_calendar(s):
        import comun
        a, b = p.PERIOADE["test_nevazut"]; vechi = (dt.date(2026, 9, 26), dt.date(2026, 11, 11)); s.assertEqual((comun.ZI0, comun.ZI1) if "P46_ZI0" not in os.environ else vechi, vechi); s.assertTrue(b < vechi[0], "testul nu atinge zilele protocolului 1"); s.assertGreater((a - p.PERIOADE["calibrare"][1]).days, 1)
        L = [p.perioada(dt.date(2026, 6, 25) + dt.timedelta(days=k)) for k in range(98)]; s.assertNotIn(None, L)


class Cumulul(unittest.TestCase):
    def test_orar(s):
        r = np.random.default_rng(1); h = r.gamma(.3, 2, (42, 5, 6)); C = np.concatenate([np.zeros((1, 5, 6)), np.cumsum(h, 0)]); P, c = p.orar(C, range(43)); np.testing.assert_allclose(P, h, atol=1e-4); s.assertEqual(c, {"rotunjire": 0, "reluare": 0, "lipsa": 0})
    def test_lipsa_si_reluare(s):
        C = np.arange(7.0)[:, None] * np.ones((7, 3)); C[3, 1] = np.nan; C[5:, 2] = 1.0; C[2, 0] = 0.995; P, c = p.orar(C, range(7)); s.assertTrue(np.isnan(P[2, 1]) and np.isnan(P[3, 1])); s.assertTrue(np.isnan(P[4, 2])); s.assertEqual(P[1, 0], 0); s.assertEqual((c["rotunjire"], c["reluare"], c["lipsa"]), (1, 1, 2)); P, c = p.orar(C[[0, 1, 2, 4]], [0, 1, 2, 4]); s.assertTrue(np.isnan(P[2:]).all())


class Manifestul(unittest.TestCase):
    def test_puncte(s):
        import copy, aduna_puncte2 as q
        r = T(7, 1, 6); V = q.M["ecmwf_ifs"][1]; t0 = int(r.timestamp()); x = {"hourly_units": {v: q.UN[v] for v in V}, "hourly": {"time": [t0 + 3600 * h for h in range(43)], **{v: [1.0] * 43 for v in V}}}; J = [copy.deepcopy(x) for _ in q.PCT]; J[0]["hourly"]["precipitation"][0] = None; j, m = q.valideaza(copy.deepcopy(J), r, V); s.assertEqual(m["precipitation"]["valide"], 81 * 42); s.assertEqual(m["cape"]["asteptate"], 81 * 43)
        K = copy.deepcopy(J); K[5]["hourly"]["precipitation"][7] = None; K[6]["hourly"]["precipitation"][8] = -1; j, m = q.valideaza(K, r, V); s.assertEqual((m["precipitation"]["lipsa"], m["precipitation"]["termene_lipsa"], m["precipitation"]["numar_nevalide"]), (1, [7], 1)); s.assertIsNone(j[6]["hourly"]["precipitation"][8], "valoarea nevalidă devine lipsă, nu zero")
        for strica in (lambda z: z.pop(), lambda z: z[3]["hourly"]["time"].pop(), lambda z: z[2]["hourly_units"].update(precipitation="inch"), lambda z: z[80]["hourly"]["time"].__setitem__(4, 0)):
            K = copy.deepcopy(J); strica(K)
            with s.assertRaises(ValueError): q.valideaza(K, r, V)


class Ecoul(unittest.TestCase):
    N = 121
    def f(s, v=0.0, q=1.0): return np.full((s.N, s.N), v), np.full((s.N, s.N), q)
    def test_trei_clase(s):
        R, Q = s.f(); c, a = p.clase(R, Q); m = s.N // 2; s.assertEqual(c[m, m], p.FARA); s.assertAlmostEqual(a[m, m], 1); s.assertEqual(c[0, 0], p.NECUNOSCUT, "marginea câmpului nu este absență"); R2 = R.copy(); R2[m, m + 20:m + 22] = 1.0; c = p.clase(R2, Q)[0]; s.assertEqual((c[m, m], c[m, m - 10]), (p.ECOU, p.FARA)); R2[m, m + 21] = 0; s.assertEqual(p.clase(R2, Q)[0][m, m], p.FARA, "un pixel izolat nu este ecou")
    def test_nodata_nu_e_zero(s):
        R, Q = s.f(); m = s.N // 2; n = p.disc(50).sum(); R.ravel()[np.random.default_rng(2).permutation(R.size)[: int(.04 * R.size)]] = np.nan; s.assertEqual(p.clase(R, Q)[0][m, m], p.FARA); R[m - 10:m + 10, m - 10:m + 10] = np.nan; c, a = p.clase(R, Q); s.assertEqual(c[m, m], p.NECUNOSCUT); s.assertLess(a[m, m], .95); s.assertGreater(n, 1900)
    def test_calitatea(s):
        """valoare 0 cu QI mic sau lipsă = necunoscut; ecou cu QI mic nu este ecou, dar nici absență"""
        for q in (.49, 0.0, np.nan): R, Q = s.f(q=q); s.assertTrue((p.clase(R, Q)[0] == p.NECUNOSCUT).all())
        R, Q = s.f(); m = s.N // 2; R[m - 12:m + 12, m - 12:m + 12] = 5; Q[m - 12:m + 12, m - 12:m + 12] = .2; s.assertEqual(p.clase(R, Q)[0][m, m], p.NECUNOSCUT)


class Verdictul(unittest.TestCase):
    def date(s, dpod=.15, df=-5, zile=24):
        r = np.random.default_rng(3); T_ = {}
        for d, c in p.CERUTE:
            for L in p.TERMENE: o = r.integers(80, 120, zile); a = np.stack([(.3 * o).round(), o - (.3 * o).round(), np.full(zile, 60), np.full(zile, 900)], 1).astype(float); h = np.round((.3 + dpod) * o); T_[d, c, L] = (a, np.stack([h, o - h, np.full(zile, 60 + df), np.full(zile, 900 - df)], 1).astype(float))
        return T_
    K = dict(pluviometre=True, intens=True, celelalte_neschimbate=True)
    def test_trece(s): s.assertEqual(p.verdict(s.date(), **s.K), (True, []))
    def test_un_singur_criteriu(s):
        for k in list(s.date()):
            x = s.date(); x[k][1][0, 2] += 200; x[k][1][0, 3] -= 200; s.assertFalse(p.verdict(x, **s.K)[0]); x = s.date(); del x[k]; s.assertIn("nemăsurat", p.verdict(x, **s.K)[1][0])
        s.assertFalse(p.verdict(s.date(dpod=.09), **s.K)[0]); s.assertFalse(p.verdict(s.date(df=1), **s.K)[0]); s.assertFalse(p.verdict(s.date(), "reutilizat_toamna", **s.K)[0])
        for k in s.K: s.assertFalse(p.verdict(s.date(), **{**s.K, k: None})[0]); s.assertFalse(p.verdict(s.date(), **{**s.K, k: False})[0])
    def test_alte_cazuri(s): x = s.date(); k = list(x)[0]; x[k][1][0, 0] += 50; s.assertIn("alte cazuri", p.verdict(x, **s.K)[1][0])
    def test_masca_comuna(s): y = np.array([1, np.nan, 0, 2.]); k, c = p.aceleasi_cazuri(y, np.array([1, 1, np.nan, 0]), np.array([0, 1, 1, np.nan])); s.assertEqual((k.tolist(), c["comune"]), ([True, False, False, False], 1))


if __name__ == "__main__": unittest.main()
