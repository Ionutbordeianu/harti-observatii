"""STEPS cu amestec pe scări și cu ponderi după performanță, ca în pySTEPS-BE (pysteps.blending.steps.forecast; Imhoff et al., 2023), pe radar ANM și ploaie de model. NU este S-PROG și nici STEPS fără model, respinse în PROTOCOL.md: aici fiecare scară primește și o componentă din modelul numeric.
   python steps_model.py FISIER_r_B.npz DOSAR_ICON2 IESIRE. DOAR=emiterea. Grila de 2 km; 6 niveluri; MEMBRI (24); 36 de pași de 5 minute; sămânța 27; fără nicio reglare pe lot.
   Modelul: ultima rulare PUBLICATĂ la emitere și cea dinaintea ei (ansamblu decalat, ca la RMI). Ploaia orară devine rată CONSTANTĂ pe intervalul ei: suma celor 12 pași dă exact ploaia orei, iar semnalul nu se mută în timp. Asta nu adaugă detaliu sub o oră. Unde modelul nu are valoare (est de 30,5° E, o oră lipsă) nu există prognoză amestecată: 65535, nu zero. CRONOLOGIE APROXIMATĂ RETROSPECTIV: ora publicării ICON-EU este regula nominală, rulare + 4,5 h, nu o recepție măsurată; INTARZIERE (minute) o mută, pentru sensibilitate. Performanța modelului se măsoară la emitere, pe radar; climatologia ponderilor este cea implicită a bibliotecii, fiindcă nu există încă 30 de zile de istoric."""
import datetime as dt, glob, json, os, resource, shutil, sys, tempfile, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from codare import Nevalid, cod
S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); M = int(os.environ.get("MEMBRI", "24")); INT = int(os.environ.get("INTARZIERE", "0")); N = 36; PR = (.5, 2., 5.); PRAG = .1; ZERO = -15.
LA0, LO0 = 48.50123, 19.99416; LA1, LO1 = 43.17429, 31.20842
def d2(a): H, W = a.shape[-2] // 2 * 2, a.shape[-1] // 2 * 2; return a[..., :H, :W].reshape(*a.shape[:-2], H // 2, 2, W // 2, 2).mean((-3, -1))
dB = lambda r: np.where(r >= PRAG, 10 * np.log10(np.maximum(r, PRAG)), ZERO)
def rulari(dos):
    R = {}
    for f in glob.glob(dos + "/**/icon2_20*.npz", recursive=True): r = dt.datetime.strptime(os.path.basename(f)[6:16], "%Y%m%d%H").replace(tzinfo=UTC); q = np.load(f); m = json.loads(str(q["manifest"])); R[r] = (f, max(dt.datetime.fromisoformat(x["first_available_at"]) for x in m if x["var"] == "tot_prec") + dt.timedelta(minutes=INT))
    return R
def orar(f):
    """ploaia orară (mm) [ora h−1 … h], pe grila modelului, sud → nord; o oră lipsă rămâne NaN"""
    q = np.load(f); return q["ploaie_ora"].astype(np.float32)
def pe_radar(P, la, lo):
    """[ore, 97, 177] → grila radar de 2 km, cel mai apropiat punct (ca la RMI). În afara domeniului modelului, pe oricare direcție: NaN. → (câmpul, masca 2D a domeniului)"""
    i, j = np.round((la - 43.) / .0625).astype(int), np.round((lo - 19.5) / .0625).astype(int); a, b = (i >= 0) & (i < P.shape[1]), (j >= 0) & (j < P.shape[2]); ok = a[:, None] & b[None]; X = P[:, np.clip(i, 0, P.shape[1] - 1)][:, :, np.clip(j, 0, P.shape[2] - 1)].astype(np.float32); X[:, ~ok] = np.nan; return X, ok
