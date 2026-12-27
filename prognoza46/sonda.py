import json,re,urllib.request as U,urllib.error,urllib.parse as Q,io,time
def ia(u,n=None,h={}):
    for k in range(3):
        try:
            with U.urlopen(U.Request(u,headers={"User-Agent":"harti-observatii prognoza46",**h}),timeout=60) as r: b=r.read(n) if n else r.read(); return r.status,b,dict(r.headers)
        except urllib.error.HTTPError as e: return e.code,e.read()[:300],{}
        except Exception as e: er=(type(e).__name__,str(e).encode()[:200],{}); time.sleep(2)
    return er
S=lambda *a:print("SD|",*a,flush=True)
def om(p,n=1000):
    s,b,_=ia("https://openmeteo.s3.amazonaws.com/?list-type=2&delimiter=/&prefix=%s&max-keys=%d"%(Q.quote(p),n)); t=b.decode("utf8","replace"); return s,re.findall(r"<Prefix>([^<]+)</Prefix>",t)[1:],re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",t)
for m in ("ecmwf_ifs025","ecmwf_ifs","dwd_icon_eu","dwd_icon_eu_native","chmi_aladin_central_europe_2km","meteofrance_arpege_europe","ncep_gfs025","ncep_gfs013"):
    for l in ("09","10","11"):
        s,d,k=om("data_run/%s/2026/%s/"%(m,l)); S(m,l,s,len(d),d[0][-3:] if d else None,d[-1][-3:] if d else None)
s,d,k=om("data_run/ecmwf_ifs025/2026/10/05/"); S(d); s,d,k=om("data_run/dwd_icon_eu/2026/10/05/"); S(d); s,d,k=om("data_run/chmi_aladin_central_europe_2km/2026/10/05/"); S(d)
for m in ("ecmwf_ifs025","dwd_icon_eu","chmi_aladin_central_europe_2km"):
    s,b,_=ia("https://openmeteo.s3.amazonaws.com/data_run/%s/2026/10/05/0000Z/meta.json"%m); S(m,s,b[:3500])
    s,d,k=om("data_run/%s/2026/10/05/0000Z/"%m); S(m,[(a.split("/")[-1],b) for a,b in k][-60:])
import subprocess; print(subprocess.run("pip install -q omfiles fsspec s3fs aiohttp h5py numpy",shell=True,capture_output=True,text=True).stderr[-500:])
import numpy as np, omfiles; S("omfiles",omfiles.__version__ if hasattr(omfiles,"__version__") else "",[x for x in dir(omfiles) if x[0]!="_"],[x for x in dir(omfiles.OmFileReader) if x[0]!="_"])
import fsspec
fs=fsspec.filesystem("s3",anon=True)
for m in ("ecmwf_ifs025","dwd_icon_eu","chmi_aladin_central_europe_2km"):
    t=time.time(); r=omfiles.OmFileReader.from_fsspec(fs,"openmeteo/data_run/%s/2026/10/05/0000Z/precipitation.om"%m); S(m,r.shape,r.dtype,getattr(r,"chunks",None),round(time.time()-t,2))
    try: S("copii",r.num_children,[ (r.get_child_by_index(i).name,r.get_child_by_index(i).shape) for i in range(min(8,r.num_children))])
    except Exception as e: S(repr(e)[:200])
    t=time.time(); a=r[100:140,100:140,0:36] if len(r.shape)==3 else r[0:36]; S(a.shape,np.isnan(a).mean(),float(np.nanmax(a)),round(time.time()-t,2))
import h5py
for c in ("ACRR","RATE","DBZH"):
    s,b,_=ia("https://s3.waw3-1.cloudferro.com/openradar-archive/2026/10/05/OPERA/COMP/"+Q.quote("OPERA@20261005T1200@0@%s.h5"%c)); f=h5py.File(io.BytesIO(b)); S(c,s,len(b)); f.visititems(lambda n,o:S("  ",n,getattr(o,"shape",""),getattr(o,"dtype",""),{k:(v.decode() if isinstance(v,bytes) else str(v)) for k,v in o.attrs.items()}))
for q in ("service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=mtg_fd__h40b",):
    s,b,_=ia("https://view.eumetsat.int/geoserver/ows?"+q); t=b.decode("utf8","replace"); S("H40B",s,len(t),t[:300],re.findall(r"<gml:(?:begin|end)Position>([^<]+)",t)[:4],re.findall(r"<gml:timePosition>([^<]+)",t)[:2],re.findall(r"<gml:timePosition>([^<]+)",t)[-2:])
s,b,_=ia("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/?list-type=2&max-keys=1000&prefix=hourly/access/by-year/2026/parquet/GHCNh_RO"); k=re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",b.decode()); S("GHCNh RO",len(k),k[:5],k[-3:])
