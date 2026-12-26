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
import base64
import gzip
import hashlib
import json
import logging
import math
import math
import os
import re
import shutil
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib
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
# Ploaia orară ALARO, în probă: are dosarul ei (evaluare_proba, lângă cel oficial), cu evidența și sumele ei, scrise după ce evaluarea oficială s-a încheiat. Două serii, după proveniență, care nu se amestecă:
# „ALARO orar” = interval de o oră rafinat pe relief (formatul 7 sau rulări date de ANM deja pe oră); „ALARO orar f6” = diferența a două cumuluri
# deja rafinate (formatul 6). După trecerea paginii la formatul 7, a doua nu mai primește rulări noi.
ALARO_ORAR, ALARO_ORAR6 = "ALARO orar", "ALARO orar f6"
PROBA_S, PROBA_LIM_S = 60, 420      # secunde: timpul probei; proba nu mai pornește dacă evaluarea oficială a trecut de 7 minute (limita procesului e 10)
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
REC_ZILE = 30                                         # cât se păstrează prognozele rămase fără măsurătoare (fișierele n_…)
REC_CERERI = 5                                        # de câte ori se cere de la Ogimet o valoare (stație, oră, variabilă) care lipsește
REC_PAUZA = (1, 3, 6, 12)                             # orele de așteptare înainte de a doua, a treia … cerere
EVID_ZILE = 14                                        # cât se ține minte ce s-a încheiat: peste cele 12 zile ale arhivei orare
                                                      # (obs_harti.py, DAYS + 2), deci cât mai există cu ce compara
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


_MOM = [0]


def moment():
    """momentul reținerii (ns de la 1970), mereu crescător în același proces"""
    _MOM[0] = max(_MOM[0] + 1, time.time_ns())
    return _MOM[0]


def save_pending(src, name, issue, ids, vt, lead, vals, pdur):
    """vt: orele de valabilitate (sfârșitul orei, ore de la 1970); lead: termenul (ore la modele, minute în rest);
       vals: {var: (K, NS)}; pdur: durata precipitației (ore) pentru fiecare termen"""
    os.makedirs(ED, exist_ok=True)
    p = pend_path(src, name, issue)
    arr = {"ids": np.array(ids), "vt": np.asarray(vt, np.int64), "lead": np.asarray(lead, np.int32),
           "pdur": np.asarray(pdur, np.int16), "done": np.zeros(len(vt), bool),
           "gata": np.zeros((len(vt), len(VARS), len(ids)), bool), "cand": np.full((len(vt), len(VARS), len(ids)), moment(), np.int64)}
    for v in VARS:
        arr[v] = np.asarray(vals.get(v, np.full((len(vt), len(ids)), np.nan)), np.float32)
    vechi = []
    if os.path.exists(p):                             # aceeași rulare reținută din nou: termenele și stațiile vechi rămân
        try:
            vechi = [citeste(p)]
        except Exception as e:
            log.warning("%s nu poate fi citit la rescriere (%s)", os.path.basename(p), e)
    arr = uneste(vechi + [arr])
    np.savez_compressed(p + ".tmp.npz", **arr)
    os.replace(p + ".tmp.npz", p)


# ---------------- 1. modelele ----------------
def ore_oficiale(name, meta):
    """{ora: durata intervalului dat de model}. Oficial se compară numai ploaia dată pe o singură oră. La ALARO contează intervalul dat de ANM
       (pint_raw), nu cel publicat: orele obținute prin diferență nu intră în statisticile oficiale până la aprobarea ponderilor. Fără
       pint_raw, la formatul 7, rămâne sigură numai prima oră a rulării"""
    P = meta["pint"]
    if name == "ALARO" and meta.get("format", 0) >= 7:
        P = meta.get("pint_raw") or [(0, b) for _, b in P]
    return {h: int(round(b - a)) for h, (a, b) in zip(meta["hours"], P)}


def ora_alaro(base, run, meta, h):
    """fișierul orei, verificat că vine din aceeași publicare cu meta.js; altfel eroare, ca la un fișier lipsă: ora se reia la rularea următoare"""
    from radar_galati import set_comun
    o = js_obj(http(base + "%s/h%02d.js?r=%s-%s" % (run, h, meta.get("format"), re.sub(r"\D", "", str(meta.get("updated", "")))), timeout=90).decode("utf-8")); set_comun(meta, h, o)
    return o["f"]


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
                meta = js_obj(http(base + run + "/meta.js" + ("?r=%s" % re.sub(r"\D", "", str(r.get("updated", ""))) if name == "ALARO" else "")).decode("utf-8"))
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
            orar = ore_oficiale(name, meta)
            for h, a, b in todo:
                if time.time() > deadline:
                    break
                try:
                    o = ora_alaro(base, run, meta, h) if name == "ALARO" else js_obj(http(base + "%s/h%02d.js" % (run, h), timeout=90).decode("utf-8"))["f"]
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
                vt.append(ep_h(ref) + h); lead.append(h); pdur.append(orar[h])
                V["T"].append(pick(t2)); V["W"].append(pick(ws)); V["G"].append(pick(gs))
                # precipitațiile modelului = totalul intervalului (a, b] (ore de la rulare); se compară doar cele orare
                V["P"].append(pick(pr) if pr is not None and orar[h] == 1 else np.full(len(ids), np.nan))
                have.add(h)
            if vt:
                save_pending("modele", name, "%s_%03d" % (run, min(lead)), ids, vt, lead, {k: np.array(v) for k, v in V.items()}, pdur)
                log.info("%s %s: %d termene reținute (+%d…+%d h)", name, run, len(vt), min(lead), max(lead))
            complete = (r.get("h1") or 0) <= max(h for h, _, _ in hours) if hours else False
            done[key] = {"gata": bool(complete and len(have) >= len(hours)), "h": sorted(have)}
    lim = (now - timedelta(days=4)).strftime("%Y%m%d%H")
    done = {k: v for k, v in done.items() if k.split("_")[1] >= lim}
    save_json(os.path.join(ED, "capturat_modele.json"), done)


