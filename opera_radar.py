"""EUMETNET OPERA NIMBUS RATE, CC BY 4.0. Extindere opțională pentru harta națională."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import logging
from urllib.request import urlopen
import numpy as np

ROOT="https://s3.r1.cloud.eumetsat.int/openradar-24h/"
PROJ="+proj=laea +lat_0=55.0 +lon_0=10.0 +x_0=1950000.0 +y_0=-2100000.0 +units=m +ellps=WGS84"
FMT="%Y%m%d%H%M"


def project(lat,lon):
    """Lambert azimutal echivalent elipsoidal WGS84. Origine la colțul NV, în metri."""
    e=np.sqrt(0.0066943799901413165)
    def q(phi):
        s=np.sin(phi)
        return (1-e*e)*(s/(1-e*e*s*s)+np.arctanh(e*s)/e)
    phi0=np.radians(55.)
    qp=q(np.pi/2)
    s0=q(phi0)/qp
    c0=np.sqrt(1-s0*s0)
    rq=6378137.*np.sqrt(qp/2)
    d=6378137.*np.cos(phi0)/(np.sqrt(1-e*e*np.sin(phi0)**2)*rq*c0)
    s=q(np.radians(np.asarray(lat,dtype=float)))/qp
    c=np.sqrt(1-s*s)
    dl=np.radians(np.asarray(lon,dtype=float)-10.)
    b=rq*np.sqrt(2/(1+s0*s+c0*c*np.cos(dl)))
    return 1950000+b*d*c*np.sin(dl), -2100000+b/d*(c0*s-s0*c*np.cos(dl))


def read(path,stamp):
    import h5py
    with h5py.File(path,"r") as h:
        w=h["where"].attrs
        meta=h["what"].attrs
        a=h["dataset1/data1/what"].attrs
        data=h["dataset1/data1/data"]
        if not (meta["object"]==b"COMP" and meta["date"]+meta["time"]==stamp.strftime(FMT+"%S").encode()
                and a["quantity"]==b"RATE" and w["projdef"].decode()==PROJ
                and w["xscale"]==w["yscale"]==2000 and data.shape==(2200,1900)
                and max(map(abs,project(w["UL_lat"],w["UL_lon"])))<1):
            raise ValueError("Format sau oră OPERA incompatibilă")
        raw=data[...].astype('f')
        rate=raw*float(a["gain"])+float(a["offset"])
        rate[raw==a["undetect"]]=0
        rate[(raw==a["nodata"])|(rate<0)|(rate>500)|~np.isfinite(rate)]=np.nan
        quality=h["dataset1/data1/quality1"]
        if (quality["how"].attrs["task"]!=b"pl.imgw.quality.qi_total" or
                quality["data"].shape!=rate.shape):
            raise ValueError("Indicator de calitate OPERA necunoscut")
        qa=quality["what"].attrs
        qi=quality["data"][...].astype("f")*float(qa["gain"])+float(qa["offset"])
        rate[~np.isfinite(qi)|(qi<=0)|(qi>1)]=np.nan
        if not np.isfinite(rate).any():
            raise ValueError("Cadru OPERA gol")
        return rate


def refresh(cache,now):
    folder=Path(cache)/"opera_v1"
    folder.mkdir(exist_ok=True,parents=True)
    for old in folder.glob("*.h5"):
        if old.stem<(now-timedelta(minutes=55)).strftime(FMT):
            old.unlink()
    target=now-timedelta(minutes=12)
    target=target.replace(minute=target.minute//15*15,second=0,microsecond=0)
    dest=folder/(target.strftime(FMT)+".h5")
    if dest.exists():
        return
    url=ROOT+target.strftime("%Y/%m/%d/OPERA/COMP/OPERA@%Y%m%dT%H%M@0@RATE.h5")
    with urlopen(url,timeout=12) as response:
        payload=response.read(12_000_001)
    if len(payload)>12_000_000 or not payload.startswith(b"\x89HDF\r\n\x1a\n"):
        raise ValueError("Fișier OPERA invalid")
    tmp=dest.with_suffix(".tmp")
    try:
        tmp.write_bytes(payload)
        read(tmp,target)
        tmp.replace(dest)
        print("OPERA RATE salvat",dest.stem,len(payload),flush=True)
    finally:
        tmp.unlink(missing_ok=True)


class Composite:
    def __init__(self,rate,age,stamp,geo):
        self.rate,self.age,self.stamp=rate,age,stamp
        lat,lon=geo
        self.lat,self.lon=lat[0,0],lon[0,0]
        self.dy,self.dx=lat[1,0]-self.lat,lon[0,1]-self.lon

    def supplement(self,points,dy,dx,members,lead,missing,valid,n,votes):
        # Sursele ANM complete și parțiale rămân intacte. Numai traiectoriile lipsă.
        rows,cols=np.nonzero(valid&(n<3))
        result=np.zeros_like(n)
        if not len(rows):
            return result
        ids=rows,cols
        total=n[ids].copy()
        wet=votes[ids].copy()
        lag=1+self.age/lead
        for bit,(u,v) in enumerate(members):
            take=np.flatnonzero(missing[ids]&(1<<bit))
            if not len(take):
                continue
            ij=rows[take],cols[take]
            sy=points[0][ij]+lag*(u*dy[ij]-v*dx[ij])
            sx=points[1][ij]+lag*(u*dx[ij]+v*dy[ij])
            x,y=project(self.lat+self.dy*sy,self.lon+self.dx*sx)
            i=np.floor(-y/2000).astype(int)
            j=np.floor(x/2000).astype(int)
            ok=(i>=0)&(i<self.rate.shape[0])&(j>=0)&(j<self.rate.shape[1])
            z=self.rate[i[ok],j[ok]]
            total[take[ok]]+=np.isfinite(z)
            wet[take[ok]]+=z>=.1
        result[ids]=np.where(total>=3,10*total+wet,0)
        return result


def latest(cache,t,geo):
    if geo is None:
        return None
    t=t.astimezone(timezone.utc)
    for path in sorted((Path(cache)/"opera_v1").glob("*.h5"),reverse=True):
        try:
            stamp=datetime.strptime(path.stem,FMT).replace(tzinfo=timezone.utc)
            age=(t-stamp).total_seconds()/60
            if 0<=age<=20:
                return Composite(read(path,stamp),age,stamp,geo)
        except Exception as err:
            logging.warning("OPERA ignorat (%s)",err)
    return None


if __name__=="__main__":
    try:
        refresh("radar_cache",datetime.now(timezone.utc))
    except Exception as err:
        print("OPERA indisponibil, continuă ANM",err,flush=True)
