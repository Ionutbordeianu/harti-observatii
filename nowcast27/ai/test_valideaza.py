import json, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import valideaza as v
Z = "2026-07-22"
class Q(dict): files = property(lambda s: list(s))
def set_(lipsa=(), **k):
    q = Q(meta=np.array(json.dumps({"membri": 10, "pasi": 12, "sha256": "a", "fara_intrari": list(lipsa), **k})))
    for e in v.emiteri(Z):
        if e not in lipsa: q[e + "_medie"] = np.zeros((12, 4, 6), np.uint16); q[e + "_prob"] = np.zeros((4, 3, 2, 3), np.uint8)
    return q
V = lambda q: v.verifica(q, Z, 10, 12, 5, ("medie", "prob"), (4, 6))[0]; E0 = v.emiteri(Z)[0]
class T(unittest.TestCase):
    def test_bun(s): s.assertEqual(V(set_()), []); s.assertEqual(V(set_(lipsa=[E0])), [])
    def test_toate_lipsa_nu_este_o_intrare(s): s.assertTrue(any("nicio emitere" in x for x in V(set_(lipsa=v.emiteri(Z)))))
    def test_ponderi(s): s.assertIn("ponderi", v.verifica(set_(), Z, 10, 12, 5, ("medie", "prob"), (4, 6), "b")[0][0])
    def test_membri(s): s.assertIn("membri 9", V(set_(membri=9))[0])
    def test_probabilitate_peste_membri(s): q = set_(); q[E0 + "_prob"][0, 0, 0, 0] = 11; s.assertIn("în afara", V(q)[0]); q[E0 + "_prob"] = q[E0 + "_prob"].astype(np.int16); q[E0 + "_prob"][:] = 0; q[E0 + "_prob"][0, 0, 0, 0] = -1; s.assertTrue(any("în afara" in x for x in V(q)))
    def test_probabilitate_creste_cu_pragul(s): q = set_(); q[E0 + "_prob"][0, 2, 0, 0] = 3; s.assertIn("crește cu pragul", V(q)[0])
    def test_lipsa_nedeclarata(s): q = set_(); del q[E0 + "_medie"], q[E0 + "_prob"]; s.assertIn("nedeclarate", V(q)[0])
    def test_produs_lipsa_la_o_emitere(s): q = set_(); del q[E0 + "_prob"]; s.assertIn("lipsește", V(q)[0])
    def test_marcajul_de_lipsa(s): q = set_(); q[E0 + "_medie"][0, 0, 0] = 65535; s.assertIn("marcaj", V(q)[0]); q = set_(); q[E0 + "_medie"][0, 0, 0] = 60000; s.assertIn("infinit", V(q)[0])
    def test_taiata_numai_daca_este_declarata(s): q = set_(); q[E0 + "_medie"][0, 0, 0] = 60000; f = lambda t: v.verifica(q, Z, 10, 12, 5, ("medie", "prob"), (4, 6), taiate=t)[0]; s.assertEqual(f([E0]), []); s.assertTrue(f([v.emiteri(Z)[1]]))
    def test_probabilitate_fractionara(s): q = set_(); q[E0 + "_prob"] = q[E0 + "_prob"].astype(float); s.assertIn("formă", V(q)[0])
if __name__ == "__main__": unittest.main()
