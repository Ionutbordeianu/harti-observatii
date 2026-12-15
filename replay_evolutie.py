"""Reevaluare 2–6 h pe cadrele b_*.npz, ore UTC. Se folosește până la o zi de istoric."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import numpy as np
import radar_galati as R
from replay_ploaie import read
from tendinta import check, paired, use_evolution, quality, evolution_quality, STEP, MISSING


def replay(folder, stations, start, stop):
    frames = {datetime.strptime(p.stem, "b_%Y%m%d%H%M").replace(tzinfo=timezone.utc):p
              for p in folder.glob("b_*.npz")}
    site = np.array([[R.GI-round((s[3]-R.CENTER[0])*R.KY), R.GJ+round((s[2]-R.CENTER[1])*R.KX)]
                     for s in stations["st"]]).T
    y,x = np.mgrid[-60:61:4,-60:61:4]
    local = np.stack((y+R.GI,x+R.GJ))[:,x*x+y*y<=3600]
    verification = np.mgrid[0:R.PH:STEP,0:R.PW:STEP].reshape(2,-1)
    points = np.hstack([site,local,verification])
    n = site.shape[1]+local.shape[1]
    obs_points = tuple(points[:,:n])
    with TemporaryDirectory() as tmp:
        for t in sorted(frames):
            if t.minute not in (0,30) or not start-timedelta(days=1) <= t <= stop-timedelta(minutes=150):
                continue
            rate = read(frames[t])
            a = rate[R.PSL][::STEP,::STEP]
            history = check(tmp,t,a,(R.GI,R.GJ))
            before = {m:read(frames[t-timedelta(minutes=m)]) for m in (10,30,60)
                      if t-timedelta(minutes=m) in frames}
            if (10 not in before or t-timedelta(minutes=5) not in frames
                    or (rate>=.1).sum()<200):
                continue
            mot = R.motion_field([before[10],rate],10)
            if mot is None:
                continue
            snapshot = {"base":np.where(np.isfinite(a), a>=.1, MISSING).astype("u1")}
            for lead, base, alt in paired(rate,mot,R.PSL,before,rate,points):
                snapshot[str(lead)] = base[n:].reshape(a.shape)
                if alt is None:
                    continue
                snapshot["e%d"%lead] = alt[n:].reshape(a.shape)
                target = t+timedelta(minutes=lead)
                if t<start or target>stop or target not in frames:
                    continue
                obs = read(frames[target])[R.PSL][obs_points]
                initial = rate[R.PSL][obs_points]
                for region,sl in enumerate((slice(0,site.shape[1]),slice(site.shape[1],n))):
                    b,c = base[sl],alt[sl]
                    ok = np.isfinite(obs[sl]) & (b!=MISSING) & (c!=MISSING)
                    use = use_evolution(lead, alt)
                    status = (evolution_quality if use else quality)(history,lead,region)
                    yield t,lead,region,use,status,obs[sl][ok],initial[sl][ok],b[ok],c[ok]
            np.savez(Path(tmp)/t.strftime("%Y%m%d%H%M.npz"),**snapshot)


def report(rows):
    results = {}
    for t,lead,region,use,status,obs,initial,b,c in rows:
        wet = obs>=.1
        onset = wet & (initial<.1)
        stronger = (initial>=.1) & (obs>=2*initial)
        ending = (initial>=.1) & ~wet
        for model,v in (("transport",b),("evolutie",c),("interval",c if use else b)):
            yes = v>=3
            vals = [1,int(use),int(status=="stop"),len(obs),wet.sum(),(yes&wet).sum(),(yes&~wet).sum(),
                    onset.sum(),(yes&onset).sum(),stronger.sum(),(yes&stronger).sum(),
                    ending.sum(),(yes&ending).sum()]
            for term in (lead,0):
                key = (region,term,model)
                results.setdefault(key,np.zeros(len(vals),dtype=int))[:] += vals
    print("zona,min,model,emisiuni,selectii,suspendari_scor,n,ploi,detectate,false,aparitii,semnalate,dublari,cu_semnal,incetari,alarme_ramase")
    for k in sorted(results):
        print(*k,*results[k],sep=",")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bank",type=Path)
    p.add_argument("stations",type=Path)
    for name in ("start","stop"):
        p.add_argument(name,type=lambda s:datetime.strptime(s,"%Y%m%d%H%M").replace(tzinfo=timezone.utc))
    args = p.parse_args()
    raw = args.stations.read_text(encoding="utf-8").strip()
    stations = json.loads(raw if raw.startswith("{") else raw.split("=",1)[1].rstrip(";"))
    report(replay(args.bank,stations,args.start,args.stop))
