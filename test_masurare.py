"""cloud_obs.run: durata, memoria de vârf și locul blocajului, pe procese reale."""
import os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
H = Path(__file__).resolve().parent
class T(unittest.TestCase):
    def go(s, cod, lim=60):
        with tempfile.TemporaryDirectory() as d:
            for f in ("cloud_obs.py", "publicare.py", "schimb.py"): (Path(d) / f).write_bytes((H / f).read_bytes())
            (Path(d) / "cloud_patch.py").write_text(""); (Path(d) / "_stare_ok.txt").write_text("1"); (Path(d) / "etapa.py").write_text(cod, encoding="utf-8")
            t = (Path(d) / "cloud_obs.py").read_text(encoding="utf-8"); t = t[:t.index("def due(")] + "\nprint('COD', run('etapa.py', %r, 'x'), erori)\n" % lim; (Path(d) / "cloud_obs.py").write_text(t, encoding="utf-8")
            a = time.time(); p = subprocess.run([sys.executable, "cloud_obs.py", "radar"], cwd=d, env={**os.environ, "GITHUB_ACTIONS": "false", "GITHUB_REPOSITORY": "t/t", "GH_TOKEN": "x"}, capture_output=True, text=True); return p.stdout + p.stderr, time.time() - a
    def test_bun(s): o, _ = s.go("import sys, time; assert sys.argv[1] == 'x'; b = bytearray(150_000_000); time.sleep(1.2)"); s.assertIn("COD 0 []", o); m = int(o.split("memorie de vârf ")[1].split(" MB")[0]); s.assertTrue(150 <= m < 400, m)
    def test_eroarea_se_transmite(s): o, _ = s.go("raise SystemExit(3)"); s.assertIn("COD 3 ['etapa.py']", o)
    def test_blocajul_isi_arata_locul(s):
        o, t = s.go("import time\ndef aici_m_am_blocat():\n    time.sleep(100)\naici_m_am_blocat()\n", 17); s.assertIn("aici_m_am_blocat", o); s.assertIn("oprit după 17 s", o); s.assertIn("COD -9 ['etapa.py']", o); s.assertLess(t, 30)
if __name__ == "__main__": unittest.main()
