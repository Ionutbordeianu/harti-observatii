import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import nori as n
YY, XX = np.mgrid[:200, :300].astype(float)
def camp(T): m = T < 288; return np.where(m, T, np.nan), np.where(m, n.NOR, n.SENIN).astype(np.uint8), np.where(T < 253, 2, np.where(m, 1, 0))
def scena(dy=0., dx=0., rac=0., mare=1., samanta=3, dx2=None):
    """nori gaussieni pe cer senin de 300 K; deplasarea și creșterea se cunosc. dx2: altă deplasare în jumătatea dreaptă"""
    g = np.random.default_rng(samanta); T = np.full(YY.shape, 300.)
    for _ in range(45): a, b, s, h = g.uniform(15, 185), g.uniform(15, 285), g.uniform(3, 7), g.uniform(20, 60); T = np.minimum(T, 300 - (h + rac) * np.exp(-((YY - a - dy) ** 2 + (XX - b - (dx2 if dx2 is not None and b > 150 else dx)) ** 2) / (2 * (s * mare) ** 2)))
    return camp(T)
def nor(S, a, b, r=4, T=265.): S = [x.copy() for x in S]; w = (YY - a) ** 2 + (XX - b) ** 2 <= r * r; S[0][w], S[1][w], S[2][w] = T, n.NOR, 1; return S
def gol(S, w, stare): S = [x.copy() for x in S]; S[0][w], S[1][w], S[2][w] = np.nan, stare, 0; return S
def liber(*S):
    """un loc cu cer senin pe 17 pixeli în toate scenele"""
    return next((a, b) for a in range(25, 175, 5) for b in range(25, 275, 5) if all((s[1][a - 17:a + 18, b - 17:b + 18] == n.SENIN).all() for s in S))
