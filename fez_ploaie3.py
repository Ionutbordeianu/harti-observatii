"""Fezabilitatea cumulelor: H40B numeric prin WCS (72 h), OPERA ACRR, radarul ANM publicat și pluviometrele. Numai citire; nu scrie nimic."""
import datetime as dt, gzip, io, json, re, struct, time, urllib.request as U, urllib.parse as P
from concurrent.futures import ThreadPoolExecutor
import numpy as np, tifffile, h5py
S = lambda *a: print("FZ|", *a, flush=True); UTC = dt.timezone.utc
def ia(u, t=60):
    t0 = time.time()
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii (proba)", "Origin": "https://ionutbordeianu.github.io", "Accept-Encoding": "identity"}), timeout=t) as r: b = r.read(); return r.status, {k.lower(): v for k, v in r.headers.items()}, b, time.time() - t0
    except Exception as e: return getattr(e, "code", 0), {}, (getattr(e, "read", lambda: b"")() or str(e).encode()), time.time() - t0
W = "https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE"; BB = (43.4, 48.6, 20.0, 30.0)
def cov(t, bb=BB): return ia(W + "".join("&subset=" + P.quote(q, safe="(),") for q in (f"Lat({bb[0]},{bb[1]})", f"Long({bb[2]},{bb[3]})", 'time("%s")' % t.strftime("%Y-%m-%dT%H:%M:%S.000Z"))))
def gri(b):
    with tifffile.TiffFile(io.BytesIO(b)) as tf: p = tf.pages[0]; a = tf.asarray(); g = {t.name: t.value for t in p.tags.values()}
    a = np.moveaxis(a, -1, 0) if a.ndim == 3 and a.shape[-1] < 8 else a; return a, g
x = ia("https://view.eumetsat.int/geoserver/mtg_fd/h40b/ows?service=WMS&version=1.3.0&request=GetCapabilities")[2].decode(); end = dt.datetime.fromisoformat(re.search(r'<Dimension name="time"[^>]*>([^<]*)<', x).group(1).strip().split("/")[1].replace("Z", "+00:00")); g = {}; S("ultimul H40B", end, "acum", dt.datetime.now(UTC).isoformat()[:19])
s, h, b, d = cov(end); S("GetCoverage", s, len(b), "%.1f s" % d, {k: v for k, v in h.items() if k in ("content-type", "warning", "access-control-allow-origin", "x-rate-limit-limit", "content-disposition")}, b[:250] if s != 200 else "")
if s == 200:
    a, g = gri(b); S("grilă", a.shape, a.dtype, {k: v for k, v in g.items() if k.startswith(("Model", "Geo", "GDAL"))})
    for k in range(a.shape[0]): u, c = np.unique(a[k], return_counts=True); S("banda", k, len(u), dict(zip(u[:20].tolist(), c[:20].tolist())), "max", u[-1])
for q, t in (("viitor", end + dt.timedelta(hours=3)), ("înainte de arhivă", dt.datetime(2026, 7, 1, tzinfo=UTC)), ("între pași", end - dt.timedelta(minutes=4))):
    s2, h2, b2, _ = cov(t); S("cerere", q, s2, len(b2), "avertisment:", h2.get("warning"), "identic cu ultimul:", b2 == b, re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", b2[:900].decode("latin1")))[:260] if b2[:1] == b"<" else "TIFF")
st = json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(ia("https://ionutbordeianu.github.io/harti-observatii/data/stations.js")[2].decode())); HH = sorted(st["h"]); LO = np.array([q[2] for q in st["st"]], float); LA = np.array([q[3] for q in st["st"]], float); G = np.array([[np.nan if v is None else v for v in st["h"][k]["pr"]] for k in HH], float); zi = lambda k: dt.datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=UTC); S("stații", len(LO), "ore", len(HH), HH[0], HH[-1], "consecutive", all(zi(b_) - zi(a_) == dt.timedelta(hours=1) for a_, b_ in zip(HH, HH[1:])))
F = zi(HH[-1]);
if F > end - dt.timedelta(minutes=0): F = end.replace(minute=0)
T = [F - dt.timedelta(minutes=10 * i) for i in range(1, 433)]
def sco(o, f):
    k = np.isfinite(o) & np.isfinite(f); o, f = o[k], f[k]; r = {"n": int(k.sum()), "obs_medie": round(float(o.mean()), 2), "produs_mediu": round(float(f.mean()), 2), "MAE": round(float(abs(o - f).mean()), 2), "r": round(float(np.corrcoef(o, f)[0, 1]), 2) if o.std() > 0 and f.std() > 0 else None}
    for p in (.5, 1, 5, 10):
        a_, b_ = o >= p, f >= p; H, M, X = int((a_ & b_).sum()), int((a_ & ~b_).sum()), int((~a_ & b_).sum()); r["≥%g" % p] = "H%d M%d F%d CSI %s" % (H, M, X, round(H / (H + M + X), 2) if H + M + X else "—")
    return r
