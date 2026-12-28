import json,re,urllib.request as u
def ia(x):
    try:
        with u.urlopen(u.Request(x,headers={"User-Agent":"harti-observatii"}),timeout=40) as r: return r.status,r.read(3000000).decode("utf8","replace"),r.headers.get("Content-Length")
    except Exception as e: return repr(e)[:120],"",None
G="https://opendata.geo.meteoromania.ro/"
for p in ("","nwp/","nwp/alaro/","nwp/alaro6/","nwp/alaro65/","nwp/aladin/","stac/collections.json","stac/catalog.json","catalog/geodcat.rdf","nwp/alaro4/"):
    s,t,_=ia(G+p); print("ANM|",p or "/",s,len(t),"| aladin:",len(re.findall("aladin",t,re.I)),"| 6,5 km:",len(re.findall(r"6[.,]5\s*km",t)),"| nwp:",sorted(set(re.findall(r"ro\.anm\.nwp\.[a-z0-9.]+|nwp/[a-z0-9_-]+",t)))[:12])
B=G+"nwp/alaro4/"; s,t,_=ia(B)
L=re.findall(r'href="([^"?]+)"',t); print("ANM| alaro4 legături",len(L),L[:3],L[-12:])
import collections
F=sorted({(a,b) for a,b in re.findall(r"alaro4_grib_(\d{10})_(\d+)",t)}); C=collections.Counter(a for a,_ in F); print("ANM| rulări",dict(C))
for a in sorted(C)[-7:]:
    n=[x for x in L if a in x][:200]; z=[]
    for x in n[:3]+n[-1:]:
        try:
            r=u.urlopen(u.Request(B+x.split("/")[-1],method="HEAD"),timeout=30); z.append((x.split("/")[-1],r.headers.get("Content-Length"),r.headers.get("Last-Modified")))
        except Exception as e: z.append((x,repr(e)[:60]))
    print("ANM|",a,z)
