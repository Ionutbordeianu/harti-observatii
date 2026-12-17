"""Test prospectiv pe grila ANM de 8 km. Nicio scriere în directorul public."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image

MODELS = ('alaro4k0', 'arome2k0', 'icon2k5')
FMT = '%Y%m%d%H%M'
UTC = timezone.utc
# Culori exacte din legenda precip-0-sfc. Nu interpretăm intensitatea sau faza.
WET = (0x7c000c,0xa60007,0x228312,0x29a116,0x31bf1a,0x4ed437,0x80e06e,0xb2eca5,0xe4f8dc,
       0x990008,0xb60005,0x970984,0xb00793,0xd74bbd,0xe87dd4,0xf9b0ec,0xffd6f9,0xffefff,
       0xf62500,0xfb4a00,0xfe801b,0x3d7dcb,0x5c9ded,0x7cb7ff,0x9dcbff,0xbedfff,0xdff3ff)
GRAY = (120,133,147,161,174,189,200,214,227,242,255)


def classify(pixels):
    r,g,b,a = pixels.astype('i4').T
    wet = (a==255) & np.isin((r<<16)+(g<<8)+b,WET)
    cloud = (r==g)&(g==b)&np.isin(r,GRAY)&(a==np.where(r==120,180,np.where(r==133,167,154)))
    return np.where(wet,1,np.where(cloud,0,-1)).astype('i1')


def get(url,limit):
    with urlopen(url,timeout=4) as response:
        data=response.read(limit+1)
    if len(data)>limit:
        raise ValueError('răspuns prea mare')
    return data


def metadata(tag,issue):
    data=json.loads(get('https://tilesources-b.imgw.pl/'+tag+'/metadata.json',16384))
    run=datetime.strptime(data['metadata-when'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=UTC)
    age=(issue-run).total_seconds()/3600
    if data['name']!=tag or not 0<=age<=18:
        raise ValueError('termen incorect sau rulare în afara ferestrei')
    return run


def tiles(lat,lon):
    x=((lon+180)/360*16384).astype(int)
    y=((1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)*8192).astype(int)
    keys=(y//256)*64+x//256
    for key in np.unique(keys):
        idx=np.flatnonzero(keys==key)
        yield int(key//64),int(key%64),idx,y[idx]%256,x[idx]%256


def tile(tag,part):
    row,col,idx,y,x=part
    url=f'https://tilesources-a.imgw.pl/tileserver.php?/index.json?/{tag}/6/{row}/{col}.png'
    try:
        with Image.open(BytesIO(get(url,400000))) as image:
            if image.size!=(256,256) or image.format!='PNG':
                raise ValueError('format')
            pixels=np.asarray(image.convert('RGBA'))[y,x]
            return idx,classify(pixels),rain_class(pixels)
    except (OSError,ValueError):
        return idx,-1


def save(path,**values):
    temp=path.with_suffix('.tmp')
    with temp.open('wb') as stream:
        np.savez_compressed(stream,**values)
    temp.replace(path)


def collect(folder,issue,valid,model,parts,size,pool):
    tag=model+'-precip-0-sfc-'+valid.strftime('%Y%m%dT%H%M00Z')
    run=metadata(tag,issue)
    path=folder/(tag+'_'+run.strftime(FMT)+'.npz')
    if path.exists():
        with np.load(path) as old:
            data=old['signal'] if 'rain_class' in old else np.empty(0)
        if data.shape==(size,):
            return data,run
    data=np.full(size,-1,'i1')
    complete=True
    rain=np.zeros(size,'u1')
    for idx,signal,*classes in pool.map(lambda part:tile(tag,part),parts):
        if classes:
            rain[idx]=classes[0]
        if np.isscalar(signal):
            complete=False
        data[idx]=signal
    if not (data>=0).any() or metadata(tag,issue)!=run:
        raise ValueError('strat absent sau rulare schimbată')
    if complete:
        save(path,signal=data,rain_class=rain)
    return data,run


def counts(pred,obs,mask):
    ok=mask & np.isfinite(obs) & (obs>=0)
    wet=obs>=.1
    return [int(np.sum(ok & x)) for x in (ok,wet,wet&pred,~wet&pred,wet&(obs<1)&pred)]


def combine(base,signals,weights):
    # Schimbăm doar voturile ANM 2/5 și 3/5. Două modele trebuie să confirme.
    eligible=(base<=5)&((signals>=0).sum(axis=0)>=2)
    w=weights[:,None]*(signals>=0)
    support=(w*(signals==1)).sum(axis=0)/np.maximum(w.sum(axis=0),1e-8)
    forecast=base>=3
    up=eligible&(base==2)&(support>=.65)&((signals==1).sum(axis=0)>=2)
    down=eligible&(base==3)&(support<=.35)&((signals==0).sum(axis=0)>=2)
    return eligible,(forecast|up)&~down


def score(rows,stamp,lead,base,signals,weights,obs,group):
    band='4-6' if lead>=240 else '2-4'
    for i,name in enumerate(MODELS):
        ok=(signals[i]>=0)&(base<=5)
        if ok.any():
            rows.append([stamp,band,group,name,lead,counts(base>=3,obs,ok),counts(signals[i]==1,obs,ok)])
    ok,new=combine(base,signals,weights)
    if ok.any():
        rows.append([stamp,band,group,'mix',lead,counts(base>=3,obs,ok),counts(new,obs,ok)])


def weight(rows,model,age,band):
    samples=[r for r in rows if r[1:4]==[band,'recent',model]]
    factor=1.
    if len({r[0] for r in samples if r[6][1]})>=12:
        _,wet,hits,false,_=np.sum([r[6] for r in samples],axis=0)
        if wet>=100:
            factor=.75+.5*hits/(wet+false)
    return factor/(1+age/12)


def verify(folder,t,obs):
    log=folder/'scores.json'
    rows=json.loads(log.read_text()) if log.exists() else []
    stamp=t.strftime(FMT)
    rows=[r for r in rows if (t-timedelta(days=14)).strftime(FMT)<=r[0]<stamp]
    for path in sorted(folder.glob('f*.npz')):
        start=datetime.strptime(path.stem[1:],FMT).replace(tzinfo=UTC)
        lead=int((t-start).total_seconds()/60)
        if lead>360:
            path.unlink()
        elif lead>=150 and obs is not None:
            with np.load(path) as data:
                key=str(lead)
                if key not in data or data[key].shape!=obs.shape:
                    continue
                signals=data['s'+key]
                age=data['a'+key]
                for group,mask in [('recent',age<=12),('vechi',age>12)]:
                    score(rows,stamp,lead,data[key],np.where(mask[:,None],signals,-1),
                          data['w'+key],obs,group)
    tmp=log.with_suffix('.tmp')
    tmp.write_text(json.dumps(rows))
    tmp.replace(log)
    for group in ('recent','vechi'):
        for band in ('2-4','4-6'):
            selected=[r for r in rows if r[1:4]==[band,group,'mix']]
            if selected:
                old,new=np.sum([[r[5],r[6]] for r in selected],axis=0)
                print('IMGW',group,band,'h, 14 zile, puncte/umede/detecții/false/detecții slabe ANM',
                      old.tolist(),'mix',new.tolist(),flush=True)
    return rows


def run(cache,t,grid,mask,obs):
    from tendinta import LEADS,use_evolution
    folder=cache/'imgw_test_v1'
    folder.mkdir(exist_ok=True)
    dest=folder/('f'+t.strftime(FMT)+'.npz')
    if dest.exists():
        return
    for path in folder.glob('*-precip-*.npz'):
        if path.name.split('-')[-1].split('_')[0]<t.strftime('%Y%m%dT%H%M00Z'):
            path.unlink()
    rows=verify(folder,t,obs)
    source=cache/'gl6_v1'/(t.strftime(FMT)+'.npz')
    if not source.exists():
        print('IMGW fără referință ANM completă pentru emitere',flush=True)
        return
    parts=list(tiles(grid[0][mask],grid[1][mask]))
    results={}
    with np.load(source) as ref, ThreadPoolExecutor(6) as pool, ThreadPoolExecutor(3) as models:
        for lead in (360,330,240,270,180,150,300,210):
            if lead not in LEADS:
                continue
            valid=t+timedelta(minutes=lead)
            key=str(lead)
            if valid.minute or key not in ref:
                continue
            alt=ref['e'+key] if 'e'+key in ref else None
            base=(alt if use_evolution(lead,alt) else ref[key])[mask]
            signals=np.full((3,len(base)),-1,'i1')
            ages=np.full(3,np.nan)
            weights=np.zeros(3)
            tasks=[models.submit(collect,folder,t,valid,m,parts,len(base),pool) for m in MODELS]
            for i,model in enumerate(MODELS):
                try:
                    data,run_time=tasks[i].result()
                except (OSError,ValueError,KeyError,TypeError) as err:
                    print('IMGW',model,lead,'indisponibil',err,flush=True)
                    continue
                signals[i]=data
                ages[i]=(t-run_time).total_seconds()/3600
                weights[i]=weight(rows,model,ages[i],'4-6' if lead>=240 else '2-4')
            if (signals>=0).any():
                results.update({key:base,'s'+key:signals,'a'+key:ages,'w'+key:weights})
                print('IMGW +%d min, puncte pe modele'%lead,(signals>=0).sum(axis=1).tolist(),
                      'vârste h',ages.tolist(),flush=True)
                save(dest,**results)  # păstrează termenele complete dacă expiră bugetul


# Intensitate în mm/h. Doar ploaie lichidă în clase închise.
# 0 = fără estimare cantitativă, inclusiv pixel transparent sau fază mixtă.
RAIN_MM = np.array([np.nan,.15,.35,.75,1.5,3.5,7.5,12.5,22.5],dtype='f4')
LIMITS = ((39.,32.971),(45.305,28.364),(45.45,28.03))


def rain_class(pixels):
    r,g,b,a = pixels.astype('i4').T
    rgb=(r<<16)+(g<<8)+b
    out=np.zeros(len(rgb),'u1')
    for i,color in enumerate(WET[8:0:-1],1):
        out[(a==255)&(rgb==color)]=i
    return out


class RoadRain:
    """Reutilizează exclusiv datele verificate și salvate după radar."""
    def __init__(self,cache,issue,lat,lon,national=None,include_dry=False):
        self.include_dry=include_dry
        from tendinta import STEP
        from miscare_opera import national_mask
        self.step=STEP
        self.issue=issue
        self.folder=Path(cache)/'imgw_test_v1'
        full_lat,full_lon=national if national is not None else (lat,lon)
        self.grid=(full_lat[::STEP,::STEP],full_lon[::STEP,::STEP])
        self.audit={}
        self.y=np.floor(.5+(lat[:,0]-full_lat[0,0])/(full_lat[STEP,0]-full_lat[0,0])).astype(int)
        self.x=np.floor(.5+(lon[0,:]-full_lon[0,0])/(full_lon[0,STEP]-full_lon[0,0])).astype(int)
        self.mask=national_mask(str(Path(__file__).parent/'radar/harta_ro.js'),self.grid)
        self.hours={}
        self.lat,self.lon=lat,lon

    def hour(self,t):
        if t in self.hours:
            return self.hours[t]
        result={}
        for i,name in enumerate(MODELS):
            prefix=name+'-precip-0-sfc-'+t.strftime('%Y%m%dT%H0000Z_')
            for path in sorted(self.folder.glob(prefix+'*.npz'),reverse=True):
                try:
                    run=datetime.strptime(path.stem.split('_')[-1],FMT).replace(tzinfo=UTC)
                    if not timedelta(0)<=self.issue-run<=timedelta(hours=18):
                        continue
                    with np.load(path,allow_pickle=False) as data:
                        codes=data['rain_class']
                        if codes.shape!=(self.mask.sum(),) or codes.dtype!=np.uint8 or codes.max()>=len(RAIN_MM):
                            continue
                        field=np.full(self.mask.shape,np.nan,'f4')
                        mm=RAIN_MM[codes]
                        if self.include_dry:
                            mm=np.where(data['signal']==0,0.,mm)
                        field[self.mask]=mm
                        south,east=LIMITS[i]
                        field[(self.grid[0]<=south)|(self.grid[1]>=east)]=np.nan
                        result[i]=(run,field)
                    break
                except (KeyError,ValueError,OSError):
                    continue
        self.hours[t]=result
        return result

    def adjust(self,t,rain,snow,frz):
        if not timedelta(hours=2)<=t-self.issue<=timedelta(hours=6):
            return rain,0
        hour=t.replace(minute=0,second=0,microsecond=0)
        fraction=(t-hour).total_seconds()/3600
        left=self.hour(hour)
        right=self.hour(hour+timedelta(hours=1)) if fraction else left
        # Fiecare pereche trebuie să confirme aceeași fază și intensități apropiate.
        fields={}
        for i in left.keys() & right.keys():
            run,a=left[i]
            other,b=right[i]
            if run==other:
                fields[i]=a+(b-a)*fraction
        self.audit={"modele":[MODELS[i] for i in sorted(fields)],"confirmate":0,"ajustate":0}
        if len(fields)<2:
            return rain,0
        # Cel mai apropiat nod al grilei experimentale, fără extrapolare la margine.
        y,x=self.y,self.x
        ny,nx=self.mask.shape
        valid=((y[:,None]>=0)&(y[:,None]<ny)&(x>=0)&(x<nx))
        index=np.ix_(np.clip(y,0,ny-1),np.clip(x,0,nx-1))
        total=np.zeros_like(rain,dtype='f4')
        votes=np.zeros(rain.shape,'u1')
        for i,field in fields.items():
            value=field[index]
            south,east=LIMITS[i]
            ok=valid&(self.lat>south)&(self.lon<east)&(value>=.5*rain)&(value<=2*rain)
            total[ok]+=value[ok]
            votes[ok]+=1
        use=(votes>=2)&(rain>=.1)&(snow==0)&(~np.asarray(frz,bool))&np.isfinite(rain)
        self.audit["confirmate"]=int(use.sum())
        if not use.any():
            return rain,0
        out=rain.copy()
        # Pondere experimentală 10%, abatere maximă ±5% față de ploaia de bază.
        ratio=total[use]/votes[use]/rain[use]
        out[use]*=np.clip(1+.1*(ratio-1),.95,1.05)
        changed=int(np.count_nonzero(out[use]!=rain[use]))
        self.audit["ajustate"]=changed
        return out,changed


def audit_history(cache,grid,mask):
    """Numai diagnostic. Nu substituim pixelii pierduți cu estimări."""
    from tendinta import use_evolution
    folder=cache/'imgw_test_v1'
    source=folder/'scores.json'
    if not source.exists():
        return
    marker=folder/'audit46.txt'
    version=str(source.stat().st_size)
    if marker.exists() and marker.read_text()==version:
        return
    rows=json.loads(source.read_text())
    records={(r[0],r[4],r[3]):r for r in rows if r[1:3]==['4-6','recent']}
    samples=sorted((s,h,r) for (s,h,m),r in records.items() if m=='mix' and r[5][1])
    print('IMGW istoric 4-6: ora UTC, termen, umede, detectate, false, modele [umede,detectate,false]; '
          'cadre disponibile: toate punctele umede ANM pe teritoriul țării, voturi 0..5, inițial uscate, slabe',flush=True)
    for s,h,r in samples[-96:]:
        t=datetime.strptime(s,FMT).replace(tzinfo=UTC)
        previous=t-timedelta(minutes=h)
        models=[records[s,h,m][6][1:4] if (s,h,m) in records else None for m in MODELS]
        info=[s,h,r[5][1:4],r[6][1:4],models]
        try:
            path=cache/'gl6_v1'
            with np.load(path/(previous.strftime(FMT)+'.npz')) as issue,np.load(path/(s+'.npz')) as target:
                alt=issue.get('e'+str(h))
                votes=alt if use_evolution(h,alt) else issue[str(h)]
                initial=issue['initial']
                obs=target['initial']
                wet=mask&(votes<=5)&np.isfinite(obs)&(obs>=.1)
                info.append([int(wet.sum()),np.bincount(votes[wet],minlength=6).tolist(),
                             int((wet&(initial<.1)).sum()),int((wet&(obs<1)).sum())])
        except (OSError,ValueError,KeyError):
            pass
        print('IMGW46H',json.dumps(info,separators=(',',':')),flush=True)
    marker.write_text(version)


def main():
    key=json.loads(Path('radar/galati.js').read_text().split('=',1)[1].strip().rstrip(';'))['key']
    t=datetime.strptime(key,FMT).replace(tzinfo=UTC)
    due=t.minute in (0,30) and 0<=(datetime.now(UTC)-t).total_seconds()<1500
    if not due and Path('radar_cache/imgw_test_v1/audit46.txt').exists():
        return
    import radar_galati as radar
    from miscare_opera import national_mask
    from tendinta import STEP
    grid=tuple(g[radar.PSL][::STEP,::STEP] for g in (radar.GLAT,radar.GLON))
    mask=national_mask('radar/harta_ro.js',grid)
    try:
        audit_history(Path(radar.CACHE),grid,mask)
    except Exception as exc:
        print('IMGW diagnostic indisponibil',exc,flush=True)
    if not due:
        return
    obs=radar.load_comp(key)
    run(Path(radar.CACHE),t,grid,mask,None if obs is None else obs[radar.PSL][::STEP,::STEP][mask])


if __name__=='__main__':
    main()
