# -*- coding: utf-8 -*-
"""Zăpada spulberată și troienele lângă drumuri (zona Galați), după literatura de specialitate:
   - probabilitatea spulberării zăpezii (Li & Pomeroy 1997, J. Geophys. Res. 102 D18: 21955–21964), ca în modulul
     de zăpadă spulberată al modelului canadian CRHM (Essery, Li & Pomeroy): P = 1 / (1 + exp(1,7 (Ū − U10) / δ)),
     zăpadă uscată: Ū = 11,2 + 0,365 Ta + 0,00706 Ta² + 0,9 ln(vârsta zăpezii, ore), δ = 4,3 + 0,145 Ta + 0,00196 Ta²;
     zăpadă umedă (după topire sau ploaie): Ū = 21, δ = 7, iar sub 7 m/s nu se spulberă; strat sub 1 cm → nu se spulberă;
   - debitul de zăpadă spulberată în primii 5 m (Tabler 2003, NCHRP 20-7(147), ec. 3.4): Q = U10^3,8 / 233847 kg/m/s,
     redus pentru lungimea terenului deschis din amonte F (ec. 3.10: Q(F) = Q∞ (1 − 0,14^(F/T)), T = 3000 m);
   - cantitatea nu poate depăși zăpada existentă pe terenul din amonte (strat × densitate × F) plus ninsoarea;
   - înălțimea troianului din zăpada adunată (t/m de drum): forma troianului de echilibru (Tabler 1980, J. Glaciol.
     26: secțiune 19,3 H², adâncime maximă 1,2 H → secțiune = 13,4 × adâncime²), densitatea zăpezii depuse de vânt
     după Tabler 2003 (ec. 3.13).
   Stratul de zăpadă de pe câmp: modelele ICON-EU (DWD) și ECMWF IFS (prin Open-Meteo), media lor.
   Valorile sunt pentru un drum perpendicular pe vânt, cu obstacol care oprește zăpada (debleu, parapet, gard,
   vegetație, șanț): unde drumul e la nivelul terenului și fără obstacole, zăpada trece în mare parte peste el."""
import os
import json
import math
import time
import logging
import urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np

log = logging.getLogger("drumuri")

FETCH_M = 1000.0          # teren deschis presupus în amonte (m)
T_TABLER = 3000.0         # distanța maximă de transport (Tabler 2003)
RHO_COVER = 150.0         # densitatea presupusă a stratului de pe câmp (kg/m3) — zăpadă uscată tasată
MIN_DEPTH = 0.01          # sub 1 cm nu se spulberă (CRHM)
QUIET_H = 6.0             # după 6 h fără transport, episodul se încheie (troienele vechi sunt considerate curățate)
SNOWFALL_FRESH = 0.1      # mm/h apă: ninsoare care „reîmprospătează” zăpada (vârsta = 0)
FETCH_F = 1.0 - 0.14 ** (FETCH_M / T_TABLER)


def p_blowing(U, Ta, age_h, wet):
    """probabilitatea spulberării (0…1), Li & Pomeroy 1997, forma din CRHM"""
    U = np.asarray(U, float); Ta = np.asarray(Ta, float)
    A = np.maximum(np.asarray(age_h, float), 1.0)
    mean = 11.2 + 0.365 * Ta + 0.00706 * Ta ** 2 + 0.9 * np.log(A)
    sd = 4.3 + 0.145 * Ta + 0.00196 * Ta ** 2
    pd = 1.0 / (1.0 + np.exp(np.clip(1.7 * (mean - U) / sd, -50, 50)))
    pw = np.where(U <= 7.0, 0.0, 1.0 / (1.0 + np.exp(np.clip(1.7 * (21.0 - U) / 7.0, -50, 50))))
    return np.where(wet, pw, pd)


def q_tabler(U):
    """debitul de zăpadă spulberată (kg/m/s) pentru vânt la 10 m, Tabler 2003 ec. 3.4"""
    return np.maximum(np.asarray(U, float), 0.0) ** 3.8 / 233847.0


def drift_depth_m(Qkg):
    """adâncimea maximă a troianului de echilibru (m) din zăpada adunată pe metru de drum (kg/m)"""
    Q = np.maximum(np.asarray(Qkg, float), 0.0)
    D = np.sqrt(Q / 250.0 / 13.4)
    for _ in range(4):
        y = np.maximum(D, 1e-3)
        rho = 522.0 - (304.0 / (1.485 * y)) * (1.0 - np.exp(-1.485 * y))      # Tabler 2003 ec. 3.13
        D = np.sqrt(Q / rho / 13.4)
    return D


# ---------------- stratul de zăpadă din modele (Open-Meteo) ----------------
OM_URL = "https://api.open-meteo.com/v1/forecast"
OM_MODELS = ("icon_eu", "ecmwf_ifs")


