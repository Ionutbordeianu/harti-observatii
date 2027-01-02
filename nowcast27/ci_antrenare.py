"""CI-Guard, prima probă a detectorului, versiunea 2 (PROTOCOL_CI, secțiunile 10 și 11; PROTOCOL_CI_NEXT, pasul N1): python ci_antrenare.py DOSAR_CUTII DOSAR_PREDICTORI. DIAGNOSTIC de dezvoltare; nu admite nimic."""
import collections, datetime as dt, glob, json, os, sys, time
import numpy as np
import ci_arhiva as ca
S = lambda *a: print("CN|", *a, flush=True); UTC = dt.timezone.utc; TER = (30, 60, 90, 120, 150, 180); T_ = lambda m: dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC); REST = 20
ORA = ("sin", "cos"); NWP = ("rcape", "tcwv", "ploaie", "deficit", "gradient", "r700", "r500", "forfecare", "div925", "w700"); SAT = ("sub0", "sub20", "crestere", "acoperire", "fulgere30", "fulgere70", "k", "li"); FIX = tuple(x + "_fix" for x in SAT); N1 = ("rcape_ml", "cin", "are_ncl", "dcin", "dtcwv", "conv", "flux", "w850", "dthetae")
VAR = {"CI-0": ORA, "CI-1": ORA + NWP, "CI-2F": ORA + FIX, "CI-2V": ORA + SAT, "CI-3": ORA + NWP + SAT, "N1": ORA + NWP + SAT + N1}; DOM = ("România", "Galați 100 km", "Galați 60 km")


def biliniar(C, la, lo, y, x):
    """C pe grila regulată (la, lo); NaN în afara ei"""
    i, j = (y - la[0]) / (la[1] - la[0]), (x - lo[0]) / (lo[1] - lo[0]); a, b = np.floor(i).astype(int), np.floor(j).astype(int); ok = (a >= 0) & (b >= 0) & (a < len(la) - 1) & (b < len(lo) - 1); a, b = np.where(ok, a, 0), np.where(ok, b, 0); u, v = i - a, j - b
    return np.where(ok, (1 - u) * (1 - v) * C[a, b] + u * (1 - v) * C[a + 1, b] + (1 - u) * v * C[a, b + 1] + u * v * C[a + 1, b + 1], np.nan)


def rulare(MF, e):
    """ultima rulare completă, cu ora publicării cunoscută și cel mult egală cu emiterea; altfel None"""
    b = [r for r, m in MF.items() if m["complet"] and m["publicat"] and dt.datetime.fromisoformat(m["publicat"]) <= e]; return max(b) if b else None