def rata(X, r, e):
    """rata la e + 0 … N pași. Pasul k încheie intervalul (e + 5(k−1), e + 5k] și ia ploaia orei care îl cuprinde; X[h−1] = ploaia din (r + h−1, r + h]. None dacă o oră nu există; NaN rămâne NaN"""
    O = []
    for k in range(N + 1):
        h = int(np.ceil((e + k * D5 - r).total_seconds() / 3600 - 1e-9)) - 1
        if h < 0 or h >= len(X): return None
        O.append(X[h])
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
    zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): i for i, k in enumerate(q["cadre"])}; R = q["rate"]; Hh, Ww = R.shape[1:]; la = np.linspace(LA0, LA1, Hh)[:Hh // 2 * 2].reshape(-1, 2).mean(1); lo = np.linspace(LO0, LO1, Ww)[:Ww // 2 * 2].reshape(-1, 2).mean(1); RU = rulari(dos); O, T, lipsa, fm, nev = {}, [], [], [], []
    for k in range(12, 300, 6):
        e = z0 + k * D5
        if os.environ.get("DOAR", K(e)) != K(e): continue
        C = [K(e - j * D5) for j in range(5, -1, -1)]; pub = sorted((r for r in RU if RU[r][1] <= e), reverse=True)[:2]; X = []
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        ok = np.ones((len(la), len(lo)), bool); fol = []
        for r in pub:
            P, d = pe_radar(orar(RU[r][0]), la, lo); y = rata(P, r, e)
            if y is None or np.isnan(y[:, d]).any(): continue      # o oră lipsă scoate rularea, nu devine ploaie și nici uscat
            X.append(y); fol.append(r); ok &= d
        if not X: fm.append(K(e)); continue
        x = R[[KM[c] for c in C]].astype(np.float32); x = d2(np.where(x == 65535, np.nan, x / 100.)); ok &= np.isfinite(x[-3:]).all(0); t = time.time(); Y = prognoza(x, np.nan_to_num(np.stack(X)), e); T.append(time.time() - t)      # biblioteca cere câmpuri pline: în afara măștii intră 0, dar de acolo nu iese prognoză
        bun = np.isfinite(Y).all(0) & ok; y0 = np.nan_to_num(Y); gol = ~bun; pune = lambda a: np.where(gol, np.nan, a); mare = lambda a: np.pad(np.repeat(np.repeat(a, 2, -2), 2, -1), ((0, 0), (0, Hh % 2), (0, Ww % 2)), mode="edge")
        try: q1 = {K(e) + "_medie": cod(mare(pune(y0.mean(0))), True), K(e) + "_pmm": cod(mare(pune(np.stack([pmm(y0[:, i]) for i in range(N)]))), True), K(e) + "_unic": cod(mare(pune(y0[0])), True)}
        except Nevalid as x_: nev.append(K(e)); S(zi, K(e), "NEVALIDĂ:", x_); continue
        O.update(q1); O[K(e) + "_prob"] = np.stack([np.where(gol[i], 255, (y0[:, i] >= p).sum(0)) for i in range(2, N, 3) for p in PR]).astype(np.uint8).reshape(-1, 3, *y0.shape[2:])      # 255 = fără prognoză
        if k % 48 == 12 or "DOAR" in os.environ: S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "rulări", [r.strftime("%d %H") for r in fol], "| ≥ 0,5: acum %.2f %%, model +120 %.2f %%, prognoza medie +60 %.2f %%, +120 %.2f %%, +180 %.2f %%" % tuple(100 * (v >= .5).mean() for v in (np.nan_to_num(x[-1]), np.nan_to_num(X[0][24]), *(y0[:, i].mean(0) for i in (11, 23, 35)))), "| fără prognoză %.2f %% din pixeli" % (100 * gol.mean()))
    p = "%s/stepsicon_%s.npz" % (ies, zi); np.savez_compressed(p, meta=np.array(json.dumps({"model": "pysteps.blending.steps + ICON-EU decalat", "membri": M, "samanta": 27, "pasi": N, "secunde_mediana": float(np.median(T)) if T else None, "fara_intrari": lipsa, "fara_model": fm, "nevalide": nev, "istoric_min": [-25, -20, -15, -10, -5, 0], "cronologie": "aproximată retrospectiv: rulare + 4,5 h + %d min" % INT})), **O); S(zi, "GATA emiteri", len(T), "secunde pe emitere: median %.0f" % np.median(T) if T else "NICIUNA", "| fără radar:", lipsa, "| fără model publicat:", fm)
if __name__ == "__main__": os.makedirs(sys.argv[3], exist_ok=True); main(*sys.argv[1:4])
