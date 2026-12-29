"""Analiza orară radar + pluviometre păstrată pe disc: se refolosește numai pentru exact aceleași valori."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

import obs_harti as o
import schimb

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
        """eligibil abia după 7 zile de la mutare; nimic nu se șterge fără sterge=True; curățarea obișnuită a celor 4 zile nu atinge carantina"""
        self.sterge(self.r(11)); t = datetime.now(timezone.utc)
        with mock.patch.object(o, "QPE_DIR", self.d + "/x"), mock.patch.object(o, "RCACHE", self.d + "/y"):
            os.utime(os.path.join(self.d, "carantina", self.car()[0]), (0, 0)); o.cleanup_results([t.date()]); self.assertEqual(len(self.car()), 2)
        self.assertEqual(o.curata_carantina(t + timedelta(days=6, hours=23)), []); self.assertEqual(len(o.curata_carantina(t + timedelta(days=7, hours=1))), 1); self.assertEqual(len(self.car()), 2, "fluxul nu șterge")
        o.curata_carantina(t + timedelta(days=7, hours=1), sterge=True); self.assertEqual(self.car(), [])

    # ---- reauditul: B38-1, B38-2, B38-3 ----
    def test_restaurarea_nu_suprascrie(self):
        """B38-1: o analiză nouă apărută chiar înaintea publicării rămâne; exemplarul vechi rămâne în carantină"""
        self.sterge(self.r(11)); real = os.link

        def apare(a, b):
            open(self.p, "wb").write(b"NOUA"); return real(a, b)
        with mock.patch.object(os, "link", apare), self.assertRaises(FileExistsError):
            o.restaureaza_analiza("2026122412")
        self.assertEqual(open(self.p, "rb").read(), b"NOUA"); self.assertEqual(len(self.car()), 2); self.assertFalse([x for x in os.listdir(self.d) if x.endswith(".tmp")])

    def test_restaurare_concurenta(self):
        """un scriitor care publică analize noi și restaurări în paralel, de multe ori: nu se pierde niciodată o analiză nouă"""
        self.sterge(self.r(11)); vechi = open(os.path.join(self.d, "carantina", self.car()[0]), "rb").read(); pierdute = 0
        for k in range(150):
            if os.path.exists(self.p):
                os.remove(self.p)
            nou = b"NOUA %d" % k; g = threading.Barrier(2)

            def scrie():
                open(self.p + ".w", "wb").write(nou); g.wait(); os.replace(self.p + ".w", self.p)

            def readuce():
                g.wait()
                try:
                    o.restaureaza_analiza("2026122412")
                except FileExistsError:
                    pass
            T = [threading.Thread(target=f) for f in (scrie, readuce)]; [t.start() for t in T]; [t.join() for t in T]; pierdute += open(self.p, "rb").read() != nou
        self.assertEqual(pierdute, 0); self.assertNotEqual(vechi, nou)

    def test_carantina_nu_ia_analiza_noua(self):
        """analiza este înlocuită între calculul SHA și mutare: cea nouă rămâne activă, cea veche are deja exemplarul ei"""
        b = open(self.p, "rb").read(); real = o.fisa_carantina; k = []

        def apare(q):
            x = real(q); k.append(1); open(self.p, "wb").write(b"NOUA"); return x
        with mock.patch.object(o, "fisa_carantina", apare), self.assertLogs("obs", "WARNING"):
            self.assertFalse(self.sterge(self.r(11)))
        self.assertTrue(k); self.assertEqual(open(self.p, "rb").read(), b"NOUA"); q = [x for x in self.car() if x.endswith(".npz")]; self.assertEqual([open(os.path.join(self.d, "carantina", x), "rb").read() for x in q], [b])

    def test_fisa_nevalida_nu_sterge(self):
        """B38-2: fișă lipsă, trunchiată, cu altă oră, alt SHA sau altă dată, ori conținut schimbat: fișierul rămâne, chiar la ștergerea explicită, oricât de vechi ar fi"""
        self.sterge(self.r(11)); n = self.car()[0]; q = os.path.join(self.d, "carantina", n); f = q + ".json"; j = json.load(open(f, encoding="utf-8")); b = open(q, "rb").read(); t = datetime.now(timezone.utc)
        S = lambda **k: json.dumps({**j, **k})
        for x in (None, "", "{", "[]", "null", S()[:40], S(ora="2026122411"), S(ora=None), S(sha256="0" * 64), S(sha256=5), S(mutat="ieri"), S(mutat=None), json.dumps({k: v for k, v in j.items() if k != "mutat"})):
            with self.subTest(x):
                os.remove(f) if x is None else open(f, "w").write(x)
                os.utime(q, (0, 0))
                for z in (5, 400):
                    with self.assertLogs("obs", "WARNING") as w:
                        self.assertEqual(o.curata_carantina(t + timedelta(days=z), sterge=True), [])
                    self.assertIn("de verificat, păstrate", w.output[0]); self.assertEqual(open(q, "rb").read(), b)
                open(f, "w").write(S())
        open(q, "wb").write(b + b"x"); self.assertEqual(o.curata_carantina(t + timedelta(days=400), sterge=True), []); self.assertTrue(os.path.exists(q)); open(q, "wb").write(b)
        open(os.path.join(self.d, "carantina", "altceva.bin"), "w").close(); open(os.path.join(self.d, "carantina", "iese_2026122412_1.npz"), "wb").write(b); self.assertEqual(o.curata_carantina(t + timedelta(days=400), sterge=True), [q]); self.assertEqual(self.car(), ["altceva.bin", "iese_2026122412_1.npz"])

    def test_intreruperi_in_fiecare_punct(self):
        """oprire la fiecare operație de disc a mutării: conținutul există mereu, activ sau în carantină, iar reluarea termină"""
        b = open(self.p, "rb").read(); opriri = 0
        for f in ("replace", "remove", "fsync"):
            for k in range(6):
                shutil.rmtree(os.path.join(self.d, "carantina"), ignore_errors=True); open(self.p, "wb").write(b); real = getattr(os, f); n = [0]

                def cade(*a, **z):
                    n[0] += 1
                    if n[0] == k + 1:
                        raise KeyboardInterrupt
                    return real(*a, **z)
                with mock.patch.object(os, f, cade):
                    try:
                        self.sterge(self.r(11)); continue
                    except KeyboardInterrupt:
                        opriri += 1
                T = [self.p] * os.path.exists(self.p) + [os.path.join(self.d, "carantina", x) for x in self.car() if x.endswith(".npz")]; self.assertIn(b, [open(x, "rb").read() for x in T], (f, k))
                self.sterge(self.r(11)); self.assertFalse(os.path.exists(self.p)); os.path.exists(self.p) or self.assertEqual(o.restaureaza_analiza("2026122412"), self.p)
        self.assertGreaterEqual(opriri, 5)

    def radacina(self, d, carantina):
        r = Path(d); (r / "rezultate_precipitatii").mkdir(parents=True); (r / "radar_cache").mkdir(); (r / "rezultate_precipitatii" / "zi_2026-12-24.npz").write_bytes(b"zi")
        if carantina:
            shutil.copytree(os.path.join(self.d, "carantina"), r / "rezultate_precipitatii" / "carantina")
        return r

    def preda(self, a, b, t):
        """rularea a: împachetează la ora t; rularea b, cu starea ei: preia"""
        with mock.patch.object(schimb.time, "time", lambda: t):
            schimb.stage(a); shutil.rmtree(b / "_produse", ignore_errors=True); shutil.move(a / "_produse", b / "_produse"); return schimb.apply_products(b)

    def fisiere(self, r):
        d = r / "rezultate_precipitatii" / "carantina"; return {x.name: x.read_bytes() for x in d.iterdir()} if d.is_dir() else {}

    def test_set_nou_din_stare_veche(self):
        """B38-3: după un set cu carantină vine unul cu dată mai nouă, dar pornit dintr-o stare veche: carantina rămâne, restul se înlocuiește"""
        self.sterge(self.r(11)); t = time.time()
        with tempfile.TemporaryDirectory() as d:
            a, vechi, b = self.radacina(d + "/a", True), self.radacina(d + "/v", False), self.radacina(d + "/b", False); (vechi / "rezultate_precipitatii" / "zi_2026-12-24.npz").write_bytes(b"zi noua"); C = self.fisiere(a); self.assertEqual(len(C), 2)
            self.assertTrue(self.preda(a, b, t)); self.assertEqual(self.fisiere(b), C); self.assertTrue(self.preda(vechi, b, t + 60)); self.assertEqual(self.fisiere(b), C); self.assertEqual((b / "rezultate_precipitatii" / "zi_2026-12-24.npz").read_bytes(), b"zi noua")
            c = self.radacina(d + "/c", False); self.assertTrue(self.preda(b, c, t + 120)); self.assertEqual(self.fisiere(c), C)              # și mai departe, în altă rulare
            with mock.patch.object(o, "RES_DIR", str(c / "rezultate_precipitatii")):
                x = o.restaureaza_analiza("2026122412"); self.assertEqual(hashlib.sha256(open(x, "rb").read()).hexdigest(), json.loads(C[[n for n in C if n.endswith(".json")][0]])["sha256"])

    def test_carantine_diferite_se_aduna(self):
        """fiecare stare are altă analiză; una este stricată în setul nou: rămân ambele, cea bună înlocuiește, cea stricată se păstrează alături"""
        self.sterge(self.r(11)); t = time.time(); self.analiza(np.full(40, .7)); n1 = self.car()[0]
        with tempfile.TemporaryDirectory() as d:
            a, b = self.radacina(d + "/a", True), self.radacina(d + "/b", True); shutil.rmtree(b / "rezultate_precipitatii" / "carantina"); os.rename(os.path.join(self.d, "carantina"), d + "/x"); self.sterge(self.r(11)); shutil.copytree(os.path.join(self.d, "carantina"), b / "rezultate_precipitatii" / "carantina"); n2 = self.car()[0]; self.assertNotEqual(n1, n2)
            shutil.copytree(d + "/x", b / "rezultate_precipitatii" / "carantina", dirs_exist_ok=True); bun = (a / "rezultate_precipitatii" / "carantina" / n1).read_bytes(); (a / "rezultate_precipitatii" / "carantina" / n1).write_bytes(b"stricat")
            self.assertTrue(self.preda(a, b, t)); F = self.fisiere(b); self.assertEqual(F[n1], bun); self.assertLessEqual({n1, n2, n1 + ".json", n2 + ".json"}, set(F)); self.assertIn(b"stricat", F.values())

    def test_fisa_gresita_cu_analiza_intacta(self):
        """B38-3a: aceeași analiză, octet cu octet; în setul nou fișa are altă oră, altă dată, alt SHA-256, nu este un obiect sau lipsește. Fișa bună din starea
           veche rămâne, restaurarea merge, iar perechea nevalabilă se păstrează alături"""
        self.sterge(self.r(11)); n = self.car()[0]; f = n + ".json"
        with tempfile.TemporaryDirectory() as d:
            sursa = self.radacina(d + "/s", True); C = self.fisiere(sursa); j = json.loads(C[f])
            rele = [json.dumps(dict(j, **k)).encode() for k in ({"ora": "2026122411"}, {"mutat": "ieri"}, {"mutat": None}, {"sha256": j["sha256"][:12]}, {"sha256": "0" * 64}, {"sha256": 5}, {"ora": 2026122412})] + [b"[]", b"5", b"{", b"\xff", None]
            for k, r in enumerate(rele):
                for unde in ("nou", "vechi"):
                    with self.subTest(fisa=r, unde=unde):
                        a, b = Path("%s/a%d%s" % (d, k, unde)), Path("%s/b%d%s" % (d, k, unde)); [shutil.copytree(sursa, x) for x in (a, b)]; q = (a if unde == "nou" else b) / "rezultate_precipitatii" / "carantina" / f
                        q.write_bytes(r) if r is not None else q.unlink()
                        with self.assertRaises((ValueError, OSError)):
                            o.fisa_carantina(str(q)[:-5])
                        t = time.time(); self.assertTrue(self.preda(a, b, t)); F = self.fisiere(b); self.assertEqual((F[n], F[f]), (C[n], C[f])); inc = [x for x in F if ".incert_" in x]
                        self.assertEqual(sorted(F[x] for x in inc), sorted([C[n]] + ([r] if r is not None else []))); c = Path("%s/c%d%s" % (d, k, unde)); shutil.copytree(sursa, c)
                        self.assertTrue(self.preda(b, c, t + 60)); self.assertEqual(self.fisiere(c), F)                                       # nu se adună la fiecare rulare
                        with mock.patch.object(o, "RES_DIR", str(c / "rezultate_precipitatii")), self.assertLogs("obs", "WARNING"):
                            z = c / "rezultate_precipitatii" / "ora_2026122412.npz"; z.unlink(missing_ok=True); self.assertEqual(open(o.restaureaza_analiza("2026122412"), "rb").read(), C[n]); self.assertEqual(o.curata_carantina(), []); self.assertEqual(self.fisiere(c), F)

    def test_doua_fise_bune(self):
        """aceeași analiză mutată de două ori: rămâne invalidarea mai recentă, oricare parte ar avea-o; fișa cealaltă se păstrează alături și nu se adună"""
        self.sterge(self.r(11)); n = self.car()[0]; f = n + ".json"
        for unde in ("nou", "vechi"):
            for alta, castiga in (("2020-01-01T00:00:00Z", "cealaltă"), ("2030-01-01T00:00:00Z", "schimbată")):
                with self.subTest(unde=unde, alta=alta), tempfile.TemporaryDirectory() as d:
                    a, b = self.radacina(d + "/a", True), self.radacina(d + "/b", True); q = (a if unde == "nou" else b) / "rezultate_precipitatii" / "carantina" / f; v = q.read_bytes(); q.write_text(json.dumps(dict(json.loads(v), mutat=alta))); r = q.read_bytes(); t = time.time()
                    self.assertTrue(self.preda(a, b, t)); F = self.fisiere(b); self.assertEqual(F[f], r if castiga == "schimbată" else v); self.assertEqual(len(F), 3); self.assertEqual({F[x] for x in F if ".anterior_" in x}, {v if castiga == "schimbată" else r}); c = self.radacina(d + "/c", True); self.assertTrue(self.preda(b, c, t + 60)); self.assertEqual(self.fisiere(c), F)

    def ramura_inv(self, r, sha, evenimente):
        """starea unei ramuri: șir de ("inv", oră) și ("rev", oră) pentru aceeași analiză; revalidarea se leagă de invalidarea cunoscută de ramură atunci"""
        q = r / "rezultate_precipitatii"; n = "ora_2026122412_%s.npz" % sha[:12]; (q / "carantina").mkdir(exist_ok=True); activ = True
        for k, (ce, ora) in enumerate(evenimente):
            if ce == "inv":
                (q / "carantina" / n).write_bytes(self.activ); (q / "carantina" / (n + ".json")).write_text(json.dumps({"ora": "2026122412", "sha256": sha, "mutat": "2026-12-24T%sZ" % ora, "id": "%s%d" % (r.name.replace("z", "a"), k)})); activ = False
            else:
                inv = schimb.ore_invalidate(q)["2026122412"]; (q / "revalidari.json").write_text(json.dumps({"2026122412": {"sha256": sha, "la": "2026-12-24T%sZ" % ora, "generatie": inv[1]}})); activ = True
        if activ:
            (q / "ora_2026122412.npz").write_bytes(self.activ)
        return r

    def test_ultima_invalidare_nu_regreseaza(self):
        """B38-5: aceeași analiză, istorii diferite în stare și în setul nou. Este activă la sfârșit numai dacă ultima invalidare din amândouă are o revalidare a ei, strict ulterioară"""
        self.activ = open(self.p, "rb").read(); sha = hashlib.sha256(self.activ).hexdigest()
        I, V = (lambda x: ("inv", x)), (lambda x: ("rev", x)); C = {
            "contraexemplul auditului": ([I("12:00:00")], [I("10:00:00"), V("11:00:00")], False, "12:00:00"),
            "ordinea inversă: setul are invalidarea nouă": ([I("10:00:00"), V("11:00:00")], [I("12:00:00")], False, "12:00:00"),
            "revalidare după ultima invalidare, în set": ([I("10:00:00")], [I("12:00:00"), V("13:00:00")], True, "12:00:00"),
            "revalidare mai târzie, dar a invalidării vechi": ([I("12:00:00")], [I("10:00:00"), V("13:00:00")], False, "12:00:00"),
            "două invalidări, revalidare între ele": ([I("10:00:00"), V("11:00:00"), I("12:00:00")], [I("10:00:00"), V("11:00:00")], False, "12:00:00"),
            "două invalidări, apoi revalidare; setul este vechi": ([I("10:00:00"), I("12:00:00"), V("13:00:00")], [I("10:00:00"), V("11:00:00")], True, "12:00:00"),
            "aceeași secundă, invalidări diferite": ([I("12:00:00")], [I("12:00:00"), V("12:00:01")], False, "12:00:00"),
            "revalidare în aceeași secundă cu invalidarea": ([], [I("12:00:00"), V("12:00:00")], False, "12:00:00"),
            "set care nu știe de invalidare": ([I("12:00:00")], [], False, "12:00:00")}
        for nume, (stare, nou, activa, ultima) in C.items():
            with self.subTest(nume), tempfile.TemporaryDirectory() as d:
                a, b = self.ramura_inv(self.radacina(d + "/a", False), sha, nou), self.ramura_inv(self.radacina(d + "/b", False), sha, stare); t = time.time(); f = b / "rezultate_precipitatii" / "ora_2026122412.npz"; self.assertTrue(self.preda(a, b, t)); inv = schimb.ore_invalidate(b / "rezultate_precipitatii")["2026122412"]
                self.assertEqual(inv[0].strftime("%H:%M:%S"), ultima); rv = json.loads((b / "rezultate_precipitatii" / "revalidari.json").read_text()).get("2026122412") if (b / "rezultate_precipitatii" / "revalidari.json").exists() else None; dreapta = bool(rv) and rv["generatie"] == inv[1] and schimb._moment(rv["la"]) > inv[0]
                self.assertEqual(f.exists(), dreapta, "activă numai cu dovada ultimei invalidări"); self.assertEqual(f.exists(), activa, nume); self.assertIn(self.activ, self.fisiere(b).values() if not f.exists() else [self.activ])
                # același set întârziat (z = a, cu aceleași fișe) vine încă o dată, iar starea trece mai departe: nimic nu se schimbă
                z = self.ramura_inv(self.radacina(d + "/z", False), sha, nou); self.preda(z, b, t + 60); self.assertLessEqual(inv[0], schimb.ore_invalidate(b / "rezultate_precipitatii")["2026122412"][0]); self.assertEqual(f.exists(), dreapta)

    def test_confirmarea_verifica_ordinea(self):
        """confirmarea refuză o copie care are toate exemplarele, dar o invalidare mai veche"""
        self.activ = open(self.p, "rb").read(); sha = hashlib.sha256(self.activ).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            a, b = (self.ramura_inv(self.radacina(d + "/" + n, False), sha, [("inv", h)]) / "rezultate_precipitatii" for n, h in (("a", "12:00:00"), ("b", "10:00:00"))); n = "ora_2026122412_%s.npz" % sha[:12]; shutil.copy(a / "carantina" / (n + ".json"), b / "carantina" / "copie.json")
            with self.assertRaisesRegex(OSError, "mai veche"):
                schimb.confirma_carantina(a, b)
            schimb.pastreaza_carantina(a, b); schimb.confirma_carantina(a, b)

    def test_ambele_nevalabile(self):
        """nicio parte nu are fișă valabilă: rămân ambele perechi, restaurarea refuză"""
        self.sterge(self.r(11)); n = self.car()[0]; f = n + ".json"
        with tempfile.TemporaryDirectory() as d:
            a, b = self.radacina(d + "/a", True), self.radacina(d + "/b", True); [(x / "rezultate_precipitatii" / "carantina" / f).write_bytes(k) for x, k in ((a, b"{a"), (b, b"{b"))]
            self.assertTrue(self.preda(a, b, time.time())); F = self.fisiere(b); self.assertEqual(F[f], b"{a"); self.assertIn(b"{b", F.values()); self.assertEqual(len(F), 4)
            with mock.patch.object(o, "RES_DIR", str(b / "rezultate_precipitatii")), self.assertRaises(ValueError):
                o.restaureaza_analiza("2026122412")

    def test_stare_pierduta_apoi_set_bun(self):
        """starea rulării s-a pierdut (cache golit), dar setul de produse are carantina: se recapătă; invers, starea o păstrează (testul de mai sus)"""
        self.sterge(self.r(11))
        with tempfile.TemporaryDirectory() as d:
            a, b = self.radacina(d + "/a", True), Path(d + "/gol"); b.mkdir(); C = self.fisiere(a); self.assertTrue(self.preda(a, b, time.time())); self.assertEqual(self.fisiere(b), C)

    def test_revenire_la_main(self):
        """codul de pe main (fără pastreaza_carantina) predă dosarul întreg, deci carantina trece neatinsă printr-o rulare cu codul vechi"""
        self.sterge(self.r(11))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(schimb, "pastreaza_carantina", lambda *a: None):
            a, b = self.radacina(d + "/a", True), self.radacina(d + "/b", False); C = self.fisiere(a); self.assertTrue(self.preda(a, b, time.time())); self.assertEqual(self.fisiere(b), C)

    def test_eroare_la_pastrare_opreste_inlocuirea(self):
        """dacă exemplarele nu pot fi copiate, dosarul vechi nu este șters"""
        self.sterge(self.r(11))
        with tempfile.TemporaryDirectory() as d:
            v, b = self.radacina(d + "/v", False), self.radacina(d + "/b", True); C = self.fisiere(b)
            t = time.time()
            with mock.patch.object(schimb.shutil, "copy2", side_effect=OSError(28, "disc plin")):
                self.assertFalse(self.preda(v, b, t))
            self.assertEqual(self.fisiere(b), C); self.assertTrue((b / "_produse" / "complet").is_file(), "setul rămâne pe disc")
            with mock.patch.object(schimb.time, "time", lambda: t):
                self.assertTrue(schimb.apply_products(b)); self.assertEqual(self.fisiere(b), C)

    def singura(self, d, fara_rez=False):
        """pachet cu singurul exemplar al unei analize din carantină și unul incert; starea `b` nu le are"""
        self.sterge(self.r(11)); a, b = self.radacina(d + "/a", True), Path(d + "/b"); self.radacina(b, False); (a / "drumuri").mkdir(); (a / "drumuri" / "index.js").write_text("vechi"); (b / "drumuri").mkdir(); (b / "drumuri" / "index.js").write_text("actual")
        q = a / "rezultate_precipitatii" / "carantina"; (q / "ora_2026122410_0123456789ab.npz").write_bytes(b"fara fisa"); C = self.fisiere(a); self.assertEqual(len(C), 3); schimb.stage(a); shutil.move(a / "_produse", b / "_produse")
        if fara_rez:
            shutil.rmtree(b / "rezultate_precipitatii")
        return b, C

    def restaurabila(self, b):
        with mock.patch.object(o, "RES_DIR", str(b / "rezultate_precipitatii")):
            x = o.restaureaza_analiza("2026122412"); self.assertEqual(hashlib.sha256(open(x, "rb").read()).hexdigest()[:12], [n for n in self.fisiere(b) if n.startswith("ora_2026122412")][0][15:27])

    def test_pachet_respins_cu_singurul_exemplar(self):
        """B38-4 (1): set expirat, cu marcaj gol, corupt, lipsă, mai vechi decât ultimul preluat sau din viitor: carantina trece în stare, produsele nu"""
        t = time.time(); cazuri = {"expirat": "%.0f" % (t - 7 * 3600), "gol": "", "corupt": "abc", "nan": "nan", "fără marcaj": None, "mai vechi decât ultimul": "%.0f" % (t - 600), "din viitor": "%.0f" % (t + 9e4)}
        for fara_rez in (False, True):
            for nume, m in cazuri.items():
                with self.subTest(nume, fara_rez=fara_rez), tempfile.TemporaryDirectory() as d:
                    self.analiza(np.full(40, 2.0)); b, C = self.singura(d, fara_rez); f = b / "_produse" / "complet"; f.write_text(m) if m is not None else f.unlink()
                    if nume.startswith("mai vechi"):
                        (b / "radar_cache" / "_produse_aplicat.txt").write_text("%.0f" % t)
                    self.assertFalse(schimb.apply_products(b)); self.assertEqual(self.fisiere(b), C); self.assertEqual((b / "drumuri" / "index.js").read_text(), "actual"); self.assertFalse(list((b / "rezultate_precipitatii").glob("ora_*")), "nimic activ")
                    self.assertEqual((b / "_produse").exists(), m is None); self.assertFalse(schimb.apply_products(b)); self.assertEqual(self.fisiere(b), C); self.restaurabila(b)

    def test_reimpachetare_cu_singurul_exemplar(self):
        """B38-4 (2): stage peste un set nepreluat. Cu dosarul analizelor în stare, carantina intră în el; fără dosar, merge separat și la preluare nu înlocuiește
           analizele celui care preia"""
        for fara_rez in (False, True):
            with self.subTest(fara_rez=fara_rez), tempfile.TemporaryDirectory() as d:
                self.analiza(np.full(40, 2.0)); b, C = self.singura(d, fara_rez); schimb.stage(b); x = b / "_produse" / ("carantina_salvata" if fara_rez else "rezultate_precipitatii") / "carantina"; self.assertEqual({y.name: y.read_bytes() for y in x.iterdir()}, C)
                self.assertEqual((b / "_produse" / "rezultate_precipitatii").exists(), not fara_rez); schimb.stage(b); c = self.radacina(d + "/c", False); (c / "rezultate_precipitatii" / "zi_2026-12-24.npz").write_bytes(b"zi c"); shutil.move(b / "_produse", c / "_produse")
                self.assertTrue(schimb.apply_products(c)); self.assertEqual(self.fisiere(c), C); self.assertEqual((c / "rezultate_precipitatii" / "zi_2026-12-24.npz").read_bytes(), b"zi c", "a doua împachetare nu mai are analizele; cele ale stării rămân"); self.assertFalse((c / "_produse" / "carantina_salvata").exists()); self.restaurabila(c)

    def test_erori_si_intreruperi_la_schimb(self):
        """fiecare operație de disc, pe rând, dă eroare (disc plin) sau întrerupe procesul, la respingere, reîmpachetare și preluare peste o stare cu carantina ei.
           După fiecare, toate exemplarele există pe disc; după reluare sunt toate la locul lor, iar celelalte analize rămân"""
        for fel in ("respins", "reîmpachetat", "preluat"):
            for exc in (OSError(28, "disc plin"), KeyboardInterrupt()):
                k = 0
                while True:
                    k += 1
                    with self.subTest(fel=fel, eroare=type(exc).__name__, k=k), tempfile.TemporaryDirectory() as d:
                        self.analiza(np.full(40, 2.0)); b, C = self.singura(d); m = b / "rezultate_precipitatii" / "carantina"; m.mkdir(); (m / "ora_2026122409_ba9876543210.npz").write_bytes(b"al starii"); C = {**C, "ora_2026122409_ba9876543210.npz": b"al starii"}
                        if fel == "respins":
                            (b / "_produse" / "complet").write_text("1")
                        fa = lambda: schimb.stage(b) if fel == "reîmpachetat" else schimb.apply_products(b); nr = [0]

                        def rupt(g):
                            def h(*a, **kw):
                                nr[0] += 1
                                if nr[0] == k:
                                    if g is R["rmtree"]:                       # ștergerea întreruptă la jumătate
                                        x = sorted(y for y in Path(a[0]).rglob("*") if y.is_file()); [y.unlink() for y in x[: len(x) // 2 + 1]]
                                    raise exc
                                return g(*a, **kw)
                            return h
                        R = {"rmtree": shutil.rmtree, "copy2": shutil.copy2}; PR = {"replace": Path.replace, "rename": Path.rename}
                        try:
                            with mock.patch.object(schimb.shutil, "rmtree", rupt(R["rmtree"])), mock.patch.object(schimb.shutil, "copy2", rupt(R["copy2"])), mock.patch.object(Path, "replace", rupt(PR["replace"])), mock.patch.object(Path, "rename", rupt(PR["rename"])):
                                fa()
                        except (OSError, KeyboardInterrupt):
                            pass
                        pe_disc = {x.read_bytes() for x in b.rglob("*") if x.is_file()}; self.assertLessEqual(set(C.values()), pe_disc, "exemplar pierdut")
                        if nr[0] < k:
                            break
                        fa(); r = b / "_produse" if fel == "reîmpachetat" else b; F = self.fisiere(r); s = r / "carantina_salvata" / "carantina"; F.update({x.name: x.read_bytes() for x in s.iterdir()} if s.is_dir() else {})
                        self.assertLessEqual(set(C.items()), set(F.items())); self.assertTrue(s.is_dir() or (r / "rezultate_precipitatii" / "zi_2026-12-24.npz").exists()); self.assertFalse([x for x in b.rglob("*") if x.name.endswith((".inlocuit", ".gata"))])
                    if nr[0] < k:
                        break
                self.assertGreater(k, 4)

    def test_analiza_invalidata_reaparuta(self):
        """B38-3: un set construit dintr-o stare de dinaintea invalidării aduce din nou analiza activă. Radarul nu o folosește; o analiză nouă, din perechi
           revenite, da, și rămâne la schimburile următoare, chiar dacă are același conținut ca cea invalidată"""
        def radar(r):
            import radar_galati as g
            with mock.patch.object(g, "RES", str(r / "rezultate_precipitatii")):
                return g.adjust_hour_1km(np.full(g.GLAT.shape, 1.0, np.float32), "2026122412")[1]
        t = time.time(); f = "ora_2026122412.npz"; activ = open(self.p, "rb").read()
        with tempfile.TemporaryDirectory() as d:
            x = lambda n, car=False: self.radacina("%s/%s" % (d, n), car); vechi = x("v"); (vechi / "rezultate_precipitatii" / f).write_bytes(activ); self.assertIsNotNone(radar(vechi)); alta = x("w"); np.savez(d + "/alta.npz", **{**dict(np.load(self.p)), "sig": np.array("alta versiune, tot dinainte")}); shutil.copy(d + "/alta.npz", alta / "rezultate_precipitatii" / f)
            self.sterge(self.r(11)); b = x("b", True); C = self.fisiere(b); self.assertTrue(self.preda(vechi, b, t)); self.assertIsNone(radar(b)); self.assertFalse((b / "rezultate_precipitatii" / f).exists()); self.assertEqual(self.fisiere(b), C)
            self.assertTrue(self.preda(alta, b, t + 10)); self.assertIsNone(radar(b)); self.assertIn(open(d + "/alta.npz", "rb").read(), self.fisiere(b).values(), "și cealaltă versiune se păstrează")
            # activă în starea radarului, invalidată într-un set respins
            s = x("s"); (s / "rezultate_precipitatii" / f).write_bytes(activ); shutil.copytree(b, d + "/b2"); schimb.stage(Path(d + "/b2")); shutil.move(d + "/b2/_produse", s / "_produse"); (s / "_produse" / "complet").write_text("1"); self.assertFalse(schimb.apply_products(s)); self.assertIsNone(radar(s)); self.assertEqual(self.fisiere(s), self.fisiere(b))
            # perechile revin: hourly_qpe recalculează; aceeași analiză, octet cu octet, este acum valabilă și trece prin două schimburi
            shutil.rmtree(self.d); shutil.copytree(b / "rezultate_precipitatii", self.d); self.analiza(np.full(40, .5)); self.assertTrue(os.path.exists(self.p)); c = x("c"); shutil.rmtree(c / "rezultate_precipitatii"); shutil.copytree(self.d, c / "rezultate_precipitatii"); e = x("e"); self.assertTrue(self.preda(c, e, t + 20)); self.assertIsNotNone(radar(e)); g = x("g"); self.assertTrue(self.preda(e, g, t + 30)); self.assertIsNotNone(radar(g))
            # o stare mai veche, cu analiza invalidată, nu o poate folosi nici acum, iar carantina rămâne întreagă
            z = x("z"); shutil.copy(d + "/alta.npz", z / "rezultate_precipitatii" / f); self.assertTrue(self.preda(z, g, t + 40)); self.assertIsNone(radar(g)); self.assertLessEqual(set(C.items()), set(self.fisiere(g).items()))

    def test_procese_distincte(self):
        """trei procese Python separate, fiecare cu dosarul lui: carantină și predare; preluare peste o stare veche; restaurare și citire de către radar"""
        r0 = self.radar(); self.sterge(self.r(11)); aici = os.path.dirname(os.path.abspath(o.__file__)); py = lambda c, *a: subprocess.run([sys.executable, "-c", c, *map(str, a)], capture_output=True, text=True, cwd=aici)
        with tempfile.TemporaryDirectory() as d:
            a, v, b = self.radacina(d + "/a", True), self.radacina(d + "/v", False), self.radacina(d + "/b", False); P = "import schimb,sys,shutil; schimb.stage(sys.argv[1]); shutil.rmtree(sys.argv[2]+'/_produse',ignore_errors=True); shutil.move(sys.argv[1]+'/_produse',sys.argv[2]+'/_produse'); assert schimb.apply_products(sys.argv[2])"
            for x in (a, v):
                z = py(P, x, b); self.assertEqual(z.returncode, 0, z.stderr)
            z = py("import obs_harti as o,sys; o.RES_DIR=sys.argv[1]; o.restaureaza_analiza('2026122412')", b / "rezultate_precipitatii"); self.assertEqual(z.returncode, 0, z.stderr); shutil.copy(b / "rezultate_precipitatii" / "ora_2026122412.npz", self.p); self.assertEqual(self.radar(), r0)


if __name__ == "__main__":
    unittest.main()
