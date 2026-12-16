#!/usr/bin/env python3
"""
Instabilitate și furtuni 0–12 h pentru România, din profilele verticale ale modelelor (ICON, ECMWF, ALADIN, ALARO).

1. Parametrii mediului convectiv, calculați pe fiecare coloană de model (conv_fizica.py, validat față de MetPy):
   CAPE și CIN pentru parcelele SB / ML / MU, indicele de ridicare, LCL, DCAPE, izoterma 0 °C de termometru umed,
   gradientul termic 700–500 hPa, apa precipitabilă, umezeala 850–500 hPa, forfecarea 0–1 km, 0–6 km și 925–500 hPa,
   mișcarea furtunii (Bunkers), SRH 0–1 și 0–3 km, WMAXSHEAR, SCP, STP, SHIP.
2. Probabilitățile, cu structura modelelor AR-CHaMo ale ESSL (Rădler et al. 2018, J. Appl. Meteor. Climatol. 57,
   569–587; Battaglioli et al. 2023, NHESS 23, 3651–3669): P(fenomen) = P(furtună) · P(fenomen | furtună)
     - P(furtună): regresie logistică în indicele de ridicare MU, umezeala medie 850–500 hPa, precipitația orară din
       model și umezeala specifică la 925 hPa (predictorii modelului de fulgere al lui Battaglioli et al. 2023) și CIN;
     - P(grindină ≥ 2 cm | furtună): MUCAPE, forfecarea 925–500 hPa, raportul de amestec al stratului amestecat și
       înălțimea izotermei 0 °C de termometru umed (predictorii modelului de grindină din aceeași lucrare);
     - P(vijelie ≥ 90 km/h | furtună): WMAXSHEAR (Taszarek et al. 2020, J. Climate 33, 10263–10286), DCAPE și vântul
       mediu 0–6 km.
   Coeficienții de pornire sunt aleși ca probabilitățile să urmeze relațiile publicate (fulgere rare sub CAPE ~100 J/kg
   și LI > 0, Westermayer et al. 2017; severitatea crește cu WMAXSHEAR); ei se recalibrează automat (regresie logistică
   penalizată spre valorile de pornire) pe furtunile și grindina văzute de radar (celule ≥ 46 dBZ, pragul KONRAD al
   DWD; grindină: ≥ 55 dBZ, Kunz & Puskeiler 2010), iar scorul Brier și fiabilitatea se publică.
3. Ansamblul: rulările cele mai noi ale fiecărui model + rularea anterioară (ansamblu decalat în timp), cu ponderi egale.

Ieșiri: radar_cache/inst_pagina/ (index.js + câte un fișier pe oră de valabilitate, publicate de radar_galati.py)
și radar_cache/inst_v*.npz (probabilitățile, citite de radar_galati.py pentru riscuri și pentru primele 2 ore).
"""
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import radar_galati as rg          # noqa: E402
import faza
import conv_fizica as cf           # noqa: E402

log = logging.getLogger("instabilitate")
CACHE = rg.CACHE
PAG = os.path.join(CACHE, "inst_pagina")            # (în memoria rulărilor din cloud, ca restul stării)
CALIB = os.path.join(CACHE, "inst_calibrare.json")
TRAIN = os.path.join(CACHE, "inst_antrenare.npz")
CALIB_VER = 3   # resetează automat fișierele vechi contaminate (inclusiv în GitHub Actions actions/cache)
LEADS = list(range(0, 13))                          # ore
LAG = int(os.environ.get("INST_LAG", "2"))                                             # rulări pe model
BUDGET_S = float(os.environ.get("INST_BUDGET", "240"))
# grila comună a produsului: grila ALADIN 2,3 km luată din 3 în 3 (≈ 7 km), ca grila nivelurilor ICON
GST = 3
A_H, A_W = rg.A_H, rg.A_W
UH, UW = (A_H + GST - 1) // GST, (A_W + GST - 1) // GST
ULAT = rg.A_LAT0 + np.arange(UH) * rg.A_DLAT * GST
ULON = rg.A_LON0 + np.arange(UW) * rg.A_DLON * GST
EXTRA = ("rh850","rh700","rh500","conv10")
ENV_FIELDS = EXTRA + ("sbcape", "sbcin", "mlcape", "mlcin", "mucape", "mucin", "muli", "sblcl", "mllcl", "mlmr", "mumr",
              "dcape", "wbz", "frz", "lr75", "t500", "pw", "rh85", "q925", "lls", "dls", "bs9250", "srh1", "srh3",
              "mw06", "rmu", "rmv", "wmaxshear", "scp", "stp", "ship", "muel")

