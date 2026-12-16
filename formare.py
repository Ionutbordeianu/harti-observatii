"""Inițiere locală fără ecou la punctul de verificare. Numai pentru test."""
import logging
import numpy as np
from scipy.ndimage import convolve


def diagnose(initial,base,prior,sky,env,earlier):
    """0 indisponibil, 1 fără inițiere, 2 stratiform, 3 convectiv, 4 doar IR."""
    rh8,rh7,conv,cape,cin,nm,wbz=env
    e8,e7,ec,_,_,en,_=earlier
    ir,height,change,rise=sky
    valid=(np.isfinite([rh8,rh7,conv,cape,nm,e8,e7,ec,en,ir,change]).all(axis=0)
           &(nm>=2)&(en>=2)&(cape>=0)&(ir>=0)&(ir<=255))
    for f in (rh8,rh7,e8,e7):
        valid &= (f>=0)&(f<=100)
    # Mediul trebuie să persiste timp de o oră în prognoza disponibilă la emitere.
    moist=valid&(rh8>=90)&(rh7>=80)&(e8>=85)&(e7>=75)&(conv>=1)&(ec>=0)
    kernel=np.ones((3,3),dtype='i2')
    kernel[1,1]=0
    def support(mask):
        return convolve(mask.astype('i2'),kernel,mode='constant',cval=0)
    full=np.isfinite(height)&np.isfinite(rise)
    stable=moist&(cape<100)&(rh8>=94)&(rh7>=85)
    cold=np.isfinite(wbz)&(wbz>=0)&(wbz<=800)
    layer=stable&(rh8>=97)&(rh7>=90)&full&(height>=np.where(cold,1.5,2.5))&(rise>=0)&(ir>=90)&(change>=1)
    layer &= (rise>=.25)|(change>=4)
    deep=(moist&full&np.isfinite(cin)&(cape>=250)&(cin>=-75)&(conv>=3)&
          (height>=5)&(rise>=1)&(ir>=120)&(change>=10))
    infrared=(stable&~full&(np.isnan(height)|(height>=2))&(ir>=115)&(change>=6)&
              (rh8>=96)&(rh7>=90)&(conv>=2))
    eligible=(initial==0)&(base==0)&~prior.astype(bool)&valid
    out=eligible.astype("u1")
    out[eligible&layer&(support(layer)>=2)]=2
    out[eligible&deep&(support(deep)>=1)]=3
    out[eligible&infrared&(support(infrared)>=3)]=4
    return out


def score(field,mask,obs,lead,region):
    rows=[]
    for group in (field>0,field==2,field==3,field==4):
        ok=mask&group
        rows.extend(int(m.sum()) for m in (ok,ok&(obs>=.1),ok&(obs>=.1)&(obs<1),ok&(obs<.1)))
    logging.info("Formare +%d zona %d total/umede/slabe/uscate, eligibile și variante %s",lead,region,rows)
    return rows
