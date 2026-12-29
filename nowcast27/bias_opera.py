"""OPERA față de o referință independentă: totalurile zilnice oficiale ANM (qc = 0, 06–06 UTC), 01.07–30.09.2026. OPERA ACRR orar, artefactele PR #45. python bias_opera.py DOSAR
   Ziua intră la o stație numai cu toate cele 24 de ore radar valide. Radarul vede 2 × 2 km, pluviometrul un punct: o parte din diferență este de reprezentativitate, nu eroare."""
import csv, datetime as dt, glob, io, json, os, sys, urllib.request as U
import numpy as np, pyproj
S = lambda *a: print("BO|", *a, flush=True); ia = lambda u: U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=180).read(); B = "https://opendata.geo.meteoromania.ro/data/stations/"
CUT = (1230, 1770, 1230, 1860); T = pyproj.Transformer.from_crs("EPSG:4326", "+proj=laea +lat_0=55.0 +lon_0=10.0 +x_0=1950000.0 +y_0=-2100000.0 +units=m +ellps=WGS84", always_xy=True)
def cel(la, lo): x, y = T.transform(lo, la); return int(round(-y / 2000 - .5)) - CUT[0], int(round(x / 2000 - .5)) - CUT[2]
F = {glob.os.path.basename(p)[7:15]: p for p in glob.glob(sys.argv[1] + "/**/radar2_*.npz", recursive=True)}; ST = {str(f.get("id") or f["properties"].get("id")): (f["properties"].get("name"), f["properties"]["lat"], f["properties"]["lon"], f["properties"].get("elevation_m")) for f in json.loads(ia(B + "stations.geojson"))["features"]}
R = list(csv.DictReader(io.StringIO(ia(B + "by_year/2026.csv").decode("utf8", "replace")))); S("coloane:", list(R[0])); idc = next(k for k in R[0] if k in ("wsi", "id", "station_id", "station", "wigos_id", "code")); G = {}
for r in R:
    if "2026-07-01" <= r["date"][:10] <= "2026-09-30" and r["qc"].strip() == "0" and r["r"] not in ("", "-999", "-999.0"): G[r[idc], r["date"][:10]] = float(r["r"])
ids = sorted({k[0] for k in G}); S("cu urme (r_trace)", sum(bool(r["r_trace"].strip()) and r["r_trace"].strip() not in ("0","False","false") for r in R), "| valori zilnice", len(G), "stații", len(ids), "găsite în lista stațiilor", sum(i in ST for i in ids), "exemplu", ids[:3], list(ST)[:3]); ids = [i for i in ids if i in ST]; J, I = np.array([cel(ST[i][1], ST[i][2]) for i in ids]).T
H = {}
for z, p in F.items():
    with np.load(p) as d: q = d["qi_acrr"]; H[z] = (np.stack([d["acrr"][:, J + a, I + b] for a in (-1, 0, 1) for b in (-1, 0, 1)]).astype(np.float32), np.where(q[:, J, I] == 255, np.nan, q[:, J, I] / 100.))
RD = {"București": (44.51, 26.08), "Medgidia": (44.24, 28.25), "Bârnova": (47.01, 27.58), "Bobohalma": (46.36, 24.23), "Craiova": (44.31, 23.87), "Oradea": (47.09, 21.94), "Timișoara": (45.77, 21.26)}
dk = np.array([min(np.hypot((ST[i][1] - a) * 111.2, (ST[i][2] - o) * 111.2 * np.cos(np.radians(a))) for a, o in RD.values()) for i in ids]); X = []
for k in range(92):
    z = dt.date(2026, 7, 1) + dt.timedelta(days=k); a, b = H.get(z.strftime("%Y%m%d")), H.get((z + dt.timedelta(days=1)).strftime("%Y%m%d"))
    if a is None or b is None: continue
    V = np.concatenate([a[0][:, 7:], b[0][:, :7]], 1); Q = np.concatenate([a[1][7:], b[1][:7]]); c = V[4]; ok = np.isfinite(c).all(0)       # orele 07 … 06 UTC = intervalul 06–06
    for n, i in enumerate(ids):
        g = G.get((i, z.isoformat()))
        if g is None: continue
        if not ok[n]: X.append((k, n, g, np.nan, np.nan, np.nan, 0, dk[n], ST[i][3] or 0)); continue
        s = V[:, :, n].sum(1); X.append((k, n, g, c[:, n].sum(), np.nanmedian(s), c[:, n].max(), np.nanmean(Q[:, n]), dk[n], ST[i][3] or 0))
