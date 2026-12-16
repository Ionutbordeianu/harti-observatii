"""Fizica parametrilor convectivi, vectorizată pe coloane de model (folosită de instabilitate.py).

Profilul fiecărei coloane = punctul de la sol (presiunea la sol, T și Td la 2 m, vântul la 10 m) + nivelurile de
presiune ale modelului de deasupra solului, interpolate liniar în ln p pe o grilă fină de 10 hPa (1050 … 100 hPa).

Termodinamica (formulele standard folosite și de SPC / ESSL / MetPy):
  - presiunea vaporilor la saturație și temperatura de condensare (LCL): Bolton (1980), Mon. Wea. Rev. 108, 1046–1053,
    ec. 10 și 15;
  - temperatura potențială echivalentă (conservată în ascensiunea pseudoadiabatică): Bolton (1980), ec. 39;
  - CAPE și CIN cu corecția de temperatură virtuală (Doswell & Rasmussen 1994, Wea. Forecasting 9, 625–629);
    CAPE = integrala flotabilității între LFC și EL (ca MetPy), CIN = aria negativă de sub LFC (ca SPC);
  - parcelele: de la sol (SB), amestecată pe primii 100 hPa (ML, ca la SPC) și cea mai instabilă (MU): parcela cu
    θe maxim în primii 300 hPa (SPC / MetPy) sau cea de la sol, dacă aceasta are CAPE mai mare;
  - DCAPE: parcela cu θe minim în stratul 700–500 hPa coborâtă pseudoadiabatic până la sol (definiția din MetPy);
  - temperatura de termometru umed pe verticală (aceeași pseudoadiabată), înălțimea izotermei 0 °C de termometru umed
    (WBZ, predictor al grindinei mari în AR-CHaMo; Battaglioli et al. 2023, NHESS 23, 3651–3669);
  - cinematica: forfecarea 0–1 km, 0–6 km și 925–500 hPa, mișcarea furtunii din dreapta după Bunkers et al. (2000,
    Wea. Forecasting 15, 61–79), elicitatea relativă la furtună (SRH) 0–1 și 0–3 km (Davies-Jones et al. 1990);
  - indicii compuși: WMAXSHEAR (Taszarek et al. 2020, J. Climate 33, 10263–10286), SCP și STP (Thompson et al. 2003,
    2012; formele SPC cu straturi fixe), SHIP (SPC).
"""
import warnings

import numpy as np

RD = 287.04
CP = 1005.7
KAPPA = RD / CP
EPS = 0.62197
G = 9.80665
PF = np.arange(1050.0, 99.0, -10.0)          # grila fină (hPa), de jos în sus
LNPF = np.log(PF)


def es_hpa(tk):
    tc = tk - 273.15
    return 6.112 * np.exp(17.67 * tc / (tc + 243.5))


def mixr(e, p):
    return EPS * e / np.maximum(p - e, 1e-3)


def tv(tk, r):
    return tk * (1.0 + r / EPS) / (1.0 + r)


def t_lcl(tk, tdk):
    """Bolton (1980) ec. 15"""
    return 1.0 / (1.0 / (tdk - 56.0) + np.log(tk / tdk) / 800.0) + 56.0


def theta_e(tk, p, r, tl):
    """Bolton (1980) ec. 39; r în kg/kg"""
    rg = r * 1000.0
    th = tk * (1000.0 / p) ** (0.2854 * (1.0 - 0.28e-3 * rg))
    return th * np.exp((3.376 / tl - 0.00254) * rg * (1.0 + 0.81e-3 * rg))


def theta_e_sat(tk, p):
    r = mixr(es_hpa(tk), p)
    return theta_e(tk, p, r, tk)


