#!/usr/bin/env python3
"""Evaluarea prognozelor față de ce s-a măsurat la stațiile ANM.

Ce se evaluează (abaterea = prognoză − măsurat, la stațiile meteo ANM):
  - cele 4 modele (ALADIN, ALARO, ICON, ECMWF), exact valorile afișate pe paginile lor (celula grilei de 2,3 km în
    care cade stația), la termenele de prognoză +1 … +72 h;
  - prognoza radar (pagina Radar): precipitațiile pe oră la 0–2 h (extrapolarea radar) și 2–6 h (îmbinarea radar +
    modele), temperatura la 2 m și rafala la 0–6 h;
  - prognoza de la Drumuri (0–12 h): temperatura aerului, vântul, rafala și precipitațiile pe oră. Temperatura
    carosabilului nu se poate verifica: ANM nu publică măsurători de la senzori de drum.

Măsurătorile: valorile orare ANM (EUMETNET E-SOH) din arhiva orară a stațiilor (arhiva_orara.json, obs_harti.py):
temperatura la 2 m (instantanee, la ora fixă), vântul (medie 10 minute), rafala maximă a orei, precipitațiile pe oră.

Scorurile (metodele standard OMM/WWRP JWGFVR pentru verificarea la stații): numărul de comparații, abaterea medie
(bias), abaterea medie absolută (MAE) și abaterea pătratică medie (RMSE); la precipitații și tabelul de contingență
pentru pragurile 0,1 și 1 mm/h (POD, FAR, CSI). Se păstrează sume pe zile (arhiva crește cât rulează sistemul:
24 h, 7 zile, 30 de zile, trimestru, an) și pe ore (ultimele 48 h).

Prognozele se rețin la emitere (fișiere mici în evaluare_date/) și se compară când apar măsurătorile.
"""
import gzip
import json
import logging
import math
import os
import struct
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np

log = logging.getLogger("evaluare")
HERE = os.path.dirname(os.path.abspath(__file__))
ED = os.path.join(HERE, "drumuri_date", "evaluare")   # starea (în cache-ul rulărilor: prognoze în așteptare, sume)
OUTE = os.path.join(HERE, "drumuri_date", "evaluare_pagina")   # ce se publică (în memoria rulărilor, ca pagina să nu
                                                      # dispară de pe site între două rulări ale evaluării)
STORE = os.path.join(HERE, "arhiva_orara.json")
STATIONS = os.path.join(HERE, "data", "stations.js")
SITE = "https://ionutbordeianu.github.io/"
MODELS = (("ALADIN", "harti-aladin"), ("ALARO", "harti-meteo"), ("ICON", "harti-icon"), ("ECMWF", "harti-ecmwf"))
# modelele luate prin Open-Meteo (pagina Meteograme): punctul cel mai apropiat, cu corecția de altitudine a Open-Meteo
# la altitudinea stației. p_max: termenul maxim la care precipitațiile modelului au pas orar (după el, Open-Meteo
# împarte cantitățile pe 3 / 6 ore egal pe ore, iar comparația orară n-ar fi corectă)
OM_MODELS = (("GFS", "gfs_seamless", "ncep_gfs025", 120), ("UKMO", "ukmo_seamless", "ukmo_global_deterministic_10km", 54),
             ("ARPEGE", "meteofrance_arpege_europe", "meteofrance_arpege_europe", 72))
# GEM (Canada) scos la 07.12.2026: abatere mare la temperatură (RMSE 3,6–4,1 °C, bias −3,0…−3,5 °C la +7…+24 h),
# ar fi tras prognoza combinată în jos; nu mai e evaluat și nu mai intră în ponderi
ALL_MODELS = [m for m, _ in MODELS] + [m for m, _, _, _ in OM_MODELS]
# controlul rafinării pe relieful de 2,3 km (13.12.2026): aceleași rulări ICON și ECMWF ca pe pagini, dar valorile brute ale
# modelelor (Open-Meteo Single Runs API, celula modelului, fără corecția de altitudine: elevation=nan). Nu intră în
# clasament și nici în ponderile prognozei combinate (nu sunt în ALL_MODELS); se compară cu ICON / ECMWF de pe pagini
RAW_MODELS = (("ICON brut", "icon_eu", "harti-icon"), ("ECMWF brut", "ecmwf_ifs", "harti-ecmwf"))
# modelele IMGW (19.12.2026), în probă: nu intră în clasament și nici în ponderile prognozei combinate (ca RAW_MODELS),
# până când scorurile arată că aduc ceva. Două surse publicate de imgw.py în harti-observatii/imgw/:
#  - grila comună de 2,3 km din hărțile-imagine IMGW (toată țara): pentru fiecare oră doar CLASA precipitațiilor
#    (0,1–0,2 · 0,2–0,5 · 0,5–1 · 1–2 · 2–5 · 5–10 · 10–15 · 15–30 · > 30 mm/h). Tabelul de contingență la 0,1 și 1 mm/h
#    e exact (pragurile sunt limite de clasă); abaterea, MAE și RMSE folosesc mijlocul clasei (> 30: 30), deci sunt
#    estimate — pagina o spune;
#  - seriile numerice GRIB (valori exacte), doar în nordul țării (decupajul IMGW, cca 47–48,8° N): temperatura, vântul
#    și, la AROME (pas de 1 h), precipitațiile pe oră; la ALARO precipitațiile au pas de 3 h și nu se compară orar.
IMGW_GRID = (("ALARO IMGW", "alaro4k0"), ("AROME IMGW", "arome2k0"), ("ICON IMGW", "icon2k5"))
IMGW_GRIB = (("ALARO IMGW GRIB", "ALARO"), ("AROME IMGW GRIB", "AROME"))
IMGW_MODELS = [m for m, _ in IMGW_GRID] + [m for m, _ in IMGW_GRIB]
IMGW_MID = np.array([0, .15, .35, .75, 1.5, 3.5, 7.5, 12.5, 22.5, 30.0])    # mijlocul clasei 0…9 (mm/h)
RAW_DAYS = 8                                          # la prima rulare se refac și rulările din ultimele 8 zile
POND_MIN_N = 3000                                     # comparații pe model și parametru (≈ o zi și jumătate de rulări)
POND_MIN_DAYS = 5                                     # zile distincte cu comparații, înainte de ponderile după eroare
MAX_LEAD_H = 72                                       # termenele modelelor evaluate
BUCKETS = {"modele": [(1, 6, "1–6 h"), (7, 12, "7–12 h"), (13, 24, "13–24 h"), (25, 48, "25–48 h"), (49, 72, "49–72 h")],
           "radar": [(1, 120, "0–2 h"), (121, 360, "2–6 h")],
           "drumuri": [(1, 180, "0–3 h"), (181, 360, "3–6 h"), (361, 720, "6–12 h")]}