for n in (1, 3, 6, 12, 24, 48, 72):
    i1 = HH.index(F.strftime("%Y-%m-%dT%H")); w = G[max(0, i1 - n + 1):i1 + 1]; S("PLUVIOMETRE", n, "h | toate orele:", int(np.isfinite(w).all(0).sum()), "| ≥ 90 % din ore:", int((np.isfinite(w).mean(0) >= .9).sum()), "din", len(LO), "| ore în fereastră", len(w), "/", n)
# OPERA ACRR
R0 = "https://s3.r1.cloud.eumetsat.int/openradar-24h/"
def proj(la, lo):
    e = np.sqrt(0.0066943799901413165); qf = lambda p: (1 - e * e) * (np.sin(p) / (1 - e * e * np.sin(p) ** 2) + np.arctanh(e * np.sin(p)) / e); p0 = np.radians(55.); qp = qf(np.pi / 2); s0 = qf(p0) / qp; c0 = np.sqrt(1 - s0 * s0); rq = 6378137. * np.sqrt(qp / 2); d = 6378137. * np.cos(p0) / (np.sqrt(1 - e * e * np.sin(p0) ** 2) * rq * c0); s = qf(np.radians(la)) / qp; c = np.sqrt(1 - s * s); dl = np.radians(lo - 10.); b = rq * np.sqrt(2 / (1 + s0 * s + c0 * c * np.cos(dl))); return 1950000 + b * d * c * np.sin(dl), -2100000 + b / d * (c0 * s - s0 * c * np.cos(dl))
X, Y = proj(LA, LO); oi, oj = (-Y / 2000).astype(int), (X / 2000).astype(int); op = {}
for k in range(24):
    t = F - dt.timedelta(hours=k); s, h, b, d = ia(R0 + t.strftime("%Y/%m/%d/OPERA/COMP/OPERA@%Y%m%dT%H%M@0@ACRR.h5"))
    if s != 200: S("ACRR lipsă", t, s); continue
    with h5py.File(io.BytesIO(b)) as z:
        a = z["dataset1/data1/what"].attrs if "what" in z["dataset1/data1"] else z["dataset1/what"].attrs; w = z["dataset1/what"].attrs
        if k == 0:
            S("ACRR what", dict(z["what"].attrs), "| set", dict(w), "| date", dict(a)); S("ACRR where", {q_: z["where"].attrs[q_] for q_ in z["where"].attrs if q_ in ("xscale", "yscale", "xsize", "ysize", "projdef")}, "how", {q_: str(v_)[:200] for q_, v_ in z["how"].attrs.items()} if "how" in z else "", {q_: str(v_)[:200] for q_, v_ in z["dataset1/how"].attrs.items()} if "how" in z["dataset1"] else "")
        r = z["dataset1/data1/data"][...].astype("f8"); v = r * float(a["gain"]) + float(a["offset"]); v[r == float(a["undetect"])] = 0; v[r == float(a["nodata"])] = np.nan; op[t] = v
yy, xx = np.mgrid[43.7:48.2:.05, 20.3:29.7:.05]; XX, YY = proj(yy.ravel(), xx.ravel())
if op:
    v = op[max(op)]; S("ACRR ore", len(op), "acoperire în dreptunghiul României %", round(100 * np.isfinite(v[(-YY / 2000).astype(int), (XX / 2000).astype(int)]).mean(), 1), "la stații", int(np.isfinite(v[oi, oj]).sum()), "/", len(LO))
    for n in (1, 3, 6, 12, 24):
        ts = [F - dt.timedelta(hours=k) for k in range(n)]; i = HH.index(F.strftime("%Y-%m-%dT%H")); w = G[i - n + 1:i + 1]; o = np.where(np.isfinite(w).all(0), w.sum(0), np.nan)
        if all(t in op for t in ts): S("OPERA", n, "h", sco(o, np.sum([op[t][oi, oj] for t in ts], 0)))
        else: S("OPERA", n, "h incomplet", sum(t in op for t in ts))