def thetae(T, q, p): r = q / (1 - q); return T * (1000 / p) ** .2854 * np.exp(2.5e6 * r / (1005.7 * T))
class Model:
    """câmpurile unei zile, cu mediul N1 calculat o singură dată pe rulare și termen"""
    def __init__(s, N): s.N = N; s.MF = json.loads(str(N["manifest"])); s.la, s.lo = N["la"], N["lo"]; s.m = {}
    def camp(s, r, t, n): return s.N["%s_%d_%s" % (r, t, n)]
    def mediu(s, r, t):
        if (r, t) not in s.m:
            import cape_ajustat as cj
            g = lambda n: s.camp(r, t, n).astype(float); sh = g("sp_sfc").shape; f = lambda a: a.ravel(); NIV = (1000, 925, 850, 700, 600, 500, 400, 300); Tn = np.stack([f(g("t_%d" % k)) for k in NIV], 1); Q = np.stack([f(g("q_%d" % k)) for k in NIV], 1); RH = 100 * np.maximum(Q, 0) / cj.qs(Tn, np.array(NIV, float)[None]); p, T, q = cj.profil(f(g("sp_sfc")) / 100, f(g("2t_sfc")), f(g("2d_sfc")), NIV, Tn, RH); c, i = cj.cape_cin(p, T, q); ok = np.isfinite(c); X = {"rcape_ml": np.where(ok, np.sqrt(np.maximum(c, 0)), np.nan), "cin": np.where(ok, np.where(np.isfinite(i), np.minimum(i, 300), 300), np.nan), "are_ncl": np.where(ok, np.isfinite(i).astype(float), np.nan)}; X = {k: v.reshape(sh) for k, v in X.items()}
            sub = lambda k: g("sp_sfc") / 100 > k; D = np.stack([np.where(sub(k), -g("d_%d" % k), np.nan) for k in (1000, 925, 850)]); Qj = np.stack([np.where(sub(k), g("q_%d" % k), np.nan) for k in (1000, 925, 850)])      # nivelurile de sub pământ nu există
            import warnings
            with warnings.catch_warnings(): warnings.simplefilter("ignore"); X["conv"] = np.nanmean(D, 0) * 1e5; X["flux"] = np.nanmean(D * Qj, 0) * 1e7
            X["w850"] = np.where(sub(850), g("w_850"), np.nan); X["dthetae"] = np.where(sub(850), thetae(g("t_850"), g("q_850"), 850.), np.nan) - thetae(g("t_500"), g("q_500"), 500.); X["tcwv"] = g("tcwv_sfc"); s.m[r, t] = X
        return s.m[r, t]
    def predictori(s, e, L, la, lo):
        """(predictorii, vântul 700–500) sau None. Precipitația: diferența cumulului, în mm, după unitatea verificată la citire"""
        r = rulare(s.MF, e)
        if r is None: return None
        h = (e + dt.timedelta(minutes=L - 15) - T_(r)).total_seconds() / 3600; T = [x for x in (6, 9, 12, 15) if x <= h]
        if not T or h > 18: return None
        a = T[-1]; w = (h - a) / 3; z = lambda C: biliniar(C, s.la, s.lo, la, lo); f = lambda n: (1 - w) * z(s.camp(r, a, n)) + w * z(s.camp(r, a + 3, n)); u, v = ((f(c + "_700") + f(c + "_500")) / 2 for c in "uv"); m = lambda n: (1 - w) * z(s.mediu(r, a)[n]) + w * z(s.mediu(r, a + 3)[n]); d3 = lambda n: z(s.mediu(r, a + 3)[n]) - z(s.mediu(r, a)[n])      # evoluția în cele 3 ore care cuprind valabilitatea, din aceeași rulare
        return {"rcape": np.sqrt(np.maximum(f("mucape_sfc"), 0)), "tcwv": f("tcwv_sfc"), "ploaie": np.log1p(np.maximum(z(s.camp(r, a + 3, "tp_sfc")) - z(s.camp(r, a, "tp_sfc")), 0)), "deficit": f("2t_sfc") - f("2d_sfc"), "gradient": f("t_850") - f("t_500"), "r700": f("r_700"), "r500": f("r_500"), "forfecare": np.hypot(f("u_500") - f("u_925"), f("v_500") - f("v_925")), "div925": f("d_925") * 1e5, "w700": f("w_700"), **{n: m(n) for n in ("rcape_ml", "cin", "are_ncl", "conv", "flux", "w850", "dthetae")}, "dcin": d3("cin"), "dtcwv": d3("tcwv")}, u, v


def vecini(A, k):
    from scipy.ndimage import uniform_filter; return uniform_filter(np.nan_to_num(A), k, mode="constant") * k * k
def harti_satelit(Z, F, a, e):
    """hărțile predictorilor la emiterea a. NaN = nemăsurat"""
    def frac(c, n): m = vecini(Z["n_pix"][a + c], 3); return np.divide(vecini(Z[n][a + c], 3), m, out=np.full(m.shape, np.nan), where=m > .5)
    mp = vecini(Z["m_pix"][a], 3); cal = vecini(Z["m_calit_1"][a], 3); ac = np.divide(vecini(Z["m_stare_2"][a] + Z["m_stare_3"][a], 3), mp, out=np.full(mp.shape, np.nan), where=(mp > .5) & (cal >= .5 * mp)); s0, s20 = frac(0, "n_sub_273"), frac(0, "n_sub_253"); nec = np.nan_to_num(ac, nan=1.) - frac(0, "n_nor") > .3; s0[nec] = s20[nec] = np.nan; p0 = frac(-1, "n_sub_273") if a else np.full(s0.shape, np.nan)
    med = lambda A: np.divide(vecini(A, 3), m_ := vecini(np.isfinite(A).astype(float), 3), out=np.full(A.shape, np.nan), where=m_ > .5); fl = [x for x, (t, p) in zip(*F) if e - dt.timedelta(minutes=31) <= T_(t) and dt.datetime.fromisoformat(p) <= e]; fu = np.sum(fl, 0).astype(float) if len(fl) >= 2 else None; gol = np.full(s0.shape, np.nan)
    return {"sub0": s0, "sub20": s20, "crestere": s0 - p0, "acoperire": ac, "fulgere30": gol if fu is None else np.log1p(vecini(fu, 3)), "fulgere70": gol if fu is None else np.log1p(vecini(fu, 7)), "k": med(Z["g_k_index"][a]), "li": med(Z["g_lifted_index"][a])}
