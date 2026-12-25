"""Analiza datelor adunate de aduna_ploaie.py (fără rețea): 1) ploaia ALARO pe 6 h; 2) detectarea orară cu mai multe modele."""
import sys, numpy as np
z = np.load(sys.argv[1]); Y, A, P, M, R = z["Y"].astype(float), z["A"].astype(float), z["P"].astype(float), [str(x) for x in z["M"]], [str(x) for x in z["R"]]; rng = np.random.default_rng(1)
def sc(f, o, thr):
    m = np.isfinite(f) & np.isfinite(o); f, o = f[m] >= thr - 1e-6, o[m] >= thr - 1e-6; return np.array([(f & o).sum(), (~f & o).sum(), (f & ~o).sum(), m.sum()], float)
def tx(c): h, mi, fa, n = c; return "POD %3.0f%% FAR %3.0f%% CSI %.3f arie %.2f (%d/%d)" % (100 * h / max(h + mi, 1), 100 * fa / max(h + fa, 1), h / max(h + mi + fa, 1), (h + fa) / max(h + mi, 1), h, h + mi)
csi = lambda c: c[..., 0] / np.maximum(c[..., :3].sum(-1), 1)
def boot(a, b):
    """intervalul de 95 % al diferenței CSI a − b, reeșantionând rulări (zile) întregi; a, b: [zile, 4]"""
    i = rng.integers(0, len(a), (4000, len(a))); d = csi(a[i].sum(1)) - csi(b[i].sum(1)); return "ΔCSI %+.3f [%+.3f, %+.3f]" % (csi(a.sum(0)) - csi(b.sum(0)), *np.percentile(d, [2.5, 97.5]))
print("## 1. Ploaia pe 6 h (ore 7–30 ale rulării 00 UTC), numai cazuri comune tuturor")
ND = len(R); o6 = np.stack([Y[:, k:k + 6].sum(1) for k in (6, 12, 18, 24)], 1); F = {"ALARO corect (diferența cumulului)": np.stack([A[:, k + 5] - A[:, k - 1] for k in (6, 12, 18, 24)], 1), "ALARO ca în radar azi (cumul / oră × 6)": np.stack([A[:, k + 5] / (k + 6) * 6 for k in (6, 12, 18, 24)], 1)}
for m, nm in enumerate(M): F[nm] = np.stack([P[m][:, k:k + 6].sum(1) for k in (6, 12, 18, 24)], 1)
# lipsurile orelor sinoptice apar mai ales când plouă, deci suma completă pe 6 h există aproape numai pe vreme uscată. Se iau: „cu ploaie” = orele
# existente ating deja pragul (sigur), „fără” = toate cele 6 ore există și suma e sub prag (sigur). Restul se exclude, la fel pentru toate modelele
part = np.stack([np.nansum(Y[:, k:k + 6], 1) for k in (6, 12, 18, 24)], 1); tot = np.stack([np.isfinite(Y[:, k:k + 6]).all(1) for k in (6, 12, 18, 24)], 1); com = np.logical_and.reduce([np.isfinite(x) for x in F.values()])
for thr in (.1, .5, 1, 5):
    ob = np.where(com & (part >= thr - 1e-6), 99., np.where(com & tot, 0., np.nan)); D = {}
    for nm, x in F.items():
        c = np.array([sc(np.where(x[a] >= thr - 1e-6, 99., 0.), ob[a], thr) for a in range(ND)]); D[nm] = c; print("≥%g mm  %-40s %s" % (thr, nm, tx(c.sum(0))))
    a, b = list(D)[:2]; print("        corect − azi:", boot(D[a], D[b]), "| corect − ICON:", boot(D[a], D["ICON"]), "| azi − ICON:", boot(D[b], D["ICON"]))
print("\n## 2. Detectarea orară; termene de model 5–18 h (ce vede utilizatorul la +4…+6 h, după întârzierea rulărilor)")
S = [h for h in range(4, 18) if (h + 1) % 3]; o = Y[:, S]; print("fără orele sinoptice (03, 06, … UTC)")
G = {nm: P[m][:, S] for m, nm in enumerate(M)}; st = np.stack(list(G.values())); ok = np.isfinite(o) & np.isfinite(st).all(0); med = st.mean(0)
def pmm(mean, st, ok):
    """media potrivită pe distribuție (Ebert 2001): ordinea o dă media, valorile vin din toate modelele la un loc, pe fiecare oră"""
    out = np.full(mean.shape, np.nan)
    for a in range(mean.shape[0]):
        for h in range(mean.shape[1]):
            j = np.nonzero(ok[a, h])[0]
            if len(j): v = np.sort(st[:, a, h, j].ravel())[::-1][len(st) // 2::len(st)]; out[a, h, j[np.argsort(-mean[a, h, j], kind="stable")]] = v
    return out
G["media (ca azi)"] = med; G["media potrivită (PMM)"] = pmm(med, st, ok); G["maximul"] = st.max(0); G["mediana"] = np.median(st, 0)
print("cazuri", int(ok.sum()))
for thr in (.1, .5, 1, 2):
    D = {nm: np.array([sc(np.where(ok[a], x[a], np.nan), o[a], thr) for a in range(ND)]) for nm, x in G.items()}
    for k in (1, 2, 3): D["cel puțin %d din %d modele" % (k, len(st))] = np.array([sc(np.where(ok[a], ((st[:, a] >= thr - 1e-6).sum(0) >= k) * 99., np.nan), o[a], thr) for a in range(ND)])
    # pragul ales fără ziua verificată (o zi lăsată deoparte)
    T = [t for t in (.02, .05, .1, .15, .2, .3, .4, .5, .7, 1, 1.5, 2)]; K = np.array([[sc(np.where(ok[a], (med[a] >= t) * 99., np.nan), o[a], thr) for a in range(ND)] for t in T]); L = []
    for a in range(ND): q = np.arange(ND) != a; L.append(int(np.argmax(csi(K[:, q].sum(1)))))
    D["media, prag ales din celelalte zile"] = np.array([K[L[a], a] for a in range(ND)]); print("\nobservat ≥%g mm/h; praguri alese pentru medie: %s" % (thr, sorted({T[x] for x in L})))
    for nm, c in D.items(): print("  %-38s %s   față de medie: %s" % (nm, tx(c.sum(0)), boot(c, D["media (ca azi)"])))
