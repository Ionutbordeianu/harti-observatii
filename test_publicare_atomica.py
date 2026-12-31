"""Publicarea concurentă: funcțiile reale din radar_galati.py, obs_harti.py și imgw.py pe un Git simulat, cu intercalări alese.
Reauditul 8253427220 (P0-A, P0-B) și constatările M1, M2 din 8253795882."""
import ast, base64, hashlib, itertools, logging, os, random, re, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
import publicare
H = Path(__file__).resolve().parent
SCRIITORI = {"radar": ("radar_galati.py", "radar/frames.js"), "obs": ("obs_harti.py", "data/meta.js"), "imgw": ("imgw.py", "imgw/ALARO/index.json")}


class Git:
    """obiecte Git în memorie; ramura se mută sub un singur lacăt, ca la server. `inainte` rulează chiar înaintea mutării"""
    def __init__(s): s.t, s.c, s.n, s.lac, s.inainte, s.pierde, s.forta = {}, {}, itertools.count(1), threading.RLock(), None, 0, 0
    def nou(s, D, v): k = "o%d" % next(s.n); D[k] = v; return k
    def stramos(s, a, b):
        while b and b != a: b = (s.c[b][1] or [None])[0]
        return b == a
    def live(s): return s.t[s.c[s.cap][0]]
    def intercaleaza(s):
        f, s.inainte = s.inainte, None
        if f: f()
    def gh(s, conf, m, p, data=None, **o):
        if p == "/graphql":
            if "query($o" in data["query"]: return {"data": {"repository": {"id": "R"}}}
            s.intercaleaza(); u, = data["variables"]["u"]
            with s.lac:
                if u["beforeOid"] != s.cap or u["name"] != "refs/heads/gh-pages": return {"data": {"updateRefs": None}, "errors": [{"message": "beforeOid"}]}
                s.cap = u["afterOid"]
            if s.pierde: s.pierde -= 1; return {"errors": [{"message": "Something went wrong"}]}      # mutarea a reușit, răspunsul s-a pierdut
            return {"data": {"updateRefs": {"clientMutationId": None}}}
        if m == "PATCH":
            s.intercaleaza()
            with s.lac:
                if data["force"]: s.forta += 1
                elif not s.stramos(s.cap, data["sha"]): raise HTTPError(p, 422, "nu este fast-forward", {}, None)
                s.cap = data["sha"]; return {}
        if m == "GET":
            if p == "/pages": return {}
            if p.startswith(("/git/refs/", "/git/ref/")): return {"object": {"sha": s.cap}}
            if p.startswith("/git/commits/"): return {"tree": {"sha": s.c[p.split("/")[-1]][0]}}
            if p.startswith("/git/trees/"): return {"tree": [{"type": "blob", "path": k, "sha": v} for k, v in s.t[p.split("/")[-1].split("?")[0]].items()]}
        if p == "/git/blobs": b = data["content"]; b = base64.b64decode(b) if data["encoding"] == "base64" else b.encode(); return {"sha": hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()}
        if p == "/git/trees": return {"sha": s.nou(s.t, {**(s.t[data["base_tree"]] if "base_tree" in data else {}), **{e["path"]: e["sha"] for e in data["tree"]}})}
        if p == "/git/commits": return {"sha": s.nou(s.c, (data["tree"], data["parents"]))}
        raise AssertionError((m, p))


def functie(f, nume, env):
    n = next(x for x in ast.parse((H / f).read_text(encoding="utf-8")).body if isinstance(x, ast.FunctionDef) and x.name == nume)
    exec(compile(ast.Module(body=[n], type_ignores=[]), f, "exec"), env); return env[nume]