def capture_alaro_orar(ids, slon, slat, deadline):
    """ploaia orară ALARO, în probă, cu evidența ei (capturat_alaro_orar.json): o oră care nu a putut fi citită se reia la rularea următoare,
       fără legătură cu reținerea oficială"""
    p = os.path.join(ED, "capturat_alaro_orar.json"); done = load_json(p, {}); now = datetime.now(timezone.utc); base = SITE + dict(MODELS).get("ALARO", "") + "/data/"
    try:
        runs = js_obj(http(base + "runs.js?t=%d" % time.time()).decode("utf-8")) if "ALARO" in dict(MODELS) else []
    except Exception as e:
        log.info("%s: lista rulărilor nu poate fi citită (%s)", ALARO_ORAR, e); return
    for r in runs:
        run = r["run"]; ref = datetime.strptime(run, "%Y%m%d%H").replace(tzinfo=timezone.utc); C, erori = {}, 0
        if ref < now - timedelta(days=3) or time.time() > deadline:
            continue
        try:
            meta = js_obj(http(base + run + "/meta.js?t=%d" % time.time()).decode("utf-8"))
        except Exception as e:
            log.info("%s %s: meta.js nu poate fi citit (%s)", ALARO_ORAR, run, e); continue
        g, P = meta["grid"], dict(zip(meta["hours"], map(tuple, meta["pint"]))); cumul = lambda h: h - 1 in P and P[h] == (P[h - 1][0], P[h - 1][1] + 1)
        serie = ALARO_ORAR6 if meta.get("format", 0) < 7 and any(map(cumul, P)) else ALARO_ORAR
        have = set(done.get(run, {}).get(serie, [])); todo = [h for h in sorted(P) if h <= MAX_LEAD_H and h not in have and (cumul(h) or P[h][1] - P[h][0] == 1)]
        ii = np.round((slon - g["lon0"]) / g["dlon"]).astype(int); jj = np.round((slat - g["lat0"]) / g["dlat"]).astype(int); ok = (ii >= 0) & (ii < g["w"]) & (jj >= 0) & (jj < g["h"])

        def ploaia(h):
            if h not in C:
                f = ora_alaro(base, run, meta, h)["prectot"]
                C[h] = np.where(ok, np.maximum(field(f, g["h"], g["w"]), 0)[np.clip(jj, 0, g["h"] - 1), np.clip(ii, 0, g["w"] - 1)], np.nan)
            return C[h]
        L = []
        for h in todo:
            if time.time() > deadline or erori >= 3:
                break
            try:
                L.append((h, np.maximum(ploaia(h) - ploaia(h - 1), 0) if cumul(h) else ploaia(h)))
            except Exception as e:
                erori += 1; log.info("%s %s +%dh: se reia la rularea următoare (%s)", serie, run, h, e)
        if L:
            save_pending("modele", serie, "%s_%03d" % (run, L[0][0]), ids, [ep_h(ref) + h for h, _ in L], [h for h, _ in L], {"P": np.array([x for _, x in L])}, [1] * len(L))
            done.setdefault(run, {})[serie] = sorted(have | {h for h, _ in L})
    lim = (now - timedelta(days=4)).strftime("%Y%m%d%H"); save_json(p, {k: v for k, v in done.items() if k >= lim})


def proba_alaro(ids, slon, slat, store, t_start):
    """ploaia orară ALARO, reținută și verificată în dosarul ei: aceleași funcții ca oficialul, alte fișiere. Rulează după ce evaluarea
       oficială și-a scris rezultatele, cu timpul ei, deci nu poate schimba comparațiile, zilele, ponderile sau capturile oficiale"""
    global ED
    if time.time() - t_start > PROBA_LIM_S:
        log.info("proba ALARO: amânată, evaluarea oficială a durat prea mult"); return
    oficial, ED = ED, ED + "_proba"
    try:
        os.makedirs(ED, exist_ok=True); aplica_tranzactia(); evid_porneste()
        days, hours = load_json(os.path.join(ED, "zile.json"), {}), load_json(os.path.join(ED, "ore.json"), {})
        capture_alaro_orar(ids, slon, slat, time.time() + PROBA_S)
        n = verify(store, days, hours); S = {k.split("|")[1]: [0, 0.0] for v in days.values() for k in v}
        for k, a in ((k, a) for v in days.values() for k, a in v.items()):
            S[k.split("|")[1]][0] += a[0]; S[k.split("|")[1]][1] += a[2]
        log.info("proba ALARO, în afara evaluării oficiale: %d comparații noi, %d zile; %s", n, len(days), "; ".join("%s: %d comparații, MSE %.2f" % (m, a[0], a[1] / max(a[0], 1)) for m, a in sorted(S.items())))
    except Exception:
        log.exception("proba ALARO a eșuat; evaluarea oficială nu e afectată")
    finally:
        ED = oficial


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
    if f.get("wis2"):                                  # imaginea afișată folosește WIS2: se evaluează valorile de bază, aceleași ca fără WIS2
        try:
            B = unpack_rgd(os.path.join(HERE, "radar_cache", "wis2_baza_%s.dat" % f["key"]))[0]
            lipsa = sorted(({"rate"} | {k for k in N if re.fullmatch(r"[ft]\d+", k)}) - set(B))
            if lipsa or any(A.shape != C["rate"].shape for A in B.values()):
                raise ValueError("incomplete: %s" % lipsa[:4])
        except Exception as e:                         # lipsă, trunchiat, stricat sau incomplet: nimic din WIS2 nu intră în loc
            log.warning("radar: valorile fără WIS2 ale cadrului %s nu pot fi folosite (%s: %s); prognoza nu se evaluează", f["key"], type(e).__name__, e)
            return
        for k, A in B.items():
            (C if k == "rate" else N)[k] = A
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
    if meta.get("wis2"):                               # la fel la drumuri: prognoza calculată fără WIS2 în aceeași rulare
        dd = os.path.join(HERE, "drumuri_date", "wis2_captura")
        try:
            baza = js_obj(open(os.path.join(dd, "index.js"), encoding="utf-8").read())
            if baza["updated"] != meta["updated"] or [x["t"] for x in baza["leads"]] != [x["t"] for x in leads]:
                raise ValueError("e a altei rulări (%s) sau nu are toate termenele" % baza["updated"])
            for x in baza["leads"]:
                if hashlib.sha256(open(os.path.join(dd, x["f"]), "rb").read()).hexdigest() != x["sha256"]:
                    raise ValueError("%s nu e fișierul din cuprins" % x["f"])
            leads = baza["leads"]
        except Exception as e:
            log.warning("drumuri: prognoza fără WIS2 de la %s nu poate fi folosită (%s: %s); nu se evaluează", meta["updated"], type(e).__name__, e)
            return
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


