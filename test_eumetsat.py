"""Test de acces EUMETSAT Data Store (FCI nivel 1c High Resolution (HRFI, 10,5 µm la 1 km), Meteosat-12, disc complet, colecția EO:EUM:DAT:0665).
Nu publică nimic. Raportează: tokenul se obține (fără a-l afișa), fâșiile (chunk) ultimului ciclu cu mărimea lor,
latitudinile acoperite de fiecare fâșie la 20°, 25° și 30° E (din unghiurile de scanare din fișier) și
temperatura de strălucire 10,5 µm la Galați, calculată cu coeficienții de conversie din fișier."""
import os, re, sys, time, math, shutil
from datetime import datetime, timedelta, timezone
import numpy as np, h5py, eumdac
S = lambda v: float(np.asarray(v).ravel()[0])

def grp(f):
    for k in ("data/ir_105_hr/measured", "data/ir_105/measured"):
        if k in f:
            return f[k]
    raise KeyError("canalul 10,5 µm nu e în fișier; grupuri: %s" % list(f["data"].keys()))

KEY, SEC = os.environ.get("EUMETSAT_KEY", ""), os.environ.get("EUMETSAT_SECRET", "")
USR, PW = os.environ.get("EUMDAC_USER", ""), os.environ.get("EUMDAC_PW", "")
from eumdac.token import v1_urls, OAuth2Token
from eumdac.auth import Creds

PROD = {}
def proba(label, mk):
    """obține token-ul și încearcă descărcarea fâșiei 36 din ultimele 4 cicluri (de la cel mai nou); întoarce DataStore-ul
       dacă vreunul merge și ține minte ciclul"""
    try:
        tok = mk(); d = eumdac.DataStore(tok)
        c = d.get_collection("EO:EUM:DAT:0665"); n = datetime.now(timezone.utc)
        prs = sorted(c.search(dtstart=n - timedelta(hours=1), dtend=n), key=lambda p: p.sensing_end, reverse=True)[:4]
    except Exception as exc:
        print("%s: token/căutare eșuate — %s" % (label, str(exc)[:300])); return None
    for pr in prs:
        age = (n - pr.sensing_end.replace(tzinfo=timezone.utc)).total_seconds() / 60
        try:
            e = [x for x in pr.entries if "BODY" in x and x.endswith("_0036.nc")][0]
            with pr.open(entry=e) as src:
                b = src.read(1 << 20)
            print("%s: ciclul terminat acum %.0f min — descărcarea MERGE (%d octeți)" % (label, age, len(b)))
            PROD["p"] = pr
            return d
        except Exception as exc:
            print("%s: ciclul terminat acum %.0f min — refuzat (%s)" % (label, age, str(exc)[-60:]))
    return None

ds = None
if KEY and SEC:
    ds = proba("v1 (consumer key/secret)", lambda: eumdac.AccessToken((KEY, SEC), urls=v1_urls()))
else:
    print("v1: lipsesc EUMETSAT_KEY / EUMETSAT_SECRET")
if USR and PW:
    d2 = proba("v2 (OAuth2, cont User Portal)", lambda: OAuth2Token().set_credentials(Creds(USR, PW)))
    ds = ds or d2
else:
    print("v2: lipsesc EUMDAC_USER / EUMDAC_PW")
if ds is None:
    sys.exit("nicio metodă nu poate descărca: problema e de drepturi pe cont (licență / tip de acces)")
col = ds.get_collection("EO:EUM:DAT:0665")
now = datetime.now(timezone.utc)
p = PROD["p"]
print("ciclul:", p, "|", p.sensing_start, "→", p.sensing_end)
ent = sorted(e for e in p.entries if "BODY" in e and e.endswith(".nc"))
print("fâșii BODY în ciclu:", len(ent))
num = lambda e: int(re.search(r"_(\d{4})\.nc$", e).group(1))
os.makedirs("fci", exist_ok=True)
H = 35786400.0; RE, RP = 6378137.0, 6356752.31414

def lat_of_y(y, lon_deg, x_unused=None):
    """latitudinea punctului de pe meridianul lon_deg văzut sub unghiul de scanare nord-sud y (rad), satelit la 0° E
       (rezolvare numerică a proiecției geostaționare, CGMS 03)"""
    best = None
    for la in np.arange(0, 80, 0.01):
        phi = math.radians(la); lam = math.radians(lon_deg)
        c = math.atan((RP / RE) ** 2 * math.tan(phi))
        rl = RP / math.sqrt(1 - (RE ** 2 - RP ** 2) / RE ** 2 * math.cos(c) ** 2)
        r1 = H + RE - rl * math.cos(c) * math.cos(lam); r2 = -rl * math.cos(c) * math.sin(lam); r3 = rl * math.sin(c)
        yy = math.atan(r3 / math.hypot(r1, r2))
        if best is None or abs(yy - y) < best[0]:
            best = (abs(yy - y), la)
    return best[1]

