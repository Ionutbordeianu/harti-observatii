"""Bancul de dezvoltare 0–3 h pe REFERINȚA APROXIMATIVĂ din vara 2026 (compozitele B, vara_referinta.py). Numai calibrare: nicio cifră de aici nu este „față de producție” și niciuna nu admite un algoritm.
   python banc_0_3.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   Toate variantele: aceleași cadre, același câmp de deplasare (al motorului), aceeași mască, grila de 2 km. Adevărul: cadrul B de la ora valabilă; cadru sau pixel lipsă = exclus și numărat.
     pers = ultima imagine, neschimbată   lag = extrapolarea paginii   sprog = S-PROG al motorului, până la +120   anvil, linda, steps = pysteps (steps: media a 12 membri)"""
import collections, datetime as dt, glob, pickle, sys, time
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("B3|", *a, flush=True); TER = (15, 30, 60, 90, 120, 150, 180); PR = (.5, 2., 5.); VARI = ("lag", "pers", "sprog", "anvil", "linda", "steps"); D5 = dt.timedelta(minutes=5); K = lambda t: t.strftime("%Y%m%d%H%M")
def d2(a): H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2; return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))          # NaN dacă unul dintre cei 4 pixeli lipsește


def ruleaza(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg; from evaluator import Evaluare
    from pysteps.nowcasts import anvil, linda, steps
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Q, Z = (q[k] for k in ("rate", "cls", "qv", "z")); P = rg.PSL; sh = R.shape[1:]; de = lambda a: np.where(a == 65535, np.nan, a / 100.).astype(np.float32)
    def plin(a, gol=np.nan): x = np.full((rg.GH, rg.GW), gol, np.float32); x[P] = a; return x
    zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan)
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(R[n]); return plin(r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan))
    rg.load_comp = load_comp; la, lo = d2(rg.GLAT[P]), d2(rg.GLON[P]); ro = d2(rg.INSIDE.astype(np.float32)) == 1; DOM = {"Romania": ro, "Galati": ro & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}; sus = rg.GLAT[1, 0] > rg.GLAT[0, 0]; E = {d: Evaluare("lag", praguri=PR, scari=(5, 11)) for d in DOM}; z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC) + dt.timedelta(hours=1); zi = z0.date(); nr = collections.Counter(); T = collections.Counter()
    for e in [z0 + k * dt.timedelta(minutes=30) for k in range(42)]:             # ultima emitere: +180 min rămâne în zi
        m = K(e); ist = [K(e - k * D5) for k in (15, 10, 5, 0)]
        if not all(k in KM for k in ist): nr["fără cele 4 cadre"] += 1; continue
        try: nc = rg.nowcast(m)
        except Exception as x: nr["nowcast: " + repr(x)[:60]] += 1; continue
        n = KM[m]; r0 = load_comp(m); obs = {L: d2(de(R[KM[K(e + dt.timedelta(minutes=L))]])) if K(e + dt.timedelta(minutes=L)) in KM else None for L in TER}
        if nc is None or not nc.get("fc"): zero = np.where(np.isfinite(d2(r0[P])), d2(r0[P]), np.nan); X = {v: {L: zero for L in TER} for v in VARI}; nr["fără deplasare: toate variantele dau ultima imagine"] += 1
        else:
            val = np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool); Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": plin(C[n], 0).astype(np.uint8), "Z": plin(np.where(np.isfinite(zv(n)), zv(n), -np.inf)), "qvalid": plin(val, 0).astype(bool)}; t = time.time(); nl = rg.nowcast_lag(nc, Cc)["fc"]; T["lag"] += time.time() - t; X = {"lag": {L: d2(nl[L // 5 - 1][P]) for L in TER}, "pers": {L: d2(r0[P]) for L in TER}, "sprog": {L: d2(nc["fc"][L // 5 - 1][P]) if L <= 120 else None for L in TER}}
            V = np.stack([d2(nc["mot"]["u"][P].astype(np.float32)), d2(nc["mot"]["v"][P].astype(np.float32)) * (1 if sus else -1)]) / 12 / 2; I = np.stack([np.nan_to_num(d2(load_comp(k)[P])) for k in ist]).astype(float); I[I < .1] = 0; db = np.where(I > 0, 10 * np.log10(np.maximum(I, .1)), -15.)
            F = {"anvil": lambda: anvil.forecast(I, V, 36, n_cascade_levels=6, ar_order=2, num_workers=2), "linda": lambda: linda.forecast(I[-3:], V, 36, kmperpixel=2., timestep=5, add_perturbations=False, use_multiprocessing=False, num_workers=2, feature_kwargs={"threshold": 1.5, "min_sigma": 1, "max_sigma": 5}) if e.minute == 0 else None,
                 "steps": lambda: 10 ** (steps.forecast(db[-3:], V, 36, n_ens_members=12, n_cascade_levels=6, precip_thr=-10., kmperpixel=2., timestep=5, seed=27, num_workers=4) / 10)}
            for v, fa in F.items():
                t = time.time()
                try: y = fa()
                except Exception as x: nr[v + " eșec: " + repr(x)[:70]] += 1; y = None
                T[v] += time.time() - t; nr[v + (" calculat" if y is not None else " absent")] += 1
                if v == "steps" and y is not None: y = np.where(y < .1, 0, y).mean(0)
                X[v] = {L: None if y is None else np.where(np.isfinite(X["lag"][L]), np.nan_to_num(y[L // 5 - 1]), np.nan) for L in TER}          # aceeași zonă văzută ca extrapolarea
        a = np.nan_to_num(d2(r0[P])); from scipy.ndimage import uniform_filter; fe = uniform_filter((a >= .1).astype(float), 21) < 1e-6; mx = float(np.nanmax(np.append(r0[P][rg.INSIDE], 0))); reg = "convectiv" if mx >= 20 else "slab"; nr["emiteri " + reg] += 1
        for L in TER:
            for d, D in DOM.items(): vz = D & np.isfinite(X["lag"][L]); nr["pixeli văzuți " + d] += int(vz.sum()); nr["pixeli în domeniu " + d] += int(D.sum()); vz.any() and E[d].adauga(m, zi, L, obs[L], {v: X[v][L] for v in VARI if X[v][L] is not None or v == "lag"}, vz, straturi=("toate", reg), pixeli={"fara_ecou": fe})
        if e.minute == 0 and e.hour % 6 == 0: S(m, reg, "%.0f mm/h" % mx, dict(T))
    pickle.dump({"zi": zi, "E": {d: {k: getattr(x, k) for k in ("T", "F", "Q", "O", "N", "S", "R", "stari", "acop")} for d, x in E.items()}, "nr": nr}, open("%s/banc_%s.pkl" % (ies, zi), "wb")); S(zi, dict(nr)); S(zi, "secunde", {k: round(v) for k, v in T.items()})


def aduna(dos):
    from dovada import scor
    f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x; P = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(dos + "/**/banc_*.pkl", recursive=True))]; S("zile", [str(p["zi"]) for p in P]); nr = sum((p["nr"] for p in P), collections.Counter()); S(dict(nr))
    for d in P[0]["E"]:
        st = collections.Counter(); [st.update(p["E"][d]["stari"]) for p in P]; S("==", d, "| cazuri după stare:", dict(collections.Counter({k: sum(v for (L, s), v in st.items() if s == k) for k in {s for _, s in st}})))
        for sr in ("toate", "convectiv", "slab", "fara_ecou"):
            for L in TER:
                for p in PR:
                    T = {}
                    for v in VARI:
                        x = [y for q in P for y in q["E"][d]["T"].get((L, sr, v, p), {}).values()]
                        if x: T[v] = sum(x)
                    if not T or T["lag"][:2].sum() < 50: continue
                    o = {v: sum(y for q in P for y in q["E"][d]["O"].get((L, sr, v, p), {}).values()) if sr != "fara_ecou" else None for v in T}; S(d, sr, "+%d" % L, "≥", p, "| observați", int(T["lag"][:2].sum()), "|", " | ".join("%s POD %s FAR %s CSI %s FA %d%s" % (v, f3(s["POD"]), f3(s["FAR"]), f3(s["CSI"]), s["FA"], " ob %d/%d/%d" % tuple(o[v][:3]) if o[v] is not None and np.ndim(o[v]) else "") for v in T for s in [scor(T[v])]))


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
