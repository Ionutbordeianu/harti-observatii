"""Auditul ponderilor, doar citește. Cazuri strict comune: aceeași rulare (00 UTC), stație, oră, variabilă și același termen pentru toate
   modelele. Rulările sunt cele ALARO aflate încă pe pagină (08, 09, 10 și 23.12); GFS, UKMO, ARPEGE, ICON și ECMWF: aceleași rulări, de la Open-Meteo
   (single-runs); ALADIN numai la 23.12. Măsurători: EUMETNET din arhivă, altfel Ogimet (T, vânt, ploaie), altfel temperatura din buletin."""
import collections, json, os, time
from datetime import datetime, timedelta, timezone
import numpy as np
import evaluare as e
import p1b_ogimet as og
from schimb import apply_products

UTC = timezone.utc
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
S = json.load(open(e.STORE, encoding="utf-8")); D = e.load_json(os.path.join(e.ED, "zile.json"), {}); ACUM = datetime.now(UTC)
print("Acum", ACUM.strftime("%Y-%m-%dT%H:%MZ")); IDS, LON, LAT, NUME = e.stations(); IDS = [str(x) for x in IDS]
RUL = [datetime(2026, 12, z, tzinfo=UTC) for z in (8, 9, 10, 23)]; K = np.arange(1, 73); V = "TWP"; M7 = e.ALL_MODELS
OM = {"ICON": "icon_eu", "ECMWF": "ecmwf_ifs", **{n: m for n, m, _, _ in e.OM_MODELS}}
GR = [(1, 3), (4, 6), (7, 12), (13, 24), (25, 48), (49, 72)]; F = {}


def pagina(name, ref):
    """prognoza de pe pagina modelului; ploaia pe oră se scoate din intervalul din meta (cumulat de la început: diferența a două termene)"""
    base = e.SITE + dict(e.MODELS)[name] + "/data/" + ref.strftime("%Y%m%d%H"); m = e.js_obj(e.http(base + "/meta.js").decode()); g = m["grid"]
    i = np.round((LON - g["lon0"]) / g["dlon"]).astype(int); j = np.round((LAT - g["lat0"]) / g["dlat"]).astype(int); ok = (i >= 0) & (i < g["w"]) & (j >= 0) & (j < g["h"]); i, j = np.clip(i, 0, g["w"] - 1), np.clip(j, 0, g["h"] - 1)
    R = {v: np.full((72, len(IDS)), np.nan) for v in V}; cum, neg = {0: np.zeros(len(IDS))}, 0
    for h, (a, b) in zip(m["hours"], m["pint"]):
        if not 1 <= h <= 72:
            continue
        o = e.js_obj(e.http(base + "/h%02d.js" % h, timeout=90).decode())["f"]; pk = lambda A: np.where(ok, A[j, i], np.nan)
        t = e.field(o["t2m"], g["h"], g["w"]); t = t - 273.15 if np.nanmedian(t) > 150 else t
        R["T"][h - 1] = pk(t); R["W"][h - 1] = pk(np.hypot(e.field(o["u10"], g["h"], g["w"]), e.field(o["v10"], g["h"], g["w"])) * 3.6); p = pk(e.field(o["prectot"], g["h"], g["w"]))
        if b - a == 1 and a:
            R["P"][h - 1] = np.maximum(p, 0)
        elif a == 0:
            cum[h] = p
            if h - 1 in cum:
                d = p - cum[h - 1]; neg += int((d < -.05).sum()); R["P"][h - 1] = np.where(d < -.05, np.nan, np.maximum(d, 0))
    print("  ", name, ref.strftime("%d.%m"), "intervale", sorted({b - a for a, b in m["pint"]})[:4], "| ore cu ploaie orară", int(np.isfinite(R["P"]).any(1).sum()), "| diferențe negative", neg)
    return R


ST_OG = "15015 15020 15090 15108 15120 15150 15170 15200 15230 15260 15280 15292 15310 15335 15346 15350 15360 15410 15420 15450 15460 15470 15480".split()