class SnowCover:
    """grosimea stratului de zăpadă (m) la ore pline, pe o grilă rară (0,15°) care acoperă zona drumurilor;
       păstrată în cache (o cerere pe oră)"""

    def __init__(self, cache_path, lat, lon, step=0.15, max_age_s=3600):
        self.path = cache_path
        self.max_age_s = max_age_s          # Galați: o cerere pe oră; țara (grilă de 0,5°): la 3 ore, ca să rămână puține cereri
        la0 = math.floor(float(np.min(lat)) / step) * step - step
        lo0 = math.floor(float(np.min(lon)) / step) * step - step
        ny = int(math.ceil((float(np.max(lat)) - la0) / step)) + 2
        nx = int(math.ceil((float(np.max(lon)) - lo0) / step)) + 2
        self.la0, self.lo0, self.step, self.ny, self.nx = la0, lo0, step, ny, nx
        self.fy = (np.asarray(lat, float) - la0) / step
        self.fx = (np.asarray(lon, float) - lo0) / step
        self.data = None
        self.src = None

    def load(self, now):
        d = None
        try:
            d = json.load(open(self.path, encoding="utf-8"))
            if (d.get("grid") != [self.la0, self.lo0, self.step, self.ny, self.nx]
                    or time.time() - d.get("fetched", 0) > self.max_age_s):
                d = d if d.get("grid") == [self.la0, self.lo0, self.step, self.ny, self.nx] else None
                raise ValueError("vechi")
        except Exception:
            new = self._fetch()
            if new is not None:
                d = new
                tmp = self.path + ".tmp"
                json.dump(d, open(tmp, "w", encoding="utf-8"))
                os.replace(tmp, self.path)
        if d is not None and time.time() - d.get("fetched", 0) > 12 * 3600:
            log.warning("troiene: stratul de zăpadă din modele e mai vechi de 12 h; nu îl folosesc")
            d = None
        if d is not None:
            self.data = {"t": [datetime.strptime(x, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc) for x in d["t"]],
                         "sd": np.array(d["sd"], float)}           # (ore, ny, nx), NaN unde lipsește
            self.src = d.get("src")
        return self.data is not None

    def _fetch(self):
        lats = [round(self.la0 + i * self.step, 4) for i in range(self.ny) for j in range(self.nx)]
        lons = [round(self.lo0 + j * self.step, 4) for i in range(self.ny) for j in range(self.nx)]
        url = "%s?latitude=%s&longitude=%s&hourly=snow_depth&models=%s&past_days=2&forecast_days=2&timezone=GMT" % (
            OM_URL, ",".join(map(str, lats)), ",".join(map(str, lons)), ",".join(OM_MODELS))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo-Drumuri/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                js = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            log.warning("troiene: Open-Meteo indisponibil (%s)", e)
            return None
        if isinstance(js, dict):
            js = [js]
        if len(js) != self.ny * self.nx:
            log.warning("troiene: răspuns Open-Meteo incomplet (%d puncte)", len(js))
            return None
        times = js[0]["hourly"]["time"]
        sd = np.full((len(times), self.ny, self.nx), np.nan)
        used = set()
        for k, p in enumerate(js):
            i, j = divmod(k, self.nx)
            vals = []
            for m in OM_MODELS:
                v = p["hourly"].get("snow_depth_" + m)
                if v is not None and len(v) == len(times):
                    vals.append(np.array([np.nan if x is None else float(x) for x in v]))
                    if np.isfinite(vals[-1]).any():
                        used.add(m)
            if vals:
                with np.errstate(all="ignore"):
                    sd[:, i, j] = np.nanmean(np.vstack(vals), axis=0)
        return {"grid": [self.la0, self.lo0, self.step, self.ny, self.nx], "fetched": time.time(),
                "t": times, "sd": np.where(np.isfinite(sd), np.round(sd, 3), None).tolist(),
                "src": sorted(used)}

    def at(self, t):
        """grosimea (m) la momentul t, pe celulele cerute; 0 unde lipsește"""
        if self.data is None:
            return np.zeros(self.fy.shape)
        T = self.data["t"]; sd = self.data["sd"]
        if t <= T[0]:
            g = sd[0]
        elif t >= T[-1]:
            g = sd[-1]
        else:
            k = max(i for i, x in enumerate(T) if x <= t)
            f = (t - T[k]).total_seconds() / (T[k + 1] - T[k]).total_seconds()
            g = sd[k] * (1 - f) + sd[k + 1] * f
        g = np.where(np.isfinite(g), g, 0.0)
        y = np.clip(self.fy, 0, self.ny - 1); x = np.clip(self.fx, 0, self.nx - 1)
        y0 = np.clip(np.floor(y).astype(int), 0, self.ny - 2); x0 = np.clip(np.floor(x).astype(int), 0, self.nx - 2)
        wy = y - y0; wx = x - x0
        return (g[y0, x0] * (1 - wy) * (1 - wx) + g[y0 + 1, x0] * wy * (1 - wx) + g[y0, x0 + 1] * (1 - wy) * wx
                + g[y0 + 1, x0 + 1] * wy * wx)