def t_on_moist(the, p, t0):  # (păstrat pentru teste)
    """temperatura (K) a parcelei saturate cu θe dat la presiunea p (Newton, vectorizat)"""
    t = np.array(t0, np.float64, copy=True)
    for _ in range(12):
        f = theta_e_sat(t, p) - the
        d = (theta_e_sat(t + 0.05, p) - theta_e_sat(t - 0.05, p)) / 0.1
        t = t - f / np.where(np.abs(d) < 1e-6, 1e-6, d)
        t = np.clip(t, 150.0, 340.0)
    return t


def build_profiles(ps, t2, td2, zs, u10, v10, plev, T, TD, Z, U, V):
    """profilele pe grila fină PF. ps, t2 (K), td2 (K), zs (m), u10, v10: (n,); plev: (L,) hPa;
       T, TD (K), Z (m), U, V: (L, n). Întoarce dict cu (n, K) — NaN sub sol."""
    n = ps.size; K = PF.size
    out = {k: np.full((n, K), np.nan) for k in ("T", "TD", "Z", "U", "V")}
    lp = np.log(plev.astype(np.float64))
    for i in range(n):
        ok = (plev < ps[i] - 1.0) & (Z[:, i] > zs[i] + 5.0) & np.isfinite(T[:, i])
        x = np.concatenate([[np.log(ps[i])], lp[ok]])          # descrescător
        if x.size < 3:
            continue
        sel = PF <= ps[i]
        xi = LNPF[sel]
        for nm, s0, A in (("T", t2[i], T), ("TD", td2[i], TD), ("Z", zs[i], Z), ("U", u10[i], U), ("V", v10[i], V)):
            y = np.concatenate([[s0], A[ok, i]])
            out[nm][i, sel] = np.interp(-xi, -x, y, left=np.nan, right=np.nan)
    out["TD"] = np.minimum(out["TD"], out["T"])
    out["ps"] = ps; out["zs"] = zs; out["t2"] = t2; out["td2"] = td2; out["u10"] = u10; out["v10"] = v10
    return out


LV = 2.501e6


def moist_lapse_dtdp(t, p):
    """dT/dp pe pseudoadiabată (K/hPa), formula folosită de MetPy (moist_lapse; Bakhshaii & Stull 2013)"""
    rs = mixr(es_hpa(t), p)
    return (1.0 / p) * (RD * t + LV * rs) / (CP + (LV * LV * rs * EPS) / (RD * t * t))


def moist_curve(t0, p0, P, sub=2):
    """temperatura pe pseudoadiabata care trece prin (t0, p0), la presiunile P (n, K) — RK4 de la p0 în sus și în jos"""
    n, K = P.shape
    out = np.full((n, K), np.nan)
    for direction in (-1, 1):                    # -1: în sus (presiune descrescătoare); 1: în jos
        t = np.array(t0, np.float64, copy=True); p = np.array(p0, np.float64, copy=True)
        ks = range(K) if direction == -1 else range(K - 1, -1, -1)
        for k in ks:
            target = P[:, k]
            go = (target <= p0) if direction == -1 else (target > p0)
            dp_tot = np.where(go, target - p, 0.0)
            h = dp_tot / sub
            for _ in range(sub):
                k1 = moist_lapse_dtdp(t, p)
                k2 = moist_lapse_dtdp(t + 0.5 * h * k1, p + 0.5 * h)
                k3 = moist_lapse_dtdp(t + 0.5 * h * k2, p + 0.5 * h)
                k4 = moist_lapse_dtdp(t + h * k3, p + h)
                t = t + h / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)
                p = p + h
            out[:, k] = np.where(go, t, out[:, k])
    return out


def moist_to(t0, p0, p1, sub=10):
    """element cu element: temperatura pe pseudoadiabata prin (t0, p0) la presiunea p1 (RK4, sub pași)"""
    t = np.array(t0, np.float64, copy=True); p = np.array(p0, np.float64, copy=True)
    h = (np.asarray(p1, np.float64) - p) / sub
    for _ in range(sub):
        k1 = moist_lapse_dtdp(t, p)
        k2 = moist_lapse_dtdp(t + 0.5 * h * k1, p + 0.5 * h)
        k3 = moist_lapse_dtdp(t + 0.5 * h * k2, p + 0.5 * h)
        k4 = moist_lapse_dtdp(t + h * k3, p + h)
        t = t + h / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)
        p = p + h
    return t


