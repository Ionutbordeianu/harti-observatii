"""WCS EUMETView pentru H40B: structura, valorile brute, golurile, permisiunile de browser; compozitele OPERA. Numai citire."""
import datetime as dt, io, re, time, urllib.request as U, urllib.parse as P
import numpy as np, tifffile
S = lambda *a: print("FZ|", *a, flush=True)
def ia(u, t=60):
    t0 = time.time()
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii (proba)", "Origin": "https://ionutbordeianu.github.io"}), timeout=t) as r: b = r.read(); return r.status, {k.lower(): v for k, v in r.headers.items()}, b, time.time() - t0
    except Exception as e: return getattr(e, "code", 0), {}, (getattr(e, "read", lambda: b"")() or str(e).encode()), time.time() - t0
W = "https://view.eumetsat.int/geoserver/mtg_fd/ows?"; Z = "%Y-%m-%dT%H:%M:%S.000Z"
s, h, b, d = ia(W + "service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=mtg_fd__h40b", 120); x = b.decode("utf8", "replace"); S("Describe", s, len(x)); S(re.sub(r"\s+", " ", x)[:3800]); S("câmpuri", re.sub(r"\s+", " ", " ".join(re.findall(r"<swe:field.*?</swe:field>", x, re.S)))[:1800]); S("nativ", re.findall(r"nativeFormat>([^<]*)<", x))
T = re.findall(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.000)?Z", x); S("ore în Describe", len(T), T[:2], T[-2:])
s, h, b, d = ia("https://view.eumetsat.int/geoserver/mtg_fd/h40b/ows?service=WMS&version=1.3.0&request=GetCapabilities"); m = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', b.decode()); end = dt.datetime.fromisoformat(m.group(1).strip().split(",")[-1].split("/")[1].replace("Z", "+00:00")); S("ultima", end, "acum", dt.datetime.now(dt.timezone.utc))
def cov(t, f="image/tiff", extra="", bb=(43.4, 48.6, 20.0, 30.0), nm=("Lat", "Long")):
    return ia(W + "service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=" + P.quote(f) + f"&subset={nm[0]}({bb[0]},{bb[1]})&subset={nm[1]}({bb[2]},{bb[3]})" + '&subset=time("' + t.strftime(Z) + '")' + extra)
for nm in (("Lat", "Long"), ("E", "N"), ("X", "Y")):
    for f in ("image/tiff", "application/x-netcdf"):
        s, h, b, d = cov(end, f, nm=nm); S("GetCoverage", nm, f, s, h.get("content-type"), len(b), "%.1f s" % d, "CORS", h.get("access-control-allow-origin"), re.sub(r"\s+", " ", b[:400].decode("latin1")) if b[:1] == b"<" else b[:4])
        if b[:2] in (b"II", b"MM"):
            with tifffile.TiffFile(io.BytesIO(b)) as tf:
                p = tf.pages[0]; S(" ", p.shape, p.dtype, {t.name: str(t.value)[:200] for t in p.tags.values() if t.name not in ("StripOffsets", "StripByteCounts", "TileOffsets", "TileByteCounts")}); a = tf.asarray(); a = np.moveaxis(a, -1, 0) if a.ndim == 3 and a.shape[-1] < 8 else a
                for k, q in enumerate(a if a.ndim == 3 else [a]): u, c = np.unique(q, return_counts=True); S("  banda", k, q.shape, dict(zip(u[:14].tolist(), c[:14].tolist())), "max", u[-1])
# termene la care a plouat (24.12) și termenul 5.12
for t in (dt.datetime(2026, 12, 24, 12, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 6, 12, tzinfo=dt.timezone.utc)):
    s, h, b, d = cov(t); 
    if b[:2] in (b"II", b"MM"):
        a = tifffile.imread(io.BytesIO(b)); a = np.moveaxis(a, -1, 0) if a.ndim == 3 and a.shape[-1] < 8 else a
        for k, q in enumerate(a if a.ndim == 3 else [a]): u, c = np.unique(q, return_counts=True); S(t, "banda", k, dict(zip(u[:12].tolist(), c[:12].tolist())), "max", u[-1], "valori", len(u))
    else: S(t, s, b[:300])
s, h, b, d = ia("https://view.eumetsat.int/geoserver/ows?" + P.urlencode(dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers="mtg_fd:h40b", query_layers="mtg_fd:h40b", styles="", srs="EPSG:4326", bbox="28.02,45.46,28.04,45.48", width=3, height=3, x=1, y=1, info_format="application/json", time=end.strftime(Z)))); S("GetFeatureInfo antete", h)
for q, t in (("viitor", end + dt.timedelta(hours=3)), ("prea vechi", dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc)), ("între pași", end - dt.timedelta(minutes=4))):
    s, h, b, d = cov(t); S("cerere", q, t, s, len(b), re.sub(r"\s+", " ", b[:300].decode("latin1")) if b[:1] == b"<" else "a răspuns cu date")
R = "https://s3.r1.cloud.eumetsat.int/openradar-24h/"
def lista(p, delim="/"):
    s, h, b, _ = ia(R + "?" + P.urlencode({"list-type": 2, "prefix": p, "delimiter": delim, "max-keys": 1000})); x = b.decode("utf8", "replace"); return re.findall(r"<Prefix>([^<]+)</Prefix>", x)[1:], re.findall(r"<Key>([^<]+)</Key>.*?<LastModified>([^<]+)</LastModified>.*?<Size>(\d+)", x)
from collections import defaultdict
for D in (end.strftime("%Y/%m/%d/"), (end - dt.timedelta(days=1)).strftime("%Y/%m/%d/")):
    for q in lista(D + "OPERA/")[0]:
        k = lista(q)[1]; g = defaultdict(list)
        for a, c, z in k: g[a.split("@")[-1]].append((a.split("@")[1], c, int(z)))
        for n, v in g.items(): S("OPERA", q, n, len(v), v[-1], "întârziere min", sorted(round((dt.datetime.fromisoformat(c.replace("Z", "+00:00")) - dt.datetime.strptime(a[:13], "%Y%m%dT%H%M").replace(tzinfo=dt.timezone.utc)).total_seconds() / 60) for a, c, z in v)[len(v) // 2])
for D in ((end.strftime("%Y/%m/%d/") + "RO/"),):
    for q in lista(D)[0]: S("RO", q, lista(q)[0])