# ---------------- coeficienții de pornire (se recalibrează) ----------------
# P(furtună): predictori x = [1, −LI (limitat −4…10), (RH850–500 − 60)/20, ln(1 + P/0,5 mm), (q925 − 8)/3, CIN/100]
PRIOR = {
    "furtuna": [-4.2, 0.55, 0.6, 1.1, 0.3, 0.4],
    # P(grindină ≥ 2 cm | furtună): [1, √MUCAPE/10, BS925–500 (m/s)/10, (rML − 8)/2, max(WBZ − 3200, 0)/1000]
    "grindina": [-5.0, 0.55, 0.9, 0.3, -0.6],
    # P(vijelie ≥ 90 km/h | furtună): [1, WMAXSHEAR/1000, DCAPE/1000, vântul mediu 0–6 km/10]
    "vijelie": [-4.8, 1.2, 1.2, 0.6],
}


# limite fizice (semn și ordin de mărime) pentru recalibrarea penalizată: împiedică inversarea semnelor iarna
COEF_BOUNDS = {
    "furtuna":  ((-8.0, -1.5), (0.15, 2.0), (0.0, 2.0), (0.1, 2.2), (0.0, 1.5), (0.0, 1.5)),
    "grindina": ((-9.0, -1.5), (0.15, 2.5), (0.15, 3.0), (0.0, 1.5), (-2.0, 0.0)),
    "vijelie":  ((-9.0, -1.5), (0.2, 3.0),  (0.2, 3.0),  (0.0, 2.0)),
}


def feats_storm(E, P1):
    li = np.clip(-np.nan_to_num(E["muli"], nan=10.0), -10.0, 10.0)
    rh = (np.nan_to_num(E["rh85"], nan=50.0) - 60.0) / 20.0
    p1 = np.zeros_like(li) if P1 is None else np.nan_to_num(P1)
    pr = np.log1p(np.maximum(p1, 0.0) / 0.5)
    q = (np.nan_to_num(E["q925"], nan=5.0) - 8.0) / 3.0
    cin = np.clip(np.nan_to_num(E["mucin"]), -500.0, 0.0) / 100.0
    return np.stack([np.ones_like(li), li, rh, pr, q, cin], -1)


def feats_hail(E):
    a = np.sqrt(np.maximum(np.nan_to_num(E["mucape"]), 0.0)) / 10.0
    b = np.nan_to_num(E["bs9250"]) / 10.0
    m = (np.nan_to_num(E["mlmr"], nan=6.0) - 8.0) / 2.0
    w = np.maximum(np.nan_to_num(E["wbz"], nan=3000.0) - 3200.0, 0.0) / 1000.0
    return np.stack([np.ones_like(a), a, b, m, w], -1)


def feats_wind(E):
    return np.stack([np.ones_like(E["dls"]), np.nan_to_num(E["wmaxshear"]) / 1000.0,
                     np.nan_to_num(E["dcape"]) / 1000.0, np.nan_to_num(E["mw06"]) / 10.0], -1)


