"""Starea stricată nu se folosește, starea neîntreagă nu se salvează."""
import contextlib, io, json, os, re, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path
import punct_control as p
H = Path(__file__).resolve().parent
class T(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.r = Path(t.name)
        for f, b in (("radar_cache/a.npz", b"a" * 5000), ("radar_cache/sub/b.bin", b"b"), ("drumuri_date/tara/x.npz", b"x" * 9), ("arhiva_orara.json", b"{}"), ("_stare_ok.txt", b"1"), ("altceva.txt", b"nu face parte")): (s.r / f).parent.mkdir(parents=True, exist_ok=True); (s.r / f).write_bytes(b)
    def go(s, f):
        with contextlib.redirect_stdout(io.StringIO()): return f(str(s.r))
    def test_buna(s): s.assertEqual(s.go(p.scrie), 0); s.assertEqual(s.go(p.verifica), 0); (s.r / "altceva.txt").write_text("x"); s.assertEqual(s.go(p.verifica), 0); s.assertEqual(s.go(p.scrie), 0)
    def test_stricaciuni(s):
        s.go(p.scrie)
        for nume, f in {"un octet": lambda: (s.r / "radar_cache/a.npz").write_bytes(b"a" * 4999 + b"b"), "trunchiat": lambda: (s.r / "radar_cache/a.npz").write_bytes(b"a" * 100), "lipsă": lambda: (s.r / "radar_cache/sub/b.bin").unlink(), "în plus": lambda: (s.r / "qpe").mkdir() or (s.r / "qpe/n").write_text("n"), "manifest tăiat": lambda: (s.r / p.MAN).write_text('{"fis')}.items():
            with s.subTest(nume): f(); s.assertEqual(s.go(p.verifica), 3); s.tearDown(); s.doCleanups(); s.setUp(); s.go(p.scrie)
    def test_fara_manifest(s): s.assertEqual(s.go(p.verifica), 0)
    def test_stare_neintreaga_nu_se_salveaza(s): (s.r / "arhiva_orara.json").write_text("{tai"); s.assertEqual(s.go(p.scrie), 2); (s.r / "arhiva_orara.json").write_text("{}"); (s.r / "_stare_ok.txt").unlink(); s.assertEqual(s.go(p.scrie), 2); s.assertFalse((s.r / p.MAN).exists())
    def test_proces_omorat_in_timpul_scrierii(s):
        """manifestul vechi rămâne întreg; fișierele noi nu se potrivesc cu el, deci starea este respinsă, nu amestecată"""
        s.go(p.scrie); v = (s.r / p.MAN).read_bytes()
        for k in range(300): (s.r / ("radar_cache/n%d" % k)).write_bytes(os.urandom(200000))
        q = subprocess.Popen([sys.executable, str(H / "punct_control.py"), "scrie"], cwd=s.r); t = time.time()
        while time.time() - t < .06: pass
        q.kill(); q.wait(); s.assertEqual((s.r / p.MAN).read_bytes(), v); s.assertEqual(s.go(p.verifica), 3)
    def test_lista_de_cai_este_cea_din_flux(s):
        y = (H / ".github/workflows/actualizare.yml").read_text(encoding="utf-8"); L = [tuple(x.split()) for x in re.findall(r"path: \|\n((?: {12}\S+\n)+)", y)]; s.assertGreaterEqual(len(L), 3); [s.assertEqual(x, p.CAI) for x in L]
if __name__ == "__main__": unittest.main()