# ---------------- starea pe celulele drumurilor ----------------
class Drift:
    """vârsta zăpezii, starea umedă/uscată a suprafeței, zăpada proaspătă de după ultima umezire și zăpada adunată
       (kg pe metru de drum) în episodul curent, pe fiecare celulă de drum"""

    def __init__(self, n):
        self.age = np.full(n, 72.0)            # ore de la ultima ninsoare (pornire: zăpadă veche)
        self.wet = np.zeros(n, bool)
        self.fresh = np.zeros(n)               # mm apă (= kg/m2) căzuți ca zăpadă după ultima umezire
        self.Q = np.zeros(n)                   # kg/m adunate în episod
        self.quiet = np.full(n, 99.0)          # ore fără transport
        self.snowev = np.zeros(n)              # mm apă ninși în episod (pentru limita de masă)
        self.P = np.zeros(n); self.rate = np.zeros(n); self.D = np.zeros(n)

    def state_dict(self):
        return {"age": self.age, "wet": self.wet, "fresh": self.fresh, "Q": self.Q, "quiet": self.quiet, "snowev": self.snowev}

    def load(self, d):
        for k, v in d.items():
            setattr(self, k, np.array(v, dtype=getattr(self, k).dtype))

    def copy(self):
        o = Drift(self.age.size)
        o.load(self.state_dict()); o.P = self.P.copy(); o.rate = self.rate.copy(); o.D = self.D.copy()
        return o

    def step(self, dt_h, Ta, U, snow, rain, depth, upwind_water=None):
        """dt_h ore; Ta °C; U m/s (vânt mediu la 10 m); snow, rain mm/h apă; depth m (strat pe câmp)"""
        Ta = np.nan_to_num(Ta, nan=0.0); U = np.nan_to_num(U, nan=0.0)
        snow = np.maximum(np.nan_to_num(snow), 0.0); rain = np.maximum(np.nan_to_num(rain), 0.0)
        depth = np.maximum(np.nan_to_num(depth), 0.0)
        new = snow >= SNOWFALL_FRESH
        self.age = np.where(new, 0.0, self.age + dt_h)
        # umezirea suprafeței: aer peste 0 °C sau ploaie; zăpada nouă căzută peste ea redevine uscată
        wetting = (Ta > 0.0) | (rain > 0.05)
        self.fresh = np.where(wetting, 0.0, self.fresh + snow * dt_h)
        # „wet” = stratul a fost umezit (apoi crustă) de la ultima dată când terenul a fost fără zăpadă
        self.wet = np.where(wetting, True, np.where(depth <= 0.005, False, self.wet))
        # stratul care poate fi spulberat: tot stratul dacă nu a fost umezit, altfel doar zăpada proaspătă de deasupra
        # (1 mm apă ≈ 1 cm de zăpadă nouă)
        erod = np.where(self.wet, np.minimum(depth, self.fresh / 100.0), depth)
        surf_wet = self.wet & (self.fresh < 1.0)
        falling = snow * dt_h > 0.01
        has = (erod > MIN_DEPTH) | falling
        P = np.where(has, p_blowing(U, Ta, self.age, (surf_wet & ~falling) | (Ta > 0.0)), 0.0)
        if upwind_water is not None:
            P = np.where(upwind_water, 0.0, P)            # apa neînghețată din amonte nu dă zăpadă (Tabler)
        rate = P * q_tabler(U) * FETCH_F * 3600.0        # kg/m/h
        # episodul: se încheie după QUIET_H ore fără transport (≥ 1 kg/m/h)
        act = rate >= 1.0
        self.quiet = np.where(act, 0.0, self.quiet + dt_h)
        end = self.quiet >= QUIET_H
        self.Q = np.where(end, 0.0, self.Q); self.snowev = np.where(end, 0.0, self.snowev)
        self.snowev = self.snowev + np.where(act, snow * dt_h, 0.0)
        cap = RHO_COVER * erod * FETCH_M + self.snowev * FETCH_M          # kg/m disponibili din amonte
        self.Q = np.minimum(self.Q + rate * dt_h, np.maximum(cap, self.Q))
        self.P, self.rate = P, rate
        self.D = drift_depth_m(self.Q)
        return self


def upwind_water_mask(wm, idx, NX, wu, wv, km=1.5):
    """True unde la ~1,5 km în amonte (în direcția din care bate vântul) e apă (masca de 1 km)"""
    if wm is None or wu is None or wv is None:
        return None
    r = idx // NX; c = idx % NX
    u = np.nan_to_num(np.asarray(wu).ravel()[idx]); v = np.nan_to_num(np.asarray(wv).ravel()[idx])
    s = np.hypot(u, v); s = np.where(s > 0.1, s, np.inf)
    # vântul vine din direcția −(u, v): rândul 0 e la nord, deci nordul = rând mai mic
    rr = np.clip(np.round(r + (v / s) * km).astype(int), 0, wm.shape[0] - 1)
    cc = np.clip(np.round(c - (u / s) * km).astype(int), 0, wm.shape[1] - 1)
    return wm[rr, cc] & np.isfinite(s)
