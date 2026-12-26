"""Reproduce cele două probleme din auditul pe d10b4a9 (pagina 0–8 h la oprire; analiza orară învechită), pe codul vechi și pe cel corectat. python reproduce4.py <cod vechi> <cod nou>"""
import json, os, subprocess, sys, tempfile
if len(sys.argv) == 3:
    R = [json.loads(subprocess.run([sys.executable, os.path.abspath(__file__), "copil", os.path.abspath(d), "x"], stdout=subprocess.PIPE, text=True, env={**os.environ, "WIS2_MOD": "produse"}, check=True).stdout.splitlines()[-1]) for d in sys.argv[1:]]; rau = 0
    for k in R[0]: ok = R[0][k][0] and not R[1][k][0]; rau += not ok; print("REP4| %s %s | înainte: %s | acum: %s" % ("✅" if ok else "❌", k, R[0][k][1], R[1][k][1]))
    print("REP4| REZULTAT:", "PICĂ" if rau else "ambele probleme se reproduc pe codul vechi și nu mai apar pe cel nou"); sys.exit(bool(rau))
D = sys.argv[2]; os.chdir(D); sys.path.insert(0, D)
import gzip, logging, shutil
from datetime import datetime, timezone
from unittest import mock
import numpy as np, radar_galati as g, obs_harti as o
logging.disable(50); X = {}; A = datetime(2026, 12, 24, 12, tzinfo=timezone.utc); f = lambda v: np.full((g.PH, g.PW), v, np.float32); ld = list(g.SM_NCL) + list(range(150, 481, 30))
def scrie(v, cu): g.mg_write("202612241200", A, {"mg": True, "f": {k: f(v) for k in ld}, "w": {}, "wl": {}, "run": "x"}, None, None, cu)
def stare(O):
    d, i = (os.path.join(O, x) for x in g.MG_FIS)
    if not os.path.exists(d) or not os.path.exists(i): return None
    x = gzip.decompress(open(d, "rb").read()); n = int.from_bytes(x[4:8], "little"); return int.from_bytes(x[8 + n:10 + n], "little") / 100, bool(json.loads(open(i, encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";")).get("wis2"))
def arata(x): return "fără pagină" if x is None else "%g mm/h, %s" % (x[0], "marcat WIS2" if x[1] else "nemarcat")
def pastreaza(O, C):
    if hasattr(g, "mg_pastreaza"): g.mg_pastreaza()
    else: [shutil.copyfile(os.path.join(O, nm), os.path.join(C, "wis2_baza_" + nm)) for nm in g.MG_FIS]      # liniile din main() pe d10b4a9
def opreste():
    try: g.scoate_wis2({"frames": []}, ""); return ""
    except Exception as e: return ", " + type(e).__name__
for nume, strica in (("1a. copia de bază lipsește", lambda C: [os.remove(os.path.join(C, x)) for x in os.listdir(C)]), ("1b. copia de bază nu are fișierul de date", lambda C: os.remove(os.path.join(C, "wis2_baza_mg_ultima.dat"))), ("1c. eroare la metadatele WIS2, copie de bază bună", None)):
    with tempfile.TemporaryDirectory() as d:
        O, C = d + "/radar", d + "/cache"; os.makedirs(O); os.makedirs(C)
        with mock.patch.multiple(g, OUT=O, CACHE=C):
            scrie(1, False); pastreaza(O, C); det = ""
            if strica: scrie(9, True); strica(C)
            else:
                dm = json.dumps
                def cade(x, *a, **k):
                    if isinstance(x, dict) and x.get("wis2"): raise OSError("metadate")
                    return dm(x, *a, **k)
                with mock.patch.object(g.json, "dumps", cade):
                    try: scrie(9, True)
                    except OSError: pass
                det = "după eroare %s; " % arata(stare(O))
            er = opreste(); s = stare(O); X[nume] = [bool(er) or (s is not None and s[0] != 1), det + "după oprire " + arata(s) + er]
r = np.random.default_rng(3); lo, la = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); R = np.full(o.GLON.shape, 1.0, np.float32); G = np.full(40, .5); T = np.full(40, 8.0)
with tempfile.TemporaryDirectory() as d, mock.patch.object(o, "RES_DIR", d), mock.patch.object(g, "RES", d):
    o.hourly_qpe(R, lo, la, G, "2026-12-24T12", T=T); z = o.hourly_qpe(R, lo, la, np.where(np.arange(40) < 11, G, np.nan), "2026-12-24T12", T=T)
    a, m = g.adjust_hour_1km(np.ones(g.GLAT.shape, np.float32), "2026122412"); n = int((np.abs(a - .5) < .01).sum()); X["2. pluviometre valide 40 → 11"] = [n > 0, "analiza nouă: %s; ploaia de 1 mm devine 0,5 mm în %d din %d celule" % (z, n, a.size)]
print(json.dumps(X, ensure_ascii=False))
