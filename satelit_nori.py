"""Experiment EUMETSAT EUMETView. Datele WMS sunt clase vizuale, nu sondaje."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from io import BytesIO
import logging
from pathlib import Path
import re
from urllib.request import urlopen

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter
from scipy.spatial import cKDTree
from evolutie import sample

URL = ("https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.3.0&request=GetMap"
       "&layers={}&styles={}&crs=EPSG:4326&bbox=42,18,50,32&width=512&height=392"
       "&format=image/png&transparent=true&time={}")
LAYERS = {"ir": ("mtg_fd:ir105_hrfi", "mtg_fd_ir105_hrfi_grayscale"),
          "ct": ("msg_fes:cth", "")}
# GetLegendGraphic msg_fes:cth, 65 repere echidistante pe scara 320–16000 m.
COLORS = """000000 1a0b00 351700 4f2300 692d05 7a242a 8c1b4f 9d1275 ae099a be01bd
9a00cc 7500d8 5400e3 2f00ef 0f00fb 0013ff 002dff 0045ff 005cff 0074ff 008dff
00a3ff 00beff 00d7ff 00eeff 00f7ea 00f0c2 00e38f 00d65c 00ca32 05c511
1bc500 34cc00 4dd200 63d800 7ddf00 93e400 aeea00 c6f100 dcf600 f5fa00
fef100 fed600 feb800 fea800 fe8d00 fe7a00 fe5e00 fe3f00 fe2f00 fe1600
fa0b08 e92525 d83f3f c56060 b28080 a69b9b a9a9a9 b7b7b7 c1c1c1 d0d0d0
dadada e6e6e6 f3f3f3 ffffff"""
PALETTE = cKDTree(np.frombuffer(bytes.fromhex(COLORS), 'u1').reshape(-1,3))


def decode(data, kind):
    with Image.open(BytesIO(data)) as im:
        if im.format != 'PNG' or im.size != (512,392):
            raise ValueError("format WMS neașteptat")
        rgba = np.asarray(im.convert("RGBA"))
    valid = rgba[:,:,3] == 255
    rgb = rgba[:,:,:3]
    if kind == "ir":
        valid &= np.ptp(rgb, axis=2) == 0
        value = rgb[:,:,0].astype("f")  # mai luminos = mai rece
    else:
        distance, index = PALETTE.query(rgb)
        valid &= distance <= 35
        value = (0.32 + index*.245).astype("f")
    if not valid.any():
        raise ValueError("imagine fără valori recunoscute")
    # Medie pe vecinătate pentru a limita decalajele dintre cei doi sateliți.
    weight = uniform_filter(valid.astype("f"), 5, mode="constant")
    mean = uniform_filter(np.where(valid,value,0), 5, mode="constant")
    return np.where(valid & (weight >= .6), mean/np.maximum(weight,.01), np.nan)


def frame(folder, when, kind):
    stamp = when.strftime("%Y-%m-%dT%H:%M:00Z")
    path = folder / (when.strftime("%Y%m%d%H%M")+kind+".png")
    if path.exists():
        try:
            return decode(path.read_bytes(), kind)
        except (OSError, ValueError):
            path.unlink()
    with urlopen(URL.format(*LAYERS[kind],stamp), timeout=8) as response:
        warning = response.headers.get("Warning","")
        times = re.findall(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d',warning)
        if warning and (not times or any(s != stamp[:-1] for s in times)):
            raise ValueError("ora WMS substituită: "+warning)
        data = response.read(2_000_001)
    if len(data)>2_000_000:
        raise ValueError("imagine prea mare")
    field = decode(data,kind)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return field


def load(folder,t):
    t = t.astimezone(timezone.utc)
    wanted = [(t-timedelta(minutes=m),k) for m in (30,60) for k in ("ir","ct")]
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(lambda p: frame(folder,*p),wanted))


def signals(images, geo, points, delta, lead):
    """Prelungire în amonte cu viteza medie a traiectoriei radar."""
    lat,lon = geo
    result = []
    for lag, fields in ((30,images[:2]),(60,images[2:])):
        p = points + delta*(1+lag/lead)
        y = (50-sample(lat,p))*49-.5
        x = (sample(lon,p)-18)*(512/14)-.5
        result.extend(sample(f,(y,x)) for f in fields)
    ir,h,old_ir,old_h = result
    return ir,h,ir-old_ir,h-old_h


def adjust(base,ir,h,cooling,rise):
    # Schimbăm doar majoritățile fragile. Nu inventăm ecouri sub cirrus.
    result = base.copy()
    growth = (h>=6) & (ir>=120) & (cooling>=10) & (rise>=1)
    decay = (h<6) & (ir<120) & (cooling<=-10) & (rise<=-1)
    result[(base==2)&growth] = 3
    result[(base==3)&decay] = 2
    return result


def compare(base, candidate, obs):
    valid = (base<=5) & (candidate<=5) & np.isfinite(obs) & (obs>=0)
    wet = obs[valid]>=.1
    def counts(a):
        rain = a[valid]>=3
        return (rain & wet).sum(), (rain & ~wet).sum()
    return np.array([valid.sum(),wet.sum(),*counts(base),*counts(candidate)])


def experiment(cache,t,geo,tracks,obs,center,step):
    folder = Path(cache)/"nori_v1"
    folder.mkdir(exist_ok=True,parents=True)
    t = t.astimezone(timezone.utc)
    for path in folder.glob("*.png"):
        if path.name[:12] < (t-timedelta(hours=2)).strftime("%Y%m%d%H%M"):
            path.unlink()
    for path in folder.glob("*.npz"):
        if path.stem < (t-timedelta(hours=6)).strftime("%Y%m%d%H%M"):
            path.unlink()
    y,x = np.indices(obs.shape)*step
    local = (y-center[0])**2+(x-center[1])**2 <= 3600
    file = folder/"scor.npy"
    rows = np.load(file) if file.exists() else np.empty((0,9))
    rows = rows[(rows[:,0]>t.timestamp()-86400)&(rows[:,0]<=t.timestamp())]
    for lead in range(240,361,30):
        issue = t-timedelta(minutes=lead)
        path = folder/(issue.strftime("%Y%m%d%H%M")+".npz")
        if not path.exists():
            continue
        with np.load(path) as old:
            b,s = old[str(lead)]
        if b.shape != obs.shape:
            continue
        for region,mask in enumerate((np.ones_like(local),local)):
            key = [issue.timestamp(),lead,region]
            if not (rows[:,:3]==key).all(axis=1).any():
                rows = np.vstack([rows,np.r_[key,compare(b[mask],s[mask],obs[mask])]])
            group = rows[(rows[:,1]==lead)&(rows[:,2]==region)]
            n,w,h,f,hs,fs = group[:,3:].sum(axis=0)
            logging.info("EUMETSAT +%d min %s, %d emiteri, %d puncte, %d umede. "
                         "Detecții/alarme false radar %d/%d, cu satelit %d/%d",
                         lead,"Galați" if region else "național",len(group),n,w,h,f,hs,fs)
    with file.with_suffix(".tmp").open("wb") as stream:
        np.save(stream,rows)
    file.with_suffix(".tmp").replace(file)
    dest = folder/(t.strftime("%Y%m%d%H%M")+".npz")
    if not tracks or dest.exists():
        return
    images = load(folder,t)
    snapshot = {}
    for lead,(points,delta,base) in tracks.items():
        features = signals(images,geo,points,delta,lead)
        candidate = adjust(base,*features)
        snapshot[str(lead)] = np.stack((base,candidate))
        logging.info("EUMETSAT +%d min, %d traiectorii valide, %d modificări în test",
                     lead,(np.isfinite(features).all(axis=0)&(base<=5)).sum(),(candidate!=base).sum())
    with dest.with_suffix(".tmp").open("wb") as stream:
        np.savez_compressed(stream,**snapshot)
    dest.with_suffix(".tmp").replace(dest)
