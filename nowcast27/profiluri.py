"""CAPE Sharpening, etapa 2: ce mărimi și ce niveluri are fiecare model. Doar citește. python profiluri.py
   Open-Meteo, un punct (Galați), o rulare din vara 2026: ce mărimi au valori la ECMWF 9 km și la ALADIN; ANM: mesajele GRIB ale unui fișier de azi din fiecare model; MODIS: câte granule există deasupra zonei (catalogul NASA CMR, public)."""
import collections, datetime as dt, json, re, urllib.parse as P, urllib.request as U
S = lambda *a: print("PF|", *a, flush=True)
def ia(u, n=None):
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=180) as r: return r.status, r.read(n) if n else r.read(), dict(r.headers)
    except Exception as e: return getattr(e, "code", 0), (e.read()[:300] if hasattr(e, "read") else repr(e).encode()), {}
SOL = ("cape", "convective_inhibition", "lifted_index", "boundary_layer_height", "total_column_integrated_water_vapour", "temperature_2m", "dew_point_2m", "surface_pressure", "wind_speed_10m", "wind_direction_10m", "precipitation", "freezing_level_height"); NIV = (1000, 925, 850, 700, 600, 500, 400, 300); PL = ("temperature", "relative_humidity", "wind_speed", "geopotential_height", "vertical_velocity")
for mod, rulare in (("ecmwf_ifs", "2026-07-22T00:00"), ("ecmwf_ifs", "2026-12-29T00:00"), ("chmi_aladin_central_europe_2km", "2026-07-22T00:00"), ("chmi_aladin_central_europe", "2026-07-22T00:00"), ("ecmwf_ifs025", "2026-07-22T00:00")):
    R = {}
    for v in SOL + tuple("%s_%dhPa" % (a, b) for a in PL for b in NIV):
        c, b, _ = ia("https://single-runs-api.open-meteo.com/v1/forecast?" + P.urlencode({"latitude": 45.435, "longitude": 28.048, "hourly": v, "models": mod, "run": rulare, "forecast_days": 1, "timezone": "GMT"}))
        try: j = json.loads(b); x = j.get("hourly", {}).get(v); R[v] = sum(q is not None for q in x) if x else "– " + str(j.get("reason", ""))[:70]
        except ValueError: R[v] = "cod %s" % c
    S("=====", mod, rulare, "| ore cu valori din 24:"); S("   sol:", {v: R[v] for v in SOL})
    for a in PL: S("   ", a, {n: R["%s_%dhPa" % (a, n)] for n in NIV})
import eccodes as ec
B = "https://opendata.geo.meteoromania.ro/nwp/"
def lista(u): return [(a, c.split()) for a, c in re.findall(r'<a href="([^"]+)">[^<]*</a>([^\n]*)', ia(u)[1].decode("utf8", "replace")) if a != "../"]
for d, _ in lista(B):
    if not d.endswith("/"): continue
    F = [(d + a, c) for a, c in lista(B + d)]; sub = [a for a, _ in F if a.endswith("/")]; F = [x for x in F if not x[0].endswith("/")] or [(sub[-1] + a, c) for a, c in lista(B + sub[-1])] if sub or F else []
    F = [x for x in F if x[1] and x[1][-1] not in ("0", "-")]
    if not F: S("=====", d, "fără fișiere"); continue
    f = F[min(12, len(F) - 1)][0]; b = ia(B + f)[1]; S("=====", f, "%.1f MB" % (len(b) / 1e6))
    if b[:4] != b"GRIB" and b.find(b"GRIB", 0, 200) < 0:
        try:
            import h5py, io
            with h5py.File(io.BytesIO(b), "r") as h: S("   NetCDF:", {k: v.shape for k, v in h.items() if hasattr(v, "shape")})
        except Exception as e: S("   nici GRIB, nici NetCDF4:", b[:4], repr(e)[:80])
        continue
    p = 0; M = collections.defaultdict(list)
    while (p := b.find(b"GRIB", p)) >= 0:
        k = int.from_bytes(b[p + 4:p + 7], "big") if b[p + 7] == 1 else int.from_bytes(b[p + 8:p + 16], "big"); i = ec.codes_new_from_message(b[p:p + k]); g = lambda q: ec.codes_get(i, q, ktype=str) if ec.codes_is_defined(i, q) else "–"; M[g("shortName"), g("indicatorOfParameter") if b[p + 7] == 1 else g("paramId"), g("typeOfLevel")].append(g("level")); ec.codes_release(i); p += k
    for k, v in M.items(): S("   ", k, v[:14])
for s in ("MOD05_L2", "MYD05_L2", "MOD07_L2", "VNPWATVAP_L2"):
    for luna in ("07", "08", "09"):
        c, b, h = ia("https://cmr.earthdata.nasa.gov/search/granules.json?" + P.urlencode({"short_name": s, "temporal": "2026-%s-01T06:00:00Z,2026-%s-%sT15:00:00Z" % (luna, luna, {"07": 31, "08": 31, "09": 30}[luna]), "bounding_box": "26.8,44.5,29.4,46.4", "page_size": 200, "day_night_flag": "day"}))
        try: E = json.loads(b)["feed"]["entry"]; S(s, luna, "granule de zi peste Galați:", h.get("CMR-Hits"), "| zile", len({e["time_start"][:10] for e in E}), "| ore UTC", dict(sorted(collections.Counter(e["time_start"][11:13] for e in E).items())), "| publicat după, ore:", sorted(round((dt.datetime.fromisoformat(e["updated"].replace("Z", "+00:00")) - dt.datetime.fromisoformat(e["time_start"].replace("Z", "+00:00"))).total_seconds() / 3600) for e in E)[len(E) // 2] if E else None)
        except Exception as e: S(s, luna, c, repr(e)[:100])