def la_loc(G, la, lo): c = ca.celula(la, lo); return {k: np.where(c >= 0, v.ravel()[np.maximum(c, 0)], np.nan) for k, v in G.items()}


def tabel(dc, dp):
    """toate oportunitățile din clasa nouă; lipsa unei surse NU scoate nimic (B47-13). nr: numărătorile pe (termen, domeniu)"""
    R = collections.defaultdict(list); nr = collections.defaultdict(collections.Counter); zile = []; g = np.random.default_rng(2027)
    for f in sorted(glob.glob(dc + "/**/cutii_*.npz", recursive=True)):
        zi = os.path.basename(f)[6:16]; zile.append(zi); q = np.load(f); fs, fn = (glob.glob(dp + "/**/%s_%s.npz" % (n, zi), recursive=True) for n in ("sat", "nwp")); M = Model(dict(np.load(fn[0]))) if fn else None; Z = dict(np.load(fs[0])) if fs else None; la, lo = q["lat"].astype(float), q["lon"].astype(float); D = {d: q["dom_%d" % i].astype(bool) for i, d in enumerate(map(str, q["domenii"]))}; C, A = q["clasa"], q["adevar"]; t0 = time.time()
        if Z: ST = {x["e"]: k for k, x in enumerate(json.loads(str(Z["stari"])))}; F = Z["fulgere"], json.loads(str(Z["fulgere_ore"]))
        for a, m in enumerate(map(str, q["emiteri"])):
            e = T_(m); G = harti_satelit(Z, F, ST[m], e) if Z and m in ST else None
            for b, L in enumerate(TER):
                w0 = (C[a, b] == 0) & ~q["tare"][a]; y = A[a, b]; w = w0 & (y <= 1); n = int(w.sum()); P = M.predictori(e, L, la[w], lo[w]) if M and n else None
                for d in DOM:
                    k = nr[L, d]; x = w0 & D[d]; k["planificate"] += int(x.sum())
                    for i, t in enumerate(("fără naștere", "cu naștere", "nesigure", "nemăsurate")): k[t] += int((x & (y == i)).sum())
                    x = w & D[d]; k["judecate, fără deplasare radar"] += int(x.sum()) * (not q["deplasare"][a])
                    if P is None: k["fără model: negative"] += int((x & (y == 0)).sum()); k["fără model: nașteri"] += int((x & (y == 1)).sum())
                    if G is None: k["fără satelit: negative"] += int((x & (y == 0)).sum()); k["fără satelit: nașteri"] += int((x & (y == 1)).sum())
                if not n: continue
                gol = np.full(n, np.nan); X = dict.fromkeys(NWP + N1 + SAT + FIX, gol)
                if G: X.update({k + "_fix": v for k, v in la_loc(G, la[w], lo[w]).items()})
                if P:
                    X.update(P[0])
                    if G: s = (L - 15) * 60; X.update(la_loc(G, la[w] - P[2] * s / 111e3, lo[w] - P[1] * s / (111e3 * np.cos(np.radians(la[w])))))
                SB = np.isfinite(X["sub0_fix"]) & (np.isfinite(X["sub0"]) if P else True); MO = {"scanarea lipsă": np.full(n, G is None), "norii nemăsurați pe loc": np.full(n, G is not None) & ~np.isfinite(X["sub0_fix"]), "norii nemăsurați la locul mutat": np.full(n, bool(G and P)) & np.isfinite(X["sub0_fix"]) & ~np.isfinite(X["sub0"])}; assert (sum(m.astype(int) for m in MO.values()) == ~SB).all()      # B47-17: aceeași condiție cu care se alege detectorul
                for d in DOM:
                    for t_, m in MO.items():
                        for j, s_ in ((0, "negative"), (1, "nașteri")): nr[L, d]["satelit nefolosibil, %s: %s" % (t_, s_)] += int((m & D[d][w] & (y[w] == j)).sum())
                h = 2 * np.pi * (e.hour + (e.minute + L - 15) / 60 + 1.8) / 24; X["sin"], X["cos"] = np.full(n, np.sin(h)), np.full(n, np.cos(h)); [R[k].append(np.asarray(v, np.float32)) for k, v in X.items()]; R["zi"].append(np.full(n, (dt.date.fromisoformat(zi) - dt.date(2026, 7, 1)).days, np.int16)); R["L"].append(np.full(n, L, np.int16)); R["y"].append((y[w] == 1).astype(np.int8)); R["em"].append(np.full(n, a, np.int16)); R["model"].append(np.full(n, P is not None)); R["sat"].append(SB); R["rest"].append(g.random(n) < 1 / REST); [R["dom " + d].append(D[d][w]) for d in DOM]
        S(zi, "%.0f s" % (time.time() - t0), "model" if M else "FĂRĂ MODEL", "satelit" if Z else "FĂRĂ SATELIT", "| rulări bune:", sum(x["complet"] and bool(x["publicat"]) for x in M.MF.values()) if M else 0)
    return {k: np.concatenate(v) for k, v in R.items()}, nr, zile


