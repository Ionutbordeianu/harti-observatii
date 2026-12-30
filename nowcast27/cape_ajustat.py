"""CAPE Sharpening, etapa 3, pregătire: CAPE și CIN din profilul modelului și din profilul cu umezeala ajustată la TCWV al satelitului. python cape_ajustat.py DOSAR_DECUPAJE
   DIAGNOSTIC, nu scor: nicio naștere observată nu se citește aici. Rezultatele sunt pentru CAPE și pentru CIN, separat. Întrebarea: depinde semnul efectului de ipoteza despre înălțimea la care se află umezeala? Dacă da, cazul este „nesigur” (PROTOCOL_CI, secțiunea 6).
   Ajustări, toate cu temperatura neschimbată și cu masa vaporilor egală cu TCWV cerut: forma (o singură scalare, ca în Carbajal Henken și colab., 2025), jos (numai primii 150 hPa de la sol), sus (numai deasupra lor).
   Umezeala nu trece de saturație: surplusul se împarte la nivelurile rămase; dacă nu încape sau dacă ar ieși negativă, ajustarea NU există (NaN), nu se taie.
   Parcela: amestecul primilor 50 hPa, ascensiune pseudoadiabatică, cu temperatura virtuală. Modele: ALADIN 2,3 km (CHMI) și ECMWF 0,25° (nu 9 km), 8 niveluri și solul, prin Open-Meteo; rularea de la 00 UTC, interpolată liniar între orele vecine trecerii (nu rotunjită).
   Cronologia: diagnosticul s-ar putea folosi abia după publicarea TCWV. Pentru ECMWF 0,25° rularea de la 00 este publicată la 6,5–7,6 h (măsurat, 52743532257), deci înaintea ei; pentru ALADIN CHMI ora publicării din vară NU este dovedită.
   Coloana se integrează numai până la 300 hPa; la ECMWF, partea de deasupra se ia din apa totală a modelului și se scade din ținta satelitului; la ALADIN lipsește și se spune. Verificare independentă: MetPy (test_cape_ajustat.py)."""
import collections, datetime as dt, glob, json, os, sys, time, urllib.parse as P, urllib.request as U
import numpy as np
S = lambda *a: print("CS|", *a, flush=True); G, RD, CP, LV, EPS = 9.80665, 287.05, 1005.7, 2.501e6, .62198; DP = 10.; FEL = ("forma", "jos", "sus")
es = lambda T: 6.112 * np.exp(17.67 * (T - 273.15) / (T - 29.65)); qs = lambda T, p: EPS * es(T) / np.maximum(p - (1 - EPS) * es(T), 1e-3); tv = lambda T, q: T * (1 + .608 * q)


def profil(ps, t2, td2, niv, T, RH):
    """(n puncte): interpolare în ln p, la fiecare DP hPa de la sol până la 300 hPa. ps hPa, T în K, RH în %. → p, T, q de forma (n, K); un nivel lipsă face tot profilul NaN"""
    n = len(ps); K = int((1050 - 300) / DP) + 1; p = np.maximum(ps[:, None] - np.arange(K) * DP, 300.); To = np.full((n, K), np.nan); qo = To.copy()
    for i in range(n):
        m = np.asarray(niv) < ps[i] - 5; x = np.r_[ps[i], np.asarray(niv, float)[m]]; a = np.r_[t2[i], T[i][m]]; b = np.r_[EPS * es(td2[i]) / (ps[i] - (1 - EPS) * es(td2[i])), RH[i][m] / 100 * qs(T[i][m], np.asarray(niv, float)[m])]
        if np.isfinite(np.r_[x, a, b]).all(): o = np.argsort(np.log(x)); To[i] = np.interp(np.log(p[i]), np.log(x)[o], a[o]); qo[i] = np.interp(np.log(p[i]), np.log(x)[o], b[o])
    return p, To, qo
def grosime(p): d = -np.diff(p, axis=1); return np.concatenate([d[:, :1] / 2, (d[:, 1:] + d[:, :-1]) / 2, d[:, -1:] / 2], 1)      # ponderile trapezului, hPa
def tcwv(p, q): return (q * grosime(p)).sum(1) * 100 / G


