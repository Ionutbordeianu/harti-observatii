"""Ce oferă fără cont și fără cheie EUMETView (H40B, H42B) și OPERA. Numai citire."""
import datetime as dt, io, json, re, time, urllib.request as U, urllib.parse as P
S = lambda *a: print("FZ|", *a, flush=True)
def ia(u, t=60, h=None):
    t0 = time.time()
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii (proba)", "Origin": "https://ionutbordeianu.github.io", **(h or {})}), timeout=t) as r: b = r.read(); return r.status, dict(r.headers), b, time.time() - t0
    except Exception as e: return getattr(e, "code", 0), {}, (getattr(e, "read", lambda: b"")() or str(e).encode()), time.time() - t0
G = "https://view.eumetsat.int/geoserver/"; acum = dt.datetime.now(dt.timezone.utc); S("acum", acum.isoformat()[:19])
s, h, b, _ = ia(G + "ows?service=WMS&version=1.3.0&request=GetCapabilities", 120); x = b.decode("utf8", "replace"); L = re.findall(r"<Layer[^>]*queryable=\"(\d)\"[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>([^<]*)</Title>\s*(?:<Abstract>([^<]*)</Abstract>)?", x); S("WMS", s, "straturi", len(L)); S("formate GetFeatureInfo", re.findall(r"<GetFeatureInfo>(.*?)<DCPType>", x, re.S)[:1]); S("condiții", re.findall(r"<(?:Fees|AccessConstraints)>[^<]*<", x)[:4])
for q, n, t, a in L:
    if re.search(r"rain|precip|h40|h42|h60|h61|h63|h68|h90|hsaf", n + t + a, re.I): S("strat", q, n, "|", t, "|", a[:500])
P_ = {"Galati": (45.47, 28.03), "Bucuresti": (44.43, 26.1), "Iasi": (47.16, 27.6), "Cluj": (46.77, 23.6), "Timisoara": (45.75, 21.2), "Constanta": (44.17, 28.65)}
def ore(l):
    ws, ln = l.split(":"); s, h, b, _ = ia(f"{G}{ws}/{ln}/ows?service=WMS&version=1.3.0&request=GetCapabilities"); m = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', b.decode("utf8", "replace")); return m.group(1).strip() if m else None
def gfi(l, la, lo, t, extra=""):
    d = .01; q = dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers=l, query_layers=l, styles="", srs="EPSG:4326", bbox=f"{lo-d},{la-d},{lo+d},{la+d}", width=3, height=3, x=1, y=1, info_format="application/json", time=t); return ia(G + "ows?" + P.urlencode(q))
for l in ["mtg_fd:h40b", "mtg_fd:h42b", "msg_fes:h60b", "msg_fes:h61b"] + [n for q, n, t, a in L if re.search(r"h42|h61|accum", n + t, re.I)]:
    o = ore(l); S("TIMP", l, (o or "")[-120:]);
    if not o: continue
    e = o.split(",")[-1].split("/"); T = dt.datetime.fromisoformat((e[1] if len(e) > 1 else e[0]).replace("Z", "+00:00")); S("întârziere min", l, round((dt.datetime.now(dt.timezone.utc) - T).total_seconds() / 60)); 
    for n, (la, lo) in P_.items():
        s, h, b, dtm = gfi(l, la, lo, T.strftime("%Y-%m-%dT%H:%M:%S.000Z")); S("GFI", l, n, s, h.get("Access-Control-Allow-Origin"), h.get("Content-Type"), b.decode("utf8", "replace")[:420].replace("\n", " "), "%.2fs" % dtm)
l = "mtg_fd:h40b"; T = dt.datetime.fromisoformat(ore(l).split(",")[-1].split("/")[1].replace("Z", "+00:00"))
# grilă de puncte: ce valori apar, ce înseamnă absența
from collections import Counter; C = Counter(); ex = []; pas = (5.5, 10.5)
for i in range(12):
    for j in range(14):
        la, lo = 43.8 + i * .4, 20.4 + j * .65; s, h, b, _ = gfi(l, la, lo, T.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        try: f = json.loads(b)["features"]; v = f[0]["properties"] if f else "fără obiect"; k = "gol" if not f else ("zero" if all(z == 0 for z in v.values()) else "valoare"); ex += [(round(la, 2), round(lo, 2), v)] * (k == "valoare")
        except Exception as e: k = "eroare %s %s" % (s, b[:80])
        C[k] += 1
S("168 de puncte peste România", dict(C)); S("exemple", ex[:12])
for f in ("image/geotiff", "image/geotiff8", "application/x-netcdf", "image/x-bil"):
    s, h, b, d = ia(G + "ows?" + P.urlencode(dict(service="WMS", version="1.1.1", request="GetMap", layers=l, styles="", srs="EPSG:4326", bbox="20,43.5,30,48.5", width=500, height=250, format=f, time=T.strftime("%Y-%m-%dT%H:%M:%SZ")))); S("GetMap", f, s, h.get("Content-Type"), len(b), b[:160] if s != 200 or b[:1] == b"<" else "")
    if "geotiff" in f and b[:2] in (b"II", b"MM"):
        import tifffile, numpy as np
        a = tifffile.imread(io.BytesIO(b)); S("  tiff", a.dtype, a.shape, np.unique(a.reshape(-1, a.shape[-1]) if a.ndim == 3 else a.ravel(), axis=0)[:6].tolist())
for v in ("2.0.1", "1.0.0"):
    s, h, b, d = ia(G + f"mtg_fd/wcs?service=WCS&version={v}&request=GetCapabilities", 90); S("WCS", v, s, h.get("Content-Type"), len(b), b[:300].replace(b"\n", b" "), "h40b" in b.decode("utf8", "replace"))
s, h, b, d = ia("https://api.eumetsat.int/data/browse/1.0.0/collections?format=json"); 
try: S("Data Store", s, [(k.get("title"), k.get("href", "")[-40:]) for k in json.loads(b)["links"] if re.search("precip|SAF.*rain|H40|H42", k.get("title", ""), re.I)])
except Exception as e: S("Data Store", s, b[:200])
R = "https://s3.r1.cloud.eumetsat.int/openradar-24h/"
def lista(p, delim="/", r=R):
    s, h, b, _ = ia(r + "?" + P.urlencode({"list-type": 2, "prefix": p, "delimiter": delim, "max-keys": 1000})); x = b.decode("utf8", "replace"); return s, re.findall(r"<Prefix>([^<]+)</Prefix>", x), re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>.*?<Size>(\d+)", x), x[:200]
D = (acum - dt.timedelta(hours=1)).strftime("%Y/%m/%d/"); s, p, k, x = lista(D); S("OPERA", s, p, x if s != 200 else "")
for q in p[:12]:
    if q == D: continue
    s, p2, k, x = lista(q); S(" ", q, p2[:12], [(a.split("/")[-1], c, z) for a, c, z in k[-3:]], len(k))
    for r in p2:
        if r == q: continue
        s, p3, k3, x = lista(r); S("   ", r, p3[:6], [(a.split("/")[-1], c, z) for a, c, z in k3[-3:]], len(k3))
