"""Scenarii radar la 150–360 minute. Acordul scenariilor nu este calibrat."""
from datetime import datetime, timezone
from pathlib import Path
import base64
import numpy as np
from scipy.ndimage import map_coordinates, uniform_filter

LEADS = tuple(range(150, 361, 30))
MISSING = 255
STEP = 8
# Traiectoria centrală, două viteze și două deviații laterale simetrice.
MEMBERS = ((1., 0.), (.85, 0.), (1.15, 0.), (.985, .174), (.985, -.174))


def sample(field, pos, edge=False):
    return map_coordinates(field, pos, order=1, mode="nearest" if edge else "constant", cval=np.nan)


def scenarios(rate, motion, window):
    """Transport înapoi cu pas de 5 min. Interpolăm deplasarea, nu ploaia."""
    ys, xs = window
    h, w = rate[window].shape
    grid = np.indices((h, w), dtype="f")
    coarse = np.indices(((h+2)//4+1, (w+2)//4+1), dtype="f")*4
    origin = np.array([ys.start, xs.start], dtype="f")[:, None, None]
    start = coarse + origin
    pos = start.copy()
    flow = np.stack((motion["v"], -motion["u"])).astype("f") / 12
    if not np.isfinite(flow).all():
        raise ValueError("deplasare invalidă")
    def velocity(p):
        return np.stack([sample(f, p, True) for f in flow])
    valid = np.isfinite(rate) & (rate >= 0)
    # Suport local de 3 km pentru a limita ecourile izolate.
    support = uniform_filter(valid.astype("f"), 3)
    mean = uniform_filter(np.sqrt(np.where(valid, rate, 0)).astype("f"), 3)
    source = np.where(valid & (support >= .6), (mean/np.maximum(support, .01))**2, np.nan)
    points = grid + origin
    for lead in range(5, 361, 5):
        pos += velocity(pos + .5*velocity(pos))
        if lead not in LEADS:
            continue
        dy, dx = [sample(d, grid/4, True) for d in pos-start]
        count = np.zeros((h, w), np.uint8)
        ok = valid[window].copy()
        for u, v in MEMBERS:
            values = sample(source, (points[0]+u*dy-v*dx, points[1]+u*dx+v*dy))
            ok &= np.isfinite(values)
            count += values >= .1
        count[~ok] = MISSING
        yield lead, count


def encode(values):
    """Perechi lungime uint32 și valoare uint8, în ordine pe linii."""
    a = values.ravel()
    edges = np.r_[0, np.flatnonzero(a[1:] != a[:-1])+1, a.size]
    runs = np.empty(len(edges)-1, dtype=[("n","<u4"),("v","u1")])
    runs["n"], runs["v"] = np.diff(edges), a[edges[:-1]]
    if runs.nbytes >= a.nbytes:
        return "raw:" + base64.b64encode(a.tobytes()).decode()
    return "rle:" + base64.b64encode(runs.tobytes()).decode()


def check(folder, t, obs, center):
    """Compară pe puncte comune cu persistența. Evaluare națională și locală."""
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    stats = []
    y, x = np.indices(obs.shape)
    local = (y*STEP-center[0])**2 + (x*STEP-center[1])**2 <= 3600
    for path in folder.glob("*.npz"):
        issue = datetime.strptime(path.stem, "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        minutes = int((t-issue).total_seconds()//60)
        if minutes >= 1440 or minutes < 0:
            path.unlink()
        elif minutes in LEADS:
            with np.load(path) as old:
                pred, base = old[str(minutes)], old["base"]
                if pred.shape != obs.shape:
                    continue
                ok = np.isfinite(obs) & (pred != MISSING) & (base != MISSING)
                for region, mask in enumerate((ok, ok & local)):
                    if mask.sum() < (100 if region==0 else 40):
                        continue
                    wet = obs[mask] >= .1
                    if not wet.any() and not (base[mask] > 0).any() and not (pred[mask] > 0).any():
                        continue
                    score = ((pred[mask]/5-wet)**2).mean()
                    reference = ((base[mask].astype(float)-wet)**2).mean()
                    hits = ((pred[mask]>=3) & wet).sum()
                    stats.append((issue.timestamp(), minutes, region, score-reference,
                                  score-wet.mean(), hits, wet.sum()))
    path = folder / "skill.npy"
    history = np.load(path) if path.exists() else np.empty((0,7))
    history = history[(history[:,0] > t.timestamp()-86400) & (history[:,0] <= t.timestamp())]
    for row in stats:
        if not ((history[:,:3]==row[:3]).all(axis=1)).any():
            history = np.vstack((history, row))
    tmp = folder / "skill.tmp"
    with tmp.open("wb") as stream:
        np.save(stream,history)
    tmp.replace(path)
    return history


def quality(history, lead, region):
    rows = history[(history[:,1]==lead)&(history[:,2]==region)]
    if len(rows) < 6:
        return "test"
    if rows[:,3].mean() >= 0 or rows[:,4].mean() >= 0:
        return "stop"
    hits, wet = rows[:,5:].sum(axis=0)
    if wet < 20:
        return "test"
    return "stop" if hits < .25*wet else "ok"


def build(cache, t, rate, motion, window, center):
    folder = Path(cache)/"gl6_v1"
    a = rate[window][::STEP, ::STEP]
    history = check(folder, t, a, center)
    if motion is None:
        return {}
    snapshot = {"base":np.where(np.isfinite(a), a>=.1, MISSING).astype("u1")}
    out = {}
    for lead, values in scenarios(rate, motion, window):
        snapshot[str(lead)] = values[::STEP, ::STEP].copy()
        flags = [quality(history, lead, region) for region in (0, 1)]
        i, j = center
        y, x = np.ogrid[-60:61, -60:61]
        local = values[i-60:i+61, j-60:j+61][x*x+y*y <= 3600]
        if (local != MISSING).mean() < .75:
            flags[1] = "stop"
        if (values != MISSING).mean() < .5:
            flags[0] = "stop"
        out[str(lead)] = dict(data=encode(values), quality=flags)
    if t.minute in (0, 30):
        dest = folder / (t.strftime("%Y%m%d%H%M")+".npz")
        if not dest.exists():
            tmp = dest.with_suffix(".tmp")
            with tmp.open("wb") as stream:
                np.savez_compressed(stream, **snapshot)
            tmp.replace(dest)
    return out