def la(R, a, b, d=3): k = [r for r in R if abs(r["y"] - a) <= d and abs(r["x"] - b) <= d]; assert len(k) == 1, k; return k[0]
def cont(A, B): return [r for r in n.perechi(*A, *B)[0] if r["stare"] == "continuare"]
RAR = scena(samanta=11)
class T(unittest.TestCase):
    def test_numai_mutat_nu_creste(s):
        """controlul obligatoriu: 5,4 și −3,7 pixeli în 10 minute, fără nicio creștere și fără niciun nor nou"""
        R = n.perechi(*scena(), *scena(5.4, -3.7))[0]; C = [r for r in R if r["stare"] == "continuare"]; s.assertGreater(len(C), 10); d = np.array([r["dT"] for r in C]); s.assertLess(abs(np.median(d)), .5); s.assertLess(np.percentile(abs(d), 90), 2.); s.assertLess(abs(np.median([r["darie"] / r["aria"] for r in C])), .05); s.assertEqual(sum(r["nou"] for r in R), 0); s.assertAlmostEqual(np.median([r["dy"] for r in C]), 5.4, delta=.4); s.assertAlmostEqual(np.median([r["dx"] for r in C]), -3.7, delta=.4)
    def test_metoda_pe_loc_greseste(s): A, B = scena(), scena(5.4, -3.7); a, b = (np.where(np.isfinite(x[0]), x[0], 300.) for x in (A, B)); w = np.isfinite(B[0]); s.assertLess(np.percentile((b - a)[w], 25), -8)
    def test_cresterea_se_vede_si_in_miscare(s): s.assertAlmostEqual(np.median([r["dT"] for r in cont(scena(), scena(5.4, -3.7, rac=8))]), -8, delta=1.8)
    def test_deplasari_diferite(s):
        """jumătatea stângă merge spre est, cea dreaptă spre vest; departe de linia dintre ele nimic nu crește"""
        C = [r for r in cont(scena(), scena(0, 5, dx2=-5)) if abs(r["x"] - 150) > 55]; s.assertGreater(len(C), 5); s.assertLess(np.median([abs(r["dT"]) for r in C]), .7); s.assertAlmostEqual(np.median([r["dx"] for r in C if r["x"] < 90]), 5, delta=.8); s.assertAlmostEqual(np.median([r["dx"] for r in C if r["x"] > 210]), -5, delta=.8)
    # B47-15: starea de dinainte
    def test_prima_imagine_lipsa(s):
        for st in (n.LIPSA, n.INVALID):
            A = gol(scena(), np.ones(YY.shape, bool), st); R, ac = n.perechi(*A, *scena()); s.assertEqual(ac, 0); s.assertTrue(R and all(r["nemasurat"] and not r["nou"] and "dT" not in r for r in R))
    def test_cazul_auditului(s):
        """prima imagine nemăsurată, apoi un nor de 260 K: nici nou, nici răcit cu 40 K"""
        A = camp(np.full(YY.shape, 300.)); B = nor(A, 100, 150, 6, 260.); R, _ = n.perechi(*gol(A, np.ones(YY.shape, bool), n.LIPSA), *B); s.assertEqual([(r["nemasurat"], r["nou"], "dT" in r) for r in R], [(True, False, False)])
    def test_senin_masurat_da_nor_nou_si_fara_deplasare(s): A = camp(np.full(YY.shape, 300.)); R, ac = n.perechi(*A, *nor(A, 100, 150, 6, 260.)); s.assertEqual(ac, 0); s.assertEqual([(r["stare"], r["nou"], "dT" in r) for r in R], [("nou", True, False)])
    def test_lipsa_partiala(s):
        a, b = liber(RAR); B = nor(RAR, a, b); s.assertTrue(la(n.perechi(*RAR, *B)[0], a, b)["nou"])
        for st in (n.LIPSA, n.INVALID): r = la(n.perechi(*gol(RAR, abs(YY - a) + abs(XX - b - 3) <= 2, st), *B)[0], a, b); s.assertTrue(r["nemasurat"] and not r["nou"]); s.assertIn("lipsă" if st == n.LIPSA else "invalid", r["motiv"])
    def test_lipsa_de_langa_parinte(s):
        """un gol care taie părintele îi taie aria: creșterea nu se măsoară"""
        a, b = liber(RAR); A, B = nor(RAR, a, b, 5), nor(RAR, a, b, 5); s.assertEqual(la(n.perechi(*A, *B)[0], a, b)["stare"], "continuare"); r = la(n.perechi(*gol(A, (abs(YY - a) <= 9) & (XX > b + 5) & (XX < b + 9), n.LIPSA), *B)[0], a, b); s.assertTrue(r["nemasurat"] and "dT" not in r)
    def test_gol_acum(s): a, b = liber(RAR); A = nor(RAR, a, b, 5); B = gol(A, (abs(YY - a) <= 9) & (XX > b + 2) & (XX < b + 9), n.INVALID); s.assertTrue(all(r["nemasurat"] for r in n.perechi(*A, *B)[0] if abs(r["y"] - a) < 4 and abs(r["x"] - b) < 5))
    def test_marginea(s): A, B = scena(), scena(8, 0); R, _ = n.perechi(*A, *B); s.assertTrue(all(r["nemasurat"] for r in R if r["y"] < 8)); s.assertFalse(any(r["nou"] for r in R if r["y"] < 20))
    # B47-16: identitatea
    def test_divizare(s):
        a, b = liber(RAR); A = nor(nor(nor(RAR, a, b - 5), a, b + 5), a, b, 3); B = nor(nor(RAR, a, b - 7), a, b + 7); R, _ = n.perechi(*A, *B); p, q = la(R, a, b - 7), la(R, a, b + 7); s.assertEqual((p["stare"], q["stare"]), ("divizare",) * 2); s.assertEqual(p["parinti"], q["parinti"]); s.assertEqual(p["urmasi"], sorted([p["k"], q["k"]])); s.assertFalse(p["nou"] or q["nou"] or "darie" in p)
    def test_contopire(s):
        a, b = liber(RAR); A = nor(nor(RAR, a, b - 7), a, b + 7); B = nor(nor(nor(RAR, a, b - 5), a, b + 5), a, b, 3); r = la(n.perechi(*A, *B)[0], a, b); s.assertEqual(r["stare"], "contopire"); s.assertEqual(len(r["parinti"]), 2); s.assertFalse(r["nou"] or "darie" in r)
    def test_nastere_langa_un_nor(s):
        """un nor nou la 3 pixeli de unul vechi: vecinul nu îi este părinte și nu împrumută nimic"""
        a, b = liber(RAR); A = nor(RAR, a, b - 5); B = nor(A, a, b + 5, 3); R, _ = n.perechi(*A, *B); s.assertTrue(la(R, a, b + 5, 2)["nou"]); v = la(R, a, b - 5, 2); s.assertEqual((v["stare"], v["darie"], v["dT"]), ("continuare", 0, 0.))
    def test_disparut_si_nou_nu_se_leaga(s): a, b = liber(RAR); R, _ = n.perechi(*nor(RAR, a, b - 7), *nor(RAR, a, b + 7)); s.assertTrue(la(R, a, b + 7)["nou"])
    def test_stari(s):
        m = np.array([0, 1, 2, 3, 3, 4, 9, 1, 3, 8]); t = np.array([0, 1, 14, 7, 7, 15, 19, 7, 1, 3]); T_ = np.array([np.nan, np.nan, np.nan, 260, np.nan, 280, np.nan, 260, 260, np.nan]); I = n.INVALID; s.assertEqual(n.stari(m, t, T_).tolist(), [I, n.SENIN, n.ALTNOR, n.NOR, n.ALTNOR, I, I, I, I, n.SENIN]); s.assertTrue((n.stari(m, t, T_, False) == n.LIPSA).all())
if __name__ == "__main__": unittest.main()
