"""POD, FAR, CSI pentru ploaia ALARO pe 6 h la stații, cu algoritmul din producție ca referință (fără rețea).
   python analiza_lant.py ploaie_multirulare.npz lant_alaro.npz
   Producția (sm_rate, drumuri, instabilitate din main) face pentru fiecare oră cumulul RAFINAT al paginii / orele scurse și adună ratele. Pe pagini cu
   pași de 6 h, toate cele 6 ore iau fișierul de la capăt; pe pagini orare, fiecare oră are fișierul ei. Pentru 13–22.12 ANM mai are numai pașii de 6 h,
   deci varianta orară se cunoaște exact doar ca interval: cel mai mic (toată ploaia ferestrei în ultima oră) și cel mai mare (toată în prima)."""
import sys, numpy as np
a, b = np.load(sys.argv[1]), np.load(sys.argv[2]); ids = {x: n for n, x in enumerate(b["IDS"].tolist())}; q = [ids[x] for x in a["IDS"].tolist()]; R = b["R"].tolist(); assert a["R"].tolist()[:len(R)] == R
Y = a["Y"][:len(R)].astype(float); P = a["P"][:, :len(R)].astype(float); M = a["M"].tolist(); S6, S7, C = (b[k][:, :, q].astype(float) for k in ("S6", "S7", "C")); K = (6, 12, 18, 24); H = lambda k: np.arange(k + 1, k + 7); rng = np.random.default_rng(1); z23 = R.index("2026122300")
F = {}
def pe(f): return np.stack([f(k) for k in K], 1)
vechi = pe(lambda k: S6[:, k + 5] / (k + 6) * 6)
def orar(k):
    d = np.clip(S6[:, k + 5] - S6[:, k - 1], 0, None); c0 = np.minimum(S6[:, k - 1], S6[:, k + 5]); w = 1.0 / H(k); return c0 * w.sum() + d * w[-1], c0 * w.sum() + d * w.sum()
jos, sus = pe(lambda k: orar(k)[0]), pe(lambda k: orar(k)[1])
exact = pe(lambda k: (S6[:, k:k + 6] / H(k)[None, :, None]).sum(1)); print("23.12, singura rulare cu toate orele: suma exactă a ratelor vechi între limite: %.1f%% din cazuri" % (100 * np.mean(((exact >= jos - .06) & (exact <= sus + .06))[z23][np.isfinite(exact[z23])])))
vechi[z23] = exact[z23]; jos[z23] = exact[z23]; sus[z23] = exact[z23]
nou = pe(lambda k: S7[:, k + 5]); nou[z23] = pe(lambda k: S7[:, k:k + 6].sum(1))[z23]
F["producția de azi (lanț complet, formatul 6)"] = vechi; F["  aceeași, pagini orare, limita de jos"] = jos; F["  aceeași, pagini orare, limita de sus"] = sus; F["corectat (lanț complet, formatul 7)"] = nou
cit6 = pe(lambda k: np.clip(S6[:, k + 5] - S6[:, k - 1], 0, None)); cit6[z23] = pe(lambda k: np.clip(np.diff(S6[:, k - 1:k + 6], axis=1), 0, None).sum(1))[z23]      # pe pagini orare cititorul adună diferențele pozitive ale fiecărei ore
F["corectat, cititorul din PR pe formatul 6"] = cit6; F["corectat, cumul brut (raportul dinainte)"] = pe(lambda k: C[:, k + 5] - C[:, k - 1])
for m, nm in enumerate(M): F[nm] = pe(lambda k: P[m][:, k:k + 6].sum(1))
part = pe(lambda k: np.nansum(Y[:, k:k + 6], 1)); tot = pe(lambda k: np.isfinite(Y[:, k:k + 6]).all(1)); com = np.logical_and.reduce([np.isfinite(x) for x in F.values()])
far = lambda h, fa: "%.0f%%" % (100 * fa / (h + fa)) if h + fa else "–"      # fără nicio prognoză de ploaie FAR nu e definit
csi = lambda c: c[..., 0] / np.maximum(c[..., :3].sum(-1), 1)
def boot(x, y):
    i = rng.integers(0, len(x), (10000, len(x))); d = csi(x[i].sum(1)) - csi(y[i].sum(1)); return "%+.3f [%+.3f; %+.3f]" % (csi(x.sum(0)) - csi(y.sum(0)), *np.percentile(d, [2.5, 97.5]))
print("rulări %d (%s … %s), cazuri comune %d" % (len(R), R[0], R[-1], com.sum()))
for thr in (.1, .5, 1, 5):
    da, nu = com & (part >= thr - 1e-6), com & tot & (part < thr - 1e-6); D = {}; print("\n≥ %g mm în 6 h: cu ploaie %d, fără %d" % (thr, da.sum(), nu.sum()))
    for nm, x in F.items():
        f = x >= thr - 1e-6; c = np.array([[(f & da)[n].sum(), (~f & da)[n].sum(), (f & nu)[n].sum()] for n in range(len(R))], float); D[nm] = c; h, mi, fa = c.sum(0); print("  %-44s POD %3.0f%%  FAR %4s  CSI %.3f  (%d/%d, false %d)" % (nm, 100 * h / (h + mi), far(h, fa), csi(c.sum(0)), h, h + mi, fa))
    n = list(D); print("  ΔCSI corectat (lanț complet) față de: producția %s | limita de jos %s | limita de sus %s | ICON %s | cititorul pe formatul 6 %s" % tuple(boot(D[n[3]], D[k]) for k in (n[0], n[1], n[2], "ICON", n[4])))
o = Y[z23]; ok = np.isfinite(o) & np.isfinite(S6[z23]) & np.isfinite(S7[z23]) & ((np.arange(1, 31) % 3 > 0)[:, None]) & (np.arange(1, 31) >= 5)[:, None]; r6 = S6[z23] / np.arange(1, 31)[:, None]; print("\n23.12, oră cu oră (+5…+30, fără orele sinoptice), cazuri %d; exact algoritmul din producție" % ok.sum())
for thr in (.1, .5):
    for nm, x in (("producția", r6), ("corectat", S7[z23]), ("ICON", P[M.index("ICON")][z23])):
        f, w = (x >= thr - 1e-6) & ok, (o >= thr - 1e-6) & ok; h, mi, fa = (f & w).sum(), (~f & w).sum(), (f & ~w & ok).sum(); print("  ≥%g mm/h %-10s POD %3.0f%% FAR %4s CSI %.3f (%d/%d)" % (thr, nm, 100 * h / max(h + mi, 1), far(h, fa), h / max(h + mi + fa, 1), h, h + mi))
