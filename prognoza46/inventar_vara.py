"""Doar citește. Ce date autentice există pentru 01.07–30.09.2026 (și până la 11.11, cât ține radarul). python inventar_vara.py <parte> <ieșire>
   parte: rulari | opera | volume | icon | pluvio | intarzieri | artefacte. Nu calculează niciun scor de prognoză."""
import collections, concurrent.futures as cf, datetime as dt, io, json, os, re, sys, time, urllib.error, urllib.parse as P, urllib.request as U
import xml.etree.ElementTree as X
UTC = dt.timezone.utc; PARTE, IES = sys.argv[1:3]; ALES = sys.argv[3:]; os.makedirs(IES, exist_ok=True); Z0, Z1 = dt.date(2026, 7, 1), dt.date(2026, 9, 30); S = lambda *a: print("IV|", *a, flush=True)
def zile(a=Z0, b=Z1): return [a + dt.timedelta(days=k) for k in range((b - a).days + 1)]
def ia(u, t=90, n=4, h={}):
    er = None
    for k in range(n):
        try:
            with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii prognoza46 (experiment)", **h}), timeout=t) as r: return r.status, r.read()
        except urllib.error.HTTPError as e:
            er = (e.code, e.read()[:400])
            if e.code in (400, 403, 404): return er
            if e.code == 429: time.sleep(65)
        except Exception as e: er = (0, repr(e).encode()[:300])
        time.sleep(3 * (k + 1))
    return er
def lista(baza, pref, delim=""):
    """(chei, mărimi), prefixe comune; None dacă listarea nu merge"""
    K, F, tok = [], [], None
    while True:
        s, b = ia(baza + "?list-type=2&max-keys=1000&prefix=" + P.quote(pref) + ("&delimiter=" + P.quote(delim, safe="") if delim else "") + ("&continuation-token=" + P.quote(tok, safe="") if tok else ""))
        if s != 200: return None, (s, b[:200])
        r = X.fromstring(b); n = r.tag[:r.tag.index("}") + 1] if "}" in r.tag else ""
        K += [(c.find(n + "Key").text, int(c.find(n + "Size").text)) for c in r.iter(n + "Contents")]; F += [c.find(n + "Prefix").text for c in r.iter(n + "CommonPrefixes")]; t = r.find(n + "NextContinuationToken"); tok = t.text if t is not None else None
        if not tok: return K, F
OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"
def rulari():
    NIV = (925, 850, 700, 500); V = ["precipitation", "showers", "snowfall", "temperature_2m", "relative_humidity_2m", "pressure_msl", "cloud_cover", "cloud_cover_low", "cloud_cover_mid", "cloud_cover_high", "cape", "convective_inhibition", "total_column_integrated_water_vapour", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m"] + ["%s_%dhPa" % (v, l) for v in ("temperature", "relative_humidity", "wind_speed", "wind_direction") for l in NIV] + ["vertical_velocity_%dhPa" % l for l in NIV[1:]]
    O = {}; un = 0.; cost = max(1, len(V) / 10)
    for m in ALES or ("ecmwf_ifs", "icon_eu", "chmi_aladin_central_europe_2km"):
        st = collections.Counter(); goale = collections.Counter(); lipsa = []; coord = collections.Counter()
        for z in zile():
            for h in (0, 6, 12, 18):
                r = "%sT%02d:00" % (z, h); s, b = ia("https://single-runs-api.open-meteo.com/v1/forecast?latitude=45.43&longitude=28.05&run=%s&hourly=%s&models=%s&forecast_hours=49&cell_selection=nearest&elevation=nan&timezone=GMT&timeformat=unixtime" % (P.quote(r), ",".join(V), m)); un += cost; time.sleep(.55)
                if s != 200: st[s] += 1; lipsa.append((r, s, b[:90].decode("utf8", "replace"))); continue
                j = json.loads(b); q = j["hourly"]; t0 = int(dt.datetime(z.year, z.month, z.day, h, tzinfo=UTC).timestamp()); p = [x for t, x in zip(q["time"], q["precipitation"]) if 1 <= (t - t0) // 3600 <= 48]; n = sum(x is not None for x in p); coord[(j["latitude"], j["longitude"], j.get("elevation"))] += 1
                st["complet 48 h" if n == 48 else "parțial" if n else "fără ploaie"] += 1; n == 48 or lipsa.append((r, n)); [goale.update([v]) for v in V if n and not any(x is not None for x in q[v])]; O["%s %s" % (m, r)] = {"time0": q["time"][0], **{v: q[v] for v in V}}
        S("RULĂRI", m, dict(st), "din", 4 * len(zile()), "| punctul modelului", dict(coord)); S("   lipsuri:", lipsa[:40], "total", len(lipsa)); S("   predictori absenți (rulări fără nicio valoare):", dict(goale)); pe = collections.Counter(r[0][:7] for r in lipsa); S("   lipsuri pe luni", dict(pe))
        json.dump(O, open(IES + "/galati_rulari.json", "w"))       # se păstrează după fiecare model
    json.dump(O, open(IES + "/galati_rulari.json", "w")); S("unități API consumate, estimat: %.0f" % un, "| fișier MB %.1f" % (os.path.getsize(IES + "/galati_rulari.json") / 1e6))
    for m in ("ecmwf_ifs", "ecmwf_ifs025"):
        s, b = ia("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&run=2026-07-15T00:00&hourly=precipitation&models=%s&forecast_hours=2&cell_selection=nearest&elevation=nan" % (",".join("45.43" for _ in range(12)), ",".join("%.2f" % (28 + .05 * k) for k in range(12)), m)); j = json.loads(b) if s == 200 else []; S("rezoluția", m, "longitudini distincte pe 0,55°:", sorted({x["longitude"] for x in j}))
def opera():
    def zi(z):
        K, F = lista(OP, z.strftime("%Y/%m/%d/OPERA/COMP/"))
        if K is None: return z, None, F
        c, m = collections.Counter(), collections.Counter()
        for k, s in K:
            q = re.search(r"@0@([A-Z]+)\.h5", P.unquote(k)); c[q[1] if q else "alt"] += 1; m[q[1] if q else "alt"] += s
        return z, c, m
    T = collections.Counter(); M = collections.Counter(); R = {}
    with cf.ThreadPoolExecutor(6) as ex:
        for z, c, m in ex.map(zi, zile(Z0, dt.date(2026, 11, 13))):
            if c is None: S("listare imposibilă", z, m); continue
            R[str(z)] = dict(c); z <= Z1 and (T.update(c), M.update(m)); 
    json.dump(R, open(IES + "/opera_comp.json", "w"), indent=0); n = len(zile()); S("OPERA COMP, iul–sep:", {k: "%d fișiere, %.1f/zi, %.1f GB" % (v, v / n, M[k] / 1e9) for k, v in T.items()})
    mx = {k: max(d.get(k, 0) for d in R.values()) for k in T}
    for k in ("ACRR", "RATE", "DBZH"): S("  ", k, "maxim pe zi", mx.get(k), "| zile iul–sep incomplete:", {z[5:]: d.get(k, 0) for z, d in R.items() if z <= "2026-09-30" and d.get(k, 0) < mx.get(k, 0)}); S("     ultimele zile:", {z[5:]: d.get(k, 0) for z, d in list(R.items())[-4:]})
def volume():
    s, F = lista(OP, "2026/07/15/RO/", "/"); S("RO, dosare:", F, len(s or [])); T = {}
    def zi(z):
        K, F = lista(OP, z.strftime("%Y/%m/%d/RO/"))
        if K is None: return z, None, F
        c, m = collections.Counter(), collections.Counter()
        for k, b in K: q = P.unquote(k).split("/"); a = "/".join(q[4:-1]); c[a] += 1; m[a] += b
        return z, c, m
    A, B = collections.defaultdict(dict), collections.Counter()
    with cf.ThreadPoolExecutor(6) as ex:
        for z, c, m in ex.map(zi, zile(Z0, dt.date(2026, 11, 13))):
            if c is None: S("listare imposibilă", z, m); continue
            for k, v in c.items(): A[k][str(z)] = v; B[k] += m[k] if z <= Z1 else 0
    json.dump(A, open(IES + "/volume_ro.json", "w"), indent=0)
    for k, d in sorted(A.items()): v = [d.get(str(z), 0) for z in zile()]; S("VOLUME", k, "iul–sep: %d fișiere, zile cu date %d/92, median/zi %d, maxim/zi %d, %.1f GB | prima %s, ultima %s" % (sum(v), sum(x > 0 for x in v), sorted(v)[46], max(v), B[k] / 1e9, min(d), max(d)))
    K, _ = lista(OP, "2026/07/15/RO/"); S("exemple:", [(P.unquote(k), s) for k, s in (K or [])[:4]])
def icon():
    for B, pr in (("https://data.source.coop/dynamical/", "dwd-icon-grib/icon-eu/regular-lat-lon/"), ("https://us-west-2.opendata.source.coop.s3.amazonaws.com/", "dynamical/dwd-icon-grib/icon-eu/regular-lat-lon/"), ("https://s3.us-west-2.amazonaws.com/us-west-2.opendata.source.coop/", "dynamical/dwd-icon-grib/icon-eu/regular-lat-lon/")):
        K, F = lista(B, pr, "/"); S("ICON", B, None if K is None else len(K), F[:3] if K is not None else F, "…", F[-3:] if K is not None else "")
        if K is None or not F: continue
        R = [f for f in F if re.search(r"2026-?0[789]", f)]; S("rulări iul–sep:", len(R)); K2, F2 = lista(B, R[len(R) // 2], "/"); S("o rulare:", R[len(R) // 2], len(K2), F2[:200])
        def una(f): k, q = lista(B, f, "/"); return f, None if k is None else sorted(x[len(f):].strip("/") for x in q), 0 if k is None else len(k)
        C = collections.Counter(); G = {}
        with cf.ThreadPoolExecutor(8) as ex:
            for f, v, n in ex.map(una, R): G[f] = v; C.update(v or [])
        S("variabile și în câte rulări:", dict(C)); json.dump(G, open(IES + "/icon_eu.json", "w")); Q = F2 or []
        t = 0
        for v in Q: k, _ = lista(B, v); t += sum(s for _, s in k); S("   ", v[len(R[len(R) // 2]):], len(k), "fișiere, %.1f MB" % (sum(s for _, s in k) / 1e6), k[0][0].split("/")[-1] if k else "")
        S("o rulare întreagă: %.2f GB" % (t / 1e9)); break
def pluvio():
    import pandas as pd
    B = "https://www.ncei.noaa.gov/oa/global-historical-climatology-network/"; K, _ = lista(B, "hourly/access/by-year/2026/parquet/GHCNh_RO"); S("GHCNh RO, fișiere:", len(K)); T = []
    for k, _ in K:
        s, b = ia(B + k); d = pd.read_parquet(io.BytesIO(b)); d["t"] = pd.to_datetime(d.DATE); d = d[(d.t >= "2026-07-01") & (d.t < "2026-10-01")]; c = [x for x in d.columns if x.startswith("precipitation")]
        if not T: S("coloane:", c)
        r = pd.to_numeric(d.precipitation, errors="coerce"); q = r.notna() & (d.t.dt.minute == 0); o = d[q].drop_duplicates("t"); T.append((k.split("_")[-1][:-8], float(d.LATITUDE.iloc[0]) if len(d) else 0, float(d.LONGITUDE.iloc[0]) if len(d) else 0, len(o), int((o.t.dt.hour % 6 != 0).sum()), int((pd.to_numeric(o.precipitation, errors="coerce") >= .5).sum())))
    json.dump(T, open(IES + "/ghcnh.json", "w")); n = 92 * 24; S("stații cu ≥ 90%% din ore: %d; ≥ 50%%: %d; cu orice raport: %d" % (sum(x[3] >= .9 * n for x in T), sum(x[3] >= .5 * n for x in T), sum(x[3] > 0 for x in T))); S("în 100 km de Galați:", [(x[0], x[3], "ore ploioase %d" % x[5]) for x in T if x[3] and ((x[1] - 45.43) * 111) ** 2 + ((x[2] - 28.05) * 78) ** 2 < 1e4])
    for u in ("https://opendata.geo.meteoromania.ro/data/stations/by_year/2026.csv",):
        s, b = ia(u, 180); L = b.decode("utf8", "replace").splitlines(); h = L[0].split(","); D = collections.Counter(); ok = collections.Counter()
        for l in L[1:]:
            a = l.split(",")
            if len(a) >= len(h) and "2026-07-01" <= a[h.index("date")][:10] <= "2026-09-30": D[a[h.index("date")][:10]] += 1; ok[a[h.index("date")][:10]] += a[h.index("qc")].strip() == "0" and a[h.index("r")] not in ("", "-999", "-999.0")
        S("ANM, totaluri zilnice validate: zile", len(ok), "stații pe zi", min(ok.values(), default=0), "–", max(ok.values(), default=0), "| ultima zi din fișier", max((l.split(",")[h.index("date")] for l in L[1:] if len(l.split(",")) >= len(h)), default=""))
def intarzieri():
    B = "https://openmeteo.s3.amazonaws.com/"; az = dt.datetime.now(UTC).date()
    for m in ("ecmwf_ifs", "ecmwf_ifs025", "dwd_icon_eu", "chmi_aladin_central_europe_2km"):
        E = collections.defaultdict(list); prima = None
        def una(a):
            z, h = a; s, b = ia(B + "data_run/%s/%s/%02d00Z/meta.json" % (m, z.strftime("%Y/%m/%d"), h)); return z, h, json.loads(b) if s == 200 else None
        with cf.ThreadPoolExecutor(12) as ex:
            for z, h, j in ex.map(una, [(z, h) for z in zile(az - dt.timedelta(days=95), az - dt.timedelta(days=1)) for h in (0, 6, 12, 18)]):
                if j: prima = prima or z; c = str(j["created_at"]); c = dt.datetime.fromtimestamp(float(c), UTC) if re.fullmatch(r"[\d.]+", c) else dt.datetime.fromisoformat(c.replace("Z", "+00:00")); E[h].append((c.replace(tzinfo=c.tzinfo or UTC) - dt.datetime(z.year, z.month, z.day, h, tzinfo=UTC)).total_seconds() / 3600)
        S("APARIȚIE la Open-Meteo", m, "prima rulare păstrată", prima)
        for h, v in sorted(E.items()): v.sort(); S("   rularea %02d: n %d, median %.2f h, P90 %.2f, P95 %.2f, maxim %.2f" % (h, len(v), v[len(v) // 2], v[int(.9 * (len(v) - 1))], v[int(.95 * (len(v) - 1))], v[-1]))
        if prima:
            K, F = lista(B, "data_run/%s/%s/0000Z/" % (m, (az - dt.timedelta(days=2)).strftime("%Y/%m/%d"))); K and S("   o rulare: %d fișiere, %.2f GB; precipitation %.1f MB" % (len(K), sum(s for _, s in K) / 1e9, sum(s for k, s in K if k.endswith("/precipitation.om")) / 1e6), sorted(k.split("/")[-1][:-3] for k, _ in K)[:120])
def artefacte():
    H = {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"}; R = "https://api.github.com/repos/Ionutbordeianu/"
    for d in ("harti-observatii", "harti-meteo", "nowcast-proba"):
        s, b = ia(R + d, h=H); j = json.loads(b) if s == 200 else {}; S("depozit", d, s, "creat", j.get("created_at"), "KB", j.get("size")); C = collections.defaultdict(list); p = 1
        while s == 200:
            s2, b = ia(R + d + "/actions/artifacts?per_page=100&page=%d" % p, h=H); A = json.loads(b)["artifacts"] if s2 == 200 else []
            for a in A: a["expired"] or C[re.sub(r"\d+", "#", a["name"])].append((a["created_at"][:10], a["size_in_bytes"]))
            if len(A) < 100: break
            p += 1
        for k, v in sorted(C.items()): S("  ", k, len(v), min(v)[0], "…", max(v)[0], "%.2f GB" % (sum(x[1] for x in v) / 1e9))
        s, b = ia(R + d + "/commits?sha=gh-pages&per_page=1", h=H); S("   gh-pages, cod", s)
    for u in ("https://opendata.geo.meteoromania.ro/nwp/alaro4/", "https://ionutbordeianu.github.io/harti-meteo/data/runs.js"): s, b = ia(u); t = b.decode("utf8", "replace"); S("ALARO", u, s, sorted(set(re.findall(r"2026\d{6}", t)))[:12])
def viteza():
    B = "https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&run=%sT00:00&hourly=%s&models=%s&forecast_hours=49&cell_selection=nearest&elevation=nan&timezone=GMT&timeformat=unixtime"
    for z in ("2026-07-15", "2026-08-15", "2026-09-15"):
        for m in ("ecmwf_ifs", "icon_eu", "chmi_aladin_central_europe_2km"):
            for np_, v in ((1, "precipitation"), (1, "precipitation,showers,cape,convective_inhibition,cloud_cover_low,relative_humidity_2m,wind_speed_10m,wind_direction_10m"), (1, "relative_humidity_700hPa,vertical_velocity_700hPa,wind_speed_850hPa"), (20, "precipitation")):
                t = time.time()
                try:
                    with U.urlopen(B % (",".join("%.2f" % (45.43 + .05 * k) for k in range(np_)), ",".join("28.05" for _ in range(np_)), z, v, m), timeout=120) as r: b = r.read(); c = r.status
                except urllib.error.HTTPError as e: c, b = e.code, e.read()
                except Exception as e: c, b = 0, repr(e).encode()
                j = json.loads(b) if c == 200 else None; j = j[0] if isinstance(j, list) else j
                S("VITEZA", z, m, "puncte", np_, "var", v.count(",") + 1, "cod", c, "%.1f s" % (time.time() - t), b[:160] if c != 200 else {k: sum(x is not None for x in w) for k, w in j["hourly"].items() if k != "time"})
{f.__name__: f for f in (viteza, rulari, opera, volume, icon, pluvio, intarzieri, artefacte)}[PARTE]()
