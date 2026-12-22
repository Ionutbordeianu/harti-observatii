import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

import audit_local as a

T = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def fields(**k):
    z = np.zeros((60, 60), np.float32)
    return {v: k.get(v, z).copy() for v in a.VARIANTS}


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "x", "galati.json")
        self.disk = np.ones((60, 60), bool)
        self.obs = np.zeros((60, 60), np.float32); self.obs[10:20, 10:20] = 1.0
        a.save({"zile": {}}, self.path)

    def read(self):
        with open(self.path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_numaratoare(self):
        F = fields(E=np.roll(self.obs, 5, 1), C=self.obs)
        self.assertEqual(a.verify(T, {240: F}, self.obs, self.disk, self.path), 1)
        p = self.read()["zile"]["2026-12-22"]["p"]["240"]
        self.assertEqual(p["C"]["0.1"][:4], [100, 0, 0, 0.0])
        self.assertEqual(p["E"]["0.1"][:3], [50, 50, 50])
        self.assertEqual(p["R"]["0.1"][:3], [0, 100, 0])
        self.assertEqual(p["C"]["2"][:3], [0, 0, 0])

    def test_fara_dublare(self):
        F = fields(C=self.obs)
        a.verify(T, {240: F}, self.obs, self.disk, self.path)
        self.assertEqual(a.verify(T, {240: F}, self.obs, self.disk, self.path), 0)
        self.assertEqual(a.verify(T + timedelta(minutes=30), {240: F}, self.obs, self.disk, self.path), 1)
        self.assertEqual(self.read()["zile"]["2026-12-22"]["n"]["240"], [2, 2, 7200])

    def test_puncte_comune(self):
        F = fields(C=self.obs, E=self.obs); F["E"][:, :15] = np.nan      # lipsa unei variante scoate punctul la toate
        a.verify(T, {360: F}, self.obs, self.disk, self.path)
        p = self.read()["zile"]["2026-12-22"]["p"]["360"]
        self.assertEqual(p["C"]["0.1"][:3], [50, 0, 0]); self.assertEqual(p["E"]["0.1"][:3], [50, 0, 0])

    def test_copie_nesigura_nu_se_suprascrie(self):
        os.remove(self.path)
        with mock.patch("urllib.request.urlopen", side_effect=OSError("rețea")):
            self.assertEqual(a.verify(T, {240: fields()}, self.obs, self.disk, self.path), 0)
        self.assertFalse(os.path.exists(self.path))

    def test_cadre(self):
        a.frames(T, 9.4, [T - timedelta(minutes=5)], self.path)
        a.frames(T, 9.4, [T - timedelta(minutes=5)], self.path)
        self.assertEqual(self.read()["zile"]["2026-12-22"]["cadre"], {"timp": 1, "varsta": [9.4], "recuperate": 1})


class TestStatii(unittest.TestCase):
    def test_grupe(self):
        import evaluare as e
        self.assertEqual(e.audit_keys("radar", 120), [])
        self.assertEqual(e.audit_keys("radar", 240), ["2–4 h"])
        self.assertEqual(e.audit_keys("radar", 241), ["4–6 h"])
        self.assertEqual(e.audit_keys("drumuri", 300), [])

    def test_verificare(self):
        import evaluare as e
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        t = now - timedelta(hours=5)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(e, "ED", d), \
                mock.patch.object(e, "stations", return_value=(["g", "x"], np.array([28.03, 23.0]), np.array([45.47, 46.0]), ["", ""])), \
                mock.patch.object(e, "obs_value", side_effect=lambda rw, t, var: 1.0 if var == "P" else None):
            nan = np.full((2, 2), np.nan)
            np.savez_compressed(os.path.join(d, "p_radar_radar_1.npz"), ids=np.array(["g", "x"]), vt=np.array([e.ep_h(t)] * 2),
                                lead=np.array([180, 300]), done=np.zeros(2, bool), T=nan, W=nan, G=nan, P=np.array([[1., 0.], [0., 1.]]))
            days, hours = {}, {}
            e.verify({"g": {1: 1}, "x": {1: 1}}, days, hours)
        z = days[t.strftime("%Y-%m-%d")]
        self.assertEqual(z["radar|radar|P|2–6 h"][0], 4)                 # grupa veche rămâne neschimbată
        self.assertEqual(z["radar|radar|P|2–4 h"][4:8], [1, 0, 1, 0])
        self.assertEqual(z["radar|galati|P|2–4 h"][4:8], [1, 0, 0, 0])
        self.assertEqual(z["radar|galati|P|4–6 h"][4:8], [0, 0, 1, 0])
        self.assertNotIn("radar|galati|P|2–4 h", hours[e.hkey(t)])


class TestCopie(unittest.TestCase):
    def test_fara_numarare_dubla(self):
        import evaluare as e
        lim = e.copie_lim()
        self.assertEqual(lim, e.ep_h(datetime(2026, 12, 22, 10, tzinfo=timezone.utc)))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(e, "ED", d), \
                mock.patch.object(e, "obs_value", side_effect=lambda rw, t, var: 1.0 if var == "P" else None):
            nan = np.full((2, 1), np.nan)
            np.savez_compressed(os.path.join(d, "p_modele_ICON_1.npz"), ids=np.array(["g"]), vt=np.array([lim - 1, lim + 1]),
                                lead=np.array([1, 3]), done=np.zeros(2, bool), T=nan, W=nan, G=nan, P=np.ones((2, 1)))
            days, hours = e.repara({"2026-12-20": {"dublat": [9]}}, {"x": 1})
            vechi = json.dumps(days)
            e.OBS_DELAY_H, tmp = -9999, e.OBS_DELAY_H
            try:
                n = e.verify({"g": {1: 1}}, days, hours)
            finally:
                e.OBS_DELAY_H = tmp
        self.assertEqual(n, 1)
        self.assertNotIn("dublat", vechi)


class TestSpatiu(unittest.TestCase):
    def test_raman_ultimele(self):
        import radar_galati as R
        with tempfile.TemporaryDirectory() as d, mock.patch.object(R, "OUT", d):
            for k in range(20):
                for s in ("N", "C", "MED"):
                    open(os.path.join(d, "2026122212%02d_%s.dat" % (k, s)), "w").close()
            open(os.path.join(d, "mg_ultima.dat"), "w").close()
            R.curata_prognoze(); R.curata_prognoze()
            nume = sorted(os.listdir(d))
        self.assertEqual([n for n in nume if n.endswith("_N.dat")], ["2026122212%02d_N.dat" % k for k in range(14, 20)])
        self.assertEqual(len(nume), 6 + 20 + 20 + 1)


class TestLegatura(unittest.TestCase):
    """sm_verify real, cu fișiere sm_*.npz sintetice"""
    def test_sm_verify(self):
        import radar_galati as R
        with tempfile.TemporaryDirectory() as d, mock.patch.object(R, "CACHE", d), \
                mock.patch.object(a, "load", return_value={"zile": {}}), mock.patch.object(a, "save") as sv:
            obs = np.zeros((R.GH, R.GW), np.float32); obs[R.PSL][R.GI - 20:R.GI + 20, R.GJ - 20:R.GJ + 20] = 1.0
            s = R._d2(obs[R.PSL]).astype(np.float16)
            base = {"E": np.zeros_like(s), "R": s, "C": s, "B": s}
            np.savez_compressed(os.path.join(d, "sm_202612220600_360.npz"), **base)
            V = R.sm_verify("202612221200", obs)
        p = sv.call_args[0][0]["zile"]["2026-12-22"]["p"]["360"]
        self.assertGreater(p["C"]["0.1"][0], 300); self.assertEqual(p["C"]["0.1"][1:3], [0, 0])
        self.assertEqual(p["E"]["0.1"][0], 0)
        self.assertEqual(V["n"], 1)                                      # verificarea existentă continuă la fel


if __name__ == "__main__":
    unittest.main()
