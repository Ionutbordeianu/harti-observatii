"""STEPS cu amestec pe scări și cu ponderi după performanță, ca în pySTEPS-BE (pysteps.blending.steps.forecast; Imhoff et al., 2023), pe radar ANM și ploaie de model. NU este S-PROG și nici STEPS fără model, respinse în PROTOCOL.md: aici fiecare scară primește și o componentă din modelul numeric.
   python steps_model.py FISIER_r_B.npz DOSAR_ICON2 IESIRE. DOAR=emiterea. Grila de 2 km; 6 niveluri; MEMBRI (24); 36 de pași de 5 minute; sămânța 27; fără nicio reglare pe lot.
   Modelul: ultima rulare PUBLICATĂ la emitere și cea dinaintea ei (ansamblu decalat, ca la RMI). Ploaia orară devine rată: media orei la mijlocul ei, liniar între ore. Asta nu adaugă detaliu sub o oră. Performanța modelului se măsoară la emitere, pe radar; climatologia ponderilor este cea implicită a bibliotecii, fiindcă nu există încă 30 de zile de istoric."""
import datetime as dt, glob, json, os, resource, shutil, sys, tempfile, time
import numpy as np
S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); M = int(os.environ.get("MEMBRI", "24")); N = 36; PR = (.5, 2., 5.); PRAG = .1; ZERO = -15.
LA0, LO0 = 48.50123, 19.99416; LA1, LO1 = 43.17429, 31.20842
def d2(a): H, W = a.shape[-2] // 2 * 2, a.shape[-1] // 2 * 2; return a[..., :H, :W].reshape(*a.shape[:-2], H // 2, 2, W // 2, 2).mean((-3, -1))
dB = lambda r: np.where(r >= PRAG, 10 * np.log10(np.maximum(r, PRAG)), ZERO)
def rulari(dos):
    R = {}
    for f in glob.glob(dos + "/**/icon2_20*.npz", recursive=True): r = dt.datetime.strptime(os.path.basename(f)[6:16], "%Y%m%d%H").replace(tzinfo=UTC); q = np.load(f); m = json.loads(str(q["manifest"])); R[r] = (f, dt.datetime.fromisoformat(next(x["first_available_at"] for x in m)))
    return R
def orar(f):
    """ploaia orară (mm) [ora h−1 … h], pe grila modelului, sud → nord; o oră lipsă rămâne NaN"""
    q = np.load(f); return q["ploaie_ora"].astype(np.float32)
def pe_radar(P, la, lo):
    """[ore, 97, 177] → grila radar de 2 km, cel mai apropiat punct (ca la RMI); în afara domeniului modelului (peste 30,5° E) nu există model: 0, cu masca lui"""
    i, j = np.round((la - 43.) / .0625).astype(int), np.round((lo - 19.5) / .0625).astype(int); ok = (j >= 0) & (j < P.shape[2]); X = np.zeros((len(P), len(la), len(lo)), np.float32); X[:, :, ok] = P[:, np.clip(i, 0, P.shape[1] - 1)][:, :, j[ok]]; return X, ok
def rata(X, r, e):
    """rata la e + 0 … N pași: media orei stă la mijlocul ei"""
    O = []
    for k in range(N + 1):
        h = (e + k * D5 - r).total_seconds() / 3600 - .5; a = int(np.floor(h)); w = h - a
        if a < 0 or a + 1 >= len(X): return None
        O.append((1 - w) * X[a] + w * X[a + 1])
    return np.stack(O)
