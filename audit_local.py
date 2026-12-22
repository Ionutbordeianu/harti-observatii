"""Jurnalul auditului pentru Galați: numai măsoară, nu schimbă nicio prognoză și nicio hartă.

1. Precipitații, discul de 60 km din jurul Galațiului, la :00 și :30: aceleași câmpuri ca în sm_verify (radar_galati.py),
   deci toate variantele se compară pe aceleași puncte de 2 km cu radarul de la termen. Pentru fiecare zi UTC, termen,
   variantă și prag se adună detecțiile, ratările, alarmele false și suma FSS (fereastră de 10 km).
2. Punctualitatea: câte cadre au fost procesate la timp, câte au fost recuperate mai târziu și vârsta lor la procesare.

Zilele rămân separate, ca incertitudinea să se poată estima pe episoade, nu pe pixeli vecini."""
import json
import logging
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
from scipy.ndimage import uniform_filter

HERE = os.path.dirname(os.path.abspath(__file__))
# în radar_cache, scris numai de fluxul radar: produsele lente înlocuiesc integral drumuri_date/
PATH = os.path.join(HERE, "radar_cache", "audit", "galati.json")
SITE = "https://ionutbordeianu.github.io/harti-observatii/evaluare/galati.json"
VARIANTS = ("E", "R", "C", "B")      # extrapolare radar, modele brute, modele calibrate, îmbinare
THR = (0.1, 0.5, 2.0)
RADIUS_KM = 60.0
KEEP_DAYS = 400
MIN_POINTS = 500                     # din circa 2 800 de puncte de 2 km ale discului
log = logging.getLogger("audit")


def load(path=PATH, site=SITE):
    """Jurnalul local; dacă memoria rulărilor s-a pierdut, copia publicată. None = nesigur, nu se scrie nimic."""
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError) as e:
            log.warning("jurnalul Galați nu poate fi citit (%s): încerc copia publicată", e)
    try:
        with urllib.request.urlopen(site, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"zile": {}}
        log.warning("jurnalul Galați: copia publicată nu răspunde (HTTP %d)", e.code)
    except (OSError, ValueError) as e:
        log.warning("jurnalul Galați: copia publicată nu poate fi citită (%s)", e)
    return None


def save(D, path=PATH):
    lim = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    D["zile"] = {k: v for k, v in sorted(D["zile"].items()) if k >= lim}
    D["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(D, fh, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def day(D, t):
    return D["zile"].setdefault(t.strftime("%Y-%m-%d"), {"p": {}, "n": {}, "cadre": {}})


def fractions(mask):
    return uniform_filter(mask.astype(np.float64), 5, mode="constant")


def compare(F, obs, ok):
    """{variantă: {prag: [detecții, ratări, alarme false, numărător FSS, numitor FSS]}} pe aceleași puncte"""
    out = {}
    for v in VARIANTS:
        if v not in F:
            continue
        for thr in THR:
            o = ok & (np.nan_to_num(obs) >= thr)
            f = ok & (np.nan_to_num(F[v]) >= thr)
            po, pf = fractions(o), fractions(f)
            out.setdefault(v, {})["%g" % thr] = [
                int((o & f).sum()), int((o & ~f).sum()), int((f & ~o).sum()),
                round(float(((pf - po) ** 2)[ok].sum()), 3), round(float((pf ** 2 + po ** 2)[ok].sum()), 3)]
    return out


def add_case(D, t, lead, F, obs, disk):
    """Un termen verificat la ora t. Întoarce True dacă a fost adăugat."""
    last = D.setdefault("ultim", {})
    key, tk = str(lead), t.strftime("%Y%m%d%H%M")
    if tk <= last.get(key, ""):                       # același cadru reluat nu se numără de două ori
        return False
    ok = disk & np.isfinite(obs)
    for v in VARIANTS:
        if v not in F:
            return False                              # comparația cere toate variantele
        if F[v].shape != obs.shape:
            return False
        ok &= np.isfinite(F[v])
    if ok.sum() < MIN_POINTS:
        return False
    last[key] = tk
    Z = day(D, t)
    res = compare(F, obs, ok)
    n = Z["n"].setdefault(key, [0, 0, 0])             # verificări, cu ploaie observată, puncte
    n[0] += 1; n[1] += int(res["C"]["0.1"][0] + res["C"]["0.1"][1] > 0); n[2] += int(ok.sum())
    for v, by in res.items():
        for thr, a in by.items():
            c = Z["p"].setdefault(key, {}).setdefault(v, {}).setdefault(thr, [0, 0, 0, 0.0, 0.0])
            for i, x in enumerate(a):
                c[i] = round(c[i] + x, 3)
    return True


def verify(t, cases, obs, disk, path=PATH):
    """cases: {termen: câmpuri} citite deja de sm_verify"""
    if not cases:
        return 0
    D = load(path)
    if D is None:
        return 0
    n = sum(add_case(D, t, L, F, obs, disk) for L, F in sorted(cases.items()))
    if n:
        save(D, path)
        log.info("jurnalul Galați: %d termene verificate la %s", n, t.strftime("%d.%m %H:%M UTC"))
    return n


def frames(t, age_min, recovered, path=PATH):
    """t: cadrul procesat complet acum; recovered: cadrele (datetime) completate în aceeași rulare"""
    D = load(path)
    if D is None:
        return
    seen = D.get("cadru", "")
    tk = t.strftime("%Y%m%d%H%M")
    if tk > seen:
        c = day(D, t)["cadre"]
        c["timp"] = c.get("timp", 0) + 1
        c.setdefault("varsta", []).append(round(float(age_min), 1))
        D["cadru"] = tk
    done = set(D.get("rec", []))
    for r in recovered:
        rk = r.strftime("%Y%m%d%H%M")
        if rk not in done:
            c = day(D, r)["cadre"]
            c["recuperate"] = c.get("recuperate", 0) + 1
            done.add(rk)
    D["rec"] = sorted(done)[-300:]
    save(D, path)
