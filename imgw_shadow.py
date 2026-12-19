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


def initiation(base,signals,ages,near,near_ages,mask,initial,physical):
    """Ipoteză testată separat. Niciun câmp de observații de la ora verificării."""
    from scipy.ndimage import convolve
    recent=(ages>=0)&(ages<=12)
    same=recent & np.isfinite(near_ages) & (near_ages==ages)
    wet=(signals==1)&recent[:,None]
    sustained=(wet & (near==1) & same[:,None]).sum(axis=0)>=2
    count=wet.sum(axis=0)
    # Vecini reali pe grila națională, fără a lega poziții consecutive din vectorul comprimat.
    field=np.zeros(mask.shape,'i2')
    field[mask]=count>=2
    neighbors=convolve(field,np.ones((3,3),'i2'),mode='constant',cval=0)-field
    coherent=neighbors[mask]>=3
    corroborated=(count==3)|physical|((base==1)&(initial>=.1))
    return (base<=1)&np.isfinite(initial)&(initial>=0)&sustained&coherent&corroborated


def trial(cache,t,mask,results,initial):
    from contextlib import nullcontext
    source=cache/'fuziune_v1'/(t.strftime(FMT)+'.npz')
    with np.load(source) if source.exists() else nullcontext({}) as fusion:
        for lead in (240,270,300,330,360):
            key=str(lead)
            if key not in results:
                continue
            physical=np.zeros(initial.shape,bool)
            if 'i'+key in fusion:
                physical |= fusion['i'+key][mask]>=2
            if 'w'+key in fusion:
                physical |= fusion['w'+key][0][mask].astype(bool)
            add=np.zeros_like(physical)
            for neighbor in (str(lead-60),str(lead+60)):
                if neighbor in results:
                    add |= initiation(results[key],results['s'+key],results['a'+key],
                                      results['s'+neighbor],results['a'+neighbor],mask,initial,physical)
            results['trial'+key]=add
            results['initial_wet']=np.where(np.isfinite(initial)&(initial>=0),initial>=.1,255).astype('u1')
            print('IMGW46 test +%d min: %d adăugări propuse'%(lead,add.sum()),flush=True)


def audit_trial(rows,data,key,stamp,obs):
    base=data[key]
    age=data['a'+key]
    signals=np.where(((age>=0)&(age<=12))[:,None],data['s'+key],-1)
    ok,old=combine(base,signals,data['w'+key])
    ok &= np.isfinite(obs)&(obs>=0)
    missed=ok&~old&(obs>=.1)
    after=old|data['trial'+key]
    support=(signals==1).sum(axis=0)
    record=[stamp,'4-6','recent','init_v1',int(key),counts(old,obs,ok),counts(after,obs,ok),
            np.bincount(base[missed],minlength=6).tolist(),np.bincount(support[missed],minlength=4).tolist(),
            int((missed&(data['initial_wet']==0)).sum()),int((missed&(obs<1)).sum())]
    rows.append(record)
    print('IMGW46 verificare [ora,bandă,grup,test,termen,vechi,nou,voturi radar și IMGW la ratări,'
          'inițial uscate,slabe]',record,flush=True)


