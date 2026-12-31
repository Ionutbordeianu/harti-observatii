"""Rulările individuale ale modelelor (Open-Meteo, arhiva publică AWS „data_run”, reținere 90 de zile), numai fereastra României, pașii 0–42 h.
   aduna_model.py MODEL K N DIR. Un npz pe rulare, cu ora reală a disponibilității (created_at)."""
import concurrent.futures as cf, datetime as dt, json, os, sys, tempfile, time
import numpy as np, omfiles
from comun import UTC, ZI0, ZI1, ia, zile
M, K, N, D = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; os.makedirs(D, exist_ok=True)
pl = lambda s, l: [f"{s}_{x}hPa" for x in l]
VAR = {"ecmwf_ifs025": ["precipitation", "showers", "snowfall_water_equivalent", "cape", "total_column_integrated_water_vapour", "temperature_2m", "relative_humidity_2m", "pressure_msl", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high",
                        "wind_u_component_10m", "wind_v_component_10m"] + pl("relative_humidity", (500, 700, 850)) + pl("vertical_velocity", (500, 700, 850)) + pl("temperature", (500, 700, 850)) + pl("wind_u_component", (500, 700, 850)) + pl("wind_v_component", (500, 700, 850)),
       "dwd_icon_eu": ["precipitation", "showers", "cape", "convective_inhibition", "convective_cloud_top", "relative_humidity_2m", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "wind_u_component_10m", "wind_v_component_10m"]
                      + pl("relative_humidity", (700, 850)) + pl("temperature", (500, 850)) + pl("wind_u_component", (700, 850)) + pl("wind_v_component", (700, 850)),
       "chmi_aladin_central_europe_2km": ["precipitation", "cape", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high"] + pl("relative_humidity", (700, 850)) + pl("vertical_velocity", (700, 850)) + pl("wind_u_component", (850,)) + pl("wind_v_component", (850,))}[M]
LA, LO = (42.25, 49.25), (18.0, 32.0)


def grila(sh):
    """ferestrele de rând / coloană și coordonatele punctelor (rândul 0 = sud, ca în .om)"""
    if M.startswith("chmi"):
        import pyproj                        # conica conformă a modelului; colțurile din BBOX-ul fișierului
        T = pyproj.Transformer.from_crs("EPSG:4326", "+proj=lcc +lat_0=46.244 +lon_0=17 +lat_1=46.244 +lat_2=46.244 +R=6371229 +units=m", always_xy=True)
        return T
    if M == "ecmwf_ifs025": la = -90 + 0.25 * np.arange(721); lo = -180 + 0.25 * np.arange(1440)
    else: la = 29.5 + 0.0625 * np.arange(sh[0]); lo = -23.5 + 0.0625 * np.arange(sh[1])
    y = np.where((la >= LA[0]) & (la <= LA[1]))[0]; x = np.where((lo >= LO[0]) & (lo <= LO[1]))[0]
    return slice(y[0], y[-1] + 1), slice(x[0], x[-1] + 1), la[y], lo[x]


def camp(a):
    run, v = a
    for k in range(4):
        try:
            c, b = ia(f"https://openmeteo.s3.amazonaws.com/data_run/{M}/{run:%Y/%m/%d/%H%M}Z/{v}.om", 180)      # fișierul întreg: blocurile sunt pe un singur rând, citirea parțială cere zeci de mii de cereri
            if c == 404: return v, None, "lipsă"
            if c != 200: raise OSError(c)
            tmp = tempfile.NamedTemporaryFile(suffix=".om"); tmp.write(b); tmp.flush(); r = omfiles.OmFileReader.from_path(tmp.name); nt = 15 if M == "ecmwf_ifs025" else 43
            if M.startswith("chmi"): ys, xs = slice(ACH[0], ACH[1]), slice(ACH[2], ACH[3])
            else: ys, xs, _, _ = grila(r.shape)
            o = r[ys, xs, 0:min(nt, r.shape[2])]; return v, np.asarray(o, np.float32), r.shape
        except Exception as e: er = repr(e)[:120]; time.sleep(2 * (k + 1))
    return v, None, er


ACH = (150, 640, 500, 1053)                  # fereastra ALADIN: larg peste România; coordonatele exacte se rezolvă în comun_model.py și se verifică în teste
runs = [dt.datetime(z.year, z.month, z.day, h, tzinfo=UTC) for i, z in enumerate(zile(ZI0 - dt.timedelta(days=1), ZI1)) if i % N == K for h in (0, 6, 12, 18)]
for run in runs:
    s, b = ia(f"https://openmeteo.s3.amazonaws.com/data_run/{M}/{run:%Y/%m/%d/%H%M}Z/meta.json")
    if s != 200: print("MD|", M, run, "LIPSĂ rulare", s, flush=True); continue
    me = json.loads(b); o = {}; L = []; t0 = time.time()
    with cf.ThreadPoolExecutor(6) as ex:
        for v, a, sh in ex.map(camp, [(run, v) for v in VAR]):
            if a is None: L.append([v, str(sh)]); continue
            if M.startswith("chmi") and v != "precipitation": a = a[::2, ::2]
            o[v] = a.astype(np.float16) if np.nanmax(np.abs(a)) < 6e4 and v != "pressure_msl" else a; SH = sh
    np.savez_compressed(f"{D}/{M}_{run:%Y%m%d%H}.npz", creat=me["created_at"], pas=me["temporal_resolution_seconds"], timpi=np.array(me["valid_times"][:43]), forma=np.array(SH[:2]), lipsa=json.dumps(L), **o)
    p = o.get("precipitation"); print("MD|", M, f"{run:%m%d%H}", "creat", me["created_at"], "%.0f s" % (time.time() - t0), "lipsă", L, None if p is None else (p.shape, "NaN %.3f" % float(np.isnan(p[..., 1:]).mean()), "max", float(np.nanmax(p))), flush=True)
