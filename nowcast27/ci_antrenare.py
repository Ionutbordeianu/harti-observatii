"""CI-Guard, prima probă a detectorului (PROTOCOL_CI, secțiunea 10): python ci_antrenare.py DOSAR_CUTII DOSAR_PREDICTORI. Zi lăsată afară; dezvoltare, nu admite nimic."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
import ci_arhiva as ca
S = lambda *a: print("CN|", *a, flush=True); UTC = dt.timezone.utc; H1 = dt.timedelta(hours=1); TER = (30, 60, 90, 120, 150, 180); T_ = lambda m: dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC)
ORA = ("sin", "cos"); NWP = ("rcape", "tcwv", "ploaie", "deficit", "gradient", "r700", "r500", "forfecare", "div925", "w700"); SAT = ("sub0", "sub20", "crestere", "acoperire", "fulgere30", "fulgere70", "k", "li"); VAR = {"CI-0": ORA, "CI-1": ORA + NWP, "CI-2": ORA + SAT, "CI-3": ORA + NWP + SAT}


def biliniar(C, la, lo, y, x):
    """C pe grila regulată (la, lo); NaN în afara ei"""
    i, j = (y - la[0]) / (la[1] - la[0]), (x - lo[0]) / (lo[1] - lo[0]); a, b = np.floor(i).astype(int), np.floor(j).astype(int); ok = (a >= 0) & (b >= 0) & (a < len(la) - 1) & (b < len(lo) - 1); a, b = np.where(ok, a, 0), np.where(ok, b, 0); u, v = i - a, j - b
    return np.where(ok, (1 - u) * (1 - v) * C[a, b] + u * (1 - v) * C[a + 1, b] + (1 - u) * v * C[a, b + 1] + u * v * C[a + 1, b + 1], np.nan)


def rulare(P, e):
    """ultima rulare cu TOATE termenele publicate până la emitere"""
    R = collections.defaultdict(list); [R[k.split("_")[0]].append(dt.datetime.fromisoformat(v)) for k, v in P.items()]; b = [r for r, v in R.items() if len(v) == 5 and max(v) <= e]; return max(b) if b else None


def din_model(N, P, e, L, la, lo):
    r = rulare(P, e)
    if r is None: return None
    h = (e + dt.timedelta(minutes=L - 15) - T_(r)).total_seconds() / 3600; s = [x for x in (6, 9, 12, 15) if x <= h]
    if not s or h > 18: return None
    s0 = s[-1]; w = (h - s0) / 3; g = lambda n, s_: biliniar(N["%s_%d_%s" % (r, s_, n)], N["la"], N["lo"], la, lo) if "%s_%d_%s" % (r, s_, n) in N else np.full(len(la), np.nan); f = lambda n: (1 - w) * g(n, s0) + w * g(n, s0 + 3); u, v = ((f(c + "_700") + f(c + "_500")) / 2 for c in "uv")
    return {"rcape": np.sqrt(np.maximum(f("mucape_sfc"), 0)), "tcwv": f("tcwv_sfc"), "ploaie": np.log1p(np.maximum(g("tp_sfc", s0 + 3) - g("tp_sfc", s0), 0) * (1000 if np.nanmax(N["%s_%d_tp_sfc" % (r, s0 + 3)]) < 2 else 1)), "deficit": f("2t_sfc") - f("2d_sfc"), "gradient": f("t_850") - f("t_500"), "r700": f("r_700"), "r500": f("r_500"), "forfecare": np.hypot(f("u_500") - f("u_925"), f("v_500") - f("v_925")), "div925": f("d_925") * 1e5, "w700": f("w_700")}, u, v


def vecini(A, k):
    from scipy.ndimage import uniform_filter; return uniform_filter(np.nan_to_num(A), k, mode="constant") * k * k
def din_satelit(Z, F, a, e, la, lo):
    """a = indicele emiterii în arhivă; la, lo = locul din care vine aerul. NaN = nemăsurat"""
    def frac(c, n): m = vecini(Z["n_pix"][a + c] * (np.isfinite(Z["n_pix"][a + c])), 3); v = vecini(Z[n][a + c], 3); return np.divide(v, m, out=np.full(m.shape, np.nan), where=m > 0)
    mp = vecini(Z["m_pix"][a], 3); cal = vecini(Z["m_calit_1"][a], 3); nor = vecini(Z["m_stare_2"][a] + Z["m_stare_3"][a], 3); ac = np.divide(nor, mp, out=np.full(mp.shape, np.nan), where=(mp > 0) & (cal >= .5 * mp)); s0, s20 = frac(0, "n_sub_273"), frac(0, "n_sub_253"); nec = np.nan_to_num(ac, nan=1.) - frac(0, "n_nor") > .3; s0[nec] = s20[nec] = np.nan; p0 = frac(-1, "n_sub_273") if a else np.full(s0.shape, np.nan)
    med = lambda A: np.divide(vecini(A, 3), m_ := vecini(np.isfinite(A).astype(float), 3), out=np.full(A.shape, np.nan), where=m_ > .5); fl = [x for x, (t, p) in zip(*F) if e - dt.timedelta(minutes=31) <= T_(t) and dt.datetime.fromisoformat(p) <= e]; fu = np.sum(fl, 0).astype(float) if len(fl) >= 2 else np.full(s0.shape, np.nan); G = {"sub0": s0, "sub20": s20, "crestere": s0 - p0, "acoperire": ac, "fulgere30": np.log1p(vecini(fu, 3)) if len(fl) >= 2 else fu, "fulgere70": np.log1p(vecini(fu, 7)) if len(fl) >= 2 else fu, "k": med(Z["g_k_index"][a]), "li": med(Z["g_lifted_index"][a])}
    c = ca.celula(la, lo); return {k: np.where(c >= 0, v.ravel()[np.maximum(c, 0)], np.nan) for k, v in G.items()}


def tabel(dc, dp):
    """rândurile: zi, termen, adevăr, domenii, predictori"""
    R = collections.defaultdict(list); nr = collections.Counter()
    for f in sorted(glob.glob(dc + "/**/cutii_*.npz", recursive=True)):
        zi = os.path.basename(f)[6:16]; q = np.load(f); fs, fn = (glob.glob(dp + "/**/%s_%s.npz" % (n, zi), recursive=True) for n in ("sat", "nwp")); nr["zile"] += 1; nr["zile fără satelit"] += not fs; nr["zile fără model"] += not fn
        if not fn: continue
        N = dict(np.load(fn[0])); P = json.loads(str(N.pop("publicat"))); Z = dict(np.load(fs[0])) if fs else None; la, lo = q["lat"].astype(float), q["lon"].astype(float)
        if Z: ST = {x["e"]: k for k, x in enumerate(json.loads(str(Z["stari"])))}; F = Z["fulgere"], json.loads(str(Z["fulgere_ore"]))
        for a, m in enumerate(map(str, q["emiteri"])):
            e = T_(m)
            for b, L in enumerate(TER):
                w = (q["clasa"][a, b] == 0) & ~q["tare"][a]; y = q["adevar"][a, b]; [nr.__setitem__("adevăr %d" % k, nr["adevăr %d" % k] + int((w & (y == k)).sum())) for k in range(4)]; w &= y <= 1
                if not w.any(): continue
                M = din_model(N, P, e, L, la[w], lo[w])
                if M is None: nr["emiteri × termene fără rulare publicată"] += 1; continue
                D, u, v = M; s = (L - 15) * 60; oy, ox = la[w] - v * s / 111e3, lo[w] - u * s / (111e3 * np.cos(np.radians(la[w]))); D.update(din_satelit(Z, F, ST[m], e, oy, ox) if Z and m in ST else {k: np.full(int(w.sum()), np.nan) for k in SAT}); h = 2 * np.pi * (e.hour + (e.minute + L - 15) / 60 + 1.8) / 24; D.update({"sin": np.full(int(w.sum()), np.sin(h)), "cos": np.full(int(w.sum()), np.cos(h))})
                [R[k].append(np.asarray(x, np.float32)) for k, x in D.items()]; R["zi"].append(np.full(int(w.sum()), int(zi.replace("-", "")))); R["L"].append(np.full(int(w.sum()), L)); R["y"].append((y[w] == 1).astype(np.int8)); [R["dom " + d].append(q["dom_%d" % i][w]) for i, d in enumerate(map(str, q["domenii"]))]
    return {k: np.concatenate(v) for k, v in R.items()}, nr


def pregateste(X, tr):
    """mediile și abaterile numai din zilele de învățare; lipsa → media și un indicator"""
    m = np.nanmean(X[tr], 0); m = np.nan_to_num(m); s = np.nanstd(X[tr], 0); s = np.where(np.nan_to_num(s) > 0, s, 1); n = ~np.isfinite(X); return np.hstack([(np.where(n, m, X) - m) / s, n[:, n[tr].any(0)].astype(float)])
def prag_csi(p, y):
    o = np.argsort(-p, kind="stable"); h = np.cumsum(y[o]); c = h / (np.arange(len(y)) + 1 + y.sum() - h); u = np.r_[np.diff(p[o]) != 0, True]; return p[o][np.argmax(np.where(u, c, -1))]


def main(dc, dp):
    from sklearn.ensemble import HistGradientBoostingClassifier as HG; from sklearn.linear_model import LogisticRegression as LR; from sklearn.metrics import average_precision_score as AP
    T, nr = tabel(dc, dp); S("numărători", dict(nr)); S("rânduri", len(T["y"]), "nașteri × emiteri", int(T["y"].sum())); DOM = {d: T["dom " + d] for d in ("România", "Galați 100 km", "Galați 60 km")}; g = np.random.default_rng(27); S("lipsă, %:", {k: round(100 * float((~np.isfinite(T[k])).mean()), 1) for k in NWP + SAT})
    for L in TER:
        l = T["L"] == L; y, z = T["y"][l].astype(int), T["zi"][l]; Zi = np.unique(z); P = {}; PG = {}
        for n, V in [*VAR.items(), ("CI-3 boosting", VAR["CI-3"])]:
            X = np.stack([T[k][l] for k in V], 1); p, pg = np.full(len(y), np.nan), np.full(len(y), np.nan)
            for d in Zi:
                te = z == d; tr = ~te
                if y[tr].sum() < 5: continue
                if "boost" in n: q = HG(max_iter=150, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=1., random_state=27).fit(X[tr], y[tr]).predict_proba(X)[:, 1]
                else: A = pregateste(X, tr); q = LR(C=1., max_iter=2000).fit(A[tr], y[tr]).predict_proba(A)[:, 1]
                p[te] = q[te]; pg[te] = prag_csi(q[tr], y[tr])
            P[n], PG[n] = p, pg
        for d, M in DOM.items():
            w = M[l] & np.isfinite(P["CI-0"]); zn = len(np.unique(z[w & (y == 1)])); S("+%d" % L, d, "| cutii", int(w.sum()), "nașteri", int(y[w].sum()), "zile cu nașteri", zn, "" if zn >= 10 else "| NECONCLUDENT: sub 10 zile")
            if not y[w].sum(): continue
            ix = [np.where(w & (z == q))[0] for q in Zi]; B = {n: np.array([((p[i] - y[i]) ** 2).sum() for i in ix]) for n, p in P.items()}; tr = g.integers(0, len(Zi), (2000, len(Zi)))
            for n, p in P.items():
                a = p[w] >= PG[n][w]; o = y[w] == 1; k = int(o.sum()); od = np.argsort(-p[w], kind="stable"); fa = np.cumsum(~o[od]); r = int(o[od][:np.searchsorted(fa, k, "right")].sum()); b = 1 - B[n][tr].sum(1) / B["CI-0"][tr].sum(1); S("   %-13s" % n, "H %d M %d FA %d TN %d" % ((a & o).sum(), (~a & o).sum(), (a & ~o).sum(), (~a & ~o).sum()), "| la FA = %d: H %d" % (k, r), "| Brier față de CI-0: %+.4f [%+.4f, %+.4f]" % (1 - B[n].sum() / B["CI-0"].sum(), *np.nanpercentile(b, [2.5, 97.5])), "| precizie–detectare %.4f (frecvența %.4f)" % (AP(o, p[w]), o.mean()), "| calibrare: media p %.4f" % p[w].mean())
        X = pregateste(np.stack([T[k][l] for k in VAR["CI-3"]], 1), np.ones(len(y), bool)); c = LR(C=1., max_iter=2000).fit(X, y).coef_[0]; S("   coeficienți CI-3, standardizați, toate zilele (descriere):", {k: round(float(v), 2) for k, v in zip(VAR["CI-3"], c)})
if __name__ == "__main__": main(*sys.argv[1:])
