import datetime as dt, itertools, os, random, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import garda as g
Z = lambda s: "2026-12-31T%sZ" % s; H = lambda s: g.T(Z(s))
def j(cr, st, fin, nume="radar", status="completed", pasi=True): return {"name": nume, "created_at": Z(cr), "started_at": st and Z(st), "completed_at": fin and Z(fin), "status": status, "steps": [1] if pasi else []}
AC = H("09:00:00"); W = lambda *L: [(x[2], x[3]) for x in g.asteptari(list(L), AC)[0]]
class T(unittest.TestCase):
    def test_asteapta_masina(s): s.assertEqual(W(j("08:00:00", "08:09:00", "08:12:00")), [(540., "pornită")])
    def test_randul_productiei_nu_se_numara(s): s.assertEqual(W(j("08:00:00", "08:00:05", "08:08:00"), j("08:05:00", "08:08:10", "08:12:00")), [(5., "pornită"), (10., "pornită")])
    def test_anulata_inainte_de_pornire(s):
        """prima încă ține rândul: 0 s de mașină; după sfârșitul ei, așteptarea se numără"""
        s.assertEqual(W(j("08:00:00", "08:00:05", "08:08:00"), j("08:05:00", None, "08:07:00", pasi=False))[1], (0., "anulată înainte de pornire")); s.assertEqual(W(j("08:00:00", "08:00:05", "08:06:00"), j("08:05:00", None, "08:10:00", pasi=False))[1], (240., "anulată înainte de pornire"))
    def test_ocupat_este_maximul_nu_ultima(s): s.assertEqual(W(j("08:00:00", "08:00:05", "08:20:00"), j("08:01:00", "08:01:05", "08:02:00"), j("08:10:00", "08:20:07", "08:22:00"))[2], (7., "pornită"))
    def test_suprapunerea_se_vede(s): s.assertEqual(len(g.asteptari([j("08:00:00", "08:00:05", "08:20:00"), j("08:01:00", "08:01:05", "08:02:00")], AC)[1]), 1); s.assertEqual(g.asteptari([j("08:00:00", "08:00:05", "08:08:00"), j("08:05:00", "08:08:10", "08:12:00")], AC)[1], [])
    def test_peste_alta_nu_se_poate_desparti(s): x = g.asteptari([j("08:00:00", "08:00:05", "08:20:00"), j("08:01:00", "08:10:00", "08:12:00")], AC)[0][1]; s.assertEqual(x[2:], (0., "nesigură", 540.))
    def test_inca_la_rand(s): s.assertEqual(W(j("08:58:00", None, None, status="queued", pasi=False)), [(120., "la rând")])
    def test_varf_exact(s): I = [(H("08:00:00"), H("08:10:00")), (H("08:09:59"), H("08:20:00")), (H("08:10:00"), H("08:11:00"))]; s.assertEqual(g.varf(I, H("07:00:00"), AC)[0], 2); s.assertEqual(g.varf(I[:1], H("08:05:00"), AC)[0], 1)
    def test_peste(s): s.assertEqual(g.peste([(H("08:00:00"), H("08:10:00")), (H("08:05:00"), H("08:20:00"))], H("07:00:00"), AC, 1), [(H("08:05:00"), H("08:10:00"))])
    def test_porniri_simultane(s):
        """9 rulează; 8 pornesc în aceeași secundă: trec exact 3, oricare ar fi ordinea în care citesc"""
        vechi = [(H("08:00:00"), i) for i in range(9)]; noi = [(H("08:30:00"), 100 + i) for i in range(8)]; L = vechi + noi
        for _ in range(20): random.shuffle(L); s.assertEqual([x[1] for x in noi if g.locul(set(L), x, 12)[2]], [100, 101, 102])
    def test_simulare_lista_intarziata(s):
        """lista GitHub arată fiecărei lucrări numai o parte din vecini la prima citire și pe toți la a doua: plafonul ține"""
        r = random.Random(27)
        for _ in range(300):
            n0 = r.randint(0, 14); vechi = {(H("08:00:00"), i) for i in range(n0)}; noi = [(H("08:30:00") + dt.timedelta(seconds=r.randint(0, 15)), 100 + i) for i in range(r.randint(1, 12))]; toti = vechi | set(noi); trec = [x for x in noi if g.locul({y for y in toti if r.random() < .7} | {x}, x, 12)[2] and g.locul(toti, x, 12)[2]]; s.assertLessEqual(len(trec) + n0, max(12, n0)); s.assertEqual(len(trec), min(len(noi), max(12 - n0, 0)) if n0 <= 12 else 0)
    def test_contraexemplul_auditului(s):
        """13 porniri; fiecare omite un vecin în ambele citiri: garda le lasă pe toate. De aceea plafonul se ține prin grupul „cercetare”, nu prin gardă"""
        L = [(H("08:00:00"), i) for i in range(13)]; s.assertEqual(sum(g.locul(set(L) - {L[(i + 1) % 13] if i < 12 else L[0]}, L[i], 12)[2] for i in range(13)), 13)
    def test_nu_ma_gasesc_in_lista(s): s.assertFalse(g.locul({(H("08:00:00"), i) for i in range(12)}, None, 12)[2]); s.assertFalse(g.locul({(H("08:00:00"), 1)}, None, 12)[2])
if __name__ == "__main__": unittest.main()
