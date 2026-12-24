"""Verificare pentru pagina Satelit (nu publică nimic): ce straturi are EUMETView, dacă imaginile pot fi prelucrate în
browser (CORS) și ce temperatură corespunde fiecărui ton de gri din infraroșul de 10,5 µm — comparat cu datele brute
Meteosat-12 (Data Store, EO:EUM:DAT:0665), pe cele mai reci furtuni găsite în arhiva serviciului și pe imaginea de acum."""
import base64, io, os, re, shutil, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import numpy as np, h5py, eumdac
from PIL import Image
B = "https://view.eumetsat.int/geoserver/"
ZONA = (19.6, 43.3, 30.4, 48.4)
def get(u, h=None):
    with urllib.request.urlopen(urllib.request.Request(u, headers=h or {}), timeout=90) as r:
        return r.read(), r.headers
def wms(layer, t, w, h, style="", bbox=ZONA, head=None):
    return get(B + "ows?service=WMS&version=1.3.0&request=GetMap&layers=%s&styles=%s&crs=CRS:84&bbox=%s&width=%d&height=%d"
               "&format=image/png&transparent=true&time=%s" % (layer, style, ",".join(map(str, bbox)), w, h, t.strftime("%Y-%m-%dT%H:%M:00Z")), head)
def ga(b):
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(int)
# --- 1. straturi, stiluri, timp
cap = get(B + "mtg_fd/ows?service=WMS&version=1.3.0&request=GetCapabilities")[0].decode("utf8", "replace")
for blk in re.findall(r"<Layer[^>]*queryable[^>]*>(.*?)</Layer>", cap, re.S):
    n = re.search(r"<Name>(.*?)</Name>", blk); d = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', blk)
    st = re.findall(r"<Style>\s*<Name>(.*?)</Name>", blk)
    print("STRAT", n and n.group(1), "| stiluri", st, "| timp", d and d.group(1).strip()[-70:])
for q in ("mtg_fd/ows?service=WMS&version=1.1.1&request=GetStyles&layers=ir105_hrfi", "mtg_fd/ows?service=WMS&version=1.1.1&request=GetStyles&layers=vis06_hrfi"):
    try:
        s = get(B + q)[0].decode("utf8", "replace"); print("SLD", len(s), re.sub(r"\s+", " ", s)[:3500])
    except Exception as e: print("SLD refuzat", e)
