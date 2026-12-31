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
        """B45-5: fiecare stricăciune se refuză separat"""
        t = T(7, 5, 12); m = dt.timedelta(minutes=1); i = dict(fel="prognoza", issue_time=t, run_time=T(7, 5), lead_h=4, valid_start=T(7, 5, 15), valid_end=T(7, 5, 16), first_available_at=T(7, 5, 11)); s.assertEqual(p.motive_intrare(i, t), []); s.assertTrue(p.verifica_intrare(dict(i, first_available_at=t), t))
        rau = [dict(run_time=t + p.H), dict(run_time=T(7, 5, 11) + m), dict(first_available_at=t + m), dict(issue_time=t + p.H), dict(lead_h=5), dict(lead_h=None), dict(valid_start=T(7, 5, 14)), dict(valid_end=T(7, 5, 15)), dict(fel=None), dict(obs_end=t), dict(run_time=dt.datetime(2026, 7, 5)), dict(valid_start=T(7, 4, 23), valid_end=T(7, 5), lead_h=-12)] + [{k: None} for k in ("issue_time", "run_time", "valid_start", "valid_end", "first_available_at")]
        for x in rau: s.assertFalse(p.verifica_intrare(dict(i, **x), t), x)
        o = dict(fel="observatie", issue_time=t, obs_start=T(7, 5, 11), obs_end=T(7, 5, 11, 45), first_available_at=t); s.assertTrue(p.verifica_intrare(o, t)); s.assertTrue(p.verifica_intrare(dict(o, obs_start=o["obs_end"]), t), "o imagine")
        for x in (dict(obs_end=t + m), dict(obs_start=T(7, 5, 11, 50)), dict(first_available_at=T(7, 5, 11, 44)), dict(run_time=T(7, 5)), dict(valid_end=t)): s.assertFalse(p.verifica_intrare(dict(o, **x), t), x)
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
        R, Q = s.f(); c, a = p.clase(R, Q); m = s.N // 2; s.assertEqual(c[m, m], p.FARA); s.assertAlmostEqual(a[m, m], 1); s.assertEqual(c[0, 0], p.NECUNOSCUT, "marginea câmpului nu este absență"); R2 = R.copy(); R2[m, m + 20:m + 22] = 1.0; c = p.clase(R2, Q)[0]; s.assertEqual((c[m, m], c[m, m - 10]), (p.ECOU, p.FARA)); R2[m, m + 21] = 0; s.assertEqual(p.clase(R2, Q)[0][m, m], p.NECUNOSCUT, "un pixel izolat nu este nici ecou, nici absență"); s.assertEqual(p.clase(R2, Q, izolat_este_ecou=True)[0][m, m], p.ECOU)
        R2 = R.copy(); R2[m, m] = 20; s.assertEqual(p.clase(R2, Q)[0][m, m], p.NECUNOSCUT, "cazul auditului: 20 mm/h, QI 1, singur"); Q2 = Q.copy(); Q2[m, m] = .2; s.assertEqual((p.clase(R2, Q2)[0][m, m], p.clase(R2, Q2, izolat_este_ecou=True)[0][m, m]), (p.NECUNOSCUT,) * 2)
    def test_nodata_nu_e_zero(s):
        R, Q = s.f(); m = s.N // 2; n = p.disc(50).sum(); R.ravel()[np.random.default_rng(2).permutation(R.size)[: int(.04 * R.size)]] = np.nan; s.assertEqual(p.clase(R, Q)[0][m, m], p.FARA); R[m - 10:m + 10, m - 10:m + 10] = np.nan; c, a = p.clase(R, Q); s.assertEqual(c[m, m], p.NECUNOSCUT); s.assertLess(a[m, m], .95); s.assertGreater(n, 1900)
    def test_calitatea(s):
        """valoare 0 cu QI mic sau lipsă = necunoscut; ecou cu QI mic nu este ecou, dar nici absență"""
        for q in (.49, 0.0, np.nan): R, Q = s.f(q=q); s.assertTrue((p.clase(R, Q)[0] == p.NECUNOSCUT).all())
        R, Q = s.f(); m = s.N // 2; R[m - 12:m + 12, m - 12:m + 12] = 5; Q[m - 12:m + 12, m - 12:m + 12] = .2; s.assertEqual(p.clase(R, Q)[0][m, m], p.NECUNOSCUT)


class Verdictul(unittest.TestCase):
    CAL = [dt.date(2027, 5, 1) + dt.timedelta(days=k) for k in range(100)]; C0 = {L: 0.0 for L in p.CELELALTE}
    def date(s, **k):
        import test_dovada
        x = test_dovada.bun(zile=s.CAL, **k); return {q: x for q in p.CERUTE}
    def test_admis(s): s.assertEqual(p.verdict(s.date(), s.CAL, s.C0), ("ADMIS", []))
    def test_audit(s):
        """B45-6: o singură zi, repetată de bootstrap, nu mai dă răspuns favorabil; nici confirmările fără numere"""
        import dovada as d
        A, B = np.array([[30, 70, 60, 900]]), np.array([[45, 55, 55, 905]]); x = d.Set(s.CAL[:1], A, B, A.sum(1), B, A, np.zeros(1)); s.assertEqual(p.verdict({q: x for q in p.CERUTE}, s.CAL[:1], s.C0)[0], "NECONCLUDENT"); s.assertEqual(p.verdict(s.date(), s.CAL, None)[0], "NECONCLUDENT"); s.assertEqual(p.verdict(s.date(), s.CAL, {**s.C0, 3: .01})[0], "RESPINS")
    def test_fiecare_strat(s):
        for q in p.CERUTE: x = s.date(); del x[q]; v, m = p.verdict(x, s.CAL, s.C0); s.assertEqual(v, "NECONCLUDENT"); s.assertIn(str(q), m[0]); x = s.date(); x[q] = s.date(df=2)[q]; s.assertEqual(p.verdict(x, s.CAL, s.C0)[0], "RESPINS", q)
    def test_calendarul(s):
        s.assertEqual(p.calendar_decizie(dt.date(2027, 8, 1)), []); s.assertEqual(p.verdict(s.date(), [], s.C0)[0], "NECONCLUDENT"); g = ("a" * 40, dt.date(2027, 5, 1)); s.assertEqual(p.calendar_decizie(s.CAL[-1], g), s.CAL)
        for z in p.PERIOADE.values():
            with s.assertRaises(ValueError): p.calendar_decizie(dt.date(2027, 8, 1), ("a" * 40, z[0]))
    def test_set(s):
        n = np.nan; x = p.fa_set(s.CAL[:2], [0, 0, 0, 1, 1, 1], [1, 0, 1, n, 0, 1], [0, 0, 0, 1, 1, n], [1, 0, n, 1, 0, 1]); s.assertEqual((x.nominale.tolist(), x.din_rezerva.tolist()), ([3, 2], [1, 0])); s.assertEqual((x.A.tolist(), x.B.tolist()), ([[0, 1, 0, 1], [0, 0, 1, 0]], [[1, 0, 0, 1], [0, 0, 0, 1]])); s.assertEqual((x.referinta.tolist(), x.serviciu.tolist()), ([[0, 2, 0, 1], [0, 0, 1, 0]], [[1, 1, 0, 1], [0, 0, 0, 1]]))
    def test_masca_comuna(s): y = np.array([1, np.nan, 0, 2.]); k, c = p.aceleasi_cazuri(y, np.array([1, 1, np.nan, 0]), np.array([0, 1, 1, np.nan])); s.assertEqual((k.tolist(), c["comune"]), ([True, False, False, False], 1))


if __name__ == "__main__": unittest.main()
