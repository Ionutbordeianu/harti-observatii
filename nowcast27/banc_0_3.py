"""Bancul de dezvoltare 0–3 h pe REFERINȚA APROXIMATIVĂ din vara 2026 (compozitele B, vara_referinta.py). Numai calibrare: nicio cifră de aici nu este „față de producție” și niciuna nu admite un algoritm.
   python banc_0_3.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   Toate variantele: aceleași cadre, același câmp de deplasare (al motorului), aceeași mască, grila de 2 km. Adevărul: cadrul B de la ora valabilă; cadru sau pixel lipsă = exclus și numărat.
     pers = ultima imagine, neschimbată   lag = extrapolarea paginii   sprog = S-PROG al motorului, prelungit la +180   anvil, linda = pysteps   steps_med = mediana a 12 membri STEPS
     hibrid = S-PROG; unde el are ≥ 0,5 mm/h, maximul dintre S-PROG și ANVIL (candidat fixat după prima rundă, 52626452141, pe aceleași zile: deci ales pe calibrare)"""
import collections, datetime as dt, glob, pickle, sys, time
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("B3|", *a, flush=True); TER = (15, 30, 60, 90, 120, 150, 180); PR = (.5, 2., 5.); VARI = ("lag", "pers", "sprog", "anvil", "hibrid", "steps_med", "linda"); D5 = dt.timedelta(minutes=5); K = lambda t: t.strftime("%Y%m%d%H%M")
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
    rg.NC_STEPS = 36; rg.load_comp = load_comp; la, lo = d2(rg.GLAT[P]), d2(rg.GLON[P]); ro = d2(rg.INSIDE.astype(np.float32)) == 1; DOM = {"Romania": ro, "Galati": ro & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}; sus = rg.GLAT[1, 0] > rg.GLAT[0, 0]; E = {d: Evaluare("lag", praguri=PR, scari=(5, 11)) for d in DOM}; E.update({d + " ore fixe": Evaluare("lag", praguri=PR, scari=(5,)) for d in DOM}); z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC) + dt.timedelta(hours=1); zi = z0.date(); nr = collections.Counter(); T = collections.Counter()
    for e in [z0 + k * dt.timedelta(minutes=30) for k in range(42)]:             # ultima emitere: +180 min rămâne în zi
        m = K(e); ist = [K(e - k * D5) for k in (15, 10, 5, 0)]
        if not all(k in KM for k in ist): nr["fără cele 4 cadre"] += 1; continue
        try: nc = rg.nowcast(m)
        except Exception as x: nr["nowcast: " + repr(x)[:60]] += 1; continue
        n = KM[m]; r0 = load_comp(m); obs = {L: d2(de(R[KM[K(e + dt.timedelta(minutes=L))]])) if K(e + dt.timedelta(minutes=L)) in KM else None for L in TER}
        if nc is None or not nc.get("fc"): zero = np.where(np.isfinite(d2(r0[P])), d2(r0[P]), np.nan); X = {v: {L: zero for L in TER} for v in VARI}; nr["fără deplasare: toate variantele dau ultima imagine"] += 1
        else:
            val = np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool); Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": plin(C[n], 0).astype(np.uint8), "Z": plin(np.where(np.isfinite(zv(n)), zv(n), -np.inf)), "qvalid": plin(val, 0).astype(bool)}; t = time.time(); nl = rg.nowcast_lag(nc, Cc)["fc"]; T["lag"] += time.time() - t; X = {"lag": {L: d2(nl[L // 5 - 1][P]) for L in TER}, "pers": {L: d2(r0[P]) for L in TER}, "sprog": {L: d2(nc["fc"][L // 5 - 1][P]) for L in TER}}
            V = np.stack([d2(nc["mot"]["u"][P].astype(np.float32)), d2(nc["mot"]["v"][P].astype(np.float32)) * (1 if sus else -1)]) / 12 / 2; I = np.stack([np.nan_to_num(d2(load_comp(k)[P])) for k in ist]).astype(float); I[I < .1] = 0; db = np.where(I > 0, 10 * np.log10(np.maximum(I, .1)), -15.)
            F = {"anvil": lambda: anvil.forecast(I, V, 36, n_cascade_levels=6, ar_order=2, num_workers=2), "linda": lambda: linda.forecast(I[-3:], V, 36, kmperpixel=2., timestep=5, add_perturbations=False, use_multiprocessing=False, num_workers=2, feature_kwargs={"threshold": 1.5, "min_sigma": 1, "max_sigma": 5}) if e.minute == 0 else None,
                 "steps_med": lambda: 10 ** (steps.forecast(db[-3:], V, 36, n_ens_members=12, n_cascade_levels=6, precip_thr=-10., kmperpixel=2., timestep=5, seed=27, num_workers=4) / 10)}
            for v, fa in F.items():
                t = time.time()
                try: y = fa()
                except Exception as x: nr[v + " eșec: " + repr(x)[:70]] += 1; y = None
                T[v] += time.time() - t; nr[v + (" calculat" if y is not None else " absent")] += 1
                if v == "steps_med" and y is not None: y = np.median(np.where(np.nan_to_num(y) < .1, 0, y), 0)
                X[v] = {L: None if y is None else np.where(np.isfinite(X["lag"][L]), np.nan_to_num(y[L // 5 - 1]), np.nan) for L in TER}          # aceeași zonă văzută ca extrapolarea
            X["hibrid"] = {L: None if X["anvil"][L] is None else np.where(X["sprog"][L] >= .5, np.fmax(X["sprog"][L], X["anvil"][L]), X["sprog"][L]) for L in TER}
        a = np.nan_to_num(d2(r0[P])); from scipy.ndimage import uniform_filter; fe = uniform_filter((a >= .1).astype(float), 21) < 1e-6; mx = float(np.nanmax(np.append(r0[P][rg.INSIDE], 0))); reg = "convectiv" if mx >= 20 else "slab"; nr["emiteri " + reg] += 1
        for L in TER:
            for d, D in DOM.items(): vz = D & np.isfinite(X["lag"][L]); nr["pixeli văzuți " + d] += int(vz.sum()); nr["pixeli în domeniu " + d] += int(D.sum()); vz.any() and E[d].adauga(m, zi, L, obs[L], {v: X[v][L] for v in VARI if v != "linda" and (X[v][L] is not None or v == "lag")}, vz, straturi=("toate", reg), pixeli={"fara_ecou": fe}); X["linda"][L] is not None and vz.any() and E[d + " ore fixe"].adauga(m, zi, L, obs[L], {v: X[v][L] for v in ("lag", "linda")}, vz, straturi=("toate", reg), pixeli={"fara_ecou": fe})
        if e.minute == 0 and e.hour % 6 == 0: S(m, reg, "%.0f mm/h" % mx, dict(T))
    pickle.dump({"zi": zi, "E": {d: {k: getattr(x, k) for k in ("T", "F", "Q", "O", "N", "S", "R", "stari", "acop")} for d, x in E.items()}, "nr": nr}, open("%s/banc_%s.pkl" % (ies, zi), "wb")); S(zi, dict(nr)); S(zi, "secunde", {k: round(v) for k, v in T.items()})


LOCAL = ("2026-07-01", "2026-07-03", "2026-07-12", "2026-07-22", "2026-08-25")


def aduna(dos):
    """fiecare variantă față de extrapolarea paginii, NUMAI pe emiterile în care amândouă există. Blocul statistic: ziua (zilele alese sunt la cel puțin 2 zile una de alta). Fără corecție pentru teste multiple: intervale orientative"""
    from dovada import scor
    f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x; P = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(dos + "/**/banc_*.pkl", recursive=True))]; S("zile", len(P), [str(p["zi"]) for p in P]); S(dict(sum((p["nr"] for p in P), collections.Counter()))); g = np.random.default_rng(27)
    for nume, Q in (("TOATE", P), ("LOCAL", [p for p in P if str(p["zi"]) in LOCAL])):
        for d in ("Romania", "Galati"):
            for sr in ("toate", "slab", "fara_ecou"):
                for v in VARI[1:]:
                    k0 = d if v != "linda" else d + " ore fixe"
                    for L in TER:
                        for p in PR:
                            Z = [(q["E"][k0]["T"].get((L, sr, "lag", p), {}).get(q["zi"]), q["E"][k0]["T"].get((L, sr, v, p), {}).get(q["zi"])) for q in Q]; Z = [z for z in Z if z[0] is not None and z[1] is not None]
                            if not Z: continue
                            A, B = (np.array([z[i] for z in Z], float) for i in (0, 1)); assert np.array_equal(A.sum(1), B.sum(1)) and np.array_equal(A[:, 0] + A[:, 1], B[:, 0] + B[:, 1]), (v, L, "alte cazuri")
                            if A[:, :2].sum() < 100: continue
                            a, b = scor(A.sum(0)), scor(B.sum(0)); i = g.integers(0, len(Z), (1000, len(Z))); x, y = scor(A[i].sum(1)), scor(B[i].sum(1)); ci = lambda k: "[%+.3f, %+.3f]" % tuple(np.nanpercentile(y[k] - x[k], [2.5, 97.5])); r = np.nanpercentile(y["FA"] / np.maximum(x["FA"], 1), [2.5, 97.5])
                            S(nume, d, sr, v, "+%d" % L, "≥", p, "| zile %d, observați %d" % (len(Z), A[:, :2].sum()), "| POD %s→%s %s" % (f3(a["POD"]), f3(b["POD"]), ci("POD")), "| CSI %s→%s %s" % (f3(a["CSI"]), f3(b["CSI"]), ci("CSI")), "| FA %d→%d (%+.0f %% [%+.0f, %+.0f])" % (a["FA"], b["FA"], 100 * (b["FA"] / max(a["FA"], 1) - 1), 100 * (r[0] - 1), 100 * (r[1] - 1)), "| zile cu FA mai mari %d" % (B[:, 2] > A[:, 2]).sum())


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
