"""Probează restaurarea unei copii complete locale, fără să despacheteze pe disc: python proba_restaurare.py <copie.zip> <sha256 așteptat>
Fișierele stării se citesc din stare.tar.zst și se compară cu stare.sha256; paginile se reduc la arborele Git; codul se clonează din bundle, într-un
dosar temporar mic. 0 = tot ce trebuie pentru revenire se citește și este identic. Cere Python 3.14 și git."""
import hashlib, io, os, subprocess as sp, sys, tarfile, tempfile, zipfile
from compression import zstd
DEP = ("harti-observatii", "harti-meteo")


def suma(f, h="sha256"):
    h = hashlib.new(h)
    for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def flux(z, nume): return tarfile.open(fileobj=zstd.ZstdFile(z.open(nume)), mode="r|")


def arbore(t):
    """suma arborelui Git al arhivei, calculată din flux"""
    R = {}
    for m in t:
        p = m.name.rstrip("/").split("/")
        if m.isdir() or m.name == "pax_global_header": continue
        if m.issym(): b, mod = m.linkname.encode(), b"120000"
        elif m.isreg(): b, mod = t.extractfile(m).read(), b"100755" if m.mode & 0o100 else b"100644"
        else: raise ValueError("tip neașteptat în pagini: " + m.name)
        d = R
        for x in p[:-1]: d = d.setdefault(x, {})
        if p[-1] in d: raise ValueError("nume repetat: " + m.name)
        d[p[-1]] = (mod, hashlib.sha1(b"blob %d\0" % len(b) + b).digest())
    def scrie(d):
        L = [(k.encode() + (b"/" if isinstance(v, dict) else b""), k.encode(), (b"40000", scrie(v)) if isinstance(v, dict) else v) for k, v in d.items()]
        b = b"".join(m + b" " + k + b"\0" + s for _, k, (m, s) in sorted(L)); return hashlib.sha1(b"tree %d\0" % len(b) + b).digest()
    return scrie(R).hex()


def proba(cale, asteptat):
    with open(cale, "rb") as f: assert suma(f) == asteptat, "SHA-256 exterior diferit"
    with zipfile.ZipFile(cale) as z:
        S = {}
        for l in z.read("SHA256SUMS.txt").decode().splitlines(): h, n = l.split(maxsplit=1); assert n not in S; S[n] = h
        assert set(S) == set(z.namelist()) - {"SHA256SUMS.txt"} and "stare.tar.zst" in S, "manifest incomplet"
        for n, h in S.items():
            with z.open(n) as f: assert suma(f) == h, n
        vrea = dict((l.split("  ", 1)[1], l.split("  ", 1)[0]) for l in z.read("stare.sha256").decode().splitlines()); are = {}
        assert vrea, "inventarul stării este gol"
        with flux(z, "stare.tar.zst") as t:
            for m in t:
                if m.isreg(): assert m.name not in are, m.name; are[m.name] = suma(t.extractfile(m))
                else: assert m.isdir(), "tip neașteptat în stare: " + m.name
        assert are == vrea, "starea: %d fișiere diferite sau lipsă" % len(set(are.items()) ^ set(vrea.items())); print("stare: %d fișiere identice" % len(are))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            for r in DEP:
                b = os.path.join(d, r + ".bundle")
                with open(b, "wb") as f: f.write(z.read(r + "-main.bundle"))
                sp.run(["git", "clone", "-q", "--bare", b, os.path.join(d, r)], check=True, capture_output=True); git = lambda *a: sp.run(["git", "-C", os.path.join(d, r), *a], check=True, capture_output=True, text=True).stdout.strip()
                assert git("rev-parse", "refs/heads/main") == z.read(r + "-main.sha").decode().strip(), r; git("fsck", "--full", "--strict")
                with flux(z, r + "-pages.tar.zst") as t: assert arbore(t) == z.read(r + "-pages.tree").decode().strip(), r + ": paginile diferă"
                print("%s: codul și paginile identice" % r)
    print("RESTAURARE BUNĂ")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try: proba(sys.argv[1], sys.argv[2].lower())
    except Exception as e: print("RESTAURARE EȘUATĂ: %s: %s" % (type(e).__name__, e)); sys.exit(1)
