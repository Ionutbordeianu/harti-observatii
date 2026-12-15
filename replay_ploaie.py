"""Reevaluare din fișierele b_*.npz ale test_prognoza și data/stations.js."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path

import numpy as np
import radar_galati as R
from precipitatii import GALATI, ajustare, vecinatati, total_ora, scoruri


def read(path):
    with np.load(path) as d:
        return d["r"].astype("f")


def predict(rate, mot, stations, frames, t, grid):
    valid = np.isfinite(rate).astype("f")
    fields = [np.nan_to_num(rate), *vecinatati(rate)]
    y, x = stations
    point = [np.stack([rate[y, x]] * 3)]
    steps = R.sl_steps(mot, 120 // R.NC_DT)
    for L in range(10, 121, 10):
        target = frames.get(t + timedelta(minutes=L))
        include = target is not None and L in (10, 30, 60, 90, 120)
        coords = np.hstack((stations, grid)) if include else stations
        yy, xx = [v[tuple(coords)] for v in steps[L // R.NC_DT - 1]]
        base, small, large = [R.bilinear(f, yy, xx).astype("f") for f in fields]
        base[~(R.bilinear(valid, yy, xx) >= .5)] = np.nan
        models = np.stack([base, *ajustare(L, base, small, large)])
        point.append(models[:, :len(y)])
        if include:
            yield L, np.vstack([read(target)[tuple(grid)], models[:, len(y):]])
    yield 0, np.array(point)


def replay(folder, stations, start, stop):
    frames = {datetime.strptime(p.stem, "b_%Y%m%d%H%M"): p for p in folder.glob("b_*.npz")}
    coords = np.array([[R.YN-round((s[3]-R.CENTER[0])*R.KY), round((s[2]-R.CENTER[1])*R.KX)-R.XW]
                       for s in stations["st"]]).T
    grid = np.mgrid[R.PR0:R.PR0+R.PH:4, R.PC0:R.PC0+R.PW:4].reshape(2, -1)
    local = [i for i, st in enumerate(stations["st"]) if st[0] == GALATI]
    results = {}
    for t in sorted(frames):
        if not start <= t < stop or t.minute not in (0, 30):
            continue
        if any(t-timedelta(minutes=n) not in frames for n in (5, 10)):
            continue
        rate = read(frames[t])
        if (rate >= .1).sum() < 200:
            continue
        mot = R.motion_field([read(frames[t-timedelta(minutes=10)]), rate], 10)
        if mot is None:
            continue
        for L, data in predict(rate, mot, coords, frames, t, grid):
            if L:
                if t + timedelta(minutes=L) <= stop:
                    results.setdefault("radar_"+str(L), []).append(data)
                continue
            for i in (6, 9, 12):
                end = t + timedelta(minutes=10*i)
                obs = stations["h"].get(end.strftime("%Y-%m-%dT%H"), {}).get("pr")
                if end.minute or end > stop or not obs:
                    continue
                pair = np.vstack([np.asarray(obs, float), total_ora(data[i-6:i+1])])
                results.setdefault("statii_"+str(i*10), []).append(pair)
                results.setdefault("statii", []).append(pair)
                if local:
                    results.setdefault("Galati", []).append(pair[:, local])
    for label, rows in results.items():
        z = np.hstack(rows)
        print(label, len(rows), json.dumps(scoruri(z[0], z[1:])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("stations", type=Path)
    parser.add_argument("start", type=datetime.fromisoformat, help="UTC fără sufix")
    parser.add_argument("stop", type=datetime.fromisoformat, help="UTC fără sufix")
    args = parser.parse_args()
    raw = args.stations.read_text(encoding="utf-8").strip()
    replay(args.folder, json.loads(raw if raw.startswith("{") else raw.split("=", 1)[1].rstrip(";")),
           args.start, args.stop)
