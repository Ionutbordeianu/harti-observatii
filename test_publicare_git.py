"""Publicarea radarului printr-un singur `git push`: git adevărat, pe un depozit local; conflicte, răspuns pierdut, căderea pe API."""
import base64, hashlib, logging, os, random, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import Mock, patch
import publicare
from test_publicare_atomica import functie
G = lambda d, *a, i=None: subprocess.run(["git", "-C", str(d), *a], input=i, capture_output=True, check=True).stdout


class Server:
    """un depozit bare; API-ul de care are nevoie publicarea, peste același git"""
    def __init__(s, d):
        s.d = d; subprocess.run(["git", "init", "-q", "--bare", str(d)], check=True); [G(d, "config", k, "true") for k in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant")]; s.cereri = []; s.lac = threading.RLock()
        s.pune({"radar.html": b"v", "radar/frames.js": b"v", "radar/harta_ro.js": b"v", "radar/vechi.dat": b"de scos", "data/meta.js": b"obs 0", "imgw/a": b"imgw 0"}, None)
    def cap(s): return G(s.d, "rev-parse", "refs/heads/gh-pages").decode().strip()
    def arb(s, c=None): return {x.split("\t")[1]: x.split()[2] for x in G(s.d, "-c", "core.quotepath=off", "ls-tree", "-r", c or "refs/heads/gh-pages").decode().splitlines()}
    def citeste(s, p): return G(s.d, "cat-file", "blob", "refs/heads/gh-pages:" + p)
    def commit(s, T):
        with tempfile.TemporaryDirectory() as t:
            e = dict(os.environ, GIT_INDEX_FILE=t + "/i", GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@a"); r = lambda *a, i=None: subprocess.run(["git", "-C", str(s.d), *a], input=i, env=e, capture_output=True, check=True).stdout.decode().strip()
            r("update-index", "--index-info", i="".join("100644 %s 0\t%s\n" % (h, p) for p, h in T.items()).encode()); return r("commit-tree", "-m", "x", r("write-tree"))
    def pune(s, F, vechi):
        c = s.commit({**(s.arb() if vechi else {}), **{p: G(s.d, "hash-object", "-w", "--stdin", i=b).decode().strip() for p, b in F.items()}}); G(s.d, "update-ref", "refs/heads/gh-pages", c, *([vechi] if vechi else [])); return c
    def gh(s, conf, m, p, data=None, **o):
        s.cereri.append((m, p.split("?")[0]))
        if p == "/graphql":
            if "query($o" in data["query"]: return {"data": {"repository": {"id": "R"}}}
            u, = data["variables"]["u"]
            try: G(s.d, "update-ref", u["name"], u["afterOid"], u["beforeOid"]); return {"data": {"updateRefs": {"clientMutationId": None}}}
            except subprocess.CalledProcessError: return {"data": {"updateRefs": None}, "errors": ["beforeOid"]}
        if m == "GET" and p.startswith("/git/refs/"): return {"object": {"sha": s.cap()}}
        if m == "GET" and p.startswith("/git/commits/"): return {"tree": {"sha": p.split("/")[-1]}}
        if m == "GET" and p.startswith("/git/trees/"): return {"tree": [{"type": "blob", "path": k, "sha": v} for k, v in s.arb(p.split("/")[-1].split("?")[0]).items()]}
        if p == "/git/blobs": return {"sha": G(s.d, "hash-object", "-w", "--stdin", i=base64.b64decode(data["content"])).decode().strip()}
        if p == "/git/trees": s.T = {e["path"]: e["sha"] for e in data["tree"]}; return {"sha": "T"}
        if p == "/git/commits": return {"sha": s.commit(s.T)}
        raise AssertionError((m, p))


class PrinGit(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.r = Path(t.name); s.s = Server(s.r / "server"); s.w = s.r / "w"
        for p, b in {"radar.html": b"<r>", "radar/frames.js": b"1", "radar/harta_ro.js": b"h", "radar/spatiu \xc8\x99.dat".encode("latin1").decode("utf8"): bytes(range(256)) * 40, "radar/crlf.js": b"a\r\nb\r\n", "radar_cache/x": b""}.items(): (s.w / p).parent.mkdir(parents=True, exist_ok=True); (s.w / p).write_bytes(b)
        e = patch.dict(os.environ, {"GITHUB_ACTIONS": "false", "PUBLICARE_GIT": "1", "GIT_TRACE_CURL": "1"}); e.start(); s.addCleanup(e.stop); v = s.adevarat = publicare.trimite_git; s.ori = 0
        def tg(*a, **k): s.ori += 1; return v(*a, **{"url": "file://" + str(s.s.d), **k})
        for q in (patch.object(publicare, "trimite_git", tg), patch.object(publicare.time, "sleep")): q.start(); s.addCleanup(q.stop)
        c = lambda: {"repo": "t/t", "token": "SECRET123"}; s.env = dict(HERE=str(s.w), DATA=str(s.w / "data"), CACHE=str(s.w / "radar_cache"), OUT=str(s.w / "radar"), gh=s.s.gh, gh_conf=c, os=os, time=Mock(time=lambda: 0.), log=logging.getLogger("t")); s.publica = functie("radar_galati.py", "publish", s.env)
    def scrie(s, b): (s.w / "radar/frames.js").write_bytes(b)
    def api(s): return [x for x in s.s.cereri if x[0] == "POST"]

    def test_acelasi_rezultat_ca_prin_api(s):
        s.publica(); A = s.s.arb(); s.assertEqual({x[1] for x in s.api()}, {"/graphql"}, "prin API numai mutarea ramurii, ca înainte"); s.assertEqual(s.s.citeste("radar/crlf.js"), b"a\r\nb\r\n"); s.assertNotIn("radar/vechi.dat", A); s.assertEqual(s.s.citeste("data/meta.js"), b"obs 0"); s.assertEqual(s.s.citeste("imgw/a"), b"imgw 0"); s.assertIn("radar/spatiu ș.dat", A)
        s.s.pune({"radar/frames.js": b"altceva"}, s.s.cap()); os.environ["PUBLICARE_GIT"] = "0"; s.publica(); s.assertEqual(s.s.arb(), A); s.assertTrue(s.api())
        os.environ["PUBLICARE_GIT"] = "1"; c = s.s.cap(); s.publica(); s.assertEqual(s.s.cap(), c, "nicio schimbare: nicio publicare"); G(s.s.d, "fsck", "--connectivity-only", "--no-dangling")
    def test_conflict_la_ultima_clipa(s):
        v = subprocess.run; n = []
        def r(a, **k):
            if a[:2] == ["git", "push"] and len(n) < 2 and "site" in a: n.append(1); s.s.pune({"data/meta.js": b"obs %d" % len(n)}, s.s.cap())
            return v(a, **k)
        with patch.object(subprocess, "run", r): s.publica()
        s.assertEqual((s.s.citeste("data/meta.js"), s.s.citeste("radar/frames.js"), s.ori), (b"obs 2", b"1", 3))
    def test_raspuns_pierdut(s):
        v = s.env["gh"]; n = []
        def g(conf, m, p, data=None, **o):
            x = v(conf, m, p, data, **o)
            if p == "/graphql" and "mutation" in data["query"] and not n: n.append(1); return {"errors": ["Something went wrong"]}
            return x
        s.env["gh"] = g; s.publica(); s.assertEqual((s.s.citeste("radar/frames.js"), s.ori), (b"1", 1))
    def test_ramura_lipsa_sau_necunoscuta_nu_este_succes(s):
        """B2 din 8280837404: git cade înaintea versiunii noi, iar ramura nu se poate citi"""
        v = subprocess.run; r = lambda a, **k: Mock(returncode=1, stderr="x", stdout="") if a[:2] == ["git", "fetch"] else v(a, **k); c = s.s.cap(); g = s.env["gh"]
        with patch.object(subprocess, "run", r), patch("builtins.print"): s.assertIsNone(s.adevarat({"repo": "a/b", "token": "T"}, c, [], [], "m", url="file:///nu/exista"))
        s.env["gh"] = lambda conf, m, p, data=None, **o: {"_status": 404} if p.startswith("/git/refs/") else g(conf, m, p, data, **o)
        with s.assertRaises(RuntimeError): s.publica()
        s.env["gh"] = g; s.assertEqual(s.s.cap(), c)
    def test_termenul_este_total(s):
        v = subprocess.run; T = []
        def r(a, **k): T.append(k.get("timeout")); return v(a, **k)
        with patch.object(subprocess, "run", r): s.publica()
        T = [x for x in T if x]; s.assertEqual(T, sorted(T, reverse=True)); s.assertLessEqual(T[0], 45)
    def test_git_nu_merge_se_foloseste_api(s):
        v = subprocess.run
        for pas in ("init", "fetch", "push"):
            s.scrie(pas.encode()); s.s.cereri.clear()
            def r(a, **k):
                if a[:2] == ["git", pas]: return Mock(returncode=128, stderr="fatal: SECRET123 refuzat", stdout="")
                return v(a, **k)
            with patch.object(subprocess, "run", r), patch("builtins.print") as p: s.publica()
            s.assertEqual(s.s.citeste("radar/frames.js"), pas.encode()); s.assertTrue(s.api()); s.assertNotIn("SECRET123", str(p.call_args_list)); s.assertIn("folosesc API-ul", str(p.call_args_list))
    def test_jetonul_nu_ajunge_in_comanda(s):
        L = []; v = subprocess.run
        def r(a, **k):
            if "env" not in k: return v(a, **k)
            L.append((a, k["env"])); return Mock(returncode=0 if a[1] in ("init", "remote") else 1, stderr="antet " + k["env"]["GIT_CONFIG_VALUE_0"], stdout="")
        with patch.object(subprocess, "run", r), patch("builtins.print") as P: s.adevarat({"repo": "a/b", "token": "SECRET123"}, s.s.cap(), [], [], "m")
        s.assertNotIn(base64.b64encode(b"x-access-token:SECRET123").decode(), str(P.call_args_list)); s.assertEqual([a[1] for a, _ in L], ["init", "remote", "fetch"]); s.assertTrue(all("SECRET123" not in " ".join(a) for a, _ in L)); s.assertIn(base64.b64encode(b"x-access-token:SECRET123").decode(), L[0][1]["GIT_CONFIG_VALUE_0"]); s.assertNotIn("GIT_TRACE_CURL", L[0][1])
    def test_fisier_schimbat_in_timpul_publicarii(s):
        v = publicare.amprente
        def a(f, h): x = v(f, h); s.scrie(b"schimbat"); return x
        with patch.object(publicare, "amprente", a), patch("builtins.print"): s.publica()
        s.assertEqual(s.s.citeste("radar/frames.js"), b"schimbat", "API-ul citește din nou fișierul; niciodată un SHA cu alt conținut")
    def test_intercalari(s):
        """radarul prin git, observațiile prin mutare verificată, în fire separate"""
        pierdute = []; gata = threading.Event()
        def obs():
            i = 0
            while not gata.is_set():
                i += 1
                while True:
                    c = s.s.cap()
                    try: s.s.pune({"data/meta.js": b"o%d" % i}, c); break
                    except subprocess.CalledProcessError: continue
                gata.wait(random.uniform(.02, .6))
                if s.s.citeste("data/meta.js") != b"o%d" % i: pierdute.append(("obs", i))
        t = threading.Thread(target=obs); t.start()
        try:
            for i in range(100):
                s.scrie(b"r%d" % i); ok = False
                with patch("builtins.print"):
                    for _ in range(5):
                        try: s.publica(); ok = True; break
                        except RuntimeError: pass
                if not ok or s.s.citeste("radar/frames.js") != b"r%d" % i: pierdute.append(("radar", i))
        finally: gata.set(); t.join()
        print("PG| radar 100 de publicări, încercări", s.ori, "pierdute", len(pierdute)); s.assertEqual(pierdute, [])


if __name__ == "__main__": unittest.main()
