"""Testele regulilor de dovadă. Tabelele sunt artificiale; verifică numai regulile."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dovada as d
CAL = [dt.date(2027, 5, 1) + dt.timedelta(days=k) for k in range(60)]; C = d.Cerinte(); CR = {"POD": .10, "FA": 0, "FAR": 0, "CSI": ">0", "ETS": ">0"}


def bun(dp=.2, df=-3, zile=CAL):
    """3 zile cu ploaie, 2 uscate, și tot așa"""
    g = np.random.default_rng(1); n = len(zile); u = np.arange(n) % 5 < 3; o = np.where(u, g.integers(60, 100, n), 0); h = np.round(.3 * o); k = np.round((.3 + dp) * o); f = np.full(n, 20); A = np.stack([h, o - h, f, 1000 - o - f], 1); B = np.stack([k, o - k, f + df, 1000 - o - f - df], 1); return d.Set(list(zile), A, B, A.sum(1), B.copy(), A.copy(), np.zeros(n))


class Dovada(unittest.TestCase):
    def J(s, x, cr=CR, cal=CAL): return d.judeca(x, cal, C, cr)[0]
    def test_admis(s): s.assertEqual(d.judeca(bun(), CAL, C, CR)[:2], (d.ADMIS, []))
    def test_o_singura_zi(s):
        """B45-6: o zi, tabele favorabile, toate confirmările „adevărate”"""
        A, B = np.array([[30, 70, 60, 900]]), np.array([[45, 55, 55, 905]]); x = d.Set(CAL[:1], A, B, A.sum(1), B, A, np.zeros(1)); s.assertEqual(s.J(x, cal=CAL[:1]), d.NECONCLUDENT); s.assertEqual(d.verdict({"a": x}, ["a"], CAL[:1], C, {"a": CR}, {3: 0.})[0], d.NECONCLUDENT)
    def test_un_singur_episod(s):
        """B46-6: 30 de zile ploioase la rând sunt un singur episod"""
        n = 30; A, B = np.tile([1, 1, 1, 1], (n, 1)), np.tile([2, 0, 0, 2], (n, 1)); v, m, _ = d.judeca(d.Set(CAL[:n], A, B, A.sum(1), B, A, np.zeros(n)), CAL[:n], C, CR); s.assertEqual(v, d.NECONCLUDENT); s.assertTrue(any("1 episoade cu ploaie" in x for x in m)); s.assertTrue(any("uscate" in x for x in m))
        A, B = A * 100, B * 100; s.assertEqual(s.J(d.Set(CAL[:n], A, B, A.sum(1), B, A, np.zeros(n)), cal=CAL[:n]), d.NECONCLUDENT)
    def test_lipsa_selectiva(s):
        """B47-1: varianta lipsește exact unde plouă; pe intersecție ratările dispar"""
        x = bun(dp=0, df=0); l = np.round(.6 * x.A[:, 1]); A = x.A.copy(); A[:, 1] -= l; B = A.copy(); y = d.Set(x.zile, A, B, x.nominale, x.A.copy(), x.A.copy(), l); v, m, _ = d.judeca(y, CAL, C, CR); s.assertEqual(v, d.NECONCLUDENT); s.assertTrue(any("cazurile cu ploaie" in q for q in m), m)
    def test_rezerva_ascunsa(s): x = bun(); x.din_rezerva = np.round(.2 * x.nominale); s.assertEqual(s.J(x), d.NECONCLUDENT)
    def test_serviciul_complet(s): x = bun(); x.serviciu = x.referinta.copy(); x.serviciu[:, 2] += 1; x.serviciu[:, 3] -= 1; s.assertEqual(s.J(x), d.RESPINS)
    def test_criterii(s):
        for k in ({"dp": .09}, {"df": 1}, {"dp": 0, "df": 0}, {"dp": -.05}): s.assertEqual(s.J(bun(**k)), d.RESPINS, k)
    def test_calendar(s):
        x = bun(zile=CAL[:40]); s.assertEqual(s.J(x), d.NECONCLUDENT); s.assertEqual(s.J(bun(), cal=CAL[5:]), d.NECONCLUDENT); x = bun(); x.zile[3] = x.zile[2]; s.assertEqual(s.J(x), d.NECONCLUDENT); x = bun(); x.zile = x.zile[::-1]; s.assertEqual(s.J(x), d.NECONCLUDENT)
    def test_alte_cazuri(s):
        for c in ("B", "serviciu"): x = bun(); getattr(x, c)[4, 3] += 1; x.nominale = x.nominale + 1; s.assertEqual(s.J(x), d.NECONCLUDENT, c)
    def test_numere_nevalide(s):
        for r in (-1, .5, np.nan): x = bun(); x.B = x.B.astype(float); x.B[0, 0] = r; s.assertEqual(s.J(x), d.NECONCLUDENT)
    def test_sfarsitul_perioadei(s):
        """perioada se încheie după observații; 30 de zile ploioase la rând nu ajung, iar peste limită rămâne fără răspuns"""
        x = bun(); O = np.c_[x.A[:, 0] + x.A[:, 1], x.A[:, 2] + x.A[:, 3]]; z = d.sfarsit(CAL, {"a": (O, C)}, C); n = CAL.index(z) + 1; s.assertGreaterEqual(d.numara(CAL[:n], x.A[:n], C)[0], 10); s.assertLess(d.numara(CAL[:n - 1], x.A[:n - 1], C)[0], 10); P = np.tile([80, 920], (60, 1)); s.assertIsNone(d.sfarsit(CAL, {"a": (O, C), "b": (P, C)}, C))
    def test_ziua_umeda(s): s.assertEqual(d.zi_umeda([[5, 4, 0, 991], [5, 5, 0, 990], [0, 0, 9, 991]], C).tolist(), [False, True, False])
    def test_verdict(s):
        S = {(z, L): bun() for z in ("galati", "romania") for L in (4, 5, 6)}; K = {k: CR for k in S}; f = lambda x, n: d.verdict(x, list(K), CAL, C, K, n)[0]; s.assertEqual(f(S, {3: 0., 8: 0.}), d.ADMIS); s.assertEqual(f(S, None), d.NECONCLUDENT); s.assertEqual(f(S, {3: .2}), d.RESPINS); x = dict(S); del x["galati", 5]; s.assertEqual(f(x, {3: 0.}), d.NECONCLUDENT); x = dict(S); x["galati", 5] = bun(df=2); s.assertEqual(f(x, {3: 0.}), d.RESPINS); x["romania", 4] = bun(zile=CAL[:20]); s.assertEqual(f(x, {3: 0.}), d.RESPINS)


if __name__ == "__main__": unittest.main()
