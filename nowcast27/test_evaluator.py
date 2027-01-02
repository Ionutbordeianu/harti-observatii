"""Testele evaluatorului. Câmpurile sunt artificiale și verifică numai numărătoarea, nu priceperea."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import evaluator as e
D = np.ones((60, 60), bool); Z = lambda: np.zeros((60, 60))


class Evaluator(unittest.TestCase):
    def test_uscat_cu_alarme_false(s):
        """cazul din mandat: 400 de pixeli prognozați greșit peste un câmp uscat intră cu 400 de alarme false și FSS 0"""
        F = Z(); F[:20, :20] = 2; E = e.Evaluare("pers"); s.assertEqual(E.adauga("a", "z1", 120, Z(), {"nou": F, "pers": Z()}, D), e.OK); s.assertEqual(E.total(120, "toate", "nou", .5).tolist(), [0, 0, 400, 3200]); s.assertEqual(E.total(120, "toate", "pers", .5).tolist(), [0, 0, 0, 3600]); s.assertEqual(E.fss_total(120, "toate", "nou", .5, 5), 0); s.assertTrue(np.isnan(E.fss_total(120, "toate", "pers", .5, 5)))
    def test_celula_mica(s): O = Z(); O[30, 30] = 10; E = e.Evaluare("x"); E.adauga("a", "z", 60, O, {"x": Z()}, D); s.assertEqual(E.total(60, "toate", "x", 5.).tolist(), [0, 1, 0, 3599])
    def test_lipsa_nu_e_zero(s):
        O = Z(); O[:, :10] = np.nan; F = Z() + 1; F[:, 59:] = np.nan; E = e.Evaluare("y"); A = lambda *a: E.adauga(*a, D); s.assertEqual(A("a", "z", 60, O, {"x": F, "y": Z()}), e.OK); s.assertEqual([E.total(60, "toate", v, .5).sum() for v in "xy"], [60 * 49] * 2, "masca este comună"); s.assertEqual(A("b", "z", 60, None, {"x": F, "y": Z()}), e.FARA_ADEVAR); s.assertEqual(A("c", "z", 60, Z(), {"x": None, "y": Z()}), e.FARA_PROGNOZA); G = F.copy(); G[:, 50:] = np.nan; s.assertEqual(A("d", "z", 60, Z(), {"x": G, "y": Z()}), e.PARTIAL); O[:, :40] = np.nan; s.assertEqual(A("e", "z", 60, O, {"x": Z(), "y": Z()}), e.FARA_ADEVAR)
        s.assertEqual(E.total(60, "toate", "y", .5).sum(), 60 * 49, "abținerea nu este corect uscat"); x = E.fa_set(60, "toate", "x", .5, ["z", "z2"]); s.assertEqual(x.nominale.tolist(), [60 * 50 + 2 * 3600, 0]); s.assertEqual(x.serviciu.sum(), 60 * 50 + 2 * 3600); s.assertEqual(x.din_rezerva.tolist(), [60 + 3600 + 600, 0]); s.assertEqual(x.serviciu[0, 2], 60 * 49 + 3000)
    def test_lipsa_selectiva(s):
        """B47-1, contraexemplul auditului: 2 × 2, referința zero, candidatul lipsă în trei celule, inclusiv ploaia. Ratarea nu mai dispare"""
        n = np.nan; d = np.ones((2, 2), bool); E = e.Evaluare("ref", praguri=(.5,), scari=(1,)); st = E.adauga("a", "z", 60, np.array([[5., 0], [0, 0]]), {"ref": np.zeros((2, 2)), "nou": np.array([[n, n], [n, 0]])}, d); s.assertEqual(st, e.PARTIAL); s.assertNotIn((60, "toate", "nou", .5), E.T); x = E.fa_set(60, "toate", "nou", .5, ["z"]); s.assertEqual((x.referinta.tolist(), x.serviciu.tolist(), x.nominale.tolist(), x.din_rezerva.tolist()), ([[0, 1, 0, 3]],) * 2 + ([4], [3]))
        # lipsește 1 % din câmp, dar tocmai ploaia: tot insuficient
        O = Z(); O[:6, :6] = 5; F = Z(); F[:6, :6] = n; E = e.Evaluare("ref"); s.assertEqual(E.adauga("a", "z", 60, O, {"ref": Z(), "nou": F}, D), e.PARTIAL); s.assertEqual(E.acop[0]["acoperire"], {"ref": 1.0, "nou": 0.0})
    def test_verdictul_pe_zile(s):
        """un candidat care tace când plouă nu poate fi ADMIS, oricât de bun ar părea în rest"""
        zile = [dt.date(2027, 5, 1) + dt.timedelta(days=k) for k in range(40)]; g = np.random.default_rng(4); c = e.dovada.Cerinte(zile=30, episoade_umede=8); cr = {"POD": .1, "FA": 0, "CSI": ">0"}; E = {k: e.Evaluare("ref", praguri=(.5,), scari=(5,)) for k in ("bun", "tace")}
        for k, z in enumerate(zile):
            O = Z()
            if k % 5 < 3: O[(g.random((60, 60)) < .1)] = 2
            r = O * (g.random((60, 60)) < .3); b = np.maximum(r, O * (g.random((60, 60)) < .5)); E["bun"].adauga(z, z, 120, O, {"ref": r, "nou": b}, D); E["tace"].adauga(z, z, 120, O, {"ref": r, "nou": np.where(O > 0, np.nan, 0)}, D)
        J = {k: e.dovada.judeca(E[k].fa_set(120, "toate", "nou", .5, zile), zile, c, cr)[0] for k in E}; s.assertEqual(J, {"bun": "ADMIS", "tace": "NECONCLUDENT"}); d, lo, hi, m = E["bun"].interval("FSS", 120, "toate", "nou", .5, zile, c, 5); s.assertTrue(0 < lo < d < hi); s.assertEqual(m, 16)
    def test_sistemul_combinat(s):
        """reauditul 8223879833: extrapolarea lipsește în jumătate de câmp; alarma candidatului de acolo se numără, iar ploaia fără nicio emisie este ratată"""
        n = np.nan; O = Z(); O[0, 0] = O[59, 0] = O[59, 1] = 5; r = Z(); r[30:] = n; F = np.full((60, 60), n); F[59, 0] = 5; F[40, 40] = 5; E = e.Evaluare("ref", praguri=(2.,)); E.adauga("a", "z", 60, O, {"ref": r, "nou": F}, D)
        x = lambda v: E.C[60, "toate", v, 2.]["z"].tolist(); s.assertEqual(x("ref"), [0, 3, 0, 3597, 2, 1798]); s.assertEqual(x("nou"), [1, 2, 1, 3596, 1, 1797]); s.assertEqual(E.S[60, "toate", "nou", 2.]["z"].tolist(), [0, 1, 0, 1799], "vechea socoteală nu vedea alarma")
        E = e.Evaluare("ref", praguri=(2.,)); E.adauga("a", "z", 60, O, {"ref": None, "nou": None}, D); s.assertEqual(E.C[60, "toate", "nou", 2.]["z"].tolist(), [0, 3, 0, 3597, 3, 3597], "nicio prognoză: toată ploaia este ratată"); O[5] = n; E = e.Evaluare("ref", praguri=(2.,)); E.adauga("a", "z", 60, O, {"ref": r, "nou": r}, D); s.assertEqual(E.C[60, "toate", "nou", 2.]["z"][:4].sum(), 3540)
    def test_adevarul_pierdut_se_numara(s):
        O = Z(); O[:] = np.nan; O[:10] = 5; E = e.Evaluare("ref", praguri=(2.,)); s.assertEqual(E.adauga("a", "z", 60, O, {"ref": Z()}, D), e.FARA_ADEVAR); s.assertEqual({k[1]: int(v["z"]) for k, v in E.X.items()}, {"cazuri": 1, "pixeli măsurați pierduți": 600, "observat ≥ 2 pierdut": 600}); s.assertEqual(E.C, {})
    def test_poarta_locala(s):
        """câștigul din țară nu compensează o alarmă în plus la Galați, la niciun prag"""
        import banc_0_3 as b; T = {"lag": [[10, 90, 50, 900]] * 3, "v": [[40, 60, 20, 930]] * 3}; f = lambda *x: [np.array(q, float) for q in x]; T = {k: f(*v) for k, v in T.items()}; bun = {"lag": f(*[[5, 5, 5, 85]] * 3), "v": f(*[[6, 4, 5, 85]] * 3)}; rau = {"lag": bun["lag"], "v": f([6, 4, 5, 85], [6, 4, 5, 85], [6, 4, 6, 84])}
        s.assertEqual([b.alege(T, ["v"]), b.alege(T, ["v"], [bun]), b.alege(T, ["v"], [bun, rau])], ["v", "v", "lag"])
    def test_strat_pe_pixel(s): O = Z(); O[5, 5] = O[50, 50] = 3; m = np.zeros_like(D); m[:20] = True; E = e.Evaluare("x"); E.adauga("a", "z", 120, O, {"x": O}, D, pixeli={"fără ecou": m}); s.assertEqual(E.total(120, "fără ecou", "x", 2.).tolist(), [1, 0, 0, 1199]); s.assertEqual(E.total(120, "toate", "x", 2.)[0], 2)
    def test_fss(s):
        O, F = Z(), Z(); O[20:30, 20:30] = 1; F[20:30, 22:32] = 1; x = [1 - a / b for a, b in (e.fss(F, O, D, .5, n) for n in (1, 5, 11, 21))]; s.assertAlmostEqual(x[0], .8); s.assertEqual(x, sorted(x)); s.assertEqual(e.fss(O, O, D, .5, 5)[0], 0)
    def test_brier(s):
        p = np.full((60, 60), .3); O = Z(); O[:18] = 1; b, n, R = e.brier(p, O, D, .5); s.assertAlmostEqual(b / n, .3 * .49 + .7 * .09); s.assertAlmostEqual(R[3, 1] / R[3, 0], .3); s.assertAlmostEqual(R[3, 2] / R[3, 0], .3)
        with s.assertRaises(ValueError): e.brier(p * 100, O, D, .5)
    def ob(s, F, O, **k): x = e.obiecte(F, O, D, 2., **k); return tuple(x[n] for n in e.Evaluare.OB)
    def test_obiecte(s): O, F = Z(), Z(); O[5:8, 5:8] = 5; O[40:43, 40:43] = 5; F[5:8, 9:12] = 5; F[20:22, 50:52] = 5; s.assertEqual(s.ob(F, O), (0, 2, 2, 0, 0)); s.assertEqual(s.ob(F, O, dist=2), (1, 1, 1, 0, 0)); s.assertEqual(s.ob(F, O, dist=2, dmax=3), (0, 2, 2, 0, 0))
    def test_obiect_prea_mic(s):
        """B47-2: cu min_pix 4, un singur pixel prognozat nu lovește un obiect de 2 × 2"""
        O, F = Z(), Z(); O[5:7, 5:7] = 5; F[5, 5] = 5; s.assertEqual(s.ob(F, O, min_pix=4), (0, 1, 0, 0, 0)); s.assertEqual(s.ob(O, F, min_pix=4), (0, 0, 1, 0, 0)); s.assertEqual(s.ob(F, O), (1, 0, 0, 0, 0), "raportul ariilor 0,25 este chiar limita"); O[5:8, 5:8] = 5; s.assertEqual(s.ob(F, O), (0, 1, 1, 0, 0), "un pixel pentru nouă nu este potrivire")
    def test_divizare_unire(s):
        O, F = Z(), Z(); O[10:14, 10:22] = 5; F[10:14, 10:15] = 5; F[10:14, 17:22] = 5; s.assertEqual(s.ob(F, O), (1, 0, 1, 1, 0)); s.assertEqual(s.ob(O, F), (1, 1, 0, 0, 1)); s.assertEqual(s.ob(O, O), (1, 0, 0, 0, 0)); F[:] = 5; s.assertEqual(s.ob(F, O), (0, 1, 1, 0, 0), "o pată peste tot nu lovește celula")
    def test_acumulare_obiecte_brier(s):
        O, F = Z(), Z(); O[5:9, 5:9] = 5; F[5:9, 6:10] = 5; p = np.full((60, 60), .2); E = e.Evaluare("ref", praguri=(2.,), scari=(1,), ob={"min_pix": 4}); [E.adauga(z, z, 60, O, {"ref": Z(), "nou": F}, D, prob={"nou": {2.: p}}) for z in "abc"]; s.assertEqual(E.obiecte_total(60, "toate", "nou", 2.)["lovite"], 3); s.assertEqual(E.obiecte_total(60, "toate", "ref", 2.)["ratate"], 3); b, C = E.brier_total(60, "toate", "nou", 2.); s.assertAlmostEqual(b, (16 * .64 + 3584 * .04) / 3600); s.assertEqual(C[2].round(6).tolist(), [10800, 2160, 48])
    def test_cumul(s): c = [Z() + 6] * 13; m = list(range(0, 61, 5)); s.assertAlmostEqual(e.cumul(c, m, 0, 60, 5)[0, 0], 6); s.assertIsNone(e.cumul(c[:-1], m[:-1], 0, 60, 5))


if __name__ == "__main__": unittest.main()
