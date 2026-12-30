"""Apariția ploii acolo unde extrapolarea nu are ce muta (B47-5, prioritatea 5): fulgerele LI și răcirea vârfului norilor FCI, din vara 2026, folosite NUMAI dacă erau publicate la emitere (ora publicării din Data Store).
   python geneza.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   Regulile, fixate înaintea oricărui scor. Regimul pixelului: regim.py. Semnale la emitere, mutate cu deplasarea estimată; pixelul este prognozat „ploaie” dacă originea lui este la cel mult r km de semnal (r = 6 sau 15):
     fulger   cel puțin o descărcare LI (0691) în ultimele 30 de minute
     racire   vârf de nor ≤ 0 °C, mai rece cu ≥ 8 K decât cel mai rece vârf din vecinătatea de 10 km cu 30 de minute înainte (vecinătatea ține loc de urmărire; cer senin = 300 K)
     ambele, oricare
   Adevărul: radarul B de la termen (vecinătate zero) și, separat, „lovit” dacă ploaia este la cel mult 10 km. Calibrare: nu admite nimic."""
import collections, datetime as dt, glob, io, pickle, sys, time
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("GZ|", *a, flush=True); TER = (30, 60, 90, 120, 180); PR = (.5, 2., 5.); SEM = ("fulger", "racire", "ambele", "oricare"); RZ = (6, 15); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5)


def geos(x, y):
    """unghiurile MTG (x pozitiv spre vest) → (lat, lon); elipsoidul GRS80, satelit la 0°"""
    a, b, H = 6378137., 6356752.314245, 42164537.; x = -x; cx, sx, cy, sy = np.cos(x), np.sin(x), np.cos(y), np.sin(y); q = (cy * cx) ** 2 + (sy) ** 2 * a * a / b / b + (cy * sx) ** 2; B = H * cy * cx; d = B * B - q * (H * H - a * a)
    with np.errstate(invalid="ignore"): s = (B - np.sqrt(d)) / q
    X, Y, Z = H - s * cy * cx, s * cy * sx, s * sy; return np.degrees(np.arctan(a * a / b / b * Z / np.hypot(X, Y))), np.degrees(np.arctan2(Y, X))


def varfuri(b, cutie):
    """(lat, lon, temperatura vârfului în K, NaN = fără nor), cu corecția de paralaxă a produsului, numai în cutie"""
    import h5py
    with h5py.File(io.BytesIO(b), "r") as f:
        X, Y = (f[k][:] * f[k].attrs["scale_factor"][0] + f[k].attrs["add_offset"][0] for k in "xy"); la, lo = geos(X[::8][None], Y[::8][:, None]); m = (la >= cutie[0] - 1) & (la <= cutie[1] + 1) & (lo >= cutie[2] - 1) & (lo <= cutie[3] + 1); i, j = np.where(m); si, sj = slice(i.min() * 8, i.max() * 8 + 8), slice(j.min() * 8, j.max() * 8 + 8); la, lo = geos(X[sj][None], Y[si][:, None]); T = f["cloud_top_temperature"][si, sj].astype(float); T[T == 65535] = np.nan; g = lambda n: np.where((v := f[n][si, sj].astype(float)) == -127, 0, v) * .01; return la + g("delta_latitude"), lo + g("delta_longitude"), T * .01


def descarcari(D):
    import h5py
    o = []
    for n, b in D.items():
        if "BODY" not in n: continue
        with h5py.File(io.BytesIO(b), "r") as f: v = lambda k: f[k][:]; la, lo = v("latitude"), v("longitude"); ok = (la != -32767) & (lo != -32767); o.append(np.stack([la * .0027, lo * .0027, v("flash_time")], 1)[ok])
    return np.concatenate(o) if o else np.zeros((0, 3))


