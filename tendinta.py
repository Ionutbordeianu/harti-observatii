"""Scenarii radar la 150–360 minute. Acordul scenariilor nu este calibrat."""
from datetime import datetime, timezone
from pathlib import Path
import base64
import logging
import numpy as np
from scipy.ndimage import uniform_filter
from evolutie import sample, prepare, corridor, vote

LEADS = tuple(range(150, 361, 30))
MISSING = 255
STEP = 8
# Traiectoria centrală, două viteze și două deviații laterale simetrice.
MEMBERS = ((1., 0.), (.85, 0.), (1.15, 0.), (.985, .174), (.985, -.174))


def scenarios(rate, motion, window):
    for lead, count, _ in paired(rate, motion, window):
        yield lead, count


def paired(rate, motion, window, previous=None, reference=None, coords=None, tracks=None, fusion=None, partial=None, opera=None, europe=None, audit=None):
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
    try:
        fields = prepare(rate, source, flow, previous or {}, reference)
    except (ValueError, TypeError, FloatingPointError):
        logging.exception("Evoluție indisponibilă, păstrez advecția")
        fields = None
    if coords is not None:
        grid = coords.astype("f")
    points = grid + origin.reshape((2,)+(1,)*(grid.ndim-1))
    indexes = tuple(points.astype(int))
    if fields is not None:
        destination = fields[2][indexes], fields[3][indexes], rate[indexes] >= .1
    for lead in range(5, 361, 5):
        pos += velocity(pos + .5*velocity(pos))
        if lead not in LEADS:
            continue
        dy, dx = [sample(d, grid/4, True) for d in pos-start]
        count = np.zeros(grid.shape[1:], np.uint8)
        ok = valid[indexes].copy()
        if partial is not None:
            available = np.zeros_like(count)
            if opera is not None:
                missing = np.zeros_like(count)
        candidate = None
        if fields is not None:
            candidate = np.zeros_like(count)
            path = corridor(fields[4], points, np.stack((dy,dx)))
        for bit,(u,v) in enumerate(MEMBERS):
            pos_src = (points[0]+u*dy-v*dx, points[1]+u*dx+v*dy)
            values = sample(source, pos_src)
            finite = np.isfinite(values)
            ok &= finite
            if partial is not None:
                available += finite
                if opera is not None:
                    missing |= (~finite).astype("u1") << bit
            base = values >= .1
            count += base
            if candidate is not None:
                candidate += finite & vote(fields, pos_src, path, destination, base)
        # Doar harta națională. Păstrăm intacte grilele de validare cu 5 membri.
        if partial is not None:
            selected = candidate if use_evolution(lead, candidate) else count
            partial[lead] = partial_codes(valid[indexes], available, selected)
            if opera is not None and europe is not None:
                try:
                    europe[lead]=opera.supplement(points,dy,dx,MEMBERS,lead,missing,valid[indexes],available,selected)
                    if audit is not None and lead>=240:
                        audit["operaStamp"]=opera.stamp.strftime("%Y%m%d%H%M")
                        audit[f"lipsa{lead}"]=(missing[::STEP,::STEP] if coords is None else missing).copy()
                except Exception:
                    logging.exception("Omit completarea OPERA, păstrez ANM")
                    opera=None
        count[~ok] = MISSING
        if candidate is not None:
            candidate[~ok] = MISSING
        if fusion is not None or (tracks is not None and lead >= 240):
            selected = candidate if use_evolution(lead, candidate) else count
            sub = (..., slice(None,None,STEP),slice(None,None,STEP)) if coords is None else (...,)
            item = (points[sub].copy(), np.stack((dy[sub],dx[sub])), selected[sub].copy())
            if tracks is not None and lead >= 240:
                tracks[lead] = item
            if fusion is not None:
                fusion[lead] = item
        yield lead, count, candidate