def pregateste(X, tr):
    """mediile și abaterile numai din zilele de învățare; lipsa → media și un indicator"""
    m = np.nan_to_num(np.nanmean(X[tr], 0)); s = np.nan_to_num(np.nanstd(X[tr], 0)); s = np.where(s > 0, s, 1); n = ~np.isfinite(X); return np.hstack([(np.where(n, m, X) - m) / s, n[:, n[tr].any(0)].astype(float)])
def prag_csi(p, y, w=None):
    """pragul cu CSI maxim; w = ponderile (negativele rărite)"""
    w = np.ones(len(p)) if w is None else w; o = np.argsort(-p, kind="stable"); h = np.cumsum((w * y)[o]); f = np.cumsum((w * (1 - y))[o]); c = h / (f + (w * y).sum()); u = np.r_[np.diff(p[o]) != 0, True]; return p[o][np.argmax(np.where(u, c, -1))]
def blocuri(zi): return zi // 3
def pliuri(zi, fel):
    """(învățare, judecată): blocuri de 3 zile cu o zi tampon de fiecare parte; sau cronologic, numai din trecut, de la 1 august (ziua 31)"""
    for b in np.unique(blocuri(zi)):
        te = blocuri(zi) == b; a, c = b * 3, b * 3 + 2
        if fel == "bloc": yield (zi < a - 1) | (zi > c + 1), te
        elif a + 2 >= 31: yield zi < a - 1, te & (zi >= 31)


def judeca(nume, y, P, PG, z, w, g):
    """scorurile tuturor variantelor pe ACELEAȘI cutii w"""
    from sklearn.metrics import average_precision_score as AP
    o = y[w] == 1; k = int(o.sum()); zn = len(np.unique(z[w][o])); S("  ", nume, "| cutii", int(w.sum()), "nașteri", k, "zile cu nașteri", zn, "blocuri", len(np.unique(blocuri(z[w]))), "" if zn >= 10 else "| FĂRĂ VERDICT: sub 10 zile")
    if not k: return
    B = np.unique(blocuri(z[w]), return_inverse=True)[1]; nb = B.max() + 1; tr = g.integers(0, nb, (2000, nb)); su = lambda x: np.bincount(B, x, nb)[tr].sum(1); b0 = (P["CI-0"][w] - o) ** 2; O = su(o.astype(float)); ic = lambda x: "[%.4f, %.4f]" % tuple(np.nanpercentile(x, [2.5, 97.5])); ref = {}
    for n in P:
        p = P[n][w]; a = p >= PG[n][w]; q = (p - o) ** 2; ref[n] = q; od = np.argsort(-p, kind="stable"); r = int(o[od][:k].sum())                                     # B47-19: atâtea ALARME câte nașteri, nu atâtea alarme false
        bs = 1 - su(q) / su(b0)
        S("     %-22s H %d M %d FA %d TN %d POD %.3f %s | Brier față de CI-0 %+.5f %s | precizie–detectare %.5f, frecvența %.5f | media p %.5f | ORACOL, diagnostic: H %d din %d alarme în total" % (n, (a & o).sum(), (~a & o).sum(), (a & ~o).sum(), (~a & ~o).sum(), (a & o).sum() / k, ic(su((a & o).astype(float)) / np.maximum(O, 1e-9)), 1 - q.sum() / b0.sum(), ic(bs), AP(o, p), o.mean(), p.mean(), r, k))
    if "N1" in ref: S("     N1 față de CI-3, Brier: %+.5f %s" % (1 - ref["N1"].sum() / ref["CI-3"].sum(), ic(1 - su(ref["N1"]) / su(ref["CI-3"]))))


