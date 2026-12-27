import hashlib, io, os, subprocess as sp, sys, tarfile, tempfile, unittest, zipfile
from compression import zstd
import proba_restaurare as P
sys.stdout.reconfigure(encoding="utf-8")
S = lambda b: hashlib.sha256(b).hexdigest()


def tar(F):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for n, x in F:
            i = tarfile.TarInfo(n); i.size = len(x); i.mode = 0o644; t.addfile(i, io.BytesIO(x))
    return zstd.compress(b.getvalue())


class Restaurare(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); r = os.path.join(c.d.name, "r"); g = lambda *a: sp.run(["git", "-C", r, *a], check=True, capture_output=True, text=True).stdout.strip()
        sp.run(["git", "init", "-q", "-b", "main", r], check=True); os.makedirs(r + "/a/b"); c.pag = [("z.html", b"z"), ("a/b/x.js", "ăîș".encode()), ("a.js", b"1"), ("a/c", b"")]
        for n, x in c.pag:
            with open(os.path.join(r, n), "wb") as f: f.write(x)
        g("config", "core.autocrlf", "false"); g("add", "-A"); g("-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x"); g("bundle", "create", c.d.name + "/b", "main")
        with open(c.d.name + "/b", "rb") as f: c.bundle = f.read()
        c.head, c.tree = g("rev-parse", "HEAD"), g("rev-parse", "HEAD^{tree}"); c.st = [("data/ore.json", b"[0,null]"), ("qpe/1.npy", b"abc")]

    @classmethod
    def tearDownClass(c): c.d.cleanup()

    def face(self, **k):
        F = {"stare.tar.zst": tar(self.st), "stare.sha256": "".join("%s  %s\n" % (S(b), n) for n, b in self.st).encode()}
        for r in P.DEP: F.update({r + "-main.bundle": self.bundle, r + "-main.sha": (self.head + "\n").encode(), r + "-pages.tar.zst": tar(self.pag), r + "-pages.tree": (self.tree + "\n").encode(), r + "-pages.sha": b"x"})
        F.update(k.get("schimba", {})); m = "".join("%s  %s\n" % (S(b), n) for n, b in F.items() if n not in k.get("nemanifest", ())); p = os.path.join(self.d.name, "c.zip")
        for n in k.get("sterse", ()): del F[n]
        with zipfile.ZipFile(p, "w") as z:
            for n, b in F.items(): z.writestr(n, b)
            z.writestr("SHA256SUMS.txt", m)
        with open(p, "rb") as f: return p, S(f.read())

    def test_buna(self): P.proba(*self.face())

    def test_respinge(self):
        h = "harti-meteo-"
        for i, k in enumerate((dict(schimba={"stare.tar.zst": tar(self.st[:1])}), dict(schimba={"stare.tar.zst": tar([self.st[0], ("qpe/1.npy", b"abd")])}), dict(schimba={"stare.tar.zst": tar(self.st + [("plus", b"1")])}), dict(schimba={"stare.tar.zst": tar(self.st + self.st[:1])}),
                               dict(schimba={"stare.sha256": b""}), dict(schimba={h + "pages.tar.zst": tar(self.pag[1:])}), dict(schimba={h + "pages.tree": b"0" * 40}), dict(schimba={h + "main.sha": b"0" * 40}), dict(schimba={h + "main.bundle": self.bundle[:-30]}),
                               dict(nemanifest=(h + "pages.sha",)), dict(sterse=(h + "pages.sha",)), dict(schimba={"stare.tar.zst": tar(self.st)[:-9]}))):
            with self.assertRaises((P.Diferit, sp.CalledProcessError, zstd.ZstdError, tarfile.TarError, EOFError), msg=i): P.proba(*self.face(**k))
        p, _ = self.face()
        with self.assertRaises(P.Diferit): P.proba(p, "0" * 64)
        with self.assertRaisesRegex(P.Diferit, "nu este loc"): P.proba(*self.face(), None, 10 ** 18)

    def test_mod_optimizat(self):
        p, h = self.face(schimba={"stare.tar.zst": tar(self.st[:1])}); c = os.path.join(os.path.dirname(os.path.abspath(P.__file__)), "proba_restaurare.py")
        self.assertEqual(sp.run([sys.executable, "-OO", c, p, h], capture_output=True).returncode, 1); p, h = self.face(); r = sp.run([sys.executable, "-I", "-OO", c, p, h, self.d.name, "1000"], capture_output=True, text=True, encoding="utf-8"); self.assertEqual((r.returncode, r.stdout.splitlines()[-1]), (0, "RESTAURARE BUNA " + h))


if __name__ == "__main__": unittest.main()
