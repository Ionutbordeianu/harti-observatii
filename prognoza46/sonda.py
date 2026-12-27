import io,re,urllib.request as U,collections
import pandas as pd, numpy as np
B="https://www.ncei.noaa.gov/oa/global-historical-climatology-network/"
S=lambda *a:print("SD|",*a,flush=True)
b=U.urlopen(B+"?list-type=2&max-keys=1000&prefix=hourly/access/by-year/2026/parquet/GHCNh_RO",timeout=60).read().decode(); K=re.findall(r"<Key>([^<]+)</Key>",b); S(len(K))
o=[]
for i,k in enumerate(K):
    try: d=pd.read_parquet(io.BytesIO(U.urlopen(B+k,timeout=90).read()))
    except Exception as e: S(k,repr(e)[:100]); continue
    if i==0: S(list(d.columns)[:14],[c for c in d.columns if "precip" in c.lower()])
    d["t"]=pd.to_datetime(d["DATE"] if "DATE" in d else d[["Year","Month","Day","Hour","Minute"]].rename(columns=str.lower)); d=d[(d.t>="2026-09-26")&(d.t<"2026-11-12")]; r=pd.to_numeric(d.get("precipitation"),errors="coerce")
    cc=[c for c in d.columns if c.startswith("precipitation") and "Code" in c]; f=lambda x:pd.to_numeric(d.get(x,pd.Series(dtype=float)),errors="coerce").notna().sum()
    o.append((k.split("_")[1],len(d),int(r.notna().sum()),int((r>=.5).sum()),float(r.sum()),f("precipitation_3_hour"),f("precipitation_6_hour"),float(pd.to_numeric(d.get("precipitation_6_hour",pd.Series(dtype=float)),errors="coerce").sum())))
    if i in (3,40,60,109): S(k,d[["t"]+[c for c in d.columns if c.startswith("precipitation") and "hour" not in c]][r.notna()].head(12).to_string().replace("\n","\nSD| ")); S(collections.Counter(d.t.dt.minute).most_common(4), {c:collections.Counter(d[c].astype(str)).most_common(6) for c in cc[:4]})
for x in o: S(*x)