def openmeteo(name, ref):
    """rulările vechi: numai stațiile Ogimet, singurele cu măsurători atunci (cereri mici)"""
    ALE = [n for n, i in enumerate(IDS) if ref.day == 23 or i[-5:] in ST_OG]
    alt = e.station_alt(); el = ",".join("nan" if name in ("ICON", "ECMWF") or not np.isfinite(alt[n]) else "%.0f" % alt[n] for n in ALE)
    u = ("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&run=%s&forecast_hours=73&hourly=temperature_2m,wind_speed_10m,precipitation&timezone=GMT&timeformat=unixtime"
         % (",".join("%.4f" % LAT[n] for n in ALE), ",".join("%.4f" % LON[n] for n in ALE), el, OM[name], ref.strftime("%Y-%m-%dT%H:%M")))
    for proba in range(4):
        try:
            J = json.loads(e.http(u, timeout=120)); break
        except Exception:
            if proba == 3:
                raise
            time.sleep(62)
    R = {v: np.full((72, len(IDS)), np.nan) for v in V}
    for n, x in zip(ALE, J):
        for q, t in enumerate(x["hourly"]["time"]):
            h = (t - int(ref.timestamp())) // 3600
            if 1 <= h <= 72:
                for v, c in zip(V, ("temperature_2m", "wind_speed_10m", "precipitation")):
                    y = x["hourly"][c][q]; R[v][h - 1, n] = np.nan if y is None else y
    p_max = {n: p for n, _, _, p in e.OM_MODELS}.get(name, 72); R["P"][p_max:] = np.nan
    return R


for ref in RUL:
    for m in M7:
        if m == "ALADIN" and ref.day != 23:
            continue
        try:
            F[ref, m] = pagina(m, ref) if m in ("ALARO", "ALADIN") else openmeteo(m, ref)
            if m not in ("ALARO", "ALADIN"):
                time.sleep(12 if ref.day == 23 else 4)
        except Exception as x:
            print("  ", m, ref.strftime("%d.%m"), "LIPSEȘTE:", type(x).__name__, str(x)[:120])
OG = {}
for a, b in ((datetime(2026, 12, 7, 22), datetime(2026, 12, 13, 1)), (datetime(2026, 12, 22, 22), ACUM.replace(tzinfo=None))):
    try:
        MM = og.descarca(e.hkey(a), e.hkey(b), timeout=180); o, fel = og.ore(MM, {h for _, h in MM}); OG.update(o); print("   Ogimet", len(o), "ore;", fel)
    except Exception as x:
        print("   Ogimet:", type(x).__name__, x)
    time.sleep(25)


def obs(ref, v):
    A, Q = np.full((72, len(IDS)), np.nan), np.full((72, len(IDS)), "", object)
    for k in range(72):
        t = ref + timedelta(hours=k + 1); h = e.hkey(t)
        if t > ACUM:
            break
        for n, i in enumerate(IDS):
            r = S.get(i) or {}; y = e.obs_value(r, t, v); s = "eum"
            if y is None:
                y, s = OG.get(h, {}).get(i, {}).get(v), "ogi"
            if y is None and v == "T" and h in r:
                y, s = r[h][2], "bul"
            if y is not None:
                A[k, n], Q[k, n] = y, s
    return A, Q


OBS = {(r, v): obs(r, v) for r in RUL for v in V}