tot = 0
for e in ent:
    k = num(e)
    if k not in (35, 36):            # România: fâșiile 35 și 36 (testul din 19.12)
        continue
    t0 = time.time(); fn = os.path.join("fci", "c%04d.nc" % k)
    with p.open(entry=e) as src, open(fn, "wb") as dst:
        shutil.copyfileobj(src, dst)
    mb = os.path.getsize(fn) / 1e6; tot += mb
    with h5py.File(fn, "r") as f:
        g = grp(f)
        y = g["y"]; ys = y[...].astype(float) * y.attrs.get("scale_factor", 1.0) + y.attrs.get("add_offset", 0.0)
        r0, r1 = int(g["start_position_row"][()]), int(g["end_position_row"][()])
    la = {lo: (lat_of_y(ys.min(), lo), lat_of_y(ys.max(), lo)) for lo in (20, 25, 30)}
    print("fâșia %02d: rânduri %d–%d, %.1f MB, %.0f s; latitudini %s" % (k, r0, r1, mb, time.time() - t0,
          ", ".join("%d°E %.1f–%.1f°N" % (lo, min(a), max(a)) for lo, a in la.items())))
print("total descărcat: %.0f MB" % tot)

# temperatura de strălucire la Galați (45,44 N, 28,04 E), din fâșia care conține latitudinea
for fn in sorted(os.listdir("fci")):
    with h5py.File(os.path.join("fci", fn), "r") as f:
        g = grp(f)
        y = g["y"]; ys = y[...].astype(float) * y.attrs.get("scale_factor", 1.0) + y.attrs.get("add_offset", 0.0)
        x = g["x"]; xs = x[...].astype(float) * x.attrs.get("scale_factor", 1.0) + x.attrs.get("add_offset", 0.0)
        phi, lam = math.radians(45.44), math.radians(28.04)
        c = math.atan((RP / RE) ** 2 * math.tan(phi)); rl = RP / math.sqrt(1 - (RE ** 2 - RP ** 2) / RE ** 2 * math.cos(c) ** 2)
        r1 = H + RE - rl * math.cos(c) * math.cos(lam); r2 = -rl * math.cos(c) * math.sin(lam); r3 = rl * math.sin(c)
        xg, yg = math.atan(-r2 / r1), math.asin(-(-r3) / math.sqrt(r1 * r1 + r2 * r2 + r3 * r3))
        if not (min(ys) <= yg <= max(ys)):
            continue
        i = int(np.argmin(np.abs(ys - yg))); j = int(np.argmin(np.abs(xs - xg))); jm = int(np.argmin(np.abs(xs + xg)))
        print("x în fișier: %.6f … %.6f rad; x Galați %.6f; coloana cu x=+%.6f: %d, cu x=-%.6f: %d" % (xs[0], xs[-1], xg, xg, j, xg, jm))
        ds_ = g["effective_radiance"]; print("effective_radiance: formă", ds_.shape, "tip", ds_.dtype); raw = ds_[i, j]
        fill = ds_.attrs.get("_FillValue")
        L = S(raw) * S(ds_.attrs.get("scale_factor", 1.0)) + S(ds_.attrs.get("add_offset", 0.0))
        nm = lambda s: S(g["radiance_to_bt_conversion_" + s][()])
        wn, a, b = nm("coefficient_wavenumber"), nm("coefficient_a"), nm("coefficient_b")
        c1, c2 = nm("constant_c1"), nm("constant_c2")
        bt = (c2 * wn / math.log(1 + c1 * wn ** 3 / L) - b) / a
        print("Galați: fâșia %s, rând %d, coloana %d, radianță %.3f (brut %s, fill %s) → temperatura de strălucire 10,5 µm %.1f K (%.1f °C)"
              % (fn, i, j, L, raw, fill, bt, bt - 273.15))
        Lm = S(ds_[i, jm]) * S(ds_.attrs.get("scale_factor", 1.0)) + S(ds_.attrs.get("add_offset", 0.0))
        print("verificare semn x: la coloana simetrică temperatura ar fi %.1f K" % ((c2 * wn / math.log(1 + c1 * wn ** 3 / Lm) - b) / a))
        print("variabilele grupului ir_105/measured:", sorted(g.keys()))
        break