class Atomica(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.r = Path(t.name); s.g = Git(); s.sha = {}
        s.g.cap = s.g.nou(s.g.c, (s.g.nou(s.g.t, {c: "VECHI" for _, c in SCRIITORI.values()}), []))
        e = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}); e.start(); s.addCleanup(e.stop); s.P = {k: s.pregateste(k) for k in SCRIITORI}
    def pregateste(s, k):
        d = s.r / k                                          # fiecare lucrare are mașina ei
        for p in ("index.html", "portal.html", "data/meta.js", "data/stations.js", "radar.html", "radar/frames.js", "radar/harta_ro.js", "radar_cache/x"): (d / p).parent.mkdir(parents=True, exist_ok=True); (d / p).write_text(k + p)
        if k == "radar": [(d / p).unlink() for p in ("data/meta.js", "data/stations.js")]      # ca în RADAR_SEPARAT: radarul nu are observații proaspete
        if k == "imgw":
            api = lambda p, body=None, method=None: s.g.gh(None, method or ("POST" if body else "GET"), p, body); f = functie("imgw.py", "commit_pages", dict(os=os, github=api, HTTPError=HTTPError, time=Mock()))
            return lambda v: (s.sha.__setitem__(k, "imgw%s" % v), f([dict(path=SCRIITORI[k][1], sha="imgw%s" % v)], "IMGW"))
        c = lambda: {"repo": "t/t"}; env = dict(HERE=str(d), DATA=str(d / "data"), CACHE=str(d / "radar_cache"), OUT=str(d / "radar"), GH_MARK=str(d / "m"), gh=s.g.gh, gh_conf=c, gh_config=c, os=os, hashlib=hashlib, base64=base64, time=Mock(), log=logging.getLogger("t")); f = functie(SCRIITORI[k][0], "publish", env)
        def ruleaza(v):
            b = ("%s %s" % (k, v)).encode(); (d / SCRIITORI[k][1]).write_bytes(b); s.sha[k] = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest(); f(*([True] if k == "obs" else []))
        return ruleaza
    def bun(s, *K): L = s.g.live(); [s.assertEqual(L[SCRIITORI[k][1]], s.sha[k], "s-a pierdut publicarea: " + k) for k in K]

    def test_toate_ordinile_a_doi_scriitori(s):
        for v, (a, b) in enumerate(itertools.permutations(SCRIITORI, 2)):      # conținut nou de fiecare dată: altfel „nicio schimbare”
            with s.subTest(ultimul=a, in_fereastra=b): s.g.inainte = lambda: s.P[b](2 * v); s.P[a](2 * v + 1); s.assertIsNone(s.g.inainte, "intercalarea a avut loc"); s.bun(a, b)
        s.assertEqual(s.g.forta, 0, "nicio mutare forțată fără comparare")
    def test_toate_ordinile_a_trei(s):
        for v, o in enumerate(itertools.permutations(SCRIITORI)):
            def al_doilea(o=o, v=v): s.g.inainte = lambda: s.P[o[2]](3 * v); s.P[o[1]](3 * v + 1)
            with s.subTest(o): s.g.inainte = al_doilea; s.P[o[0]](3 * v + 2); s.assertIsNone(s.g.inainte); s.bun(*o); print("ORDINEA| %s termină ultimul; în fereastra lui publică %s; în fereastra acestuia %s | pierderi 0" % o)
    def test_o_mie_de_intercalari_aleatoare(s):
        """1 000 de publicări, FIECARE cu cel puțin o altă publicare chiar în fereastra dinaintea mutării (1–2, una în alta), peste care se
        adaugă la întâmplare: răspunsul pierdut după o mutare reușită și citirea întârziată a ramurii. Cei trei scriitori: radar, observații, IMGW."""
        r = random.Random(2027); K = list(SCRIITORI); n = dict(publicari=0, intercalate=0, raspuns_pierdut=0, citire_intarziata=0, refuzuri=0); real = s.g.gh; trecut = [s.g.cap]; lene = [0]
        def gh(c, m, p, d=None, **o):
            if m == "GET" and p.startswith("/git/ref") and lene[0]: lene[0] -= 1; n["citire_intarziata"] += 1; return {"object": {"sha": trecut[-1]}}
            v = s.g.cap; q = real(c, m, p, d, **o)
            if p == "/graphql" and "mutation" in d["query"] and q.get("errors") and s.g.cap != d["variables"]["u"][0]["afterOid"]: n["refuzuri"] += 1
            if s.g.cap != v: trecut.append(v)
            return q
        with patch.object(s.g, "gh", gh), patch.object(publicare.time, "sleep"):
            s.P = {k: s.pregateste(k) for k in K}; v = 0
            for _ in range(1000):
                lant = r.sample(K, r.randint(2, 3))      # scriitori diferiți; același nu rulează de două ori deodată (grupurile din fluxuri)
                def pas(i):
                    nonlocal v; v += 1; u = v
                    if i + 1 < len(lant): s.g.inainte = lambda: pas(i + 1)
                    s.P[lant[i]](u); n["publicari"] += 1; n["intercalate"] += i > 0
                if r.random() < .2: s.g.pierde = 1; n["raspuns_pierdut"] += 1
                if r.random() < .2: lene[0] = 1
                pas(0); s.g.pierde = lene[0] = 0; s.assertIsNone(s.g.inainte, "toate intercalările au avut loc"); s.bun(*set(lant))
        s.assertEqual(s.g.forta, 0); s.assertGreaterEqual(n["intercalate"], 1000); print("\nMII|", n, "| pierderi 0, mutări forțate fără comparare 0")
    def test_fire_simultane(s):
        rau = []
        def fir(k):
            try: [s.P[k](v) for v in range(40)]
            except RuntimeError as e: rau.append((k, str(e)))
        F = [threading.Thread(target=fir, args=(k,)) for k in SCRIITORI]; [f.start() for f in F]; [f.join() for f in F]
        if not rau: s.bun(*SCRIITORI)
        else: s.assertTrue(all("Conflict repetat" in e for _, e in rau), rau)      # se oprește vizibil, nu suprascrie
    def test_raspuns_pierdut(s): s.g.pierde = 1; s.P["radar"](1); s.bun("radar"); s.assertEqual(s.g.pierde, 0)
    def test_citire_intarziata_dupa_refuz(s):
        """GitHub poate întoarce o vreme versiunea veche: refuzul rămâne un conflict de reluat, nu o eroare și nu o mutare"""
        vechi = s.g.cap; s.P["obs"](1); cap = s.g.cap; n = [0]
        def gh(c, m, p, d=None, **o):
            if m == "GET" and "/git/refs/" in p: n[0] += 1; return {"object": {"sha": vechi if n[0] < 3 else s.g.cap}}
            return s.g.gh(c, m, p, d, **o)
        with patch.object(publicare.time, "sleep"): s.assertFalse(publicare.muta_ramura(gh, {"repo": "t/t"}, vechi, "nou"))
        s.assertEqual(s.g.cap, cap); s.bun("obs")
    def test_eroare_fara_mutare_opreste(s):
        def gh(c, m, p, d=None, **o): return {"errors": [{"message": "rate limit"}]} if p == "/graphql" and "mutation" in d["query"] else s.g.gh(c, m, p, d, **o)
        with patch.object(publicare.time, "sleep"), s.assertRaisesRegex(RuntimeError, "rate limit"): publicare.muta_ramura(gh, {"repo": "t/t"}, s.g.cap, "nou")