def cazuri(modele, v, rulari=RUL):
    """(prognoze modele × cazuri, măsurători, termen, rularea, grupa de timp) numai unde TOATE modelele și măsurătoarea există"""
    P, O_, L, R, B = [], [], [], [], []
    for r in rulari:
        if any((r, m) not in F for m in modele):
            continue
        X = np.stack([F[r, m][v] for m in modele]); y = OBS[r, v][0]; ok = np.isfinite(X).all(0) & np.isfinite(y); k, n = np.nonzero(ok)
        P.append(X[:, k, n]); O_.append(y[k, n]); L.append(k + 1); R.append(np.full(len(k), r.day)); B.append(r.day * 100 + k // 6)
    return (np.concatenate(P, 1), *(np.concatenate(x) for x in (O_, L, R, B))) if P else None


def inv(ms):
    w = {m: 1 / x for m, x in ms.items() if x > 0}; s = sum(w.values()); return {m: x / s for m, x in w.items()}


def din_zile(v, zile, modele, comune):
    zile = [z for z in zile if not comune or all(any(k.startswith("modele|%s|%s|" % (m, v)) for k in D[z]) for m in modele)]; ms, n = {}, {}
    for m in modele:
        a = [a for z in zile for k, a in D[z].items() if k.startswith("modele|%s|%s|" % (m, v))]; n[m] = sum(x[0] for x in a)
        if n[m]:
            ms[m] = sum(x[2] for x in a) / n[m]
    return inv(ms), n, len(zile)


r3 = lambda w: {m: round(float(x), 3) for m, x in w.items()}
M6 = [m for m in M7 if m != "ALADIN"]
print("\n### 1. Mărimea eșantioanelor strict comune")
for nm, mm, rr in (("6 modele, toate rulările", M6, RUL), ("7 modele, 23.12", M7, RUL[3:])):
    for v in V:
        c = cazuri(mm, v, rr)
        print("-", nm, v, None if c is None else {"cazuri": len(c[1]), "pe rulare": {int(d): int((c[3] == d).sum()) for d in np.unique(c[3])}, "blocuri de 6 h": len(np.unique(c[4])), **({"cu ploaie ≥0,1": int((c[1] >= .1).sum()), "≥1 mm": int((c[1] >= 1).sum())} if v == "P" else {})})
print("\n### 2. Ponderile (1/MSE): formula de azi; numai zilele comune; cazuri strict comune")
for v in V:
    a, na, za = din_zile(v, D, M7, False); b, nb, zb = din_zile(v, D, M7, True); print("-", v, "azi", r3(a), "| comparații", na, "| zile", za); print("    zile comune", zb, r3(b), "| comparații", nb)
    for nm, mm, rr in (("strict, 6 modele, 4 rulări", M6, RUL), ("strict, 7 modele, 23.12", M7, RUL[3:])):
        c = cazuri(mm, v, rr)
        if c:
            ms = {m: float(((c[0][i] - c[1]) ** 2).mean()) for i, m in enumerate(mm)}; print("   ", nm, len(c[1]), r3(inv(ms)), "| RMSE", {m: round(x ** .5, 2) for m, x in ms.items()})
            for d in np.unique(c[3]):
                j = c[3] == d; print("       rularea %d.12:" % d, r3(inv({m: float(((c[0][i, j] - c[1][j]) ** 2).mean()) for i, m in enumerate(mm)})))

print("\n### 3. Verificare pe date nefolosite la calculul ponderilor")
rng = np.random.default_rng(1)


def combina(c, w, mm):
    q = np.array([w.get(m, 0) for m in mm]); return (q / q.sum()) @ c[0]


def test(nm, c, W, mm, v):
    y, B = c[1], c[4]; bl = np.unique(B); E = {k: (combina(c, w, mm) - y) ** 2 for k, w in W.items()}; ref = E["formula de azi"]
    print("- %s, %s: %d cazuri, %d blocuri de 6 h, o singură situație meteo" % (nm, v, len(y), len(bl)))
    for k, x in E.items():
        s = np.array([(x - ref)[B == b].sum() for b in bl]); n = np.array([(B == b).sum() for b in bl]); j = rng.integers(0, len(bl), (2000, len(bl))); d = s[j].sum(1) / n[j].sum(1); lo, hi = np.percentile(d, (2.5, 97.5)) / ref.mean() * 100
        print("    %-28s RMSE %.3f | MSE față de azi %+.1f%% (95%%: %+.1f … %+.1f)" % (k, x.mean() ** .5, (x - ref).mean() / ref.mean() * 100, lo, hi))


inainte = [z for z in D if z <= "2026-12-22"]; WA = {}
for v in V:
    cs = cazuri(M6, v, RUL[:3])
    W = {"formula de azi": din_zile(v, inainte, M7, False)[0], "zile comune": din_zile(v, inainte, M7, True)[0], "egale": {m: 1 for m in M7}}
    if cs:
        W["strict (rulările 8–10.12)"] = inv({m: float(((cs[0][i] - cs[1]) ** 2).mean()) for i, m in enumerate(M6)})
    WA[v] = W; print("  ponderi din zile ≤ 22.12", v, {k: r3(w) for k, w in W.items() if k != "egale"})
    c = cazuri(M6, v, RUL[3:])
    if c:
        test("rularea 23.12, 6 modele", c, W, M6, v)
    c = cazuri(M7, v, RUL[3:])
    if c:
        test("rularea 23.12, 7 modele", c, {k: w for k, w in W.items() if "strict" not in k}, M7, v)
print("  validare încrucișată: strict, ponderi din celelalte rulări; „azi” și „zile comune” au văzut parțial aceste zile, deci sunt avantajate")
for v in V:
    c = cazuri(M6, v)
    y, E = c[1], collections.defaultdict(lambda: np.zeros(len(c[1])))
    for d in np.unique(c[3]):
        j = c[3] == d; w = inv({m: float(((c[0][i, ~j] - y[~j]) ** 2).mean()) for i, m in enumerate(M6)})
        for k, ww in (("formula de azi", din_zile(v, D, M7, False)[0]), ("zile comune", din_zile(v, D, M7, True)[0]), ("strict", w), ("egale", {m: 1 for m in M6})):
            E[k][j] = (combina((c[0][:, j],), ww, M6) - y[j]) ** 2
    print("-", v, len(y), {k: round(float(x.mean() ** .5), 3) for k, x in E.items()})


def scor(f, y):
    s = {"n": len(y), "bias": round(float((f - y).mean()), 3), "RMSE": round(float(((f - y) ** 2).mean() ** .5), 3)}
    for p in (.1, 1.):
        a, b, c = int(((f >= p) & (y >= p)).sum()), int(((f >= p) & (y < p)).sum()), int(((f < p) & (y >= p)).sum()); q = lambda u, w: round(u / w, 2) if w else None
        s["%g mm" % p] = "ev %d POD %s FAR %s CSI %s" % (a + c, q(a, a + c), q(b, a + b), q(a, a + b + c))
    return s


print("\n### 4. Ploaia orară, 6 modele, cazuri strict comune (4 rulări)")
c = cazuri(M6, "P"); y, L = c[1], c[2]
W = {"combinat, formula de azi": din_zile("P", D, M7, False)[0], "combinat, zile comune": din_zile("P", D, M7, True)[0], "combinat, egal": {m: 1 for m in M6}}; X = {**{m: c[0][i] for i, m in enumerate(M6)}, **{k: combina(c, w, M6) for k, w in W.items()}}
for a, b in [(1, 72)] + GR:
    j = (L >= a) & (L <= b)
    if not j.any():
        print("- termenul %d–%d h: niciun caz" % (a, b)); continue
    print("- termenul %d–%d h" % (a, b))
    for k, f in X.items():
        print("    %-26s" % k, scor(f[j], y[j]))
print("- pe intensități (toate termenele): bias / RMSE")
for a, b in ((0, .1), (.1, 1), (1, 1e9)):
    j = (y >= a) & (y < b); print("    măsurat %g–%g mm, n %d:" % (a, b, j.sum()), {k: "%+.2f / %.2f" % ((f[j] - y[j]).mean(), ((f[j] - y[j]) ** 2).mean() ** .5) for k, f in X.items()})

print("\n### 5. Produsul radar + modele din evaluarea oficială (toate stațiile, toate zilele)")
T = {}
for z, x in D.items():
    for k, a in x.items():
        if k.startswith(("radar|", "drumuri|")) and "|P|" in k:
            T.setdefault(k, [np.zeros(12), []]); T[k][0] += np.array(a, float); T[k][1].append(z)
for k, (a, z) in sorted(T.items()):
    s = e.scores(list(a), "P"); print("-", k, "zile", len(z), min(z), {q: None if s[q] is None else round(float(s[q]), 2) for q in s})
'''
'''
