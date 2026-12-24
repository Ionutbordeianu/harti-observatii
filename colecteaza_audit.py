"""Adună datele de intrare ale auditului (rularea 23.12, 00 UTC) într-un singur fișier. Doar citește; Ogimet nu este folosit."""
import base64, collections, io, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import numpy as np
import evaluare as e
import obs_harti as o
from schimb import apply_products

UTC = timezone.utc; REF = datetime(2026, 12, 23, tzinfo=UTC); X = {}; print("Acum", datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"))
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
S = json.load(open(e.STORE, encoding="utf-8")); IDS, LON, LAT, NUME = e.stations(); IDS = [str(x) for x in IDS]; NS = len(IDS)
OM = {"ICON": "icon_eu", "ECMWF": "ecmwf_ifs", **{n: m for n, m, _, _ in e.OM_MODELS}}; r2 = lambda A: np.round(A, 2).astype(np.float32)


def la_statii(g):
    i = np.round((LON - g["lon0"]) / g["dlon"]).astype(int); j = np.round((LAT - g["lat0"]) / g["dlat"]).astype(int); ok = (i >= 0) & (i < g["w"]) & (j >= 0) & (j < g["h"])
    return np.clip(j, 0, g["h"] - 1), np.clip(i, 0, g["w"] - 1), ok


for name in ("ALARO", "ALADIN"):
    base = e.SITE + dict(e.MODELS)[name] + "/data/2026122300"; m = e.js_obj(e.http(base + "/meta.js").decode()); g = m["grid"]; j, i, ok = la_statii(g); A = {v: np.full((72, NS), np.nan) for v in "TWP"}
    for h, (a, b) in zip(m["hours"], m["pint"]):
        if 1 <= h <= 72:
            f = e.js_obj(e.http(base + "/h%02d.js" % h, timeout=90).decode())["f"]; pk = lambda n: np.where(ok, e.field(f[n], g["h"], g["w"])[j, i], np.nan)
            t = pk("t2m"); A["T"][h - 1] = t - 273.15 if np.nanmedian(t) > 150 else t; A["W"][h - 1] = np.hypot(pk("u10"), pk("v10")) * 3.6
            if name == "ALARO" or b - a == 1:
                A["P"][h - 1] = pk("prectot")
    for v in "TWP":
        X["%s_%s" % (name, "cumul_pagina" if (name, v) == ("ALARO", "P") else v)] = r2(A[v])
alt = e.station_alt()
for name in ("ICON", "ECMWF", "GFS", "UKMO", "ARPEGE"):
    el = ",".join("nan" if name in ("ICON", "ECMWF") or not np.isfinite(x) else "%.0f" % x for x in alt)
    u = ("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&run=2026-12-23T00:00&forecast_hours=73&hourly=temperature_2m,wind_speed_10m,precipitation&timezone=GMT&timeformat=unixtime"
         % (",".join("%.4f" % x for x in LAT), ",".join("%.4f" % x for x in LON), el, OM[name]))
    for k in range(5):
        try:
            J = json.loads(e.http(u, timeout=120)); break
        except Exception as x:
            print(name, x); time.sleep(62)
    A = {v: np.full((72, NS), np.nan) for v in "TWP"}
    for n, x in enumerate(J):
        for q, t in enumerate(x["hourly"]["time"]):
            h = (t - int(REF.timestamp())) // 3600
            if 1 <= h <= 72:
                for v, c in zip("TWP", ("temperature_2m", "wind_speed_10m", "precipitation")):
                    y = x["hourly"][c][q]; A[v][h - 1, n] = np.nan if y is None else y
    A["P"][{n: p for n, _, _, p in e.OM_MODELS}.get(name, 72):] = np.nan
    for v in "TWP":
        X["%s_%s" % (name, v)] = r2(A[v])
    time.sleep(12)
for v in "TWP":
    A, B = np.full((72, NS), np.nan), np.full((72, NS), np.nan)
    for k in range(72):
        t = REF + timedelta(hours=k + 1)
        for n, i in enumerate(IDS):
            y = e.obs_value(S.get(i), t, v); r = (S.get(i) or {}).get(e.hkey(t)); A[k, n] = np.nan if y is None else y
            if v == "T" and r and len(r) > 9:
                B[k, n] = r[2]
    X["OBS_EUMETNET_" + v] = r2(A)
    if v == "T":
        X["OBS_BULETIN_T"] = r2(B)

# ALARO brut de la ANM: cumulul la 4 km, apoi rafinarea paginii aplicată cum trebuie (pe cantitatea fiecărei ore)
try:
    sys.path.insert(0, os.path.abspath("harti-meteo")); import alaro_harti as al
    g = {"w": al.CW, "h": al.CH, "lon0": al.FLON0, "lat0": al.FLAT0, "dlon": al.FDLON, "dlat": al.FDLAT}; j, i, ok = la_statii(g); C, CO, NEG = np.full((73, NS), np.nan), np.full((72, NS), np.nan), []; C[0] = 0
    REP = np.full((72, NS), np.nan); inainte = None

    def ia(h):
        return al.crop(al.derive(al.fetch_hour("2026122300", h)))
    with ThreadPoolExecutor(3) as ex:
        for h, F in zip(range(1, 73), ex.map(ia, range(1, 73))):
            brut = np.clip(F["prectot"]["v"].astype(np.float64), 0, None); d = brut - (0 if inainte is None else inainte); inainte = brut; NEG.append((int((d < -1e-6).sum()), float(d.min()), d.size)); C[h] = np.where(ok, al.to_fine(brut)[j, i], np.nan)
            REP[h - 1] = np.where(ok, al.refine_fields({k: dict(x) for k, x in F.items()})["prectot"]["v"][j, i], np.nan)
            G = {k: dict(x) for k, x in F.items()}; G["prectot"]["v"] = np.clip(d, 0, None).astype(np.float32); CO[h - 1] = np.where(ok, al.refine_fields(G)["prectot"]["v"][j, i], np.nan)
    X["ALARO_cumul_brut"] = np.round(C[1:], 3).astype(np.float32); X["ALARO_P_corect"] = np.round(CO, 3).astype(np.float32)
    print("ALARO brut ANM: puncte negative pe oră (4 km):", sum(n for n, _, _ in NEG), "din", sum(z for _, _, z in NEG), "cel mai mic %.4f mm" % min(x for _, x, _ in NEG)); print("pagina refăcută din brut față de pagina publicată: diferența maximă %.3f mm" % np.nanmax(np.abs(REP - X["ALARO_cumul_pagina"])))
except Exception as x:
    print("ALARO brut:", type(x).__name__, x)

# valori brute negative de ploaie la EUMETNET, în orele pe care le mai are
def neg(w):
    try:
        J = json.loads(e.http(o.EDR + "/locations/" + w, timeout=40, tries=2)); c = collections.Counter()
        for cov in J.get("coverages") or [J]:
            for k, r in cov.get("ranges", {}).items():
                if k.startswith("precipitation_amount:"):
                    c.update((k.rsplit(":", 1)[1], "negativ %s" % x if x < 0 else "≥ 0") for x in r.get("values", []) if isinstance(x, (int, float)))
        return c
    except Exception as x:
        return collections.Counter({("necitit", type(x).__name__): 1})
with ThreadPoolExecutor(6) as ex:
    print("EUMETNET, ploaia brută:", dict(sum(ex.map(neg, [i for i in IDS if i.startswith("0-20000-0-15")]), collections.Counter())))
X["IDS"] = np.array(IDS); X["NUME"] = np.array([str(x) for x in NUME]); X["LON"], X["LAT"] = LON, LAT; f = io.BytesIO(); np.savez_compressed(f, **X); b = base64.b64encode(f.getvalue()).decode(); print("mărime", len(f.getvalue()), {k: x.shape for k, x in X.items()})
print("INTRARI_INCEPUT"); [print("I:" + b[k:k + 6000]) for k in range(0, len(b), 6000)]; print("INTRARI_SFARSIT")