def ajusteaza(p, T, q, tinta, fel):
    """q nou, cu ∫q dp/g = tinta (kg/m²) la 1e-6; NaN dacă nu se poate"""
    w = grosime(p) * 100 / G; jos = p >= p[:, :1] - 150; zona = {"forma": np.ones(p.shape, bool), "jos": jos, "sus": ~jos}[fel]; Q = q.copy(); mx = np.maximum(qs(T, p), q); r = np.isfinite(tinta) & np.isfinite(q).all(1)
    for _ in range(60):
        lip = tinta - (Q * w).sum(1); liber = zona & ((Q < mx * (1 - 1e-9)) | (lip[:, None] < 0)); m = (Q * w * liber).sum(1); f = np.where(m > 0, 1 + lip / np.maximum(m, 1e-12), np.nan); g = np.where(np.abs(lip) < 1e-7, 1., f); r &= np.isfinite(g) & (g >= 0); Q = np.where(liber, np.minimum(Q * np.nan_to_num(g, nan=1.)[:, None], mx), Q)
    r &= np.abs(tinta - (Q * w).sum(1)) < 1e-4; return np.where(r[:, None], Q, np.nan)


def cape_cin(p, T, q):
    """(CAPE, CIN ≥ 0) în J/kg; fără nivel de convecție liberă: CAPE 0, CIN NaN (nu zero)"""
    a5 = int(50 / DP) + 1; w5 = np.ones(a5); w5[[0, -1]] = .5; w5 /= w5.sum(); th = (T * (1000 / p) ** (RD / CP))[:, :a5] @ w5; q0 = q[:, :a5] @ w5; n, K = p.shape; t = th * (p[:, 0] / 1000) ** (RD / CP); B = np.zeros((n, K)); sat = np.zeros(n, bool)
    def gm(t, pp): r = qs(t, pp) / (1 - qs(t, pp)); return (RD * t + LV * r) / (CP + LV * LV * r * EPS / (RD * t * t)) / pp
    for k in range(K):
        if k:
            d = p[:, k] - p[:, k - 1]; us = th * (p[:, k] / 1000) ** (RD / CP); um = t + d * gm(t + d / 2 * gm(t, p[:, k - 1]), p[:, k - 1] + d / 2); nou = ~sat & (qs(us, p[:, k]) <= q0); t = np.where(sat, um, us)
            for _ in range(8): t = np.where(nou, t - (t - us - LV / CP * (q0 - qs(t, p[:, k]))) / (1 + LV * LV * qs(t, p[:, k]) / (CP * 461.5 * t * t)), t)
            sat |= nou
        B[:, k] = tv(t, np.where(sat, qs(t, p[:, k]), q0)) - tv(T[:, k], q[:, k])
    dl = -np.diff(np.log(p), axis=1); E = RD * (B[:, 1:] + B[:, :-1]) / 2 * dl; ok = np.isfinite(B).all(1); C, I = np.zeros(n), np.full(n, np.nan)
    for i in np.where(ok)[0]:
        c = np.r_[0, np.cumsum(E[i])]; best = 0.; a = 0
        while a < K - 1:                                     # stratul flotant cu cea mai mare arie; CIN = minimul energiei până la baza lui
            if E[i][a] <= 0: a += 1; continue
            b = a
            while b < K - 1 and E[i][b] > 0: b += 1
            if c[b] - c[a] > best and p[i, b] < p[i, 0] - 50: best = c[b] - c[a]; C[i] = best; I[i] = max(0., -c[:a + 1].min())
            a = b
    C[~ok] = np.nan; return C, I


def model(mod, zi, ora, la, lo):
    """un punct în afara domeniului face Open-Meteo să refuze toată cererea: lista se înjumătățește până rămân numai punctele din domeniu; celelalte sunt NaN, nu zero"""
    try: return cere(mod, zi, ora, la, lo)
    except RuntimeError as e:
        if "No data is available" not in str(e): raise
        if len(la) == 1: n = np.full(1, np.nan); return n, n, n, NIV_, np.full((1, 8), np.nan), np.full((1, 8), np.nan), n, None
        k = len(la) // 2; a, b = model(mod, zi, ora, la[:k], lo[:k]), model(mod, zi, ora, la[k:], lo[k:]); return tuple(x if i == 3 or x is None or y is None else np.concatenate([x, y]) for i, (x, y) in enumerate(zip(a, b)))
NIV_ = (1000, 925, 850, 700, 600, 500, 400, 300)


