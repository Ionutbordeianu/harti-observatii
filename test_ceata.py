"""Test (nu publică nimic): ceața și norii joși din Meteosat-12 (FCI nivel 1c, rezoluție normală 2 km,
colecția EO:EUM:DAT:0662) peste România, pentru pagina Drumuri.

Metode (din literatură):
  - noaptea (unghiul zenital solar > 90°): diferența de temperatură de strălucire BT10,5 − BT3,8 ≥ 2 K
    (Ellrod 1995; picăturile mici ale ceții/stratusului emit mai slab la 3,8 µm), cu BT10,5 ≥ 253 K (nor jos, cald)
  - ziua (zenit < 80°): reflectanța la 0,6 µm ≥ 0,25, BT10,5 ≥ 263 K și cel mult 6 K sub temperatura aerului
    măsurată la stația ANM cea mai apropiată (nor la nivelul solului / foarte jos), textura netedă
    (abaterea standard BT10,5 pe 3×3 pixeli < 1 K, ca la detecția de ceață MSG/SEVIRI, Cermak & Bendix 2008)
  - între 80° și 90° (crepuscul): nedeterminat
Raportează în jurnal: accesul, fâșiile folosite, orientarea imaginii (corelația cu EUMETView), procentul de
ceață/nori joși pe zone și masca pe o grilă de 0,1° (text, pentru comparația cu imaginea EUMETView „Ceață”)."""
import os, re, sys, math, shutil, io, json, urllib.request, base64, zlib
from datetime import datetime, timedelta, timezone
import numpy as np, h5py, eumdac
print("eumdac", getattr(eumdac, "__version__", "?"))

H = 35786400.0; RE, RP = 6378137.0, 6356752.31414
LAT0, LAT1, LON0, LON1 = 43.5, 48.4, 20.0, 30.0
S = lambda v: float(np.asarray(v).ravel()[0])

KEY, SEC = os.environ.get("EUMETSAT_KEY", ""), os.environ.get("EUMETSAT_SECRET", "")
USR = os.environ.get("EUMETSAT_USER") or os.environ.get("EUMDAC_USER", "")
PW = os.environ.get("EUMETSAT_PASSWORD") or os.environ.get("EUMDAC_PW", "")
from eumdac.token import v1_urls, OAuth2Token
from eumdac.auth import Creds

COL = "EO:EUM:DAT:0662"


def store():
    for label, mk, ok in (("v2", lambda: OAuth2Token().set_credentials(Creds(USR, PW)), USR and PW),
                          ("v1", lambda: eumdac.AccessToken((KEY, SEC), urls=v1_urls()), KEY and SEC)):
        if not ok:
            print(label + ": lipsesc cheile"); continue
        try:
            d = eumdac.DataStore(mk()); c = d.get_collection(COL); n = datetime.now(timezone.utc)
            prs = sorted(c.search(dtstart=n - timedelta(hours=2), dtend=n), key=lambda p: p.sensing_end, reverse=True)
            for pr in prs:
                try:
                    e = [x for x in pr.entries if "BODY" in x and x.endswith("_0035.nc")][0]
                    with pr.open(entry=e) as src:
                        src.read(1 << 16)
                    print("%s: acces bun, ciclul %s" % (label, pr.sensing_end)); return pr
                except Exception as exc:
                    print("%s: ciclul %s refuzat (%s)" % (label, pr.sensing_end, str(exc)[-60:]))
        except Exception as exc:
            print("%s: token/căutare eșuate — %s" % (label, str(exc)[:200]))
    return None


def geo_xy(la, lo):
    phi, lam = np.radians(la), np.radians(lo)
    c = np.arctan((RP / RE) ** 2 * np.tan(phi)); rl = RP / np.sqrt(1 - (RE ** 2 - RP ** 2) / RE ** 2 * np.cos(c) ** 2)
    r1 = H + RE - rl * np.cos(c) * np.cos(lam); r2 = -rl * np.cos(c) * np.sin(lam); r3 = rl * np.sin(c)
    return np.arctan(-r2 / r1), np.arcsin(r3 / np.sqrt(r1 * r1 + r2 * r2 + r3 * r3))


