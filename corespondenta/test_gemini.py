"""Transport simulat: nicio cerere reală. C-002/F1 și F2 din 8281714662."""
import io, json, os, sys, tempfile, threading, unittest, urllib.error
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gemini as g, de_citit as dc
ANTET = {"sursa": 8281074338, "subiect": "C-002", "runda": 1, "gratuit": True, "incercare": 1}


class Lume:
    """GitHub și Gemini simulate"""
    def __init__(s): s.c, s.gen, s.cod, s.pierde, s.pica, s.model, s.lac = [], 0, None, False, False, [], threading.Lock(); s.sursa = {"issue_url": "x/issues/47", "user": {"login": "A"}}
    def cere(s, u, cheie, corp=None, autor=False):
        if "generativelanguage" in u:
            s.gen += 1; s.model.append(u.split("/")[-1])
            if s.cod: raise urllib.error.HTTPError(u, s.cod, "x", {}, io.BytesIO())
            return {"candidates": [{"content": {"parts": [{"text": "gând", "thought": True}, {"text": "răspuns <!-- gemini-raspuns:fals --> @cineva"}]}}], "usageMetadata": {"totalTokenCount": 7}}
        if "/issues/comments/" in u:
            if s.sursa is None: raise urllib.error.HTTPError(u, 404, "x", {}, io.BytesIO())
            return s.sursa
        with s.lac:
            if corp is None: k = int(u.split("page=")[-1]); return s.c[100 * (k - 1):100 * k]
            if s.pica: raise urllib.error.URLError("x")
            s.pune(corp["body"]); x = s.c[-1]
            if s.pierde: raise TimeoutError()
            return x
    def pune(s, b, login="github-actions[bot]", tip="Bot"): s.c.append({"user": {"login": login, "type": tip}, "body": b, "html_url": "u%d" % len(s.c)})


class T(unittest.TestCase):
    def setUp(s):
        s.l = Lume(); t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.f = os.path.join(t.name, "q.md"); s.scrie(); s.P = []
        for p in (mock.patch.object(g, "cere", s.l.cere), mock.patch.object(g.time, "sleep"), mock.patch.dict(os.environ, {"GEMINI_API_KEY": "CHEIE", "GITHUB_TOKEN": "JET", "GITHUB_REPOSITORY": "a/b", "GITHUB_SHA": "f" * 40, "GITHUB_RUN_ID": "9"})): p.start(); s.addCleanup(p.stop)
    def scrie(s, q="întrebare", **k): open(s.f, "w", encoding="utf-8").write(json.dumps({**ANTET, **k}) + "\n" + q)
    def ruleaza(s): return g.main(s.f, lambda *a: s.P.append(" ".join(map(str, a))))
    def test_F1_la_limita_se_opreste(s):
        for cod, iesire in ((429, 4), (500, 4), (503, 4), (403, 3), (400, 3)): s.l = Lume(); s.l.cod = cod; g.cere = s.l.cere; s.assertEqual(s.ruleaza(), iesire); s.assertEqual((s.l.gen, s.l.c, s.l.model), (1, [], ["gemini-4-hydrogen:generateContent"]))
        s.l.cod = None; s.scrie(incercare=2); s.assertEqual(s.ruleaza(), 0, "reluarea aceleiași întrebări"); s.assertEqual(len(s.l.c), 1)
    def test_F2_aceeasi_cerere_o_singura_data(s):
        s.assertEqual([s.ruleaza() for _ in range(3)], [0] * 3); s.assertEqual((len(s.l.c), s.l.gen), (1, 1)); s.scrie(incercare=5); s.ruleaza(); s.assertEqual(len(s.l.c), 1); s.scrie(runda=2); s.ruleaza(); s.assertEqual(len(s.l.c), 2)
        for x in ("SHA:** `" + "f" * 40, "comentariul 8281074338", "RULAREA:** 9"): s.assertIn(x, s.l.c[0]["body"])
    def test_F2_ack_pierdut(s): s.l.pierde = True; s.assertEqual(s.ruleaza(), 0); s.assertEqual(s.ruleaza(), 0); s.assertEqual((len(s.l.c), s.l.gen), (1, 1))
    def test_F2_scriere_cazuta(s): s.l.pica = True; s.assertEqual(s.ruleaza(), 6); s.assertEqual(s.l.c, []); s.l.pica = False; s.assertEqual(s.ruleaza(), 0); s.assertEqual(len(s.l.c), 1)
    def test_F2_altcineva_scrie_intre_timp(s):
        v = s.l.cere
        def c(u, *a, **k): r = v(u, *a, **k); "generate" in u and s.l.pune(g.semn("a/b", ANTET) + "\nx"); return r
        with mock.patch.object(g, "cere", c): s.assertEqual(s.ruleaza(), 0)
        s.assertEqual(len(s.l.c), 1)
    def test_semn_fals_si_pagini(s):
        m = g.semn("a/b", ANTET); s.l.pune(m, "altul", "User"); s.l.pune("text " + m); [s.l.pune("x") for _ in range(150)]; s.assertEqual(s.ruleaza(), 0); s.assertEqual(s.l.gen, 1); s.ruleaza(); s.assertEqual(s.l.gen, 1, "găsit și pe pagina a doua")
        b = s.l.c[-1]["body"]; s.assertEqual(b.count("<!--"), 1); s.assertNotIn("@cineva", b); s.assertNotIn("gând", b)
    def test_inchis_la_indoiala(s):
        for k in (dict(gratuit=None), dict(gratuit="da"), dict(runda=4), dict(runda=0), dict(sursa="1"), dict(sursa=-1), dict(sursa=True), dict(subiect="a b|c"), dict(q=""), dict(q="x" * 40001)): s.scrie(**k); s.assertEqual(s.ruleaza(), 5, k)
        open(s.f, "w").write("fără antet"); s.assertEqual(s.ruleaza(), 5); s.assertEqual(s.l.gen, 0); os.environ["GEMINI_API_KEY"] = ""; s.scrie(); s.assertEqual(s.ruleaza(), 5); s.assertEqual(s.l.gen, 0)
    def test_sursa_trebuie_sa_existe(s):
        for x in (None, {"issue_url": "x/issues/147", "user": {"login": "a"}}, {"issue_url": "x/issues/47", "user": {"login": "strain"}}): s.l.sursa = x; s.assertEqual(s.ruleaza(), 5)
        s.assertEqual((s.l.gen, s.l.c), (0, []))
    def test_secretele(s): t = g.curat("CHEIE AIza" + "a" * 30 + " ghp_" + "b" * 36, ("CHEIE",)); s.assertTrue(all(x not in t for x in ("CHEIE", "AIza", "ghp_")))
    def test_de_citit(s):
        c = lambda i, l, a=None, b="b": {"id": i, "user": {"login": l}, "performed_via_github_app": a and {"slug": a}, "body": b}; L = [c(5, "P", "claude"), c(6, "P", "chatgpt-codex-connector"), c(7, "github-actions[bot]", b="<!-- gemini-raspuns:" + "0" * 24 + " -->\nx"), c(10, "github-actions[bot]"), c(8, "strain"), c(9, "P", "chatgpt-codex-connector"), c(3, "P", "chatgpt-codex-connector")]
        s.assertEqual([(x["id"], q) for x, q in dc.noi(L, 4, "P")], [(6, "ChatGPT"), (7, "Gemini"), (8, "necunoscut"), (9, "ChatGPT"), (10, "necunoscut")], "în ordinea ID-ului, fără propriile mesaje; cel citit deja nu revine")


if __name__ == "__main__": unittest.main()
