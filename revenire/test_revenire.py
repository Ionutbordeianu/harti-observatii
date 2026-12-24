"""Revenirea la codul dinainte de pasul 1: nimic numărat de două ori, nimic în așteptare pierdut. Rulare: python -m pytest revenire/test_revenire.py"""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

AICI = os.path.dirname(os.path.abspath(__file__)); RAD = os.path.dirname(AICI)
sys.path[:0] = [RAD, AICI]


def modul(nume, cale):
    s = importlib.util.spec_from_file_location(nume, cale); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


nou = modul("ev_nou", os.path.join(RAD, "evaluare.py")); vechi = modul("ev_vechi", os.path.join(AICI, "evaluare.py")); rv = modul("rev", os.path.join(AICI, "revenire_evaluare.py"))
ST = list("abcdef"); H0 = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); COL = {"W": 0, "G": 1, "T": 2, "P": 4}
cheie = lambda x: nou.hkey(H0 + timedelta(hours=x))


class Revenire(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name
        for m in (nou, vechi):
            for x in (mock.patch.object(m, "ED", self.d), mock.patch.object(m, "copie_lim", lambda: 0)):
                x.start(); self.addCleanup(x.stop)
        self.D, self.H = {}, {}

    def salveaza(self, ore, ids=ST, issue="2026122400_001", val=1.0):
        V = {v: np.full((len(ore), len(ids)), val) for v in nou.VARS}
        nou.save_pending("modele", "ICON", issue, list(ids), [nou.ep_h(H0) + x for x in ore], [20 + x for x in ore], V, [1] * len(ore))

    def obs(self, ore, fara=(), ids=ST):
        return {i: {cheie(x): [None if v in fara else 1.0 for v in "WGT"] + [0.0, None if "P" in fara else 1.0, None, None, None, None] for x in ore} for i in ids}

    def n(self):
        t = dict.fromkeys(nou.VARS, 0)
        for z in self.D.values():
            for k, a in z.items():
                t[k.split("|")[2]] += a[0]
        return [t[v] for v in nou.VARS]

    def fis(self):
        return sorted(x for x in os.listdir(self.d) if x.startswith("p_"))

    def test_partial_apoi_revenire(self):
        self.salveaza([-4, -3, 2]); nou.verify(self.obs([-4, -3], "GP"), self.D, self.H); self.assertEqual(self.n(), [12, 12, 0, 0])
        self.assertEqual(rv.converteste(self.d), 1); vechi.verify(self.obs([-4, -3]), self.D, self.H); self.assertEqual(self.n(), [12] * 4)
        vechi.verify(self.obs([-4, -3]), self.D, self.H); self.assertEqual(self.n(), [12] * 4); self.assertEqual(len(self.fis()), 1)      # ora +2 așteaptă

    def test_fara_conversie_s_ar_dubla(self):         # dovada că procedura e necesară
        self.salveaza([-4]); nou.verify(self.obs([-4], "GP"), self.D, self.H); vechi.verify(self.obs([-4]), self.D, self.H); self.assertEqual(self.n(), [12, 12, 6, 6])

    def test_rulari_incheiate_reintroduse(self):
        self.salveaza([-4]); nou.verify(self.obs([-4]), self.D, self.H); self.assertEqual(self.fis(), [])
        self.salveaza([-4, -3], ST[::-1], "2026122400_016"); self.salveaza([-3], issue="2026122400_017"); rv.converteste(self.d); self.assertEqual(len(self.fis()), 1)
        vechi.verify(self.obs([-4, -3]), self.D, self.H); self.assertEqual(self.n(), [12] * 4); self.assertEqual(self.fis(), [])

    def test_evidenta_pierduta(self):
        self.salveaza([-4]); nou.verify(self.obs([-4]), self.D, self.H); self.salveaza([-4, 1])
        for nm in rv.EVID:
            os.remove(os.path.join(self.d, nm))
        rv.converteste(self.d); vechi.verify(self.obs([-4]), self.D, self.H); self.assertEqual(self.n(), [6] * 4); self.assertEqual(len(self.fis()), 1)

    def test_o_singura_data(self):
        self.salveaza([-4]); self.assertEqual(rv.converteste(self.d), 0)       # stare fără semnul pasului 1: neatinsă
        nou.verify(self.obs([-4], "P"), self.D, self.H); self.assertEqual((rv.converteste(self.d), rv.converteste(self.d)), (1, 0))
        self.assertFalse([x for x in os.listdir(self.d) if "evid" in x or "tranz" in x])

    def test_inapoi_la_pasul_1(self):
        """revenire, o evaluare cu codul vechi, apoi din nou pasul 1"""
        self.salveaza([-5, -4, -3]); nou.verify(self.obs([-5], "P"), self.D, self.H); rv.converteste(self.d)
        vechi.verify(self.obs([-5, -4]), self.D, self.H); nou.evid_porneste(); nou.verify(self.obs([-5, -4, -3]), self.D, self.H); self.assertEqual(self.n(), [18] * 4)

    def test_oprire_la_orice_pas(self):
        reale = {(os, "replace"): os.replace, (os, "remove"): os.remove, (np, "savez_compressed"): np.savez_compressed}
        for pas in range(1, 40):
            for x in os.listdir(self.d):
                q = os.path.join(self.d, x); shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
            self.D, self.H = {}, {}
            self.salveaza([-5, -4]); nou.verify(self.obs([-5, -4], "P"), self.D, self.H); self.salveaza([-4, -3], ST[::-1], "2026122400_016")
            self.salveaza([-4], issue="2026122406_016"); nou_ = [0]
            self.salveaza([-3], issue="2026122412_017")

            def f(r):
                def g(*a, **k):
                    nou_[0] += 1
                    if nou_[0] == pas:
                        raise KeyboardInterrupt
                    return r(*a, **k)
                return g
            ps = [mock.patch.object(m, n, f(r)) for (m, n), r in reale.items()]
            for x in ps:
                x.start()
            try:
                rv.converteste(self.d); oprit = False
            except KeyboardInterrupt:
                oprit = True
            finally:
                for x in ps:
                    x.stop()
            rv.converteste(self.d); vechi.verify(self.obs([-5, -4, -3]), self.D, self.H); self.assertEqual(self.n(), [30] * 4, pas); self.assertEqual(self.fis(), [])
            if not oprit:
                break
        self.assertFalse(oprit); self.assertGreater(pas, 8)

    def test_la_intamplare(self):
        rng = np.random.default_rng(4)
        for _ in range(60):
            for x in os.listdir(self.d):
                os.remove(os.path.join(self.d, x))
            self.D, self.H = {}, {}; per = set(); ORE = [-7, -6, -5, -4, -3]; plin = self.obs(ORE)
            for _ in range(8):
                r, ids, ore = "20261224%02d" % rng.choice([0, 12]), rng.permutation(ST)[:rng.integers(1, 7)].tolist(), sorted(rng.permutation(ORE)[:rng.integers(1, 5)].tolist())
                self.salveaza(ore, ids, "%s_%03d" % (r, 20 + ore[0])); per |= {(r, x, i) for x in ore for i in ids}
                if rng.random() < .6:
                    S = {i: {h: [x if rng.random() < .5 else None for x in a] for h, a in q.items()} for i, q in plin.items()}
                    nou.verify(S, self.D, self.H)
            nou.verify({}, self.D, self.H); rv.converteste(self.d); vechi.verify(plin, self.D, self.H); self.assertEqual(self.n(), [len(per)] * 4)


if __name__ == "__main__":
    unittest.main()