def _parcel_curve(p0, t0, td0, P, virtual=True):
    """temperatura (virtuală) a parcelei pornite de la (p0, t0, td0) pe nivelurile P (n, K); NaN sub p0:
       adiabata uscată până la LCL (Bolton 1980), apoi pseudoadiabata (RK4, ca MetPy)"""
    r0 = mixr(es_hpa(td0), p0)
    tl = t_lcl(t0, td0)
    pl = p0 * (tl / t0) ** (1.0 / KAPPA)
    th = t0 * (1000.0 / p0) ** KAPPA
    tm = moist_curve(tl, pl, P)
    dry = P >= pl[:, None]
    t = np.where(dry, th[:, None] * (P / 1000.0) ** KAPPA, tm)
    r = np.where(dry, r0[:, None], mixr(es_hpa(t), P))
    Tp = np.where(P <= p0[:, None] + 1e-6, tv(t, r) if virtual else t, np.nan)
    return Tp, pl, tl


def cape_cin(P, Tp, Tenv, p0, plcl):
    """CAPE, CIN (J/kg), LFC și EL (hPa), ca în MetPy (cape_cin, LFC „bottom”, EL „top”): CAPE = integrala
       flotabilității (cu semn) între LFC și EL; CIN = partea negativă dintre nivelul de pornire și LFC. LFC = primul
       strat pozitiv de la LCL în sus (LCL însuși dacă parcela e deja mai caldă acolo); EL = vârful ultimului strat pozitiv"""
    ok = np.isfinite(Tp) & np.isfinite(Tenv) & (P <= p0[:, None] + 1e-6)
    B = np.where(ok, Tp - Tenv, np.nan)
    lnp = np.log(P)
    n, K = B.shape
    Bm = 0.5 * (B[:, :-1] + B[:, 1:])
    dl = lnp[:, :-1] - lnp[:, 1:]
    valid = np.isfinite(Bm)
    pos = valid & (Bm > 0)
    idx = np.arange(K - 1)[None, :]
    ptop = P[:, 1:]                                           # vârful fiecărui strat
    above_lcl = ptop <= plcl[:, None]                         # strat care ajunge deasupra LCL
    cand = pos & above_lcl
    lfc_k = np.where(cand.any(1), np.argmax(cand, 1), -1)
    last_pos = np.where(pos.any(1), np.max(np.where(pos, idx, -1), 1), -1)
    has = (lfc_k >= 0) & (last_pos >= lfc_k)
    in_cape = valid & has[:, None] & (idx >= lfc_k[:, None]) & (idx <= last_pos[:, None])
    in_cin = valid & (idx < np.where(has, lfc_k, K)[:, None]) & (Bm < 0)
    cape = np.maximum(RD * np.sum(np.where(in_cape, Bm * dl, 0.0), 1), 0.0)
    cin = np.where(has, RD * np.sum(np.where(in_cin, Bm * dl, 0.0), 1), 0.0)
    rows = np.arange(n)
    lfc = np.where(has, P[rows, np.clip(lfc_k, 0, K - 1)], np.nan)
    el = np.where(has, P[rows, np.clip(last_pos + 1, 0, K - 1)], np.nan)
    return cape, cin, lfc, el