def trial_summary(rows):
    # Nu schimbă prognoza publică. Comparație pereche inclusiv în orele uscate.
    sub=[r for r in rows if r[3]=='init_v1']
    if not sub:
        return
    before,after=np.sum([[r[5],r[6]] for r in sub],axis=0)
    print('IMGW46 perechi',len(sub),'N/umede/detecții/false/slabe',before.tolist(),after.tolist(),
          'alarme false suplimentare',int(after[3]-before[3]),flush=True)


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
                if lead>=240 and 'trial'+key in data:
                    audit_trial(rows,data,key,stamp,obs)
                signals=data['s'+key]
                age=data['a'+key]
                for group,mask in [('recent',age<=12),('vechi',age>12)]:
                    score(rows,stamp,lead,data[key],np.where(mask[:,None],signals,-1),
                          data['w'+key],obs,group)
    trial_summary(rows)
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


        if results and 'initial' in ref:
            try:
                trial(cache,t,mask,results,ref['initial'][mask])
                save(dest,**results)
            except Exception as exc:
                print('IMGW46: test omis',exc,flush=True)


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
    """Corecția de ploaie IMGW pentru Drumuri (+2 … +6 h). 19.12.2026: citește grila comună IMGW de 2,3 km publicată
       de imgw.py (imgw/grila/<model>.bin, aceeași grilă ca paginile ALADIN, ICON, ECMWF), nu mai eșantionul de 8 km
       din imgw_test_v1; fiecare punct de drum (500 m / 1 km Galați, 2 km țară) ia celula de 2,3 km în care cade."""
    GRID_URL = 'https://ionutbordeianu.github.io/harti-observatii/imgw/grila/'
    CODES = ('alaro4k0', 'arome2k0', 'icon2k5')            # aceeași ordine ca MODELS
    _files = {}

    def __init__(self,cache,issue,lat,lon,national=None,include_dry=False):
        self.include_dry=include_dry
        self.issue=issue
        self.audit={}
        self.hours={}
        self.lat,self.lon=np.asarray(lat,float),np.asarray(lon,float)
        self.grid=None

    def _load(self,i):
        code=self.CODES[i]
        if code not in RoadRain._files:
            import gzip
            try:
                raw=gzip.decompress(get(self.GRID_URL+code+'.bin?t=%d'%int(datetime.now(UTC).timestamp()//600),8_000_000))
                k=raw.index(b'\n');head=json.loads(raw[:k])
                lat0,lon0,dlat,dlon,ny,nx=head['grid']
                planes=np.frombuffer(raw[k+1:],np.uint8).reshape(len(head['hours']),ny,nx)
                RoadRain._files[code]=(head,planes)
            except (OSError,ValueError,KeyError) as err:
                print('IMGW drumuri: grila',code,'indisponibilă',err,flush=True)
                RoadRain._files[code]=None
        return RoadRain._files[code]

    def hour(self,t):
        if t in self.hours:
            return self.hours[t]
        result={}
        key=t.strftime('%Y%m%d%H')
        for i,name in enumerate(MODELS):
            f=self._load(i)
            if f is None:
                continue
            head,planes=f
            n=next((n for n,h in enumerate(head['hours']) if h['valid']==key),None)
            if n is None:
                continue
            run=datetime.strptime(head['hours'][n]['run'],'%Y%m%d%H').replace(tzinfo=UTC)
            if not timedelta(0)<=self.issue-run<=timedelta(hours=18):
                continue
            lat0,lon0,dlat,dlon,ny,nx=head['grid']
            jj=np.floor(.5+(self.lat-lat0)/dlat).astype(int);ii=np.floor(.5+(self.lon-lon0)/dlon).astype(int)
            ok=(jj>=0)&(jj<ny)&(ii>=0)&(ii<nx)
            c=planes[n][np.clip(jj,0,ny-1),np.clip(ii,0,nx-1)].astype(int)
            # doar ploaia lichidă în clase închise (codurile 1–8 = aceleași 8 clase ca RAIN_MM); uscat = 0 numai la cerere
            mm=np.where((c>=1)&(c<=8),RAIN_MM[np.clip(c,0,8)],np.nan)
            if self.include_dry:
                mm=np.where(c==0,0.,mm)
            mm=np.where(ok,mm,np.nan).astype('f4')
            south,east=LIMITS[i]
            mm[(self.lat<=south)|(self.lon>=east)]=np.nan
            result[i]=(run,mm)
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
        total=np.zeros_like(rain,dtype='f4')
        votes=np.zeros(rain.shape,'u1')
        for i,value in fields.items():
            south,east=LIMITS[i]
            ok=np.isfinite(value)&(self.lat>south)&(self.lon<east)&(value>=.5*rain)&(value<=2*rain)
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


def replay46(cache,mask,records):
    """Teste pe întreaga mască națională, inclusiv termenele complet uscate.
    Nu putem reconstitui retroactiv masca comună IMGW doar din scoruri."""
    from tendinta import use_evolution
    from scipy.ndimage import convolve
    from functools import lru_cache
    @lru_cache(maxsize=32)
    def frame(t):
        path=cache/'gl6_v1'/(t.strftime(FMT)+'.npz')
        if not path.exists():
            return {}
        with np.load(path) as old:
            return {k:old[k] for k in old.files if k=='initial' or k.lstrip('e').isdigit()}
    kernel=np.ones((3,3),'i2')
    rows=[]
    for s,h,kind in sorted(records)[-480:]:
        if kind!='mix':
            continue
        t=datetime.strptime(s,FMT).replace(tzinfo=UTC)
        issue=t-timedelta(minutes=h)
        valid,old=frame(t),frame(issue)
        if 'initial' not in valid or str(h) not in old or 'initial' not in old:
            continue
        alt=old.get('e'+str(h))
        v=alt if use_evolution(h,alt) else old[str(h)]
        obs=valid['initial']
        initial=old['initial']
        ok=mask&(v<=5)&np.isfinite(obs)&(obs>=0)
        wet=ok&(obs>=.1)
        baseline=v>=3
        # Gradele de acord și persistența sunt disponibile la emitere.
        one=(v>=1)&(v<=5)
        adj=convolve(one.astype('i2'),kernel,mode='constant',cval=0)-one
        prior=frame(issue-timedelta(minutes=30)).get('initial')
        stable=(initial>=.1)&(prior>=.1) if prior is not None else np.zeros_like(mask)
        variants=(baseline,one,baseline|(v==2),baseline|((v>=1)&(adj>=4)&stable),
                  baseline|stable,baseline|((alt>=3)&(alt<=5)) if alt is not None else baseline)
        results=[[int((wet&p).sum()),int((ok&~wet&p).sum())] for p in variants]
        rows.append([s,h,int(ok.sum()),int(wet.sum()),results])
    if rows:
        print('IMGW46R național D/F: referință, prag 1, prag 2, vecini+persistență, persistență, evoluție',flush=True)
        for day in sorted({r[0][:8] for r in rows}):
            selected=[r for r in rows if r[0][:8]==day]
            print('IMGW46R',day,len(selected),sum(r[2] for r in selected),sum(r[3] for r in selected),
                  np.sum([r[4] for r in selected],axis=0).tolist(),flush=True)


def audit_history(cache,grid,mask):
    """Numai diagnostic. Nu substituim pixelii pierduți cu estimări."""
    from tendinta import use_evolution
    folder=cache/'imgw_test_v1'
    source=folder/'scores.json'
    if not source.exists():
        return
    marker=folder/'audit46.txt'
    version='r2-'+str(source.stat().st_size)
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
    replay46(cache,mask,records)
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
