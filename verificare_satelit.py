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
def dt(*a): return datetime(*a, tzinfo=timezone.utc)
now = datetime.now(timezone.utc).replace(second=0, microsecond=0); now = now.replace(minute=now.minute // 10 * 10)
C = [dt(2025, 5, 14, 13), dt(2025, 6, 4, 13), dt(2025, 6, 27, 13), dt(2025, 8, 15, 13), dt(2025, 10, 15, 12), dt(2025, 12, 15, 12), dt(2026, 3, 15, 12),
     dt(2026, 5, 15, 13), dt(2026, 6, 15, 13), dt(2026, 7, 15, 13), dt(2026, 7, 31, 13), dt(2026, 7, 31, 1), dt(2026, 8, 20, 13), dt(2026, 9, 20, 13), dt(2026, 10, 20, 12),
     dt(2026, 11, 20, 12), dt(2026, 12, 10, 1), dt(2026, 12, 23, 12)] + [now - timedelta(minutes=m) for m in (60, 180, 360, 720)]
for t in C:
    o = bt(t)
    if o is None: continue
    try: a = ga(wms("mtg_fd:ir105_hrfi", t, W, Hh)[0])
    except Exception as e: print("WMS", t, e); continue
    g = a[..., 0]; ok = np.isfinite(o) & (a[..., 3] == 255); g, o = g[ok], o[ok] - 273.15
    P = np.polyfit(g, o, 1); L = []
    for v in range(1, 255, 1):
        m = g == v
        if m.sum() > 40: L.append((v, np.median(o[m]), np.percentile(o[m], 95) - np.percentile(o[m], 5)))
    L = np.array(L); f = np.polyfit(L[:, 0], L[:, 1], 1) if len(L) > 3 else (0, 0); r = L[:, 1] - np.polyval(f, L[:, 0])
    print("CICLU %s T %.1f…%.1f gri %d…%d nivele %d | dreapta T=%.4f*g%+.2f, abatere max %.2f | dispersie mediană %.2f | " % (
        t.strftime("%Y-%m-%d %H:%M"), o.min(), o.max(), g.min(), g.max(), len(L), f[0], f[1], np.abs(r).max(), np.median(L[:, 2])),
        " ".join("%d:%.1f" % (v, q) for v, q, _ in L[::max(1, len(L) // 9)]))