class Ramura(unittest.TestCase):
    E = {"GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "Ionutbordeianu/harti-observatii"}
    def test_numai_main(s):
        with patch.dict(os.environ, {**s.E, "GITHUB_REF": "refs/heads/main"}): publicare.verifica_sursa(); publicare.verifica_sursa("Ionutbordeianu/harti-observatii")
        for r in ("refs/heads/nowcast-2027-research", "refs/pull/47/merge", "refs/tags/main", "refs/heads/main2", ""):
            with patch.dict(os.environ, {**s.E, "GITHUB_REF": r}), s.subTest(r), s.assertRaises(RuntimeError): publicare.verifica_sursa()
        for d in ("altcineva/harti-observatii", "Ionutbordeianu/harti-meteo"):
            with patch.dict(os.environ, {**s.E, "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": d}), s.assertRaises(RuntimeError): publicare.verifica_sursa()
        with patch.dict(os.environ, {**s.E, "GITHUB_REF": "refs/heads/main"}), s.assertRaises(RuntimeError): publicare.verifica_sursa("altul/depozit")
    def test_functiile_nu_fac_nicio_cerere(s):
        for f, n, arg in (("radar_galati.py", "publish", ()), ("obs_harti.py", "publish", (True,)), ("imgw.py", "commit_pages", ([], "x"))):
            with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {**s.E, "GITHUB_REF": "refs/heads/proba"}):
                (Path(d) / "meta.js").write_text("x"); gh = Mock(); c = lambda: {"repo": "Ionutbordeianu/harti-observatii"}; g = functie(f, n, dict(HERE=d, DATA=d, CACHE=d, OUT=d, GH_MARK=d + "/m", gh=gh, github=gh, gh_conf=c, gh_config=c, os=os, hashlib=hashlib, base64=base64, time=Mock(), log=Mock(), HTTPError=HTTPError))
                with s.subTest(f), s.assertRaisesRegex(RuntimeError, "Publicare oprită"): g(*arg)
                gh.assert_not_called()
    def test_cloud_obs_se_opreste_inainte_de_token(s):
        with tempfile.TemporaryDirectory() as d:
            for f in ("cloud_obs.py", "publicare.py", "schimb.py"): (Path(d) / f).write_bytes((H / f).read_bytes())
            for m in ("radar", "drumuri", "produse"):
                p = subprocess.run([sys.executable, "cloud_obs.py", m], cwd=d, env={**os.environ, **s.E, "GITHUB_REF": "refs/heads/proba", "GH_TOKEN": "secret"}, capture_output=True, text=True); s.assertNotEqual(p.returncode, 0); s.assertIn("Publicare oprită", p.stderr); s.assertFalse((Path(d) / "github.txt").exists())
    def test_fluxul(s):
        y = (H / ".github/workflows/actualizare.yml").read_text(encoding="utf-8"); L = re.split(r"\n  (?=\w+:\n)", y.split("\njobs:\n")[1]); s.assertEqual(len(L), 2); [s.assertIn("if: github.ref == 'refs/heads/main'", x) for x in L]; s.assertEqual(len(re.findall(r"gh cache list .*--ref refs/heads/main ", y)), y.count("gh cache list"))


if __name__ == "__main__": unittest.main()