def stare(d):
    """starea verificării, separat pe (termen, variabilă, stație): True = numărată sau renunțată, nu se mai atinge.
       Fișierele salvate înainte de 24.12.2026 au doar „done” pe termen: un termen încheiat atunci rămâne încheiat (nu se
       știe ce stații au fost numărate, deci reluarea lui ar număra dublu)"""
    K, NS = len(d["vt"]), len(d["ids"])
    g = d.get("gata")
    g = g.copy() if g is not None and g.shape == (K, len(VARS), NS) else np.zeros((K, len(VARS), NS), bool)
    g[np.asarray(d["done"], bool)] = True
    return g


def rulare(nm):
    """rularea din numele fișierului p_<sursa>_<numele>_<rularea>[_<primul termen>].npz. Primul termen nu face parte din
       identitate: aceeași rulare reținută mai târziu poate începe de la alt termen, deci are alt nume de fișier"""
    return re.sub(r"_\d{3}$", "", nm[2:-4])


def citeste(p):
    """un fișier de prognoze; cele scrise înainte de 24.12.2026 nu au momentul reținerii: se ia data fișierului"""
    with np.load(p) as z:
        d = {k: z[k] for k in z.files}
    forma = (len(d["vt"]), len(VARS), len(d["ids"]))
    if "cand" not in d or d["cand"].shape != forma:
        d["cand"] = np.full(forma, os.stat(p).st_mtime_ns, np.int64)
    stare(d)
    return d


def cu_prognoza(d):
    """(termen, variabilă, stație): True unde există o valoare prognozată"""
    return np.isfinite(np.stack([np.asarray(d[v], float) for v in VARS], 1))


def uneste(L):
    """fișierele aceleiași rulări într-unul, fără dubluri: fiecare (ora, termen) și fiecare ID de stație apare o singură dată,
       oricare ar fi ordinea lor. O pereche încheiată undeva rămâne încheiată. Pentru fiecare pereche rămâne valoarea reținută
       prima în timp („cand”), nu cea din primul fișier după nume; cele de mai târziu completează doar ce lipsea"""
    for d in L:
        d["ids"] = np.array([str(x) for x in d["ids"]]); d["gata"] = stare(d)
    if len(L) == 1 and len(set(L[0]["ids"])) == len(L[0]["ids"]) and len(set(zip(L[0]["vt"].tolist(), L[0]["lead"].tolist()))) == len(L[0]["vt"]):
        return dict(L[0])
    ids = list(dict.fromkeys(x for d in L for x in d["ids"].tolist())); col = {i: n for n, i in enumerate(ids)}
    ter = sorted({(int(a), int(b)) for d in L for a, b in zip(d["vt"], d["lead"])}); rand = {t: n for n, t in enumerate(ter)}
    K, NS = len(ter), len(ids)
    o = {"ids": np.array(ids), "vt": np.array([t[0] for t in ter], np.int64), "lead": np.array([t[1] for t in ter], np.int32),
         "pdur": np.ones(K, np.int16), "gata": np.zeros((K, len(VARS), NS), bool), "cand": np.zeros((K, len(VARS), NS), np.int64)}
    loc = [(np.array([rand[(int(a), int(b))] for a, b in zip(d["vt"], d["lead"])], int)[:, None], np.array([col[x] for x in d["ids"].tolist()], int)[None, :]) for d in L]
    for d, (r, c) in zip(L, loc):
        o["pdur"][r[:, 0]] = d.get("pdur", 1)
    for iv, v in enumerate(VARS):
        ix, val, cand = [], [], []
        for d, (r, c) in zip(L, loc):
            np.logical_or.at(o["gata"], (r, iv, c), d["gata"][:, iv])
            x = np.asarray(d[v], np.float32); f = np.isfinite(x)
            ix.append((r * NS + c)[f]); val.append(x[f]); cand.append(d["cand"][:, iv][f])
        ix, val, cand = np.concatenate(ix), np.concatenate(val), np.concatenate(cand)
        q = np.argsort(cand, kind="stable")           # cronologic; la egalitate, ordinea din listă
        u, prima = np.unique(ix[q], return_index=True)   # prima apariție a fiecărei perechi
        o[v] = np.full(K * NS, np.nan, np.float32); o[v][u] = val[q][prima]; o[v] = o[v].reshape(K, NS)
        m = np.zeros(K * NS, np.int64); m[u] = cand[q][prima]; o["cand"][:, iv] = m.reshape(K, NS)
    o["done"] = o["gata"].all(axis=(1, 2))
    if any(d.get("fara") is not None for d in L):     # perechi închise care așteaptă încă arhivarea (vezi verify)
        o["fara"] = np.zeros((K, len(VARS), NS), bool)
        for d, (r, c) in zip(L, loc):
            if d.get("fara") is not None:
                for iv in range(len(VARS)):
                    np.logical_or.at(o["fara"], (r, iv, c), d["fara"][:, iv])
    return o


def evid_scoate(E, rl):
    """(stațiile, termenele, gata) din evidența unei rulări încheiate, sau None"""
    r = E["rulari"].get(rl)
    if r is None:
        return None
    ids, ter = E["statii"][r["s"]], [(int(a), int(b)) for a, b in r["t"]]; n = len(ter) * len(VARS) * len(ids)
    b = np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(r["b"])), np.uint8))
    if len(b) < n or len(b) - n > 7:
        raise ValueError("evidența rulării %s are altă mărime" % rl)
    return ids, ter, b[:n].astype(bool).reshape(len(ter), len(VARS), len(ids))


def evid_pune(G, ids, ter, ev):
    """închide în G (termene × variabile × stații) perechile încheiate din ev, potrivite după termen și ID"""
    ids2, ter2, G2 = ev; c2, r2 = {i: n for n, i in enumerate(ids2)}, {t: n for n, t in enumerate(ter2)}
    c = [(n, c2[i]) for n, i in enumerate(ids) if i in c2]; r = [(n, r2[t]) for n, t in enumerate(ter) if t in r2]
    if c and r:
        a, b = np.array(r).T, np.array(c).T
        G[np.ix_(a[0], range(len(VARS)), b[0])] |= G2[np.ix_(a[1], range(len(VARS)), b[1])]


