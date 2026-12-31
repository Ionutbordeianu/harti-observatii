"""cloud_obs.py rulat real, cu scripturi meteo înlocuite: cele două fluxuri, fără rețea."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIE = "import os,sys\nfrom pathlib import Path\ndef w(p,t):\n p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t)\n"


class Fluxuri(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for f in ("cloud_obs.py", "schimb.py", "publicare.py"):
            shutil.copy(HERE / f, self.d)
        self.put("cloud_patch.py", "")
        self.put("_stare_ok.txt", "1"); self.put("radar/cod.js", "cod"); self.put("radar/galati.js", "vechi")
        self.put("radar_cache/audit/galati.json", "jurnal")
        self.put("radar_galati.py", SCRIE + "def refresh_stations(n): w('arhiva_orara.json','stații noi')\n"
                 "if __name__=='__main__':\n assert os.environ['RADAR_SEPARAT']=='1' and '--publica' in sys.argv\n"
                 " w('publicat.txt', Path('drumuri/index.js').read_text() if Path('drumuri/index.js').exists() else 'fără')\n")
        self.put("avertizari.py", SCRIE + "w('radar/avertizari.js','a')")
        self.put("drumuri.py", SCRIE + "w('drumuri/index.js','drum nou'); w('drumuri_date/tara/ploaie_flux_tara.npz','x')")
        self.put("evaluare.py", SCRIE + "w('drumuri_date/evaluare_pagina/index.js','e')")
        self.put("instabilitate.py", SCRIE + "w('radar_cache/inst_pagina/index.js','i')")
        self.put("obs_harti.py", SCRIE + "assert 'RADAR_SEPARAT' not in os.environ\nw('data/meta.js','m'); w('radar_ore2/procesate.json','p')")
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=self.d, check=True, capture_output=True)
        git("init", "-q"); git("add", "radar/cod.js"); git("commit", "-qm", "t")

    def put(self, p, t):
        p = self.d / p; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(t, encoding="utf-8")

    def go(self, mode):
        env = dict(os.environ, GITHUB_REPOSITORY="t/t", GH_TOKEN="x", GITHUB_ACTIONS="false")
        return subprocess.run([sys.executable, "cloud_obs.py", mode], cwd=self.d, env=env, capture_output=True, text=True)

    def test_predare(self):
        r = self.go("drumuri"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.d / "_produse/drumuri/index.js").read_text(), "drum nou")
        self.assertFalse((self.d / "_produse/data/meta.js").exists())
        r = self.go("produse"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.d / "_produse/complet").exists())
        self.assertFalse((self.d / "publicat.txt").exists())             # produsele nu publică radarul
        self.assertFalse((self.d / "_produse/radar_cache/audit").exists())
        r = self.go("radar"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.d / "publicat.txt").read_text(), "drum nou")
        self.assertEqual((self.d / "radar_ore2/procesate.json").read_text(), "p")
        self.assertEqual((self.d / "arhiva_orara.json").read_text(encoding="utf-8"), "stații noi")
        self.assertEqual((self.d / "radar_cache/audit/galati.json").read_text(), "jurnal")
        self.assertFalse((self.d / "radar/galati.js").exists())

    def test_etapa_esuata(self):
        self.put("obs_harti.py", "raise SystemExit(1)")
        self.assertEqual(self.go("drumuri").returncode, 0)
        self.assertEqual(self.go("produse").returncode, 1)
        self.assertEqual(self.go("radar").returncode, 0)                 # drumurile ajung totuși pe site
        self.assertEqual((self.d / "publicat.txt").read_text(), "drum nou")

    def test_radar_esuat(self):
        self.put("radar_galati.py", "raise SystemExit(1)")
        self.assertEqual(self.go("radar").returncode, 1)


if __name__ == "__main__":
    unittest.main()
