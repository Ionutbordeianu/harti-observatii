"""ECMWF 9 km (grila nativă, `ecmwf_ifs`) și ALADIN CHMI la 81 de puncte, 100 km în jurul Galațiului: 00, 06, 12, 18 UTC, +0…+42 h, manifest pe câmp, termen și punct.
   aduna_puncte2.py MODEL PRIMA_ZI ZILE DIR. Un punct cu cel mult 10 parametri = o unitate; se oprește la P46_UNITATI. Nimic nu se completează."""
import datetime as dt, hashlib, json, math, os, sys, time, urllib.error, urllib.request as U
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import reguli as p
PCT = [(round(45.43 + 20 * j / 110.6, 4), round(28.05 + 20 * i / 78.1, 4)) for j in range(-5, 6) for i in range(-5, 6) if math.hypot(20 * i, 20 * j) <= 100]; ORE = p.ORIZONT + 1
M = {"ecmwf_ifs": ("ecmwf_ifs", ["precipitation", "showers", "cape", "convective_inhibition", "total_column_integrated_water_vapour", "cloud_cover_low", "cloud_cover_mid", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m"]),
     "aladin_chmi": ("chmi_aladin_central_europe_2km", ["precipitation", "cape", "relative_humidity_700hPa", "vertical_velocity_700hPa", "relative_humidity_2m", "cloud_cover_low", "cloud_cover_mid", "wind_speed_10m", "wind_direction_10m"])}
UN = {"precipitation": "mm", "showers": "mm", "cape": "J/kg", "convective_inhibition": "J/kg", "total_column_integrated_water_vapour": "kg/m²", "cloud_cover_low": "%", "cloud_cover_mid": "%", "relative_humidity_2m": "%", "relative_humidity_700hPa": "%", "vertical_velocity_700hPa": "m/s", "wind_speed_10m": "m/s", "wind_direction_10m": "°"}
LIM = {"precipitation": (0, 200), "showers": (0, 200), "cape": (0, 12000), "relative_humidity_2m": (0, 110), "relative_humidity_700hPa": (0, 130), "cloud_cover_low": (0, 100), "cloud_cover_mid": (0, 100), "wind_speed_10m": (0, 80), "wind_direction_10m": (0, 360)}
CUMUL = ("precipitation", "showers")                         # suma orei care se încheie la termen; la +0 nu există


def valideaza(j, r, V):
    """lista răspunsurilor → manifestul: pentru fiecare variabilă, numărul de valori așteptate și lipsa pe (punct, termen). ValueError dacă structura nu este cea cerută"""
    j = [j] if isinstance(j, dict) else j; t0 = int(r.timestamp())
    if len(j) != len(PCT): raise ValueError("%d puncte din %d" % (len(j), len(PCT)))
    man = {}
    for x in j:
        if x["hourly"]["time"] != [t0 + 3600 * h for h in range(ORE)]: raise ValueError("alte termene decât +0…+%d h ale rulării" % (ORE - 1))
        for v in V:
            if x["hourly_units"][v] != UN[v]: raise ValueError("%s în %s, nu în %s" % (v, x["hourly_units"][v], UN[v]))
    for v in V:
        lip, rau = [], []
        for k, x in enumerate(j):
            for h, y in enumerate(x["hourly"][v]):
                if h == 0 and v in CUMUL: continue
                if y is None: lip.append((k, h))
                elif v in LIM and not LIM[v][0] <= y <= LIM[v][1]: rau.append((k, h, y)); x["hourly"][v][h] = None
        n = len(PCT) * (ORE - (v in CUMUL)); man[v] = {"asteptate": n, "valide": n - len(lip) - len(rau), "lipsa": len(lip), "termene_lipsa": sorted({h for _, h in lip}), "puncte_lipsa": sorted({k for k, _ in lip})[:90], "nevalide": rau[:20], "numar_nevalide": len(rau)}
    return j, man


def main():
    nume, Z0, N, D = sys.argv[1], dt.date.fromisoformat(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; cod, V = M[nume]; os.makedirs(D, exist_ok=True); MAX = int(os.environ["P46_UNITATI"]); un = 0; st = {}; t00 = time.time()
    for k in range(4 * N):
        r = dt.datetime(Z0.year, Z0.month, Z0.day, tzinfo=p.UTC) + 6 * k * p.H; e = r.strftime("%Y%m%d%H"); j = None; er = ""
        if un + len(PCT) > MAX or time.time() - t00 > 9000: st[e] = "neîncercat"; continue
        u = "https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&run=%s&hourly=%s&models=%s&forecast_hours=%d&cell_selection=nearest&wind_speed_unit=ms&timezone=GMT&timeformat=unixtime" % (",".join(str(a) for a, _ in PCT), ",".join(str(b) for _, b in PCT), ",".join("nan" for _ in PCT), r.strftime("%Y-%m-%dT%H:%M"), ",".join(V), cod, ORE)
        for n in range(4):
            if un + len(PCT) > MAX: break
            try:
                un += len(PCT)                              # fiecare încercare se socotește, și cea nereușită
                with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii prognoza46 (experiment)"}), timeout=90) as x: b = x.read()
                j, man = valideaza(json.loads(b), r, V); break
            except urllib.error.HTTPError as x: er = "%d %s" % (x.code, x.read()[:120].decode("utf8", "replace")); time.sleep(65 if x.code == 429 else 3)
            except Exception as x: er = "%s: %s" % (type(x).__name__, str(x)[:80]); j = None; time.sleep(4)
            if er.startswith("400"): break
        if j is None: st[e] = "lipsă: " + er; print("P2|", nume, e, st[e], flush=True); continue
        json.dump({"model": nume, "rezolutie": p.REZOLUTIE[nume], "cod": cod, "run_time": r.isoformat(), "first_available_at": p.disponibila_de(nume, r).isoformat(), "sha256_raspuns": hashlib.sha256(b).hexdigest(), "pct": PCT, "punct_model": [(x["latitude"], x["longitude"], x.get("elevation")) for x in j], "manifest": man, "ore": list(range(ORE)), **{v: [x["hourly"][v] for x in j] for v in V}}, open("%s/p2_%s_%s.json" % (D, nume, e), "w"), separators=(",", ":"))
        q = man["precipitation"]; st[e] = "ploaie completă" if q["valide"] == q["asteptate"] else "ploaie %d/%d" % (q["valide"], q["asteptate"]); alte = {v: m["asteptate"] - m["valide"] for v, m in man.items() if m["valide"] != m["asteptate"]}
        if alte: print("P2|", nume, e, "goluri:", alte, "termene:", {v: man[v]["termene_lipsa"][:6] for v in alte}, flush=True)
        time.sleep(6)
    json.dump(st, open("%s/stare_%s_%s.json" % (D, nume, Z0), "w"), indent=0); c = {}; [c.__setitem__(x.split(":")[0], c.get(x.split(":")[0], 0) + 1) for x in st.values()]; print("P2T|", nume, Z0, "zile", N, c, "unități", un, "%.0f s" % (time.time() - t00))


if __name__ == "__main__": main()
