"""Produsele pe verticală (vârful ecourilor, VIL) din volumele originale ANM: codul din producție față de un calcul independent în
coordonatele polare ale radarului (alt cod, fără grilă de 1 km și fără cache) și față de produsul Height al ANM."""
import math, os, re, sys, time, resource, hashlib, io
import numpy as np, h5py, urllib.request as U
sys.path.insert(0, os.getcwd()); import radar_galati as R
S = lambda *a: print("CO|", *a, flush=True); B = "https://opendata.meteoromania.ro/radar/"
def ia(u): return U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii (proba)"}), timeout=120).read()
Q = re.compile(r"([A-Z]{3})_(\d{16})(dBZ|Height)\.hdf"); tot = {}
for c in R.RCODES:
    t = ia(B + c + "/").decode("latin1"); z = {}
    for a, ts, p in set(Q.findall(t)): z.setdefault(ts, set()).add(p)
    L = sorted(ts for ts in z if len(z[ts]) == 2); al = sorted(set(re.findall(c + r"_\d{16}([A-Za-z0-9]+)\.hdf", t))); S(c, "volume cu dBZ și Height", len(L), L[0] if L else None, L[-1] if L else None, "produse oferite", al); tot[c] = L
def polar(b):
    f = h5py.File(io.BytesIO(b)); w = f["where"].attrs; o = []
    for k in f:
        if not k.startswith("dataset"): continue
        g = f[k]; d = g["data1"]; a = dict(g["what"].attrs) if "what" in g else {}; a.update(dict(d["what"].attrs) if "what" in d else {}); r = d["data"][...].astype(float); v = r * float(a["gain"]) + float(a["offset"]); v[r == a["undetect"]] = -99; v[r == a["nodata"]] = np.nan
        wh = g["where"].attrs; o.append((float(wh["elangle"]), float(wh["rscale"]), float(wh["rstart"]) * 1000, v))
    return float(w["lat"]), float(w["lon"]), float(w["height"]), sorted(o, key=lambda q: q[0]), {k: str(v)[:80] for k, v in f["where"].attrs.items()}
