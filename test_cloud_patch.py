"""Reîncercarea publicării când GitHub nu vede încă un fișier abia trimis, fără rețea."""
import io
import json
import unittest
import urllib.error
import urllib.request
from unittest import mock

import cloud_patch as c

BLOB = '{"message":"tree.sha 0a2370fb0bf96e12fc9c96264661d830a135db6e is not a valid blob","status":"422"}'
TREE = '{"message":"base_tree is not a valid tree oid","status":"422"}'


class Reincercare(unittest.TestCase):
    def trimite(self, raspunsuri, n=3):
        """publică un arbore de n intrări; raspunsuri: None = reușită, altfel (codul, textul erorii)"""
        self.cereri, self.pauze, R = [], [], iter(raspunsuri)

        def orig(req, timeout=0):
            self.cereri.append(json.loads(req.data)); x = next(R)
            if x:
                raise urllib.error.HTTPError(req.full_url, x[0], "eroare", {}, io.BytesIO(x[1].encode()))
            r = io.BytesIO(b'{"sha": "s%d"}' % len(self.cereri)); r.headers = {}; r.url = req.full_url; return r
        q = urllib.request.Request("https://api.github.com/repos/a/b/git/trees", data=json.dumps({"tree": [{"path": str(i)} for i in range(n)]}).encode(), method="POST")
        with mock.patch.object(c, "_orig", orig), mock.patch.object(c.time, "sleep", self.pauze.append):
            with c.urlopen(q) as r:
                return json.loads(r.read())["sha"]

    def test_eroarea_trecatoare_se_reia(self):
        for e in (BLOB, TREE):
            self.assertEqual(self.trimite([(422, e), (422, e), None]), "s3"); self.assertEqual(self.pauze, [5, 10]); self.assertTrue(all(x == self.cereri[0] for x in self.cereri))

    def test_arborele_pe_bucati_continua_de_unde_a_ramas(self):
        self.assertEqual(self.trimite([None, (422, TREE), None, None], 250), "s4"); self.assertEqual([x.get("base_tree") for x in self.cereri], [None, "s1", "s1", "s3"])

    def test_eroarea_care_ramane_opreste_publicarea(self):
        with self.assertRaises(urllib.error.HTTPError) as x:
            self.trimite([(422, BLOB)] * 5)
        self.assertEqual((x.exception.code, len(self.cereri), sum(self.pauze)), (422, 5, 50)); self.assertIn("not a valid blob", x.exception.read().decode())

    def test_alte_erori_422_nu_se_reiau(self):
        with self.assertRaises(urllib.error.HTTPError) as x:
            self.trimite([(422, '{"message":"tree.path contains a malformed path component"}')])
        self.assertEqual((len(self.cereri), self.pauze), (1, [])); self.assertIn("malformed", x.exception.read().decode())


if __name__ == "__main__":
    unittest.main()
