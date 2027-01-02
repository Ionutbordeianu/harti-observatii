"""Constatările din mandat, secțiunea 6, refăcute pe codul producției la SHA-ul fixat. Câmpuri sintetice; codul operațional este numai citit și rulat, cu fișierele într-un dosar temporar."""
import json, os, subprocess, sys, tempfile
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(A); sys.path[:0] = [A, R]; SHA = "178aeffc251271810e88645fa405a91f1d8b8d0a"
import radar_galati as g, evaluator as e
P = lambda *a: print("RE|", *a, flush=True); rau = []
def v(ce, ok, d=""): P("DA" if ok else "NU", ce, d); ok or rau.append(ce)
h = subprocess.run(["git", "-C", R, "diff", "--quiet", SHA, "--", "radar_galati.py"]).returncode; v("radar_galati.py este cel de la %s" % SHA[:12], h == 0)
D = tempfile.TemporaryDirectory(); g.CACHE = D.name; g.NL_VPATH = D.name + "/v.json"; g.NL_RPATH = D.name + "/r.json"; m, m0 = "202607151500", "202607151300"; C = {}; g.load_comp = lambda k, kind="": None if kind else C.get(k)
Y, X = np.mgrid[0:g.GH, 0:g.GW]; cy, cx = g.PR0 + g.PH // 2, g.PC0 + g.PW // 2; blob = lambda y, x, r, i: np.where(np.hypot(Y - y, X - x) <= r, i, 0.).astype(np.float32)
# 1. pragul de 200 de pixeli
def n_pix(n): F = np.zeros((g.GH, g.GW), np.float32); F[cy:cy + 20, cx:cx + 10].ravel(); q = F[cy:cy + 20, cx:cx + 10]; k = np.arange(200).reshape(20, 10) < n; q[k] = 20; return F
for n in (199, 200):
    F = n_pix(n); C.update({k: F for k in ("202607151450", "202607151455", m)}); r = g.nowcast(m); P("ecouri", n, "→ deplasare:", r["mot"] is not None, r.get("why", ""))
    if n == 199: v("199 de pixeli umezi: deplasarea nu se estimează, deci nu există prognoză radar", r["mot"] is None and "prea puține" in r["why"])
    else: v("200 de pixeli: pragul este trecut; motivul, dacă nu se estimează, este altul", "prea puține" not in r.get("why", ""))
# câte celule reale mici cad sub prag: o celulă rotundă
P("o singură celulă rotundă sub prag are raza de cel mult %.1f km" % np.sqrt(200 / np.pi))
# 2. două celule care se mișcă diferit: câmpul netezit
def scena(dt): a = blob(cy - 60, cx - 60 + 50 * dt / 60, 12, 10) + blob(cy - 60, cx + 50 * dt / 60, 12, 10) + blob(cy + 0, cx - 60 + 50 * dt / 60, 12, 10) + blob(cy, cx + 50 * dt / 60, 12, 10); return a + blob(cy + 45 + 40 * dt / 60, cx + 30, 9, 30)
C = {k: scena(t) for k, t in (("202607151450", 0), ("202607151455", 5), (m, 10))}; g.load_comp = lambda k, kind="": None if kind else C.get(k); r = g.nowcast(m)
if r["mot"]:
    y1 = int(cy + 45 + 40 * 10 / 60); u, w = float(r["mot"]["u"][y1, cx + 30]), float(r["mot"]["v"][y1, cx + 30]); er = np.hypot(u - 0, w + 40); P("celula cu altă mișcare: reală 0 / −40 km/h, estimată %.0f / %.0f km/h; eroare %.0f km/h, adică %.0f km la +2 h" % (u, w, er, 2 * er)); v("mișcarea unei celule izolate, diferită de grup, este trasă spre cea a grupului (eroare > 20 km/h)", er > 20)
    out = g.nowcast_lag({"mot": r["mot"]}, {"rate": C[m], "valid": np.isfinite(C[m]), "cls": np.full(C[m].shape, 5), "Z": np.where(C[m] > 0, 40., 0.)}) if True else None; mx = max(float(np.nansum(F >= .5)) for F in out["fc"]); a0 = float((C[m] >= .5).sum()); F = out["fc"][-1]; uscat = C[m] == 0
    # 3. extrapolarea nu creează ploaie: valorile prognozate nu depășesc niciodată maximul imaginii de acum, iar o scenă goală rămâne goală
    z = g.nowcast_lag({"mot": r["mot"]}, {"rate": np.zeros_like(C[m]), "valid": np.ones(C[m].shape, bool), "cls": np.full(C[m].shape, 5), "Z": np.zeros_like(C[m])}); v("produsul 0–3 h nu creează precipitații: din câmp gol rezultă câmp gol la toate cele 36 de termene", max(float(np.nanmax(F)) for F in z["fc"]) == 0); v("intensitatea nu crește peste cea de acum", max(float(np.nanmax(F)) for F in out["fc"]) <= float(C[m].max()) + 1e-4, "aria %.0f → cel mult %.0f km²" % (a0, mx))
# 4. evaluarea exclude cazurile uscate
def nl(prog, pers, obs):
    for f in os.listdir(D.name): os.remove(D.name + "/" + f)
    np.savez_compressed(D.name + "/nl_%s.npz" % m0, **{"f%d" % L: prog[g.PSL].astype(np.float16) for L in g.NL_LEADS}, p=pers[g.PSL].astype(np.float16)); V = g.nl_verify(m, obs); return [x for x in V["v"] if x[1] == 120][0]
z0 = np.zeros((g.GH, g.GW), np.float32); f = z0.copy(); f[cy:cy + 20, cx:cx + 20] = 5; x = nl(f, z0, z0); v("nl_verify: 400 de pixeli prognozați greșit într-o zonă uscată nu intră în scor", x[2] == 0, x); o = z0.copy(); o[cy:cy + 7, cx:cx + 7] = 20; x = nl(z0, z0, o); v("nl_verify: o celulă observată de 49 de pixeli, ratată complet, nu intră în scor", x[2] == 0, x)
E = e.Evaluare("nou", praguri=(.5,), scari=(9, 31)); dom = g.INSIDE; [E.adauga(k, k, 120, b[g.PSL], {"nou": a[g.PSL]}, dom) for k, a, b in (("fals", f, z0), ("ratat", z0, o))]; T = E.total(120, "toate", "nou", .5); v("evaluatorul experimental numără ambele: 400 de alarme false, 49 de ratări", T[2] == 400 and T[1] == 49, T.tolist())
# 5. sm_verify: lipsa extrapolării devine zero; cazurile sub 0,2 % umede se exclud
s = open(R + "/radar_galati.py", encoding="utf-8").read().split("\n"); L = [i + 1 for i, q in enumerate(s) if 'np.where(np.isfinite(F["E"]), F["E"], 0.0)' in q]; v("sm_verify și verificarea modelelor: extrapolarea lipsă este numărată ca „fără ploaie”", len(L) >= 1, "radar_galati.py:%s" % L); L = [i + 1 for i, q in enumerate(s) if ">= 0.002" in q]; v("sm_verify: cazurile cu sub 0,2 % suprafață umedă nu intră în scor", len(L) >= 2, "radar_galati.py:%s" % L)
P("REZULTAT", "toate constatările se confirmă" if not rau else "nu se confirmă: %s" % rau); sys.exit(bool(rau))
