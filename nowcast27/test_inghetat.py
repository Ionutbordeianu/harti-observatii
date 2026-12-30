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
    def test_intrari(s): import ablatie_nwp as an; a = {"intrari": {"u": ["1"], "v": ["2"]}, "radar": {"necitite": []}}; b = {"intrari": {"u": ["1"], "v": ["3"]}, "radar": {"necitite": ["x"]}}; s.assertEqual(an.aceleasi_intrari(a, b), (2, 1, 1)); s.assertIsNone(an.aceleasi_intrari({}, a))
if __name__ == "__main__": unittest.main()