def sigm(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def _clip_bounds(vec, key):
    lo = np.array([b[0] for b in COEF_BOUNDS[key]], float)
    hi = np.array([b[1] for b in COEF_BOUNDS[key]], float)
    return np.clip(vec, lo, hi)


def _coef_sane(vec, key):
    a = np.asarray(vec, float); p = np.asarray(PRIOR[key], float)
    if a.shape != p.shape or not np.all(np.isfinite(a)):
        return False
    lo = np.array([b[0] for b in COEF_BOUNDS[key]], float)
    hi = np.array([b[1] for b in COEF_BOUNDS[key]], float)
    return bool(np.all((a >= lo - 1e-6) & (a <= hi + 1e-6)))


def coefs():
    try:
        c = json.load(open(CALIB, encoding="utf-8"))
        if c.get("ver") != CALIB_VER:
            return {k: np.array(v, float) for k, v in PRIOR.items()}, c
        out = {}
        for k in PRIOR:
            v = c.get("coef", {}).get(k, PRIOR[k])
            if _coef_sane(v, k):
                out[k] = np.array(v, float)
            else:
                log.warning("coeficienții calibrați pentru %s încalcă limitele fizice (%s) — revin la PRIOR", k, v)
                out[k] = np.array(PRIOR[k], float)
        return out, c
    except Exception:
        return {k: np.array(v, float) for k, v in PRIOR.items()}, {}


def storm_gate(li, sq):
    """factorul fizic de instabilitate (Westermayer et al. 2017, QJRMS 143): în aer stabil (MUCAPE ≈ 0, MULI > +2 °C)
       nu apar descărcări electrice; peste ~50 J/kg sau LI < 0 tinde spre 1. li = −MULI (°C), sq = √MUCAPE (√(J/kg))"""
    return np.maximum(sigm((sq - 3.5) / 1.5), sigm((li - 0.5) / 1.0))


def gate_offset(Xs, Xh):
    """același factor din predictori (Xs[:, 1] = −MULI tăiat la ±10; Xh[:, 1] = √MUCAPE/10), ca deplasare (offset)
       logistică log(factor): modelul învățat la recalibrare este exact cel folosit la prognoză (GLM cu offset)"""
    return np.log(np.maximum(storm_gate(Xs[:, 1], 10.0 * Xh[:, 1]), 1e-6))


def probs(E, P1, C):
    # factorul de instabilitate intră ca offset în regresia logistică: p = sigm(X·b + log g) ≈ g · sigm(X·b) pentru
    # evenimente rare, dar identic la antrenare și la prognoză (patch-ul inițial înmulțea doar la prognoză)
    muc = np.maximum(np.nan_to_num(E["mucape"]), 0.0)
    li = np.clip(-np.nan_to_num(E["muli"], nan=10.0), -10.0, 10.0)
    off = np.log(np.maximum(storm_gate(li, np.sqrt(muc)), 1e-6))
    ps = sigm(feats_storm(E, P1) @ C["furtuna"] + off)
    ph = ps * sigm(feats_hail(E) @ C["grindina"])
    pw = ps * sigm(feats_wind(E) @ C["vijelie"])
    return ps, ph, pw


# ---------------- citirea modelelor ----------------
def jload(txt, n=1):
    return json.loads(txt.split("=", n)[n].rstrip().rstrip(";"))


def runs_for(mi, t_first, t_last):
    """rulările modelului mi care acoperă [t_first, t_last] (cele mai noi primele, cel mult LAG)"""
    cand = []
    for sub in ("data", "scurt"):
        try:
            cand += [(r, sub) for r in jload(rg._sm_text(mi, "runs.js", sub))]
        except Exception as e:
            if sub == "data":
                log.info("%s: lista rulărilor nu poate fi citită (%s)", rg.SM_MODELS[mi][0], e)
    out = []
    for r, sub in sorted(cand, key=lambda x: x[0]["run"], reverse=True):
        base = datetime.strptime(r["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
        h0, h1 = r.get("h0", 1), r.get("h1", 72)
        if base + timedelta(hours=h0) <= t_first and base + timedelta(hours=h1) >= t_last and r["run"] not in [o[0] for o in out]:
            out.append((r["run"], sub, base))
        if len(out) >= LAG:
            break
    return out


_META = {}


def meta_of(mi, run, sub):
    k = (mi, run)
    if k not in _META:
        _META[k] = jload(rg._sm_text(mi, run + "/meta.js", sub))
    return _META[k]


def dec(f, h, w):
    return ((rg._unpack_med(f["d"], h, w) + f["k0"]) * f["st"]).astype(np.float64)


def convergence(u,v,lat,lon):
    """Minus divergența orizontală pe sferă, vânt la 10 m, în 10⁻⁵ s⁻¹."""
    phi = np.deg2rad(lat)
    cos = np.cos(phi)[:,None]
    return -1e5*(np.gradient(u,np.deg2rad(lon),axis=1)
                 +np.gradient(v*cos,phi,axis=0))/(6371000*cos)


def env_hour(mi, run, sub, h):
    """parametrii mediului (dict de (UH, UW)) la ora h a rulării; cache pe disc"""
    name = rg.SM_MODELS[mi][0]
    p = os.path.join(CACHE, "conv_%s_%s_h%03d.npz" % (name, run, h))
    if os.path.exists(p):
        try:
            with np.load(p) as d:
                E = {k: d[k].astype(np.float64) for k in d.files}
            if all(k in E for k in ENV_FIELDS) and E["sbcape"].shape == (UH, UW):
                return E
        except Exception:
            pass
    meta = meta_of(mi, run, sub)
    g = meta["grid"]; st = int(meta.get("ua_step", 1)); levs = [int(x) for x in meta.get("levels") or []]
    if not levs:
        return None
    o = jload(rg._sm_text(mi, "%s/h%02d.js" % (run, h), sub), 2)["f"]
    op = jload(rg._sm_text(mi, "%s/h%02d_p.js" % (run, h), sub), 2)["f"]
    H, W = g["h"], g["w"]
    uh, uw = (H + st - 1) // st, (W + st - 1) // st
    sf = {k: dec(o[k], H, W)[::st, ::st] for k in ("t2m", "rh2m", "u10", "v10", "mslp")}
    if np.nanmean(sf["t2m"]) > 150:
        sf["t2m"] = sf["t2m"] - 273.15
    la = g["lat0"] + np.arange(uh) * g["dlat"] * st; lo = g["lon0"] + np.arange(uw) * g["dlon"] * st
    LA, LO = np.meshgrid(la, lo, indexing="ij")
    zs = rg.relief_at(LA, LO)
    t2 = sf["t2m"] + 273.15
    e2 = np.clip(sf["rh2m"], 1, 100) / 100.0 * cf.es_hpa(t2)
    td2 = 243.5 * np.log(e2 / 6.112) / (17.67 - np.log(e2 / 6.112)) + 273.15
    ps = sf["mslp"] * (1.0 - 0.0065 * zs / (t2 + 0.0065 * zs)) ** 5.257
    lev = np.array(levs, float)
    L = lambda v: np.array([dec(op["%s%d" % (v, l)], uh, uw) for l in levs]).reshape(len(levs), -1)
    T = L("t")
    if np.nanmean(T) > 150:
        T = T - 273.15
    T = T + 273.15
    E_ = np.clip(L("rh"), 1, 100) / 100.0 * cf.es_hpa(T)
    TD = 243.5 * np.log(E_ / 6.112) / (17.67 - np.log(E_ / 6.112)) + 273.15
    pr = cf.build_profiles(ps.ravel(), t2.ravel(), np.minimum(td2, t2).ravel(), zs.ravel(), sf["u10"].ravel(), sf["v10"].ravel(),
                           lev, T, TD, L("z"), L("u"), L("v"))
    out = cf.compute(pr)
    out["conv10"] = convergence(sf["u10"],sf["v10"],la,lo)
    # pe grila comună (≈ 7 km): interpolare biliniară din grila modelului
    yy = (ULAT[:, None] - g["lat0"]) / (g["dlat"] * st) + 0 * ULON[None, :]
    xx = (ULON[None, :] - g["lon0"]) / (g["dlon"] * st) + 0 * ULAT[:, None]
    E = {}
    for k in ENV_FIELDS + faza.KEYS:
        a = np.asarray(out[k], np.float64).reshape(uh, uw)
        if k in EXTRA + faza.KEYS:
            # Nu completa nivelurile sub relief sau punctele din afara grilei.
            E[k] = rg.bilinear(a, yy, xx)
            continue
        E[k] = a if (uh, uw) == (UH, UW) and st == GST else rg.bilinear(np.where(np.isfinite(a), a, np.nanmean(a) if np.isfinite(a).any() else 0.0), yy, xx, edge=True)
    np.savez_compressed(p + ".tmp.npz", **{k: v.astype(np.float32) for k, v in E.items()})
    os.replace(p + ".tmp.npz", p)
    return E


def precip_hour(mi, run, sub, vt, base):
    """intensitatea medie (mm/h) a modelului în ora care se încheie la vt, pe grila comună"""
    meta = meta_of(mi, run, sub); g = meta["grid"]
    lt = (vt - base).total_seconds() / 3600.0 - 0.5
    for (a, b), h in zip(meta["pint"], meta["hours"]):
        if a <= lt < b:
            try:
                f = jload(rg._sm_text(mi, "%s/h%02d.js" % (run, h), sub), 2)["f"]["prectot"]
            except Exception:
                return None
            P = dec(f, g["h"], g["w"]) / float(b - a)
            yy = (ULAT[:, None] - g["lat0"]) / g["dlat"] + 0 * ULON[None, :]
            xx = (ULON[None, :] - g["lon0"]) / g["dlon"] + 0 * ULAT[:, None]
            return np.maximum(rg.bilinear(P, yy, xx, edge=True), 0.0)
    return None


def env_at(mi, run, sub, base, vt):
    """parametrii la vt: ora exactă a rulării sau interpolare liniară între orele vecine (cu niveluri de presiune)"""
    meta = meta_of(mi, run, sub)
    hours = sorted(int(h) for h in meta["hours"])
    x = (vt - base).total_seconds() / 3600.0
    lo = [h for h in hours if h <= x + 1e-6]; hi = [h for h in hours if h >= x - 1e-6]
    if not lo or not hi:
        return None
    a, b = lo[-1], hi[0]
    Ea = env_hour(mi, run, sub, a)
    if Ea is None or b == a:
        return Ea
    Eb = env_hour(mi, run, sub, b)
    if Eb is None:
        return None
    w = (x - a) / float(b - a)
    return {k: Ea[k] * (1 - w) + Eb[k] * w for k in ENV_FIELDS + faza.KEYS if k in Ea and k in Eb}


# ---------------- verificarea și recalibrarea pe radar ----------------
def obs_path(vt):
    return os.path.join(CACHE, "obs_conv_%s.npz" % vt.strftime("%Y%m%d%H"))


def fc_path(issue, lead):
    return os.path.join(CACHE, "instf_%s_%02d.npz" % (issue.strftime("%Y%m%d%H"), lead))


VER_LEADS = (1, 2, 6, 12)


def verify_and_calibrate(now, C, cal):
    """scorul Brier și fiabilitatea pe furtuni și grindină (radar), apoi recalibrarea controlată fizic + OOS"""
    bad_coef = any(not _coef_sane(v, k) for k, v in (cal.get("coef") or {}).items() if k in PRIOR)
    if cal.get("ver") != CALIB_VER or bad_coef:
        log.warning("resetez calibrarea și arhiva de antrenare anterioară (ver=%s, divergent=%s) — pornesc curat din PRIOR",
                    cal.get("ver"), bad_coef)
        if os.path.exists(TRAIN):
            try:
                os.remove(TRAIN)
            except OSError:
                pass
        cal = {"ver": CALIB_VER, "verif": cal.get("verif", {})}   # istoricul scorurilor se păstrează
    ver = cal.get("verif", {})
    sdays = set(cal.get("storm_days") or [])
    hdays = set(cal.get("hail_days") or [])
    newrows = []
    for nm in sorted(os.listdir(CACHE)):
        m = re.match(r"instf_(\d{10})_(\d{2})\.npz$", nm)
        if not m:
            continue
        issue = datetime.strptime(m.group(1), "%Y%m%d%H").replace(tzinfo=timezone.utc); lead = int(m.group(2))
        vt = issue + timedelta(hours=lead)
        p = os.path.join(CACHE, nm)
        if not os.path.exists(obs_path(vt)):
            if now - vt > timedelta(hours=8):
                os.remove(p)                     # radarul nu a avut ora (întrerupere): prognoza nu se mai verifică
            continue
        with np.load(p) as d:
            F = {k: d[k] for k in d.files}
        with np.load(obs_path(vt)) as d:
            ob = {k: d[k] for k in d.files}
        cov = ob["cov"].astype(bool)
        pscale = float(F["pscale"]) if "pscale" in F else 100.0
        for haz, key in (("furtuna", "s"), ("grindina", "h")):
            pf = F["p" + key].astype(np.float64)[cov] / pscale; o = ob[key].astype(np.float64)[cov]
            v = ver.setdefault(haz, {}).setdefault(str(lead), {"n": 0, "bs": 0.0, "bs_clim": 0.0, "obs": 0.0, "rel": [[0, 0.0, 0.0] for _ in range(10)]})
            v["n"] += int(o.size); v["bs"] += float(np.sum((pf - o) ** 2)); v["obs"] += float(o.sum())
            for b in range(10):
                sel = (pf >= b / 10.0) & (pf < (b + 1) / 10.0 if b < 9 else pf <= 1.0)
                v["rel"][b][0] += int(sel.sum()); v["rel"][b][1] += float(pf[sel].sum()); v["rel"][b][2] += float(o[sel].sum())
        if lead == 1 and "xs" in F:
            # predictorii fiecărui membru al ansamblului (ponderea 1/n); filtrăm ecourile radar de bandă strălucitoare
            # de iarnă (aer complet stabil în toți membrii: √MUCAPE/10 < 0,4 și −LI < −4) ca să nu otrăvească antrenarea
            nmem = F["xs"].shape[0]
            s_ = ob["s"][cov].astype(np.float64); hl_ = ob["h"][cov].astype(np.float64)
            li_max = np.max(F["xs"][:, :, :, 1][:, cov], axis=0)         # cel mai instabil −LI din ansamblu
            cape_max = np.max(F["xh"][:, :, :, 1][:, cov], axis=0)       # max √MUCAPE/10 din ansamblu
            strat_bb = (cape_max < 0.4) & (li_max < -4.0)                # MUCAPE < 16 J/kg și MULI > +4 °C în toți membrii
            # pixelii complet stabili se EXCLUD din antrenare (nu se reetichetează „fără furtună”): eticheta observată
            # rămâne cea reală, iar convecția ridicată (de ex. ninsoare cu descărcări) nu e ștearsă din date
            day_k = vt.strftime("%Y-%m-%d")
            if ((s_ > 0) & ~strat_bb).any():
                sdays.add(day_k)
            if ((s_ > 0) & (hl_ > 0) & ~strat_bb).any():
                hdays.add(day_k)
            rnd = np.random.default_rng(int(issue.timestamp()) % 2 ** 31)
            keep = ((s_ > 0) | (rnd.random(s_.size) < 0.03)) & ~strat_bb  # pozitivele + 3% din negative, fără aerul stabil
            wt = np.where(s_ > 0, 1.0, 1.0 / 0.03)[keep] / nmem
            for j in range(nmem):
                xs = F["xs"][j].astype(np.float64)[cov][keep]; xh = F["xh"][j].astype(np.float64)[cov][keep]
                xw = F["xw"][j].astype(np.float64)[cov][keep]
                newrows.append(np.column_stack([xs, xh, xw, s_[keep], hl_[keep], wt]))
        os.remove(p)
    # climatologia pentru scorul de pricepere: frecvența observată (pe termen)
    for haz in ver:
        for v in ver[haz].values():
            f = v["obs"] / max(v["n"], 1)
            v["bs_clim"] = round(f * (1.0 - f), 6) if 0 < f < 1 else 0.0
            v["bss"] = round(1.0 - v["bs"] / max(v["n"] * f * (1 - f), 1e-9), 3) if 0 < f < 1 else None
    cal["verif"] = ver
    cal["storm_days"] = sorted(sdays)[-365:]
    cal["hail_days"] = sorted(hdays)[-365:]
    if newrows:
        A = np.vstack(newrows)
        try:
            with np.load(TRAIN) as d:
                A = np.vstack([d["A"], A])
        except Exception:
            pass
        A = A[-300000:]
        np.savez_compressed(TRAIN + ".tmp.npz", A=A.astype(np.float32)); os.replace(TRAIN + ".tmp.npz", TRAIN)
    # recalibrarea: o dată pe zi, doar după diversitate temporală reală (≥ 5 zile cu furtuni / ≥ 3 zile cu grindină)
    # și doar dacă modelul recalibrat îmbunătățește scorul Brier pe ultimele 25% din date (validare out-of-sample)
    last = cal.get("refit_t")
    if (not last or now - datetime.fromisoformat(last) >= timedelta(hours=24)) and os.path.exists(TRAIN):
        with np.load(TRAIN) as d:
            A = d["A"].astype(np.float64)
        ns, nh = 6, 5
        Xs, Xh = A[:, :ns], A[:, ns:ns + nh]          # (predictorii vijeliei se păstrează pentru calibrarea pe rafale)
        s, hl, wt = A[:, -3], A[:, -2], A[:, -1]
        c = cal.setdefault("coef", {})
        stm = s > 0
        n_s_eff = float(wt[stm].sum())
        n_h_eff = float(wt[stm & (hl > 0)].sum())
        n_sd, n_hd = len(cal["storm_days"]), len(cal["hail_days"])
        # corecție de autocorelație spațială (dilatarea 3×3 din obs_conv ⇒ ~9 celule/eveniment ⇒ penalizare adaptivă)
        if n_s_eff >= 200 and n_sd >= 5:
            lam_s = 50.0 * (1.0 + 15.0 / max(n_sd, 1))
            b_s = fit_logit_validated(Xs, s, wt / 9.0, "furtuna", lam_s, off=gate_offset(Xs, Xh))
            if b_s is not None:
                c["furtuna"] = b_s.tolist()
        if n_h_eff >= 50 and n_hd >= 3:
            lam_h = 20.0 * (1.0 + 15.0 / max(n_hd, 1))
            b_h = fit_logit_validated(Xh[stm], hl[stm], wt[stm] / 9.0, "grindina", lam_h)
            if b_h is not None:
                c["grindina"] = b_h.tolist()
        cal["refit_t"] = now.isoformat(); cal["n_furtuni"] = int(round(n_s_eff)); cal["n_grindina"] = int(round(n_h_eff))
        log.info("recalibrare: %.0f furtuni (%d zile), %.0f cu grindină (%d zile)%s",
                 n_s_eff, n_sd, n_h_eff, n_hd, "" if (n_s_eff >= 200 and n_sd >= 5) else " (prea puține: rămân coeficienții PRIOR)")
    return cal


def fit_logit(X, y, w, prior, lam, key=None, off=None):
    """regresie logistică ponderată, penalizată MAP spre PRIOR, cu IRLS amortizat (Armijo) și proiecție pe limite fizice"""
    off = 0.0 if off is None else off

    def obj(beta):
        z = np.clip(X @ beta + off, -30.0, 30.0)
        ll = np.sum(w * (y * z - np.logaddexp(0.0, z)))
        pen = 0.5 * lam * float(np.sum((beta - prior) ** 2))
        return float(ll - pen)

    b = prior.astype(np.float64).copy()
    fcur = obj(b)
    for _ in range(40):
        p = sigm(X @ b + off)
        W = np.maximum(w * p * (1.0 - p), 1e-9)
        g = X.T @ (w * (y - p)) - lam * (b - prior)
        Hm = (X * W[:, None]).T @ X + lam * np.eye(len(b))
        try:
            step = np.linalg.solve(Hm, g)
        except np.linalg.LinAlgError:
            break
        nrm = float(np.max(np.abs(step)))
        if nrm > 1.5:
            step = step * (1.5 / nrm)
        alpha = 1.0
        moved = False
        while alpha >= 1e-4:
            cand = b + alpha * step
            if key is not None:
                cand = _clip_bounds(cand, key)
            fc = obj(cand)
            if np.isfinite(fc) and fc >= fcur - 1e-9:
                b, fcur, moved = cand, fc, True
                break
            alpha *= 0.5
        if not moved or float(np.max(np.abs(alpha * step))) < 1e-6:
            break
    return b if (key is None or _coef_sane(b, key)) else prior.copy()


def fit_logit_validated(X, y, w, key, lam, off=None):
    """calibrează pe primele 75% cronologic și acceptă noii coeficienți doar dacă bat PRIOR (scor Brier) pe ultimele 25%"""
    prior = np.array(PRIOR[key], float)
    n = X.shape[0]
    cut = int(0.75 * n)
    if cut < 50 or n - cut < 20 or y[cut:].sum() < 5:
        return None
    o = np.zeros(n) if off is None else off
    b_tr = fit_logit(X[:cut], y[:cut], w[:cut], prior, lam, key=key, off=o[:cut])
    bs_new = float(np.average((sigm(X[cut:] @ b_tr + o[cut:]) - y[cut:]) ** 2, weights=w[cut:]))
    bs_pri = float(np.average((sigm(X[cut:] @ prior + o[cut:]) - y[cut:]) ** 2, weights=w[cut:]))
    if not np.isfinite(bs_new) or bs_new >= bs_pri:
        log.info("recalibrare %s respinsă OOS (Brier %.5f ≥ PRIOR %.5f) — păstrez PRIOR", key, bs_new, bs_pri)
        return None
    b_full = fit_logit(X, y, w, prior, lam, key=key, off=o)
    return b_full if _coef_sane(b_full, key) else None


# ---------------- ieșirile ----------------
SCALE = {"rh850":1,"rh700":1,"rh500":1,"conv10":100,"pst": 1, "phl": 1, "pvj": 1, "mucape": 1, "mlcape": 1, "sbcape": 1, "mlcin": 1, "mucin": 1, "muli": 10,
         "mllcl": 1, "dls": 10, "lls": 10, "bs9250": 10, "srh1": 1, "srh3": 1, "lr75": 100, "pw": 10, "rh85": 1,
         "wbz": 1, "dcape": 1, "wmaxshear": 1, "scp": 100, "stp": 100, "ship": 100, "rmu": 10, "rmv": 10, "nm": 1}


def write_outputs(issue, res, models, cal):
    os.makedirs(PAG, exist_ok=True)
    files = []
    for L, R in res.items():
        vt = issue + timedelta(hours=L)
        fields = [(k, R[k], SCALE[k]) for k in SCALE if k in R]
        fn = "v%s.dat" % vt.strftime("%Y%m%d%H")
        with open(os.path.join(PAG, fn + ".tmp"), "wb") as fh:
            fh.write(rg.pack(fields, 0, 0, UH, UW))
        os.replace(os.path.join(PAG, fn + ".tmp"), os.path.join(PAG, fn))
        files.append({"L": L, "t": vt.strftime("%Y-%m-%dT%H:00Z"), "f": fn, "n": int(R["nm"].max())})
        np.savez_compressed(os.path.join(CACHE, "inst_v%s.npz" % vt.strftime("%Y%m%d%H")),
                            pst=R["pst"].astype(np.float32), phl=R["phl"].astype(np.float32), pvj=R["pvj"].astype(np.float32),
                            lat0=rg.A_LAT0, lon0=rg.A_LON0, dlat=rg.A_DLAT * GST, dlon=rg.A_DLON * GST, issue=issue.isoformat())
    keep = {f["f"] for f in files}
    for nm in os.listdir(PAG):
        if nm.startswith("v") and nm.endswith(".dat") and nm not in keep:
            os.remove(os.path.join(PAG, nm))
    lim = (issue - timedelta(hours=3)).strftime("%Y%m%d%H")
    for nm in os.listdir(CACHE):
        m = re.match(r"inst_v(\d{10})\.npz$", nm)
        if m and m.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))
    C, _ = coefs()
    idx = {"issue": issue.strftime("%Y-%m-%dT%H:00Z"), "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "grid": {"lat0": rg.A_LAT0, "lon0": rg.A_LON0, "dlat": rg.A_DLAT * GST, "dlon": rg.A_DLON * GST, "h": UH, "w": UW},
           "leads": files, "models": models, "scale": SCALE,
           "coef": {k: [round(float(x), 4) for x in v] for k, v in C.items()},
           "calibrat": {k: k in (cal.get("coef") or {}) and _coef_sane((cal.get("coef") or {})[k], k) for k in PRIOR},
           "n_furtuni": cal.get("n_furtuni", 0), "n_grindina": cal.get("n_grindina", 0),
           "zile_furtuni": len(cal.get("storm_days") or []), "zile_grindina": len(cal.get("hail_days") or []),
           "verif": cal.get("verif", {})}
    with open(os.path.join(PAG, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.INST=" + json.dumps(idx, ensure_ascii=False) + ";\n")
    # Fișierul NPZ rămâne în cache. Publicarea acceptă numai .dat și .js.
    phase = {str(k):v["phase"] for k,v in res.items() if v.get("phase") is not None}
    target=os.path.join(PAG,"faza.npz")
    try:
        faza.write(target, idx["updated"], phase)
        log.info("Fază privată, %d ore cu profile termice",len(phase))
    except OSError as err:
        log.warning("Fază indisponibilă (%s)",err)
    os.replace(os.path.join(PAG, "index.js.tmp"), os.path.join(PAG, "index.js"))


def main():
    t0 = time.time()
    os.makedirs(CACHE, exist_ok=True)
    now = datetime.now(timezone.utc)
    if os.environ.get("INST_NOW"):
        now = datetime.strptime(os.environ["INST_NOW"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
    issue = now.replace(minute=0, second=0, microsecond=0)
    C, cal = coefs()
    try:
        cal = verify_and_calibrate(now, C, cal)
        json.dump(cal, open(CALIB + ".tmp", "w", encoding="utf-8")); os.replace(CALIB + ".tmp", CALIB)
        C, cal = coefs()
    except Exception as e:
        log.warning("verificarea / recalibrarea a eșuat (%s)", e)
    members = []
    for mi in range(len(rg.SM_MODELS)):
        for run, sub, base in runs_for(mi, issue, issue + timedelta(hours=LEADS[-1])):
            members.append((mi, run, sub, base))
    if not members:
        log.warning("niciun model nu acoperă următoarele 12 ore")
        return 1
    res = {}
    used = {}
    for L in LEADS:
        vt = issue + timedelta(hours=L)
        acc = {"pst": 0.0, "phl": 0.0, "pvj": 0.0}; envs = []; n = 0
        for mi, run, sub, base in members:
            if time.time() - t0 > BUDGET_S:
                break
            try:
                E = env_at(mi, run, sub, base, vt)
                P1 = precip_hour(mi, run, sub, vt, base)
            except Exception as e:
                log.info("%s %s +%d h: %s", rg.SM_MODELS[mi][0], run, L, e); continue
            if E is None:
                continue
            ps, ph, pw = probs(E, P1, C)
            acc["pst"] += ps; acc["phl"] += ph; acc["pvj"] += pw; envs.append((E, P1)); n += 1
            used.setdefault(rg.SM_MODELS[mi][0], set()).add(run)
        if n == 0:
            continue
        R = {k: 100.0 * v / n for k, v in acc.items()}
        # parametrii afișați: media ansamblului (mișcarea furtunii și indicii, ca medie a membrilor)
        for k in EXTRA + ("mucape", "mlcape", "sbcape", "mlcin", "mucin", "muli", "mllcl", "dls", "lls", "bs9250", "srh1", "srh3",
                  "lr75", "pw", "rh85", "wbz", "dcape", "wmaxshear", "scp", "stp", "ship", "rmu", "rmv"):
            R[k] = np.nanmean(np.stack([e[0][k] for e in envs]), 0)
        R["nm"] = np.full((UH, UW), float(n))
        R["phase"] = faza.votes(envs)
        res[L] = R
        # pentru verificare: probabilitățile la termenele 1, 2, 6, 12 h; la +1 h și predictorii (antrenare)
        if L in VER_LEADS:
            extra = {}
            if L == 1:
                extra = {"xs": np.stack([feats_storm(E, P) for E, P in envs]).astype(np.float16),
                         "xh": np.stack([feats_hail(E) for E, P in envs]).astype(np.float16),
                         "xw": np.stack([feats_wind(E) for E, P in envs]).astype(np.float16)}
            np.savez_compressed(fc_path(issue, L), ps=np.clip(np.round(R["pst"] * 10.0), 0, 1000).astype(np.uint16), ph=np.clip(np.round(R["phl"] * 10.0), 0, 1000).astype(np.uint16), pscale=np.float32(1000.0), **extra)
    if not res:
        log.warning("nicio oră calculată")
        return 1
    models = {k: sorted(v) for k, v in used.items()}
    write_outputs(issue, res, models, cal)
    # curățenie: parametrii calculați ai rulărilor de peste 2 zile
    lim = (now - timedelta(days=2)).strftime("%Y%m%d%H")
    for nm in os.listdir(CACHE):
        m = re.match(r"conv_[A-Z]+_(\d{10})_h\d{3}\.npz$", nm)
        if m and m.group(1) < lim:
            os.remove(os.path.join(CACHE, nm))
    mx = max(float(np.nanmax(R["pst"])) for R in res.values())
    log.info("instabilitate 0–12 h (%d ore, modele: %s): probabilitatea maximă de furtună %.0f%% (%.0f s)",
             len(res), "; ".join("%s %s" % (k, ", ".join(v)) for k, v in models.items()), mx, time.time() - t0)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        sys.exit(main())
    except Exception as e:
        log.exception("instabilitate.py a eșuat: %s", e)
        sys.exit(1)
