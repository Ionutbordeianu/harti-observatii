"""PR #45, poarta de fidelitate. 1. inregistreaza(): reține intrările și ieșirile funcției operaționale seamless, chiar în timpul rulării motorului. 2. În alt proces: aceeași funcție, neschimbată,
   alimentată numai din ce s-a reținut → trebuie să dea aceleași câmpuri. 3. Aceeași funcție fără modelele care lipsesc vara (ALARO, IMGW) → cât diferă referința aproximativă de producție."""
import glob, os, pickle, sys
import numpy as np


def inregistreaza(rg, D):
    f0, sr, si = rg.seamless, rg.sm_rate, rg.imgw_rate; A = {}

    def seamless(m, t, nc):
        J = {"runs": {}, "rate": {}, "irate": {}, "camp": {}}
        def tine(F):
            if F is None: return None
            i = id(F); A[i] = F; J["camp"].setdefault(i, np.asarray(F, np.float32).copy()); return i
        runs = rg.sm_runs
        def sm_runs(mi, tt): r = runs(mi, tt); J["runs"][mi] = list(r); return r
        def sm_rate(k, tt): F = sr(k, tt); J["rate"][k, tt] = tine(F); return F
        def imgw_rate(x, tt): F = si(x, tt); J["irate"][x["name"], tt] = tine(F); return F
        rg.sm_runs, rg.sm_rate, rg.imgw_rate = sm_runs, sm_rate, imgw_rate
        try: V = pickle.dumps(rg._sm_load_verif()); out = f0(m, t, nc)
        finally: rg.sm_runs, rg.sm_rate, rg.imgw_rate = runs, sr, si
        if out is None: print("FIX| poarta: seamless a întors None la", m); return out
        nn = None if nc is None else {"mot": nc.get("mot"), "fc": nc.get("fc")}; q = {"m": m, "t": t, "nc": nn, "V": V, "R0f": rg.load_comp(m), "J": J, "imgw": [{"name": x["name"], "lab": x["lab"]} for x in (rg.imgw_models(t, rg.load_comp(m)[rg.PSL], rg.INSIDE & np.isfinite(rg.load_comp(m)[rg.PSL])) or [])],
             "out": {k: {L: np.asarray(F).copy() for L, F in out[k].items()} for k in ("f", "C", "E", "R")}, "w": out["w"], "cal": out["cal"], "s0": out["s0"], "imgw_stat": out["imgw"], "run": out["run"]}
        with open(os.path.join(D, "p_%s.pkl" % m), "wb") as fh: pickle.dump(q, fh, 4)
        print("FIX| poarta: reținut", m, "termene", len(q["out"]["f"]), "modele:", q["run"], "| calibrare", q["cal"], "| IMGW", q["imgw_stat"]); return out
    rg.seamless = seamless


def refa(rg, q, fara=()):
    """funcția operațională seamless, neschimbată, cu furnizorii de date înlocuiți; fara = numele modelelor scoase"""
    J = q["J"]; V = pickle.loads(q["V"]); g = lambda i: None if i is None else J["camp"][i].copy(); nume = [m[0] for m in rg.SM_MODELS]
    rg.load_comp = lambda m: q["R0f"].copy(); rg._sm_load_verif = lambda: pickle.loads(q["V"]); rg.sm_runs = lambda mi, t: [] if nume[mi] in fara else list(J["runs"][mi]); rg.sm_rate = lambda k, t: g(J["rate"][k, t]); rg.sm_cleanup = lambda k: None; rg.imgw_rate = lambda x, t: g(J["irate"].get((x["name"], t)))

    def imgw_models(t, R0, Vis):
        o = []
        for x in q["imgw"]:
            if x["name"] in fara or "IMGW" in fara: continue
            N0 = rg.imgw_rate(x, t)
            if N0 is None: continue
            Vm = Vis & np.isfinite(N0); y = {**x, "imgw": True, "lag": 0, "k": ("imgw", x["name"])}; y["ph"] = rg.sm_phase(N0, R0, Vm); y["Q"] = rg.sm_qmap(rg.sm_shift(N0, y["ph"]), R0, Vm); o.append(y)
        return o
    rg.imgw_models = imgw_models; return rg.seamless(q["m"], q["t"], q["nc"])


def compara(A, B, M, pr=.5):
    """umed = ≥ prag în cel puțin una dintre părți; NaN la numai una dintre părți se numără separat"""
    a, b = A[M], B[M]; k = np.isfinite(a) & np.isfinite(b); d = np.abs(a[k] - b[k]); u, v = a[k] >= pr, b[k] >= pr; w = u | v
    return {"puncte": int(M.sum()), "nan diferit": int((np.isfinite(a) != np.isfinite(b)).sum()), "median": float(np.median(d)), "p95": float(np.percentile(d, 95)), "max": float(d.max()), "umede": int(w.sum()), "aceeași clasă la umede": float((u == v)[w].mean()) if w.any() else None, "p95 la umede": float(np.percentile(d[w], 95)) if w.any() else None, "arie ≥ prag": (int(u.sum()), int(v.sum()))}


def main():
    import radar_galati as rg
    ORA = {4: (210, 240), 5: (270, 300), 6: (330, 360)}; la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; RO = rg.INSIDE; GL = RO & (np.hypot((la - 45.43) * 111.2, (lo - 28.05) * 111.2 * np.cos(np.radians(45.43))) <= 100); rau = 0
    for p in sorted(glob.glob(sys.argv[1] + "/p_*.pkl")):
        q = pickle.load(open(p, "rb")); o = refa(rg, q); mx = {}; nn = 0
        for k in ("f", "C", "E", "R"):
            assert set(o[k]) == set(q["out"][k]); D = [np.nanmax(np.abs(np.nan_to_num(o[k][L]) - np.nan_to_num(F))) for L, F in q["out"][k].items()]; nn += sum(int((np.isfinite(o[k][L]) != np.isfinite(F)).sum()) for L, F in q["out"][k].items()); mx[k] = float(max(D))
        ok = max(mx.values()) == 0 and nn == 0 and o["w"] == q["w"]; rau += not ok; print("PG|", q["m"], "refacerea exactă:", "DA" if ok else "NU", "diferența maximă", mx, "NaN diferit", nn, "termene", len(q["out"]["f"]), "ponderea modelelor la +4/+5/+6:", [q["w"].get(L) for L in (240, 300, 360)], "s0", q["s0"], flush=True)
        for nume, fara in (("fără IMGW", ("IMGW",)), ("fără ALARO și IMGW (referința de vară)", ("IMGW", "ALARO"))):
            z = refa(rg, q, fara)
            if z is None: print("PG|", q["m"], nume, "nu se poate calcula"); continue
            for h, T in ORA.items():
                a, b = (np.mean([X["f"][L] for L in T], 0) for X in (q["out"], z))
                for dom, M in (("România", RO), ("Galați", GL)):
                    for pr in (.1, .5, 1., 2.5): c = compara(a, b, M, pr); print("PG|", q["m"], nume, "+%d h" % h, dom, "≥", pr, {k: round(v, 4) if isinstance(v, float) else v for k, v in c.items()}, flush=True)
    sys.exit(bool(rau) or not glob.glob(sys.argv[1] + "/p_*.pkl"))


if __name__ == "__main__": main()
