import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import garda as g
Z = lambda s: "2026-12-31T%sZ" % s
def j(cr, st, fin, nume="radar", status="completed", pasi=True): return {"name": nume, "created_at": Z(cr), "started_at": Z(st), "completed_at": fin and Z(fin), "status": status, "steps": [1] if pasi else []}
AC = dt.datetime(2026, 12, 31, 9, tzinfo=g.UTC); W = lambda *L: [(x[2], x[3]) for x in g.asteptari([({}, [y]) for y in L], AC)]
class T(unittest.TestCase):
    def test_asteapta_masina(s): s.assertEqual(W(j("08:00:00", "08:09:00", "08:12:00")), [(540., True)])
    def test_randul_productiei_nu_se_numara(s): s.assertEqual(W(j("08:00:00", "08:00:05", "08:08:00"), j("08:05:00", "08:08:10", "08:12:00")), [(5., True), (10., True)])
    def test_anulata_la_rand_nu_a_avut_masina(s): s.assertEqual(W(j("08:00:00", "08:00:00", "08:05:00", pasi=False)), [])
    def test_inca_la_rand(s): s.assertEqual(W(j("08:58:00", "08:58:00", None, status="queued", pasi=False)), [(120., False)])
    def test_nume_diferite_separat(s): s.assertEqual(sorted(W(j("08:00:00", "08:00:05", "08:30:00"), j("08:05:00", "08:05:20", "08:09:00", "produse"))), [(5., True), (20., True)])
    def _garda(s, n, astept):
        ap = g.rulari, g.lucrari, g.dt; ac = dt.datetime.now(g.UTC); f = lambda x: x.strftime("%Y-%m-%dT%H:%M:%SZ"); rc = {"id": 1, "head_branch": "x", "created_at": f(ac), "name": "c"}; rp = {"id": 2, "head_branch": "main", "created_at": f(ac - dt.timedelta(minutes=5)), "name": g.PROD}
        g.rulari = lambda q, p=None: [rc] if q == "status=in_progress" else [rp] if q.startswith("branch") else []; g.lucrari = lambda r: [{"id": k, "status": "in_progress"} for k in range(n)] if r is rc else [{"name": "radar", "created_at": rp["created_at"], "started_at": f(ac - dt.timedelta(minutes=5) + dt.timedelta(seconds=astept)), "completed_at": None, "status": "in_progress", "steps": [1]}]
        try: return g.garda()
        finally: g.rulari, g.lucrari, _ = ap
    def test_garda(s): s.assertTrue(s._garda(12, 5)); s.assertFalse(s._garda(13, 5)); s.assertFalse(s._garda(3, 90))
if __name__ == "__main__": unittest.main()
