"""Din datele brute (DATE/): adevărul radar, replica algoritmului operațional (funcțiile originale din radar_galati.py) și trăsăturile algoritmului nou.
   trasaturi.py K N DATE IESIRE. Regula timpului: pentru emiterea t se folosesc numai fișiere cu ora ≤ t și rulări deja disponibile la t."""
import datetime as dt, glob, json, os, sys, time
import numpy as np
from scipy.ndimage import uniform_filter, maximum_filter, distance_transform_edt
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(AICI)); sys.path.insert(0, AICI)
import radar_galati as g                                              # numai citire: sm_phase, sm_qmap, sm_shift, bilinear, grila paginii
from comun import CUT, PAS_EMITERE, UTC, ZI0, ZI1, opera_ij, zile
H = dt.timedelta(hours=1); TERM = (3, 4, 5, 6, 7, 8); TALG = (4, 5, 6); FCAP = 100.0
SCURT = {"A": "chmi_aladin_central_europe_2km", "I": "dwd_icon_eu", "E": "ecmwf_ifs025"}
INTARZ = {"A": 5.5, "I": 4.7, "E": 6.7}                               # ore până la apariția pe site (jurnalele radarului din 27.12.2026); numai 00 și 12 UTC
la, lo = g.GLAT[g.PSL], g.GLON[g.PSL]


def puncte():
    """o rețea de 10 km în România; conturul proiectului"""
    c = np.load(os.path.join(os.path.dirname(AICI), "romania_contur_inel.npy")); c = c if c[:, 0].max() < 40 else c[:, ::-1]
    m = np.zeros(la.shape, bool)                                      # punct în poligon (numărarea intersecțiilor); c = (lon, lat)
    for (x0, y0), (x1, y1) in zip(c, np.roll(c, -1, 0)):
        if y0 != y1: m ^= ((y0 > la) != (y1 > la)) & (lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0)
    j, i = np.meshgrid(np.arange(5, la.shape[0], 10), np.arange(5, la.shape[1], 10), indexing="ij"); k = m[j, i] & g.INSIDE[j, i]
    return j[k], i[k]


PJ, PI = puncte(); PLA, PLO = la[PJ, PI], lo[PJ, PI]; NP = PJ.size


def prop(a, n, prag=None):
    """media (sau fracția ≥ prag) pe o vecinătate n×n, numai din valorile valide; NaN unde sub jumătate sunt valide"""
    v = np.isfinite(a); x = np.where(v, a if prag is None else a >= prag, 0.0).astype(np.float64); c = uniform_filter(v.astype(np.float64), n, mode="constant"); s = uniform_filter(x, n, mode="constant")
    return np.where(c >= 0.5, s / np.maximum(c, 1e-9), np.nan)


class Rulare:
    def __init__(s, k, cale):
        z = np.load(cale); s.k = k; s.run = dt.datetime.strptime(cale[-14:-4], "%Y%m%d%H").replace(tzinfo=UTC); s.creat = dt.datetime.fromisoformat(str(z["creat"]).replace("Z", "+00:00")); s.z = z; s.pas = int(z["pas"]) // 3600; s.c = {}
        if k == "A":
            import pyproj; T = pyproj.Transformer.from_crs("+proj=longlat +R=6371229", "+proj=lcc +lat_0=46.244 +lon_0=17 +lat_1=46.244 +lat_2=46.244 +R=6371229 +units=m", always_xy=True)
            s.ji = lambda a, o: (lambda x, y: ((y + 717416.587) / 2325.0 - 150, (x + 1364243.11) / 2325.0 - 500))(*T.transform(o, a)); s.km = 2.325
        else:
            d, a0, o0 = (0.25, 42.25, 18.0) if k == "E" else (0.0625, 42.25, 18.0); s.ji = lambda a, o: ((a - a0) / d, (o - o0) / d); s.km = 27.0 if k == "E" else 6.0
        s.fj, s.fi = s.ji(la, lo); s.pj, s.pi = s.fj[PJ, PI], s.fi[PJ, PI]

    def v(s, n):
        if n not in s.c: s.c[n] = s.z[n].astype(np.float32) if n in s.z.files else None
        return s.c[n]

    def ploaie(s, h):
        """mm/h pe ora care se încheie la h ore de la rulare (ECMWF: media intervalului de 3 ore)"""
        P = s.v("precipitation"); i = int(np.ceil(h / s.pas - 1e-9))
        return None if P is None or i < 1 or i >= P.shape[2] else np.maximum(P[..., i], 0) / s.pas

    def stare(s, n, h, f=1):
        """câmpul de stare la ora h (interpolat între pașii modelului), la puncte"""
        X = s.v(n)
        if X is None: return np.full(NP, np.nan, np.float32)
        x = h / s.pas; i = int(np.floor(x)); w = x - i
        if i + (w > 0) >= X.shape[2]: return np.full(NP, np.nan, np.float32)
        F = X[..., i] * (1 - w) + (X[..., i + 1] * w if w > 0 else 0); q = 2.0 if s.k == "A" and n != "precipitation" else 1.0
        return g.bilinear(F if f == 1 else uniform_filter(F, f), s.pj / q, s.pi / q).astype(np.float32)

    def conv(s, nu, h):
        """convergența vântului (10⁻⁵ s⁻¹), netezită la ~50 km"""
        U, V = s.v(nu), s.v(nu.replace("_u_", "_v_")); i = min(int(round(h / s.pas)), (U.shape[2] - 1) if U is not None else 0)
        if U is None or V is None: return np.full(NP, np.nan, np.float32)
        q = 2.0 if s.k == "A" else 1.0; km = s.km * q
        if s.k == "A": dx = dy = km * 1000.0
        else: dg = 0.25 if s.k == "E" else 0.0625; dy = dg * 111200.0; dx = dy * np.cos(np.radians(42.25 + dg * np.arange(U.shape[0])))[:, None]
        n = max(int(round(50 / km)), 1); f = lambda a: uniform_filter(a, n) if n > 1 else a
        D = -(np.gradient(f(U[..., i]), axis=1) / dx + np.gradient(f(V[..., i]), axis=0) / dy) * 1e5
        return g.bilinear(D, s.pj / q, s.pi / q).astype(np.float32)


