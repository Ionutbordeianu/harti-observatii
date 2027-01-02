import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import initiere as c
N = 200
class T(unittest.TestCase):
    def film(s, celule, gauri=(), n=20):
        """celule = {cadru: [(rând, coloană, latură, dBZ)]}; gauri = cadre fără măsurători în jurul lui (100, 100)"""
        F = []
        for k in range(n):
            z = np.full((N, N), np.nan); v = np.ones((N, N), bool)
            for y, x, l, d in celule.get(k, []): z[y:y + l, x:x + l] = d
            if k in gauri: v[80:120, 80:120] = False; z[80:120, 80:120] = np.nan
            F.append((z, v))
        return lambda k: F[k] if 0 <= k < n else None
    def toate(s, f): return [(k,) + e for k in range(6, 17) for e in c.nasteri(f, k)]
    def test_celula_noua_o_singura_data(s): o = s.toate(s.film({k: [(100, 100, 5, 42)] for k in range(10, 20)})); s.assertEqual([(x[0], x[3], x[4]) for x in o], [(10, 25, True)])
    def test_celula_care_se_deplaseaza_nu_este_noua(s): s.assertEqual(s.toate(s.film({k: [(100, 20 + 6 * k, 5, 45)] for k in range(20)})), [])                      # 72 km/h
    def test_ecou_de_un_cadru(s): s.assertEqual(s.toate(s.film({10: [(100, 100, 6, 50)]})), [])
    def test_prea_mica(s): s.assertEqual(s.toate(s.film({k: [(100, 100, 3, 50)] for k in range(10, 20)})), [])
    def test_langa_alta_celula(s): s.assertEqual([x for x in s.toate(s.film({k: [(100, 60, 5, 45)] + ([(100, 75, 5, 45)] if k >= 10 else []) for k in range(20)}))], [])
    def test_reaparitie(s): s.assertEqual(s.toate(s.film({k: [(100, 100, 5, 45)] for k in list(range(0, 8)) + list(range(10, 20))})), [])
    def test_lipsa_nu_este_uscat(s): o = s.toate(s.film({k: [(100, 100, 5, 45)] for k in range(20)}, gauri=range(0, 10))); s.assertEqual([(x[0], x[4]) for x in o], [(10, False)])
    def test_clase(s):
        r = np.zeros((N, N)); z = np.full((N, N), np.nan); s.assertEqual(c.clasa(r, z, 60, 100, 100), "noua"); r[100, 125] = .2; s.assertEqual(c.clasa(r, z, 60, 100, 100), "intensificare"); s.assertEqual(c.clasa(r, z, 30, 100, 100), "noua"); z[100, 125] = 40; s.assertEqual(c.clasa(r, z, 60, 100, 100), "adusa")
        r[:] = np.nan; s.assertEqual(c.clasa(r, z, 60, 100, 100), "necunoscut"); s.assertEqual(c.clasa(np.zeros((N, N)), z, 120, 5, 100), "necunoscut"); s.assertEqual(c.clasa(np.zeros((N, N)), z, 60, float("nan"), 5), "necunoscut")
    def lung(s, gaura=None, cadre=range(0, 10), dupa=()):
        """cazul auditului 8223879833: grilă de 100 × 100, celulă de 2 × 25 pixeli, 40 dBZ, persistentă; gaura în qvalid"""
        F = []
        for k in range(20):
            z = np.full((100, 100), np.nan); v = np.ones((100, 100), bool)
            if k >= 10: z[49:51, 40:65] = 40
            if gaura and (k in cadre or k in dupa): v[gaura] = False; z[~v] = np.nan if k < 10 else z[~v]
            F.append((z, v))
        return [e for e in c.nasteri(lambda k: F[k], 10, True)]
    def test_acoperirea_intregii_celule(s):
        s.assertEqual([(x[2], x[3]) for x in s.lung()], [(50, True)]); o = s.lung(np.s_[35:65, 64:77]); s.assertEqual([(x[3], x[4]) for x in o], [(False, "nemăsurat înainte")])
        o = s.lung(np.s_[44:47, 40:65]); s.assertEqual([(x[3], x[4]) for x in o], [(False, "nemăsurat înainte")])                       # gaură îngustă, la mai puțin de 5 km
        o = s.lung(np.s_[35:65, 60:80], (), (11, 12)); s.assertEqual([(x[3], x[4]) for x in o], [(False, "nemăsurat după")])
    def test_marginea_grilei(s): o = s.toate(s.film({k: [(1, 100, 5, 42)] for k in range(10, 20)})); s.assertEqual([(x[0], x[4]) for x in o], [(10, False)])
    def test_contopire_cu_o_celula_veche(s):
        """celula apare la 20 km de una veche, iar în cadrul următor o singură arie le acoperă pe amândouă: persistența nu este a ei"""
        f = s.film({**{k: [(100, 60, 12, 45)] for k in range(0, 11)}, 10: [(100, 60, 12, 45), (100, 92, 5, 45)], **{k: [(100, 60, 38, 45)] for k in range(11, 20)}}); s.assertEqual([(x[3], x[4]) for x in c.nasteri(f, 10, True)], [(False, "contopire")])
    def test_alta_celula_aproape_nu_tine_loc_de_persistenta(s):
        """celula de un singur cadru, cu o celulă veche care ajunge la 8 km de locul ei: înainte trecea drept persistentă"""
        f = s.film({**{k: [(100, 60 + k, 5, 45)] for k in range(0, 20)}, 10: [(100, 70, 5, 45), (100, 91, 5, 45)], 11: [(100, 79, 5, 45)], 12: [(100, 80, 5, 45)]}); s.assertEqual(c.nasteri(f, 10, True), [])
    def test_celula_noua_in_miscare(s): o = s.toate(s.film({k: [(100, 100 + 5 * (k - 10), 5, 42)] for k in range(10, 20)})); s.assertEqual([(x[0], x[4]) for x in o], [(10, True)])       # 60 km/h
    def test_doua_deodata(s): o = s.toate(s.film({k: [(100, 60, 5, 42), (100, 100, 5, 42)] for k in range(10, 20)})); s.assertEqual([(x[0], x[4]) for x in o], [(10, True)] * 2)
    def test_clase_pe_tot_campul(s):
        """varianta pe tablouri dă același răspuns ca definiția, numărată pixel cu pixel"""
        g = np.random.default_rng(3); r = np.where(g.random((N, N)) < .001, 1., 0.); z = np.where(g.random((N, N)) < .0002, 40., np.nan); r[:, 150:] = np.nan; y, x = np.mgrid[:N, :N]; O = [(a, b) for a in range(5, N, 20) for b in range(5, N, 20)]; q = c.clase(r, z, 60, *zip(*O))
        for (a, b), k in zip(O, q):
            d = (y - a) ** 2 + (x - b) ** 2 <= c.raza(60) ** 2; plin = sum(1 for i in range(-28, 29) for j in range(-28, 29) if i * i + j * j <= 28 * 28); v = 3 if (d & np.isfinite(r)).sum() < .9 * plin else 2 if (np.nan_to_num(z[d], nan=-99) >= 35).any() else 1 if (np.nan_to_num(r[d]) >= .1).any() else 0; s.assertEqual(k, v)
    def test_acoperirea_urmasului(s):
        """B47-8a, contraexemplul reauditului 8227615205: 4 × 4 pixeli, 6 km pe cadru; la t+10 este măsurat în jurul locului inițial, dar numai 52 % în jurul celulei ajunse acolo"""
        def film(gaura):
            F = []
            for k in range(20):
                z = np.full((100, 100), np.nan); v = np.ones((100, 100), bool); j = 30 + 6 * (k - 10)
                if k >= 10: z[48:52, j:j + 4] = 40
                if gaura and k == 12: v[:, 44:] = False; v[48:52, j:j + 4] = True
                F.append((z, v))
            return lambda k: F[k]
        s.assertEqual([(x[3], x[4]) for x in c.nasteri(film(True), 10, True)], [(False, "nemăsurat după")]); s.assertEqual([x[3] for x in c.nasteri(film(False), 10, True)], [True])
    def test_contopire_si_cand_noua_castiga(s):
        """două celule ajung în aceeași arie; oricare ar fi aleasă, nașterea nu este sigură"""
        f = s.film({**{k: [(100, 60, 4, 45)] for k in range(0, 11)}, 10: [(100, 60, 4, 45), (100, 80, 14, 45)], **{k: [(100, 62, 32, 45)] for k in range(11, 20)}}); s.assertEqual([(x[3], "contopire" in x[4]) for x in c.nasteri(f, 10, True)], [(False, True)])
    def test_despartire(s):
        """celula nouă se desparte în două: rămâne aceeași celulă, o singură naștere"""
        f = s.film({10: [(100, 100, 12, 42)], **{k: [(100, 100, 5, 42), (100, 108, 4, 42)] for k in range(11, 20)}}); s.assertEqual([(x[0], x[4]) for x in s.toate(f)], [(10, True)])
    def test_salt_al_centrului(s):
        f = s.film({10: [(100, 100, 4, 42)], **{k: [(100, 100, 30, 42)] for k in range(11, 20)}}); s.assertEqual([(x[3], x[4]) for x in c.nasteri(f, 10, True)], [(False, "deplasare neverosimilă")])
    def test_zile_lipite(s):
        z = lambda a, n: {"cadre": np.array(["20260701%04d" % (a + i) for i in range(n)]), **{k: np.arange(a, a + n) for k in ("rate", "cls", "z", "qv")}}; X = c.lipite(z(0, 10), z(6, 60)); s.assertEqual(X["rate"].tolist(), list(range(50))); s.assertEqual(len(c.lipite(z(0, 10), None)["rate"]), 10); s.assertEqual(len(set(X["cadre"])), 50)
    def test_ancora_din_data(s):
        """B47-8b: lipsește 05:00, un cadru interior sau capătul zilei: ora de referință nu se mișcă"""
        o = c.dt.datetime(2026, 7, 1, 5, tzinfo=c.UTC); T = [c.K(o + k * c.D5) for k in range(301)]; f = "/x/r_B_2026-07-01.npz"
        for C in (T, T[1:], T[13:], T[:50] + T[51:], T[:-1], []): s.assertEqual(c.ancora(f, C), o)
        s.assertRaises(ValueError, c.ancora, f, [c.K(o - c.D5)] + T); s.assertRaises(ValueError, c.ancora, f, T + ["202607020605"]); s.assertRaises(ValueError, c.ancora, "/x/r_0.npz", T)
    def test_lipire_dupa_capat_lipsa(s):
        """ultimul cadru al zilei lipsește, dar există în fișierul zilei următoare: se ia de acolo, la ora lui"""
        o = c.dt.datetime(2026, 7, 1, 5, tzinfo=c.UTC); z = lambda a, n: {"cadre": np.array([c.K(o + (a + i) * c.D5) for i in range(n)]), **{k: np.arange(a, a + n) for k in ("rate", "cls", "z", "qv")}}; X = c.lipite(z(0, 300), z(288, 60)); s.assertEqual(X["rate"].tolist(), list(range(340))); s.assertEqual(len(set(X["cadre"])), 340); X = c.lipite(z(1, 300), z(288, 60)); s.assertEqual(X["rate"].tolist(), list(range(1, 341)))
    def test_tara(s): la, lo = np.mgrid[0:10, 0:10] + .5; m = c.tara(la, lo, [[(2, 2), (6, 2), (6, 5), (2, 5)]]); s.assertEqual(m.sum(), 12)
if __name__ == "__main__": unittest.main()
