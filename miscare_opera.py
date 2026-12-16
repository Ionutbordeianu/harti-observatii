"""Verificare privată pe grila de 8 km a deplasării OPERA în intervalul 4–6 ore."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import logging
import json
import numpy as np
from scipy.ndimage import maximum_filter
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree
from opera_radar import FMT, project, read
from tendinta import MEMBERS,STEP

LEADS=range(240,361,30)


def sums(a,n):
    b=np.pad(a.astype(float),((1,0),(1,0))).cumsum(0).cumsum(1)
    return b[n:,n:]-b[:-n,n:]-b[n:,:-n]+b[:-n,:-n]


def match(template,search):
    # Corelație normalizată. Nu folosim marginile domeniului ca ecouri.
    n=len(template)
    if not np.isfinite(template).all() or np.sum(template>0)<12:
        return None
    t=template-template.mean()
    power=np.sum(t*t)
    if power<.05:
        return None
    good=np.isfinite(search)
    a=np.where(good,search,0.)
    var=sums(a*a,n)-sums(a,n)**2/(n*n)
    cc=fftconvolve(a,t[::-1,::-1],mode='valid')/np.sqrt(power*np.maximum(var,1e-8))
    cc[(sums(good,n)<n*n)|(var<.05)]=-1
    i,j=np.unravel_index(cc.argmax(),cc.shape)
    peak=cc[i,j]
    if peak<.58 or min(i,j,len(cc)-1-i,len(cc)-1-j)<1:
        return None
    cc[max(0,i-2):i+3,max(0,j-2):j+3]=-1
    if cc.max()>peak-.035:
        return None
    return np.array([i,j])-len(cc)//2,float(peak)


def vectors(frames,step=16):
    # Bloc de 64 km. Reperele se exprimă în pixeli OPERA de 2 km.
    old,mid,now=[np.log1p(5*np.where(a<.1,0.,np.minimum(a,8.))) for a in frames]
    rows=[]
    for i in range(50,now.shape[0]-49,step):
        for j in range(50,now.shape[1]-49,step):
            patch=now[i-16:i+16,j-16:j+16]
            recent=match(patch,mid[i-33:i+33,j-33:j+33])
            if recent is None:
                continue
            long=match(patch,old[i-49:i+49,j-49:j+49])
            if long is None:
                continue
            if np.linalg.norm(long[0]-2*recent[0])>3 or np.linalg.norm(long[0])>30:
                continue
            rows.append([i,j,*long[0],min(recent[1],long[1])])
    a=np.asarray(rows,float).reshape(-1,5)
    if len(a)<2:
        return np.empty((0,5))
    tree=cKDTree(a[:,:2])
    keep=[]
    for k,near in enumerate(tree.query_ball_point(a[:,:2],40)):
        neighbors=[m for m in near if m!=k]
        keep.append(bool(neighbors) and np.linalg.norm(a[k,2:4]-np.median(a[neighbors,2:4],axis=0))<=4)
    return a[keep]


def load_sequence(folder,stamp):
    fields=[]
    for minutes in (30,15,0):
        dt=stamp-timedelta(minutes=minutes)
        path=folder/(dt.strftime(FMT)+".h5")
        if not path.exists():
            return None
        a=read(path,dt)
        fields.append(a[925:1925,925:1900].copy() if minutes else a[925:1925,925:1900])
    vec=vectors(fields)
    vec[:,:2]+=925
    history=[maximum_filter(np.where(np.isfinite(z),z,np.inf),size=3,mode="constant",cval=np.inf)
             for z in fields[:2]]
    return a,vec,history


def adjust(src,target,vec,tree,minutes,u,v):
    # Combinăm deplasarea ANM cu vectorii coerenți din apropierea sursei.
    dist,ids=tree.query(src,k=min(6,len(vec)))
    if dist.ndim==1:
        dist,ids=dist[:,None],ids[:,None]
    w=np.exp(-.5*(dist/20)**2)*vec[ids,4]*(dist<45)
    wsum=w.sum(1)
    mean=(w[:,:,None]*vec[ids,2:4]).sum(1)/np.maximum(wsum[:,None],1e-9)
    scatter=(w*np.sum((vec[ids,2:4]-mean[:,None])**2,axis=2)).sum(1)/np.maximum(wsum,1e-9)
    yi,xi=mean.T
    projected=np.column_stack((u*yi-v*xi,u*xi+v*yi))*minutes/30
    change=target+projected-src
    km=np.linalg.norm(change,axis=1)*2
    trust=np.minimum(.60,wsum/5)*np.minimum(1,80/np.maximum(km,1))
    trust[(np.sum(w>0,axis=1)<2)|(scatter>9)|(km>minutes*.8)]=0
    return src+change*trust[:,None]


def lookup(rate,pos):
    i,j=np.floor(pos).astype(int).T
    ok=(i>=0)&(i<rate.shape[0])&(j>=0)&(j<rate.shape[1])
    out=np.full(len(pos),np.nan)
    out[ok]=rate[i[ok],j[ok]]
    return out


def compare(rate,vec,geo,track,lead,age,baseline,missing,history):
    points,(dy,dx),_=track
    lat,lon=geo
    def coords(y,x):
        xx,yy=project(lat[0,0]+(lat[1,0]-lat[0,0])*y,lon[0,0]+(lon[0,1]-lon[0,0])*x)
        return np.column_stack((-yy,xx))/2000
    tree=cKDTree(vec[:,:2])
    out=baseline.astype(int)
    touched=np.zeros_like(baseline,bool)
    rejected=np.zeros_like(baseline,int)
    for bit,(u,v) in enumerate(MEMBERS):
        ids=np.nonzero((baseline>0)&((missing&(1<<bit))!=0))
        if not len(ids[0]):
            continue
        y,x=points[0][ids],points[1][ids]
        scale=1+age/lead
        src=coords(y+scale*(u*dy[ids]-v*dx[ids]),x+scale*(u*dx[ids]+v*dy[ids]))
        target=coords(y,x)
        revised=adjust(src,target,vec,tree,lead+age,u,v)
        old,new=lookup(rate,src),lookup(rate,revised)
        ok=np.isfinite(old)&np.isfinite(new)
        velocity=(revised-target)/(lead+age)
        weak=ok&(new>=.1)&(new<1)
        for minutes,previous in zip((30,15),history):
            sample=lookup(previous,revised+velocity*minutes-[925,925])
            weak &= np.isfinite(sample)&(sample<.1)
        rejected[ids]+=weak.astype(int)
        touched[ids]|=ok&np.any(np.floor(src)!=np.floor(revised),axis=1)
        out[ids]+=ok.astype(int)*((new>=.1).astype(int)-(old>=.1).astype(int))
    if np.any((out//10!=baseline//10)|(out%10>baseline//10)|(rejected>out%10)):
        raise ValueError("Voturi incompatibile cu referința")
    return np.stack((baseline,out,touched,out-rejected)).astype("u1")


def score(pair,obs):
    before,after,changed,filtered=pair
    ok=(before>0)&np.isfinite(obs)&(obs>=0)
    wet=ok&(obs>=.1)
    row=[int(x.sum()) for x in (ok,ok&(changed>0),wet)]
    for codes in (before,after,filtered):
        pred=ok&(2*(codes%10)>codes//10)
        row.extend(int(x.sum()) for x in (pred&wet,pred&~wet,pred&wet&(obs<1),ok&(codes%10>0)&~wet))
    return row


def national_mask(path,grid):
    from PIL import Image,ImageDraw
    lat,lon=grid
    obj=json.loads(Path(path).read_text(encoding="utf-8").split("=",1)[1].strip().rstrip(";"))
    image=Image.new("L",(lon.shape[1]*STEP,lat.shape[0]*STEP))
    draw=ImageDraw.Draw(image)
    for feature in obj["judete"]["features"]:
        g=feature["geometry"]
        for polygon in ([g["coordinates"]] if g["type"]=="Polygon" else g["coordinates"]):
            for i,ring in enumerate(polygon):
                draw.polygon([(STEP*(x-lon[0,0])/(lon[0,1]-lon[0,0]),STEP*(y-lat[0,0])/(lat[1,0]-lat[0,0]))
                              for x,y in ring],fill=int(i==0))
    return np.asarray(image)[::STEP,::STEP]>0


def run(cache,t,geo,tracks,obs,grid):
    folder=Path(cache)/"opera_miscare"
    folder.mkdir(exist_ok=True,parents=True)
    t=t.astimezone(timezone.utc)
    try:
        country=national_mask(Path(cache).parent/"radar/harta_ro.js",grid)
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        logging.warning("Mișcare OPERA fără contur național")
        country=None
    for path in folder.glob("*.npz"):
        minutes=(t-datetime.strptime(path.stem,FMT).replace(tzinfo=timezone.utc)).total_seconds()/60
        if minutes>360:
            path.unlink()
        elif minutes in LEADS:
            with np.load(path,allow_pickle=False) as data:
                key=str(int(minutes))
                if key in data and data[key].shape==(4,*obs.shape) and country is not None:
                    logging.info("Mișcare OPERA +%d puncte/modificate/umede, apoi D/F/slabe/orice semnal fals ANM+OPERA / mișcare / persistență %s",minutes,score(data[key],np.where(country,obs,np.nan)))
    source=Path(cache)/"gl6_v1"/(t.strftime(FMT)+".npz")
    if not source.exists() or not tracks:
        return
    results={}
    with np.load(source,allow_pickle=False) as data:
        if 'operaStamp' not in data:
            return
        stamp=datetime.strptime(str(data['operaStamp']),FMT).replace(tzinfo=timezone.utc)
        age=(t-stamp).total_seconds()/60
        if not 0<=age<=20:
            return
        seq=load_sequence(Path(cache)/"opera_v1",stamp)
        if seq is None:
            logging.info("Mișcare OPERA fără trei cadre consecutive la %s",stamp)
            return
        rate,vec,history=seq
        logging.info("Mișcare OPERA %s UTC, %d vectori coerenți din 3 cadre",stamp.strftime(FMT),len(vec))
        if len(vec)<2:
            return
        for lead in LEADS:
            if lead not in tracks or f"opera{lead}" not in data or f"lipsa{lead}" not in data:
                continue
            pair=compare(rate,vec,geo,tracks[lead],lead,age,data[f"opera{lead}"],data[f"lipsa{lead}"],history)
            results[str(lead)]=pair
            logging.info("Mișcare OPERA +%d traiectorii revizuite în %d celule, vot diferit în %d",lead,pair[2].sum(),(pair[0]!=pair[1]).sum())
    if results:
        dest=folder/source.name
        tmp=dest.with_suffix(".tmp")
        with tmp.open("wb") as stream:
            np.savez_compressed(stream,**results)
        tmp.replace(dest)
