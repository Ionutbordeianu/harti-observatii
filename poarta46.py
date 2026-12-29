"""PR #45, poarta de fidelitate. 1. inregistreaza(): reține intrările și ieșirile funcției operaționale seamless, chiar în timpul rulării motorului. 2. În alt proces: aceeași funcție, neschimbată,
   alimentată numai din ce s-a reținut → trebuie să dea aceleași câmpuri. 3. Aceeași funcție fără modelele care lipsesc vara (ALARO, IMGW) → cât diferă referința aproximativă de producție."""
import datetime as dt, glob, os, pickle, sys
import numpy as np


ep = lambda t: int(round(t.timestamp()))           # orele se păstrează ca secunde: ceasul fix al probei are altă clasă datetime


def inregistreaza(rg, D):
    if os.environ.get("POARTA_PANA_LA"):                 # cadrul cel mai nou al rulării este chiar momentul cerut (:00 sau :30, cel cu +7 și +8 h)
        l0 = rg.listing; rg.listing = lambda c: {k: x for k, x in l0(c).items() if k[:12] <= os.environ["POARTA_PANA_LA"]}
    f0, sr, si = rg.seamless, rg.sm_rate, rg.imgw_rate; A = {}

    def seamless(m, t, nc):
        J = {"runs": {}, "rate": {}, "irate": {}, "camp": {}}
        def tine(F):
            if F is None: return None
            i = id(F); A[i] = F; J["camp"].setdefault(i, np.asarray(F, np.float32).copy()); return i
        runs = rg.sm_runs
        def sm_runs(mi, tt): r = runs(mi, tt); J["runs"][mi] = list(r); return r
        def sm_rate(k, tt): F = sr(k, tt); J["rate"][k, ep(tt)] = tine(F); return F
        def imgw_rate(x, tt): F = si(x, tt); J["irate"][x["name"], ep(tt)] = tine(F); return F
        im = rg.imgw_models
        def imgw_models(tt, R0, Vis): r = im(tt, R0, Vis); J["imodele"] = r; return r
        rg.sm_runs, rg.sm_rate, rg.imgw_rate, rg.imgw_models = sm_runs, sm_rate, imgw_rate, imgw_models
        try: V = pickle.dumps(rg._sm_load_verif()); R0f = rg.load_comp(m); R0f = None if R0f is None else R0f.copy(); out = f0(m, t, nc)
        finally: rg.sm_runs, rg.sm_rate, rg.imgw_rate, rg.imgw_models = runs, sr, si, im
        if out is None: print("FIX| poarta: seamless a întors None la", m); return out
        q = {"m": m, "t": ep(t), "nc": None if nc is None else {"mot": nc.get("mot"), "fc": nc.get("fc")}, "V": V, "R0f": R0f, "J": J, "imgw": [{"name": x["name"], "lab": x["lab"]} for x in J.pop("imodele", [])],
             "out": {k: {L: np.asarray(F).copy() for L, F in out[k].items()} for k in ("f", "C", "E", "R")}, "w": out["w"], "cal": out["cal"], "s0": out["s0"], "imgw_stat": out["imgw"], "run": out["run"]}
        f = os.path.join(D, "p_%s.pkl" % m)
        with open(f + ".tmp", "wb") as fh: pickle.dump(q, fh, 4)
        os.replace(f + ".tmp", f); print("FIX| poarta: reținut", m, "termene", sorted(q["out"]["f"]), "modele:", q["run"], "| calibrare", q["cal"], "| IMGW", q["imgw_stat"]); return out
    rg.seamless = seamless


def refa(rg, q, fara=()):
    """funcția operațională seamless, neschimbată, cu furnizorii de date înlocuiți; fara = numele modelelor scoase"""
    J = q["J"]; g = lambda i: None if i is None else J["camp"][i].copy(); nume = [m[0] for m in rg.SM_MODELS]
    rg.load_comp = lambda m: q["R0f"].copy(); rg._sm_load_verif = lambda: pickle.loads(q["V"]); rg.sm_runs = lambda mi, t: [] if nume[mi] in fara else list(J["runs"][mi]); rg.sm_rate = lambda k, t: g(J["rate"][k, ep(t)]); rg.sm_cleanup = lambda k: None; rg.imgw_rate = lambda x, t: g(J["irate"].get((x["name"], ep(t))))

    def imgw_models(t, R0, Vis):
        o = []
        for x in q["imgw"]:
            if x["name"] in fara or "IMGW" in fara: continue
            N0 = rg.imgw_rate(x, t)
            if N0 is None: continue
            Vm = Vis & np.isfinite(N0); y = {**x, "imgw": True, "lag": 0, "k": ("imgw", x["name"])}; y["ph"] = rg.sm_phase(N0, R0, Vm); y["Q"] = rg.sm_qmap(rg.sm_shift(N0, y["ph"]), R0, Vm); o.append(y)
        return o
    rg.imgw_models = imgw_models; return rg.seamless(q["m"], dt.datetime.fromtimestamp(q["t"], dt.timezone.utc), q["nc"])


