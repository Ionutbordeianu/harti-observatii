"""Regulile fluxurilor de cercetare: numai citire, un singur grup de concurență, cel mult 2 lucrări în paralel, termen la fiecare lucrare, fără publicare."""
import glob, os, unittest, yaml
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows")
class T(unittest.TestCase):
    def test_reguli(s):
        F = sorted(glob.glob(D + "/nowcast27_*.yml")); s.assertGreater(len(F), 40)
        for f in F:
            t = open(f, encoding="utf8").read(); d = yaml.safe_load(t)
            with s.subTest(os.path.basename(f)):
                s.assertTrue(set(d["permissions"].values()) <= {"read"}); s.assertEqual(d["concurrency"], {"group": "cercetare", "cancel-in-progress": False}); s.assertNotIn("--publica", t); s.assertNotIn("git push", t)
                for k, j in d["jobs"].items(): s.assertIn("timeout-minutes", j, k); s.assertNotIn("permissions", j); m = (j.get("strategy") or {}); s.assertTrue("matrix" not in m or m["max-parallel"] <= 2, k)
if __name__ == "__main__": unittest.main()
