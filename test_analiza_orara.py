"""Analiza orară radar + pluviometre păstrată pe disc: se refolosește numai pentru exact aceleași valori."""
import os
import tempfile
import unittest
from unittest import mock

import numpy as np

import obs_harti as o

ORA = "2026-12-24T12"


class AnalizaPastrata(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p = mock.patch.object(o, "RES_DIR", t.name); p.start(); self.addCleanup(p.stop); self.d = t.name
        r = np.random.default_rng(3); self.lon, self.lat = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); self.R = np.full(o.GLON.shape, 1.0, np.float32); self.G = np.zeros(40); self.G[:10] = 2.0

    def an(self, R=None, G=None, T=8.0):
        return o.hourly_qpe(self.R if R is None else R, self.lon, self.lat, self.G if G is None else G, ORA, T=np.full(40, T))[0]

    def refolosita(self, **k):
        with mock.patch.object(o, "Kriging", side_effect=RuntimeError("recalculat")):
            try:
                self.an(**k); return True
            except RuntimeError:
                return False

    def test_aceleasi_sume_alta_distributie(self):
        """problema: același număr de stații și aceleași sume, dar ploaia e la alte stații"""
        a = self.an(); G2 = self.G[::-1].copy(); self.assertEqual((G2.sum(), np.isfinite(G2).sum()), (self.G.sum(), 40)); b = self.an(G=G2); self.assertFalse(np.allclose(a, b, equal_nan=True))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(o, "RES_DIR", d):
            self.assertTrue(np.array_equal(b, self.an(G=G2), equal_nan=True), "aceeași hartă ca într-un dosar gol")

    def test_radarul_din_afara_statiilor(self):
        """radarul se schimbă numai unde nu e nicio stație: sumele la stații rămân, analiza nu"""
        self.an(); R2 = self.R.copy(); j, i = o.gauge_cells(self.lon, self.lat); m = np.ones(R2.shape, bool); m[j, i] = False; R2[m] = 3.0; self.assertFalse(self.refolosita(R=R2))

    def test_refolosire(self):
        """aceleași valori: se citește fișierul; temperatura contează numai prin încadrarea rece / cald; fișierele vechi se refac o dată"""
        a = self.an(); self.assertTrue(self.refolosita()); self.assertTrue(self.refolosita(T=9.0)); self.assertFalse(self.refolosita(T=-3.0)); self.assertTrue(np.array_equal(a, self.an(), equal_nan=True))
        p = os.path.join(self.d, "ora_2026122412.npz")
        with np.load(p) as z:
            v = {k: z[k] for k in z.files}
        np.savez(p, **{**v, "sig": np.array("v3 40 20.0 40.0 0")}); self.assertFalse(self.refolosita()); self.an(); self.assertTrue(self.refolosita())


if __name__ == "__main__":
    unittest.main()