def chan(f, name):
    g = f["data/%s/measured" % name]
    y = g["y"]; ys = y[...].astype(float) * S(y.attrs.get("scale_factor", 1.0)) + S(y.attrs.get("add_offset", 0.0))
    x = g["x"]; xs = x[...].astype(float) * S(x.attrs.get("scale_factor", 1.0)) + S(x.attrs.get("add_offset", 0.0))
    d = g["effective_radiance"]; R = d[...].astype(float)
    fill = d.attrs.get("_FillValue", 65535)
    R = np.where(R == S(fill), np.nan, R * S(d.attrs.get("scale_factor", 1.0)) + S(d.attrs.get("add_offset", 0.0)))
    if name.startswith("ir"):
        nm = lambda s: S(g["radiance_to_bt_conversion_" + s][()])
        wn, a, b, c1, c2 = (nm(k) for k in ("coefficient_wavenumber", "coefficient_a", "coefficient_b", "constant_c1", "constant_c2"))
        with np.errstate(invalid="ignore", divide="ignore"):
            V = (c2 * wn / np.log(1 + c1 * wn ** 3 / R) - b) / a
    else:   # reflectanța (fără corecția unghiului solar; se aplică mai jos)
        nm = lambda s: S(g[s][()]) if s in g else None
        irr = nm("channel_effective_solar_irradiance")
        V = R * math.pi / irr if irr else R
    return V, ys, xs


pr = store()
if pr is None:
    sys.exit("fără acces la date: testul se oprește")
ent = sorted(e for e in pr.entries if "BODY" in e and e.endswith(".nc"))
num = lambda e: int(re.search(r"_(\d{4})\.nc$", e).group(1))
os.makedirs("fci", exist_ok=True)
_, y_lo = geo_xy(LAT0, 25.0); _, y_hi = geo_xy(LAT1, 25.0)
parts = []
for e in ent:
    k = num(e)
    if not 32 <= k <= 38:
        continue
    fn = os.path.join("fci", "c%04d.nc" % k)
    with pr.open(entry=e) as src, open(fn, "wb") as dst:
        shutil.copyfileobj(src, dst)
    with h5py.File(fn, "r") as f:
        try:
            b105, ys, xs = chan(f, "ir_105"); b38, _, _ = chan(f, "ir_38"); r06, _, _ = chan(f, "vis_06")
        except KeyError as exc:
            print("fâșia %d: canal lipsă %s; grupuri %s" % (k, exc, list(f["data"].keys()))); continue
    cover = ys.max() >= y_lo and ys.min() <= y_hi
    print("fâșia %02d: %.1f MB, y %.5f…%.5f rad, acoperă România: %s" % (k, os.path.getsize(fn) / 1e6, ys.min(), ys.max(), cover))
    if cover:
        parts.append((ys, xs, b105, b38, r06))
if not parts:
    sys.exit("nicio fâșie nu acoperă România")

# grila de 0,05° peste România și eșantionarea celui mai apropiat pixel
la = np.arange(LAT1 - 0.025, LAT0, -0.05); lo = np.arange(LON0 + 0.025, LON1, 0.05)
LA, LO = np.meshgrid(la, lo, indexing="ij")
XG, YG = geo_xy(LA, LO)


def sample(sign):
    out = {k: np.full(LA.shape, np.nan) for k in ("b105", "b38", "r06", "sd")}
    for ys, xs, b105, b38, r06 in parts:
        inside = (YG >= ys.min()) & (YG <= ys.max())
        i = np.clip(np.round((YG - ys[0]) / (ys[-1] - ys[0]) * (len(ys) - 1)).astype(int), 1, len(ys) - 2)
        j = np.clip(np.round((sign * XG - xs[0]) / (xs[-1] - xs[0]) * (len(xs) - 1)).astype(int), 1, len(xs) - 2)
        for nm_, A in (("b105", b105), ("b38", b38), ("r06", r06)):
            out[nm_] = np.where(inside, A[i, j], out[nm_])
        win = np.stack([b105[i + di, j + dj] for di in (-1, 0, 1) for dj in (-1, 0, 1)])
        out["sd"] = np.where(inside, np.nanstd(win, 0), out["sd"])
    return out


# orientarea coloanelor: corelația cu infraroșul EUMETView (aceeași oră)
slot = pr.sensing_start.replace(minute=pr.sensing_start.minute // 10 * 10, second=0, microsecond=0)
def wms(layer, w=200, h=98):
    url = ("https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.3.0&request=GetMap&layers=%s&styles="
           "&crs=EPSG:4326&bbox=%s,%s,%s,%s&width=%d&height=%d&format=image/png&time=%s"
           % (layer, LAT0, LON0, LAT1, LON1, w, h, slot.strftime("%Y-%m-%dT%H:%M:00Z")))
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=60).read())).convert("RGB"), float)
best = None
try:
    ir = wms("mtg_fd:ir105_hrfi").mean(2)          # 98 rânduri × 200 coloane = grila de 0,05°
    for sign in (1, -1):
        s_ = sample(sign); ok = np.isfinite(s_["b105"])
        rk = lambda v: np.argsort(np.argsort(v)).astype(float)
        r_ = float(np.corrcoef(rk(ir[ok]), rk(s_["b105"][ok]))[0, 1])
        print("orientare x·%+d: corelația cu EUMETView %.3f" % (sign, r_))
        if best is None or abs(r_) > abs(best[1]):
            best = (sign, r_, s_)