def _interp_rows(X, A, x):
    """pe fiecare rând: A interpolat liniar la x, X crescător pe rând (NaN-urile de la capete permise)"""
    n, K = X.shape
    x = np.broadcast_to(np.asarray(x, np.float64), (n,))
    Xf = np.where(np.isfinite(X) & np.isfinite(A), X, np.nan)
    cnt = np.sum(Xf <= x[:, None], 1)                         # câte puncte valide sunt ≤ x (NaN nu se numără)
    # indicii punctelor valide, în ordine: cel de dinainte și cel de după x
    order = np.argsort(np.where(np.isfinite(Xf), Xf, np.inf), 1)
    Xs = np.take_along_axis(Xf, order, 1); As = np.take_along_axis(A, order, 1)
    nv = np.isfinite(Xs).sum(1)
    i0 = np.clip(cnt - 1, 0, K - 1); i1 = np.clip(cnt, 0, K - 1)
    r = np.arange(n)
    x0, x1 = Xs[r, i0], Xs[r, i1]; a0, a1 = As[r, i0], As[r, i1]
    ok = (cnt >= 1) & (cnt < nv)
    exact = (cnt >= 1) & (x0 == x)
    w = np.where(x1 > x0, (x - x0) / np.where(x1 > x0, x1 - x0, 1.0), 0.0)
    out = np.where(ok, a0 + (a1 - a0) * w, np.nan)
    return np.where(exact, a0, out)


def interp_p(P, A, p):
    """A (n, K) la presiunea p (scalar sau (n,)), liniar în ln p"""
    p = np.broadcast_to(np.asarray(p, np.float64), (P.shape[0],))
    return _interp_rows(-np.log(P), A, -np.log(p))


def interp_h(H, A, h):
    """A (n, K) la înălțimea h (m deasupra solului), liniar"""
    return _interp_rows(H, A, h)


def layer_mean(H, A, h0, h1):
    """media (neponderată de presiune) a lui A între h0 și h1 m deasupra solului, pe grila fină + capete"""
    m = (H >= h0) & (H <= h1) & np.isfinite(A)
    a0 = interp_h(H, A, h0); a1 = interp_h(H, A, h1)
    s = np.nansum(np.where(m, A, 0.0), 1) + np.nan_to_num(a0) + np.nan_to_num(a1)
    c = m.sum(1) + np.isfinite(a0) + np.isfinite(a1)
    return np.where(c > 0, s / np.maximum(c, 1), np.nan)


def srh(H, U, V, cx, cy, top):
    """elicitatea relativă la furtună (m²/s²) între sol și top (m), Davies-Jones et al. (1990)"""
    n, K = H.shape
    hh = np.where(H <= top, H, np.nan)
    ut = interp_h(H, U, top); vt = interp_h(H, V, top)
    tot = np.zeros(n)
    for k in range(K - 1):
        h0, h1 = hh[:, k], hh[:, k + 1]
        u0, v0 = U[:, k] - cx, V[:, k] - cy
        u1 = np.where(np.isfinite(h1), U[:, k + 1], ut) - cx
        v1 = np.where(np.isfinite(h1), V[:, k + 1], vt) - cy
        m = np.isfinite(h0) & np.isfinite(u0) & np.isfinite(u1) & np.isfinite(v0) & np.isfinite(v1)
        tot += np.where(m, (u1 * v0 - u0 * v1), 0.0)
        if not np.isfinite(hh[:, k + 1:]).any():
            break
    return tot