def evid_noteaza(E, rl, d, G):
    """trece în evidență, înainte ca fișierul să fie șters, exact perechile încheiate: pe termen, variabilă și stație. O pereche
       care nu a avut prognoză nu se închide: dacă prognoza ei vine mai târziu, se numără atunci"""
    ids, ter = d["ids"].tolist(), list(zip(d["vt"].tolist(), d["lead"].tolist())); ev = evid_scoate(E, rl)
    ids2 = sorted(set(ids) | set(ev[0] if ev else [])); ter2 = sorted(set(ter) | set(ev[1] if ev else []))
    G2 = np.zeros((len(ter2), len(VARS), len(ids2)), bool)
    for x in ([ev] if ev else []) + [(ids, ter, G)]:
        evid_pune(G2, ids2, ter2, x)
    k = next((k for k, v in E["statii"].items() if v == ids2), None)
    if k is None:
        k = str(max([int(x) for x in E["statii"]] or [0]) + 1); E["statii"][k] = ids2
    E["rulari"][rl] = {"s": k, "t": ter2, "b": base64.b64encode(zlib.compress(np.packbits(G2).tobytes(), 9)).decode()}


EVID = ("evidenta.json", "evidenta_copie.json")       # același conținut, scris de două ori
EVID_SEMN = "evidenta_activa.json"                    # evidența a fost pornită; amprenta ultimei versiuni salvate


def evid_semn():
    """semnul de activare: None = evidența nu a fost pornită niciodată aici; altfel dict (gol, dacă semnul e stricat)"""
    p = os.path.join(ED, EVID_SEMN)
    if not os.path.exists(p):
        return None
    d = load_json(p, {})
    return d if isinstance(d, dict) else {}


def evid_citeste():
    """Evidența rulărilor încheiate. Se acceptă doar versiunea salvată ultima (amprenta din semnul de activare), din fișierul
       principal sau din copie. Fără semn și fără fișiere = prima pornire: evidență goală. Cu semn, dar fără o versiune bună
       = evidență pierdută: orele care puteau fi deja numărate nu se mai numără (mai bine lipsă decât dublu)."""
    semn, motive = evid_semn(), []
    for nm in EVID:
        p = os.path.join(ED, nm)
        try:
            with open(p, "rb") as fh:
                b = fh.read()
            if semn and semn.get("sha256") and hashlib.sha256(b).hexdigest() != semn["sha256"]:
                raise ValueError("nu e versiunea salvată ultima")
            E = json.loads(b.decode("utf-8"))
            if set(E) != {"rulari", "statii"}:
                raise ValueError("altă structură")
            E["statii"].items()
            for rl in E["rulari"]:
                evid_scoate(E, rl)
        except FileNotFoundError:
            motive.append(nm + " lipsește")
        except Exception as e:
            motive.append("%s: %s" % (nm, e))
        else:
            if motive:
                log.warning("evidența rulărilor încheiate citită din copie (%s)", "; ".join(motive))
            return E
    if semn is not None or any(os.path.exists(os.path.join(ED, nm)) for nm in EVID):
        log.error("evidența rulărilor încheiate s-a pierdut (%s): orele de până acum nu se mai numără", "; ".join(motive))
        noteaza_refacere()
    return {"rulari": {}, "statii": {}}