def una(t):
    for k in range(3):
        s, h, b, d = cov(t)
        if s == 200 and b[:2] in (b"II", b"MM"): return t, gri(b)[0].astype("f4"), h.get("warning"), d
        time.sleep(1)
    return t, None, re.sub("<[^>]+>", " ", b[:500].decode("latin1"))[:120], d
for nume, bb in (("România", BB), ("România", BB), ("1° × 1°", (45, 46, 27, 28)), ("România", BB), ("0,2°", (45.4, 45.6, 27.9, 28.1))): t_ = T[7]; s, h, b, d = cov(t_, bb); T = T[1:]; S("VITEZA WCS", nume, t_, s, len(b), "%.1f s" % d)
T = [F - dt.timedelta(minutes=10 * i) for i in range(1, 433)] + [dt.datetime(2026, 12, 24, 23, 50, tzinfo=UTC) - dt.timedelta(minutes=10 * i) for i in range(54)]; T = sorted(set(T), reverse=True); t0 = time.time(); R = {}
with ThreadPoolExecutor(6) as ex:
    def una_(t): return una(t) if time.time() - t0 < 780 else (t, None, 'nemaicerut', 0)
    for t, a, w, d in ex.map(una_, T): R[t] = (a, w, d); print("FZ|D", str(t)[5:16], "%.1f" % d, a is not None, flush=True) if len(R) % 12 == 0 else None
T = [t for t in T if R[t][1] != 'nemaicerut']
lips = sorted(t for t in T if R[t][0] is None); S("H40B 72 h până la", F, "termene", len(T), "primite", len(T) - len(lips), "lipsă", [str(t)[5:16] for t in lips][:30], "avertismente", sum(R[t][1] is not None for t in T if R[t][0] is not None), "%.0f s în total" % (time.time() - t0))
bune = {t: R[t][0] for t in T if R[t][0] is not None}; ident = sum(np.array_equal(bune[t], bune[t - dt.timedelta(minutes=10)]) for t in bune if t - dt.timedelta(minutes=10) in bune); S("termene identice cu cel dinainte", ident)
mz = lambda a: np.where(a[0] < -90, np.nan, a[0]); S("pixeli lipsă (−99), pe termen: max", max(int((a[0] < -90).sum()) for a in bune.values()), "calitate mediană", [float(np.median(a[1])) for a in list(bune.values())[:6]], "calitate sub 50 (%)", round(100 * np.mean([np.mean(a[1] < 50) for a in bune.values()])))
sh = next(iter(bune.values())).shape; M_ = g["ModelTransformationTag"]; sx, sy, x0, y0 = M_[0], -M_[5], M_[3], M_[7]
ci = np.clip(((LO - x0) / sx).astype(int), 0, sh[2] - 1); cj = np.clip(((y0 - LA) / sy).astype(int), 0, sh[1] - 1)
def sat(he, n):
    ts = [he - dt.timedelta(minutes=10 * i) for i in range(1, 6 * n + 1)]; A = [mz(bune[t]) for t in ts if t in bune]; return (np.sum(A, 0) / 6 if len(A) == len(ts) else None), len(A), len(ts)
T_ = len(T) // 6
for n in [n for n in (1, 3, 6, 12, 24, 48, 72) if n <= T_]:
    i1 = HH.index(F.strftime("%Y-%m-%dT%H")); w = G[max(0, i1 - n + 1):i1 + 1]; c = np.isfinite(w).all(0) if len(w) == n else np.zeros(len(LO), bool); o = np.where(c, w.sum(0), np.nan); A, na, nt = sat(F, n); S("CUMUL", n, "h | stații cu toate orele:", int(c.sum()), "din", len(LO), "| cu ≥ 90 % din ore:", int((np.isfinite(w).mean(0) >= .9).sum()), "| H40B", na, "/", nt, sco(o, A[cj, ci]) if A is not None and c.any() else "")
# ziua cu cea mai multă ploaie din fereastră
S("avertismente / motive lipsă", {str(t)[5:16]: R[t][1] for t in lips[:6]}); S("valori care nu sunt multiplu de 0,1:", sum(int((abs(a[0] * 10 - np.round(a[0] * 10)) > .01).sum()) for a in bune.values()), "max pe România", max(float(a[0].max()) for a in bune.values())); S("mărimea unui răspuns comprimat (B)", len(cov(T[5])[2]))
su = [np.nansum(G[i - 23:i + 1]) for i in range(23, len(HH))]; i = 23 + int(np.argmax(su)); w = G[i - 23:i + 1]; o = np.where(np.isfinite(w).all(0), w.sum(0), np.nan); A, na, nt = sat(zi(HH[i]), 24); S("24 h cele mai ploioase, până la", HH[i], na, nt, sco(o, A[cj, ci]) if A is not None else "")

