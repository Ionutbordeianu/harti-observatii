"""Testele regulilor din PROTOCOL.md. Datele artificiale verifică numai mecanica."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import reguli as r
Z = lambda h, d=10: dt.datetime(2027, 1, d, h, tzinfo=dt.timezone.utc)


class Reguli(unittest.TestCase):
    def test_ora_emiterii(s):
        A = {(Z(0), h): Z(4) + dt.timedelta(minutes=3 * h) for h in range(1, 25)}; A.update({(Z(6), h): Z(10) + dt.timedelta(minutes=3 * h) for h in range(1, 25)}); t = Z(9); s.assertEqual(r.alege(t, 4, A), (Z(0), 13)); t = Z(12); s.assertEqual(r.alege(t, 4, A), (Z(6), 10)); A[Z(6), 10] = None; s.assertEqual(r.alege(t, 4, A), (Z(0), 16)); A[Z(0), 16] = Z(12) + dt.timedelta(minutes=1); s.assertIsNone(r.alege(t, 4, A))
    def test_cazuri_comune(s):
        k, c = r.comune(np.array([1, 0, np.nan, 2, 3.]), A=np.array([1, 1, 1, np.nan, 1]), C=np.array([1, -.5, 1, 1, 1])); s.assertEqual(k.tolist(), [True, False, False, False, True]); s.assertEqual((c["comune"], c["nevalid_C"], c["nevalid_A"], c["nevalid_adevar"]), (2, 1, 1, 1))
    def test_episoade(s): z = [dt.date(2027, 1, d) for d in (1, 2, 3, 4, 6, 7)]; s.assertEqual(r.episoade(z, [1, 1, 0, 1, 1, 1]).tolist(), [0, 0, 1, 2, 3, 3])
    def date(s, dh=6, df=-2, n=36):
        g = np.random.default_rng(1); T = {}
        for d in r.DOMENII:
            for L in r.TERMENE: o = g.integers(40, 60, n); h = (o * .5).round(); a = np.stack([h, o - h, np.full(n, 20), np.full(n, 500)], 1); c = np.stack([h + dh, o - h - dh, np.full(n, 20 + df), np.full(n, 500 - df)], 1); T[d, L] = (a, c)
        return T, [dt.date(2027, 1, 1) + dt.timedelta(days=k) for k in range(n)], np.arange(n) // 3
    def test_verdict(s):
        T, z, b = s.date(); s.assertEqual(r.verdict(T, z, b, T), (True, [])); s.assertFalse(r.verdict(T, z[:29], b, T)[0]); s.assertFalse(r.verdict(T, z, b)[0]); X = dict(T); del X["galati", 6]; s.assertFalse(r.verdict(X, z, b, T)[0])
        for k in ({"dh": 0, "df": 0}, {"df": 1}, {"dh": -1}): x = s.date(**k)[0]; s.assertFalse(r.verdict(x, z, b, x)[0], k)      # identic nu înseamnă mai bun
    def test_alte_cazuri(s): T, z, b = s.date(); T["romania", 4][1][0, 3] += 1; s.assertIn("alte cazuri", r.verdict(T, z, b, T)[1][0])


if __name__ == "__main__": unittest.main()
