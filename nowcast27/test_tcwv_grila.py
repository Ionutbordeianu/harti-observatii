import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import tcwv_grila as t
def fasie(pas, dublu=False, w=300.):
    y, x = np.mgrid[-w:w:pas, -w:w:pas]; la = t.LA0 + y / t.KY; lo = t.LO0 + x / (111.32 * np.cos(np.radians(la)))
    if dublu: la, lo = np.concatenate([la, la + .001]), np.concatenate([lo, lo])
    return la, lo
class T(unittest.TestCase):
    def g(s, la, lo, unc=3., steag=16384, tc=20.): f = lambda v: np.broadcast_to(np.asarray(v, float), la.shape).copy(); return t.grila(la, lo, f(tc), f(unc), np.broadcast_to(np.asarray(steag, np.uint32), la.shape))
    def test_suprapunerea_nu_creste_acoperirea(s):
        """cazul reauditului: pixeli suprapuși; acoperirea rămâne cel mult 100 %, aceeași ca fără suprapunere"""
        a = s.g(*fasie(1.))[0]; b = s.g(*fasie(1., True))[0]; m = t.D <= 100; s.assertEqual((a & m).sum(), m.sum()); s.assertEqual((b & m).sum(), m.sum()); m = t.D <= 400; s.assertTrue(.6 < (a & m).sum() / m.sum() < 1)
    def test_pixelul_grosier(s): v = s.g(*fasie(1.2))[0]; m = t.D <= 250; s.assertEqual((v & m).sum(), m.sum())
    def test_norul_nu_este_acoperire(s):
        la, lo = fasie(1.); y, x = t.km(la, lo); tc = np.where(x < 0, np.nan, 20.); v, c, u, *_ = s.g(la, lo, tc=tc); m = t.D <= 100; s.assertEqual((v & m).sum(), m.sum()); s.assertAlmostEqual((c & m).sum() / m.sum(), .5, delta=.03)
    def test_fara_convergenta_sau_incert(s): L = fasie(1.); m = t.D <= 100; s.assertEqual((s.g(*L, steag=0)[2] & m).sum(), 0); s.assertEqual((s.g(*L, unc=15.)[2] & m).sum(), 0); s.assertEqual((s.g(*L)[2] & m).sum(), m.sum()); s.assertEqual((s.g(*L, steag=16384 | 8)[0] & m).sum(), 0)
    def test_mediana_nu_media(s):
        """B47-9a: incertitudini 1, 8, 8 în aceeași celulă: media 5,67 trecea, mediana 8 nu trece"""
        la = np.full(3, t.LA0 + .001); lo = t.LO0 + np.array([.001, .002, .003]); x = (la, lo, np.full(3, 30.), np.array([1., 8, 8]), np.full(3, 16384, np.uint32)); s.assertEqual((t.grila(*x)[2].sum(), t.grila(*x, medie=True)[2].sum()), (0, 1)); s.assertEqual(np.nanmax(t.grila(*x)[4]), 8)
        x = (la[:2], lo[:2], np.full(2, 30.), np.ones(2), np.full(2, 16384, np.uint32)); s.assertEqual(t.grila(*x)[2].sum(), 0, "sub 3 pixeli")
        g = np.random.default_rng(1); k = g.integers(0, 50, 999); w = g.random(999); r = t.mediana_celula(k, w, 51); s.assertTrue(all(np.isclose(r[i], np.median(w[k == i])) for i in range(50))); s.assertTrue(np.isnan(r[50]))
    def test_ambele_sensuri(s):
        """B47-9b: [1, 8, 8] trece cu media și cade cu mediana; [4, 4, 20] invers; numărul minim se judecă separat"""
        la = np.full(3, t.LA0 + .001); lo = t.LO0 + np.array([.001, .002, .003]); g = lambda u, n=3, **k: int(t.grila(la[:n], lo[:n], np.full(n, 30.), np.array(u[:n], float), np.full(n, 16384, np.uint32), **k)[2].sum()); s.assertEqual([g([1, 8, 8], medie=True), g([1, 8, 8]), g([4, 4, 20], medie=True), g([4, 4, 20])], [1, 0, 0, 1]); s.assertEqual([g([1, 1, 1], 2), g([1, 1, 1], 2, minim=1)], [0, 1])
    def test_calitatea(s): L = fasie(1.); q = np.ones(L[0].shape, np.uint8); f = np.full(L[0].shape, 3.); s.assertEqual(t.grila(*L, f, f, np.full(L[0].shape, 16384, np.uint32), q)[2].sum(), 0)
    def test_momentul_publicarii(s):
        """B47-9a: observat 31.07 09:00, publicat 01.08 10:00: se ia din catalog, cu lună cu tot; ce nu se poate dovedi nu se folosește"""
        d = lambda *a: t.dt.datetime(*a, tzinfo=t.UTC); o, p = d(2026, 7, 31, 9, 0, 12), d(2026, 8, 1, 10, 0, 40); C = {"1121": [(o, o, p, "S3A_X", 1.)]}; ob = d(2026, 7, 31, 9); i = {"publicat": "01 10:00"}
        s.assertEqual(t.momente(i, C, "1121", ob), (o, p, "S3A_X", o)); s.assertIsNone(t.momente(i, {}, "1121", ob)); s.assertIsNone(t.momente({"publicat": "01 10:01"}, C, "1121", ob)); s.assertIsNone(t.momente(i, {"1121": C["1121"] * 2}, "1121", ob)); s.assertEqual(t.momente({"obs_iso": o.isoformat(), "publicat_iso": p.isoformat(), "id": "z"}, {}, "1121", ob)[1], p); s.assertIsNone(t.momente({"obs_iso": p.isoformat(), "publicat_iso": o.isoformat()}, {}, "1121", ob))
    def test_geolocalizare(s):
        """relief artificial; vaporii scad cu înălțimea; o deplasare de 6 km spre nord trebuie găsită"""
        from scipy.ndimage import gaussian_filter
        H = gaussian_filter(np.random.default_rng(1).normal(size=t.D.shape), 2) * 3000; T = 25 - H / 200; u = t.D < 390; s.assertEqual(t.geolocalizare(T, u, H)[1], (0., 0.)); s.assertEqual(t.geolocalizare(np.roll(T, 2, 0), u, H)[1], (6., 0.))
if __name__ == "__main__": unittest.main()