BUCKET_UNIT = {"modele": 60, "radar": 1, "drumuri": 1}   # termenele: ore la modele, minute la radar și drumuri
VARS = ("T", "W", "G", "P")
THR = (0.1, 1.0)                                      # praguri pentru precipitații (mm/h)
OBS_DELAY_H = 2                                       # o oră se verifică după ce măsurătorile au avut timp să sosească
GIVE_UP_H = 30                                        # după atât, o prognoză fără măsurătoare se renunță
KEEP_DAYS = 400                                       # arhiva zilnică (an + o marjă)
BUDGET_S = 300

# grila de 1 km a paginii Drumuri (radar_galati.py): x spre est, y spre nord, în km de la Galați; pagina Radar folosește
# aceeași grilă pe o fereastră mai mare (toată țara), descrisă în frames.js (ph, pw, gi, gj) — vezi cells_radar
CENTER = (45.4353, 28.0080)
KX = 111.32 * math.cos(math.radians(CENTER[0]))
KY = 110.57
HALF = 250
RADIUS = 250.0


def http(url, timeout=60, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo-evaluare/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404) or k == tries - 1:
                raise
        except Exception:
            if k == tries - 1:
                raise
        time.sleep(3 * (k + 1))


def js_obj(txt):
    """conținutul unui fișier „window.X=…;” (sau „window.X=window.X||{};window.X[h]=…;”)"""
    i = txt.index("=")
    body = txt[i + 1:].strip().rstrip(";")
    if body.startswith("window."):
        body = body[body.index("=", body.index("]")) + 1:].strip().rstrip(";")
    return json.loads(body)


def hkey(t):
    return t.strftime("%Y-%m-%dT%H")


def ep_h(t):
    return int(t.timestamp() // 3600)


def from_ep_h(e):
    return datetime.fromtimestamp(int(e) * 3600, tz=timezone.utc)


# ---------------- stații și măsurători ----------------
def stations():
    st = js_obj(open(STATIONS, encoding="utf-8").read())["st"]       # [id, nume, lon, lat, alt]
    return [s[0] for s in st], np.array([s[2] for s in st], float), np.array([s[3] for s in st], float), [s[1] for s in st]


def station_alt():
    st = js_obj(open(STATIONS, encoding="utf-8").read())["st"]
    return np.array([s[4] if len(s) > 4 and s[4] is not None else np.nan for s in st], float)


def obs_value(rows, t, var):
    """măsurătoarea la stație pentru ora t (sfârșitul orei); None dacă lipsește"""
    r = rows.get(hkey(t)) if rows else None
    if not r or len(r) > 9:                            # rând din buletinul ANM (buletin.py), incomplet: se așteaptă EUMETNET
        return None
    if var == "T":
        return r[2]
    if var == "W":
        return None if r[0] is None else r[0] * 3.6
    if var == "G":
        return None if len(r) < 2 or r[1] is None else r[1] * 3.6
    if var == "P":
        return None if len(r) < 5 or r[4] is None else r[4]
    return None


# ---------------- despachetare ----------------
def unpack_med(d, h, w):
    """inversul codării paginilor de model (predictor MED / LOCO-I, zigzag pe 16 biți, gzip, base64) — ca în pagini"""
    import base64
    b = np.frombuffer(gzip.decompress(base64.b64decode(d)), np.uint8)
    n = h * w
    z = b[:n].astype(np.int64) | (b[n:2 * n].astype(np.int64) << 8)
    r = ((z >> 1) ^ -(z & 1)).reshape(h, w)
    x = np.zeros((h, w), np.int64)
    x[0, :] = np.cumsum(r[0, :]); x[:, 0] = np.cumsum(r[:, 0]); x[0, 0] = r[0, 0]
    for s in range(2, h + w - 1):
        i = np.arange(max(1, s - w + 1), min(h - 1, s - 1) + 1)
        j = s - i
        a = x[i, j - 1]; bb = x[i - 1, j]; c = x[i - 1, j - 1]
        mx = np.maximum(a, bb); mn = np.minimum(a, bb)
        x[i, j] = r[i, j] + np.where(c >= mx, mn, np.where(c <= mn, mx, a + bb - c))
    return x


def field(f, h, w):
    return ((unpack_med(f["d"], h, w) + f["k0"]) * f["st"]).astype(np.float64)


def unpack_rgd(path):
    """fișierele .dat ale paginilor Radar și Drumuri: gzip('RGD1' + lungime + antet JSON + int16)"""
    b = gzip.decompress(open(path, "rb").read())
    if b[:4] != b"RGD1":
        raise ValueError("format necunoscut: %s" % path)
    n = struct.unpack("<I", b[4:8])[0]
    hdr = json.loads(b[8:8 + n]); off = 8 + n
    h, w = hdr["h"], hdr["w"]
    out = {}
    for name, sc in hdr["f"]:
        a = np.frombuffer(b, "<i2", h * w, off).astype(np.float64); off += 2 * h * w
        a = np.where(a <= -32767, np.nan, a / sc)
        out[name] = a.reshape(h, w)
    return out, hdr


def cells_1km(slon, slat):
    """rândul și coloana grilei de 1 km (pagina Radar / Drumuri) a fiecărei stații; -1 în afara cercului"""
    x = np.round((slon - CENTER[1]) * KX).astype(int); y = np.round((slat - CENTER[0]) * KY).astype(int)
    r = HALF - y; c = x + HALF
    ok = (r >= 0) & (r <= 2 * HALF) & (c >= 0) & (c <= 2 * HALF) & (np.hypot(x, y) <= RADIUS)
    return np.where(ok, r, -1), np.where(ok, c, -1)


def cells_radar(slon, slat, st):
    """rândul și coloana stațiilor în fereastra paginii Radar (toată țara, din frames.js); -1 în afara razei radarelor"""
    if "ph" not in st:                                   # pagina veche: pătratul de ±250 km
        return cells_1km(slon, slat)
    x = np.round((slon - CENTER[1]) * KX).astype(int); y = np.round((slat - CENTER[0]) * KY).astype(int)
    r = st["gi"] - y; c = x + st["gj"]
    ok = (r >= 0) & (r < st["ph"]) & (c >= 0) & (c < st["pw"])
    rk = float(st.get("range_km", 230.0))
    near = np.zeros(ok.shape, bool)
    for la, lo, _h in (st.get("radar_pos") or {}).values():
        p1, p2 = np.radians(slat), np.radians(la)
        a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lo - slon) / 2) ** 2
        near |= 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1))) <= rk
    ok &= near
    return np.where(ok, r, -1), np.where(ok, c, -1)