def pmm(y): m = y.mean(0).ravel(); v = np.sort(y.ravel())[y.shape[0] // 2::y.shape[0]]; r = np.empty(m.size, np.float32); r[np.argsort(m, kind="stable")] = v; return r.reshape(y.shape[1:])
def prognoza(x, X, e, membri=M, sam=27):
    """x: [≥3, H, W] radar mm/h la 5 minute (NaN = nemăsurat); X: [modele, N+1, H, W] mm/h → [membri, N, H, W]"""
    from pysteps import motion; from pysteps.blending import steps
    oflow = motion.get_method("LK"); r = dB(np.nan_to_num(x)); V = oflow(r, fd_method="shitomasi") if (r[-1] > ZERO).mean() > .002 else np.zeros((2,) + r.shape[1:]); B = dB(X); VM = np.zeros((len(B), N + 1, 2) + r.shape[1:], np.float32)
    for m in range(len(B)):                                  # deplasarea ploii din model, din oră în oră; fără ploaie destulă se ia cea a radarului
        for k in range(0, N + 1, 12): a, b = max(k - 12, 0), min(max(k - 12, 0) + 12, N); q = B[m, [a, (a + b) // 2, b]]; v = oflow(q, fd_method="shitomasi") / ((b - a) / 2) if (q > ZERO).mean() > .005 else V; v = v if np.isfinite(v).all() and np.abs(v).max() < 6 else V; VM[m, k:k + 12] = v
    t = tempfile.mkdtemp()
    try: Y = steps.forecast(precip=r[-3:], precip_models=B, velocity=V, velocity_models=VM, timesteps=N, timestep=5, issuetime=e.replace(tzinfo=None), n_ens_members=membri, n_cascade_levels=6, blend_nwp_members=False, precip_thr=10 * np.log10(PRAG), kmperpixel=2., extrap_method="semilagrangian", noise_method="nonparametric", noise_stddev_adj="auto", ar_order=2, vel_pert_method=None, weights_method="bps", probmatching_method="cdf", mask_method="incremental", outdir_path_skill=t, seed=sam, num_workers=os.cpu_count(), mask_kwargs={"mask_rim": 10})
    finally: shutil.rmtree(t, ignore_errors=True)
    return np.where(np.isfinite(Y), np.where(Y > 10 * np.log10(PRAG) - .01, 10 ** (Y / 10), 0), np.nan).astype(np.float32)
def main(f, dos, ies):
    zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): i for i, k in enumerate(q["cadre"])}; R = q["rate"]; Hh, Ww = R.shape[1:]; la = np.linspace(LA0, LA1, Hh)[:Hh // 2 * 2].reshape(-1, 2).mean(1); lo = np.linspace(LO0, LO1, Ww)[:Ww // 2 * 2].reshape(-1, 2).mean(1); RU = rulari(dos); O, T, lipsa, fm = {}, [], [], []
    for k in range(12, 300, 6):
        e = z0 + k * D5
        if os.environ.get("DOAR", K(e)) != K(e): continue
        C = [K(e - j * D5) for j in range(5, -1, -1)]; pub = sorted((r for r in RU if RU[r][1] <= e), reverse=True)[:2]; X = []
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        for r in pub: P, ok = pe_radar(np.nan_to_num(orar(RU[r][0]), nan=-1), la, lo); y = rata(P, r, e); X += [] if y is None or (y < -.01).any() else [np.maximum(y, 0)]
        if not X: fm.append(K(e)); continue
        x = R[[KM[c] for c in C]].astype(np.float32); x = d2(np.where(x == 65535, np.nan, x / 100.)); t = time.time(); Y = prognoza(x, np.stack(X), e); T.append(time.time() - t); y0 = np.nan_to_num(Y); mare = lambda a: np.pad(np.repeat(np.repeat(a, 2, -2), 2, -1), ((0, 0), (0, Hh % 2), (0, Ww % 2)), mode="edge"); cod = lambda a: np.round(np.clip(a, 0, 600) * 100).astype(np.uint16)
        O[K(e) + "_medie"] = cod(mare(y0.mean(0))); O[K(e) + "_pmm"] = cod(mare(np.stack([pmm(y0[:, i]) for i in range(N)]))); O[K(e) + "_unic"] = cod(mare(y0[0])); O[K(e) + "_prob"] = np.stack([(y0[:, i] >= p).sum(0) for i in range(2, N, 3) for p in PR]).astype(np.uint8).reshape(-1, 3, *y0.shape[2:])
        if k % 48 == 12 or "DOAR" in os.environ: S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "rulări", [r.strftime("%d %H") for r in pub], "| ≥ 0,5: acum %.2f %%, model +120 %.2f %%, prognoza medie +60 %.2f %%, +120 %.2f %%, +180 %.2f %%" % tuple(100 * (v >= .5).mean() for v in (np.nan_to_num(x[-1]), X[0][24], *(y0[:, i].mean(0) for i in (11, 23, 35)))), "| NaN %.2f %%" % (100 * np.isnan(Y).mean()))
    p = "%s/stepsicon_%s.npz" % (ies, zi); np.savez_compressed(p, meta=np.array(json.dumps({"model": "pysteps.blending.steps + ICON-EU decalat", "membri": M, "samanta": 27, "pasi": N, "secunde_mediana": float(np.median(T)) if T else None, "fara_intrari": lipsa, "fara_model": fm})), **O); S(zi, "GATA emiteri", len(T), "secunde pe emitere: median %.0f" % np.median(T) if T else "NICIUNA", "| fără radar:", lipsa, "| fără model publicat:", fm)
if __name__ == "__main__": os.makedirs(sys.argv[3], exist_ok=True); main(*sys.argv[1:4])
