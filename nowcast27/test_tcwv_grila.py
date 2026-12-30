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
    def test_geolocalizare(s):
        """relief artificial; vaporii scad cu înălțimea; o deplasare de 6 km spre nord trebuie găsită"""
        from scipy.ndimage import gaussian_filter
        H = gaussian_filter(np.random.default_rng(1).normal(size=t.D.shape), 2) * 3000; T = 25 - H / 200; u = t.D < 390; s.assertEqual(t.geolocalizare(T, u, H)[1], (0., 0.)); s.assertEqual(t.geolocalizare(np.roll(T, 2, 0), u, H)[1], (6., 0.))
if __name__ == "__main__": unittest.main()
