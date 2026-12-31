"""Rulări individuale la punctele din jurul Galațiului (rețea de 20 km, 100 km), Open-Meteo single-runs. aduna_puncte.py MODEL PRIMA_ZI ZILE DIR. Numai 00 și 12 UTC.
   Costul se numără (un punct = o unitate, cu cel mult 10 parametri) și colectarea se oprește la P46_UNITATI. Nimic nu se completează: rularea lipsă se notează."""
import datetime as dt, json, math, os, sys, time, urllib.error, urllib.request as U
M, Z0, N, D = sys.argv[1], dt.date.fromisoformat(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; os.makedirs(D, exist_ok=True); LIM = int(os.environ.get("P46_UNITATI", "3500")); UTC = dt.timezone.utc
PCT = [(round(45.43 + 20 * j / 110.6, 4), round(28.05 + 20 * i / 78.1, 4)) for j in range(-5, 6) for i in range(-5, 6) if math.hypot(20 * i, 20 * j) <= 100]
V = {"ecmwf_ifs": ["precipitation", "showers", "cape", "convective_inhibition", "total_column_integrated_water_vapour", "cloud_cover_low", "cloud_cover_mid", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m"],
     "chmi_aladin_central_europe_2km": ["precipitation", "cape", "relative_humidity_700hPa", "vertical_velocity_700hPa", "relative_humidity_2m", "cloud_cover_low", "cloud_cover_mid", "wind_speed_10m", "wind_direction_10m"]}[M]
un = 0; st = {}; t00 = time.time(); print("PP|", M, "puncte", len(PCT), "parametri", len(V), "limita de unități", LIM, flush=True)
for k in range(2 * N):
    r = dt.datetime(Z0.year, Z0.month, Z0.day, tzinfo=UTC) + dt.timedelta(hours=12 * k); f = "%s/%s_%s.json" % (D, M, r.strftime("%Y%m%d%H"))
    if un + len(PCT) > LIM or time.time() - t00 > 5000: st[r.strftime("%Y%m%d%H")] = "neîncercat"; continue
    u = "https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&run=%s&hourly=%s&models=%s&forecast_hours=31&cell_selection=nearest&timezone=GMT&timeformat=unixtime" % (",".join(str(a) for a, _ in PCT), ",".join(str(b) for _, b in PCT), ",".join("nan" for _ in PCT), r.strftime("%Y-%m-%dT%H:%M"), ",".join(V), M); er = None
    for n in range(5):
        try:
            with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii prognoza46 (experiment)"}), timeout=60) as x: j = json.loads(x.read()); un += len(PCT); break
        except urllib.error.HTTPError as e: er = "%d %s" % (e.code, e.read()[:120].decode("utf8", "replace")); j = None; un += len(PCT) if e.code == 200 else 0; time.sleep(65 if e.code == 429 else 3)
        except Exception as e: er = type(e).__name__; j = None; time.sleep(4)
        if er and er.startswith("400"): break
    if j is None: st[r.strftime("%Y%m%d%H")] = er; continue
    t0 = int(r.timestamp()); assert len(j) == len(PCT) and all(x["hourly"]["time"][0] == t0 for x in j), "altă oră de început"
    json.dump({"model": M, "run": r.strftime("%Y%m%d%H"), "ore": [(t - t0) // 3600 for t in j[0]["hourly"]["time"]], "pct": PCT, "punct_model": [(x["latitude"], x["longitude"], x.get("elevation")) for x in j], "unitati": j[0]["hourly_units"], **{v: [x["hourly"][v] for x in j] for v in V}}, open(f, "w"), separators=(",", ":"))
    p = [y for x in j for y in x["hourly"]["precipitation"][1:]]; st[r.strftime("%Y%m%d%H")] = "complet" if all(y is not None for y in p) else "parțial %d/%d" % (sum(y is not None for y in p), len(p)); time.sleep(8)
json.dump(st, open("%s/stare_%s_%s.json" % (D, M, Z0), "w"), indent=0); c = {}; [c.__setitem__(v.split()[0], c.get(v.split()[0], 0) + 1) for v in st.values()]; print("PP|", M, Z0, "zile", N, c, "unități", un, "| probleme:", {k: v for k, v in st.items() if v != "complet"} or "niciuna", "%.0f s" % (time.time() - t00))
