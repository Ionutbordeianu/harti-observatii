import json,re,urllib.request as U,urllib.error,urllib.parse as Q
def ia(u,n=None,h={}):
    try:
        with U.urlopen(U.Request(u,headers={"User-Agent":"Mozilla/5.0",**h}),timeout=60) as r: b=r.read(n) if n else r.read(); return r.status,b,dict(r.headers)
    except urllib.error.HTTPError as e: return e.code,e.read()[:300],{}
    except Exception as e: return type(e).__name__,str(e).encode()[:200],{}
S=lambda *a:print("SD|",*a,flush=True)
c="latitude=45.43&longitude=28.0"
for d in ("2025-06-15T00:00","2025-10-01T00:00","2026-01-15T00:00","2026-03-01T00:00","2026-06-15T12:00","2026-09-01T00:00","2026-12-20T00:00"):
    for m in ("ecmwf_ifs025","ecmwf_ifs","icon_eu","icon_global","meteofrance_arpege_europe","gfs_global","ukmo_global_deterministic_10km","chmi_aladin_central_europe_2km","icon_d2","gem_global"):
        s,b,_=ia(f"https://single-runs-api.open-meteo.com/v1/forecast?{c}&hourly=precipitation,cape&models={m}&run={d}&forecast_days=1"); 
        try: j=json.loads(b); x=j.get("hourly",{}); v=[k for k in x if k!="time"]; o={k:(sum(q is not None for q in x[k]),sum(q or 0 for q in x[k])) for k in v} or j.get("reason")
        except Exception: o=b[:120]
        S("SINGLE",d,m,s,o)
for d in ("2024-07-01","2025-07-01","2026-07-01"):
    for m in ("ecmwf_ifs025","icon_eu","gfs_global","meteofrance_arpege_europe","ukmo_global_deterministic_10km"):
        s,b,_=ia(f"https://previous-runs-api.open-meteo.com/v1/forecast?{c}&hourly=precipitation,precipitation_previous_day1&models={m}&start_date={d}&end_date={d}"); 
        try: x=json.loads(b).get("hourly",{}); o={k:sum(q is not None for q in x[k]) for k in x if k!="time"} or b[:160]
        except Exception: o=b[:120]
        S("PREV",d,m,s,o)
B="https://opendata.geo.meteoromania.ro"
for p in ("/","/istoric/","/explorator/istoric/","/explorator/statii-orare/","/explorator/radar/","/api/","/stac/catalog.json","/observatii/","/radar/","/sitemap.xml"):
    s,b,_=ia(B+p); t=b.decode("utf8","replace") if isinstance(b,bytes) else str(b); S("ANM",p,s,len(t),sorted(set(re.findall(r'(?:href|src)="([^"]+)"',t)))[:60] if p!="/sitemap.xml" else t[:1500]); S("   text",re.sub(r"\s+"," ",re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>"," ",t,flags=re.S))[:900])
for u in ("https://s3.waw3-1.cloudferro.com/openradar-archive/?list-type=2&delimiter=/&max-keys=100","https://s3.waw3-1.cloudferro.com/openradar-24h/?list-type=2&delimiter=/&max-keys=50","https://s3.waw3-1.cloudferro.com/openradar-archive/?list-type=2&delimiter=/&prefix=2026/07/15/&max-keys=100"): s,b,_=ia(u); S("OPERA",u[-60:],s,b[:1500])
for u in ("https://www.ncei.noaa.gov/pub/data/noaa/isd-lite/2026/","https://www.ncei.noaa.gov/data/global-hourly/access/2026/15310099999.csv","https://bulk.meteostat.net/v2/hourly/15310.csv.gz","https://data.meteostat.net/hourly/2026/15310.csv.gz","https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/by-year/2026/psv/","https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/doc/ghcnh-station-list.txt"): s,b,h=ia(u,2000000); S("OBS",u,s,len(b),h.get("Content-Length"),h.get("Last-Modified"),b[:300] if not u.endswith("gz") else "")