class Date:
    def __init__(s, d):
        s.f = {k: sorted({p[-14:]: p for p in glob.glob(f"{d}/**/{m}_*.npz", recursive=True)}.values(), key=lambda p: p[-14:]) for k, m in SCURT.items()}; s.r = {}; s.d = d; s.mem = {}
        s.creat = {p: dt.datetime.fromisoformat(str(np.load(p)["creat"]).replace("Z", "+00:00")) for q in s.f.values() for p in q}

    def ale(s, k, t, toate):
        """cele mai noi două rulări disponibile la t: „site” (00/12 UTC, întârzierea site-ului) sau toate (ora reală a apariției + 15 min)"""
        o = []
        for p in reversed(s.f[k]):
            r = dt.datetime.strptime(p[-14:-4], "%Y%m%d%H").replace(tzinfo=UTC)
            if (s.creat[p] + dt.timedelta(minutes=15) <= t) if toate else (r.hour % 12 == 0 and r + INTARZ[k] * H <= t):
                if (t - r).total_seconds() / 3600 + 9 <= 42: o.append(p)
            if len(o) == 2: break
        for p in o:
            if p not in s.r: s.r[p] = Rulare(k, p)
        for p in [q for q in s.r if s.r[q].run < t - 60 * H]: del s.r[p]
        return [s.r[p] for p in o]

    def zi(s, z, fel):
        c = (z, fel)
        if c not in s.mem:
            p = glob.glob(f"{s.d}/**/{fel}_{z:%Y%m%d}.npz", recursive=True); s.mem[c] = dict(np.load(p[0])) if p else None
            for q in [q for q in s.mem if q[0] < z - dt.timedelta(days=2)]: del s.mem[q]
        return s.mem[c]

    def acrr(s, t):
        z = s.zi_(t, "radar"); return None if z is None else z["acrr"][t.hour].astype(np.float32)

    def zi_(s, t, fel): return s.zi(t.date(), fel)

    def rate(s, t, j):
        z = s.zi_(t, "radar"); return None if z is None else np.minimum(z["rate"][t.hour // PAS_EMITERE, j].astype(np.float32), FCAP)


OJ, OI = opera_ij(la, lo); OJ -= CUT[0]; OI -= CUT[2]; QJ, QI = OJ[PJ, PI], OI[PJ, PI]
cel = lambda F, j, i: np.where((j >= 0) & (i >= 0) & (j <= F.shape[0] - 1) & (i <= F.shape[1] - 1), F[np.clip(np.round(j), 0, F.shape[0] - 1).astype(int), np.clip(np.round(i), 0, F.shape[1] - 1).astype(int)], np.nan)


def mediana3(F):
    """mediana 3×3 (6 km) din cel puțin 5 valori valide: un pixel izolat (ecou parazit) nu face „ploaie”"""
    p = np.pad(F, 1, constant_values=np.nan); s = np.stack([p[1 + a:p.shape[0] - 1 + a, 1 + b:p.shape[1] - 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1)])
    n = np.isfinite(s).sum(0)
    with np.errstate(all="ignore"):
        import warnings; warnings.simplefilter("ignore"); return np.where(n >= 5, np.nanmedian(s, 0), np.nan)


def baza(D, t, R0):
    """replica îmbinării operaționale la ≥ +3 h (ponderea modelelor 100 %): pe rulare și termen, părțile liniare în factorul mediu fclim"""
    Vis = g.INSIDE & np.isfinite(R0); o = []; fss = {}
    for k in "AIE":
        for lag, r in enumerate(D.ale(k, t, False)):
            h0 = (t - r.run).total_seconds() / 3600; P = r.ploaie(h0 + 1)
            if P is None: continue
            N0 = np.maximum(g.bilinear(P, r.fj, r.fi), 0).astype(np.float32); Vm = Vis & np.isfinite(N0); ph = g.sm_phase(N0, R0, Vm); Q = g.sm_qmap(g.sm_shift(N0, ph), R0, Vm)
            if lag == 0: fss[k] = g.sm_fss(N0, R0, Vm)
            q = {"k": k, "lag": lag, "ph": None if ph is None else round(ph["km"], 1), "arie": None if Q is None else (round(Q[2], 4), round(Q[3], 4))}; M = {}
            for L in TERM:
                P = r.ploaie(h0 + L)
                if P is None: continue
                F = np.maximum(g.bilinear(P, r.fj, r.fi), 0).astype(np.float32); Fs = g.sm_shift(F, ph)[PJ, PI]
                if Q is None: a, b = np.zeros(NP), Fs.astype(np.float64)       # K = Q = F·fclim
                else:
                    Fv = np.nan_to_num(Fs); xq, yq = Q[0], Q[1]; hi = Fv > xq[-1]; a = np.interp(Fv, xq, yq); b = np.zeros(NP)
                    if xq[-1] >= 0.1: a = np.where(hi, max(yq[-1], 0) + (Fv - xq[-1]) * min(max(yq[-1] / xq[-1], 0.2), 2.0), a)
                    else: a = np.where(hi, max(yq[-1], 0), a); b = np.where(hi, Fv - xq[-1], 0.0)
                    a = np.where(np.isfinite(Fs), a, np.nan)
                M[L] = np.stack([a, b, Fs, np.full(NP, Q is not None)]).astype(np.float32)   # K = a + b·fclim ; G = Fs·fclim
            o.append((q, M))
    return o, fss


NUME = []


def trasaturi(D, t, toate, sc, fss):
    """[termen, punct, trăsătură]; lipsa rămâne NaN"""
    X = []; R = {k: D.ale(k, t, toate) for k in "AIE"}
    for L in TALG:
        f = {}
        for k in "AIE":
            km = {"A": 2.325, "I": 6.0, "E": 27.0}[k]; n25 = max(int(round(25 / km)), 1); n50 = max(int(round(55 / km)), 1) | 1
            for lag in (0, 1):
                r = R[k][lag] if len(R[k]) > lag else None; q = f"{k}{lag}_"; h = (t - r.run).total_seconds() / 3600 + L if r else 0
                P = [r.ploaie(h + d) for d in (-1, 0, 1)] if r else []; P = [p for p in P if p is not None]
                if len(P) < 3: f.update({q + x: np.full(NP, np.nan) for x in ("p0", "p3", "fr", "mx")}); continue
                M = np.nanmean(np.stack(P), 0) if not np.isnan(P[1]).any() else (P[0] + P[1] + P[2]) / 3; S = lambda F: g.bilinear(F, r.pj, r.pi)
                f[q + "p0"] = S(prop(P[1], n25)); f[q + "p3"] = S(prop(M, n50)); f[q + "fr"] = S(np.nanmean(np.stack([prop(p, n50, 0.2) for p in P]), 0)); f[q + "mx"] = S(maximum_filter(np.nan_to_num(np.fmax(np.fmax(P[0], P[1]), P[2])), n50))
        nan = np.full(NP, np.nan)
        for k, st in (("E", ["cape", "total_column_integrated_water_vapour", "relative_humidity_2m", "relative_humidity_500hPa", "relative_humidity_700hPa", "relative_humidity_850hPa", "vertical_velocity_500hPa", "vertical_velocity_700hPa", "vertical_velocity_850hPa", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "temperature_2m"]),
                      ("I", ["cape", "convective_inhibition", "convective_cloud_top", "relative_humidity_2m", "relative_humidity_700hPa", "relative_humidity_850hPa", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"]),
                      ("A", ["cape", "relative_humidity_700hPa", "relative_humidity_850hPa", "vertical_velocity_700hPa", "vertical_velocity_850hPa", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"])):
            r = R[k][0] if R[k] else None; h = (t - r.run).total_seconds() / 3600 + L - 0.5 if r else 0
            for n in st: f[f"{k}_{n}"] = r.stare(n, h, 11 if k == "A" else 3 if k == "I" else 1) if r else nan
            f[k + "_conv850"] = r.conv("wind_u_component_850hPa", h) if r else nan
            if k != "A":
                f[k + "_conv10"] = r.conv("wind_u_component_10m", h) if r else nan; a = r.stare("temperature_850hPa", h) - r.stare("temperature_500hPa", h) if r else nan; f[k + "_dT"] = a
                s = r.v("showers") if r else None; i = int(np.ceil((h + .5) / r.pas)) if r else 0
                f[k + "_conv_sh"] = nan if s is None or i >= s.shape[2] else g.bilinear(np.maximum(s[..., i], 0) / r.pas, r.pj, r.pi)
        # originea aerului: vântul mediu 850–500 hPa (ECMWF), dus înapoi L ore
        r = R["E"][0] if R["E"] else None
        if r:
            h = (t - r.run).total_seconds() / 3600 + L / 2; u = np.mean([r.stare(f"wind_u_component_{p}hPa", h) for p in (850, 700, 500)], 0); v = np.mean([r.stare(f"wind_v_component_{p}hPa", h) for p in (850, 700, 500)], 0)
        else: u = v = np.zeros(NP) * np.nan
        dn, de = v * 3.6 * L, u * 3.6 * L; ola, olo = PLA - dn / 111.2, PLO - de / (111.2 * np.cos(np.radians(PLA))); f["vant"] = np.hypot(u, v)
        oj, oi = opera_ij(np.nan_to_num(ola, nan=0), np.nan_to_num(olo, nan=0)); oj, oi = oj - CUT[0], oi - CUT[2]
        for n, F in sc["r"].items(): f["or_" + n] = cel(F, oj, oi)
        for n, F in sc["rl"].items(): f["loc_" + n] = cel(F, QJ, QI)
        f["ecou_km"] = sc["dist"]; f["arie_radar"] = np.full(NP, sc["arie"]); f["trend"] = np.full(NP, sc["trend"])
        if sc["s"] is not None:
            S0, a0, o0, da, do = sc["s"]; jj = lambda A, O: ((a0 - A) / da - .5, (O - o0) / do - .5)
            for n, F in S0.items(): f["sat_or_" + n] = cel(F, *jj(ola, olo)); f["sat_loc_" + n] = cel(F, *jj(PLA, PLO))
        else: f.update({a + n: nan for a in ("sat_or_", "sat_loc_") for n in ("m", "f", "v", "m2")})
        for k in "AIE": f["fss_" + k] = np.full(NP, np.nan if fss.get(k) is None else fss[k]); f["varsta_" + k] = np.full(NP, (t - R[k][0].run).total_seconds() / 3600 if R[k] else np.nan)
        hl = (t.hour + L + 2) % 24; f["ora_s"] = np.full(NP, np.sin(hl / 12 * np.pi)); f["ora_c"] = np.full(NP, np.cos(hl / 12 * np.pi)); f["L"] = np.full(NP, float(L))
        if not NUME: NUME.extend(sorted(f))                 # ordine fixă, aceeași în toate fișierele
        assert sorted(f) == NUME, set(f) ^ set(NUME); X.append(np.stack([np.asarray(f[n], np.float64) for n in NUME], 1))
    return np.clip(np.stack(X), -6e4, 6e4).astype(np.float16)


def scena(D, t):
    """radarul și satelitul la emitere (nimic după t)"""
    R0 = D.rate(t, 0)
    if R0 is None or np.isfinite(R0).mean() < 0.3: return None
    A1 = D.acrr(t); A1 = np.full(R0.shape, np.nan, np.float32) if A1 is None else np.minimum(A1, FCAP); R2 = D.rate(t, 2); m = mediana3(R0)
    s = {"r": {"m": prop(np.minimum(R0, 20), 21), "f": prop(m, 41, 0.1), "am": prop(np.minimum(A1, 20), 21), "af": prop(mediana3(A1), 41, 0.2), "v": uniform_filter(np.isfinite(R0).astype(float), 21)}, "rl": {"am": prop(np.minimum(A1, 20), 11), "f": prop(m, 51, 0.1)}}
    e = np.nan_to_num(m) >= 0.1; d = distance_transform_edt(~e) * 2.0 if e.any() else np.full(e.shape, 999.0); s["dist"] = np.where(np.isfinite(cel(prop(R0, 5), QJ, QI)), cel(np.minimum(d, 999.0), QJ, QI), np.nan)
    s["arie"] = float(np.nanmean(np.where(np.isfinite(m), m >= 0.1, np.nan))); a2 = np.nan if R2 is None or not np.isfinite(R2).any() else float(np.nanmean(np.where(np.isfinite(R2), R2 >= 0.1, np.nan))); s["trend"] = float(np.nanmean(np.where(np.isfinite(R0), R0 >= 0.1, np.nan))) - a2
    z = D.zi_(t, "sat"); s["s"] = None
    if z is not None and z["a"].size:
        S = z["a"][t.hour // PAS_EMITERE, :, 0].astype(np.float32)
        if np.isfinite(S[0]).any(): s["s"] = ({"m": prop(np.minimum(S[0], 20), 21), "f": prop(S[0], 41, 0.2), "v": uniform_filter(np.isfinite(S[0]).astype(float), 21), "m2": prop(np.minimum(S[1], 20), 21)}, z["geo"][1], z["geo"][0], z["geo"][3], z["geo"][2])
    s["R0"] = R0; return s


def adevar(D, t, L):
    A = D.acrr(t + L * H)
    if A is None or np.isfinite(A).mean() < 0.3: return np.full((3, NP), np.nan, np.float32)
    A = np.minimum(A, 200.0); m = mediana3(A); mx = maximum_filter(np.nan_to_num(m), 11); a = prop(m, 21); b = prop(m * m, 21)
    return np.stack([cel(m, QJ, QI), cel(mx, QJ, QI), cel(np.sqrt(np.maximum(b - a * a, 0)) / np.maximum(a, 0.05), QJ, QI)]).astype(np.float32)


def main():
    K, N, d, ies = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]; os.makedirs(ies, exist_ok=True); D = Date(d)
    for z in [z for i, z in enumerate(zile(ZI0, ZI1)) if i * N // ((ZI1 - ZI0).days + 1) == K]:
        o = {"t": [], "Y": [], "XA": [], "XB": [], "BM": [], "BQ": []}; J = []; t0 = time.time()
        for h in range(0, 24, PAS_EMITERE):
            t = dt.datetime(z.year, z.month, z.day, h, tzinfo=UTC); s = scena(D, t)
            if s is None or any(not D.ale(k, t, False) for k in "AIE"): J.append([t.strftime("%m%d%H"), "fără radar" if s is None else "fără model"]); continue
            R0 = cel(s["R0"], OJ, OI).astype(np.float32); bz, fss = baza(D, t, R0); BM = np.full((6, len(TERM), 4, NP), np.nan, np.float32)
            for q, M in bz:
                for i, L in enumerate(TERM):
                    if L in M: BM["AIE".index(q["k"]) * 2 + q["lag"], i] = M[L]
            o["t"].append(t.strftime("%Y%m%d%H")); o["Y"].append(np.stack([adevar(D, t, L) for L in TERM])); o["BM"].append(BM); o["BQ"].append(json.dumps([q for q, _ in bz])); o["XA"].append(trasaturi(D, t, False, s, fss)); o["XB"].append(trasaturi(D, t, True, s, fss))
        if o["t"]: np.savez_compressed(f"{ies}/tr_{z:%Y%m%d}.npz", nume=np.array(NUME), pla=PLA, plo=PLO, term=np.array(TERM), **{k: np.array(v) for k, v in o.items()})
        Y = np.array(o["Y"]) if o["t"] else np.zeros((1, 6, 3, 1)); print("TR|", z, len(o["t"]), "emiteri", J, "%.0f s" % (time.time() - t0), "umed ≥0,5: %.4f" % float(np.nanmean(np.where(np.isfinite(Y[:, :, 0]), Y[:, :, 0] >= .5, np.nan))), "puncte", NP, "trăsături", len(NUME), "NaN %.3f" % (float(np.isnan(np.array(o["XA"])).mean()) if o["t"] else -1), flush=True)


if __name__ == "__main__": main()
