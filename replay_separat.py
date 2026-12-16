"""Comparație retrospectivă pe grila de verificare la 8 km, fără filtru sau satelit.

Exemplu de rulare cu arhiva radar extrasă în bank
    python replay_separat.py bank
Folosește câmpul de mișcare de la -10 min la emitere, inclusiv atunci când
lipsește cadrul intermediar. Aici nu se reconstruiește eligibilitatea operațională.
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import radar_galati as radar
from replay_ploaie import read
from tendinta import LEADS, shadow, skill_text


def replay(folder):
    frames = {datetime.strptime(p.stem, "b_%Y%m%d%H%M").replace(tzinfo=timezone.utc):p
              for p in folder.glob("b_*.npz")}
    unique = {}
    with TemporaryDirectory() as tmp:
        for t in sorted(frames):
            if t.minute not in (0,30):
                continue
            rate = read(frames[t])
            before = {m:read(frames[t-timedelta(minutes=m)]) for m in (10,30,60)
                      if t-timedelta(minutes=m) in frames}
            motion = None
            if 10 in before and (rate>=.1).sum()>=200:
                motion = radar.motion_field([before[10],rate],10)
            shadow(tmp,t,rate,motion,radar.PSL,(radar.GI,radar.GJ),before,rate)
            for row in np.load(Path(tmp)/'respins_v1/scenarii/skill.npy'):
                if np.isfinite(row[8]):
                    unique[tuple(row[:3])] = row
    if not unique:
        raise ValueError("Arhivă fără perechi verificabile")
    return np.array(list(unique.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    records = replay(parser.parse_args().bank)
    for region, name in enumerate(("Regional","Galați")):
        for lead in LEADS:
            rows = records[(records[:,2]==region)&(records[:,1]==lead)]
            hits,wet,false,nh,nf = rows[:,[5,6,7,10,11]].sum(0)
            print(name, lead, len(rows), "transport", skill_text(hits,wet,false),
                  "evoluție", skill_text(nh,wet,nf))