from numpy.lib.stride_tricks import sliding_window_view as SW
ore_c = [h for h in HH if all(zi(h) - dt.timedelta(minutes=10 * i) in bune for i in range(1, 7))]; HS = {h: np.nan_to_num(np.sum([mz(bune[zi(h) - dt.timedelta(minutes=10 * i)]) for i in range(1, 7)], 0) / 6) for h in ore_c}
def vec(a, r): p = np.pad(a, r); return SW(p, (2 * r + 1, 2 * r + 1)).max((2, 3)) if r else a
def st3(a_, b_): H = int((a_ & b_).sum()); return "POD %.2f FAR %.2f CSI %.2f" % (H / max(1, a_.sum()), int((~a_ & b_).sum()) / max(1, b_.sum()), H / max(1, (a_ | b_).sum()))
VV = {r: {h: vec(v, r)[cj, ci] for h, v in HS.items()} for r in (0, 6, 16)}
for r in VV:
    for lag in (-3, -2, -1, 0, 1, 2, 3):
        P2 = [(h, (zi(h) + dt.timedelta(hours=lag)).strftime("%Y-%m-%dT%H")) for h in ore_c]; P2 = [(x_, y_) for x_, y_ in P2 if y_ in HS]; O = np.concatenate([G[HH.index(x_)] for x_, _ in P2]); V = np.concatenate([VV[r][y_] for _, y_ in P2]); k_ = np.isfinite(O); O, V = O[k_], V[k_]; S("DECALAJ", lag, "h, vecinătate", r, "pixeli | ≥ 0,2 mm:", st3(O >= .2, V >= .2), "| r", round(float(np.corrcoef(O, V)[0, 1]), 3), "n", len(O))
# așezarea: grila WCS față de GetFeatureInfo la același termen
t = max(bune, key=lambda q: float((bune[q][0] > 0).mean())); a = bune[t]; jj, ii = np.nonzero(a[0] > .5); e_ = 0; n_ = 0
for z in range(0, len(jj), max(1, len(jj) // 12)):
    la, lo = y0 - (jj[z] + .5) * sy, x0 + (ii[z] + .5) * sx; q = json.loads(ia("https://view.eumetsat.int/geoserver/ows?" + P.urlencode(dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers="mtg_fd:h40b", query_layers="mtg_fd:h40b", styles="", srs="EPSG:4326", bbox=f"{lo-.003},{la-.003},{lo+.003},{la+.003}", width=3, height=3, x=1, y=1, info_format="application/json", time=t.strftime("%Y-%m-%dT%H:%M:%S.000Z"))))[2])["features"][0]["properties"]; n_ += 1; e_ += abs(q["Instantaneous_rain_rate"] - a[0][jj[z], ii[z]]) > .051 or abs(q["Quality_index"] - a[1][jj[z], ii[z]]) > .5
S("WCS față de GetFeatureInfo", str(t), "puncte", n_, "diferite", int(e_))
# H40B față de OPERA pe toată România, orar, ultimele 24 h
la_, lo_ = np.mgrid[43.7:48.2:.04, 20.4:29.6:.05]; X_, Y_ = proj(la_.ravel(), lo_.ravel()); oj_, oi_ = (X_ / 2000).astype(int), (-Y_ / 2000).astype(int); cj_, ci_ = ((y0 - la_.ravel()) / sy).astype(int), ((lo_.ravel() - x0) / sx).astype(int)
for r in (0, 6, 16):
    a_, b_ = [], []
    for t in op:
        h = t.strftime("%Y-%m-%dT%H")
        if h in HS: a_.append(op[t][oi_, oj_]); b_.append(vec(HS[h], r)[cj_, ci_])
    a_, b_ = np.concatenate(a_), np.concatenate(b_); k_ = np.isfinite(a_); S("H40B față de OPERA ACRR, ore", len(op), "vecinătate", r, "≥ 0,2 mm:", st3(a_[k_] >= .2, b_[k_] >= .2), "≥ 1 mm:", st3(a_[k_] >= 1, b_[k_] >= 1), "medii", round(float(a_[k_].mean()), 3), round(float(np.concatenate([HS[t.strftime("%Y-%m-%dT%H")][cj_, ci_] for t in op if t.strftime("%Y-%m-%dT%H") in HS]).mean()), 3))
