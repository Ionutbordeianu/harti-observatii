"""Regulile fluxurilor de cercetare: numai citire, un singur grup de concurență, cel mult 2 lucrări în paralel, termen la fiecare lucrare, fără publicare."""
import glob, itertools, os, re, unittest, yaml
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows")
PROD = {"actualizare.yml", "control-radar.yml", "imgw.yml", "test_ceata.yml", "test_meteograma_ui.yml", "verificare_boris.yml", "verificare_satelit.yml"}
COMENTARII = {"corespondenta_gemini.yml"}      # singura excepție, cerută de proprietar la 01.01.2027: scrie numai comentarii în PR; niciun drept asupra codului
def paralel(J):
    """cel mai mare număr de lucrări care pot rula deodată: matricea cu max-parallel, plus lucrările care nu se așteaptă una pe alta"""
    n = lambda k: [J[k]["needs"]] if isinstance(J[k].get("needs"), str) else J[k].get("needs") or []; A = {}
    def inainte(k): A.setdefault(k, set(n(k)).union(*map(inainte, n(k)))); return A[k]
    [inainte(k) for k in J]; p = lambda k: (J[k].get("strategy") or {}).get("max-parallel", 99) if "matrix" in (J[k].get("strategy") or {}) else 1
    return max(sum(map(p, c)) for r in range(1, len(J) + 1) for c in itertools.combinations(J, r) if all(a not in A[b] and b not in A[a] for a, b in itertools.combinations(c, 2)))
class T(unittest.TestCase):
    def test_reguli(s):
        F = [f for f in sorted(glob.glob(D + "/*.yml")) if os.path.basename(f) not in PROD]; s.assertGreaterEqual(len(F), 44)
        for f in F:
            t = open(f, encoding="utf8").read(); d = yaml.safe_load(t)
            with s.subTest(os.path.basename(f)):
                s.assertTrue(set(d["permissions"].values()) <= {"read"}); s.assertEqual(d["concurrency"], {"group": "cercetare", "queue": "max", "cancel-in-progress": False}); s.assertNotIn("--publica", t); s.assertNotIn("git push", t); s.assertLessEqual(paralel(d["jobs"]), 2)
                s.assertNotIn("GH_TOKEN", d.get("env") or {})
                for k, j in d["jobs"].items():
                    s.assertIn("timeout-minutes", j, k); s.assertEqual(j.get("permissions"), {"contents": "read", "pull-requests": "write", "issues": "write"} if os.path.basename(f) in COMENTARII else None); s.assertNotIn("GH_TOKEN", j.get("env") or {}, k)
                    for q in j["steps"]: r = q.get("run") or ""; s.assertFalse((q.get("env") or {}).get("GH_TOKEN") and re.search(r"(?<!GH_TOKEN )pip install", r), "pip vede jetonul: " + k)
    def test_masura_paralelismului(s):
        s.assertEqual(paralel({"a": {}, "b": {}, "c": {}}), 3); s.assertEqual(paralel({"a": {"strategy": {"matrix": 1, "max-parallel": 2}}, "b": {}}), 3); s.assertEqual(paralel({"a": {"strategy": {"matrix": 1, "max-parallel": 2}}, "b": {"needs": "a"}}), 2); s.assertEqual(paralel({"a": {"strategy": {"matrix": 1}}}), 99)
if __name__ == "__main__": unittest.main()