def cere(mod, zi, ora, la, lo):
    NIV = (1000, 925, 850, 700, 600, 500, 400, 300); V = ["surface_pressure", "temperature_2m", "dew_point_2m", "cape"] + (["total_column_integrated_water_vapour"] if "ifs" in mod else []) + ["%s_%dhPa" % (a, n) for a in ("temperature", "relative_humidity") for n in NIV]; J = []
    for i in range(0, len(la), 50):
        u = "https://single-runs-api.open-meteo.com/v1/forecast?" + P.urlencode({"latitude": ",".join("%.3f" % x for x in la[i:i + 50]), "longitude": ",".join("%.3f" % x for x in lo[i:i + 50]), "hourly": ",".join(V), "models": mod, "run": zi + "T00:00", "forecast_days": 1, "timezone": "GMT", "elevation": ",".join(["nan"] * len(la[i:i + 50]))})
        for k in range(4):
            try: j = json.loads(U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=180).read()); break
            except Exception as e:
                if getattr(e, "code", 0) == 400 or k == 3: raise RuntimeError("%s %s" % (repr(e)[:80], e.read()[:200] if hasattr(e, "read") else ""))
                time.sleep(65 if getattr(e, "code", 0) == 429 else 8)
        J += j if isinstance(j, list) else [j]; time.sleep(2)
    h0 = int(ora); g_ = lambda x, v, h: np.nan if (x["hourly"].get(v) or [None] * 24)[h] is None else x["hourly"][v][h]
    f = lambda v: np.array([(1 - ora + h0) * g_(x, v, h0) + ((ora - h0) * g_(x, v, h0 + 1) if ora > h0 else 0.) for x in J], float)
    return f("surface_pressure"), f("temperature_2m") + 273.15, f("dew_point_2m") + 273.15, NIV, np.stack([f("temperature_%dhPa" % n) for n in NIV], 1) + 273.15, np.stack([f("relative_humidity_%dhPa" % n) for n in NIV], 1), f("cape"), f("total_column_integrated_water_vapour") if "ifs" in mod else None


MODELE = tuple(os.environ.get("CAPE_MODELE", "chmi_aladin_central_europe_2km,ecmwf_ifs025").split(",")); ZILE = set(filter(None, os.environ.get("CAPE_ZILE", "").split(",")))      # pentru completări: numai zilele care au eșuat


