"""Verificare prospectivă a semnalelor de ploaie. Nu scrie pe site."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gzip
import json
import logging
from pathlib import Path
import struct

import numpy as np
from evolutie import sample
from satelit_nori import signals
import stratiform
import faza
import formare

FIELDS = ("rh850", "rh700", "conv10", "mucape", "mucin", "nm", "wbz")
TERMS = tuple(range(150,361,30))


def hourly(folder, name, grid):
    data = gzip.decompress((folder/name).read_bytes())
    if data[:4] != b"RGD1":
        raise ValueError("Format atmosferic necunoscut")
    size, = struct.unpack_from("<I", data, 4)
    head = json.loads(data[8:8+size])
    h,w = grid["h"],grid["w"]
    if (head["h"],head["w"],head["r0"],head["c0"]) != (h,w,0,0):
        raise ValueError("Grilă incompatibilă")
    raw = np.frombuffer(data, "<i2", offset=8+size).reshape(len(head["f"]),h,w)
    result = {}
    for field,(key,scale) in zip(raw,head["f"]):
        if key in FIELDS and scale > 0:
            result[key] = np.where(field < -32700, np.nan, field.astype("f")/scale)
    result.setdefault("wbz", np.full((h,w),np.nan,dtype="f"))
    return np.stack([result[k] for k in FIELDS])


def profiles(folder, t, latlon):
    idx = json.loads((folder/"index.js").read_text(encoding="utf-8").split("=",1)[1].strip().rstrip(";"))
    issue = datetime.fromisoformat(idx["issue"].replace("Z","+00:00"))
    updated = datetime.fromisoformat(idx["updated"].replace("Z","+00:00"))
    if not issue <= updated <= t or t-issue > timedelta(hours=3):
        raise ValueError("Date atmosferice expirate sau ulterioare cadrului")
    g = idx["grid"]
    coords = [(v-g[k+"0"])/g["d"+k] for k,v in zip(("lat","lon"),latlon)]
    available = {(row["t"],row["f"]) for row in idx["leads"]}

    @lru_cache(maxsize=3)
    def at(hour):
        name = hour.strftime("v%Y%m%d%H.dat")
        if (hour.strftime("%Y-%m-%dT%H:00Z"), name) not in available:
            raise ValueError("Lipsește ora atmosferică")
        return np.stack([sample(field,coords) for field in hourly(folder,name,g)])

    def interpolate(lead):
        valid = t+timedelta(minutes=lead)
        start = valid.replace(minute=0,second=0,microsecond=0)
        if start == valid:
            return at(start)
        weight = (valid-start).total_seconds()/3600
        return (1-weight)*at(start)+weight*at(start+timedelta(hours=1))
    phase_at=faza.reader(folder,idx["updated"],coords,(g["h"],g["w"]))
    interpolate.phase=lambda lead:phase_at((t-issue).total_seconds()/3600+lead/60)
    return interpolate


def candidate(base, initial, satellite, environment):
    """Praguri experimentale. Semnal binar la 0,1 mm/h, fără probabilități."""
    rh8,rh7,conv,cape,cin,nm = environment
    ir,height,cooling,rise = satellite
    valid = ((base<=5) & np.isfinite(initial) & (initial>=0) &
             np.isfinite(satellite).all(axis=0) & np.isfinite(environment).all(axis=0) &
             (nm>=1) & (rh8>=0) & (rh8<=100) & (rh7>=0) & (rh7<=100))
    moist = (rh8>=80) & (rh7>=70) & (conv>=2)
    lift = (cape>=100) & (cin>=-75)
    growing = (height>=6) & (ir>=120) & (cooling>=10) & (rise>=1)
    fading = (height<6) & (ir<120) & (cooling<=-10) & (rise<=-1)
    rain = base>=3
    # Fără sprijin de la radar cerem semnale mai puternice din toate sursele.
    onset = ((initial<.1) & (conv>=5) & (cape>=300) & (cooling>=15) & (rise>=1.5))
    add = valid & moist & lift & growing & ((base==2) | ((base<2) & onset))
    remove = valid & (base==3) & fading & (rh8<70) & (rh7<60) & (conv<0)
    return (rain | add) & ~remove, valid


def counts(rain, wet):
    return [int(np.sum(rain & wet)), int(np.sum(rain & ~wet))]


def eligible(rows):
    # Condiții de prudență pentru test, fără efect asupra produsului public.
    if len(rows)<6 or sum(r[0]>0 for r in rows)<3:
        return False
    wet,h,f,ha,fa = np.sum([r[:5] for r in rows],axis=0)
    return wet>=20 and ha>h and fa<f


def save(path, **data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream, **data)
    tmp.replace(path)


def verify(folder,t,obs,local,actual=None):
    stamp = t.timestamp()
    scores = folder/"istoric.json"
    records = json.loads(scores.read_text()) if scores.exists() else {}
    records = {k:v for k,v in records.items() if stamp-86400 < int(k.split("/")[0]) <= stamp}
    for path in sorted(folder.glob("*.npz")):
        issue = datetime.strptime(path.stem,"%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        minutes = (t-issue).total_seconds()/60
        if minutes>360:
            path.unlink()
            continue
        if minutes not in TERMS:
            continue
        lead = int(minutes)
        with np.load(path) as old:
            if old["initial"].shape!=obs.shape:
                continue
            if str(lead) not in old:
                if f"i{lead}" in old:
                    field=old[f"i{lead}"]
                    for region,area in enumerate((~local,local)):
                        mask=area&np.isfinite(obs)&(obs>=0)
                        key=f"{int(issue.timestamp())}/fara_miscare/{lead}/{region}/independent"
                        records[key]=formare.score(field,mask,obs,lead,region)
                continue
            base,proposal,adaptive,covered = old[str(lead)]
            extra = old.get(f"s{lead}")
            weak = old.get(f"w{lead}")
            initiation = old.get(f"i{lead}")
            initial = old["initial"]
        ok = (base<=5)&np.isfinite(obs)&(obs>=0)&np.isfinite(initial)&(initial>=0)
        for region,area in enumerate((~local,local)):
            mask = ok & area
            if not mask.any():
                continue
            wet = obs[mask]>=.1
            onset = wet & (initial[mask]<.1)
            end = ~wet & (initial[mask]>=.1)
            stronger = (initial[mask]>=.1) & (obs[mask]>=2*initial[mask])
            key = f"{int(issue.timestamp())}/{lead}/{region}"
            b,p,a = base[mask]>=3,proposal[mask]>0,adaptive[mask]>0
            records[key] = [int(wet.sum()),*counts(b,wet),*counts(p,wet),*counts(a,wet),
                            int(onset.sum()),int((b&onset).sum()),int((p&onset).sum()),
                            int(covered[mask].sum()),int(mask.sum()),
                            int(end.sum()),int((b&end).sum()),int((p&end).sum()),
                            int(stronger.sum()),int((b&stronger).sum()),int((p&stronger).sum())]
            logging.info("Fuziune +%d min %s ploi, radar D/F, test D/F, adaptiv D/F, apariții, "
                         "detectate radar/test, acoperire/total, încetări și semnale radar/test, dublări și semnale radar/test %s",lead,
                         "Galați" if region else "exterior",records[key])
            records[key].extend(stratiform.score(lead,region,mask,wet,proposal,extra))
            if weak is not None and extra is not None:
                records[key].extend(faza.score(obs,actual,mask,extra[0]>0,weak[0]>0,weak[1],lead,region))
            if initiation is not None:
                records[key].extend(formare.score(initiation,mask,obs,lead,region))
    tmp = scores.with_suffix(".tmp")
    tmp.write_text(json.dumps(records))
    tmp.replace(scores)
    return records


def run(cache,t,geo,tracks,obs,center,step,sat_folder,actual=None,origin=None):
    t = t.astimezone(timezone.utc)
    if t.minute not in (0,30):
        return
    folder = Path(cache)/"fuziune_v1"
    folder.mkdir(exist_ok=True,parents=True)
    y,x = np.indices(obs.shape)*step
    local = (y-center[0])**2+(x-center[1])**2<=3600
    records = verify(folder,t,obs,local,actual)
    dest = folder/t.strftime("%Y%m%d%H%M.npz")
    if dest.exists() or (not tracks and origin is None):
        return
    if tracks:
        points = next(iter(tracks.values()))[0]
    else:
        points = np.indices(obs.shape,dtype="f")*step+np.asarray(origin)[:,None,None]
    try:
        coords = [sample(g,points) for g in geo]
        try:
            atmosphere = profiles(Path(cache)/"inst_pagina",t,coords)
        except (OSError,ValueError,KeyError):
            atmosphere = profiles(Path(cache)/"inst_anterior",t,coords)
            logging.info("Fuziune cu setul atmosferic anterior verificat la ora cadrului")
        # Fără traiectorii, testul EUMETSAT obișnuit sare peste încărcarea imaginilor.
        if not tracks:
            from satelit_nori import load
            Path(sat_folder).mkdir(exist_ok=True,parents=True)
            try:
                load(Path(sat_folder),t)
            except (OSError,ValueError):
                pass  # se poate lucra cu cele două imagini IR fără înălțimi
        images = stratiform.imagery(sat_folder,t)
    except (OSError,ValueError,KeyError,IndexError) as err:
        logging.warning("Fuziune fără date complete, rămâne radarul (%s)",err)
        return
    # Imaginile fixe măsoară evoluția locală, indiferent de deplasarea ecourilor.
    sky = signals(images,geo,points,np.zeros_like(points),1)
    result = {"initial":obs.astype("f")}
    if not tracks:
        # Fără termen de comparație radar. Nu fabricăm prognoze pentru metodele vechi.
        logging.info("Formare independentă fără traiectorii radar")
        for lead in TERMS:
            try:
                env,earlier=atmosphere(lead),atmosphere(lead-60)
            except (OSError,ValueError,KeyError,EOFError):
                continue
            empty=np.zeros_like(obs,dtype="u1")
            result[f"i{lead}"]=formare.diagnose(obs,empty,empty,sky,env,earlier)
    for lead,(points,delta,base) in tracks.items():
        try:
            env = atmosphere(lead)
        except (OSError,ValueError,KeyError,EOFError) as err:
            logging.warning("Fuziune +%d indisponibilă (%s)",lead,err)
            continue
        satellite = signals(images,geo,points,delta,lead)
        proposal,covered = candidate(base,obs,satellite,env[:6])
        new,usable,cold,partial = stratiform.band(base,obs,satellite,env,proposal)
        result[f"s{lead}"] = np.stack((new,usable,cold,partial)).astype("u1")
        light=faza.weak(base,new,usable,env,satellite)
        kinds=atmosphere.phase(lead) if hasattr(atmosphere,"phase") else np.zeros_like(base)
        kinds=np.where(light & (base<=5),kinds,0).astype("u1")
        result[f"w{lead}"]=np.stack((light,kinds)).astype("u1")
        logging.info("Slabe +%d min adăugări %d, retrageri %d, tipuri P/L/N/PI %s, incerte %d",
                     lead,(light&~new).sum(),(~light&new).sum(),np.bincount(kinds.ravel(),minlength=5)[1:].tolist(),
                     ((base<=5)&light&(kinds==0)).sum())
        try:
            earlier = atmosphere(lead-60)
        except (OSError,ValueError,KeyError,EOFError):
            logging.info("Formare +%d fără ora atmosferică precedentă",lead)
        else:
            field=formare.diagnose(obs,base,light,sky,env,earlier)
            result[f"i{lead}"]=field
            logging.info("Formare +%d eligibile %d, stratiform/convectiv/IR %s, Galați %d",lead,
                         (field>0).sum(),np.bincount(field.ravel(),minlength=5)[2:].tolist(),
                         ((field>=2)&local).sum())
        union = covered | usable
        logging.info("Stratiform +%d min acoperire %d -> %d, Galați %d -> %d, IR fără pereche CTH %d, rece %d, adăugări %d, retrageri %d",
                     lead,covered.sum(),union.sum(),(covered&local).sum(),(union&local).sum(),
                     partial.sum(),cold.sum(),(new&~proposal).sum(),(~new&proposal).sum())
        adaptive = base>=3
        for region,area in enumerate((~local,local)):
            history = [v for k,v in records.items() if k.endswith(f"/{lead}/{region}")]
            if eligible(history):
                adaptive[area] = proposal[area]
        result[str(lead)] = np.stack((base,proposal,adaptive,covered)).astype("u1")
        logging.info("Fuziune +%d min valide %d/%d, Galați %d/%d, adăugări %d, retrageri %d, schimbări adaptive %d",
                     lead,covered.sum(),(base<=5).sum(),(covered&local).sum(),((base<=5)&local).sum(),
                     (proposal&(base<3)).sum(),(~proposal&(base==3)).sum(),
                     (adaptive!=(base>=3)).sum())
    if len(result)>1:
        save(dest, **result)
