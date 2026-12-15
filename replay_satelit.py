"""Reevaluare radar și EUMETSAT la 4–6 ore cu un cache WMS separat, ore UTC."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import numpy as np
import radar_galati as R
from replay_ploaie import read
from tendinta import paired
from satelit_nori import load, signals, adjust, compare


def replay(bank,stations,cache,start,stop):
    cache.mkdir(parents=True,exist_ok=True)
    frames = {datetime.strptime(p.stem,"b_%Y%m%d%H%M").replace(tzinfo=timezone.utc):p
              for p in bank.glob("b_*.npz")}
    site = np.array([[R.GI-round((s[3]-R.CENTER[0])*R.KY), R.GJ+round((s[2]-R.CENTER[1])*R.KX)]
                     for s in stations["st"]]).T
    y,x = np.mgrid[-60:61:4,-60:61:4]
    local = np.stack((y+R.GI,x+R.GJ))[:,x*x+y*y<=3600]
    coords = np.hstack((site,local))
    rows = {}
    issues = 0
    for t in sorted(frames):
        if t.minute not in (0,30) or not start<=t<=stop-timedelta(hours=4):
            continue
        rate = read(frames[t])
        before = {m:read(frames[t-timedelta(minutes=m)]) for m in (10,30,60)
                  if t-timedelta(minutes=m) in frames}
        if 10 not in before or t-timedelta(minutes=5) not in frames or (rate>=.1).sum()<200:
            continue
        mot = R.motion_field([before[10],rate],10)
        if mot is None:
            continue
        images = load(cache,t)
        tracks = {}
        for _ in paired(rate,mot,R.PSL,before,rate,coords,tracks):
            pass
        issues += 1
        for lead,(points,delta,b) in tracks.items():
            target = t+timedelta(minutes=lead)
            if target not in frames or target>stop:
                continue
            obs = read(frames[target])[R.PSL][tuple(coords)]
            f = signals(images,(R.GLAT,R.GLON),points,delta,lead)
            s = adjust(b,*f)
            covered = np.isfinite(f).all(axis=0) & (b<=5) & np.isfinite(obs) & (obs>=0)
            for region,sl in enumerate((slice(None,site.shape[1]),slice(site.shape[1],None))):
                for term in (lead,0):
                    row = rows.setdefault((region,term),np.zeros(8,dtype=int))
                    row += np.r_[1,covered[sl].sum(),compare(b[sl],s[sl],obs[sl])]
    print("Emiteri",issues)
    print("zona,min,perechi,acoperite,total,umede,detectii,alarme_false,detectii_sat,alarme_false_sat")
    for k in sorted(rows):
        print(*k,*rows[k],sep=",")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("bank","stations","cache"):
        p.add_argument(name,type=Path)
    for name in ("start","stop"):
        p.add_argument(name,type=lambda s:datetime.strptime(s,"%Y%m%d%H%M").replace(tzinfo=timezone.utc))
    args = p.parse_args()
    raw = args.stations.read_text(encoding="utf-8").strip()
    stations = json.loads(raw if raw.startswith("{") else raw.split("=",1)[1].rstrip(";"))
    replay(args.bank,stations,args.cache,args.start,args.stop)