def main(dos):
    import tcwv_grila as g
    TOT = collections.defaultdict(list); F = sorted(glob.glob(dos + "/**/tcwv_1121_*.npz", recursive=True)); nr = 0; med = lambda x: round(float(np.nanmedian(x)), 1) if np.isfinite(x).any() else None
    for f in F:
        if ZILE and "%s-%s-%s" % (os.path.basename(f)[10:14], os.path.basename(f)[14:16], os.path.basename(f)[16:18]) not in ZILE: continue
        z = np.load(f); v, s, u, T_, Un, Tc = g.grila(z["lat"].astype(float), z["lon"].astype(float), z["tcwv"].astype(float), z["unc"].astype(float), z["steaguri"].astype(np.uint32)); m = u & (g.D <= 400)
        if m.sum() < .2 * (g.D <= 400).sum(): continue
        i, j = np.where(m); r = (i % 11 == 5) & (j % 11 == 5); i, j = i[r], j[r]; i, j = (x[np.linspace(0, len(i) - 1, min(len(i), 50)).astype(int)] for x in (i, j)); obs = dt.datetime.strptime(os.path.basename(f)[10:22], "%Y%m%d%H%M"); zi = str(obs.date()); ora = obs.hour + obs.minute / 60; la, lo, sat, sg = g.LA[i, j], g.LO[i, j], Tc[i, j], Un[i, j]; nr += 1
        for mod in MODELE:
            try: ps, t2, td, niv, T, RH, cm, wm = model(mod, zi, ora, la, lo)
            except Exception as e: S(zi, mod, "eșec:", repr(e)[:200]); continue
            p, T, q = profil(ps, t2, td, niv, T, RH); w0 = tcwv(p, q); sus3 = np.zeros(len(w0)) if wm is None else np.clip(np.nan_to_num(wm - w0), 0, 1.5); c0, i0 = cape_cin(p, T, q); D = {}; I = {}
            for fel in FEL:
                for k, e in (("−σ", -1), ("0", 0), ("+σ", 1)): D[fel, k], I[fel, k] = cape_cin(p, T, ajusteaza(p, T, q, sat - sus3 + e * sg, fel))
            ok = np.isfinite(w0); A = np.stack([D[fel, "0"] - c0 for fel in FEL]); B = np.stack([D[k] - c0 for k in D]); rel = ok & (np.nanmax(np.r_[[c0], [D[fel, "0"] for fel in FEL]], 0) >= 100) if ok.any() else ok; af = np.isfinite(A).all(0) & rel; bf = np.isfinite(B).all(0) & rel; sem = lambda X: (X > 25).any(0) & (X < -25).any(0) | (np.abs(X) <= 25).any(0) & (np.abs(X) > 100).any(0)
            S(zi, obs.strftime("%H:%M"), mod, "| puncte", len(la), "cu profil", int(ok.sum()), "| TCWV satelit − model: median %s, abatere %.1f" % (med((sat - w0)[ok]), np.nanstd((sat - w0)[ok]) if ok.any() else np.nan), "" if wm is None else "| coloana noastră − a modelului: %s" % med((w0 - wm)[ok]), "| CAPE al nostru / al modelului:", med(c0[ok]), "/", med(cm[ok]), "| CAPE median forma/jos/sus:", [med(D[x, "0"][ok]) for x in FEL], "| puncte cu CAPE ≥ 100 în vreo variantă", int(rel.sum()), "| ajustabile în toate trei", int(af.sum()), "| semn dependent de distribuție", int(sem(A[:, af]).sum()), "| dependent de distribuție sau σ", int(sem(B[:, bf]).sum()), "din", int(bf.sum()))
            # CIN: numai unde există nivel de convecție liberă; dispariția sau apariția lui se numără, nu devine zero
            CI = np.stack([I[fel, "0"] for fel in FEL]); are0, are = np.isfinite(i0), np.isfinite(CI); dC = CI - i0; ab_ = af & are0 & are.all(0); semC = lambda X: (X > 10).any(0) & (X < -10).any(0) | (np.abs(X) <= 10).any(0) & (np.abs(X) > 25).any(0); BC = np.stack([I[k] for k in I]) - i0; bb_ = bf & are0 & np.isfinite(BC).all(0)
            S("     CIN", mod[:12], "| median neajustat", med(i0[ok]), "forma/jos/sus:", [med(I[x, "0"][ok]) for x in FEL], "| puncte cu CIN în toate trei", int(ab_.sum()), "| semn dependent de distribuție", int(semC(dC[:, ab_]).sum()), "| de distribuție sau σ", int(semC(BC[:, bb_]).sum()), "din", int(bb_.sum()), "| convecția liberă apare ori dispare după distribuție", int((af & (are.any(0) != are.all(0))).sum()), "| umezeala de peste 300 hPa scăzută:", med(sus3[ok]))
            TOT[mod, "c1"].append(int(semC(dC[:, ab_]).sum())); TOT[mod, "cn"].append(int(ab_.sum())); TOT[mod, "c2"].append(int(semC(BC[:, bb_]).sum())); TOT[mod, "cm"].append(int(bb_.sum())); TOT[mod, "nl"].append(int((af & (are.any(0) != are.all(0))).sum()))
            for a, x in (("n", ok), ("rel", rel), ("af", af), ("bf", bf)): TOT[mod, a].append(int(x.sum()))
            TOT[mod, "s1"].append(int(sem(A[:, af]).sum())); TOT[mod, "s2"].append(int(sem(B[:, bf]).sum())); TOT[mod, "d"] += list((sat - w0)[ok]); TOT[mod, "sg"] += list(sg[ok]); TOT[mod, "c"].append(np.corrcoef(c0[ok], cm[ok])[0, 1] if ok.sum() > 10 and np.nanstd(cm[ok]) > 0 and c0[ok].std() > 0 else np.nan)
    S("treceri", nr)
    for mod in sorted({k[0] for k in TOT}): x = {k: sum(TOT[mod, k]) for k in ("n", "rel", "af", "bf", "s1", "s2", "cn", "cm", "c1", "c2", "nl")}; S("TOTAL", mod, x, "| nesigur după distribuție %.0f %%, după distribuție sau σ %.0f %%" % (100 * x["s1"] / max(x["af"], 1), 100 * x["s2"] / max(x["bf"], 1)), "| CIN: %.0f %%, %.0f %%; nivelul de convecție liberă apare ori dispare %.0f %%" % (100 * x["c1"] / max(x["cn"], 1), 100 * x["c2"] / max(x["cm"], 1), 100 * x["nl"] / max(x["af"], 1)), "| satelit − model: median %.1f, abatere %.1f; σ satelit median %.1f" % (np.median(TOT[mod, "d"]), np.std(TOT[mod, "d"]), np.median(TOT[mod, "sg"])), "| corelația CAPE al nostru – al modelului, mediana trecerilor %.2f" % np.nanmedian(TOT[mod, "c"]))


if __name__ == "__main__": main(sys.argv[1])
