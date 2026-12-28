"""Sondarea directă a surselor de modele cerute pe 28.12.2026. Doar citește; fără cont."""
import json, re, urllib.request as U, urllib.error, datetime as dt, sys
def ia(u, n=400000, h={}):
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0 harti-observatii", **h}), timeout=45) as r: return r.status, r.read(n).decode("utf8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, e.read(300).decode("utf8", "replace"), {}
    except Exception as e: return type(e).__name__, str(e)[:150], {}
S = lambda *a: print("MO|", *a, flush=True)
def dirl(u, k=40):
    s, t, _ = ia(u); L = [x for x in re.findall(r'href="([^"?]+)"', t) if not x.startswith(("/", "http", "..", "#"))]; S(u, s, len(L), L[:k], ("… " + str(L[-4:])) if len(L) > k else "" if L else t[:200].replace("\n", " ")); return L
D = dt.datetime.now(dt.timezone.utc)
S("==== ECMWF"); Z = [(D - dt.timedelta(days=d)).strftime("%Y%m%d") for d in range(0, 4)]
dirl("https://data.ecmwf.int/forecasts/")
for z in Z[:2]: dirl(f"https://data.ecmwf.int/forecasts/{z}/"); dirl(f"https://data.ecmwf.int/forecasts/{z}/12z/"); dirl(f"https://data.ecmwf.int/forecasts/{z}/00z/ifs/")
idx = {}
for g in ("0p25", "0p1", "0p10"):
    L = dirl(f"https://data.ecmwf.int/forecasts/{Z[1]}/00z/ifs/{g}/"); 
    for q in L[:4]:
        F = dirl(f"https://data.ecmwf.int/forecasts/{Z[1]}/00z/ifs/{g}/{q}", 6)
        T = sorted({int(m) for x in F for m in re.findall(r"-(\d+)h-oper-fc", x)}); S("   pași", g, q, T)
        f = [x for x in F if re.search(r"-6h-oper-fc\.index", x)]
        if f:
            s, t, _ = ia(f"https://data.ecmwf.int/forecasts/{Z[1]}/00z/ifs/{g}/{q}{f[0]}", 4000000); R = [json.loads(l) for l in t.splitlines() if l.startswith("{")]; idx[g] = R
            S("   index", g, len(R), "mesaje, total MB %.1f" % (sum(x["_length"] for x in R) / 1e6)); S("   sol", g, sorted({x["param"] for x in R if x["levtype"] == "sfc"})); S("   niveluri", g, {x: sorted({y["param"] for y in R if y["levtype"] == x}) for x in {y["levtype"] for y in R}}, sorted({int(x["levelist"]) for x in R if x.get("levtype") == "pl"}))
            s, _, h = ia(f"https://data.ecmwf.int/forecasts/{Z[1]}/00z/ifs/{g}/{q}{f[0]}", 10); S("   publicat", g, h.get("Last-Modified"))
S("==== portal ECMWF / ICON / ALADIN folosit")
for r in ("harti-ecmwf", "harti-icon", "harti-aladin"):
    for f in ("data/runs.js", "data/meta.js", "data/meta.json", "runs.js", "index.html"):
        s, t, h = ia(f"https://ionutbordeianu.github.io/{r}/{f}"); S(r, f, s, h.get("Last-Modified"), t[:500].replace("\n", " ") if f != "index.html" else [x[:200] for x in re.findall(r"[^<>\n]*(?:9 km|0,25|0\.25|open-?meteo|Open-Meteo|km)[^<>\n]*", t)][:14])
S("==== Open-Meteo ECMWF")
for m in ("ecmwf_ifs", "ecmwf_ifs025", "chmi_aladin_central_europe_2km"): s, t, _ = ia(f"https://api.open-meteo.com/data/{m}/static/meta.json"); S(m, s, t[:900])
S("==== HungaroMet"); dirl("https://odp.met.hu/weather/nwp/")
for q in dirl("https://odp.met.hu/weather/nwp/"):
    if q.endswith("/"): L = dirl("https://odp.met.hu/weather/nwp/" + q, 14); [dirl("https://odp.met.hu/weather/nwp/" + q + x, 10) for x in L if x.endswith("/")][:3]
for u in ("https://odp.met.hu/ALADIN/", "https://odp.met.hu/weather/nwp/ALADIN/"): dirl(u)
S("==== ANM")
for u in ("https://opendata.geo.meteoromania.ro/", "https://opendata.geo.meteoromania.ro/nwp/", "https://opendata.geo.meteoromania.ro/nwp/alaro4/", "https://opendata.geo.meteoromania.ro/nwp/alaro6/", "https://opendata.geo.meteoromania.ro/nwp/aladin/", "https://opendata.meteoromania.ro/", "https://opendata.meteoromania.ro/nwp/", "https://www.meteoromania.ro/anm2/open-data/", "https://www.meteoromania.ro/vremea/prognoza-numerica/", "https://data.gov.ro/api/3/action/package_search?q=aladin", "https://data.gov.ro/api/3/action/package_search?q=meteorologie"): dirl(u, 20)
S("==== BOLAM / MOLOCH")
for u in ("https://www.isac.cnr.it/dinamica/projects/forecasts/", "https://www.isac.cnr.it/dinamica/projects/forecasts/bolam/", "https://www.isac.cnr.it/dinamica/projects/forecast_dpc/bolam_en.htm", "https://dati.agenziaitaliameteo.it/api/3/action/package_search?q=moloch", "https://dati.agenziaitaliameteo.it/api/3/action/package_list", "https://meteohub.agenziaitaliameteo.it/api/datasets", "https://meteohub.agenziaitaliameteo.it/api/open-data", "https://meteohub.agenziaitaliameteo.it/nwp/", "https://meteohub.agenziaitaliameteo.it/app/license", "https://www.isprambiente.gov.it/pre_meteo_eng/"):
    s, t, _ = ia(u); S(u, s, len(t)); 
    if t[:1] in "[{":
        try:
            j = json.loads(t)
            for d in (j if isinstance(j, list) else (j.get("result") or {}).get("results") or j.get("datasets") or [j]) if not isinstance(j.get("result") if isinstance(j, dict) else None, list) else [j["result"]]: S("   ", json.dumps(d, ensure_ascii=False)[:700])
        except Exception as e: S("   ", repr(e), t[:400])
    else: S("   ", re.sub(r"<[^>]+>|\s+", " ", t)[:700])
S("==== alte servicii")
for u in ("https://opendata.shmu.sk/meteorology/weather/nwp/", "https://opendata.shmu.sk/meteorology/weather/nwp/aladin/", "https://meteo.arso.gov.si/uploads/probase/www/model/data/", "https://opendata.dwd.de/weather/nwp/", "https://opendata.dwd.de/weather/nwp/icon-eu/grib/", "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/", "https://opendata.meteo.be/ftp/forecasts/", "https://dataset.api.hub.geosphere.at/v1/datasets?type=grid&mode=forecast", "https://danepubliczne.imgw.pl/pl/datastore", "https://meteo.data.gouv.fr/", "https://dmigw.govcloud.dk/v1/forecastedr/collections"): dirl(u, 16)