X = np.array(X, float); v = np.isfinite(X[:, 3]); S("perechi stație–zi", len(X), "cu 24 de ore radar valide", int(v.sum()), "(%.0f %%)" % (100 * v.mean())); Y = X[v]
def raport(nume, Z):
    if len(Z) < 100: S(nume, "prea puține perechi:", len(Z)); return
    g, o = Z[:, 2], Z[:, 3]; zile = Z[:, 0].astype(int); rg = np.random.default_rng(27); u = np.unique(zile); sg, so = np.bincount(zile, g, 92)[u], np.bincount(zile, o, 92)[u]; i = rg.integers(0, len(u), (2000, len(u))); ci = np.percentile(so[i].sum(1) / np.maximum(sg[i].sum(1), 1e-9), [2.5, 97.5])
    t = []
    for p in (.1, 1, 5, 10, 25): a, b = g >= p, o >= p; t.append("≥%g: ANM %d, OPERA %d (raport %.2f), ambele %d" % (p, a.sum(), b.sum(), b.sum() / max(a.sum(), 1), (a & b).sum()))
    w = (g >= 1) & (o >= 1); S("%-34s n %5d | cantitate OPERA/ANM %.2f [%.2f, %.2f] | unde ambele ≥ 1 mm: raport median %.2f | MAE %.2f mm | corelație %.2f |" % (nume, len(Z), o.sum() / g.sum(), ci[0], ci[1], np.median(o[w] / g[w]) if w.any() else np.nan, np.abs(o - g).mean(), np.corrcoef(g, o)[0, 1]), "; ".join(t))
raport("toate", Y); M = Y.copy(); M[:, 3] = Y[:, 4]; raport("toate, mediana 3 × 3 pixeli", M)
for n, a, b in (("iulie", 0, 31), ("august", 31, 62), ("septembrie", 62, 92)): raport(n, Y[(Y[:, 0] >= a) & (Y[:, 0] < b)])
for n, a, b in (("QI mediu < 0,5", 0, .5), ("QI 0,5–0,8", .5, .8), ("QI ≥ 0,8", .8, 1.01)): raport(n, Y[(Y[:, 6] >= a) & (Y[:, 6] < b)])
for a, b in ((0, 50), (50, 100), (100, 150), (150, 400)): raport("distanța la radarul ANM %d–%d km" % (a, b), Y[(Y[:, 7] >= a) & (Y[:, 7] < b)])
for a, b in ((-10, 300), (300, 800), (800, 3000)): raport("altitudine %d–%d m" % (a, b), Y[(Y[:, 8] >= a) & (Y[:, 8] < b)])
gl = np.array([np.hypot((ST[i][1] - 45.43) * 111.2, (ST[i][2] - 28.05) * 78.) for i in ids])[Y[:, 1].astype(int)]; raport("Galați, 100 km", Y[gl <= 100]); usc = Y[Y[:, 2] == 0]; S("stație–zi fără ploaie la pluviometru:", len(usc), "OPERA ≥ 0,1: %.1f %%, ≥ 1: %.1f %%, ≥ 5: %.2f %%" % tuple(100 * (usc[:, 3] >= p).mean() for p in (.1, 1, 5)))
# verificarea intervalului: aceleași totaluri față de ferestre radar de 24 h mutate în timp. Fereastra corectă trebuie să aibă corelația de rang cea mai mare
from scipy.stats import spearmanr
Zi = [(dt.date(2026, 6, 30) + dt.timedelta(days=k)).strftime("%Y%m%d") for k in range(94)]; TT = np.concatenate([H[z][0][4] if z in H else np.full((24, len(ids)), np.nan) for z in Zi])      # ora h a zilei k = cumulul care se încheie la h
for h0 in (-24, -18, -12, -6, 0, 3, 6, 9, 12, 18, 24):
    a, b = [], []
    for (i, z), g in G.items():
        k = 24 * ((dt.date.fromisoformat(z) - dt.date(2026, 6, 30)).days) + h0 + 1
        if i in ids and 0 <= k and k + 24 <= len(TT):
            s = TT[k:k + 24, ids.index(i)]
            if np.isfinite(s).all(): a.append(g); b.append(s.sum())
    a, b = np.array(a), np.array(b); S("fereastra începe la ziua D %+d h: n %d, corelație de rang %.3f, acord la ≥ 1 mm (CSI) %.3f, raport %.2f" % (h0, len(a), spearmanr(a, b)[0], ((a >= 1) & (b >= 1)).sum() / ((a >= 1) | (b >= 1)).sum(), b.sum() / a.sum()))