def main(dc, dp):
    from sklearn.ensemble import HistGradientBoostingClassifier as HG; from sklearn.linear_model import LogisticRegression as LR
    T, nr, zile = tabel(dc, dp); g = np.random.default_rng(27); S("DIAGNOSTIC DE DEZVOLTARE, retrospectiv; ora publicării modelului este un proxy. zile", len(zile), "rânduri", len(T["y"])); S("lipsă, %, din toate cutiile:", {k: round(100 * float((~np.isfinite(T[k])).mean()), 1) for k in NWP + N1 + SAT})
    for (L, d), k in sorted(nr.items()): S("OPORTUNITĂȚI +%d %s" % (L, d), dict(k))
    for fel in ("bloc", "cronologic"):
        S("=====", "blocuri de 3 zile lăsate afară (învață și din viitor)" if fel == "bloc" else "CRONOLOGIC: numai din trecut, de la 1 august")
        for L in TER:
            l = np.where(T["L"] == L)[0]; y, z = T["y"][l].astype(int), T["zi"][l]; P, PG = {}, {}; ar = {"model": T["model"][l], "sat": T["sat"][l]}
            for n, V in [*VAR.items(), ("CI-3 boosting", VAR["CI-3"])]:
                X = np.stack([T[k][l] for k in V], 1).astype(float); p, pg = np.full(len(y), np.nan), np.full(len(y), np.nan); cu = np.ones(len(y), bool)
                if n in ("CI-1", "CI-2V", "CI-3", "N1", "CI-3 boosting"): cu &= ar["model"]
                if n in ("CI-2F", "CI-2V", "CI-3", "N1", "CI-3 boosting"): cu &= ar["sat"]
                for tr, te in pliuri(z, fel):
                    tr = tr & cu & ((y == 1) | T["rest"][l])
                    if y[tr].sum() < 10: continue
                    we = np.where(y[tr] == 1, 1., REST)
                    if "boost" in n: q = HG(max_iter=150, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=1., random_state=27).fit(X[tr], y[tr], sample_weight=we); qa, qb = q.predict_proba(X[tr])[:, 1], q.predict_proba(X[te])[:, 1]
                    else: A = pregateste(np.vstack([X[tr], X[te]]), np.r_[np.ones(tr.sum(), bool), np.zeros(te.sum(), bool)]); q = LR(C=1., max_iter=3000).fit(A[:tr.sum()], y[tr], sample_weight=we); r_ = q.predict_proba(A)[:, 1]; qa, qb = r_[:tr.sum()], r_[tr.sum():]
                    p[te], pg[te] = qb, prag_csi(qa, y[tr], we)
                p[~cu] = np.nan; P[n], PG[n] = p, pg
            Pf, Gf = P["CI-3"].copy(), PG["CI-3"].copy(); sursa = np.where(np.isfinite(Pf), 0, -1)
            for i, n in enumerate(("CI-1", "CI-2F", "CI-0"), 1): u = ~np.isfinite(Pf); Pf[u], Gf[u] = P[n][u], PG[n][u]; sursa[u & np.isfinite(Pf)] = i
            jud = np.isfinite(P["CI-0"]); com = np.logical_and.reduce([np.isfinite(p) for p in P.values()])
            for d in DOM:
                D = T["dom " + d][l]; S("+%d %s | rezerva folosită: CI-3 %d, CI-1 %d, CI-2F %d, CI-0 %d" % (L, d, *(int((D & (sursa == i)).sum()) for i in range(4)))); judeca("MASCA COMUNĂ", y, P, PG, z, D & com, g); judeca("SISTEMUL ÎNTREG, cu rezerve", y, {"CI-0": P["CI-0"], "sistemul întreg": Pf}, {"CI-0": PG["CI-0"], "sistemul întreg": Gf}, z, D & jud, g)
            if fel == "bloc": u = T["model"][l] & T["sat"][l] & ((y == 1) | T["rest"][l]); X = pregateste(np.stack([T[k][l][u] for k in VAR["N1"]], 1).astype(float), np.ones(int(u.sum()), bool)); c = LR(C=1., max_iter=3000).fit(X, y[u], sample_weight=np.where(y[u] == 1, 1., REST)).coef_[0]; S("   coeficienții N1, standardizați, toate zilele, numai descriere:", {k: round(float(v), 2) for k, v in zip(VAR["N1"], c)})
if __name__ == "__main__": main(*sys.argv[1:])