# ---------------- prognoze în așteptare ----------------
def pend_path(src, name, issue):
    return os.path.join(ED, "p_%s_%s_%s.npz" % (src, name, issue))


def save_pending(src, name, issue, ids, vt, lead, vals, pdur):
    """vt: orele de valabilitate (sfârșitul orei, ore de la 1970); lead: termenul (ore la modele, minute în rest);
       vals: {var: (K, NS)}; pdur: durata precipitației (ore) pentru fiecare termen"""
    os.makedirs(ED, exist_ok=True)
    p = pend_path(src, name, issue)
    arr = {"ids": np.array(ids), "vt": np.asarray(vt, np.int64), "lead": np.asarray(lead, np.int32),
           "pdur": np.asarray(pdur, np.int16), "done": np.zeros(len(vt), bool)}
    for v in VARS:
        arr[v] = np.asarray(vals.get(v, np.full((len(vt), len(ids)), np.nan)), np.float32)
    np.savez_compressed(p + ".tmp.npz", **arr)
    os.replace(p + ".tmp.npz", p)


# ---------------- 1. modelele ----------------
def capture_models(ids, slon, slat, deadline):
    done = load_json(os.path.join(ED, "capturat_modele.json"), {})
    now = datetime.now(timezone.utc)
    for name, repo in MODELS:
        if time.time() > deadline:
            break
        base = SITE + repo + "/data/"
        try:
            runs = js_obj(http(base + "runs.js?t=%d" % time.time()).decode("utf-8"))
        except Exception as e:
            log.warning("%s: lista rulărilor nu poate fi citită (%s)", name, e)
            continue
        for r in runs:
            run = r["run"]
            ref = datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=timezone.utc)
            key = "%s_%s" % (name, run)
            if done.get(key, {}).get("gata") or ref < now - timedelta(days=3) or time.time() > deadline:
                continue
            try:
                meta = js_obj(http(base + run + "/meta.js").decode("utf-8"))
            except Exception as e:
                log.info("%s %s: meta.js nu poate fi citit (%s)", name, run, e)
                continue
            g = meta["grid"]
            ii = np.round((slon - g["lon0"]) / g["dlon"]).astype(int); jj = np.round((slat - g["lat0"]) / g["dlat"]).astype(int)
            ok = (ii >= 0) & (ii < g["w"]) & (jj >= 0) & (jj < g["h"])
            iic, jjc = np.clip(ii, 0, g["w"] - 1), np.clip(jj, 0, g["h"] - 1)
            hours = [(h, a, b) for h, (a, b) in zip(meta["hours"], meta["pint"]) if h <= MAX_LEAD_H]
            have = set(done.get(key, {}).get("h", []))
            todo = [x for x in hours if x[0] not in have]
            if not todo:
                done[key] = {"gata": True, "h": sorted(have)}
                continue
            vt, lead, pdur, V = [], [], [], {v: [] for v in VARS}
            for h, a, b in todo:
                if time.time() > deadline:
                    break
                try:
                    o = js_obj(http(base + "%s/h%02d.js" % (run, h), timeout=90).decode("utf-8"))["f"]
                except Exception as e:
                    log.info("%s %s +%dh: nu poate fi citit (%s)", name, run, h, e)
                    break
                t2 = field(o["t2m"], g["h"], g["w"])
                if np.nanmedian(t2) > 150:                    # ALARO: kelvin în fișierele paginii
                    t2 = t2 - 273.15
                ws = np.hypot(field(o["u10"], g["h"], g["w"]), field(o["v10"], g["h"], g["w"])) * 3.6
                if "gust" in o:
                    gs = np.maximum(field(o["gust"], g["h"], g["w"]) * 3.6, ws)
                elif "ug" in o and "vg" in o:
                    gs = np.hypot(field(o["ug"], g["h"], g["w"]), field(o["vg"], g["h"], g["w"])) * 3.6
                else:
                    gs = None
                pr = np.maximum(field(o["prectot"], g["h"], g["w"]), 0) if "prectot" in o else None
                pick = lambda A: np.where(ok, A[jjc, iic], np.nan) if A is not None else np.full(len(ids), np.nan)
                vt.append(ep_h(ref) + h); lead.append(h); pdur.append(int(round(b - a)))
                V["T"].append(pick(t2)); V["W"].append(pick(ws)); V["G"].append(pick(gs))
                # precipitațiile modelului = totalul intervalului (a, b] (ore de la rulare); se compară doar cele orare
                V["P"].append(pick(pr) if pr is not None and int(round(b - a)) == 1 else np.full(len(ids), np.nan))
                have.add(h)
            if vt:
                save_pending("modele", name, "%s_%03d" % (run, min(lead)), ids, vt, lead, {k: np.array(v) for k, v in V.items()}, pdur)
                log.info("%s %s: %d termene reținute (+%d…+%d h)", name, run, len(vt), min(lead), max(lead))
            complete = (r.get("h1") or 0) <= max(h for h, _, _ in hours) if hours else False
            done[key] = {"gata": bool(complete and len(have) >= len(hours)), "h": sorted(have)}
    lim = (now - timedelta(days=4)).strftime("%Y%m%d%H")
    done = {k: v for k, v in done.items() if k.split("_")[1] >= lim}
    save_json(os.path.join(ED, "capturat_modele.json"), done)