def compara(A, B, M, pr=.5):
    """umed = ≥ prag în cel puțin una dintre părți; NaN la numai una dintre părți se numără separat"""
    a, b = A[M], B[M]; k = np.isfinite(a) & np.isfinite(b); d = np.abs(a[k] - b[k]); u, v = a[k] >= pr, b[k] >= pr; w = u | v
    return {"puncte": int(M.sum()), "nan diferit": int((np.isfinite(a) != np.isfinite(b)).sum()), "median": float(np.median(d)), "p95": float(np.percentile(d, 95)), "max": float(d.max()), "umede": int(w.sum()), "aceeași clasă la umede": float((u == v)[w].mean()) if w.any() else None, "p95 la umede": float(np.percentile(d[w], 95)) if w.any() else None, "arie ≥ prag": (int(u.sum()), int(v.sum()))}


def main():
    import radar_galati as rg
    ORA = {3: (150, 180), 4: (210, 240), 5: (270, 300), 6: (330, 360), 7: (390, 420), 8: (450, 480)}; la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; RO = rg.INSIDE; GL = RO & (np.hypot((la - 45.43) * 111.2, (lo - 28.05) * 111.2 * np.cos(np.radians(45.43))) <= 100); rau = n_ = 0
    for p in sorted(glob.glob(sys.argv[1] + "/p_*.pkl")):
        q = pickle.load(open(p, "rb")); o = refa(rg, q)
        for L in sorted(q["out"]["f"]):                      # fiecare termen, fiecare câmp
            r = {}
            for k in ("f", "C", "E", "R"):
                F, G = q["out"][k][L], o[k].get(L); r[k] = None if G is None or G.shape != F.shape else (float(np.nanmax(np.abs(np.nan_to_num(G) - np.nan_to_num(F)))), int((np.isfinite(G) != np.isfinite(F)).sum()))
            ok = all(x == (0, 0) for x in r.values()) and o["w"][L] == q["w"][L]; s = glob.glob("%s/**/radar_cache/sm_%s_%03d.npz" % (os.path.dirname(os.path.abspath(sys.argv[1])), q["m"], L), recursive=True); sc = "-"
            if s:                                           # fișierul scris de motor pentru verificarea lui: 2 km, float16
                with np.load(s[0]) as z: a, b = z["B"].astype(np.float32), rg._d2(o["f"][L]).astype(np.float16).astype(np.float32); sc = bool(np.array_equal(a, b, equal_nan=True)); ok &= sc
            rau += not ok; n_ += 1; print("PG|", q["m"], "+%d min" % L, "identic" if ok else "DIFERIT", "(diferența maximă, NaN diferit):", r if not ok else "", "| egal cu fișierul scris de motor:", sc, "| ponderea modelelor", q["w"][L], flush=True)
        print("PG|", q["m"], "termene comparate", len(q["out"]["f"]), "s0", q["s0"], "modele", q["run"], flush=True)
        for nume, fara in (("fără IMGW", ("IMGW",)), ("fără ALARO și IMGW (referința de vară)", ("IMGW", "ALARO"))):
            z = refa(rg, q, fara)
            if z is None: print("PG|", q["m"], nume, "nu se poate calcula"); continue
            for h, T in ORA.items():
                if any(L not in z["f"] or L not in q["out"]["f"] for L in T): print("PG|", q["m"], nume, "+%d h" % h, "fără termene"); continue
                a, b = (np.mean([X["f"][L] for L in T], 0) for X in (q["out"], z))
                for dom, M in (("România", RO), ("Galați", GL)):
                    for pr in (.1, .5, 1., 2.5): c = compara(a, b, M, pr); print("PG|", q["m"], nume, "+%d h" % h, dom, "≥", pr, {k: round(v, 4) if isinstance(v, float) else v for k, v in c.items()}, flush=True)
    print("PG| total termene comparate", n_, "diferite", rau); sys.exit(bool(rau) or n_ == 0)


if __name__ == "__main__": main()