def ruleaza(f, ies):
    import warnings; warnings.simplefilter("ignore"); import mtg, radar_galati as rg; from regim import REGIM, Regim; from scipy.ndimage import distance_transform_edt as edt, maximum_filter, minimum_filter; from scipy.spatial import cKDTree
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Q, Z = (q[k] for k in ("rate", "cls", "qv", "z")); P = rg.PSL; sh = R.shape[1:]; de = lambda n: np.where(R[n] == 65535, np.nan, R[n] / 100.).astype(np.float32); y0, x0 = P[0].start or 0, P[1].start or 0; la, lo = rg.GLAT[P], rg.GLON[P]; IN = rg.INSIDE; DOM = {"Romania": IN, "Galati": IN & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(n); z = np.where((Z[n] > 0) & (C[n] >= 3), (Z[n].astype(np.float32) - 40) / 2, rg.NC_ZZERO); x = np.full((rg.GH, rg.GW), np.nan, np.float32); x[P] = r if not kind else np.where(np.isfinite(r), z, np.nan); return x
    rg.NC_STEPS = 36; rg.load_comp = load_comp; adv = lambda n: np.where(np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool), de(n), np.nan); ord_ = 1 if la[1, 0] > la[0, 0] else -1; rand = lambda a: np.round(np.interp(a, la[::ord_, 0], np.arange(sh[0])[::ord_], left=-1, right=-1)).astype(int); col = lambda o: np.round(np.interp(o, lo[0], np.arange(sh[1]), left=-1, right=-1)).astype(int); cut = (la.min(), la.max(), lo.min(), lo.max())
    z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC) + dt.timedelta(hours=1); zi = z0.date(); nr = collections.Counter(); J = {}; t9 = time.time(); a, b = z0 - dt.timedelta(minutes=100), z0 + dt.timedelta(hours=22); LI, CT = mtg.cauta("EO:EUM:DAT:0691", a, b), mtg.cauta("EO:EUM:DAT:0681", a, b); S(zi, "produse LI", len(LI), "vârfuri", len(CT)); FL, TC = {}, {}; ep = dt.datetime(2000, 1, 1, tzinfo=UTC)
    def fulgere(e):
        X = []
        for p in LI:
            if e - dt.timedelta(minutes=31) <= p[0] and p[1] <= e:
                if p[2] not in FL:
                    try: x = descarcari(mtg.adu("EO:EUM:DAT:0691", p[2])); FL[p[2]] = x[(x[:, 0] >= cut[0]) & (x[:, 0] <= cut[1]) & (x[:, 1] >= cut[2]) & (x[:, 1] <= cut[3])]
                    except Exception as er: nr["LI necitit: " + repr(er)[:60]] += 1; FL[p[2]] = None
                if FL[p[2]] is None: return None
                X.append(FL[p[2]])
        if len(X) < 2: return None                          # sub două fișiere: lipsă, nu „fără fulgere”
        x = np.concatenate(X); s = (e - ep).total_seconds(); return x[(x[:, 2] > s - 1800) & (x[:, 2] <= s)]
    def varf(e):
        p = [x for x in CT if x[1] <= e and x[0] >= e - dt.timedelta(minutes=25)]
        if not p: return None
        p = p[-1]
        if p[2] not in TC:
            try: D = mtg.adu("EO:EUM:DAT:0681", p[2]); A, O, T = varfuri(next(iter(D.values())), cut); d, i = cKDTree(np.stack([A.ravel() * 1.45, O.ravel()], 1)).query(np.stack([la.ravel() * 1.45, lo.ravel()], 1), distance_upper_bound=.06); g = np.isfinite(d); T_ = np.full(la.size, np.nan); T_[g] = T.ravel()[i[g]]; w = g.reshape(sh); TC[p[2]] = np.where(w, np.where(np.isfinite(T_.reshape(sh)), T_.reshape(sh), 300.), np.nan)
            except Exception as er: nr["vârf necitit: " + repr(er)[:60]] += 1; TC[p[2]] = None
        return TC[p[2]]
    for e in [z0 + k * dt.timedelta(minutes=30) for k in range(42)]:
        m = K(e); nr["emiteri"] += 1
        if not all(K(e - k * D5) in KM for k in (10, 5, 0)): nr["fără istoric radar"] += 1; continue
        nc = rg.nowcast(m)
        if nc is None or not nc.get("mot"): nr["fără deplasare: fără semnal mutat"] += 1; continue
        r0 = de(KM[m]); zz = np.where(Z[KM[m]] > 0, (Z[KM[m]].astype(np.float32) - 40) / 2, np.nan); rx = Regim(r0, zz); fl, T1, T0 = fulgere(e), varf(e), varf(e - dt.timedelta(minutes=30)); st = nc.get("steps") or rg.sl_steps(nc["mot"], 36); G = {}
        if fl is not None:
            M = np.zeros(sh, bool); i, j = rand(fl[:, 0]), col(fl[:, 1]); ok = (i >= 0) & (j >= 0); M[i[ok], j[ok]] = True; G["fulger"] = M; nr["descărcări"] += int(ok.sum()); w = edt(~(np.nan_to_num(zz, nan=-99) >= 35)); u = IN[i[ok], j[ok]]; nr["descărcări în cerc"] += int(u.sum()); nr["… la cel mult 15 km de ≥ 35 dBZ"] += int((w[i[ok], j[ok]][u] <= 15).sum())
        else: nr["emiteri fără LI"] += 1
        if T1 is not None and T0 is not None: G["racire"] = np.nan_to_num(T1, nan=999) <= 273.15; G["racire"] &= minimum_filter(np.nan_to_num(T0, nan=300.), 21) - np.nan_to_num(T1, nan=999) >= 8; nr["pixeli cu răcire"] += int((G["racire"] & IN).sum()); g = IN & (np.nan_to_num(r0) >= 5); nr["pixeli ≥ 5 mm/h"] += int(g.sum()); nr["… cu vârf sub 0 °C"] += int((np.nan_to_num(T1[g], nan=999) <= 273.15).sum())
        else: nr["emiteri fără vârfuri"] += 1
        if len(G) < 2: nr["emiteri nejudecate"] += 1; continue
        dist = {k: (edt(~v) if v.any() else np.full(sh, 1e9)) for k, v in G.items()}
        for L in TER:
            k = K(e + dt.timedelta(minutes=L))
            if k not in KM: nr["fără adevăr"] += 1; continue
            o = adv(KM[k]); oy, ox = st[L // 5 - 1][0][P] - y0, st[L // 5 - 1][1][P] - x0; cod = rx.la(L, oy, ox); iy, ix = (np.clip(np.round(np.nan_to_num(v, nan=-1)).astype(int), 0, n - 1) for v, n in ((oy, sh[0]), (ox, sh[1]))); W = {s: d[iy, ix] for s, d in dist.items()}; W["ambele"] = np.maximum(W["fulger"], W["racire"]); W["oricare"] = np.minimum(W["fulger"], W["racire"])
            for p in PR:
                O = np.nan_to_num(o, nan=-1) >= p; V = maximum_filter(O, 21)
                for d, D in DOM.items():
                    for n, rn in enumerate(REGIM):
                        g = D & np.isfinite(o) & (cod == n); a_ = J.setdefault((d, rn, L, p, "baza"), np.zeros(4)); a_ += [O[g].sum(), g.sum(), V[g].sum(), 0]
                        for s in SEM:
                            for r in RZ: F = g & (W[s] <= r); a_ = J.setdefault((d, rn, L, p, s, r), np.zeros(4)); a_ += [(F & O).sum(), F.sum(), (F & V).sum(), 0]
    pickle.dump({"zi": zi, "J": J, "nr": nr}, open("%s/geneza_%s.pkl" % (ies, zi), "wb")); S(zi, "%.0f s" % (time.time() - t9), dict(nr))


def aduna(dos):
    P = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(dos + "/**/geneza_*.pkl", recursive=True))]; S("zile", len(P), [str(p["zi"]) for p in P]); S(dict(sum((p["nr"] for p in P), collections.Counter()))); g = np.random.default_rng(27)
    for d in ("Romania", "Galati"):
        for rn in ("fara ecou", "slab", "necunoscut"):
            for L in TER:
                for p in PR:
                    B = np.array([q["J"].get((d, rn, L, p, "baza"), np.zeros(4)) for q in P]); o, n = B[:, 0].sum(), B[:, 1].sum()
                    if o < 50: continue
                    x = []
                    for s in SEM:
                        for r in RZ:
                            A = np.array([q["J"].get((d, rn, L, p, s, r), np.zeros(4)) for q in P]); h, f = A[:, 0].sum(), A[:, 1].sum(); i = g.integers(0, len(P), (500, len(P))); pod = A[i, 0].sum(1) / np.maximum(B[i, 0].sum(1), 1); x.append("%s %d: POD %.3f [%.3f, %.3f] succes %.3f (de %.1f ori baza), la 10 km %.3f, FA %d" % (s, r, h / o, *np.percentile(pod, [2.5, 97.5]), h / max(f, 1), h / max(f, 1) / (o / n), A[:, 2].sum() / max(f, 1), f - h))
                    S(d, "|", rn, "| +%d ≥ %g | observați %d din %d (baza %.4f, la 10 km %.3f) |" % (L, p, o, n, o / n, B[:, 2].sum() / n), " | ".join(x))


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