def evid_scrie(d, E):
    """scrie în dosarul d evidența, copia ei și semnul de activare; întoarce numele fișierelor"""
    for nm in EVID:
        save_json(os.path.join(d, nm), E)
    with open(os.path.join(d, EVID[0]), "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    save_json(os.path.join(d, EVID_SEMN), {"sha256": sha, "rulari": len(E["rulari"]), "salvat": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return list(EVID) + [EVID_SEMN]


def evid_porneste():
    """La începutul lui main, înainte de capturi: deosebește prima pornire de pierderea evidenței și a semnului deodată. Fișierele
       de prognoze scrise de versiunea cu evidență au câmpul „cand”; dacă există unul, evidența fusese pornită."""
    if evid_semn() is not None or any(os.path.exists(os.path.join(ED, nm)) for nm in EVID):
        return
    for nm in sorted(os.listdir(ED)):
        if nm.startswith("p_") and nm.endswith(".npz") and not nm.endswith(".tmp.npz"):
            try:
                with np.load(os.path.join(ED, nm)) as z:
                    activ = "cand" in z.files
            except Exception:
                continue                              # fișier stricat: îl tratează verify
            if activ:
                log.error("evidența și semnul ei lipsesc, dar există prognoze salvate cu ea: orele de până acum nu se mai numără")
                noteaza_refacere()
                break
    else:
        log.info("evidența rulărilor încheiate pornește acum")
    evid_scrie(ED, {"rulari": {}, "statii": {}})


# ---------------- prognozele rămase fără măsurătoare și recuperarea lor, SEPARAT de statisticile oficiale ----------------
# n_<rularea>.npz: perechile la care evaluarea a renunțat (GIVE_UP_H), în aceeași formă ca p_…; gata = recuperată.
# recuperat.json (și copia): {ziua: {sursa: {„sursă|nume|variabilă|grupă”: sume}}}. weights, ranking, summarize și pagina nu îl citesc.
REC = ("recuperat.json", "recuperat_copie.json")


def rec_citeste():
    """sumele recuperate; {} = niciuna încă; None = ambele fișiere stricate (atunci nu se recuperează și nu se scrie nimic peste ele)"""
    exista = False
    for nm in REC:
        p = os.path.join(ED, nm)
        if os.path.exists(p):
            exista = True
            try:
                with open(p, encoding="utf-8") as fh:
                    R = json.load(fh)
                if isinstance(R, dict) and not any(suma_gresita(k, a) for z in R.values() for s in z.values() for k, a in s.items()):
                    return R
            except Exception as e:
                log.warning("%s nu poate fi citit (%s)", nm, e)
    if exista:
        log.error("sumele recuperate sunt stricate în ambele exemplare: recuperarea se oprește, statisticile oficiale continuă")
        return None
    return {}


def ora_oprita(store, h):
    """True dacă la ora h temperatura, vântul sau ploaia au venit de la EUMETNET la mai puțin de jumătate din stații (oprire). Stațiile
       care lipsesc obișnuit (3–5 din 160) nu înseamnă oprire: pentru ele nu se păstrează prognoze și nu se cere nimic"""
    t = datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    R = [r for w, r in store.items() if not w.startswith("_")]      # fără proveniența ploii (obs_harti.PROV)
    return any(sum(obs_value(r, t, v) is not None for r in R) < 0.5 * max(1, len(R)) for v in "TWP")


def rec_pastreaza(rl, d, R):
    """(calea, fișierul) cu perechile din R (termen × variabilă × stație), unite cu ce s-a păstrat deja pentru rulare"""
    k = np.nonzero(R.any(axis=(1, 2)))[0]
    n = {"ids": d["ids"], "vt": d["vt"][k], "lead": d["lead"][k], "pdur": d["pdur"][k], "cand": d["cand"][k], "done": np.zeros(len(k), bool), "gata": np.zeros((len(k),) + R.shape[1:], bool)}
    for iv, v in enumerate(VARS):
        n[v] = np.where(R[k, iv], d[v][k], np.nan).astype(np.float32)
    p = os.path.join(ED, "n_%s.npz" % rl)
    if os.path.exists(p):
        try:
            v = citeste(p)
        except Exception as e:                        # fișier stricat: rămâne alături, pentru verificare, și se începe altul
            log.warning("%s nu poate fi citit (%s)", os.path.basename(p), e); os.replace(p, p + ".stricat"); v = None
        n = uneste([v, n] if v else [n]); n["done"] = np.zeros(len(n["vt"]), bool)
    return p, n


def rec_fisiere(noi, now):
    """{calea: fișierul} cu prognozele păstrate: cele de pe disc și cele de acum; și căile de șters (prea vechi sau stricate)"""
    F, sterge, lim = dict(noi), [], ep_h(now - timedelta(days=REC_ZILE))
    for nm in sorted(os.listdir(ED)):
        p = os.path.join(ED, nm)
        if nm.startswith("n_") and nm.endswith(".npz") and p not in F:
            try:
                d = citeste(p)
            except Exception as e:
                log.warning("%s nu poate fi citit (%s); se lasă pe loc", nm, e); continue
            if len(d["vt"]) and d["vt"].max() >= lim:
                F[p] = d
            else:
                sterge.append(p)
    return F, sterge


def rec_ogimet(F, store, now):
    """Măsurătorile Ogimet pentru perechile păstrate, {ora: {stația: {"T", "W", "P"}}}. Evidența (ogimet.json) este pe stație, oră și variabilă:
         {ora: {stația: {"v": {variabila: valoarea}, "n": {variabila: de câte ori s-a cerut}, "u": ora ultimei cereri, "fel": starea ploii}}}
       O valoare primită nu se mai cere și nu se înlocuiește. Una lipsă se cere de cel mult REC_CERERI ori, tot mai rar. Cel mult o cerere la
       o evaluare, numai pentru ore de oprire și stațiile Ogimet, și numai dacă sursa e activată (ogimet.ACTIV)."""
    import ogimet
    if not ogimet.ACTIV:                              # oprită: nici cereri, nici valori rămase dintr-o perioadă în care a fost pornită
        return {}
    p = os.path.join(ED, "ogimet.json"); C = load_json(p, {}); C = C if isinstance(C, dict) else {}
    lim, ultima, acum = hkey(now - timedelta(days=REC_ZILE)), hkey(now - timedelta(hours=3)), ep_h(now)
    C = {h: x for h, x in C.items() if h >= lim and isinstance(x, dict)}
    if ogimet.ACTIV:
        cer = set()
        for d in F.values():
            o = ~d["gata"] & cu_prognoza(d); ids = [str(i) for i in d["ids"]]; col = [n for n, i in enumerate(ids) if i in ogimet.STATII]
            for var in "TWP":
                for k, n in zip(*np.nonzero(o[:, VARS.index(var)][:, col])):
                    cer.add((hkey(from_ep_h(d["vt"][k])), ids[col[n]], var))

        def de_cerut(h, sid, var):
            x = C.get(h, {}).get(sid, {}); n = x.get("n", {}).get(var, 0)
            return var not in x.get("v", {}) and n < REC_CERERI and (n == 0 or acum - x.get("u", 0) >= REC_PAUZA[n - 1])
        cer = sorted(c for c in cer if lim <= c[0] <= ultima and de_cerut(*c)); opr = {h: ora_oprita(store, h) for h in {c[0] for c in cer}}
        cer = [c for c in cer if opr[c[0]]]
        if cer:
            h2 = hkey(datetime.strptime(cer[0][0], "%Y-%m-%dT%H") + timedelta(hours=47)); cer = [c for c in cer if c[0] <= h2]; ore, fel = {}, {}
            try:
                M = ogimet.descarca(hkey(datetime.strptime(cer[0][0], "%Y-%m-%dT%H") - timedelta(hours=2)), cer[-1][0]); ore, fel = ogimet.ore(M, {c[0] for c in cer})
            except Exception as e:
                log.warning("Ogimet: %s", e)
            nou = 0
            for h, sid, var in cer:
                x = C.setdefault(h, {}).setdefault(sid, {"v": {}, "n": {}}); y = ore.get(h, {}).get(sid, {}); x["n"][var] = x["n"].get(var, 0) + 1; x["u"] = acum
                if y.get(var) is not None:
                    x["v"][var] = y[var]; nou += 1
                if var == "P" and "fel" in y:
                    x["fel"] = y["fel"]
            save_json(p, C); log.info("Ogimet: %d valori cerute (%s … %s), %d primite; ploaia: %s", len(cer), cer[0][0], cer[-1][0], nou, fel)
    return {h: {sid: x.get("v", {}) for sid, x in y.items()} for h, y in C.items()}


def rec_valoare(store, O, B, sid, t, var):
    """(măsurătoarea, sursa): EUMETNET venit târziu, apoi Ogimet (T, vânt, ploaie), apoi buletinul ANM (numai temperatura)"""
    v = obs_value(store.get(sid), t, var); h = hkey(t)
    if v is not None:
        return v, "eumetnet_tarziu"
    if var in "TWP" and O.get(h, {}).get(sid, {}).get(var) is not None:
        return O[h][sid][var], "ogimet"
    if var == "T":
        r = (store.get(sid) or {}).get(h); v = r[2] if r and len(r) > 9 else (B.get(h) or {}).get(sid)
        if v is not None:
            return v, "buletin"
    return None, None


def rec_numara(noi, store, now):
    """Numără, o singură dată, perechile păstrate a căror măsurătoare există acum. Întoarce (fișierele de scris, de șters, alte
       fișiere json); totul se salvează în aceeași tranzacție cu evaluarea, deci perechea nu poate fi numărată fără să fie și închisă."""
    F, sterge = rec_fisiere(noi, now); R = rec_citeste()
    if R is None or not F:
        return list(noi.items()), sterge, {}
    O, B = rec_ogimet(F, store, now), load_json(os.path.join(ED, "buletin_ore.json"), {})
    n, memo, scrie = {}, {}, dict(noi)
    for p, d in F.items():
        src, name = os.path.basename(p).split("_")[1:3]; ids = tuple(str(x) for x in d["ids"]); G, Q = d["gata"], cu_prognoza(d); schimbat = False
        for k in range(len(d["vt"])):
            t = from_ep_h(d["vt"][k]); lab = bucket(src, int(d["lead"][k]))
            for iv, var in enumerate(VARS):
                if lab is None or not (Q[k, iv] & ~G[k, iv]).any():
                    continue
                c = (ids, int(d["vt"][k]), var)
                if c not in memo:
                    x = [rec_valoare(store, O, B, i, t, var) for i in ids]; memo[c] = (np.array([a for a, _ in x], float), np.array([b or "" for _, b in x]))
                o, s = memo[c]; m = Q[k, iv] & ~G[k, iv] & np.isfinite(o)
                for q in sorted(set(s[m])):
                    j = m & (s == q); f = d[var][k][j].astype(float)
                    add(R.setdefault(t.strftime("%Y-%m-%d"), {}).setdefault(q, {}).setdefault("%s|%s|%s|%s" % (src, name, var, lab), blank(var)), var, f - o[j], f, o[j])
                    n[q, var] = n.get((q, var), 0) + int(j.sum())
                G[k, iv] |= m; schimbat |= bool(m.any())
        if schimbat:
            scrie[p] = d
    for p in [p for p, d in scrie.items() if (d["gata"] | ~cu_prognoza(d)).all()]:
        del scrie[p]                                  # tot fișierul e recuperat; evidența oficială îl ține închis mai departe
        if os.path.exists(p):
            sterge.append(p)
    if n:
        log.info("recuperate separat, în afara statisticilor oficiale: %s", ", ".join("%s %s %d" % (a, b, x) for (a, b), x in sorted(n.items())))
    R = {z: x for z, x in R.items() if z >= (now - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")}
    return list(scrie.items()), sterge, {nm: R for nm in REC} if n else {}


def evid_curata(E, now):
    lim = ep_h(now - timedelta(days=EVID_ZILE))
    E["rulari"] = {rl: r for rl, r in E["rulari"].items() if any(t[0] >= lim for t in r["t"])}
    folosite = {r["s"] for r in E["rulari"].values()}
    E["statii"] = {k: v for k, v in E["statii"].items() if k in folosite}


def noteaza_refacere():
    save_json(os.path.join(ED, "refacut.json"), {"lim": ep_h(datetime.now(timezone.utc)) - OBS_DELAY_H})


def lim_refacere():
    """dacă arhiva zilnică a fost refăcută de pe site (memoria rulărilor pierdută), orele care puteau fi deja numărate în ea nu
       se mai numără: rulările din ultimele zile se rețin atunci din nou, iar evidența s-a pierdut și ea"""
    return load_json(os.path.join(ED, "refacut.json"), {}).get("lim", 0)


def comite(scrie, sterge, days, hours, E, auxiliare=()):
    """Salvează starea prognozelor, sumele (zile.json, ore.json) și evidența (evidenta.json) ca un singur pas. Tot ce e nou se scrie întâi deoparte, în
       „_tranzactie”; abia apoi apare, printr-o singură redenumire, tranzactie.json. Oprire înainte de el: nu s-a schimbat
       nimic și comparațiile se refac. Oprire după el: rularea următoare duce mutarea la capăt (aplica_tranzactia).
       auxiliare: variantele fișierelor de recuperare, în ordinea preferinței, fiecare o funcție → (fișiere npz, de șters, json, p_… de scris,
       p_… care nu se mai șterg). O eroare la scrierea lor trece la varianta următoare; salvarea oficială nu depinde de ele."""
    aplica_tranzactia()                               # curăță resturile; o tranzacție încheiată nu poate exista aici
    T = os.path.join(ED, "_tranzactie"); os.makedirs(T)
    for p, d in scrie:
        with open(os.path.join(T, os.path.basename(p)), "wb") as fh:
            np.savez_compressed(fh, **d)
    save_json(os.path.join(T, "zile.json"), days); save_json(os.path.join(T, "ore.json"), hours)
    ev = evid_scrie(T, E); p_scrise = {os.path.basename(p) for p, _ in scrie}; sterse = {os.path.basename(p) for p in sterge}
    for varianta in auxiliare:
        try:
            a, b, alte, inapoi, pastreaza = varianta(); nume = []
            for p, d in list(a) + list(inapoi):
                nume.append(os.path.basename(p))
                with open(os.path.join(T, nume[-1] + ".aux"), "wb") as fh:
                    np.savez_compressed(fh, **d)
            for nm, x in alte.items():
                nume.append(nm); save_json(os.path.join(T, nm + ".aux"), x)
            for nm in nume:
                os.replace(os.path.join(T, nm + ".aux"), os.path.join(T, nm))
        except Exception as e:                        # manifestul nu există încă: nimic nu e publicat
            log.error("fișierele de recuperare nu au putut fi scrise (%s: %s); evaluarea oficială continuă", type(e).__name__, e, exc_info=True); continue
        ev += [nm for nm in nume if nm not in p_scrise]; sterse = (sterse | {os.path.basename(p) for p in b}) - {os.path.basename(p) for p in pastreaza}
        break
    save_json(os.path.join(ED, "tranzactie.json"), {"scrie": [os.path.basename(p) for p, _ in scrie] + ["zile.json", "ore.json"] + ev,
                                                    "sterge": sorted(sterse)})
    aplica_tranzactia()


def aplica_tranzactia():
    """Duce la capăt salvarea întreruptă sau aruncă una neîncheiată. Se poate relua oricând: ce s-a mutat deja se sare.
       Se cheamă înainte de citirea zile.json și a evidenței."""
    T, M = os.path.join(ED, "_tranzactie"), os.path.join(ED, "tranzactie.json")
    if os.path.exists(M):
        with open(M, encoding="utf-8") as fh:
            tr = json.load(fh)
        for nm in tr["scrie"]:
            if os.path.exists(os.path.join(T, nm)):
                os.replace(os.path.join(T, nm), os.path.join(ED, nm))
        for nm in tr["sterge"]:
            if os.path.exists(os.path.join(ED, nm)):
                os.remove(os.path.join(ED, nm))
        os.remove(M)
    if os.path.isdir(T):
        shutil.rmtree(T)


def verify(store, days, hours):
    """Fiecare pereche prognoză–măsurătoare (rulare, termen, variabilă, ID de stație) se numără o singură dată, când sosește
       măsurătoarea ei, chiar dacă rularea e reținută din nou după ce fișierul ei a fost șters (evidenta.json). Până la 24.12.2026
       termenul întreg se închidea la prima măsurătoare de orice fel, deci precipitațiile sau stațiile întârziate se
       pierdeau. Ce nu a sosit în GIVE_UP_H ore se renunță. Fișierele și sumele se salvează împreună (comite)."""
    now = datetime.now(timezone.utc)
    E = evid_citeste()
    lim_c = max(copie_lim(), lim_refacere())
    n_new = 0
    sterge, scrie, memo = [], [], {}

    def masurat(ids, t, var):
        k = (ids, ep_h(t), var)
        if k not in memo:
            memo[k] = np.array([obs_value(store[i], t, var) if store.get(i) else None for i in ids], dtype=float)
        return memo[k]
    # o rulare reintrodusă după ce evidența ei a expirat (EVID_ZILE) ar părea nouă: perechile atât de vechi nu se mai păstrează pentru recuperare
    lim_e = ep_h(now - timedelta(days=EVID_ZILE))
    opriri, pastrate = {}, {}

    def oprita(h):
        if h not in opriri:
            opriri[h] = ora_oprita(store, h)
        return opriri[h]
    grupe = {}
    for nm in sorted(os.listdir(ED)) if os.path.isdir(ED) else []:
        if not (nm.startswith("p_") and nm.endswith(".npz")):
            continue
        if nm.endswith(".tmp.npz"):                   # rest al unei scrieri oprite: copia ar fi numărată a doua oară
            os.remove(os.path.join(ED, nm)); continue
        grupe.setdefault(rulare(nm), []).append(nm)
    for rl, nume in grupe.items():
        L, bune = [], []
        for nm in nume:
            try:
                L.append(citeste(os.path.join(ED, nm))); bune.append(nm)
            except Exception as e:
                log.warning("%s nu poate fi citit (%s); îl șterg", nm, e)
                os.remove(os.path.join(ED, nm))
        if not L:
            continue
        p = os.path.join(ED, bune[0])
        src, name = bune[0].split("_")[1], bune[0].split("_")[2]
        d = uneste(L); G, F = d["gata"], cu_prognoza(d)
        nou = len(L) > 1                              # fișierele unei rulări se unesc în primul; restul se șterg
        sterge += [os.path.join(ED, nm) for nm in bune[1:]]
        ids = tuple(str(x) for x in d["ids"])
        near = near_galati(ids) if src == "radar" else None
        g0 = G.copy(); fara = np.zeros(G.shape, bool)
        if d.get("fara") is not None and d["fara"].shape == G.shape:
            fara |= d["fara"]; nou = True             # închise data trecută, dar arhiva lor nu a putut fi scrisă atunci
        ev = evid_scoate(E, rl)
        if ev:
            evid_pune(G, ids, list(zip(d["vt"].tolist(), d["lead"].tolist())), ev)
        for k in range(len(d["vt"])):
            if (G[k] | ~F[k]).all():                  # unde nu e prognoză nu e nimic de așteptat
                continue
            if d["vt"][k] <= lim_c:                   # numărată deja înainte de 22.12.2026, 17:20 UTC
                G[k] |= F[k]
                continue
            t = from_ep_h(d["vt"][k])
            if now < t + timedelta(hours=OBS_DELAY_H):
                continue
            lab = bucket(src, int(d["lead"][k]))
            for iv, var in enumerate(VARS):
                f = d[var][k].astype(np.float64)
                if lab is None:
                    G[k, iv] |= F[k, iv]
                if (G[k, iv] | ~F[k, iv]).all():
                    continue
                o = masurat(ids, t, var)
                m = ~G[k, iv] & F[k, iv] & np.isfinite(o)
                if not m.any():
                    continue
                G[k, iv] |= m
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
            if now > t + timedelta(hours=GIVE_UP_H):
                if lab is not None and d["vt"][k] >= lim_e and oprita(hkey(t)):
                    fara[k] |= F[k] & ~G[k]           # se renunță la ele în statisticile oficiale; prognoza se păstrează (n_…)
                G[k] |= F[k]
        d.pop("fara", None)
        if fara.any():
            pastrate[rl] = (p, d, fara, G)
        if (G | ~F).all():
            evid_noteaza(E, rl, d, G); sterge.append(p)
        elif (G != g0).any() or nou:
            d["gata"], d["done"] = G, G.all(axis=(1, 2))
            scrie.append((p, d))
    lim_d = (now - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    lim_h = hkey(now - timedelta(hours=49))
    for k in [k for k in days if k < lim_d]:
        del days[k]
    for k in [k for k in hours if k < lim_h]:
        del hours[k]
    evid_curata(E, now)
    def noi():
        return dict(rec_pastreaza(rl, d, R) for rl, (_, d, R, _) in pastrate.items())

    def cu_recuperare():
        a, b, alte = rec_numara(noi(), store, now)
        return a, b, alte, [], []

    def numai_arhiva():                               # fără numărare: perechile rămân de recuperat la rularea următoare
        return list(noi().items()), [], {}, [], []

    def in_asteptare():                               # nici arhiva nu se poate scrie: fișierul p_… rămâne, cu perechile închise și marcate
        L = [(p, dict(d, gata=G, done=G.all(axis=(1, 2)), fara=R)) for p, d, R, G in pastrate.values()]
        return [], [], {}, L, [p for p, _ in L]
    comite(scrie, sterge, days, hours, E, (cu_recuperare, numai_arhiva, in_asteptare))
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
    if days and max(days) > "2026-12-22":
        # memoria rulărilor s-a pierdut după reparare: arhiva refăcută de pe site o conține deja și are și zilele de după
        with open(mark, "w") as fh:
            fh.write("1")
        return days, hours
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        C = json.load(fh)
    days = C["evaluare"]
    save_json(os.path.join(ED, "zile.json"), days); save_json(os.path.join(ED, "ore.json"), {})
    open(mark, "w").write("1")
    log.info("arhiva evaluării refăcută din copia din 22.12.2026: %d zile", len(days))
    return days, {}


def suma_gresita(k, a):
    """motivul pentru care o sumă (cheia „sursă|nume|variabilă|grupă”, acumulatorul din add) nu poate fi reală; None = bună"""
    c = k.split("|") if isinstance(k, str) else []
    if len(c) != 4 or not all(c) or c[2] not in VARS:
        return "cheie necunoscută"
    if not isinstance(a, list) or len(a) != len(blank(c[2])):
        return "%s elemente în loc de %d" % (len(a) if isinstance(a, list) else "fără", len(blank(c[2])))
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in a):
        return "valori care nu sunt numere finite"
    n, s, p, m = a[:4]
    if n < 1 or any(x != int(x) or x < 0 for x in [n] + a[4:]):
        return "numărători care nu sunt întregi pozitivi"
    # |Σe| ≤ Σ|e| și (Σ|e|)² ≤ n·Σe² (Cauchy–Schwarz), cu loc pentru rotunjirea sumelor
    if p < 0 or m < 0 or abs(s) > m * (1 + 1e-6) + 1e-3 or m * m > n * p * (1 + 1e-6) + 1e-3:
        return "sume imposibile"
    for i in range(4, len(a), 4):
        if sum(a[i:i + 4]) != n:
            return "tabelul de contingență nu însumează %d" % n
        if i > 4 and (a[i] > a[i - 4] or a[i + 3] < a[i - 1]):
            return "detecții sau respingeri corecte incompatibile între praguri"
        if i > 4 and (a[i] + a[i + 1] > a[i - 4] + a[i - 3] or a[i] + a[i + 2] > a[i - 4] + a[i - 2]):
            return "mai multe cazuri la pragul mai mare decât la cel mic"
    return None


def arhiva_gresita(D):
    """motivul pentru care o arhivă zilnică nu e folosibilă; None = bună"""
    if not isinstance(D, dict) or not D:
        return "nicio zi"
    maine = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    for z, v in D.items():
        try:
            if datetime.strptime(z, "%Y-%m-%d").strftime("%Y-%m-%d") != z or z > maine:
                raise ValueError
        except (TypeError, ValueError):
            return "dată imposibilă: %.20s" % z
        if not isinstance(v, dict) or not v:
            return "ziua %s e goală" % z
        for k, a in v.items():
            r = suma_gresita(k, a)
            if r:
                return "%s, %.60s: %s" % (z, k, r)
    return None


def arhiva_buna(D):
    return arhiva_gresita(D) is None


def ore_bune(H):
    """sumele pe ore (tabelul „24 h”): se păstrează doar orele întregi și corecte; restul nu se poate reface și se lasă deoparte"""
    out = {}
    now = datetime.now(timezone.utc)
    for h, v in (H.items() if isinstance(H, dict) else []):
        try:
            t = datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
            valid = hkey(t) == h and t <= now
        except (ValueError, TypeError):
            valid = False
        if valid and isinstance(v, dict) and v and not any(suma_gresita(k, a) for k, a in v.items()):
            out[h] = v
        else:
            log.warning("ora %.20s din ore.json e stricată; nu intră în tabelul pe 24 h", h)
    return out


def arhiva_zilnica(zp):
    """Arhiva din memoria rulărilor. Dacă lipsește, e stricată sau e rămasă în urmă cu peste două zile (s-a readus o memorie
       veche), se compară cu cea publicată și se ia aceea, dacă are zile mai noi. Întoarce None dacă nu se poate afla ce e
       publicat: atunci nu se scrie nimic. O arhivă cu adevărat nouă se pornește doar cu EVALUARE_ARHIVA_NOUA=1."""
    local = load_json(zp, None)
    if local is not None and not arhiva_buna(local):
        log.error("arhiva zilnică din memorie e stricată (%s)", arhiva_gresita(local))
        local = None
    if local and max(local) >= (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d"):
        return local
    if os.environ.get("EVALUARE_ARHIVA_NOUA") == "1":
        log.warning("arhivă zilnică nouă, la cerere")
        return local or {}
    try:
        D = json.loads(http(SITE + "harti-observatii/evaluare/zile.json?t=%d" % time.time()).decode("utf-8"))
        if not arhiva_buna(D):
            raise ValueError(arhiva_gresita(D))
    except Exception as e:
        log.error("arhiva zilnică publicată nu poate fi citită (%s)", e)
        return None
    if local and max(local) >= max(D):
        return local
    noteaza_refacere()
    log.info("arhiva zilnică refăcută de pe site (%d zile)", len(D))
    return D


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    t_start = time.time()
    os.makedirs(ED, exist_ok=True); os.makedirs(OUTE, exist_ok=True)
    aplica_tranzactia()
    evid_porneste()
    zp, hp = os.path.join(ED, "zile.json"), os.path.join(ED, "ore.json")
    days = arhiva_zilnica(zp)
    hours = ore_bune(load_json(hp, {}))
    if days is not None:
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
    if days is None:
        # prognozele de acum au fost reținute; nu se verifică și nu se scrie nimic, ca arhiva publicată să rămână neatinsă
        log.error("evaluarea s-a oprit: arhiva zilnică lipsește și nu poate fi refăcută acum; se încearcă din nou la rularea următoare")
        sys.exit(1)
    n = verify(store, days, hours)                    # salvează și zile.json, ore.json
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
    proba_alaro(ids, slon, slat, store, t_start)


if __name__ == "__main__":
    main()
