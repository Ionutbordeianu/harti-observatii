import datetime as dt, json, os, sys, tempfile, unittest
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]; import ci_antrenare as t, ci_arhiva as ca, ci_ecmwf as ce
E0 = lambda h, m=0: dt.datetime(2026, 7, 1, h, m, tzinfo=t.UTC)
def zi_model(publicat="2026-07-01T07:34:00+00:00", complet=True):
    la, lo = np.arange(50.25, 41.7, -.25), np.arange(18.25, 33.8, .25); N = {"la": la, "lo": lo}; r = "202607010000"; g = np.random.default_rng(1)
    for s in ce.TERMENE:
        for k in ce.CERUTE:
            p, n = k.rsplit("_", 1); P = {"sfc": 1000.}.get(n) or float(n); T = 288 * (P / 1000) ** .19; v = {"t": T, "q": .012 * (P / 1000) ** 3, "2t": 301., "2d": 293., "sp": 99000., "tp": s * 1., "gh": 0., "u": 10., "v": 0.}.get(p, 1.); N["%s_%d_%s" % (r, s, k)] = np.full((len(la), len(lo)), v, np.float32)
    N["manifest"] = np.array(json.dumps({r: {"complet": complet, "publicat": publicat}})); return N
class T(unittest.TestCase):
    def test_rularea(s): f = lambda e, **k: t.rulare(json.loads(str(zi_model(**k)["manifest"])), e); s.assertIsNone(f(E0(7, 30))); s.assertEqual(f(E0(8)), "202607010000"); s.assertIsNone(f(E0(8), publicat=None)); s.assertIsNone(f(E0(8), complet=False))
    def test_mediul(s):
        M = t.Model(zi_model()); X, u, v = M.predictori(E0(9), 60, np.array([45.43]), np.array([28.05])); s.assertAlmostEqual(X["ploaie"][0], np.log(4), 5); s.assertAlmostEqual(u[0], 10); s.assertTrue(set(t.NWP + t.N1) <= set(X)); s.assertAlmostEqual(X["dcin"][0], 0); s.assertGreater(X["rcape_ml"][0], 10); s.assertAlmostEqual(X["conv"][0], -1e5, delta=1); s.assertIsNone(M.predictori(E0(20), 60, np.array([45.]), np.array([28.])))
    def test_biliniar(s): la, lo = np.arange(50, 40, -.25), np.arange(18, 34, .25); C = la[:, None] * 2 + lo; np.testing.assert_allclose(t.biliniar(C, la, lo, np.array([45.43, 45.]), np.array([28.05, 28.])), [118.91, 118]); s.assertTrue(np.isnan(t.biliniar(C, la, lo, np.array([60.]), np.array([28.]))[0]))
    def test_invatarea_nu_vede_ziua(s): X = np.array([[1.], [3.], [1000.], [np.nan]]); a = t.pregateste(X, np.array([True, True, False, True])); s.assertEqual(a[:2, 0].tolist(), [-1, 1]); s.assertEqual(a[3].tolist(), [0, 1])
    def test_pliurile(s):
        z = np.repeat(np.arange(62), 2); n = np.zeros(124, int)
        for tr, te in t.pliuri(z, "bloc"): s.assertFalse((tr & te).any()); s.assertGreaterEqual(min(abs(a - b) for a in np.unique(z[tr]) for b in np.unique(z[te])), 2); n += te
        s.assertTrue((n == 1).all()); n[:] = 0
        for tr, te in t.pliuri(z, "cronologic"): s.assertLess(z[tr].max() + 1, z[te].min()); n += te
        s.assertEqual(sorted(set(z[n == 1])), list(range(31, 62)))
    def test_pragul(s): s.assertEqual(t.prag_csi(np.array([.9, .8, .7, .1]), np.array([1, 1, 0, 0])), .8); s.assertEqual(t.prag_csi(np.array([.9, .8, .7]), np.array([1, 0, 1]), np.array([1, 20, 1])), .9)
    def satelit(s, dos=None, zi="2026-07-01", n=2):
        F_ = ca.FORMA; o = np.ones((n, *F_)) * 25; z = o * 0; Z = {"n_pix": o, "n_nor": z, "n_sub_273": z, "n_sub_253": z, "m_pix": o, "m_calit_1": o, "m_stare_2": z, "m_stare_3": o, "g_k_index": z + np.nan, "g_lifted_index": z}
        if dos: Z["m_stare_3"] = z; np.savez(dos + "/sat_%s.npz" % zi, stari=np.array(json.dumps([{"e": "%s%02d00" % (zi.replace("-", ""), 8 + k)} for k in range(n)])), fulgere=np.zeros((0, *F_)), fulgere_ore=np.array("[]"), **Z)
        return Z
    def test_nor_fara_temperatura_este_necunoscut(s): Z = s.satelit(); x = t.harti_satelit(Z, ([], []), 1, E0(12)); i = 30, 50; s.assertTrue(np.isnan([x["sub0"][i], x["fulgere30"][i], x["k"][i]]).all()); s.assertAlmostEqual(x["acoperire"][i], 1); Z["m_stare_3"] = Z["n_nor"]; x = t.harti_satelit(Z, ([], []), 1, E0(12)); s.assertEqual((x["sub0"][i], x["crestere"][i]), (0, 0))
    def test_lipsa_sursei_nu_scoate_cazul(s):
        """B47-13: o zi fără model și una fără satelit rămân în tabel și în numărătoare"""
        with tempfile.TemporaryDirectory() as d:
            for zi, m, a in (("2026-07-01", 1, 1), ("2026-07-02", 0, 1), ("2026-07-03", 0, 0)):
                e = [zi.replace("-", "") + "0800", zi.replace("-", "") + "0900"]; C = np.zeros((2, 6, 3), np.uint8); Y = C.copy(); Y[0, :, 0] = 1; Y[1, :, 2] = 3; np.savez(d + "/cutii_%s.npz" % zi, clasa=C, adevar=Y, deplasare=np.ones(2), tare=np.zeros((2, 3), bool), emiteri=np.array(e), lat=np.array([45.4, 45.5, 46.]), lon=np.array([28., 28.2, 26.]), domenii=np.array(["400 km", *t.DOM]), **{"dom_%d" % i: np.ones(3, bool) for i in range(4)})
                m and np.savez(d + "/nwp_%s.npz" % zi, **zi_model()); a and s.satelit(d, zi)
            T, nr, zile = t.tabel(d, d); k = nr[60, "România"]; s.assertEqual((k["planificate"], k["cu naștere"], k["fără naștere"], k["nemăsurate"]), (18, 3, 12, 3)); s.assertEqual((k["fără model: nașteri"], k["fără model: negative"], k["fără satelit: nașteri"], k["fără satelit: negative"]), (2, 8, 1, 4)); l = T["L"] == 60; s.assertEqual(int(l.sum()), 15); s.assertEqual((int(T["model"][l].sum()), int(T["sat"][l].sum())), (5, 10)); s.assertTrue(np.isfinite(T["sub0_fix"][l]).sum() == 10 and np.isfinite(T["sub0"][l]).sum() == 5)
            f = {x: v for x, v in k.items() if x.startswith("satelit nefolosibil")}; s.assertEqual((sum(f.values()), sum(v for x, v in f.items() if x.endswith("nașteri"))), (int((~T["sat"][l]).sum()), int((T["y"][l] * ~T["sat"][l]).sum())))      # B47-17: numărătoarea = condiția de alegere
if __name__ == "__main__": unittest.main()
