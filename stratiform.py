"""Test stratiform pe grila de verificare la 8 km. Fără export public."""
import logging
from pathlib import Path
from datetime import timedelta
import numpy as np
from scipy.ndimage import convolve
from satelit_nori import decode


def imagery(folder,t):
    # Nu interpolăm în timp imaginea lipsă. IR este obligatoriu la ambele ore.
    frames=[]
    for lag in (30,60):
        for kind in ("ir","ct"):
            filename=(t-timedelta(minutes=lag)).strftime("%Y%m%d%H%M")+kind+".png"
            try:
                frames.append(decode((Path(folder)/filename).read_bytes(),kind))
            except (OSError,ValueError):
                if kind=="ir":
                    raise
                frames.append(np.full(frames[0].shape,np.nan,dtype="f"))
    return frames


def band(base,initial,sat,env,previous):
    rh8,rh7,conv,cape,_,nm,wbz=env
    ir,height,cooling,rise=sat
    # Folosim numai vecinii cu informație radar, fără punctul central.
    kernel=np.ones((3,3),dtype="i2")
    kernel[1,1]=0
    def neighbors(mask):
        return convolve(mask.astype("i2"),kernel,mode="constant",cval=0)
    usable=((base<=5)&np.isfinite(initial)&(initial>=0)&
            np.isfinite([rh8,rh7,conv,cape,nm,wbz,ir,cooling]).all(axis=0)&
            (nm>=1)&(rh8>=0)&(rh8<=100)&(rh7>=0)&(rh7<=100)&
            (wbz>=0)&(cape>=0)&(neighbors(base<=5)>=5))
    cold=usable&(wbz<=800)
    full=np.isfinite(height)&np.isfinite(rise)
    stable=(cape<100)&(np.abs(cooling)<=12)
    # Semnal continuu pe 8–16 km, măcar două scenarii în punctul central.
    broad=(neighbors((base>=2)&(base<=5))>=4)
    deep=np.where(full,(height>=2)&(rise>=-1)&(ir>=90),
                  (ir>=105)&(~np.isfinite(height)|(height>=1.2))&(rh8>=92)&(rh7>=85)&(cooling>=-4))
    moist=(rh8>=87)&(rh7>=78)&(conv>=0)
    add=usable&stable&broad&moist&deep&(base==2)
    # Pentru strat rece acceptăm nori mai joși doar cu suport vertical măsurat.
    add |= (cold&full&stable&broad&moist&(base==2)&(height>=1.2)&
            (rise>=-.5)&(ir>=85)&(cooling>=-4)&(rh8>=93)&(rh7>=85))
    # Retragerea cere uscarea ambelor straturi și încălzirea vârfului noros.
    remove=(usable&full&stable&(base==3)&(neighbors((base>=3)&(base<=5))<=1)&
            (rh8<70)&(rh7<60)&(conv<0)&(cooling<=-6)&(rise<=-.5))
    return (previous|add)&~remove,usable,cold,usable&~full


def score(lead,region,mask,wet,proposal,extra):
    if extra is None:
        return []
    new,usable,cold,partial=extra
    result=[]
    for label,subset in (("total",usable),("rece",cold),("IR",partial)):
        ok=subset[mask].astype(bool)
        p=proposal[mask]>0
        q=new[mask]>0
        row=[int(np.sum(ok&m)) for m in (np.ones_like(wet),wet,p&wet,p&~wet,q&wet,q&~wet)]
        result.extend(row)
        logging.info("Stratiform +%d %s %s N/umede/D/F/Dnou/Fnou %s",lead,region,label,row)
    return result