# ---------------- 1b. modelele prin Open-Meteo (GFS, UKMO, ARPEGE) ----------------
def capture_openmeteo(ids, slon, slat, deadline):
    """ultima rulare a fiecărui model, la toate stațiile (o cerere pe model), o singură dată pe rulare"""
    done = load_json(os.path.join(ED, "capturat_openmeteo.json"), {})
    alt = station_alt()
    lat = ",".join("%.4f" % x for x in slat); lon = ",".join("%.4f" % x for x in slon)
    elev = ",".join("%.0f" % x if np.isfinite(x) else "nan" for x in alt)
    for name, mid, meta_id, p_max in OM_MODELS:
        if time.time() > deadline:
            break
        try:
            meta = json.loads(http("https://api.open-meteo.com/data/%s/static/meta.json" % meta_id, timeout=30))
            run_t = int(meta["last_run_initialisation_time"])
        except Exception as e:
            log.info("%s: ora rulării nu poate fi citită (%s)", name, e)
            continue
        if time.time() - run_t > 2 * 86400:
            log.warning("%s: metadatele Open-Meteo arată o rulare veche (%s) — nu rețin", name,
                        datetime.fromtimestamp(run_t, timezone.utc).strftime("%d.%m %H UTC"))
            continue
        key = "%s_%d" % (name, run_t)
        if done.get(key):
            continue
        url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&forecast_days=4"
               "&hourly=temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation&timezone=GMT&timeformat=unixtime" % (lat, lon, elev, mid))
        try:
            js = json.loads(http(url, timeout=120))
        except Exception as e:
            log.info("%s: prognoza la stații nu poate fi citită (%s)", name, e)
            continue
        if isinstance(js, dict):
            js = [js]
        if len(js) != len(ids):
            log.warning("%s: %d puncte primite pentru %d stații — nu rețin", name, len(js), len(ids)); continue
        tt = np.array(js[0]["hourly"]["time"], np.int64)
        run_h = run_t // 3600
        sel = [k for k, t in enumerate(tt) if 1 <= t // 3600 - run_h <= MAX_LEAD_H]
        if not sel:
            continue
        def col(v):
            return np.array([[np.nan if j["hourly"][v][k] is None else j["hourly"][v][k] for j in js] for k in sel], float)
        V = {"T": col("temperature_2m"), "W": col("wind_speed_10m"), "G": col("wind_gusts_10m"), "P": col("precipitation")}
        lead = [int(tt[k] // 3600 - run_h) for k in sel]
        V["P"][np.array(lead) > p_max, :] = np.nan
        V["G"] = np.fmax(V["G"], V["W"])
        save_pending("modele", name, "%d_%03d" % (run_h, min(lead)), ids, [int(tt[k] // 3600) for k in sel], lead, V, [1] * len(sel))
        done[key] = True
        log.info("%s rularea %s: %d termene reținute la %d stații (Open-Meteo)", name,
                 datetime.fromtimestamp(run_t, timezone.utc).strftime("%d.%m %H UTC"), len(sel), len(ids))
    lim = time.time() - 4 * 86400
    done = {k: v for k, v in done.items() if int(k.split("_")[1]) >= lim}
    save_json(os.path.join(ED, "capturat_openmeteo.json"), done)


# ---------------- 1c. modelele brute (controlul rafinării) ----------------
def capture_raw(ids, slon, slat, deadline):
    """rulările de la 00 și 12 UTC din ultimele RAW_DAYS zile (aceleași ca pe paginile ICON / ECMWF), la toate stațiile,
       o cerere pe rulare; o rulare deja reținută nu se mai cere"""
    done = load_json(os.path.join(ED, "capturat_brut.json"), {})
    now = datetime.now(timezone.utc)
    lat = ",".join("%.4f" % x for x in slat); lon = ",".join("%.4f" % x for x in slon)
    elev = ",".join("nan" for _ in slat)
    r_last = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=7)
    r_last = r_last.replace(hour=12 if r_last.hour >= 12 else 0)
    runs = [r_last - timedelta(hours=12 * k) for k in range(2 * RAW_DAYS)]
    for name, api, _repo in RAW_MODELS:
        for ref in runs:
            if time.time() > deadline:
                break
            key = "%s_%s" % (name, ref.strftime("%Y%m%d%H"))
            if done.get(key, 0) is True or (isinstance(done.get(key), int) and done[key] >= 3):
                continue
            url = ("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s"
                   "&run=%s&forecast_hours=%d&hourly=temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation"
                   "&timezone=GMT&timeformat=unixtime" % (lat, lon, elev, api, ref.strftime("%Y-%m-%dT%H:%M"), MAX_LEAD_H + 1))
            try:
                js = json.loads(http(url, timeout=120))
            except Exception as e:
                done[key] = (done.get(key, 0) if isinstance(done.get(key), int) else 0) + 1
                log.info("%s rularea %s: nu poate fi citită (%s)", name, ref.strftime("%d.%m %H UTC"), e)
                continue
            if isinstance(js, dict):
                js = [js]
            if len(js) != len(ids) or "hourly" not in js[0]:
                log.warning("%s rularea %s: răspuns incomplet — nu rețin", name, ref.strftime("%d.%m %H UTC")); continue
            tt = np.array(js[0]["hourly"]["time"], np.int64)
            run_h = int(ref.timestamp()) // 3600
            sel = [k for k, t in enumerate(tt) if 1 <= t // 3600 - run_h <= MAX_LEAD_H]
            if not sel:
                continue
            def col(v):
                return np.array([[np.nan if j["hourly"][v][k] is None else j["hourly"][v][k] for j in js] for k in sel], float)
            V = {"T": col("temperature_2m"), "W": col("wind_speed_10m"), "G": col("wind_gusts_10m"), "P": col("precipitation")}
            V["G"] = np.fmax(V["G"], V["W"])
            lead = [int(tt[k] // 3600 - run_h) for k in sel]
            save_pending("modele", name, "%d_%03d" % (run_h, min(lead)), ids, [int(tt[k] // 3600) for k in sel], lead, V, [1] * len(sel))
            done[key] = True
            log.info("%s rularea %s: %d termene reținute la %d stații", name, ref.strftime("%d.%m %H UTC"), len(sel), len(ids))
    lim = (now - timedelta(days=RAW_DAYS + 2)).strftime("%Y%m%d%H")
    done = {k: v for k, v in done.items() if k.rsplit("_", 1)[1] >= lim}
    save_json(os.path.join(ED, "capturat_brut.json"), done)


# ---------------- 1c. modelele IMGW (în probă) ----------------
def imgw_grid_values(codes):
    """coduri ale grilei IMGW -> mm/h (mijlocul clasei); 255 (fără date) -> NaN. Ploaie, lapoviță și ninsoare la fel:
       pluviometrul măsoară totalul, ninsoarea e în echivalent apă."""
    c = np.asarray(codes, np.int64)
    k = np.where(c == 255, 0, c % 10)
    return np.where(c == 255, np.nan, np.where(c == 0, 0.0, IMGW_MID[k]))


def capture_imgw(ids, slon, slat, deadline):
    done = load_json(os.path.join(ED, "capturat_imgw.json"), {})
    now = datetime.now(timezone.utc)
    base = SITE + "harti-observatii/imgw/"
    # a) grila din hărțile-imagine: fiecare oră se reține o singură dată pe rulare, doar înainte de ora de valabilitate
    for name, code in IMGW_GRID:
        if time.time() > deadline:
            break
        try:
            raw = gzip.decompress(http(base + "grila/%s.bin?t=%d" % (code, time.time()), timeout=120))
        except Exception as e:
            log.info("%s: grila nu poate fi citită (%s)", name, e)
            continue
        k = raw.index(b"\n")
        head = json.loads(raw[:k])
        lat0, lon0, dlat, dlon, ny, nx = head["grid"]
        planes = np.frombuffer(raw[k + 1:], np.uint8).reshape(len(head["hours"]), ny, nx)
        ii = np.round((slon - lon0) / dlon).astype(int); jj = np.round((slat - lat0) / dlat).astype(int)
        ok = (ii >= 0) & (ii < nx) & (jj >= 0) & (jj < ny)
        ii, jj = np.clip(ii, 0, nx - 1), np.clip(jj, 0, ny - 1)
        by_run = {}
        for n, hrec in enumerate(head["hours"]):
            vt = datetime.strptime(hrec["valid"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
            rt = datetime.strptime(hrec["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc)
            key = "%s_%s_%s" % (code, hrec["run"], hrec["valid"])
            lead = int((vt - rt).total_seconds() // 3600)
            if key in done or vt <= now or not 1 <= lead <= MAX_LEAD_H:
                continue
            p = np.where(ok, imgw_grid_values(planes[n][jj, ii]), np.nan)
            by_run.setdefault(hrec["run"], []).append((ep_h(vt), lead, p))
            done[key] = 1
        for run, rows in by_run.items():
            rows.sort()
            V = {"P": np.array([r[2] for r in rows])}
            save_pending("modele", name, "%s_%03d" % (run, rows[0][1]), ids, [r[0] for r in rows], [r[1] for r in rows],
                         V, [1] * len(rows))
            log.info("%s rularea %s: %d ore reținute (+%d…+%d h)", name, run, len(rows), rows[0][1], rows[-1][1])
    # b) seriile GRIB (nordul țării), valori exacte: o rulare se reține o singură dată
    for name, model in IMGW_GRIB:
        if time.time() > deadline:
            break
        folder = base + model + "/series/"
        try:
            index = json.loads(http(folder + "index.json?t=%d" % time.time()).decode("utf-8"))
        except Exception as e:
            log.info("%s: seriile nu pot fi citite (%s)", name, e)
            continue
        run = index["run"]
        key = "%s_%s" % (model, run.replace("_", ""))
        if done.get(key):
            continue
        rt = datetime.strptime(run, "%Y%m%d_%H").replace(tzinfo=timezone.utc)
        rows, ok_all = {}, True
        for h in sorted(index["hours"]):
            try:
                raw = gzip.decompress(http(folder + "%d.bin?run=%s" % (h, run), timeout=90))
            except Exception as e:
                log.info("%s %s +%dh: nu poate fi citit (%s)", name, run, h, e)
                ok_all = False
                break
            k = raw.index(b"\n")
            head = json.loads(raw[:k])
            if head.get("run") != run or head.get("hour") != h:
                ok_all = False
                break
            x0, y0, x1, y1, w, hh = head["grid"]
            body = np.frombuffer(raw[k + 1:], "<u2")
            vals = {}
            for n, (fk, unit, span, lo, hi) in enumerate(head["fields"]):
                q = body[n * w * hh:(n + 1) * w * hh].reshape(hh, w).astype(np.float64)
                vals[fk] = (np.where(q == 65535, np.nan, lo + q * (hi - lo) / 65534), unit)
            rows[h] = (vals, (x0, y0, x1, y1, w, hh))
        if not ok_all or not rows:
            continue
        x0, y0, x1, y1, w, hh = next(iter(rows.values()))[1]
        ii = np.round((slon - x0) * (w - 1) / (x1 - x0)).astype(int); jj = np.round((slat - y0) * (hh - 1) / (y1 - y0)).astype(int)
        inside = (slon >= x0) & (slon <= x1) & (slat >= y0) & (slat <= y1)
        ii, jj = np.clip(ii, 0, w - 1), np.clip(jj, 0, hh - 1)
        pick = lambda A: np.where(inside, A[jj, ii], np.nan)
        hours = sorted(rows)
        vt, lead, pdur, V = [], [], [], {v: [] for v in VARS}
        for n, h in enumerate(hours):
            if h < 1 or h > MAX_LEAD_H:
                continue
            vals, _ = rows[h]
            if "temperature_2m" not in vals:
                continue
            t2, unit = vals["temperature_2m"]
            if unit == "K":
                t2 = t2 - 273.15
            ws = np.hypot(vals["wind_u_10m"][0], vals["wind_v_10m"][0]) * 3.6 if "wind_u_10m" in vals and "wind_v_10m" in vals else None
            step = h - hours[n - 1] if n else None
            pr = None
            if step == 1 and "precipitation_accumulation" in vals and "precipitation_accumulation" in rows[hours[n - 1]][0]:
                pr = np.maximum(vals["precipitation_accumulation"][0] - rows[hours[n - 1]][0]["precipitation_accumulation"][0], 0)
            vt.append(ep_h(rt) + h); lead.append(h); pdur.append(step or 0)
            V["T"].append(pick(t2)); V["W"].append(pick(ws) if ws is not None else np.full(len(ids), np.nan))
            V["G"].append(np.full(len(ids), np.nan))
            V["P"].append(pick(pr) if pr is not None else np.full(len(ids), np.nan))
        if vt:
            save_pending("modele", name, "%s_%03d" % (run.replace("_", ""), min(lead)), ids, vt, lead,
                         {k2: np.array(v) for k2, v in V.items()}, pdur)
            log.info("%s rularea %s: %d termene la %d stații din nord", name, run, len(vt), int(inside.sum()))
        done[key] = True
    lim = (now - timedelta(days=4)).strftime("%Y%m%d%H")
    done = {k2: v for k2, v in done.items() if k2.split("_")[1] >= lim}
    save_json(os.path.join(ED, "capturat_imgw.json"), done)


# ---------------- 2. prognoza radar ----------------
def capture_radar(ids, slon, slat):
    out = os.path.join(HERE, "radar")
    try:
        state = js_obj(open(os.path.join(out, "frames.js"), encoding="utf-8").read())
    except Exception as e:
        log.info("radar: frames.js lipsește (%s)", e)
        return
    fr = [f for f in state.get("frames", []) if f.get("nowcast") and os.path.exists(os.path.join(out, "%s_N.dat" % f["key"]))]
    if not fr:
        return
    f = fr[-1]
    mark = os.path.join(ED, "capturat_radar.txt")
    last = open(mark).read().strip() if os.path.exists(mark) else ""
    if f["key"] <= last:
        return
    t0 = datetime.strptime(f["t"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    N, _ = unpack_rgd(os.path.join(out, "%s_N.dat" % f["key"]))
    C, _ = unpack_rgd(os.path.join(out, "%s_C.dat" % f["key"]))
    r, c = cells_radar(slon, slat, state)
    ok = r >= 0
    pick = lambda A: np.where(ok, A[np.clip(r, 0, A.shape[0] - 1), np.clip(c, 0, A.shape[1] - 1)], np.nan)
    # intensitatea (mm/h) la termenele disponibile: acum, +10 … +120 (la 10 min), +150 … +360 (la 30 min)
    rate = {0: pick(C["rate"])} if "rate" in C else {}
    for k, A in N.items():
        if k[0] == "f" and k[1:].isdigit():
            rate[int(k[1:])] = pick(np.nan_to_num(A))
    T = {0: pick(C["t2"])} if "t2" in C else {}
    G = {0: pick(C["gst"])} if "gst" in C else {}
    for k, A in N.items():
        if k[0] in "TG" and k[1:].isdigit():
            (T if k[0] == "T" else G)[int(k[1:])] = pick(A)
    save_pending("radar", "radar", f["key"], ids, *series_hourly(t0, rate, T, G, 360, len(ids)))
    open(mark, "w").write(f["key"])
    log.info("radar: prognoza emisă la %s reținută", f["t"])


def series_hourly(t0, rate, T, G, max_min, ns):
    """din termenele (minute de la t0) ale unei prognoze: valorile la fiecare oră fixă H din (t0, t0 + max_min]
       (T și rafala interpolate liniar între termenele vecine) și precipitațiile orei [H−1 h, H] (integrala intensității,
       metoda trapezelor) — doar pentru orele acoperite complet de prognoză"""
    vt, lead, pdur = [], [], []
    V = {v: [] for v in VARS}
    H = t0.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while (H - t0).total_seconds() / 60 <= max_min:
        L = (H - t0).total_seconds() / 60.0
        row = {}
        for nm, S in (("T", T), ("G", G)):
            ks = sorted(S)
            a = [k for k in ks if k <= L]; b = [k for k in ks if k >= L]
            if a and b:
                ka, kb = a[-1], b[0]
                row[nm] = S[ka] if kb == ka else S[ka] + (S[kb] - S[ka]) * (L - ka) / (kb - ka)
        ks = sorted(rate)
        L0 = L - 60
        if ks and L0 >= ks[0] and L <= ks[-1]:
            pts = sorted(set([L0, L] + [k for k in ks if L0 < k < L]))
            vals = []
            for p in pts:
                a = [k for k in ks if k <= p][-1]; b = [k for k in ks if k >= p][0]
                vals.append(rate[a] if b == a else rate[a] + (rate[b] - rate[a]) * (p - a) / (b - a))
            acc = sum((vals[i] + vals[i + 1]) / 2.0 * (pts[i + 1] - pts[i]) / 60.0 for i in range(len(pts) - 1))
            row["P"] = acc
        if row:
            vt.append(ep_h(H)); lead.append(int(round(L))); pdur.append(1)
            for v in VARS:
                V[v].append(row.get(v, np.full(ns, np.nan)))
        H += timedelta(hours=1)
    return vt, lead, {k: np.array(v) if v else np.zeros((0, ns)) for k, v in V.items()}, pdur


# ---------------- 3. prognoza de la Drumuri ----------------
def capture_drumuri(ids, slon, slat):
    dd = os.path.join(HERE, "drumuri")
    try:
        meta = js_obj(open(os.path.join(dd, "index.js"), encoding="utf-8").read())
    except Exception as e:
        log.info("drumuri: index.js lipsește (%s)", e)
        return
    mark = os.path.join(ED, "capturat_drumuri.txt")
    last = open(mark).read().strip() if os.path.exists(mark) else ""
    if meta["updated"] <= last:
        return
    leads = meta.get("leads") or []
    if not leads:
        return
    t0 = datetime.strptime(leads[0]["t"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    r, c = cells_1km(slon, slat)
    ok = r >= 0
    rate, T, G, W = {}, {}, {}, {}
    for L in leads:
        try:
            F, hdr = unpack_rgd(os.path.join(dd, L["f"]))
        except Exception as e:
            log.info("drumuri: %s nu poate fi citit (%s)", L["f"], e)
            continue
        if (hdr["h"], hdr["w"]) != (2 * HALF + 1, 2 * HALF + 1):
            log.warning("drumuri: grilă neașteptată %sx%s", hdr["h"], hdr["w"])
            return
        tL = datetime.strptime(L["t"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        m = (tL - t0).total_seconds() / 60.0
        pick = lambda A: np.where(ok, A[np.clip(r, 0, 2 * HALF), np.clip(c, 0, 2 * HALF)], np.nan)
        T[m] = pick(F["ta"]); G[m] = pick(F["g"]); W[m] = pick(F["u"] * 3.6)
        rate[m] = pick(np.nan_to_num(F["rain"]) + np.nan_to_num(F["snow"]))
    if not T:
        return
    vt, lead, V, pdur = series_hourly(t0, rate, T, G, 720, len(ids))
    # vântul: interpolat la ora fixă ca temperatura
    _, _, VW, _ = series_hourly(t0, {}, W, {}, 720, len(ids))
    V["W"] = VW["T"] if len(VW["T"]) == len(vt) else np.full((len(vt), len(ids)), np.nan)
    save_pending("drumuri", "drumuri", t0.strftime("%Y%m%d%H%M"), ids, vt, lead, V, pdur)
    open(mark, "w").write(meta["updated"])
    log.info("drumuri: prognoza de la %s reținută (%d ore)", leads[0]["t"], len(vt))


# ---------------- comparația cu măsurătorile ----------------
def blank(var):
    return [0, 0.0, 0.0, 0.0] + ([0] * 8 if var == "P" else [])


def add(acc, var, e, f, o):
    acc[0] += int(e.size); acc[1] += float(e.sum()); acc[2] += float((e * e).sum()); acc[3] += float(np.abs(e).sum())
    if var == "P":
        for k, thr in enumerate(THR):
            fy, oy = f >= thr, o >= thr
            acc[4 + 4 * k] += int((fy & oy).sum()); acc[5 + 4 * k] += int((fy & ~oy).sum())
            acc[6 + 4 * k] += int((~fy & oy).sum()); acc[7 + 4 * k] += int((~fy & ~oy).sum())


def bucket(src, lead):
    for a, b, lab in BUCKETS[src]:
        if a <= lead <= b:
            return lab
    return None


def audit_keys(src, lead):
    """grupe suplimentare pentru audit, lângă „2–6 h”; pagina și ponderile nu le folosesc"""
    return ["2–4 h" if lead <= 240 else "4–6 h"] if src == "radar" and 120 < lead <= 360 else []


def near_galati(ids, km=100.0):
    """stațiile la cel mult km de Galați (14 la 100 km; la 60 km ar fi doar Galați și Brăila)"""
    sid, slon, slat, _ = stations()
    d = np.hypot((slon - CENTER[1]) * KX, (slat - CENTER[0]) * KY)
    near = {str(i) for i, x in zip(sid, d) if x <= km}
    return np.array([i in near for i in ids])


def copie_lim():
    """ultima oră (epocă) deja numărată în copia din 22.12.2026; 0 dacă nu există copia"""
    try:
        with gzip.open(os.path.join(HERE, "reparare_20261222.json.gz"), "rt", encoding="utf-8") as fh:
            t = json.load(fh)["evaluat_pana_la"]
        return ep_h(datetime.strptime(t, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc))
    except (OSError, ValueError, KeyError):
        return 0


def verify(store, days, hours):
    now = datetime.now(timezone.utc)
    lim_c = copie_lim()
    n_new = 0
    for nm in sorted(os.listdir(ED)) if os.path.isdir(ED) else []:
        if not (nm.startswith("p_") and nm.endswith(".npz")):
            continue
        p = os.path.join(ED, nm)
        src, name = nm.split("_")[1], nm.split("_")[2]
        try:
            with np.load(p) as z:
                d = {k: z[k] for k in z.files}
        except Exception as e:
            log.warning("%s nu poate fi citit (%s); îl șterg", nm, e)
            os.remove(p); continue
        ids = [str(x) for x in d["ids"]]
        rows = [store.get(i) for i in ids]
        near = near_galati(ids) if src == "radar" else None
        changed = False
        for k in range(len(d["vt"])):
            if d["done"][k]:
                continue
            if d["vt"][k] <= lim_c:                   # numărată deja înainte de 22.12.2026, 17:20 UTC
                d["done"][k] = True; changed = True
                continue
            t = from_ep_h(d["vt"][k])
            if now < t + timedelta(hours=OBS_DELAY_H):
                continue
            lab = bucket(src, int(d["lead"][k]))
            have_obs = False
            for var in VARS:
                f = d[var][k].astype(np.float64)
                o = np.array([obs_value(rw, t, var) if rw else None for rw in rows], dtype=float)
                m = np.isfinite(f) & np.isfinite(o)
                if np.isfinite(o).sum() > 0:
                    have_obs = True
                if lab is None or not m.any():
                    continue
                e = f[m] - o[m]
                kk = "%s|%s|%s|%s" % (src, name, var, lab)
                add(days.setdefault(t.strftime("%Y-%m-%d"), {}).setdefault(kk, blank(var)), var, e, f[m], o[m])
                add(hours.setdefault(hkey(t), {}).setdefault(kk, blank(var)), var, e, f[m], o[m])
                if src == "radar" and var == "P":     # audit: 2–4 h și 4–6 h separat; stațiile din jurul Galațiului
                    dz = days[t.strftime("%Y-%m-%d")]
                    loc = m & near
                    for lb in audit_keys(src, int(d["lead"][k])):
                        add(dz.setdefault("radar|radar|P|" + lb, blank(var)), var, e, f[m], o[m])
                    for lb in [lab] + audit_keys(src, int(d["lead"][k])):
                        if loc.any():
                            add(dz.setdefault("radar|galati|P|" + lb, blank(var)), var, f[loc] - o[loc], f[loc], o[loc])
                n_new += int(m.sum())
            if have_obs or now > t + timedelta(hours=GIVE_UP_H):
                d["done"][k] = True; changed = True
        if d["done"].all():
            os.remove(p)
        elif changed:
            np.savez_compressed(p + ".tmp.npz", **d)
            os.replace(p + ".tmp.npz", p)
    lim_d = (now - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    lim_h = hkey(now - timedelta(hours=49))
    for k in [k for k in days if k < lim_d]:
        del days[k]
    for k in [k for k in hours if k < lim_h]:
        del hours[k]
    return n_new


# ---------------- rezumatul publicat ----------------
PERIODS = [("24h", "ultimele 24 h", 1), ("7z", "7 zile", 7), ("30z", "30 de zile", 30), ("90z", "trimestru (90 de zile)", 90),
           ("365z", "an (365 de zile)", 365)]


def scores(acc, var):
    n = acc[0]
    if not n:
        return None
    s = {"n": n, "bias": round(acc[1] / n, 2), "mae": round(acc[3] / n, 2), "rmse": round(math.sqrt(acc[2] / n), 2)}
    if var == "P":
        for k, thr in enumerate(THR):
            a, b, c, _ = acc[4 + 4 * k:8 + 4 * k]
            s["pod%g" % thr] = round(a / (a + c), 2) if a + c else None
            s["far%g" % thr] = round(b / (a + b), 2) if a + b else None
            s["csi%g" % thr] = round(a / (a + b + c), 2) if a + b + c else None
            s["ev%g" % thr] = int(a + c)
    return s


def summarize(days, hours):
    now = datetime.now(timezone.utc)
    out = {}
    for pid, _, nd in PERIODS:
        acc = {}
        nzile = {}
        if pid == "24h":
            lim = hkey(now - timedelta(hours=24))
            sel = [v for k, v in hours.items() if k > lim]
        else:
            lim = (now - timedelta(days=nd)).strftime("%Y-%m-%d")
            sel = [v for k, v in days.items() if k > lim]
            for k, v in days.items():
                if k > lim:
                    for kk in v:
                        nzile[kk] = nzile.get(kk, 0) + 1
        for v in sel:
            for kk, a in v.items():
                tot = acc.setdefault(kk, [0] * len(a))
                for i, x in enumerate(a):
                    tot[i] += x
        res = {}
        for kk, a in acc.items():
            s = scores(a, kk.split("|")[2])
            if s:
                if nzile:
                    s["zile"] = nzile.get(kk, 0)
                res[kk] = s
        out[pid] = res
    return out


def ranking(days, hours):
    """cel mai fiabil model: pentru fiecare perioadă și grupă de termene, media pe variabile a raportului
       RMSE model / media RMSE a modelelor (sub 1 = mai bun decât media). Comparația e corectă doar pe aceleași
       cazuri: pentru fiecare variabilă se folosesc doar zilele (la „24 h”, orele) în care TOATE modelele comparate
       au date; un model nou (cu mai puține zile) restrânge comparația la zilele lui. Cel puțin 100 de comparații."""
    now = datetime.now(timezone.utc)
    rank = {}
    for pid, _, nd in PERIODS:
        if pid == "24h":
            lim = hkey(now - timedelta(hours=24)); units = [v for k, v in hours.items() if k > lim]
        else:
            lim = (now - timedelta(days=nd)).strftime("%Y-%m-%d"); units = [v for k, v in days.items() if k > lim]
        for _, _, lab in BUCKETS["modele"]:
            ratios = {m: [] for m in ALL_MODELS}
            for var in VARS:
                keys = {m: "modele|%s|%s|%s" % (m, var, lab) for m in ALL_MODELS}
                have = [m for m in ALL_MODELS if any(keys[m] in u for u in units)]
                common = [u for u in units if all(keys[m] in u for m in have)]
                if len(have) < 2 or not common:
                    continue
                rm = {}
                for m in have:
                    n = sum(u[keys[m]][0] for u in common); se = sum(u[keys[m]][2] for u in common)
                    if n >= 100 and se > 0:
                        rm[m] = math.sqrt(se / n)
                if len(rm) >= 2:
                    mean = sum(rm.values()) / len(rm)
                    for m, x in rm.items():
                        ratios[m].append(x / mean)
            sc = {m: round(sum(v) / len(v), 3) for m, v in ratios.items() if v}
            if sc:
                rank.setdefault(pid, {})[lab] = sorted(sc.items(), key=lambda x: x[1])
    return rank


def weights(days):
    """ponderile pentru prognoza combinată (pagina Meteograme, aplicația): invers proporționale cu eroarea pătratică
       medie (MSE) a fiecărui model, pe parametru — combinația liniară cu eroare minimă pentru erori independente
       (Bates și Granger, 1969; folosită la medierea multi-model, de ex. Krishnamurti et al., 1999). Din ultimele 30 de
       zile; global (toate termenele 1–72 h) și pe grupe de termene. Doar dacă fiecare model are cel puțin POND_MIN_N
       comparații pe parametru și există cel puțin POND_MIN_DAYS zile; altfel parametrul lipsește și se folosesc ponderi
       egale."""
    lim = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
    sel = {k: v for k, v in days.items() if k > lim}
    out = {"var": {}, "grupe": {}, "zile": len(sel), "metoda": "1/MSE, ultimele 30 de zile"}
    if len(sel) < POND_MIN_DAYS:
        return out
    for var in VARS:
        tot, grp = {}, {}
        for v in sel.values():
            for kk, a in v.items():
                src, m, vv, lab = kk.split("|")
                if src != "modele" or vv != var or m not in ALL_MODELS:
                    continue
                t = tot.setdefault(m, [0, 0.0]); t[0] += a[0]; t[1] += a[2]
                g = grp.setdefault(lab, {}).setdefault(m, [0, 0.0]); g[0] += a[0]; g[1] += a[2]
        ok = {m: n_se for m, n_se in tot.items() if n_se[0] >= POND_MIN_N and n_se[1] > 0}
        if len(ok) >= 2:
            inv = {m: n / se for m, (n, se) in ok.items()}
            S = sum(inv.values())
            out["var"][var] = {m: round(x / S, 4) for m, x in inv.items()}
        for lab, gm in grp.items():
            okg = {m: n_se for m, n_se in gm.items() if n_se[0] >= POND_MIN_N / 5 and n_se[1] > 0}
            if len(okg) >= 2:
                inv = {m: n / se for m, (n, se) in okg.items()}
                S = sum(inv.values())
                out["grupe"].setdefault(var, {})[lab] = {m: round(x / S, 4) for m, x in inv.items()}
    return out


def load_json(p, default):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return default


def save_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def repara(days, hours):
    """O singură dată: arhiva zilnică din copia publicată la 22.12.2026, 17:20 UTC. Orele deja numărate în ea se
       sar în verify (copie_lim)."""
    p, mark = os.path.join(HERE, "reparare_20261222.json.gz"), os.path.join(ED, "reparat_20261222b.txt")
    if os.path.exists(mark) or not os.path.exists(p):
        return days, hours
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        C = json.load(fh)
    days = C["evaluare"]
    save_json(os.path.join(ED, "zile.json"), days); save_json(os.path.join(ED, "ore.json"), {})
    open(mark, "w").write("1")
    log.info("arhiva evaluării refăcută din copia din 22.12.2026: %d zile", len(days))
    return days, {}


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t_start = time.time()
    os.makedirs(ED, exist_ok=True); os.makedirs(OUTE, exist_ok=True)
    import revenire_evaluare
    revenire_evaluare.converteste(ED)                 # o singură dată: starea scrisă de pasul 1, trecută la forma acestui cod
    zp, hp = os.path.join(ED, "zile.json"), os.path.join(ED, "ore.json")
    days = load_json(zp, None)
    if days is None:
        # memoria rulărilor s-a pierdut: arhiva publicată e copia de rezervă
        try:
            days = json.loads(http(SITE + "harti-observatii/evaluare/zile.json?t=%d" % time.time()).decode("utf-8"))
            log.info("arhiva zilnică refăcută de pe site (%d zile)", len(days))
        except Exception as e:
            log.info("arhiva zilnică nouă (%s)", e)
            days = {}
    hours = load_json(hp, {})
    days, hours = repara(days, hours)
    ids, slon, slat, names = stations()
    store = load_json(STORE, {})
    deadline = t_start + BUDGET_S
    for fn, args in ((capture_radar, (ids, slon, slat)), (capture_drumuri, (ids, slon, slat)),
                     (capture_openmeteo, (ids, slon, slat, deadline)), (capture_models, (ids, slon, slat, deadline)),
                     (capture_raw, (ids, slon, slat, deadline)), (capture_imgw, (ids, slon, slat, deadline))):
        try:
            fn(*args)
        except Exception:
            log.exception("%s a eșuat", fn.__name__)
    n = verify(store, days, hours)
    save_json(zp, days); save_json(hp, hours)
    summ = summarize(days, hours)
    first = min(days) if days else None
    meta = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "inceput": first,
            "zile_cu_date": len(days), "perioade": [[p, lab] for p, lab, _ in PERIODS],
            "grupe": {k: [lab for _, _, lab in v] for k, v in BUCKETS.items()}, "modele": ALL_MODELS, "modele_imgw": IMGW_MODELS,
            "praguri": THR, "scoruri": summ, "clasament": ranking(days, hours),
            "asteptare": len([x for x in os.listdir(ED) if x.startswith("p_")])}
    with open(os.path.join(OUTE, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.EVAL=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(OUTE, "index.js.tmp"), os.path.join(OUTE, "index.js"))
    save_json(os.path.join(OUTE, "zile.json"), days)
    pond = weights(days)
    pond["updated"] = meta["updated"]
    with open(os.path.join(OUTE, "ponderi.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.PONDERI=" + json.dumps(pond, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(OUTE, "ponderi.js.tmp"), os.path.join(OUTE, "ponderi.js"))
    log.info("ponderi: %s", ", ".join("%s %s" % (v, " ".join("%s=%.2f" % x for x in sorted(w.items()))) for v, w in pond["var"].items()) or
             "egale (prea puține date: %d zile)" % pond["zile"])
    log.info("evaluare: %d comparații noi; arhiva are %d zile (de la %s); %d prognoze în așteptare; %.0f s",
             n, len(days), first, meta["asteptare"], time.time() - t_start)


if __name__ == "__main__":
    main()