# completări după auditul 8186838595: lipsurile din mediana 3 × 3; ferestrele pe EXACT aceleași perechi; intervalul pe episoade, nu pe zile
W9 = np.stack([np.isfinite(np.concatenate([H[a][0][:, 7:], H[b][0][:, :7]], 1)).all(1).sum(0) for a, b in zip(Zi, Zi[1:]) if a in H and b in H and "20260701" <= a <= "20260930"]); S("mediana 3 × 3: perechi cu pixelul central valid 24 h", int((W9 >= 1).sum()), "| cu toți cei 9 pixeli valizi %.2f %%, cu cel puțin 5: %.2f %%" % tuple(100 * (W9[W9 >= 1] >= n).mean() for n in (9, 5)))
h_ = (-24, -18, -12, -6, -3, 0, 3, 6, 9, 12, 18, 24); co = []
for (i, z), g in G.items():
    if i not in ids: continue
    k = 24 * ((dt.date.fromisoformat(z) - dt.date(2026, 6, 30)).days) + 1; n = ids.index(i); L = [TT[k + a:k + a + 24, n] for a in h_ if k + a >= 0 and k + a + 24 <= len(TT)]
    if len(L) == len(h_) and all(len(s) == 24 and np.isfinite(s).all() for s in L): co.append([g] + [s.sum() for s in L])
co = np.array(co, float); S("ferestre pe aceleași perechi, n", len(co), "|", "; ".join("%+d h: rang %.3f, raport %.2f" % (a, spearmanr(co[:, 0], co[:, 1 + j])[0], co[:, 1 + j].sum() / co[:, 0].sum()) for j, a in enumerate(h_)))
import dovada
def epis(nume, Z):
    zile = sorted(set(Z[:, 0].astype(int))); um = [(Z[Z[:, 0] == k][:, 2] >= 1).mean() >= .1 for k in zile]; e = dovada.episoade([dt.date(2026, 7, 1) + dt.timedelta(days=int(k)) for k in zile], um); m = e.max() + 1; g, o = (np.array([sum(Z[Z[:, 0] == k][:, c].sum() for k, q in zip(zile, e) if q == b) for b in range(m)]) for c in (2, 3)); i = np.random.default_rng(27).integers(0, m, (2000, m)); S("intervalul pe episoade,", nume, "episoade umede", len(set(e[np.array(um)])), "uscate", len(set(e[~np.array(um)])), "| OPERA/ANM %.2f [%.2f, %.2f]" % ((o.sum() / g.sum(),) + tuple(np.percentile(o[i].sum(1) / np.maximum(g[i].sum(1), 1e-9), [2.5, 97.5]))))
epis("toate", Y); epis("QI ≥ 0,8", Y[Y[:, 6] >= .8]); epis("Galați, 100 km", Y[gl <= 100])
