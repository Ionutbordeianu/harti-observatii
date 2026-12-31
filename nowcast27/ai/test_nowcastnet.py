"""Drumul întreg al lui nowcastnet_anm.main cu o rețea de probă în locul ponderilor: ar fi prins eroarea din rularea 52958058673 (numele „cod” era și funcție, și dosar)."""
import contextlib, datetime as dt, json, os, sys, tempfile, types, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.environ.update(LATURA="64", MEMBRI="2"); import nowcastnet_anm as nn
class Tz(np.ndarray): numpy = lambda s: np.asarray(s)
def proba(iesire):
    pd = types.SimpleNamespace(seed=lambda s: None, no_grad=contextlib.nullcontext, to_tensor=lambda z: z)
    nn.retea = lambda arh: (pd, types.SimpleNamespace(forward_tensor=lambda z: iesire(z).view(Tz)), "h"); d = tempfile.mkdtemp(); z0 = dt.datetime(2026, 8, 27, 5)
    np.savez(d + "/r_B_2026-08-27.npz", cadre=np.array([(z0 + dt.timedelta(minutes=5 * i)).strftime("%Y%m%d%H%M") for i in range(150)]), rate=np.full((150, 20, 30), 400, np.uint16)); os.environ["DOAR"] = "202608271600"; nn.main("x", d + "/r_B_2026-08-27.npz", d); q = np.load(d + "/nowcastnet_2026-08-27.npz"); proba.n128 = np.load(d + "/nowcastnet128_2026-08-27.npz"); return q, json.loads(str(q["meta"]))
ultima = lambda z: np.repeat(z[:, 8:9, :, :, :1], 20, 1)
class T(unittest.TestCase):
    def test_scrie_18_pasi_cu_valoarea_dreapta(s): q, m = proba(ultima); a = q["202608271600_unic"]; s.assertEqual((a.shape, a.dtype, int(a.min()), int(a.max())), ((18, 20, 30), np.uint16, 400, 400)); s.assertIn("202608271600_medie", q.files); s.assertEqual((m["pas"], m["istoric_min"][0], m["nevalide"]), (10, -80, []))
    def test_nan_si_infinit_fac_emiterea_nevalida(s):
        for r in (np.nan, np.inf):
            def f(z): y = ultima(z); y[0, 3, 32, 32] = r; return y
            q, m = proba(f); s.assertEqual(m["nevalide"], ["202608271600"]); s.assertNotIn("202608271600_unic", q.files); s.assertNotIn("202608271600_unic", proba.n128.files)
    def test_peste_600_finit(s):
        def f(z): y = ultima(z); y[0, 3, 32, 32] = 797; return y
        q, m = proba(f); s.assertEqual(m["nevalide"], ["202608271600"]); a = proba.n128["202608271600_unic"]; s.assertEqual((int(a.max()), int((a == 12800).sum()), int((a == 400).sum())), (12800, 1, a.size - 1))
if __name__ == "__main__": unittest.main()