def compute(pr):
    """toți parametrii pe coloane: pr = build_profiles(...)"""
    T, TD, Z, U, V = pr["T"], pr["TD"], pr["Z"], pr["U"], pr["V"]
    ps = pr["ps"]; zs = pr["zs"]
    n, K = T.shape
    P = np.broadcast_to(PF[None, :], (n, K)).astype(np.float64)
    valid = np.isfinite(T)
    E = es_hpa(TD); R = mixr(E, P)
    TVE = tv(T, R)
    H = Z - zs[:, None]                                       # m deasupra solului
    out = {}
    # --- parcela de la sol
    Tp_sb, pl, tl = _parcel_curve(ps, pr["t2"], np.minimum(pr["td2"], pr["t2"]), P)
    out["sbcape"], out["sbcin"], sb_lfc, sb_el = cape_cin(P, Tp_sb, TVE, ps, pl)
    Ps_ = np.concatenate([ps[:, None], P], 1); Hs_ = np.concatenate([np.zeros((n, 1)), np.where(P < ps[:, None], H, np.nan)], 1)
    out["sblcl"] = np.where(pl >= ps, 0.0, np.maximum(interp_p(Ps_, Hs_, pl), 0.0))
    # --- parcela amestecată pe primii 100 hPa (θ și r medii)
    th = T * (1000.0 / P) ** KAPPA
    ml = valid & (P >= ps[:, None] - 100.0)
    with np.errstate(invalid="ignore"):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)      # (coloane fără date: rămân NaN)
            th_m = np.nanmean(np.where(ml, th, np.nan), 1); r_m = np.nanmean(np.where(ml, R, np.nan), 1)
    t0 = th_m * (ps / 1000.0) ** KAPPA
    e0 = r_m * ps / (EPS + r_m)
    td0 = 243.5 * np.log(e0 / 6.112) / (17.67 - np.log(e0 / 6.112)) + 273.15
    td0 = np.minimum(td0, t0)
    Tp, pl_ml, _ = _parcel_curve(ps, t0, td0, P)
    out["mlcape"], out["mlcin"], ml_lfc, _ = cape_cin(P, Tp, TVE, ps, pl_ml)
    out["mllcl"] = np.where(pl_ml >= ps, 0.0, np.maximum(interp_p(Ps_, Hs_, pl_ml), 0.0))
    out["mlmr"] = r_m * 1000.0                                # g/kg
    # --- parcela cea mai instabilă (θe maxim în primii 300 hPa)
    TL = t_lcl(T, TD)
    THE = theta_e(T, P, R, TL)
    mu = valid & (P >= ps[:, None] - 300.0)
    kmu = np.argmax(np.where(mu, THE, -np.inf), 1)
    rows = np.arange(n)
    pmu = P[rows, kmu]; tmu = T[rows, kmu]; tdmu = TD[rows, kmu]
    Tp_mu, pl_mu, _ = _parcel_curve(pmu, tmu, tdmu, P)
    out["mucape"], out["mucin"], mu_lfc, mu_el = cape_cin(P, Tp_mu, TVE, pmu, pl_mu)
    out["mumr"] = R[rows, kmu] * 1000.0
    # când parcela de la sol (2 m, adesea mai caldă decât primul nivel al grilei fine) e mai instabilă, ea e parcela MU
    sbb = out["sbcape"] > out["mucape"]
    if sbb.any():
        out["mucape"] = np.where(sbb, out["sbcape"], out["mucape"]); out["mucin"] = np.where(sbb, out["sbcin"], out["mucin"])
        Tp_mu = np.where(sbb[:, None], Tp_sb, Tp_mu); mu_el = np.where(sbb, sb_el, mu_el)
        out["mumr"] = np.where(sbb, mixr(es_hpa(np.minimum(pr["td2"], pr["t2"])), ps) * 1000.0, out["mumr"])
    # indicele de ridicare al parcelei MU la 500 hPa (temperaturi virtuale)
    out["muli"] = interp_p(P, TVE, 500.0) - interp_p(P, Tp_mu, 500.0)
    # --- vârful norului (EL) al parcelei MU, ca înălțime
    out["muel"] = interp_p(P, Z, mu_el)
    # --- temperatura de termometru umed pe verticală (pseudoadiabata prin LCL-ul fiecărui nivel, regula lui Normand)
    TLk = t_lcl(T, TD)
    PLk = P * (TLk / T) ** (1.0 / KAPPA)
    # (doar până la 400 hPa: izoterma 0 °C de termometru umed și nivelul de pornire al DCAPE sunt sub)
    kw = int(np.sum(PF >= 400.0))
    vw = valid[:, :kw]
    Tw = np.full((n, K), np.nan)
    Tw[:, :kw] = np.where(vw, moist_to(np.where(vw, TLk[:, :kw], 273.0), np.where(vw, PLk[:, :kw], P[:, :kw]), P[:, :kw], sub=3), np.nan)
    # Profil termo-umed păstrat separat pentru clasificarea experimentală.
    import faza
    out.update(faza.profile(pr["t2"]-273.15, moist_to(tl,pl,ps)-273.15, H, Tw-273.15))
    # --- DCAPE (ca MetPy downdraft_cape): parcela cu θe minim în stratul 700–500 hPa (deasupra solului) pornește cu
    #     temperatura de termometru umed de acolo și coboară pseudoadiabatic până la sol; temperaturi virtuale
    top = np.minimum(700.0, ps - 1.0)
    dz = valid & (P <= top[:, None]) & (P >= top[:, None] - 200.0)
    kd = np.argmin(np.where(dz, THE, np.inf), 1)
    pd = P[rows, kd]; twd = Tw[rows, kd]
    tdc = moist_curve(twd, pd, P, sub=2)
    below = valid & (P >= pd[:, None])
    tvp = tv(tdc, mixr(es_hpa(tdc), P))
    D = np.where(below, TVE - tvp, np.nan)
    Dm = 0.5 * (D[:, :-1] + D[:, 1:])
    dl = np.log(P[:, :-1]) - np.log(P[:, 1:])
    out["dcape"] = np.where(dz.any(1), np.maximum(RD * np.nansum(np.where(np.isfinite(Dm), Dm * dl, 0.0), 1), 0.0), np.nan)
    # --- izotermele 0 °C (aer și termometru umed): cel mai de sus nivel cu trecere prin 0 °C
    def zero_h(A):
        res = np.full(n, np.nan)
        for k in range(K - 1):
            a, b = A[:, k] - 273.15, A[:, k + 1] - 273.15
            m = np.isfinite(a) & np.isfinite(b) & (a >= 0) & (b < 0)
            hz = H[:, k] + (H[:, k + 1] - H[:, k]) * a / np.where(a - b == 0, 1, a - b)
            res = np.where(m, hz, res)
        allcold = ~np.any(valid & (A > 273.15), 1)
        return np.where(allcold, 0.0, res)
    out["wbz"] = zero_h(Tw)
    out["frz"] = zero_h(T)
    # --- gradientul termic 700–500 hPa (K/km) și temperatura la 500 hPa
    t7, t5 = interp_p(P, T, 700.0), interp_p(P, T, 500.0)
    z7, z5 = interp_p(P, Z, 700.0), interp_p(P, Z, 500.0)
    out["lr75"] = (t7 - t5) / ((z5 - z7) / 1000.0)
    out["t500"] = t5 - 273.15
    # --- apa precipitabilă (mm) și umezeala relativă medie 850–500 hPa (%); umezeala specifică la 925 hPa (g/kg)
    q = R / (1.0 + R)
    dp = (P[:, :-1] - P[:, 1:]) * 100.0
    qm = 0.5 * (q[:, :-1] + q[:, 1:])
    out["pw"] = np.nansum(np.where(np.isfinite(qm), qm * dp / G, 0.0), 1)
    RH = 100.0 * E / es_hpa(T)
    lay = valid & (P <= 850.0) & (P >= 500.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        out["rh85"] = np.nanmean(np.where(lay, RH, np.nan), 1)
    for level in (850,700,500):
        out[f"rh{level}"] = np.where(ps>level, np.clip(interp_p(P,RH,float(level)),0,100),np.nan)
    out["q925"] = interp_p(P, q, 925.0) * 1000.0
    # --- vântul: forfecări, mișcarea furtunii (Bunkers), SRH
    u10, v10 = pr["u10"], pr["v10"]
    U = U.copy(); V = V.copy()
    U[:, :][~valid] = np.nan; V[:, :][~valid] = np.nan
    u1, v1 = interp_h(H, U, 1000.0), interp_h(H, V, 1000.0)
    u6, v6 = interp_h(H, U, 6000.0), interp_h(H, V, 6000.0)
    out["lls"] = np.hypot(u1 - u10, v1 - v10)
    out["dls"] = np.hypot(u6 - u10, v6 - v10)
    out["bs9250"] = np.hypot(interp_p(P, U, 500.0) - interp_p(P, U, 925.0), interp_p(P, V, 500.0) - interp_p(P, V, 925.0))
    um = layer_mean(H, U, 0.0, 6000.0); vm = layer_mean(H, V, 0.0, 6000.0)
    us = layer_mean(H, U, 5500.0, 6000.0) - layer_mean(H, U, 0.0, 500.0)
    vs = layer_mean(H, V, 5500.0, 6000.0) - layer_mean(H, V, 0.0, 500.0)
    sm = np.maximum(np.hypot(us, vs), 0.1)
    cx = um + 7.5 * vs / sm; cy = vm - 7.5 * us / sm          # furtuna din dreapta (Bunkers et al. 2000)
    out["rmu"], out["rmv"] = cx, cy
    Hs = np.concatenate([np.zeros((n, 1)), np.where(H > 10.0, H, np.nan)], 1)
    Us = np.concatenate([u10[:, None], np.where(H > 10.0, U, np.nan)], 1)
    Vs = np.concatenate([v10[:, None], np.where(H > 10.0, V, np.nan)], 1)
    # coloanele cu niveluri lipsă (NaN) între sol și primul nivel se compactează: valorile rămân în ordinea înălțimii
    o = np.argsort(np.where(np.isfinite(Hs), Hs, 1e9), 1)
    Hs = np.take_along_axis(Hs, o, 1); Us = np.take_along_axis(Us, o, 1); Vs = np.take_along_axis(Vs, o, 1)
    out["srh1"] = srh(Hs, Us, Vs, cx, cy, 1000.0)
    out["srh3"] = srh(Hs, Us, Vs, cx, cy, 3000.0)
    out["mw06"] = np.hypot(um, vm)
    # --- indicii compuși
    out["wmaxshear"] = np.sqrt(2.0 * out["mucape"]) * out["dls"]
    dlsf = np.where(out["dls"] < 10.0, 0.0, np.minimum(out["dls"] / 20.0, 1.0))
    cinf = np.where(out["mucin"] < -40.0, -40.0 / np.minimum(out["mucin"], -40.0), 1.0)
    out["scp"] = np.maximum(out["mucape"] / 1000.0 * (out["srh3"] / 50.0) * dlsf * cinf, 0.0)
    lclf = np.clip((2000.0 - out["sblcl"]) / 1000.0, 0.0, 1.0)
    bwdf = np.where(out["dls"] < 12.5, 0.0, np.minimum(out["dls"], 30.0) / 20.0)
    sbcinf = np.clip((200.0 + out["sbcin"]) / 150.0, 0.0, 1.0)
    out["stp"] = np.maximum(out["sbcape"] / 1500.0 * lclf * (out["srh1"] / 150.0) * bwdf * sbcinf, 0.0)
    # SHIP (SPC): MUCAPE · r_MU · LR75 · (−T500) · DLS / 42 000 000, cu limitele SPC
    mr = np.clip(out["mumr"], 11.0, 13.6)
    t5c = np.minimum(out["t500"], -5.5)
    sh = np.clip(out["dls"], 7.0, 27.0)
    ship = out["mucape"] * mr * out["lr75"] * (-t5c) * sh / 42.0e6
    ship = np.where(out["mucape"] < 1300.0, ship * out["mucape"] / 1300.0, ship)
    ship = np.where(out["lr75"] < 5.8, ship * out["lr75"] / 5.8, ship)
    fz = out["frz"]
    ship = np.where(np.isfinite(fz) & (fz < 2400.0), ship * np.maximum(fz, 0.0) / 2400.0, ship)
    out["ship"] = np.maximum(ship, 0.0)
    return out
