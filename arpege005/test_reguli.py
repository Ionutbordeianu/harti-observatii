"""Testele regulilor din PROTOCOL.md. Datele artificiale verifică numai mecanica."""
import datetime as dt, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import reguli as r, test_dovada
Z = lambda h, d=10: dt.datetime(2027, 1, d, h, tzinfo=dt.timezone.utc)


class Reguli(unittest.TestCase):
    def test_ora_emiterii(s):
        A = {(Z(0), h): Z(4) + dt.timedelta(minutes=3 * h) for h in range(1, 25)}; A.update({(Z(6), h): Z(10) + dt.timedelta(minutes=3 * h) for h in range(1, 25)}); t = Z(9); s.assertEqual(r.alege(t, 4, A), (Z(0), 13)); t = Z(12); s.assertEqual(r.alege(t, 4, A), (Z(6), 10)); A[Z(6), 10] = None; s.assertEqual(r.alege(t, 4, A), (Z(0), 16)); A[Z(0), 16] = Z(12) + dt.timedelta(minutes=1); s.assertIsNone(r.alege(t, 4, A))
    def test_cazuri_comune(s):
        k, c = r.comune(np.array([1, 0, np.nan, 2, 3.]), A=np.array([1, 1, 1, np.nan, 1]), C=np.array([1, -.5, 1, 1, 1])); s.assertEqual(k.tolist(), [True, False, False, False, True]); s.assertEqual((c["comune"], c["nevalid_C"], c["nevalid_A"], c["nevalid_adevar"]), (2, 1, 1, 1))
    ZI = [dt.date(2027, 1, 15) + dt.timedelta(days=k) for k in range(60)]; C0 = {k: -.01 for k in r.CELELALTE}
    def date(s, **k): x = test_dovada.bun(zile=s.ZI, **k); return {q: x for q in r.CERUTE}
    def test_admis(s): s.assertEqual(r.verdict(s.date(), s.ZI, s.C0), ("ADMIS", []))
    def test_un_episod(s):
        """B46-6: 30 de zile ploioase la rând, la ambele praguri, în toate domeniile"""
        n = 30; A, C = np.tile([1, 1, 1, 1], (n, 1)), np.tile([2, 0, 0, 2], (n, 1))
        for f in (1, 100): x = r.dovada.Set(s.ZI[:n], A * f, C * f, A.sum(1) * f, C * f, A * f, np.zeros(n)); v, m = r.verdict({q: x for q in r.CERUTE}, s.ZI[:n], s.C0); s.assertEqual(v, "NECONCLUDENT"); s.assertEqual(sum("1 episoade cu ploaie" in y for y in m), len(r.CERUTE))
    def test_fiecare_parte(s):
        for q in r.CERUTE:
            x = s.date(); del x[q]; s.assertEqual(r.verdict(x, s.ZI, s.C0)[0], "NECONCLUDENT"); x = s.date(); x[q] = s.date(df=1)[q]; s.assertEqual(r.verdict(x, s.ZI, s.C0)[0], "RESPINS"); y = test_dovada.bun(zile=s.ZI); y.B[0, 3] += 1; x = s.date(); x[q] = y; v, m = r.verdict(x, s.ZI, s.C0); s.assertEqual(v, "NECONCLUDENT", "alte cazuri, și la 2,5 mm"); s.assertIn("alte cazuri", m[0])
        for k in ({"dp": 0, "df": 0}, {"dp": -.1}): s.assertEqual(r.verdict(s.date(**k), s.ZI, s.C0)[0], "RESPINS", k)      # identic nu înseamnă mai bun
        s.assertEqual(r.verdict(s.date(), s.ZI, None)[0], "NECONCLUDENT"); s.assertEqual(r.verdict(s.date(), s.ZI, {**s.C0, r.CELELALTE[0]: .1})[0], "RESPINS")
    def test_serviciul_complet(s):
        """sursa nouă cade exact când plouă: pe cazurile comune pare la fel de bună, dar cazurile rămân numărate"""
        n = np.nan; z = s.ZI[:2]; x = r.fa_set(z, [0, 0, 0, 0, 1, 1], [3, 2, 0, 0, 0, n], [1, 0, 0, 1, 0, 0], [0] * 6, [n, -1, 0, 0, 0, 0]); s.assertEqual(x.A.tolist(), [[0, 0, 1, 1], [0, 0, 0, 1]]); s.assertEqual(x.B.tolist(), [[0, 0, 0, 2], [0, 0, 0, 1]]); s.assertEqual((x.nominale.tolist(), x.din_rezerva.tolist()), ([4, 1], [2, 0])); s.assertEqual(x.serviciu.tolist(), [[1, 1, 0, 2], [0, 0, 0, 1]]); s.assertEqual(x.referinta.tolist(), [[1, 1, 1, 1], [0, 0, 0, 1]])


if __name__ == "__main__": unittest.main()
