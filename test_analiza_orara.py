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


class AnalizaInvechita(unittest.TestCase):
    """sub 12 pluviometre valide rămase: analiza de bază veche nu mai corectează radarul"""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p = mock.patch.object(o, "RES_DIR", t.name); p.start(); self.addCleanup(p.stop); self.p = os.path.join(t.name, "ora_2026122412.npz")
        r = np.random.default_rng(3); lon, lat = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); o.hourly_qpe(np.full(o.GLON.shape, 1.0, np.float32), lon, lat, np.full(40, .5), ORA, T=np.full(40, 8.0), baza=True); self.assertTrue(os.path.exists(self.p))
        for n in ("ora_2026122411.npz", "wis2_ora_2026122412.npz"):
            open(os.path.join(t.name, n), "wb").close()
        self.d = t.name

    def r(self, ploaie, temp=40, n=40):
        """n stații: primele „ploaie” au pluviometru valid, primele „temp” au temperatură"""
        return [[1.0, 2.0, 5.0 if i < temp else None, 90.0, 0.5 if i < ploaie else None] for i in range(n)]

    def test_40_la_11(self):
        import radar_galati as g
        a = np.ones(g.GLAT.shape, np.float32)
        with mock.patch.object(g, "RES", self.d):
            self.assertAlmostEqual(float(np.nanmedian(g.adjust_hour_1km(a, "2026122412")[0])), .5, 2); self.assertTrue(o.analiza_invechita(self.r(11), ORA)); x, m = g.adjust_hour_1km(a, "2026122412")
        self.assertIsNone(m); self.assertTrue((x == 1).all()); self.assertEqual(sorted(os.listdir(self.d)), ["ora_2026122411.npz", "wis2_ora_2026122412.npz"], "numai fișierul de bază al acestei ore"); self.assertFalse(o.analiza_invechita(self.r(11), ORA))

    def test_nu_sterge(self):
        """exact 12; ora lipsă din arhivă; arhivă incompletă"""
        b = open(self.p, "rb").read()
        for rows in (self.r(12), self.r(40), [None] * 40, [], self.r(3, temp=19), [None] * 30 + self.r(5, n=10)):
            self.assertFalse(o.analiza_invechita(rows, ORA)); self.assertEqual(open(self.p, "rb").read(), b)

    def test_valori_nevalide(self):
        """NaN și rândurile scurte nu se numără ca pluviometre; zero măsurat se numără"""
        x = self.r(11); x[20][4] = float("nan"); x[21] = [1.0, 2.0, 5.0]; self.assertTrue(o.analiza_invechita(x, ORA))

    def test_zero_masurat(self):
        x = self.r(11); x[20][4] = 0.0; self.assertFalse(o.analiza_invechita(x, ORA))


if __name__ == "__main__":
    unittest.main()
