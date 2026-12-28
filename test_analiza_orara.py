"""Analiza orară radar + pluviometre păstrată pe disc: se refolosește numai pentru exact aceleași valori."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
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
    """sub 12 perechi pluviometru–radar rămase: analiza de bază veche nu mai corectează radarul"""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); p = mock.patch.object(o, "RES_DIR", t.name); p.start(); self.addCleanup(p.stop); self.d = t.name; self.p = os.path.join(t.name, "ora_2026122412.npz")
        r = np.random.default_rng(3); self.lon, self.lat = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); self.R = np.full(o.GLON.shape, 1.0, np.float32); self.T = np.full(40, 8.0); self.j, self.i = o.gauge_cells(self.lon, self.lat)
        self.assertEqual(len(set(zip(self.j, self.i))), 40); self.analiza(np.full(40, .5)); self.assertTrue(os.path.exists(self.p))
        for n in ("ora_2026122411.npz", "wis2_ora_2026122412.npz"):
            open(os.path.join(t.name, n), "wb").close()

    def analiza(self, G, R=None):
        return o.hourly_qpe(self.R if R is None else R, self.lon, self.lat, G, ORA, T=self.T, baza=True)

    def r(self, ploaie, temp=40, n=40):
        """n stații: primele „ploaie” au pluviometru valid, primele „temp” au temperatură"""
        return [[1.0, 2.0, 5.0 if i < temp else None, 90.0, 0.5 if i < ploaie else None] for i in range(n)]

    def gol(self, *statii):
        """radarul fără valoare la stațiile date"""
        R = self.R.copy(); R[self.j[list(statii)], self.i[list(statii)]] = np.nan; return R

    def sterge(self, rows, own="R", anm=None):
        return o.analiza_invechita(rows, ORA, self.R if isinstance(own, str) else own, anm, self.lon[:len(rows)], self.lat[:len(rows)])

    def radar(self):
        import radar_galati as g
        with mock.patch.object(g, "RES", self.d):
            x, m = g.adjust_hour_1km(np.ones(g.GLAT.shape, np.float32), "2026122412"); return round(float(np.nanmedian(x)), 2), m

    def test_40_la_11(self):
        self.assertEqual(self.radar()[0], .5); self.assertTrue(self.sterge(self.r(11))); self.assertEqual(self.radar(), (1.0, None))
        self.assertEqual(sorted(os.listdir(self.d)), ["carantina", "ora_2026122411.npz", "wis2_ora_2026122412.npz"], "numai fișierul de bază al acestei ore"); self.assertFalse(self.sterge(self.r(11)))

    def test_12_pluviometre_unul_fara_radar(self):
        """auditul PR #38: 12 pluviometre, dar 11 perechi; hourly_qpe nu mai face analiza, deci cea veche nu poate rămâne"""
        R = self.gol(0); G = np.where(np.arange(40) < 12, .5, np.nan); self.assertIsNone(self.analiza(G, R)); self.assertTrue(os.path.exists(self.p)); self.assertEqual(self.radar()[0], .5)
        self.assertTrue(self.sterge(self.r(12), R)); self.assertEqual(self.radar(), (1.0, None))

    def test_aceeasi_regula_ca_analiza(self):
        """pentru orice combinație cu radar și oră complete, analiza veche se șterge exact când hourly_qpe nu o mai poate face"""
        r = np.random.default_rng(12); b = open(self.p, "rb").read(); vazut = set()
        for _ in range(60):
            ng, nr = int(r.integers(10, 18)), int(r.integers(0, 6)); rows = self.r(ng); R = self.gol(*r.choice(ng, nr, replace=False)); G = np.array([np.nan if x[4] is None else x[4] for x in rows])
            with mock.patch.object(o, "Kriging", side_effect=RuntimeError("se calculează")):
                try:
                    face = self.analiza(G, R) is not None
                except RuntimeError:
                    face = True
            self.assertEqual(self.sterge(rows, R), not face, (ng, nr)); vazut.add(face); open(self.p, "wb").write(b)
        self.assertEqual(vazut, {True, False})

    def test_radarul_anm_completeaza(self):
        """radarul propriu fără valoare la o stație, dar cel ANM are: rămân 12 perechi"""
        self.assertFalse(self.sterge(self.r(12), self.gol(0), self.R)); self.assertFalse(self.sterge(self.r(12), None, self.R)); self.assertTrue(self.sterge(self.r(12), self.gol(0), self.gol(0)))

    def test_nu_sterge(self):
        """exact 12 perechi; radar indisponibil, gol sau aproape gol; ora lipsă din arhivă; arhivă incompletă"""
        b = open(self.p, "rb").read(); N = np.full(self.R.shape, np.nan, np.float32)
        for rows, R in ((self.r(12), self.R), (self.r(40), self.R), (self.r(11), None), (self.r(11), N), (self.r(40), N), (self.r(40), self.gol(*range(11, 40))), ([None] * 40, self.R), ([], self.R), (self.r(3, temp=19), self.R), ([None] * 30 + self.r(5, n=10), self.R)):
            self.assertFalse(self.sterge(rows, R)); self.assertEqual(open(self.p, "rb").read(), b)

    def test_valori_nevalide(self):
        """NaN și rândurile scurte nu se numără ca pluviometre; zero măsurat se numără"""
        x = self.r(11); x[20][4] = 0.0; self.assertFalse(self.sterge(x)); x[20][4] = float("nan"); x[21] = [1.0, 2.0, 5.0]; self.assertTrue(self.sterge(x))

    # ---- carantina (condițiile auditului PR #38) ----
    def car(self):
        d = os.path.join(self.d, "carantina"); return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_carantina_fisa_si_continut(self):
        b = open(self.p, "rb").read(); h = hashlib.sha256(b).hexdigest(); self.assertTrue(self.sterge(self.r(11))); n = "ora_2026122412_%s.npz" % h[:12]; self.assertEqual(self.car(), [n, n + ".json"])
        d = os.path.join(self.d, "carantina"); self.assertEqual(open(os.path.join(d, n), "rb").read(), b); j = json.load(open(os.path.join(d, n + ".json"), encoding="utf-8"))
        self.assertEqual((j["ora"], j["sha256"], j["perechi"], j["statii_radar"], j["statii_temperatura"], j["pluviometre"]), ("2026122412", h, 11, 40, 40, 11)); self.assertIn("12 perechi", j["motiv"]); datetime.strptime(j["mutat"], "%Y-%m-%dT%H:%M:%SZ")

    def test_restaurare(self):
        """copia readusă este identică, iar corecția radarului revine exact; numai la cerere"""
        b = open(self.p, "rb").read(); r0 = self.radar(); self.sterge(self.r(11)); self.assertEqual(self.radar(), (1.0, None)); self.assertEqual(o.restaureaza_analiza("2026122412"), self.p)
        self.assertEqual(open(self.p, "rb").read(), b); self.assertEqual(self.radar(), r0); self.assertEqual(len(self.car()), 2)
        with self.assertRaises(FileExistsError):
            o.restaureaza_analiza("2026122412")
        with self.assertRaises(FileNotFoundError):
            o.restaureaza_analiza("2026122411")

    def test_restaurare_refuza_fisier_stricat(self):
        self.sterge(self.r(11)); q = os.path.join(self.d, "carantina", self.car()[0]); open(q, "ab").write(b"x")
        with self.assertRaises(ValueError):
            o.restaureaza_analiza("2026122412")
        self.assertFalse(os.path.exists(self.p))

    def test_restaurare_din_linia_de_comanda(self):
        self.sterge(self.r(11)); c = "import obs_harti as o, sys, runpy; o.RES_DIR=%r; print(o.restaureaza_analiza(*sys.argv[2:]))" % self.d
        x = subprocess.run([sys.executable, "-c", c, "--restaureaza", "2026122412"], capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(o.__file__))); self.assertEqual((x.returncode, x.stdout.strip()), (0, self.p), x.stderr)

    def test_revine_perechea_12(self):
        """la revenirea celei de-a 12-a perechi analiza se recalculează; cea veche rămâne în carantină, nu se reaplică"""
        self.sterge(self.r(11)); G = np.where(np.arange(40) < 12, .8, np.nan); x = self.analiza(G); self.assertIsNotNone(x); rows = self.r(12); self.assertFalse(self.sterge(rows)); self.assertEqual(self.radar()[0], .8); self.assertEqual(len(self.car()), 2)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(o, "RES_DIR", d):
            np.testing.assert_array_equal(x[0], self.analiza(G)[0])

    def test_lipsa_temporara(self):
        """pluviometrele lipsesc o rulare și revin cu aceleași valori: rezultatul final este cel dinaintea lipsei"""
        with np.load(self.p) as z:
            a = {k: z[k] for k in z.files}
        self.assertTrue(self.sterge(self.r(5))); self.analiza(np.full(40, .5))
        with np.load(self.p) as z:
            for k in a:
                np.testing.assert_array_equal(a[k], z[k], k)

    def test_intrerupere_si_reluare(self):
        """oprire între fișă și mutare: analiza rămâne activă, iar rularea următoare termină; fără exemplare duble"""
        b = open(self.p, "rb").read(); real = os.replace

        def cade(x, y):
            if y.endswith(".npz"):
                raise KeyboardInterrupt
            real(x, y)
        with mock.patch.object(os, "replace", cade), self.assertRaises(KeyboardInterrupt):
            self.sterge(self.r(11))
        self.assertEqual(open(self.p, "rb").read(), b); self.assertTrue(self.sterge(self.r(11))); self.assertEqual(len(self.car()), 2); self.assertFalse(self.sterge(self.r(11))); self.assertEqual(len(self.car()), 2)

    def test_erori_de_disc(self):
        """disc plin, drepturi lipsă sau fișier dispărut: avertisment, fără excepție; analiza activă rămâne întreagă"""
        b = open(self.p, "rb").read()
        for f, e in (("replace", OSError(28, "disc plin")), ("replace", PermissionError(13, "interzis")), ("makedirs", OSError(30, "numai citire"))):
            with self.subTest(e=str(e)), mock.patch.object(os, f, side_effect=e), self.assertLogs("obs", "WARNING") as w:
                self.assertFalse(self.sterge(self.r(11)))
            self.assertIn("rămâne activă", w.output[0]); self.assertEqual(open(self.p, "rb").read(), b)
        real = o.perechi_valide

        def dispare(*a):
            os.remove(self.p); return real(*a)
        with mock.patch.object(o, "perechi_valide", dispare):
            self.assertFalse(self.sterge(self.r(11)))

    def test_stare_necunoscuta_se_raporteaza(self):
        with self.assertLogs("obs", "INFO") as w:
            self.assertFalse(self.sterge(self.r(40), self.gol(*range(11, 40))))
        self.assertIn("stare necunoscută", w.output[0]); self.assertTrue(self.sterge(self.r(11))); self.assertEqual(self.radar(), (1.0, None))

    def test_retentie(self):
        """7 zile de la mutare; curățarea obișnuită a celor 4 zile nu atinge carantina"""
        self.sterge(self.r(11)); t = datetime.now(timezone.utc)
        with mock.patch.object(o, "QPE_DIR", self.d + "/x"), mock.patch.object(o, "RCACHE", self.d + "/y"):
            os.utime(os.path.join(self.d, "carantina", self.car()[0]), (0, 0)); o.cleanup_results([t.date()]); self.assertEqual(len(self.car()), 2)
        o.curata_carantina(t + timedelta(days=6, hours=23)); self.assertEqual(len(self.car()), 2); o.curata_carantina(t + timedelta(days=7, hours=1)); self.assertEqual(self.car(), [])

    def test_trece_intre_procese(self):
        """carantina se predă împreună cu produsele și nu este citită de radar"""
        import schimb
        with tempfile.TemporaryDirectory() as d:
            q = Path(d); r = q / "rezultate_precipitatii"; r.parent.mkdir(exist_ok=True); self.sterge(self.r(11)); import shutil; shutil.copytree(self.d, r); (q / "radar_cache").mkdir(); schimb.stage(q); self.assertTrue(schimb.apply_products(q)); self.assertEqual(sorted(os.listdir(r / "carantina")), self.car())


if __name__ == "__main__":
    unittest.main()
