import json,re,urllib.request as U,urllib.error,urllib.parse as Q
def ia(u,n=None,h={}):
    try:
        with U.urlopen(U.Request(u,headers={"User-Agent":"Mozilla/5.0",**h}),timeout=60) as r: b=r.read(n) if n else r.read(); return r.status,b,dict(r.headers)
    except urllib.error.HTTPError as e: return e.code,e.read()[:300],{}
    except Exception as e: return type(e).__name__,str(e).encode()[:200],{}
S=lambda *a:print("SD|",*a,flush=True)

import gzip,io,csv,collections,datetime as dt
# 1. Meteostat: câte valori orare de ploaie au stațiile din România și din ce sursă
s,b,_=ia("https://bulk.meteostat.net/v2/stations/lite.json.gz"); 
try: L=[x for x in json.loads(gzip.decompress(b)) if x["country"]=="RO"]; S("MS stații RO",len(L),L[0])
except Exception as e: L=[]; S("MS listă",s,repr(e))
ids=[x["id"] for x in L][:400]; ok=0
for k in ids[::12]+["15310"]:
    s,b,_=ia("https://data.meteostat.net/hourly/2026/%s.csv.gz"%k)
    if s!=200: S("MS",k,s); continue
    R=list(csv.DictReader(io.StringIO(gzip.decompress(b).decode()))); c=collections.defaultdict(collections.Counter); h=collections.Counter()
    for r in R:
        v=r.get("prcp"); c[int(r["month"])][(r.get("prcp_source"), v not in("",None), )]+=1
        if v not in("",None): h[int(r["hour"])]+=1
    S("MS",k,len(R),list(R[0])[:30] if ok==0 else "",{m:dict(x) for m,x in c.items() if m in(1,6,7,9,12)},"ore",dict(sorted(h.items())) ); ok+=1
# 2. arhiva OPERA
def lista(p,d="/",n=1000): s,b,_=ia("https://s3.waw3-1.cloudferro.com/openradar-archive/?list-type=2&delimiter=%s&prefix=%s&max-keys=%d"%(d,Q.quote(p),n)); return s,re.findall(r"<Prefix>([^<]+)</Prefix>",b.decode("utf8","replace")),re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",b.decode("utf8","replace"))
for p in ("2026/07/15/OPERA/","2026/07/15/RO/","2026/12/15/OPERA/","2026/12/26/OPERA/","2026/12/26/","2025/07/15/OPERA/"):
    s,d,k=lista(p); S("OP",p,s,d[:20],len(k),k[:3])
    for q in d[1:6]: s,d2,k2=lista(q); S("OP  ",q,s,d2[1:12],len(k2),k2[:4],k2[-2:])
# 3. de când există rulări individuale
def are(m,z):
    s,b,_=ia("https://single-runs-api.open-meteo.com/v1/forecast?latitude=45.43&longitude=28.0&hourly=precipitation&models=%s&run=%sT00:00&forecast_days=1"%(m,z))
    return s if s!=200 else 200
for m in ("ecmwf_ifs025","icon_eu","meteofrance_arpege_europe","gfs_global","ukmo_global_deterministic_10km","chmi_aladin_central_europe_2km","gem_global","meteofrance_arome_france","ecmwf_aifs025_single"):
    S("DE",m,{z:are(m,z) for z in ("2026-03-15","2026-04-01","2026-04-15","2026-05-01","2026-05-15","2026-06-01","2026-07-01","2026-10-01","2026-10-15","2026-11-01","2026-11-15","2026-12-01","2026-12-10")})
# 4. variabile și mai multe puncte într-o cerere
P=[(43.6+i*.35,20.5+j*.6) for i in range(12) for j in range(14)][:160]; la=",".join("%.2f"%a for a,_ in P); lo=",".join("%.2f"%b for _,b in P)
V="precipitation,rain,showers,snowfall,cape,convective_inhibition,lifted_index,total_column_integrated_water_vapour,cloud_cover_low,cloud_cover_mid,cloud_cover_high,relative_humidity_2m,surface_pressure,vertical_velocity_700hPa,relative_humidity_700hPa,relative_humidity_850hPa,wind_speed_700hPa,wind_direction_700hPa,wind_speed_10m,wind_direction_10m,weather_code"
for m in ("ecmwf_ifs025","icon_eu","meteofrance_arpege_europe","gfs_global","ukmo_global_deterministic_10km","chmi_aladin_central_europe_2km","ecmwf_ifs"):
    import time; t=time.time(); s,b,h=ia("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&hourly=%s&models=%s&run=2026-12-20T00:00&forecast_days=1"%(la,lo,V,m)); 
    try: j=json.loads(b); j=j if isinstance(j,list) else [j]; S("VAR",m,s,len(j),len(b),round(time.time()-t,1),{k:sum(q is not None for q in v) for k,v in j[0].get("hourly",{}).items()} or j[0].get("reason"),{k:v for k,v in h.items() if "limit" in k.lower()})
    except Exception as e: S("VAR",m,s,b[:200])
# 5. satelit numeric: WCS EUMETView, ce acoperiri și ce date vechi
s,b,_=ia("https://view.eumetsat.int/geoserver/ows?service=WCS&version=2.0.1&request=GetCapabilities"); t=b.decode("utf8","replace") if isinstance(b,bytes) else ""; ids=re.findall(r"<wcs:CoverageId>([^<]+)",t); S("WCS",s,len(ids),[x for x in ids if re.search(r"msg_fes|mtg_fd|h40|h60|cth|ir1",x)][:80])
for c in ("msg_fes__cth","msg_fes__ir108","mtg_fd__ir105_hrfi","msg_fes__h60b","mtg_fd__cth","msg_fes__rdt"):
    s,b,_=ia("https://view.eumetsat.int/geoserver/ows?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId="+c); t=b.decode("utf8","replace") if isinstance(b,bytes) else ""; S("WCS",c,s,len(t),re.findall(r"<gml:(?:beginPosition|endPosition|timePosition)>([^<]+)",t)[:2],re.findall(r"<gml:(?:beginPosition|endPosition|timePosition)>([^<]+)",t)[-1:],re.findall(r'uom code="([^"]+)"|<swe:interval>([^<]+)|swe:field name="([^"]+)"',t)[:8])
