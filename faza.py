"""Diagnostic experimental, exclusiv în cache. Temperaturile sunt în °C."""
import logging
from zipfile import BadZipFile
from pathlib import Path
import numpy as np
from scipy.ndimage import convolve

KEYS = ("phase_t","phase_tw","phase_melt","phase_cold","phase_peak")


def profile(t,tw,h,wet):
    # Integrale aproximative °C m în primii 3 km deasupra reliefului.
    # Intervalele care trec prin zero se separă la intersecția liniară.
    z=np.column_stack((np.zeros(len(t)),h))
    w=np.column_stack((tw,wet))
    good=np.isfinite(z)&np.isfinite(w)&(z>=0)
    # Elimină numai nivelurile de sub sol, fără a uni golurile verticale mari.
    order=np.argsort(np.where(good,z,np.inf),axis=1)
    z=np.take_along_axis(np.where(good,z,np.nan),order,1)
    w=np.take_along_axis(w,order,1)
    dz=np.diff(z,axis=1)
    active=(z[:,:-1]<3000)&(dz>0)&(dz<=400)
    width=np.where(active,np.minimum(dz,3000-z[:,:-1]),0.)
    a=w[:,:-1]
    b=a+np.diff(w,axis=1)*width/np.where(active,dz,1)
    split=np.abs(a)/np.maximum(np.abs(a)+np.abs(b),1e-6)
    pos=np.where(a*b<0,np.where(a>0,a*split,b*(1-split)),np.maximum(a+b,0))
    warm=np.where(active,.5*width*pos,0.)
    cold=np.where(active,warm-.5*width*(a+b),0.)
    # Numai stratul rece dintre sol și prima intrare în strat cald.
    below=np.cumsum(warm>0,axis=1)-(warm>0).astype(int)==0
    peak=np.max(np.where(active,np.maximum(a,b),-np.inf),axis=1)
    ok=(width.sum(1)>=2999)&np.isfinite(t)&np.isfinite(tw)
    vals=(t,tw,warm.sum(1),(cold*below).sum(1),peak)
    return {k:np.where(ok,v,np.nan) for k,v in zip(KEYS,vals)}


def classify(p):
    t,tw,melt,cold,peak=p
    valid=np.isfinite(p).all(axis=0)
    out=np.zeros(t.shape,dtype="u1")
    out[valid&(tw<=.6)&(melt<100)&(peak<1)]=3
    out[valid&(t>0)&(tw>0)&(tw<=1.7)&(melt>=100)&(melt<900)]=2
    out[valid&(t>.3)&(tw>.5)&(melt>=900)]=1
    out[valid&(t<=-.3)&(tw<0)&(peak>=1.5)&(melt>=1000)&(cold<250)]=4
    return out


def votes(members):
    kinds=[classify(np.stack([e[k] for k in KEYS])) for e,_ in members if all(k in e for k in KEYS)]
    if not kinds:
        return None
    return np.stack([(np.stack(kinds)==i).sum(0) for i in range(5)]).astype("u1")


def consensus(parts):
    # La jumătatea orei cerem acordul celor două ore vecine.
    def one(v):
        best=1+np.argmax(v[1:],axis=0)
        top=v[1:].max(0)
        ok=(top>v.sum(0)/2)&((best!=4)|(top>=2))
        return np.where(ok,best,0)
    a=one(parts[0])
    for v in parts[1:]:
        a=np.where(a==one(v),a,0)
    return a.astype("u1")


def weak(base,previous,usable,env,sat):
    rh8,rh7,conv,cape,_,_,_=env
    ir,h,cooling,_=sat
    kernel=np.ones((3,3),dtype="i2")
    kernel[1,1]=0
    count=lambda m:convolve(m.astype("i2"),kernel,mode="constant",cval=0)
    support=count((base>=2)&(base<=5))
    # Test de recuperare a ecourilor slabe pe marginea unei benzi umede.
    add=(usable&np.isfinite(h)&(base==2)&(support>=2)&(rh8>=92)&(rh7>=80)&
         (conv>=0)&(cape<100)&(cooling>=-3)&(cooling<=12)&(ir>=88)&(h>=1.5))
    # În lipsa înălțimii norilor cerem umiditate și suport spațial mai mari.
    add |= (usable&np.isnan(h)&(base==2)&(support>=3)&(ir>=110)&
            (cooling>=0)&(cooling<=12)&(rh8>=95)&(rh7>=88)&(conv>=1)&(cape<100))
    remove=(usable&np.isfinite(h)&(base==3)&(support==0)&(rh8<65)&(rh7<55)&
            (conv<0)&(cooling<=-5)&(h<4))
    return (previous|add)&~remove


def score(obs,actual,mask,old,new,phase,lead,region):
    light=(obs>=.1)&(obs<1)&mask
    dry=(obs<.1)&mask
    row=[int(m.sum()) for m in (light,light&old,light&new,dry&old,dry&new)]
    logging.info("Slabe +%d zona %d N/Dvechi/Dnoi/Fvechi/Fnoi %s",lead,region,row)
    if actual is not None and actual.shape==obs.shape:
        ok=mask&(obs>=.1)&new&np.isin(actual,[1,2,3,4])
        table=np.zeros((4,5),int)
        np.add.at(table,(actual[ok].astype(int)-1,phase[ok].astype(int)),1)
        logging.info("Fază +%d zona %d referință radar estimată %s",lead,region,table.tolist())
        row.extend(table.ravel().tolist())
    return row


def write(path,updated,values):
    path=Path(path)
    tmp=path.with_suffix(".tmp")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream,updated=updated,**values)
    tmp.replace(path)


def reader(folder,updated,coords,shape):
    # Nu amestecăm voturi din celule diferite sau versiuni atmosferice diferite.
    rows,cols=coords
    inside=(rows>=0)&(cols>=0)&(rows<=shape[0]-1)&(cols<=shape[1]-1)
    y,x=[np.rint(np.where(inside,a,0)).astype(int) for a in coords]
    fields={}
    path=folder/"faza.npz"
    if path.exists():
        try:
            with np.load(path,allow_pickle=False) as data:
                if str(data["updated"])==updated:
                    for k in data.files:
                        if k.isdigit():
                            v=data[k]
                            if v.shape==(5,*shape):
                                fields[int(k)]=np.where(inside,v[:,y,x],0)
        except (OSError,ValueError,KeyError,EOFError,BadZipFile):
            logging.warning("Profile termice indisponibile")
    def at(offset):
        lo=int(np.floor(offset))
        hi=int(np.ceil(offset))
        if lo not in fields or hi not in fields:
            return np.zeros(rows.shape,dtype="u1")
        return consensus([fields[lo],fields[hi]])
    return at