now = datetime.now(timezone.utc); now = now.replace(minute=now.minute // 10 * 10, second=0, microsecond=0) - timedelta(minutes=60)
b, h = wms("mtg_fd:ir105_hrfi", now, 256, 256, head={"Origin": "https://ionutbordeianu.github.io"})
print("CORS GetMap:", h.get("Access-Control-Allow-Origin"), "| cache:", h.get("Cache-Control"), "| tip", h.get("Content-Type"))
b = get(B + "ows?service=WMS&version=1.3.0&request=GetLegendGraphic&format=image/png&layer=mtg_fd:ir105_hrfi")[0]
print("LEGENDA", base64.b64encode(b).decode() if len(b) < 9000 else len(b))
# --- 2. cele mai reci furtuni din verile 2025 și 2026
days = [datetime(y, 5, 10, hh, tzinfo=timezone.utc) + timedelta(days=k) for y in (2025, 2026) for k in range(0, 112) for hh in (13, 16)]
def cold(t):
    try:
        a = ga(wms("mtg_fd:ir105_hrfi", t, 216, 102)[0]); v = a[..., 0][a[..., 3] == 255]
        return (float(np.percentile(v, 98)), int(v.max()), int(np.ptp(a[..., :3], axis=2).max()), t) if v.size > 5000 else None
    except Exception: return None
with ThreadPoolExecutor(6) as ex: R = [r for r in ex.map(cold, days) if r]
R.sort(key=lambda r: r[:2], reverse=True); print("imagini de vară citite:", len(R), "din", len(days))
for r in R[:12]: print("RECE", r[3].strftime("%Y-%m-%d %H:%M"), "gri p98 %.0f max %d; abatere de la gri %d" % r[:3])
# --- 3. gri ↔ temperatura din datele brute
S = lambda v: float(np.asarray(v).ravel()[0])
from eumdac.token import v1_urls, OAuth2Token
from eumdac.auth import Creds
toks = []
if os.environ.get("EUMETSAT_KEY"): toks.append(lambda: eumdac.AccessToken((os.environ["EUMETSAT_KEY"], os.environ["EUMETSAT_SECRET"]), urls=v1_urls()))
if os.environ.get("EUMDAC_USER"): toks.append(lambda: OAuth2Token().set_credentials(Creds(os.environ["EUMDAC_USER"], os.environ["EUMDAC_PW"])))
W, Hh = 1080, 510
lo, la = np.meshgrid(ZONA[0] + (np.arange(W) + .5) * (ZONA[2] - ZONA[0]) / W, ZONA[3] - (np.arange(Hh) + .5) * (ZONA[3] - ZONA[1]) / Hh)
H, RE, RP = 35786400.0, 6378137.0, 6356752.31414
cc = np.arctan((RP / RE) ** 2 * np.tan(np.radians(la))); rl = RP / np.sqrt(1 - (RE ** 2 - RP ** 2) / RE ** 2 * np.cos(cc) ** 2)
r1 = H + RE - rl * np.cos(cc) * np.cos(np.radians(lo)); r2 = -rl * np.cos(cc) * np.sin(np.radians(lo)); r3 = rl * np.sin(cc)
XG, YG = np.arctan(r2 / r1), np.arcsin(r3 / np.sqrt(r1 ** 2 + r2 ** 2 + r3 ** 2))   # în fișier x scade spre est
def bt(slot):
    for mk in toks:
        try:
            col = eumdac.DataStore(mk()).get_collection("EO:EUM:DAT:0665")
            ps = [p for p in col.search(dtstart=slot, dtend=slot + timedelta(minutes=9))]
            ps = [p for p in ps if abs((p.sensing_start.replace(tzinfo=timezone.utc) - slot).total_seconds()) < 240]
            if not ps: print("  fără produs la", slot); continue
            out = np.full((Hh, W), np.nan)
            for k in (34, 35, 36, 37):
                e = [x for x in ps[0].entries if "BODY" in x and x.endswith("_%04d.nc" % k)][0]
                with ps[0].open(entry=e) as s, open("c.nc", "wb") as d: shutil.copyfileobj(s, d)
                with h5py.File("c.nc") as f:
                    g = f["data"]; g = g[[q for q in g if q.startswith("ir_105")][0]]["measured"]
                    ax = lambda n: g[n][...].astype(float) * S(g[n].attrs["scale_factor"]) + S(g[n].attrs["add_offset"])
                    ys, xs = ax("y"), ax("x"); d = g["effective_radiance"]; raw = d[...]
                    L = np.where(raw == 65535, np.nan, raw * S(d.attrs["scale_factor"]) + S(d.attrs["add_offset"]))
                    c = lambda n: S(g["radiance_to_bt_conversion_" + n][()]); wn = c("coefficient_wavenumber")
                    with np.errstate(all="ignore"): T = (c("constant_c2") * wn / np.log(1 + c("constant_c1") * wn ** 3 / L) - c("coefficient_b")) / c("coefficient_a")
                i = np.rint((YG - ys[0]) / (ys[1] - ys[0])).astype(int); j = np.rint((XG - xs[0]) / (xs[1] - xs[0])).astype(int)
                ok = (i >= 0) & (i < len(ys)) & (j >= 0) & (j < len(xs)); out[ok] = T[i[ok], j[ok]]
            return out
        except Exception as e: print("  acces refuzat/eroare:", repr(e)[:200])
sel = []
for r in R:                                   # zile diferite
    if all(r[3].date() != s.date() for s in sel): sel.append(r[3])
    if len(sel) == 3: break
if R: sel.append(R[-1][3])                    # și cea mai caldă
G, T = [], []
for t in sel + [now]:
    o = bt(t)
    if o is None: continue
    a = ga(wms("mtg_fd:ir105_hrfi", t, W, Hh)[0]); g = a[..., 0]; ok = np.isfinite(o) & (a[..., 3] == 255)
    G.append(g[ok]); T.append(o[ok])
    print("CICLU", t.strftime("%Y-%m-%d %H:%M"), "puncte", ok.sum(), "T min %.1f max %.1f °C" % (np.nanmin(o) - 273.15, np.nanmax(o) - 273.15), "corelație %.4f" % np.corrcoef(g[ok], o[ok])[0, 1])
if G:
    G, T = np.concatenate(G), np.concatenate(T) - 273.15
    print("PERECHI gri: n, mediana, p5, p95 (°C)")
    for v in range(0, 256, 3):
        m = np.abs(G - v) <= 0
        if m.sum() > 30: print("P %d %d %.1f %.1f %.1f" % (v, m.sum(), *np.percentile(T[m], [50, 5, 95])))