def partial_codes(valid, available, votes):
    # Zeci = număr de scenarii valide. Unități = scenarii cu precipitații.
    ok = valid & ((available==3)|(available==4)) & (votes<=available)
    return np.where(ok, 10*available+votes, 0).astype("u1")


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
                alt = old["e%d" % minutes] if "e%d" % minutes in old else None
                initial = old["initial"] if "initial" in old else None
                if pred.shape != obs.shape:
                    continue
                eu = old.get("opera%d" % minutes)
                if eu is not None and eu.shape==obs.shape:
                    comparable = (eu>=30)&(eu<=55)&np.isfinite(obs)&(obs>=0)
                    wet = comparable&(obs>=.1)
                    forecast = comparable&(2*(eu%10)>eu//10)
                    logging.info("OPERA verificare +%d fereastră, puncte %d, umede %d, detectate %d, false %d",
                                 minutes,comparable.sum(),wet.sum(),(wet&forecast).sum(),(forecast&~wet).sum())
                ok = np.isfinite(obs) & (pred != MISSING) & (base != MISSING)
                if alt is not None and (alt.shape != obs.shape or np.any((alt == MISSING) != (pred == MISSING))):
                    alt = None
                for region, mask in enumerate((ok, ok & local)):
                    if mask.sum() < (100 if region==0 else 40):
                        continue
                    wet = obs[mask] >= .1
                    if not wet.any() and not base[mask].any() and not pred[mask].any() and (
                            alt is None or not alt[mask].any()):
                        continue
                    if alt is not None and initial is not None and initial.shape == obs.shape:
                        diagnostics(minutes, region, initial[mask], obs[mask], pred[mask], alt[mask])
                    stats.append(evaluate(issue, minutes, region, wet, base[mask], pred[mask],
                                          None if alt is None else alt[mask]))
    path = folder / "skill.npy"
    history = np.load(path) if path.exists() else np.empty((0,12))
    if history.shape[1] == 7:
        history = np.pad(history, ((0,0),(0,5)), constant_values=np.nan)
    history = history[(history[:,0] > t.timestamp()-86400) & (history[:,0] <= t.timestamp())]
    for row in stats:
        if not ((history[:,:3]==row[:3]).all(axis=1)).any():
            history = np.vstack((history, row))
    tmp = folder / "skill.tmp"
    with tmp.open("wb") as stream:
        np.save(stream,history)
    tmp.replace(path)
    return history


def diagnostics(lead, region, initial, obs, pred, alt):
    """Semnale de ploaie la punctele unde observația s-a schimbat."""
    for name, mask in (("apariții", (initial < .1) & (obs >= .1)),
                       ("dublări", (initial >= .1) & (obs >= 2*initial)),
                       ("încetări", (initial >= .1) & (obs < .1))):
        if mask.any():
            logging.info("Radar +%d min, %s, %d %s, semnale de ploaie transport %d, evoluție %d",
                         lead, "Galați" if region else "fereastra națională", mask.sum(), name,
                         (pred[mask]>=3).sum(), (alt[mask]>=3).sum())


def evaluate(issue, lead, region, wet, base, pred, alt):
    reference = ((base.astype(float)-wet)**2).mean()

    def scores(count):
        score = ((count/5-wet)**2).mean()
        rain = count >= 3
        return score-reference, score-wet.mean(), (rain & wet).sum(), (rain & ~wet).sum()

    diff, dry, hits, false = scores(pred)
    other = scores(alt) if alt is not None else (np.nan,)*4
    return (issue.timestamp(), lead, region, diff, dry, hits, wet.sum(), false, *other)


def quality(history, lead, region):
    rows = history[(history[:,1]==lead)&(history[:,2]==region)]
    if len(rows) < 6:
        return "test"
    if rows[:,3].mean() >= 0 or rows[:,4].mean() >= 0:
        return "stop"
    hits, wet = rows[:,5:7].sum(axis=0)
    if wet < 20:
        return "test"
    return "stop" if hits < .25*wet else "ok"


def use_evolution(lead, candidate):
    """Metodă stabilă pe interval. După +240 min doar verificăm în paralel."""
    return candidate is not None and lead in LEADS and lead <= 240


def evolution_quality(history, lead, region):
    # Aplicăm aceleași reguli de suspendare variantei pe care o afișăm.
    rows = history[np.isfinite(history[:,8])]
    return quality(rows[:,[0,1,2,8,9,10,6]], lead, region)


def build(cache, t, rate, motion, window, center, previous=None, reference=None, geo=None, fusion=None):
    folder = Path(cache)/"gl6_v1"
    a = rate[window][::STEP, ::STEP]
    history = check(folder, t, a, center)
    tracks = {} if geo is not None and t.minute in (0,30) else None

    def verify():
        if tracks is not None:
            try:
                from satelit_nori import experiment
                experiment(cache,t,geo,tracks,a,center,STEP)
            except Exception:
                logging.exception("Verificare EUMETSAT indisponibilă. Continui cu radarul.")

    if motion is None:
        verify()
        return {}
    snapshot = {"base":np.where(np.isfinite(a), a>=.1, MISSING).astype("u1"),
                "initial":a.astype("f")}
    out = {}
    partial, europe = {}, {}
    try:
        from opera_radar import latest
        opera=latest(cache,t,geo)
    except Exception:
        logging.exception("Date OPERA indisponibile, păstrez ANM")
        opera=None
    for lead, values, alt in paired(rate, motion, window, previous, reference, tracks=tracks,
                                    fusion=fusion, partial=partial, opera=opera, europe=europe,
                                    audit=snapshot if t.minute in (0,30) else None):
        snapshot[str(lead)] = values[::STEP, ::STEP].copy()
        use = use_evolution(lead, alt)
        if alt is not None and t.minute in (0, 30):
            for region, name in enumerate(("fereastra națională","Galați")):
                rows = history[(history[:,1]==lead)&(history[:,2]==region)&np.isfinite(history[:,8])]
                if len(rows):
                    hits, wet, false, new_hits, new_false = rows[:,[5,6,7,10,11]].sum(axis=0)
                    logging.info("Radar +%d min, %s, %d verificări, %d puncte cu ploaie. "
                                 "Detecții și alarme false, transport %d/%d, evoluție %d/%d. Alegere %s",
                                 lead, name, len(rows), wet, hits, false, new_hits, new_false,
                                 "evoluție" if use else "transport")
        if alt is not None:
            snapshot["e%d" % lead] = alt[::STEP, ::STEP].copy()
        assess = evolution_quality if use else quality
        flags = [assess(history, lead, region) for region in (0, 1)]
        i, j = center
        y, x = np.ogrid[-60:61, -60:61]
        local = values[i-60:i+61, j-60:j+61][x*x+y*y <= 3600]
        if (local != MISSING).mean() < .75:
            flags[1] = "stop"
        national = flags[0]
        if (values != MISSING).mean() < .5:
            flags[0] = "stop"
        out[str(lead)] = dict(data=encode(alt if use else values), quality=flags, evolution=use,
                              national=national, partial=encode(partial.pop(lead)))
        if lead in europe:
            supplement=europe.pop(lead)
            snapshot["opera%d"%lead]=supplement[::STEP,::STEP].copy()
            stamp=opera.stamp.strftime("%Y-%m-%dT%H:%MZ")
            out[str(lead)].update(opera=encode(supplement),operaTime=stamp)
            logging.info("OPERA %s +%d min, %d celule suplimentare în fereastră",stamp,lead,np.count_nonzero(supplement))
    if t.minute in (0, 30):
        dest = folder / (t.strftime("%Y%m%d%H%M")+".npz")
        if not dest.exists():
            tmp = dest.with_suffix(".tmp")
            with tmp.open("wb") as stream:
                np.savez_compressed(stream, **snapshot)
            tmp.replace(dest)
    verify()
    return out


def skill_text(hits, wet, false):
    def ratio(a, b):
        return f"{100*a/b:.1f}%" if b else "n/d"
    return (f"POD {ratio(hits, wet)}, FAR {ratio(false, hits+false)}, "
            f"CSI {ratio(hits, wet+false)}, detecții {int(hits)}, "
            f"ratări {int(wet-hits)}, alarme false {int(false)}")


def shadow(cache, t, rate, motion, window, center, previous=None, reference=None, geo=None, fusion=None):
    """Evaluează separat cazurile respinse la +120 min, fără export sau recalibrare."""
    if t.minute not in (0, 30):
        return
    root = Path(cache)/"respins_v1"
    folder = root/"scenarii"
    obs = rate[window][::STEP, ::STEP]
    history = check(folder, t, obs, center)
    for lead in LEADS:
        for region in (0, 1):
            # Numai perechi verificate pe aceleași puncte pentru ambele metode.
            rows = history[(history[:,1]==lead)&(history[:,2]==region)&np.isfinite(history[:,8])]
            if not len(rows):
                continue
            hits, wet, false, new_hits, new_false = rows[:,[5,6,7,10,11]].sum(axis=0)
            logging.info("Test separat +%d min %s (%d emiteri) transport %s | evoluție %s",
                         lead, "Galați" if region else "regional", len(rows),
                         skill_text(hits, wet, false), skill_text(new_hits, wet, new_false))
    tracks = {}
    path = folder/t.strftime("%Y%m%d%H%M.npz")
    if motion is not None and not path.exists():
        coords = np.indices(obs.shape, dtype="f")*STEP
        snap = dict(initial=obs.astype("f"), base=np.where(np.isfinite(obs), obs>=.1, MISSING).astype("u1"))
        for lead, base, alt in paired(rate, motion, window, previous, reference, coords, tracks, fusion=fusion):
            snap[str(lead)] = base
            if alt is not None:
                snap["e%d"%lead] = alt
        tmp = path.with_suffix(".tmp")
        with tmp.open("wb") as stream:
            np.savez_compressed(stream, **snap)
        tmp.replace(path)
        logging.info("Test separat %s UTC, %d termene radar salvate fără afișare", path.stem, len(LEADS))
    if geo is not None:
        from satelit_nori import experiment
        experiment(root, t, geo, tracks, obs, center, STEP)
