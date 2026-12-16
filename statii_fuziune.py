"""Verificare prospectivă la stații, numai după publicare."""
from datetime import datetime, timedelta, timezone
import html
import json
import logging
from pathlib import Path
import unicodedata
from urllib.request import urlopen
import numpy as np

URL = "https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii"
# Separăm burnița, inclusiv cea cu depunere de polei, de ploaie.
CODES = {"ploaie":1, "aversa de ploaie":1, "averse de ploaie":1,
         "lapovita":2, "ninsoare":3, "aversa de ninsoare":3,
         "ploaie cu depunere de polei":4, "ploaie inghetata":4,
         "burnita":5, "burnita cu depunere de polei":6}


def norm(x):
    return " ".join(unicodedata.normalize("NFKD",x).encode("ascii","ignore").decode().lower().split())


def reports(data,stations):
    dt=datetime.fromisoformat(data["date"])
    if dt.tzinfo is None or dt.minute or dt.second:
        raise ValueError("Ora ANM ambiguă")
    out={}
    for feature in data["features"]:
        p=feature["properties"]
        kind=CODES.get(norm(p.get("fenomen_e") or ""))
        if not kind or " ".join(html.unescape(p.get("actualizat","")).split())!=dt.strftime("%d-%m-%Y ora %H:%M"):
            continue
        x,y=map(float,feature["geometry"]["coordinates"][:2])
        lon,lat=np.degrees(x/6378137),np.degrees(np.arctan(np.sinh(y/6378137)))
        ids=[s[0] for s in stations if norm(s[1])==norm(p["nume"]) and
             np.hypot((s[2]-lon)*78,(s[3]-lat)*111)<=5]
        if not ids:  # variante ortografice, numai pentru coordonate practic identice
            ids=[s[0] for s in stations if np.hypot((s[2]-lon)*78,(s[3]-lat)*111)<.1]
        if len(ids)==1:
            out[ids[0]]=kind
    return dt.astimezone(timezone.utc),out


def points(stations,grid,center,step):
    lat,lon=grid
    for sid,_,x,y,*_ in stations:
        r=(y-lat[0,0])/(lat[1,0]-lat[0,0])
        c=(x-lon[0,0])/(lon[0,1]-lon[0,0])
        if 0<=r<=lat.shape[0]-1 and 0<=c<=lat.shape[1]-1:
            yield sid, round(r),round(c),int(np.hypot(r*step-center[0],c*step-center[1])<=60)


def extract(frame,issue,locations):
    for lead in range(150,361,30):
        valid=issue+timedelta(minutes=lead)
        if valid.minute or 'w%d'%lead not in frame:
            continue
        fields={}
        for m in (lead-60,lead-30,lead):
            if all(k in frame for k in (str(m),'s%d'%m,'w%d'%m)):
                fields[m]=(frame[str(m)][0],frame['s%d'%m][0],*frame['w%d'%m])
        if lead not in fields:
            continue
        tests={m:frame["i%d"%m] for m in fields if "i%d"%m in frame}
        rows={}
        for sid,r,c,local in locations:
            base,_,new,phase=fields[lead]
            if base[r,c]>5:
                continue
            # Existența semnalului la începutul, mijlocul sau sfârșitul orei.
            old_hour=new_hour=None
            if len(fields)==3 and all(a[0][r,c]<=5 for a in fields.values()):
                old_hour=int(any(a[1][r,c] for a in fields.values()))
                new_hour=int(any(a[2][r,c] for a in fields.values()))
            rows[sid]=[local,old_hour,new_hour,int(new[r,c]),int(phase[r,c])]
            if lead in tests:
                extra=None
                if new_hour==0 and len(tests)==3 and any(a[r,c]>0 for a in tests.values()):
                    extra=int(any(a[r,c]>=2 for a in tests.values()))
                rows[sid].extend([int(tests[lead][r,c]),extra])
        yield valid.strftime("%Y-%m-%dT%H"),lead,rows