except Exception as exc:
    print("EUMETView indisponibil (%s); orientarea din testul anterior (x pozitiv spre vest)" % exc)
    best = (-1, float("nan"), sample(-1))
sign, rr, D = best
print("orientarea aleasă: x·%+d (corelație %.3f)" % (sign, rr))

# unghiul zenital solar la ora ciclului
t = pr.sensing_start.replace(tzinfo=timezone.utc)
doy = t.timetuple().tm_yday; hr = t.hour + t.minute / 60
decl = math.radians(23.44) * math.sin(2 * math.pi * (284 + doy) / 365)
ha = np.radians((hr - 12) * 15 + LO)
cosz = np.sin(np.radians(LA)) * math.sin(decl) + np.cos(np.radians(LA)) * math.cos(decl) * np.cos(ha)
zen = np.degrees(np.arccos(np.clip(cosz, -1, 1)))

# temperatura aerului la stațiile ANM (ultima oră), pentru testul de zi
tair = np.full(LA.shape, np.nan)
try:
    s = urllib.request.urlopen("https://ionutbordeianu.github.io/harti-observatii/data/stations.js", timeout=60).read().decode()
    o = json.loads(s.split("=", 1)[1].rstrip().rstrip(";"))
    k = sorted(o["h"])[-1]; tt = o["h"][k]["t"]
    pts = [(st[3], st[2], v) for st, v in zip(o["st"], tt) if v is not None]
    P = np.array(pts)
    d2 = (LA[..., None] - P[:, 0]) ** 2 + ((LO[..., None] - P[:, 1]) * 0.7) ** 2
    tair = P[np.argmin(d2, -1), 2] + 273.15
    print("stații ANM: %d, ora %s" % (len(pts), k))
except Exception as exc:
    print("stațiile ANM indisponibile: %s" % exc)

b105, b38, r06, sd = D["b105"], D["b38"], D["r06"] / np.maximum(cosz, 0.05), D["sd"]
night = zen > 90; day = zen < 80
fog_n = night & (b105 - b38 >= 2.0) & (b105 >= 253)
fog_d = day & (r06 >= 0.25) & (b105 >= 263) & (b105 >= tair - 6) & (sd < 1.0)
fog = fog_n | fog_d
valid = np.isfinite(b105)
print("ciclul %s UTC; zenit solar %.0f…%.0f°; noapte %d%%, zi %d%%" % (t.strftime("%d.%m %H:%M"), zen.min(), zen.max(),
      100 * night.mean(), 100 * day.mean()))
ZONE = {"Moldova centru-vest (Bacău, Vrancea)": (45.6, 46.9, 26.4, 27.6), "Galați": (45.2, 45.7, 27.7, 28.3),
        "valea Siretului": (45.4, 47.0, 26.8, 27.5), "Transilvania (depresiuni)": (45.8, 47.2, 23.2, 25.2),
        "Bărăgan": (44.2, 45.2, 26.0, 28.0), "Oltenia": (43.7, 44.9, 22.6, 24.6)}
for z, (a, b, c, d) in ZONE.items():
    m = valid & (LA >= a) & (LA <= b) & (LO >= c) & (LO <= d)
    if m.any():
        print("  %-38s ceață / nori joși %3.0f%% din zonă (BT10,5 mediu %.1f °C, aer %.1f °C)"
              % (z, 100 * fog[m].mean(), np.nanmean(b105[m]) - 273.15, np.nanmean(tair[m]) - 273.15))
print("total România (cadrul): %.0f%%" % (100 * fog[valid].mean()))
# comparația cu imaginea EUMETView „ceață / nori joși” (RGB): procentul de acord pe grilă
try:
    rgb = wms("mtg_fd:rgb_fog")
    print("imaginea EUMETView rgb_fog: medii R,G,B în pixelii cu ceață detectată %s, în rest %s"
          % (np.round(rgb[fog].mean(0), 0).tolist() if fog.any() else "-", np.round(rgb[valid & ~fog].mean(0), 0).tolist()))
except Exception as exc:
    print("rgb_fog indisponibil: %s" % exc)
# masca (0,05°, 98×200) comprimată, pentru comparația vizuală
m8 = np.where(~valid, 2, fog.astype(np.uint8)).astype(np.uint8)
print("MASCA " + base64.b64encode(zlib.compress(m8.tobytes(), 9)).decode())
print("SLOT " + slot.strftime("%Y-%m-%dT%H:%M:00Z"))
