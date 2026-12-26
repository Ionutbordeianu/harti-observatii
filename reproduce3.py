"""Reproduce cele cinci probleme din auditul pe 76d770c, pe codul vechi și pe cel corectat. python reproduce3.py <cod vechi> <cod nou>"""
import json, os, subprocess, sys, tempfile
if len(sys.argv) == 3:
    R = [json.loads(subprocess.run([sys.executable, os.path.abspath(__file__), "copil", os.path.abspath(d), "x"], capture_output=True, text=True, env={**os.environ, "WIS2_MOD": "produse"}, check=True).stdout.splitlines()[-1]) for d in sys.argv[1:]]; rau = 0
    for k in R[0]: ok = R[0][k][0] and not R[1][k][0]; rau += not ok; print("REP| %s %s | înainte: %s | acum: %s" % ("✅" if ok else "❌", k, R[0][k][1], R[1][k][1]))
    print("REP| REZULTAT:", "PICĂ" if rau else "cele cinci probleme se reproduc pe codul vechi și nu mai apar pe cel nou"); sys.exit(bool(rau))
D = sys.argv[2]; os.chdir(D); sys.path.insert(0, D)
import copy, gzip, inspect, logging, textwrap
from datetime import datetime, timezone
from unittest import mock
import numpy as np, radar_galati as g, evaluare as e, drumuri as dr, obs_harti as o, wis2 as w
logging.disable(50); X = {}; A = datetime(2026, 12, 24, 12, tzinfo=timezone.utc); F = lambda v: np.full(g.GLAT.shape, v, np.float32); f = lambda v: np.full(g.GLAT[g.PSL].shape, v, np.float32)
s = inspect.getsource(g.main); i = s.index("    if wis2.MOD == \"produse\":\n        try:"); bl = textwrap.dedent(s[i:s.index("\n    try:  ", i)]); C = {"rate": F(2)}; nc = {"fc": [F(1)], "lag": False, "r0": None}; ext = {"f": {150: f(4), 180: None}, "C": {}}; N = {**vars(g), "C": C, "nc": nc, "ext": ext, "yw": None, "now": A, "m": "x", "t": A, "baza": None}
with mock.patch.object(g, "yw_factor", lambda now, p=False: (F(.5), "h", 5, 1)), mock.patch.object(g, "mg_write", lambda *a: None): N["mg_write"] = g.mg_write; exec(bl, N)      # termenul 180 e stricat: eroare la mijlocul corecției
v = (float(N["C"]["rate"].max()), float(N["nc"]["fc"][0].max()), float(N["ext"]["f"][150].max())); X["1. corecție întreruptă"] = [v != (2, 1, 4) and not N["baza"], "acum/+10/+150 min = %s mm/h (de bază 2/1/4), marcat WIS2: %s" % (v, bool(N["baza"]))]
with tempfile.TemporaryDirectory() as d:
    os.makedirs(d + "/data"); G = dict(lat0=float(g.GLAT[g.PSL].min()) - 1, lon0=float(g.GLON[g.PSL].min()) - 1, dlat=1.0, dlon=1.0, h=12, w=16); en = lambda v: dict(zip(("k0", "st", "d"), o.enc_field(np.full((12, 16), v, float), .1)))
    open(d + "/data/meta.js", "w").write("window.M=" + json.dumps({"hours": [5], "run": "2026122400", "grid": G, "wis2": True}) + ";"); open(d + "/data/h5.js", "w").write("window.D=window.D||{};window.D[5]=" + json.dumps({"f": {"t": en(7.7), "g": en(50)}}) + ";")
    with mock.patch.object(g, "HERE", d): r = g.wx_analysis()
    X["2. rezerva temperaturii/rafalei"] = [r is not None, "ia harta cu WIS2 (%.1f °C)" % float(np.nanmean(r["t"])) if r else "nu o ia; rămân modelele"]
with tempfile.TemporaryDirectory() as d:
    for x in ("radar", "cache", "qpe"): os.makedirs(d + "/" + x)
    ph = {"format": 2, "bounds": g.BOUNDS, "frames": [{"key": "202612241200", "t": "2026-12-24T12:00Z", "wis2": True}]}; open(d + "/radar/frames.json", "w").write(json.dumps(ph)); open(d + "/radar/202612241200_C.dat", "w").close()
    with mock.patch.multiple(g, HERE=d, OUT=d + "/radar", CACHE=d + "/cache", QPE=d + "/qpe", listing=lambda c: {}, migreaza_grila=lambda: None), mock.patch.object(w, "MOD", "oprit"), mock.patch.dict(os.environ, {"RADAR_SEPARAT": "1"}):
        try: g.main()
        except Exception as ex: pass
    n = len(json.load(open(d + "/radar/frames.json"))["frames"]); X["3. oprire fără volum radar nou"] = [n > 0, "%d cadre cu WIS2 rămase, fișierul imaginii %s" % (n, "rămas" if os.path.exists(d + "/radar/202612241200_C.dat") else "șters")]
with tempfile.TemporaryDirectory() as d:
    n = 2 * e.HALF + 1; P = lambda **k: dr.pack([(a, np.full((n, n), v, float), 100) for a, v in k.items()], n, n); os.makedirs(d + "/radar"); os.makedirs(d + "/radar_cache"); os.makedirs(d + "/ev"); q = ["f%d" % k for k in range(10, 121, 10)]
    open(d + "/radar/frames.js", "w").write("window.X=" + json.dumps({"frames": [{"key": "202612241200", "t": "2026-12-24T12:00Z", "nowcast": True, "wis2": True}]}) + ";"); open(d + "/radar/202612241200_N.dat", "wb").write(P(**{k: 9 for k in q})); open(d + "/radar/202612241200_C.dat", "wb").write(P(rate=9)); open(d + "/radar_cache/wis2_baza_202612241200.dat", "wb").write(P(rate=1, **{k: 1 for k in q[:3]})); S = []
    with mock.patch.multiple(e, HERE=d, ED=d + "/ev", save_pending=lambda *a: S.append(a), cells_radar=lambda *a: (np.array([5]), np.array([5]))): e.capture_radar(["a"], np.array([28.0]), np.array([45.4]))
    X["4. fișier de bază incomplet"] = [bool(S), "reține ploaie %.2f mm (de bază 1,00), marcată ca încheiată" % float(np.nanmax(S[0][6]["P"])) if S else "nu reține nimic și nu marchează"]
r = np.random.default_rng(3); lo, la = r.uniform(22, 28, 40), r.uniform(44.2, 47.5, 40); R = np.full(o.GLON.shape, 1.0, np.float32); a = np.zeros(40); a[:10] = 2.0; b = a[::-1].copy()
with tempfile.TemporaryDirectory() as d, mock.patch.object(o, "RES_DIR", d): p, q = (o.hourly_qpe(R, lo, la, z, "2026-12-24T12", T=np.full(40, 8.0))[0] for z in (a, b)); eg = bool(np.array_equal(p, q, equal_nan=True)); X["5. semnătura analizei orare, cu WIS2"] = [eg, "distribuții diferite → %s" % ("aceeași hartă" if eg else "hărți diferite")]
print(json.dumps(X, ensure_ascii=False))