def score(rows,amounts,weather):
    result=[]
    for region in (0,1):
        # Perechi, slabe, detecții slabe vechi/noi, uscate, alarme vechi/noi.
        counts=np.zeros(7,int)
        # Rânduri observate 1..6. Coloane fără semnal, incert, clasele 1..4.
        matrix=np.zeros((6,6),int)
        for sid,row in rows.items():
            local,old,new,signal,kind=row[:5]
            if local!=region:
                continue
            if sid in weather:
                matrix[weather[sid]-1,kind+1 if signal else 0]+=1
            q=amounts.get(sid)
            if old is None or q is None or not np.isfinite(q) or q<0:
                continue
            counts[0]+=1
            if q<.1:
                counts[4:]+=[1,old,new]
            elif q<1:
                counts[1:4]+=[1,old,new]
        result.append([counts.tolist(),matrix.tolist()])
    return result


def onset_score(rows,amounts,weather):
    result=np.zeros((2,7),int)
    for sid,row in rows.items():
        if len(row)<7:
            continue
        zone,code,extra=row[0],row[5],row[6]
        if code>0 and sid in weather:
            result[zone,5:]+=[1,int(code>=2)]
        q=amounts.get(sid)
        if extra is None or q is None or not np.isfinite(q) or q<0:
            continue
        result[zone]+=[1,int(q>=.1),int(q>=.1 and extra),int(.1<=q<1 and extra),
                       int(q<.1 and extra),0,0]
    return result.tolist()


def run(root,cache,t,grid,center,step,fetch=True):
    root=Path(root)
    folder=Path(cache)/"fuziune_v1"
    folder.mkdir(exist_ok=True,parents=True)
    file=folder/"statii.json"
    db=json.loads(file.read_text()) if file.exists() else {}
    fmt="%Y-%m-%dT%H"
    t=t.astimezone(timezone.utc)
    cutoff=(t-timedelta(hours=24)).strftime(fmt)
    db={k:v for k,v in db.items() if k>cutoff}
    stations=json.loads((root/"data/stations.js").read_text(encoding="utf-8").split("=",1)[1].strip().rstrip(";"))["st"]
    locations=list(points(stations,grid,center,step))
    for path in sorted(folder.glob("*.npz")):
        issue=datetime.strptime(path.stem,"%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        if not t-timedelta(hours=6)<=issue<=t:
            continue
        if all(str(m) in db.get((issue+timedelta(minutes=m)).strftime(fmt),{}).get("fc",{})
               for m in range(150,361,30) if (issue+timedelta(minutes=m)).minute==0):
            continue
        with np.load(path,allow_pickle=False) as frame:
            for key,lead,rows in extract(frame,issue,locations):
                db.setdefault(key,{}).setdefault("fc",{}).setdefault(str(lead),rows)
    if fetch:
        try:
            with urlopen(URL,timeout=5) as response:
                dt,weather=reports(json.loads(response.read(512000)),stations)
            if t-timedelta(hours=2)<=dt<=t:
                db.setdefault(dt.strftime(fmt),{})["weather"]=weather
                logging.info("Stații ANM %s UTC, fenomene identificate %d",dt.strftime(fmt),len(weather))
        except Exception as e:
            logging.warning("Fenomene ANM indisponibile (%s)",e)
    archive=root/"arhiva_orara.json"
    store=json.loads(archive.read_text(encoding="utf-8")) if archive.exists() else {}
    for key,item in db.items():
        if key>t.strftime(fmt):
            continue
        amounts={sid:v[key][4] for sid,v in store.items() if key in v and len(v[key])>4}
        for lead,rows in item.get("fc",{}).items():
            stats=score(rows,amounts,item.get("weather",{}))
            if any(len(row)>=7 for row in rows.values()):
                test=onset_score(rows,amounts,item.get("weather",{}))
                past=item.setdefault("onset",{})
                if past.get(lead)!=test:
                    past[lead]=test
                    logging.info("Formare la stații %s UTC +%s exterior/Galați %s",key,lead,test)
            saved=item.setdefault("scores",{})
            if saved.get(lead)!=stats:
                saved[lead]=stats
                for zone,(counts,matrix) in zip(("exterior","Galați"),stats):
                    logging.info("Stații %s UTC +%s %s orare %s tip %s",key,lead,zone,counts,
                                 {i+1:v for i,v in enumerate(matrix) if sum(v)})
    tmp=file.with_suffix(".tmp")
    tmp.write_text(json.dumps(db,separators=(",",":")))
    tmp.replace(file)
    logging.info("Stații, termene păstrate %d",sum(len(v.get("fc",{})) for v in db.values()))