AE = 6371000 * 4 / 3
def coloana(o, h0, az, s):
    """un punct: unghiul la centrul Pământului → distanța oblică exactă din triunghi (fără iterații), nu formula din producție"""
    th = s / AE; P = []
    for el, rs, r0, v in o:
        if el > 30: continue
        e = math.radians(el); beta = math.pi / 2 - e - th
        if beta <= 0: continue
        a0 = AE + h0 * 0; r = a0 * math.sin(th) / math.sin(beta); h = h0 + math.sqrt(a0 * a0 + r * r + 2 * a0 * r * math.sin(e)) - a0; i = int((r - r0) // rs)
        P.append((h, v[int(az // (360 / v.shape[0])) % v.shape[0], i] if 0 <= i < v.shape[1] else np.nan))
    t = [h for h, z in P if np.isfinite(z) and z >= 18]; q = [(h, 3.44e-6 * (10 ** (min(z, 56) / 10)) ** (4 / 7) if np.isfinite(z) and z > -50 else 0) for h, z in P]
    return (max(t) if t else np.nan), sum((q[i][1] + q[i + 1][1]) / 2 * max(q[i + 1][0] - q[i][0], 0) for i in range(len(q) - 1))
iso = {"grid": {"lat0": 40., "lon0": 15., "d": .5, "ny": 25, "nx": 40, "h0": [[2500.] * 40] * 25, "h15": [[4800.] * 40] * 25, "h20": [[5500.] * 40] * 25, "h25": [[6300.] * 40] * 25}}   # profil fix, doar ca funcția să ruleze: VIL și vârful nu depind de el
D, H = [], []; rng = np.random.default_rng(1); T0 = time.time(); oct_ = 0
for c in R.RCODES:
    best = None
    for ts in tot[c][:: max(1, len(tot[c]) // 6)][-6:]:                    # cel mai activ volum din câteva răspândite pe toată arhiva
        b = ia(B + "%s/%s_%sdBZ.hdf" % (c, c, ts)); oct_ += len(b); la, lo, h0, o, wh = polar(b); n = int((o[1][3] >= 30).sum())
        if best is None or n > best[0]: best = (n, ts, b, la, lo, h0, o)
    if not best: continue
    n, ts, b, la, lo, h0, o = best; az, s = R.az_range(la, lo, R.GLAT, R.GLON); pix = np.flatnonzero((s.ravel() < 225e3) & (s.ravel() > 15e3)); t = time.time()
    x = R.column_products({"code": c, "ts": ts, "pix": pix, "cls": np.full(pix.size, 3)}, iso); dt_ = time.time() - t
    e, v = x["et18"], x["vil"]; k = np.flatnonzero(np.isfinite(e)); k = rng.choice(k, min(2500, k.size), False) if k.size else k
    m = np.array([coloana(o, h0, az.ravel()[pix[i]], s.ravel()[pix[i]]) for i in k]).reshape(-1, 2); de = m[:, 0] - e[k]; dv = m[:, 1] - np.nan_to_num(v[k])
    S(c, ts, "sha256", hashlib.sha256(b).hexdigest()[:16], "elevații", [round(q[0], 1) for q in o], "porți ≥30 dBZ pe a doua elevație", n, "| puncte cu ecou ≥18", int(np.isfinite(e).sum()), "| VIL maxim %.1f, vârf maxim %.1f km" % (np.nanmax(np.append(v, 0)), np.nanmax(np.append(e, 0)) / 1000), "| timp %.1f s" % dt_)
    if k.size: S("   producție față de calcul independent, %d puncte: vârful |dif| mediană %.0f m, p99 %.0f m; la fel (<50 m) %.1f %%; VIL |dif| medie %.3f, max %.2f kg/m², r %.4f" % (k.size, np.nanmedian(abs(de)), np.nanpercentile(abs(de), 99), 100 * (abs(de) < 50).mean(), abs(dv).mean(), abs(dv).max(), np.corrcoef(m[:, 1], np.nan_to_num(v[k]))[0, 1] if np.ptp(m[:, 1]) > 0 else np.nan)); D.append(de)
    try:
        r2, s2 = R.read_volume(c, ts, "Height", ["dataset1"]); q = s2["dataset1"]; w2 = dict(r2.get("where", {})); w2.update(q["where"]); a = R.sample_image(q, dict(r2.get("where", {})), R.GLAT.ravel()[pix], R.GLON.ravel()[pix]); a = np.where(np.isfinite(a) & (a > 0), a, np.nan); a = a if np.nanmax(np.append(a, 0)) > 100 else a * 1000
        f = h5py.File(io.BytesIO(ia(B + "%s/%s_%sHeight.hdf" % (c, c, ts)))); S("   Height ANM:", {k_: str(v_)[:110] for g_ in ("what", "how") if g_ in f for k_, v_ in f[g_].attrs.items()}, {k_: str(v_)[:70] for k_, v_ in f["dataset1/what"].attrs.items()} if "dataset1/what" in f else "", {k_: str(v_)[:70] for k_, v_ in f["dataset1/data1/what"].attrs.items()} if "dataset1/data1/what" in f else "")
        for off, nm in ((0, "peste mare"), (h0, "peste antenă")):
            z = a - (e - off); g = np.isfinite(z); S("   Height ANM față de vârful de 18 dBZ (%s): n %d, mediana %.0f m, p10…p90 %.0f…%.0f" % (nm, g.sum(), *np.percentile(z[g], (50, 10, 90))) if g.sum() > 50 else "   prea puține puncte")
        S("   acoperire: ANM are vârf și noi nu", int((np.isfinite(a) & ~np.isfinite(e)).sum()), "| noi da și ANM nu", int((~np.isfinite(a) & np.isfinite(e)).sum()))
    except Exception as ex: S("   Height", repr(ex)[:200])
S("resurse: descărcat %.0f MB, %.0f s, memorie maximă %.0f MB" % (oct_ / 1e6, time.time() - T0, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3))
