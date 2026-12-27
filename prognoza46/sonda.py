import json,re,urllib.request as U,urllib.error,urllib.parse as Q
def ia(u,n=None,h={}):
    try:
        with U.urlopen(U.Request(u,headers={"User-Agent":"Mozilla/5.0",**h}),timeout=60) as r: b=r.read(n) if n else r.read(); return r.status,b,dict(r.headers)
    except urllib.error.HTTPError as e: return e.code,e.read()[:300],{}
    except Exception as e: return type(e).__name__,str(e).encode()[:200],{}
S=lambda *a:print("SD|",*a,flush=True)


import gzip,io,csv,collections,datetime as dt
def om(p,d="/",n=1000,bk="openmeteo"):
    s,b,_=ia("https://%s.s3.amazonaws.com/?list-type=2&delimiter=%s&prefix=%s&max-keys=%d"%(bk,d,Q.quote(p),n)); t=b.decode("utf8","replace") if isinstance(b,bytes) else str(b); return s,re.findall(r"<Prefix>([^<]+)</Prefix>",t),re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",t)
s,d,k=om(""); S("OM /",s,d[:20])
for p in ("data_run/","data_spatial/"): s,d,k=om(p); S("OM",p,s,len(d),d)
for m in ("ecmwf_ifs025","dwd_icon_eu","chmi_aladin_central_europe_2km","meteofrance_arpege_europe","ncep_gfs013","ncep_gfs025","ukmo_global_deterministic_10km","ecmwf_ifs"):
    for r in ("data_run/","data_spatial/"):
        s,d,k=om(r+m+"/"); S("OM2",r,m,s,d[1:12],len(k),k[:3])
        s,d,k=om(r+m+"/2026/"); S("OM3",r,m,d[1:]); 
        if len(d)>1:
            q=d[-1]; s,d2,k=om(q); q2=d2[-1] if len(d2)>1 else q; s,d3,k3=om(q2); q3=d3[1] if len(d3)>1 else q2; s,d4,k4=om(q3); S("OM4",q,len(d2),q2,d3[1:6],q3,len(k4),[(a.split("/")[-1],b) for a,b in k4][:70])
def lista(p,d="/",n=1000): s,b,_=ia("https://s3.waw3-1.cloudferro.com/openradar-archive/?list-type=2&delimiter=%s&prefix=%s&max-keys=%d"%(d,Q.quote(p),n)); return s,re.findall(r"<Prefix>([^<]+)</Prefix>",b.decode("utf8","replace")),re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",b.decode("utf8","replace"))
a=dt.date(2026,4,14); o={}
while a<=dt.date(2026,12,27):
    s,d,k=lista(a.strftime("%Y/%m/%d/OPERA/COMP/")); o[str(a)]=len(k); a+=dt.timedelta(days=1)
S("OPERA zile cu < 480:",{z:n for z,n in o.items() if n!=480},"complete",sum(n==480 for n in o.values()))
s,d,k=lista("2026/07/15/RO/robuc/PVOL/"); S("RO",len(k),k[:4])
s,b,_=ia("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/index.html?prefix=hourly/access/"); S("GHCNH",s)
s,b,_=ia("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/?list-type=2&delimiter=/&prefix=hourly/access/"); S("GHCNH",s,b[:900])
s,b,_=ia("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/?list-type=2&prefix=hourly/access/by-year/2026/&max-keys=5"); S("GHCNH",s,b[:900])
