# -*- coding: utf-8 -*-
"""Starea drumurilor în jurul Galațiului: 500 m pe cercul de 10 km și 1 km pe cercul de 60 km din centrul geometric
   al Municipiului Galați (centroidul poligonului OSM; grila de 500 m din drumuri_500m.py).
   Pornit de radar_galati.py la 15 minute. Pași:
   1. analize orare (ca INCA) pentru temperatură, punct de rouă și vânt: ansamblul de modele + abaterile stațiilor ANM,
      interpolate (uscat / mare separat); nebulozitatea din modele; precipitațiile din radar (cumulul orar corectat cu
      pluviometrele), tipul lor din temperatura umedă și stratul cald din ICON;
   2. modelul de drum (drumuri_model.py) rulează continuu pe aceste analize (starea se păstrează între rulări);
   3. prognoza 0–12 h: 0–6 h din prognoza radar îmbinată cu modelele (intensitate, tip, temperatură — pagina radar),
      6–12 h din ansamblul de modele; corecția stațiilor se estompează în 6 h;
   4. starea carosabilului și recomandarea (monitorizare / sare preventiv / sare / plug + sare) la fiecare termen."""
import os
import re
import math
import sys
import json
import time
import gzip
import hashlib
import struct
import logging
from datetime import datetime, timedelta, timezone
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import radar_galati as rg          # noqa: E402
import wis2                         # noqa: E402
# două hărți, aceeași fizică: DRUM_ZONA=galati (implicit) — Galați: 500 m până la 10 km și 1 km până la 60 km, cu podurile și
# inundațiile locale; DRUM_ZONA=tara — toată România, celule de 2 km (drumurile naționale și județene)
TARA = os.environ.get("DRUM_ZONA", "galati") == "tara"
# Galați: pătratul de ±250 km în jurul orașului (aceeași grilă de 1 km ca pagina radar): toate funcțiile din
# radar_galati folosite aici lucrează pe această fereastră, iar cadrele radar se decupează.
# Țara: fereastra paginii radar (cea implicită din radar_galati), fără decupare
if not TARA:
    rg.set_window(-250, 250, -250, 250)
import drumuri_model as dm         # noqa: E402
import drumuri_troiene as dtr       # noqa: E402
import drumuri_inundatii as dfl     # noqa: E402

log = logging.getLogger("drumuri")
DD = os.path.join(HERE, "drumuri_date")
OUTD = os.path.join(HERE, "drumuri")
DT = os.path.join(DD, "tara")                    # starea și pagina hărții pe toată țara (drumuri_date e în memoria cloud)
STATE = os.path.join(DT if TARA else DD, "stare_drum_v2.npz")
STATE_TR = os.path.join(DT if TARA else DD, "stare_troiene.npz")
OUT_TARA = os.path.join(DT, "pagina")             # se publică drept drumuri_tara/ (radar_galati.py)
RES_TARA = 2                                      # km: celulele hărții pe țară
SPIN_TARA_H = 24                                  # pornirea de la zero pe țară: 24 h de analize (se continuă la rulările următoare)
PLOI = os.path.join(DD, "ploaie_ore.npz")          # ploaia orară analizată, ultimele 13 ore (inundații locale)
PLOI_TARA = os.path.join(DT, "ploaie_ore_tara.npz")      # la fel, pe toată țara
FLUX_TARA = os.path.join(DT, "ploaie_flux_tara.npz")     # ploaia măsurată + prognozată pentru inundatii_tara.py
HIDRO = os.path.join(DD, "hidro_galati.npz")      # relieful și rețeaua de scurgere (o singură dată)
DT_S = 600.0                                   # pasul modelului (s)
SPIN_H = 30                                    # pornirea de la zero: 30 h de analize în urmă
R1_KM = 60.0                                   # zona de 1 km: cercul de 60 km din centrul geometric al municipiului (cerința utilizatorului)
G500 = os.path.join(DD, "drumuri_500m.npz")      # zona de 500 m: cercul de 10 km (grila din drumuri_500m.py, o singură dată)
STATE5 = os.path.join(DD, "stare_drum_500m_v2.npz")
LAPSE_T, LAPSE_TD = 0.0065, 0.002              # °C/m: aceiași gradienți ca analiza orară (residual_field)
LAPSE_MIN_DZ = 150.0                           # m: sub această diferență de altitudine, analiza nu corectează cu gradientul
                                               # (nici stațiile în residual_field, nici celulele de 500 m: aceeași referință)
LEADS = sorted(set(list(range(0, 121, 10)) + list(range(0, 121, 15)) +
                   list(range(135, 361, 15)) + list(range(420, 721, 60))))
GL, GO = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]
NY, NX = GL.shape
BOUNDS_RO = [[43.50, 20.10], [48.40, 29.90]]
BRIDGES_GALATI = [
    {"id": "pod_dunare", "name": "Podul Suspendat peste Dunăre (Galați–Brăila)", "type": "Pod suspendat", "lat": 45.3155, "lon": 28.0035, "elev_m": 38},
    {"id": "pod_siret", "name": "Podul peste Siret (DN2B · Șendreni)", "type": "Pod rutier", "lat": 45.4018, "lon": 27.9265, "elev_m": 12},
    {"id": "pasaj_viaduct", "name": "Pasajul Viaduct (Combinat / Bd. Dunărea)", "type": "Pasaj suprateran", "lat": 45.4322, "lon": 27.9885, "elev_m": 26},
    {"id": "pod_prut", "name": "Podul peste Prut (Vama Giurgiulești)", "type": "Pod rutier", "lat": 45.4682, "lon": 28.1980, "elev_m": 9},
    {"id": "pasaj_badalan", "name": "Pasajul Bădălan / Port Bazinul Nou", "type": "Pasaj rutier", "lat": 45.4485, "lon": 28.0710, "elev_m": 11},
]
BRIDGES_RO = [
    {"id": "cernavoda_a2", "name": "Podul Cernavodă A2", "type": "Pod rutier · A2", "lat": 44.3410, "lon": 28.0340, "elev_m": 20},
    {"id": "fetesti_a2", "name": "Podul Fetești A2", "type": "Pod rutier · A2", "lat": 44.3790, "lon": 27.8320, "elev_m": 20},
    {"id": "giurgiu_ruse_dn5", "name": "Podul Giurgiu–Ruse DN5", "type": "Pod rutier · DN5", "lat": 43.8880, "lon": 26.0550, "elev_m": 20},
    {"id": "calafat_vidin_dn56", "name": "Podul Calafat–Vidin DN56", "type": "Pod rutier · DN56", "lat": 43.9910, "lon": 22.9320, "elev_m": 20},
    {"id": "aciliu_a1", "name": "Viaductul Aciliu A1", "type": "Viaduct · A1", "lat": 45.8530, "lon": 23.7980, "elev_m": 500},
    {"id": "olt_slatina_dex12", "name": "Podul peste Olt Slatina DEx12", "type": "Pod rutier · DEx12", "lat": 44.4300, "lon": 24.3600, "elev_m": 130},
    {"id": "galati_braila", "name": "Podul Suspendat Galați–Brăila", "type": "Pod suspendat", "lat": 45.3155, "lon": 28.0035, "elev_m": 38},
    {"id": "siret_tisita_dn2", "name": "Podul peste Siret Tișița DN2", "type": "Pod rutier · DN2", "lat": 45.8720, "lon": 27.2620, "elev_m": 50},
]


def put(tmp, dst):
    """înlocuiește dst cu tmp; dacă sistemul nu permite înlocuirea (fișier creat de alt utilizator), scrie peste el"""
    try:
        os.replace(tmp, dst)
    except PermissionError:
        with open(tmp, "rb") as a, open(dst, "wb") as b:
            b.write(a.read())
        try:
            os.remove(tmp)
        except OSError:
            pass


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_json_atomic(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(json_safe(payload), fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        fh.flush()
        os.fsync(fh.fileno())
    put(tmp, path)


def render_forecast_frames(tf, FC, national=False):
    import render_leaflet_frames as leaflet_frames
    frames = {int(F["L"]): np.asarray(F["rain"], np.float32) + np.asarray(F["snow"], np.float32) for F in FC}
    out_dir = OUT_TARA if national else OUTD
    frame_dir = os.path.join(out_dir, "frames")
    if national:
        rows = np.flatnonzero((GL[:, 0] >= BOUNDS_RO[0][0]) & (GL[:, 0] <= BOUNDS_RO[1][0]))
        cols = np.flatnonzero((GO[0, :] >= BOUNDS_RO[0][1]) & (GO[0, :] <= BOUNDS_RO[1][1]))
        if not rows.size or not cols.size:
            raise RuntimeError("grila radar nu intersectează bounds-urile României")
        r0, r1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
        lat, lon = GL[r0:r1, c0:c1], GO[r0:r1, c0:c1]
        frames = {lead: field[r0:r1, c0:c1] for lead, field in frames.items()}
        leads = list(range(120, 361, 15))
        leaflet_frames.render_precip_frames(frames, lat, lon, frame_dir, "v2", leads, put)
        leaflet_frames.render_precip_frames(frames, lat, lon, frame_dir, "v3", leads, put)
        return BOUNDS_RO
    else:
        leaflet_frames.render_precip_frames(frames, GL, GO, frame_dir, "v1", range(0, 121, 10), put)
        leaflet_frames.render_precip_frames(frames, GL, GO, frame_dir, "v2", range(0, 361, 15), put)
        leaflet_frames.render_precip_frames(frames, GL, GO, frame_dir, "v3", range(0, 721, 60), put)
    return compute_grid_bounds(GL, GO)


def render_road500_frames(snaps5, leads, grid, road_indices):
    if grid is None or not snaps5:
        return None
    import render_leaflet_frames as leaflet_frames
    h, w = grid["road"].shape
    road_frames = {}
    for snap, lead in zip(snaps5, leads):
        terrain = snap["teren"]
        fields = {}
        for out_name, source_name in (("Ts", "Ts"), ("ice", "I"), ("water", "W"), ("swe", "S"), ("frz", "frost")):
            values = np.zeros(h * w, dtype=bool) if out_name == "frz" else np.full(h * w, np.nan, np.float32)
            values[road_indices] = terrain[source_name]
            fields[out_name] = values.reshape(h, w)
        road_frames[int(lead)] = fields
    info = leaflet_frames.render_all_leaflet_frames(
        {}, road_frames, GL, GO,
        {"lat": grid["lat"], "lon": grid["lon"], "road_mask": (grid["road"] > 0) & grid["inside"]},
        os.path.join(OUTD, "frames"), replace_fn=put)
    return info["g500_bounds"]


def compute_grid_bounds(lat, lon):
    import render_leaflet_frames as leaflet_frames
    return leaflet_frames.compute_grid_bounds(lat, lon)


def an_src(store, when):
    """„wis2” sau „buletin” dacă ora de analiză vine mai ales de acolo (EUMETNET oprit; vezi wis2.py, buletin.py), altfel „eumetnet”"""
    from buletin import from_buletin
    import wis2
    key = when.strftime("%Y-%m-%dT%H")
    ok = [v[key] for v in store.values() if key in v and len(v[key]) > 2 and v[key][2] is not None]
    if wis2.majoritar(ok):
        return "wis2"
    return "buletin" if ok and 2 * sum(map(from_buletin, ok)) > len(ok) else "eumetnet"


def station_points(st, store, when):
    key = when.strftime("%Y-%m-%dT%H")
    result = []
    for s in st:
        row = store.get(s[0], {}).get(key)
        def val(i):
            try:
                v = float(row[i])
                return v if math.isfinite(v) else None
            except (TypeError, ValueError, IndexError):
                return None
        result.append({"id": s[0], "name": s[1], "lon": float(s[2]), "lat": float(s[3]),
                       "T": val(2), "U": val(0), "G": val(1), "dir_deg": val(3)})
    return result


# ---------------- câmpurile modelelor ----------------
_MF = {}


def mfield(k, h, name):
    """câmpul `name` al rulării k la ora h, pe grila modelului (float32); precipitațiile: mm/h pe intervalul orei"""
    key = (k, rg._SMR[k].get("upd"), h, name)
    if key in _MF:
        return _MF[key]
    mi, run, sub = k
    meta = rg._SMR[k]["meta"]; g = meta["grid"]
    suf, h0, ore = "", None, None
    if name in ("prectot", "lssnow"):                  # ALARO: cantitatea orei, nu cumulul de la începutul rulării împărțit la orele scurse
        h, h0, ore = rg.sm_interval(meta, h - 0.01) or (h, None, None); suf = rg.sm_set(mi, meta)
    p = os.path.join(rg.CACHE, "nwpd_%s_%s_h%03d_%s%s.npy" % (rg.SM_MODELS[mi][0], run, h, name, suf))
    a = None
    if os.path.exists(p):
        a = np.load(p).astype(np.float32)
    else:
        def citeste(hh):
            return rg.sm_verifica(mi, meta, hh, json.loads(rg._sm_text(mi, "%s/h%02d.js" % (run, hh), sub, rg.sm_ver(mi, meta)).split("=", 2)[2].rstrip().rstrip(";")))
        try:
            o = citeste(h); o0 = citeste(h0) if h0 is not None else None
        except Exception:
            o = None
        if o is not None:
            def dec(n, o=o):
                f = o[n]
                return ((rg._unpack_med(f["d"], g["h"], g["w"]) + f["k0"]) * f["st"]).astype(np.float32), f
            try:
                if name == "t2m":
                    a, _ = dec("t2m"); a = a - 273.15 if np.nanmean(a) > 150 else a
                elif name == "td2m":
                    t, _ = dec("t2m"); t = t - 273.15 if np.nanmean(t) > 150 else t
                    rh, _ = dec("rh2m"); rh = np.clip(rh, 1, 100)
                    gm = np.log(rh / 100.0) + 17.625 * t / (243.04 + t)
                    a = 243.04 * gm / (17.625 - gm)
                elif name in ("u10", "v10"):
                    a, _ = dec(name)
                elif name == "wind":
                    u, _ = dec("u10"); v, _ = dec("v10"); a = np.hypot(u, v)
                elif name == "gust":
                    if "gust" in o:
                        a, _ = dec("gust")
                    elif "ug" in o:
                        ug, _ = dec("ug"); vg, _ = dec("vg"); a = np.hypot(ug, vg)
                elif name == "cloud":
                    a, _ = dec("tcc"); a = np.clip(a / 100.0, 0, 1)
                elif name == "lcc":
                    a, _ = dec("lcc"); a = np.clip(a / 100.0, 0, 1)
                elif name == "rh":
                    a, _ = dec("rh2m"); a = np.clip(a, 0, 100)
                elif name == "vis":
                    a, _ = dec("vis"); a = np.clip(a, 0, None)
                elif name in ("prectot", "lssnow"):
                    a, f = dec(name)
                    p1 = float(f.get("p1", h - 1)); p2 = float(f.get("p2", h))
                    a = np.maximum(a, 0)
                    if o0 is not None:                 # cumul: diferența față de ora dinainte, ca în alaro_harti.pe_interval
                        c = a if name == "prectot" else np.maximum(dec("prectot")[0], 0); d = np.maximum(c - np.maximum(dec("prectot", o0)[0], 0), 0)
                        if name == "lssnow":           # calculată din temperatura orei: partea ei din cantitate; altfel diferența cumulului de zăpadă
                            a = d * np.clip(a / np.maximum(c, 1e-6), 0, 1) if "lssnow" in meta.get("derived", ()) else np.minimum(np.maximum(a - np.maximum(dec(name, o0)[0], 0), 0), d)
                        else:
                            a = d
                        p1, p2 = 0.0, ore
                    a = a / max(p2 - p1, 1.0)
            except KeyError:
                a = None
        if a is not None:
            np.save(p, a.astype(np.float16))
    _MF[key] = a
    return a


def m_at(k, tv, name):
    R = rg._SMR[k]; meta = R["meta"]
    lt = (tv - R["base"]).total_seconds() / 3600.0
    hs = sorted(meta["hours"])
    if lt < hs[0] - 1e-6 or lt > hs[-1]:
        return None
    h1 = next(h for h in hs if h >= lt - 1e-6); i1 = hs.index(h1)
    if name in ("prectot", "lssnow"):
        a = mfield(k, h1, name)            # rata pe intervalul care conține tv
    else:
        h0 = hs[i1 - 1] if i1 > 0 else h1
        a1 = mfield(k, h1, name)
        if a1 is None:
            return None
        if h0 != h1 and lt < h1:
            a0 = mfield(k, h0, name)
            if a0 is None:
                return None
            f = (lt - h0) / float(h1 - h0); a = a0 * (1 - f) + a1 * f
        else:
            a = a1
    if a is None:
        return None
    return rg.bilinear(a, R["fj"], R["fi"]).astype(np.float32)


def models_for(t):
    ms = []
    for mi in range(len(rg.SM_MODELS)):
        try:
            for lag, k in enumerate(rg.sm_runs(mi, t)):
                ms.append(k)
        except Exception as e:
            log.info("%s: rulări indisponibile (%s)", rg.SM_MODELS[mi][0], e)
    return ms


# ponderile modelelor (Bates & Granger 1969: combinarea prognozelor cu ponderi invers proporționale cu eroarea pătratică
# medie), din comparația cu stațiile ANM din jurul Galațiului; până se strâng destule date, ponderi egale
VARMAP = {"t2m": "T", "wind": "U", "u10": "U", "v10": "U", "gust": "G"}
_W = {}


def ens(ms, tv, name):
    acc = None; n = None
    wv = _W.get(VARMAP.get(name), {})
    for k in ms:
        try:
            a = m_at(k, tv, name)
        except Exception:
            a = None
        if a is None:
            continue
        w = float(wv.get(rg.SM_MODELS[k[0]][0], 1.0))
        ok = np.isfinite(a)
        acc = (0 if acc is None else acc) + np.where(ok, a * w, 0); n = (0 if n is None else n) + ok * w
    if acc is None:
        return None
    return np.where(n > 0, acc / np.where(n > 0, n, 1), np.nan).astype(np.float32)


def ens_stat(ms, tv, name, how):
    """minimul / maximul între modelele care au câmpul (None dacă niciunul nu-l are)"""
    vals = []
    for k in ms:
        try:
            a = m_at(k, tv, name)
        except Exception:
            a = None
        if a is not None:
            vals.append(a)
    if not vals:
        return None
    A = np.stack(vals)
    with np.errstate(all="ignore"):
        return (np.nanmin(A, 0) if how == "min" else np.nanmax(A, 0)).astype(np.float32)


# Ceața și burnița (20.12.2026, la cererea utilizatorului; AND 525-2013 §4.1.1–4.1.2: ceața dă chiciură și condensare
# la temperaturi scăzute, burnița dă polei sub 0 °C). Radarul nu vede burnița din stratus (nori prea joși, picături
# prea mici), de aceea ea se diagnostichează din modele:
#  - ceață = vizibilitate < 1 km (definiția din AND 525) din ECMWF / ALADIN, iar unde lipsește, aer saturat
#    (umezeală ≥ 97 %) cu vânt slab (≤ 3 m/s); conținutul de apă lichidă din vizibilitate după Kunkel (1984):
#    β = 144,7·LWC^0,88 (km⁻¹), V = 3,912/β; picăturile se depun pe carosabil prin sedimentare (Stokes, ~1 cm/s);
#  - burniță = nori joși ≥ 80 %, aer aproape saturat (≥ 95 %), precipitație slabă în cel puțin un model
#    (0,02…0,5 mm/h) și fără zăpadă: se adaugă la ploaie (media modelelor o diluează); sub 0 °C la sol = burniță
#    care îngheață (polei).
FOG_VIS_M = 1000.0
FOG_RH, FOG_U = 97.0, 3.0
FOG_VS = 0.01            # m/s, viteza de sedimentare a picăturilor de ceață (Stokes, diametru ~18 µm)
DZ_LCC, DZ_RH = 0.8, 95.0
DZ_MIN, DZ_MAX = 0.02, 0.5


def fog_lwc(vis_m, rh, u):
    """conținutul de apă lichidă al ceții (g/m3): din vizibilitate (Kunkel 1984), altfel 0,05 g/m3 în aer saturat
       cu vânt slab (ceață slabă, ~400 m vizibilitate)"""
    n = rh.shape if rh is not None else vis_m.shape
    lwc = np.zeros(n, np.float32)
    if vis_m is not None:
        v = np.where(np.isfinite(vis_m), vis_m, np.inf) / 1000.0
        f = v < FOG_VIS_M / 1000.0
        lwc = np.where(f, (3.912 / (144.7 * np.maximum(v, 0.02))) ** (1 / 0.88), lwc)
    if rh is not None and u is not None:
        sat = np.isfinite(rh) & (rh >= FOG_RH) & (u <= FOG_U) & (lwc == 0) & \
              (~np.isfinite(vis_m) if vis_m is not None else True)
        lwc = np.where(sat, 0.05, lwc)
    return np.clip(lwc, 0, 0.5).astype(np.float32)


def fog_now(T, Td, U, lwc=None):
    """ceață acum: aer saturat la analiza cu stații (umezeala ≥ FOG_RH) cu vânt slab (≤ FOG_U) sau ceață în modele"""
    T, Td, U = (np.asarray(x, np.float64) for x in (T, Td, U))
    rh = 100.0 * np.exp(17.625 * Td / (243.04 + Td) - 17.625 * T / (243.04 + T))
    f = np.isfinite(rh) & (rh >= FOG_RH) & (U <= FOG_U)
    return f if lwc is None else f | (np.nan_to_num(lwc) > 0)


def ens_sd(ms, tv, name):
    """abaterea standard ponderată între modele (împrăștierea ansamblului), pentru incertitudinea prognozei"""
    vals = []; ws = []
    wv = _W.get(VARMAP.get(name), {})
    for k in ms:
        try:
            a = m_at(k, tv, name)
        except Exception:
            a = None
        if a is not None:
            vals.append(a); ws.append(float(wv.get(rg.SM_MODELS[k[0]][0], 1.0)))
    if len(vals) < 2:
        return None
    A = np.stack(vals).astype(np.float64); w = np.asarray(ws, np.float64).reshape((-1,) + (1,) * (A.ndim - 1))
    ok = np.isfinite(A); wn = np.where(ok, w, 0.0); n = wn.sum(0)
    m = np.where(ok, A, 0).__mul__(wn).sum(0) / np.where(n > 0, n, 1)
    v = (wn * np.where(ok, (A - m) ** 2, 0)).sum(0) / np.where(n > 0, n, 1)
    return np.where(n > 0, np.sqrt(v), np.nan).astype(np.float32)


VERIF = os.path.join(DD, "verif_modele.json")
VER_RADIUS_KM = 100.0          # stațiile ANM până la 100 km de Galați
VER_DAYS = 7                   # fereastra pentru ponderi
VER_MIN_DAYS, VER_MIN_N = 3, 150


def verify_models(H, update=True):
    """eroarea fiecărui model (toate rulările lui, emise înainte de H) față de stațiile ANM din jurul Galațiului la ora H,
       pentru temperatură, vânt și rafală; din ultimele 7 zile rezultă ponderile (1 / eroarea pătratică medie)"""
    try:
        V = json.load(open(VERIF, encoding="utf-8"))
    except Exception:
        V = {"seen": {}, "rec": {}}
    key = H.strftime("%Y-%m-%dT%H")
    st, store = stations(brut=True)
    zw = rg.relief_grid()[rg.PSL]
    r0, c0 = GL[0, 0], GO[0, 0]; dr, dc = GL[1, 0] - GL[0, 0], GO[0, 1] - GO[0, 0]
    pts = []
    if not update:                 # harta pe țară: doar ponderile din verificarea făcută de harta Galațiului
        st = []
    for s_ in st:
        r = store.get(s_[0], {}).get(key)
        if not r:
            continue
        dkm = math.hypot((s_[3] - 45.435) * 111.0, (s_[2] - 28.03) * 111.0 * math.cos(math.radians(45.435)))
        if dkm > VER_RADIUS_KM:
            continue
        fr, fc = (s_[3] - r0) / dr, (s_[2] - c0) / dc
        if not (0 <= fr <= NY - 1 and 0 <= fc <= NX - 1):
            continue
        zp = float(rg.bilinear(zw, np.array([fr]), np.array([fc]), edge=True)[0])
        pts.append((fr, fc, s_[4] - zp, r))
    if len(pts) >= 3:
        fr = np.array([p[0] for p in pts]); fc = np.array([p[1] for p in pts]); dz = np.array([p[2] for p in pts])
        for k in models_for(H):
            mname = rg.SM_MODELS[k[0]][0]
            try:
                base = rg._SMR[k]["base"]
            except Exception:
                continue
            if base >= H:                                      # doar prognoze emise înainte de oră
                continue
            for name, col, var in (("t2m", 2, "T"), ("wind", 0, "U"), ("gust", 1, "G")):
                sk = "%s|%s|%s|%s" % (mname, k[1], key, var)
                if sk in V["seen"]:
                    continue
                try:
                    M = m_at(k, H, name)
                except Exception:
                    M = None
                if M is None:
                    continue
                mv = rg.bilinear(M, fr, fc, edge=True).astype(float)
                if var == "T":
                    mv = np.where(np.abs(dz) > 150, mv - 0.0065 * dz, mv)
                ob = np.array([float(p[3][col]) if len(p[3]) > col and p[3][col] is not None else np.nan for p in pts])
                ok = np.isfinite(mv) & np.isfinite(ob)
                if ok.sum() < 3:
                    continue
                e = mv[ok] - ob[ok]
                V["seen"][sk] = 1
                V["rec"].setdefault(mname, {}).setdefault(var, []).append([key, int(ok.sum()), float((e ** 2).sum()), float(e.sum())])
    lim = (H - timedelta(days=VER_DAYS + 1)).strftime("%Y-%m-%dT%H")
    V["seen"] = {a: 1 for a in V["seen"] if a.split("|")[2] >= lim}
    for m in V["rec"]:
        for var in V["rec"][m]:
            V["rec"][m][var] = [x for x in V["rec"][m][var] if x[0] >= lim]
    if update:
        tmp = VERIF + ".tmp"
        json.dump(V, open(tmp, "w", encoding="utf-8"))
        put(tmp, VERIF)
    # ponderile: doar când fiecare model are cel puțin 3 zile și 150 de comparații în ultimele 7 zile
    lim7 = (H - timedelta(days=VER_DAYS)).strftime("%Y-%m-%dT%H")
    W, info = {}, {}
    for var in ("T", "U", "G"):
        mse = {}
        for m in (x[0] for x in rg.SM_MODELS):
            rr = [x for x in V["rec"].get(m, {}).get(var, []) if x[0] >= lim7]
            n = sum(x[1] for x in rr); days = len({x[0][:10] for x in rr})
            info.setdefault(var, {})[m] = {"n": n, "zile": days,
                                           "rmse": round(math.sqrt(sum(x[2] for x in rr) / n), 2) if n else None,
                                           "bias": round(sum(x[3] for x in rr) / n, 2) if n else None}
            if n >= VER_MIN_N and days >= VER_MIN_DAYS:
                mse[m] = sum(x[2] for x in rr) / n
        if len(mse) == len(rg.SM_MODELS) and all(v > 0 for v in mse.values()):
            inv = {m: 1.0 / v for m, v in mse.items()}
            tot = sum(inv.values())
            W[var] = {m: len(inv) * v / tot for m, v in inv.items()}       # media ponderilor = 1
            for m in W[var]:
                info[var][m]["pondere"] = round(W[var][m] / len(inv), 3)
    _W.clear()
    for var, wv in W.items():
        for name, v2 in VARMAP.items():
            if v2 == var:
                _W[name] = wv
    log.info("verificarea modelelor la stațiile din jurul Galațiului (%s): %s", key, "; ".join(
        "%s: %s" % (var, ", ".join("%s RMSE %s n=%d/%d zile%s" % (m, d["rmse"], d["n"], d["zile"],
                                                                     (" pondere %.0f%%" % (100 * d["pondere"])) if "pondere" in d else "")
                                   for m, d in info[var].items())) for var in info))
    return info


# ---------------- analiza la o oră (model + stații) ----------------
_ST = {}


def stations(brut=False):
    """brut: numai arhiva EUMETNET și buletin (din ea se învață ponderile modelelor, neschimbate de WIS2)"""
    if "st" not in _ST:
        _ST["st"] = json.loads(open(os.path.join(HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
        _ST["brut"] = json.load(open(os.path.join(HERE, "arhiva_orara.json"), encoding="utf-8"))
    if brut or _ST.get("baza"):
        return _ST["st"], _ST["brut"]
    if "store" not in _ST:
        _ST["store"] = wis2.vedere(_ST["brut"])       # analiza: valorile lipsă din WIS2
    return _ST["st"], _ST["store"]


def ora_statiilor(store):
    """ultima oră cu temperatura la cel puțin 40 de stații"""
    cnt = {}
    for v in store.values():
        for k, r in v.items():
            if len(r) > 2 and r[2] is not None:
                cnt[k] = cnt.get(k, 0) + 1
    return datetime.strptime(sorted(k for k, c in cnt.items() if c >= 40)[-1], "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)


class FaraWis2:
    """analiza și prognoza de aici se calculează numai din arhiva de bază, ca și cum WIS2 ar fi oprit"""
    def __enter__(self):
        self.mod = wis2.MOD; wis2.MOD = "oprit"; _ST["baza"] = True

    def __exit__(self, *a):
        wis2.MOD = self.mod; _ST.pop("baza", None)


def captura_baza(now, FC):
    """prognoza fără WIS2 la termenele paginii, pentru evaluarea oficială: aceleași câmpuri și aceeași rotunjire ca în fișierele publicate. Cuprinsul, cu amprenta
       fiecărui fișier, se scrie ultimul: o captură întreruptă nu poate fi luată drept întreagă"""
    d = wis2.CAPTURA_DRUMURI; os.makedirs(d, exist_ok=True); leads = []
    for F in FC:
        nm = "d_%03d.dat" % F["L"]; b = pack([("ta", F["T"], 10), ("u", F["U"], 10), ("g", F["G"] * 3.6, 10), ("rain", F["rain"], 100), ("snow", F["snow"], 100)], NY, NX)
        with open(os.path.join(d, nm), "wb") as fh:
            fh.write(b)
        leads.append({"t": F["t"].strftime("%Y-%m-%dT%H:%MZ"), "f": nm, "sha256": hashlib.sha256(b).hexdigest()})
    with open(os.path.join(d, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.DRUM=" + json.dumps({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "leads": leads}) + ";\n")
    put(os.path.join(d, "index.js.tmp"), os.path.join(d, "index.js"))


def intai_baza(f, now, *a):
    """cu WIS2 pornit, aceeași rulare face întâi, numai din arhiva de bază, tot ce se păstrează: starea drumurilor, ploaia orară, ponderile modelelor și prognoza
       evaluată. Starea de bază nu are deci pauză cât timp WIS2 e pornit, iar oprirea lui nu lasă nimic de recuperat"""
    try:
        with FaraWis2():
            f(now, True, *a)
    except Exception:
        log.exception("calculul de bază, fără WIS2, a eșuat: prognoza nu se evaluează, iar starea de bază recuperează la rularea următoare")
    _W.clear()


def st_uv(r, comp):
    """componenta vântului la stație (m/s, spre est / spre nord) din viteză (col. 0) și direcția din care bate (col. 3)"""
    if len(r) < 4 or r[0] is None or r[3] is None:
        return None
    a = math.radians(float(r[3]))
    return -float(r[0]) * (math.sin(a) if comp == "u" else math.cos(a))


def residual_field(M, key, col, sc, lapse):
    """col: indexul coloanei din arhiva orară sau o funcție rând → valoare (None dacă lipsește)"""
    """abaterile stațiilor (ora key, coloana col × sc) față de modelul M, interpolate; uscat / mare separat"""
    st, store = stations()
    zw = rg.relief_grid()[rg.PSL]
    r0, c0 = GL[0, 0], GO[0, 0]; dr, dc = GL[1, 0] - GL[0, 0], GO[0, 1] - GO[0, 0]
    la, lo, dv, mar = [], [], [], []
    for s_ in st:
        r = store.get(s_[0], {}).get(key)
        if callable(col):
            ov = col(r) if r else None
            if ov is None:
                continue
        elif not r or len(r) <= col or r[col] is None:
            continue
        else:
            ov = float(r[col]) * sc
        fr, fc = (s_[3] - r0) / dr, (s_[2] - c0) / dc
        if not (-60 <= fr <= NY + 60 and -60 <= fc <= NX + 60):
            continue
        mv = rg.bilinear(M, np.array([fr]), np.array([fc]), edge=True)[0]
        zp = rg.bilinear(zw, np.array([fr]), np.array([fc]), edge=True)[0]
        if not np.isfinite(mv):
            continue
        ms = mv - lapse * (s_[4] - zp) if abs(s_[4] - zp) > LAPSE_MIN_DZ else mv
        la.append(s_[3]); lo.append(s_[2]); dv.append(ov - ms); mar.append(rg.station_marina(s_))
    if len(dv) < 10:
        return None, 0
    la, lo, dv, mar = np.array(la), np.array(lo), np.array(dv), np.array(mar, bool)
    WM = rg.water_mask()
    if WM is not None and mar.any() and (~mar).sum() >= 10:
        Dl = rg._idw_grid(la[~mar], lo[~mar], dv[~mar]); Dm = rg._idw_grid(la[mar], lo[mar], dv[mar])
        Dall = rg._idw_grid(la, lo, dv)
        near_m = rg._idw_grid(la[mar], lo[mar], np.ones(mar.sum())) > 0.5
        D = np.where(WM[rg.PSL], np.where(near_m, Dm, Dall), Dl)
    else:
        D = rg._idw_grid(la, lo, dv)
    return D.astype(np.float32), len(dv)


_FLX = {}


def warm_layer(t):
    """baza stratului cald ridicat (m) din ICON la ora t; NaN unde nu e (vezi radar_galati.model_fl_grid)"""
    hk = t.strftime("%Y%m%d%H")
    if hk not in _FLX:
        try:
            FL = rg.model_fl_grid(t)
        except Exception:
            FL = None
        if FL is None:
            _FLX[hk] = None
        else:
            f = FL[rg.PSL].astype(np.float64); hz = rg.relief_grid()[rg.PSL].astype(np.float64)
            _FLX[hk] = np.where(np.isfinite(f) & (f - hz >= 500), f - 500, np.nan)
    return _FLX[hk]


def phase(T, Td, rate, t, snow_frac=None):
    """împărțirea precipitației (mm/h) în ploaie / zăpadă și ploaie care îngheață: cu strat cald ridicat (ICON):
       T ≤ 0 °C la sol → ploaie care îngheață, altfel ploaie; fără strat cald: după temperatura umedă (zăpadă
       ≤ 1 °C, lapoviță 1–2 °C, ploaie > 2 °C; Matsuo et al. 1981) sau, pentru modele, după fracția de zăpadă"""
    Tw = dm_wetbulb(T, Td)
    mlb = warm_layer(t)
    hz = rg.relief_grid()[rg.PSL]
    has = np.isfinite(mlb) & (hz < mlb - 500) if mlb is not None else np.zeros(T.shape, bool)
    if snow_frac is not None:
        fs = np.clip(snow_frac, 0, 1)
    else:
        fs = np.clip(2.0 - Tw, 0, 1)                    # 1 sub Tw = 1 °C, 0 peste 2 °C
    fs = np.where(has, 0.0, fs)
    frz = has & (T <= 0.0) & (rate > 0.01)
    return rate * (1 - fs), rate * fs, frz


def dm_wetbulb(t, td):
    return rg.wet_bulb(t, np.minimum(td, t))


def analysis_hour(H):
    """forțarea la ora H (UTC, plină): dict de câmpuri pe fereastră"""
    key = H.strftime("%Y-%m-%dT%H")
    ms = models_for(H)
    T = ens(ms, H, "t2m"); Td = ens(ms, H, "td2m"); U = ens(ms, H, "wind"); CL = ens(ms, H, "cloud"); Gm = ens(ms, H, "gust")
    PR = ens(ms, H, "prectot")
    # direcția vântului: componentele u, v ale modelelor corectate cu stațiile (ca INCA)
    UV = []
    for comp in ("u", "v"):
        Mc = ens(ms, H, comp + "10")
        if Mc is not None:
            Dc, _ = residual_field(Mc, key, lambda r, c=comp: st_uv(r, c), 1.0, 0.0)
            if Dc is not None:
                Mc = Mc + Dc
        UV.append(Mc)
    if T is None:
        return None
    n = 0
    for nm, col, sc, lapse in (("T", 2, 1.0, 0.0065), ("Td", 5, 1.0, 0.002), ("U", 0, 1.0, 0.0), ("G", 1, 1.0, 0.0)):
        M = {"T": T, "Td": Td, "U": U, "G": Gm}[nm]
        if M is None:
            continue
        D, nn = residual_field(M, key, col, sc, lapse)
        if D is not None:
            M = M + D; n = max(n, nn)
            if nm == "T":
                T = M
            elif nm == "Td":
                Td = M
            elif nm == "U":
                U = np.maximum(M, 0.0)
            else:
                Gm = np.maximum(M, 0.0)
    if Td is None:
        Td = T - 3.0
    Td = np.minimum(Td, T)
    if U is None:
        U = np.full(T.shape, 3.0, np.float32)
    if CL is None:
        CL = np.full(T.shape, 0.7, np.float32)
    Gm = np.maximum(Gm, U) if Gm is not None else U * 1.6
    # precipitațiile: radarul (ora încheiată la H, corectată cu pluviometrele), altfel modelele
    rate = np.nan_to_num(PR) if PR is not None else np.zeros(T.shape)
    rmiss = ~np.isfinite(PR) if PR is not None else np.ones(T.shape, bool)      # fără radar și fără model: ploaie necunoscută, nu 0
    src = "modele"
    try:
        kk = H.strftime("%Y%m%d%H")
        p = rg.k1_path(kk)
        if os.path.exists(p):
            with np.load(p) as d:
                a = d["mm"].astype(np.float32)
            a, meth = rg.adjust_hour_1km(a, kk)
            a = a.reshape(rg.GLAT.shape)[rg.PSL]
            rate = np.where(np.isfinite(a), a, rate); rmiss = rmiss & ~np.isfinite(a); src = "radar" + (" + pluviometre" if meth else "")
    except Exception as e:
        log.info("ora %s: radarul indisponibil (%s)", key, e)
    sf = None
    rain, snow, frz = phase(T, Td, rate, H, sf)
    return {"t": H, "rmiss": rmiss, "T": T, "Td": Td, "U": U, "G": Gm, "CL": CL, "rain": rain, "snow": snow, "frz": frz, "n": n, "src": src,
            "wu": UV[0], "wv": UV[1]}


# ---------------- prognoza ----------------
def read_pack(p):
    b = gzip.open(p).read()
    n = struct.unpack("<I", b[4:8])[0]; h = json.loads(b[8:8 + n]); off = 8 + n; F = {}
    for nm, sc in h["f"]:
        a = np.frombuffer(b, dtype="<i2", count=h["h"] * h["w"], offset=off).reshape(h["h"], h["w"]).astype(np.float32)
        off += h["h"] * h["w"] * 2
        a = np.where(a <= -32767, np.nan, a / sc)
        if (h["h"], h["w"]) == (rg.PAGE_PH, rg.PAGE_PW) and (h["h"], h["w"]) != (NY, NX):
            # cadrul paginii radar (toată țara) → fereastra drumurilor
            r0, c0 = rg.PR0 - rg.PAGE_PR0, rg.PC0 - rg.PAGE_PC0
            a = a[r0:r0 + NY, c0:c0 + NX]
        F[nm] = a
    return h, F


def lead_field(N, prefix, lead):
    """câmpul prognozei radar la +lead minute, interpolat liniar între termenele vecine existente (cel mult 30 de minute
       între ele); None dincolo de ultimul termen. 22.12.2026: înainte se interpola doar până la +120, iar termenele
       următoare luau pe rând radarul (+150) și modelele (+135, +165): ploaia sărea de la un termen la altul"""
    a = N.get("%s%d" % (prefix, lead))
    if a is not None:
        return a
    have = sorted(int(k[len(prefix):]) for k in N if re.fullmatch(re.escape(prefix) + r"\d+", k))
    lo = [h for h in have if h < lead]; hi = [h for h in have if h > lead]
    if not lo or not hi or hi[0] - lo[-1] > 30:
        return None
    f = (lead - lo[-1]) / float(hi[0] - lo[-1])
    return N["%s%d" % (prefix, lo[-1])] * (1.0 - f) + N["%s%d" % (prefix, hi[0])] * f


def lead_type(N, lead):
    """tipul precipitației la sol: termenul existent cel mai apropiat, la cel mult 10 minute"""
    have = [int(k[1:]) for k in N if re.fullmatch(r"t\d+", k)]
    b = min(have, key=lambda h: abs(h - lead)) if have else None
    return N["t%d" % b] if b is not None and abs(b - lead) <= 10 else None


def surface_phase(ftyp, T, Td, rate, tv):
    """ploaia / zăpada (mm/h) și ploaia care îngheață din tipul la sol al paginii radar, verificat cu temperatura umedă a
       acestei hărți: peste 2 °C zăpada, lapovița și măzărichea se topesc până la sol (Matsuo et al. 1981), iar sub 0 °C
       ploaia rămâne ploaie doar sub un strat cald. Acolo unde tipul nu se potrivește, hotărăște temperatura (phase).
       22.12.2026: măzărichea din nucleele convective era luată drept ninsoare și la +9 °C, iar carosabilul „îngheța”"""
    TYP = {1: (1, 0, 0), 2: (0.5, 0.5, 0), 3: (0, 1, 0), 4: (1, 0, 1), 5: (0, 1, 0)}
    r2, s2, z2 = phase(T, Td, rate, tv)
    if ftyp is None:
        return r2, s2, z2
    ty = np.nan_to_num(ftyp).astype(int); Tw = dm_wetbulb(T, Td)
    fr_r = np.select([ty == k for k in TYP], [TYP[k][0] for k in TYP], 1.0)
    fr_s = np.select([ty == k for k in TYP], [TYP[k][1] for k in TYP], 0.0)
    fz = (ty == 4) & (T <= 0.0) & (rate > 0.01)
    bad = (ty == 0) | ((fr_s > 0) & (Tw > 2.0)) | ((fr_r > 0) & (Tw <= 0.0) & (ty != 4))
    return np.where(bad, r2, rate * fr_r), np.where(bad, s2, rate * fr_s), np.where(bad, z2, fz)


def forecast_series(t0, an):
    """forțările la t0 + L (L = minute din LEADS, > 0), plus „acum” (L = 0) din cadrul radar curent"""
    out = []
    # cel mai nou cadru radar
    st = json.load(open(os.path.join(rg.OUT, "frames.json"), encoding="utf-8"))
    # imediat după oprirea WIS2, fără nicio imagine nouă, pagina radar poate fi goală: atunci numai modelele, de la ora rotunjită la 5 minute
    fr = st["frames"][-1] if st["frames"] else {"key": (t0 - timedelta(minutes=t0.minute % 5)).strftime("%Y%m%d%H%M")}; key = fr["key"]
    tf = datetime.strptime(key, "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
    try:
        _, C = read_pack(os.path.join(rg.OUT, "%s_C.dat" % key))
    except Exception:
        C = {}
    try:
        _, N = read_pack(os.path.join(rg.OUT, "%s_N.dat" % key))
    except Exception:
        N = {}
    if _ST.get("baza") and fr.get("wis2"):            # fără fișierul de bază, eroarea oprește captura
        B = read_pack(wis2.cale_baza(rg.CACHE, key))[1]; lipsa = ({"rate"} | {k for k in N if re.fullmatch(r"[ft]\d+", k)}) - set(B)
        if lipsa:
            raise ValueError("valorile fără WIS2 ale cadrului %s sunt incomplete: %s" % (key, sorted(lipsa)[:4]))
        for k, a in B.items():
            (C if k == "rate" else N)[k] = a
    imgw=None
    try:
        from imgw_shadow import RoadRain
        page=np.s_[rg.PAGE_PR0:rg.PAGE_PR0+rg.PAGE_PH,rg.PAGE_PC0:rg.PAGE_PC0+rg.PAGE_PW]
        imgw=RoadRain(rg.CACHE,tf,GL,GO,(rg.GLAT[page],rg.GLON[page]))
    except Exception as exc:
        log.warning("IMGW indisponibil, păstrez prognoza de bază: %s",exc)
    def radar_lead_field(prefix, lead):
        return lead_field(N, prefix, lead)
    ms = models_for(tf)
    dT = dTd = dU = dG = dWU = dWV = None
    if an is not None:
        T0 = ens(ms, an["t"], "t2m"); Td0 = ens(ms, an["t"], "td2m"); U0 = ens(ms, an["t"], "wind"); G0 = ens(ms, an["t"], "gust")
        dG = an["G"] - G0 if G0 is not None else None
        dT = an["T"] - T0 if T0 is not None else None
        dTd = an["Td"] - Td0 if Td0 is not None else None
        dU = an["U"] - U0 if U0 is not None else None
        dWU = dWV = None
        if an.get("wu") is not None and an.get("wv") is not None:
            u0 = ens(ms, an["t"], "u10"); v0 = ens(ms, an["t"], "v10")
            if u0 is not None and v0 is not None:
                dWU = an["wu"] - u0; dWV = an["wv"] - v0
    for L in LEADS:
        tv = tf + timedelta(minutes=L)
        a = max(0.0, 1.0 - (tv - an["t"]).total_seconds() / 3600.0 / rg.WX_KEEP_H) if an is not None else 0.0
        T = ens(ms, tv, "t2m"); Td = ens(ms, tv, "td2m"); U = ens(ms, tv, "wind"); CL = ens(ms, tv, "cloud")
        PR = ens(ms, tv, "prectot"); SN = ens(ms, tv, "lssnow"); GG = ens(ms, tv, "gust")
        TSD = ens_sd(ms, tv, "t2m")
        RH = ens(ms, tv, "rh"); LCC = ens(ms, tv, "lcc"); VIS = ens_stat(ms, tv, "vis", "min")
        PRX = ens_stat(ms, tv, "prectot", "max")
        if T is None:
            continue
        if GG is not None and dG is not None:
            GG = np.maximum(GG + a * dG, 0.0)
        if dT is not None:
            T = T + a * dT
        if Td is not None and dTd is not None:
            Td = Td + a * dTd
        if U is not None and dU is not None:
            U = np.maximum(U + a * dU, 0.0)
        # 22.12.2026: temperatura, umezeala și vântul au o singură sursă la toate termenele: modelele + abaterea analizei,
        # care se estompează în rg.WX_KEEP_H ore. Înainte, „acum” copia analiza neschimbată (cu EUMETNET oprit: cea de la
        # ora 12 arătată la 23), iar la fiecare 30 de minute se lua prognoza paginii radar, cu alte ponderi: temperatura
        # medie pe țară sărea cu 2,6 °C între „acum” și +10 min și cu 0,7 °C între +20 și +30 min
        Td = np.minimum(Td if Td is not None else T - 3.0, T)
        U = U if U is not None else np.full(T.shape, 3.0, np.float32)
        CL = CL if CL is not None else np.full(T.shape, 0.7, np.float32)
        # precipitații: 0–6 h din prognoza radar îmbinată (intensitate + tip la sol), apoi modelele
        frate = C.get("rate") if L == 0 else radar_lead_field("f", L)
        ftyp = C.get("sfc") if L == 0 else lead_type(N, L)
        rmiss = ~np.isfinite(PR) if PR is not None else np.ones(T.shape, bool)
        if frate is not None and L <= 360:
            rmiss = rmiss & ~np.isfinite(frate)
            rate = np.nan_to_num(frate)
            if PR is not None:
                rate = np.where(np.isfinite(frate), rate, np.nan_to_num(PR))
            rain, snow, frz = surface_phase(ftyp, T, Td, rate, tv)
            psrc = "radar+modele"
        else:
            rate = np.nan_to_num(PR) if PR is not None else np.zeros(T.shape)
            sf = (np.nan_to_num(SN) / np.maximum(rate, 1e-6)) if SN is not None else None
            rain, snow, frz = phase(T, Td, rate, tv, sf)
            psrc = "modele"
        # burnița din stratus (nu se vede pe radar) și ceața
        DZF = np.zeros(T.shape, bool)
        if RH is not None and LCC is not None and PRX is not None:
            DZF = (np.nan_to_num(LCC) >= DZ_LCC) & (np.nan_to_num(RH) >= DZ_RH) & (np.nan_to_num(PRX) >= DZ_MIN) & \
                  (np.nan_to_num(snow) < 0.05)
            dzr = np.where(DZF, np.clip(np.nan_to_num(PRX), DZ_MIN, DZ_MAX), 0.0)
            add = np.maximum(dzr - np.nan_to_num(rain), 0.0)
            rain = np.nan_to_num(rain) + add
            frz = np.asarray(frz, bool) | (DZF & (T <= 0.0))
        FOG = fog_lwc(VIS, RH, U if U is not None else np.full(T.shape, 3.0)) if (VIS is not None or RH is not None) \
            else np.zeros(T.shape, np.float32)
        audit=None
        if imgw is not None and 120<=L<=360:
            try:
                rain,changed=imgw.adjust(tv,rain,snow,frz)
                audit=imgw.audit.copy()
                if changed:
                    psrc+="+IMGW"
                    log.info("IMGW +%d min: %d celule cu ploaie ajustată",L,changed)
            except Exception as exc:
                log.warning("IMGW +%d min indisponibil: %s",L,exc)
        U_ = U if U is not None else np.full(T.shape, 3.0, np.float32)
        GG = np.maximum(GG, U_) if GG is not None else U_ * 1.6
        # direcția vântului: componentele modelelor, corectate cu stațiile la început (corecția se estompează ca la T)
        WU = ens(ms, tv, "u10"); WV = ens(ms, tv, "v10")
        if WU is not None and WV is not None and dWU is not None:
            WU = WU + a * dWU; WV = WV + a * dWV
        out.append({"t": tv, "L": L, "rmiss": rmiss, "T": T, "Td": Td, "U": U, "G": GG, "CL": CL, "rain": rain, "snow": snow, "frz": frz, "src": psrc,"imgw":audit,
                    "wu": WU, "wv": WV, "Tsd": TSD if TSD is not None else np.zeros(T.shape, np.float32),
                    "fog": FOG, "dz": DZF})
    return tf, out


# ---------------- integrarea ----------------
def interp(a, b, f, k):
    if k == "frz":
        return a[k] if f < 0.5 else b[k]
    return a[k] * (1 - f) + b[k] * f


class Pts:
    """punctele modelului de drum: celulele grilei de 1 km (idx) sau puncte oarecare (y, x în grila de 1 km a ferestrei,
       de exemplu centrele celulelor de 500 m): câmpurile de 1 km interpolate biliniar (colțurile lipsă se omit),
       temperatura și punctul de rouă corectate cu diferența de altitudine dz (m) față de relieful analizei; tipul
       precipitației înghețate (frz) din celula-părinte"""

    def __init__(self, idx=None, y=None, x=None, dz=None):
        self.idx = idx
        if idx is None:
            self.y, self.x = np.asarray(y, float), np.asarray(x, float)
            self.i0 = np.floor(self.y).astype(int); self.j0 = np.floor(self.x).astype(int)
            self.wy = self.y - self.i0; self.wx = self.x - self.j0
            self.par = np.rint(self.y).astype(int) * NX + np.rint(self.x).astype(int)
            self.dz = np.zeros(self.y.size) if dz is None else np.asarray(dz, float)
            self.n = self.y.size
        else:
            self.n = idx.size

    def bil(self, a):
        A = np.asarray(a, np.float64).reshape(NY, NX)
        num = np.zeros(self.n); den = np.zeros(self.n)
        for di, dj, w in ((0, 0, (1 - self.wy) * (1 - self.wx)), (0, 1, (1 - self.wy) * self.wx),
                          (1, 0, self.wy * (1 - self.wx)), (1, 1, self.wy * self.wx)):
            v = A[self.i0 + di, self.j0 + dj]
            ok = np.isfinite(v)
            num += np.where(ok, v * w, 0.0); den += np.where(ok, w, 0.0)
        return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)

    def get(self, k, a):
        if self.idx is not None:
            return np.asarray(a).ravel()[self.idx]
        if k == "frz":
            return np.asarray(a).ravel()[self.par]
        v = self.bil(a)
        if k == "T":
            v = v - LAPSE_T * self.dz
        elif k == "Td":
            v = v - LAPSE_TD * self.dz
        return v


# Recomandarea urmează matricea de decizie a serviciilor de iarnă din Marea Britanie (NWSRG / Well-managed Highway
# Infrastructure; ex. matricea „Winter Service call-out” a consiliilor locale): pragul de decizie e temperatura
# carosabilului de 0 °C, nu cea a aerului; carosabil umed peste 0 °C și sub +4 °C = monitorizare; carosabil umed (sau
# brumă / ceață) care ajunge la ≤ 0 °C = sare preventiv, terminată înainte de îngheț; carosabil uscat = de regulă nimic.
# Incertitudinea (Met Office, prognoza probabilistă a temperaturii carosabilului): P(Ts ≤ 0 °C) dintr-o eroare de bază a
# prognozei carosabilului + împrăștierea modelelor; decizia se ia pe tronson (cum se planifică traseele de împrăștiere),
# nu pe celulă: probabilitatea se mediază pe celulele de drum din raza RUTA_KM, iar punctele reci izolate (poduri,
# văi, zone înalte) se păstrează doar dacă sunt clar sub prag la ele (P ≥ P_PUNCT).
SIGMA0 = 1.0        # °C, eroarea de bază a temperaturii carosabilului prognozate (alegere; de calibrat cu stații RWIS)
P_SARE = 0.5        # tronson: sare preventiv de la 50 % probabilitate de carosabil ≤ 0 °C
P_PUNCT = 0.8       # punct izolat: sare preventiv doar dacă e foarte probabil
P_MON = 0.2
T_MON = 4.0         # carosabil umed sub +4 °C: monitorizare
RUTA_KM = 5.0


def route_matrix(lat, lon, radius_km=RUTA_KM):
    """matricea (rară) de mediere pe tronson: fiecare celulă de drum = media celulelor de drum din raza dată"""
    from scipy.spatial import cKDTree
    from scipy.sparse import coo_matrix
    xy = np.column_stack([np.asarray(lon, np.float64) * rg.KX, np.asarray(lat, np.float64) * rg.KY])
    pairs = cKDTree(xy).query_pairs(radius_km, output_type="ndarray")
    n = len(xy)
    r = np.concatenate([pairs[:, 0], pairs[:, 1], np.arange(n)]); c = np.concatenate([pairs[:, 1], pairs[:, 0], np.arange(n)])
    M = coo_matrix((np.ones(r.size), (r, c)), shape=(n, n)).tocsr()
    deg = np.asarray(M.sum(1)).ravel()
    return M.multiply(1.0 / deg[:, None]).tocsr()


def _phi(x):
    from scipy.special import ndtr
    return ndtr(x)


def recommend(snaps, Ls, route=None):
    """recomandarea la fiecare termen, după stările din următoarele 3 ore (inclusiv termenul; tratamentul preventiv
       trebuie terminat înainte de îngheț). route: matricea de mediere pe tronson (None = fără, ex. poduri)"""
    rec = {}
    for i, L in enumerate(Ls):
        win = [snaps[j] for j, L2 in enumerate(Ls) if L <= L2 <= L + 180]
        st = np.stack([w["st"] for w in win]); Ts = np.stack([w["Ts"] for w in win]); S = np.stack([w["S"] for w in win])
        W = np.stack([w["W"] for w in win]); I = np.stack([w["I"] for w in win]); FR = np.stack([w["frost"] for w in win])
        n = st.shape[1]
        FG = np.stack([w.get("fog", np.zeros(n, bool)) for w in win])
        SD = np.stack([w.get("sd", np.zeros(n, np.float32)) for w in win])
        sig = np.sqrt(SIGMA0 ** 2 + np.nan_to_num(SD) ** 2)
        RN = np.stack([w.get("rn", np.zeros(n, bool)) for w in win])
        moist = (W > 0.02) | RN | (I > 0.02) | (FR > 0.005) | FG     # umed, ploaie/burniță, gheață, brumă sau ceață
        p = (_phi((0.0 - Ts) / sig) * moist).max(0)                   # P(carosabil umed ≤ 0 °C) în fereastră
        pd = _phi((0.0 - Ts) / sig).max(0)
        if route is not None and n:
            pr = route @ p
        else:
            pr = p
        r = np.zeros(n, np.uint8)
        r[((Ts <= T_MON) & ((W > 0.02) | RN)).any(0) | (pd >= P_MON)] = 1
        r[(pr >= P_SARE) | (p >= P_PUNCT)] = 2
        # gheață sau brumă: sare / antiderapant, cu aceeași regulă de tronson (o celulă izolată la −0,1 °C între vecini
        # la +0,5 °C e zgomot de interpolare, nu gheață); poleiul vine din precipitație și rămâne pe celulă
        sure = (pr >= P_SARE) | (p >= P_PUNCT)
        ice = np.isin(st, (3, 4)).any(0)
        qi = (route @ ice.astype(np.float64)) if (route is not None and n) else ice.astype(np.float64)
        r[(sure & (qi >= 0.5)) | (ice & (p >= P_PUNCT)) | (st == 5).any(0)] = 3
        # starea arătată pe hartă la acest termen e gheață / brumă: cel puțin sare, oricare ar fi media tronsonului
        # (23.12.2026: „carosabil înghețat” apărea cu „monitorizare”)
        r = np.where(np.isin(st[0], (3, 4)), np.maximum(r, 2), r).astype(np.uint8)
        r[(S >= 2.0).any(0) & (Ts <= 0.5).any(0)] = 4                # ≥ 2 mm apă ≈ 2 cm de zăpadă: plug + sare
        rec[L] = r
    return rec


def pack(fields, h, w):
    return rg.pack(fields, 0, 0, h, w)


def rain_known(F):
    """ploaia (mm/h) cu NaN unde nu există nici radar, nici model (pentru inundații: „date incomplete”, nu 0 mm)"""
    r = np.nan_to_num(np.asarray(F["rain"], np.float64))
    m = F.get("rmiss")
    return r if m is None else np.where(np.asarray(m).reshape(r.shape), np.nan, r)


def gol_radar(H, tf, T, Td, pas=15):
    """ploaia (mm) dintre ultima oră analizată și imaginea radar de acum, din compozitele de 5 minute, pe pași de `pas`
       minute: [(t, mm în pasul încheiat la t)], ultimul la tf. [] dacă imaginile lipsesc mai mult de 15 minute.
       24.12.2026: golul (până la peste o oră) se umplea din intensitatea unei singure imagini; un ecou fals de 105 mm/h
       la ora 12:00 a devenit „peste ploaia de 100 de ani”"""
    im = []
    for nm in sorted(os.listdir(rg.CACHE)):
        mm = re.match(r"comp_(\d{12})\.npy$", nm)
        if mm:
            t = datetime.strptime(mm.group(1), "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
            if H - timedelta(minutes=5) <= t <= tf:
                im.append((t, mm.group(1)))
    if not im or tf <= H:
        return []
    ts_ = [H] + [t for t, _ in im if t > H] + [tf]
    if max((b - a).total_seconds() for a, b in zip(ts_, ts_[1:])) > 900:
        return []
    r1, s1, _ = phase(T, Td, np.ones(T.shape, np.float64), tf)          # partea lichidă, cu temperatura de acum
    out = []; acc = np.zeros(T.shape); pt, pr = H, None
    for t, k in im:
        a = rg.load_comp(k)
        if a is None:
            return []
        a = np.nan_to_num(a.reshape(rg.GLAT.shape)[rg.PSL].astype(np.float64)) * r1
        if t > pt:
            acc = acc + (a if pr is None else 0.5 * (pr + a)) * (t - pt).total_seconds() / 3600.0
            pt = t
            if (t - (out[-1][0] if out else H)).total_seconds() >= pas * 60:
                out.append((t, acc)); acc = np.zeros(T.shape)
        pr = a
    if pt < tf:
        acc = acc + pr * (tf - pt).total_seconds() / 3600.0
    if not out or out[-1][0] < tf:
        out.append((tf, acc))
    return out


PLUV = set()                    # orele din ploaia observată corectate cu pluviometrele (completat de rain_history)


def rain_history(H, new, path=PLOI, deadline=None):
    """ploaia orară (mm în ora încheiată la h) pentru orele H−11 … H: din rularea curentă, din fișierul păstrat
       și, pentru orele lipsă (prima rulare), din analizele orare refăcute (cât permite deadline, dacă e dat)"""
    have = {}; cor = set()
    are_pluv = lambda h: os.path.exists(wis2.cale_ora(rg.RES, h.strftime("%Y%m%d%H")))
    try:
        with np.load(wis2.cale_stare(path, True)) as d:
            if "cor" in d.files:
                cor = {datetime.strptime(str(k), "%Y%m%d%H").replace(tzinfo=timezone.utc) for k in d["cor"]}
            for k in d.files:
                if k == "cor":
                    continue
                have[datetime.strptime(k[2:], "%Y%m%d%H").replace(tzinfo=timezone.utc)] = d[k].astype(np.float32)
    except Exception:
        pass
    for h, a in new.items():
        have[h] = np.asarray(a, np.float32); cor.discard(h)
        if are_pluv(h):
            cor.add(h)
    want = [H - timedelta(hours=k) for k in range(11, -1, -1)]
    # orele calculate doar din radar se refac când le vin pluviometrele (înainte rămâneau necorectate 12 ore)
    for h in want:
        if h in have and h not in cor and are_pluv(h) and not (deadline is not None and time.time() > deadline):
            Fh = analysis_hour(h)
            if Fh is not None:
                have[h] = np.asarray(rain_known(Fh), np.float32); cor.add(h)
    for h in want:
        if h not in have:
            if deadline is not None and time.time() > deadline:
                continue
            Fh = analysis_hour(h)
            if Fh is not None:
                have[h] = np.asarray(rain_known(Fh), np.float32)
                if are_pluv(h):
                    cor.add(h)
    PLUV.clear(); PLUV.update(cor)
    keep = {h: a for h, a in have.items() if H - timedelta(hours=13) < h <= H}
    np.savez_compressed(path + ".tmp.npz", cor=np.array([h.strftime("%Y%m%d%H") for h in sorted(cor) if h in keep], dtype="U10"),
                        **{"h_" + h.strftime("%Y%m%d%H"): np.round(a, 2).astype(np.float16)
                                              for h, a in keep.items()})
    put(path + ".tmp.npz", wis2.cale_stare(path))
    out = [(h, keep[h]) for h in want if h in keep]
    if not out or out[-1][0] != H:
        return []
    # doar orele consecutive până la H (o oră lipsă ar strica acumulările)
    seq = []
    for h, a in reversed(out):
        if seq and seq[-1][0] - h != timedelta(hours=1):
            break
        seq.append((h, a))
    return list(reversed(seq))


def main(now=None, baza=False):
    """baza: numai partea care se păstrează (vezi intai_baza)"""
    t_start = time.time()
    os.makedirs(DD, exist_ok=True); os.makedirs(OUTD, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    if wis2.MOD == "produse":
        intai_baza(main, now)
    elif not baza:
        wis2.sterge_starile(STATE, STATE_TR, STATE5, PLOI)
    # punctele modelului: celulele de 1 km cu drumuri din cercul de 60 km și celulele de 500 m cu drumuri din cercul
    # de 10 km, ambele în jurul centrului geometric al Municipiului Galați (cerința utilizatorului)
    R = np.load(os.path.join(DD, "drumuri_1km.npz"))
    road1 = (R["road"] > 0).copy()
    bridge1 = R["bridge"].astype(bool).copy()
    gm = np.zeros(NY * NX, bool); gm[np.load(os.path.join(DD, "galati_celule.npy"))] = True
    G5 = grid500()
    if G5 is not None:
        latc, lonc = float(G5["geo"][6]), float(G5["geo"][7])
    else:
        latc, lonc = center_galati(gm)
    area = np.hypot((GL - latc) * rg.KY, (GO - lonc) * rg.KX) <= R1_KM
    P5 = None
    if G5 is not None:
        H5, W5 = G5["road"].shape
        in5 = G5["inside"].astype(bool)
        i5 = np.flatnonzero(((G5["road"] > 0) & in5).ravel())
        i5_b = np.flatnonzero((G5["bridge"].astype(bool) & (G5["road"] > 0) & in5).ravel())
        y5, x5 = G5["y1"].ravel()[i5], G5["x1"].ravel()[i5]
        z5 = G5["z"].ravel()[i5].astype(np.float64)
        zref = Pts(y=y5, x=x5).bil(rg.relief_grid()[rg.PSL])       # altitudinea la care e valabilă analiza de 1 km
        P5 = Pts(y=y5, x=x5, dz=np.where(np.isfinite(z5) & np.isfinite(zref) & (np.abs(z5 - zref) > LAPSE_MIN_DZ), z5 - zref, 0.0))
        pos5_b = np.searchsorted(i5, i5_b)
        lat5a, lon5a = G5["lat"].ravel()[i5], G5["lon"].ravel()[i5]
        # celula-părinte de 1 km a fiecărei străzi de 500 m intră și ea în calculul de 1 km (troiene, pornire, hartă)
        road1.ravel()[P5.par] = True
        bridge1.ravel()[P5.par[pos5_b]] = True
        ia5 = np.flatnonzero(in5.ravel())                           # toate celulele cercului (aerul, vântul)
        PA5 = Pts(y=G5["y1"].ravel()[ia5], x=G5["x1"].ravel()[ia5])
        za, zra = G5["z"].ravel()[ia5].astype(np.float64), PA5.bil(rg.relief_grid()[rg.PSL])
        PA5.dz = np.where(np.isfinite(za) & np.isfinite(zra) & (np.abs(za - zra) > LAPSE_MIN_DZ), za - zra, 0.0)
    road1 &= area; bridge1 &= area
    idx = np.flatnonzero(road1.ravel())
    idx_b = np.flatnonzero((bridge1 & road1).ravel())
    lat_a, lon_a = GL.ravel()[idx], GO.ravel()[idx]
    pos_b = np.searchsorted(idx, idx_b)
    if P5 is not None:
        k5 = np.searchsorted(idx, P5.par)                            # poziția părintelui în punctele de 1 km
        assert (idx[k5] == P5.par).all()
    # ultima oră cu analiză (stații)
    st, store = stations()
    cnt = {}
    for v in store.values():
        for k, r in v.items():
            if len(r) > 2 and r[2] is not None:
                cnt[k] = cnt.get(k, 0) + 1
    hours = sorted(k for k, c in cnt.items() if c >= 40)
    Hlast = datetime.strptime(hours[-1], "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    doy = now.timetuple().tm_yday
    roads = {"teren": dm.Road(idx.size, "teren", 5.0, doy), "pod": dm.Road(idx_b.size, "pod", 5.0, doy)}
    ts = None
    try:
        S0 = np.load(wis2.cale_stare(STATE, True))
        if S0["idx"].shape == idx.shape and (S0["idx"] == idx).all() and S0["idx_b"].shape == idx_b.shape:
            ts = datetime.strptime(str(S0["t"]), "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
            if Hlast - ts > timedelta(hours=SPIN_H) or ts > Hlast:
                ts = None
            else:
                for kind in roads:
                    roads[kind].load({k2: S0[kind + "_" + k2] for k2 in ("T", "W", "I", "S", "frost")})
    except Exception:
        ts = None
    if ts is None:
        ts = Hlast - timedelta(hours=SPIN_H)
        Fa = analysis_hour(ts)
        if Fa is None:
            log.warning("nu pot porni: lipsesc modelele la %s", ts)
            return
        t_init = Fa["T"].ravel()[idx]
        roads = {"teren": dm.Road(idx.size, "teren", t_init, doy), "pod": dm.Road(idx_b.size, "pod", t_init[pos_b], doy)}
        log.info("pornire de la zero: %s UTC, %d celule cu drumuri (%d cu poduri)", ts.strftime("%d.%m %H"), idx.size, idx_b.size)
    else:
        Fa = analysis_hour(ts)
    # zăpada spulberată / troienele: stratul de zăpadă din modele și starea pe celulele drumurilor
    snowc = dtr.SnowCover(os.path.join(DD, "zapada_sol.json"), lat_a, lon_a)
    try:
        snowc.load(now)
    except Exception as e:
        log.warning("troiene: stratul de zăpadă nu a putut fi citit (%s)", e)
    drift = dtr.Drift(idx.size)
    try:
        S1 = np.load(wis2.cale_stare(STATE_TR, True))
        if str(S1["t"]) == ts.strftime("%Y-%m-%dT%H") and S1["idx"].shape == idx.shape and (S1["idx"] == idx).all():
            drift.load({k: S1[k] for k in drift.state_dict()})
    except Exception:
        pass
    roads5 = None
    if P5 is not None:
        try:
            S5 = np.load(wis2.cale_stare(STATE5, True))
            if (str(S5["t"]) == ts.strftime("%Y-%m-%dT%H") and S5["i5"].shape == i5.shape and (S5["i5"] == i5).all()
                    and S5["i5b"].shape == i5_b.shape and (S5["i5b"] == i5_b).all()):
                roads5 = {"teren": dm.Road(i5.size, "teren", 5.0, doy), "pod": dm.Road(i5_b.size, "pod", 5.0, doy)}
                for kind in roads5:
                    roads5[kind].load({k2: S5[kind + "_" + k2] for k2 in ("T", "W", "I", "S", "frost")})
        except Exception:
            roads5 = None
        if roads5 is None:
            # pornire din starea celulei-părinte de 1 km la aceeași oră (aceleași analize până aici)
            roads5 = {"teren": dm.Road(i5.size, "teren", 5.0, doy), "pod": dm.Road(i5_b.size, "pod", 5.0, doy)}
            st1 = roads["teren"].state_dict()
            roads5["teren"].load({k2: v[k5] for k2, v in st1.items()})
            parb = P5.par[pos5_b]
            kb = np.clip(np.searchsorted(idx_b, parb), 0, max(idx_b.size - 1, 0))
            hasb = (idx_b.size > 0) & (idx_b[kb] == parb) if idx_b.size else np.zeros(parb.size, bool)
            pod = dm.Road(i5_b.size, "pod", roads5["teren"].Ts[pos5_b], doy)       # pod nou: profil uniform din carosabil
            if hasb.any():
                sp = roads["pod"].state_dict(); d = pod.state_dict()
                for k2 in d:
                    d[k2] = d[k2].copy(); d[k2][hasb] = sp[k2][kb[hasb]]
                pod.load(d)
            roads5["pod"] = pod
            log.info("500 m: pornire din celulele-părinte de 1 km (%d celule cu drumuri, %d cu poduri)", i5.size, i5_b.size)
    WMk = rg.water_mask()
    WMk = WMk[rg.PSL] if WMk is not None else None

    def drift_step(F, dt_h):
        g = {k: np.asarray(F[k]).ravel()[idx] for k in ("T", "U", "snow", "rain")}
        uw = dtr.upwind_water_mask(WMk, idx, NX, F.get("wu"), F.get("wv"))
        drift.step(dt_h, g["T"], g["U"], g["snow"], g["rain"], snowc.at(F["t"]), uw)
    # 1. analizele orare până la ultima oră a stațiilor
    H = ts
    nh = 0
    rain_h = {}
    if Fa is not None:
        rain_h[ts] = rain_known(Fa)
    while H < Hlast:
        Fb = analysis_hour(H + timedelta(hours=1))
        if Fb is None or Fa is None:
            break
        sub = {"teren": roads["teren"], "pod": roads["pod"]}
        integrate_pair(sub, idx, pos_b, Fa, Fb, lat_a, lon_a)
        if roads5 is not None:
            integrate_pair(roads5, P5, pos5_b, Fa, Fb, lat5a, lon5a)
        try:
            drift_step(Fb, 1.0)
        except Exception as e:
            log.warning("troiene: pasul orar a eșuat (%s)", e)
        Fa = Fb; H = H + timedelta(hours=1); nh += 1
        rain_h[H] = rain_known(Fb)
    np.savez_compressed(STATE + ".tmp.npz", t=H.strftime("%Y-%m-%dT%H"), idx=idx, idx_b=idx_b,
                        **{k + "_" + k2: v for k, r in roads.items() for k2, v in r.state_dict().items()})
    put(STATE + ".tmp.npz", wis2.cale_stare(STATE))
    np.savez_compressed(STATE_TR + ".tmp.npz", t=H.strftime("%Y-%m-%dT%H"), idx=idx, **drift.state_dict())
    put(STATE_TR + ".tmp.npz", wis2.cale_stare(STATE_TR))
    if roads5 is not None:
        np.savez_compressed(STATE5 + ".tmp.npz", t=H.strftime("%Y-%m-%dT%H"), i5=i5, i5b=i5_b,
                            **{k + "_" + k2: v for k, r in roads5.items() for k2, v in r.state_dict().items()})
        put(STATE5 + ".tmp.npz", wis2.cale_stare(STATE5))
    log.info("analize orare integrate: %d (până la %s UTC; stații %d; precipitații %s)", nh, H.strftime("%d.%m %H"), Fa["n"], Fa["src"])
    # verificarea modelelor ține de ultima oră a arhivei de bază, nu de ora în plus adusă de WIS2
    Hb = min(H, ora_statiilor(stations(brut=True)[1])) if wis2.MOD == "produse" else H
    # 2. prognoza: de la ultima analiză la acum și 12 h înainte
    try:
        if not os.path.exists(VERIF):                  # prima dată: și ultimele 36 de ore, din 3 în 3 ore
            for hb in range(36, 0, -3):
                verify_models(Hb - timedelta(hours=hb))
        ver = verify_models(Hb)
    except Exception as e:
        log.warning("verificarea modelelor a eșuat (%s); rămân ponderi egale", e)
        ver = None
        _W.clear()
    # ploaia orară din ultimele 12 ore (inundații locale): ce s-a calculat acum + ce s-a păstrat de la rulările trecute
    obs_rain = []
    try:
        obs_rain = rain_history(H, rain_h)
    except Exception as e:
        log.warning("inundații locale: ploaia orară nu a putut fi pregătită (%s)", e)
    tf, FC = forecast_series(now, Fa)
    if baza:
        captura_baza(now, FC)
        return
    try:
        frame_bounds = render_forecast_frames(tf, FC)
    except Exception as exc:
        log.warning("cadrele de precipitații nu s-au generat: %s", exc); frame_bounds = None
    snaps = []; Ls = []; snaps5 = []
    prev = Fa
    for F in FC:
        if F["t"] > prev["t"]:
            integrate_pair(roads, idx, pos_b, prev, F, lat_a, lon_a)
            if roads5 is not None:
                integrate_pair(roads5, P5, pos5_b, prev, F, lat5a, lon5a)
            try:
                drift_step(F, (F["t"] - prev["t"]).total_seconds() / 3600.0)
            except Exception as e:
                log.warning("troiene: pasul de prognoză a eșuat (%s)", e)
            prev = F
        sn = snapshot_pair(roads, F, idx, pos_b)
        sn["tro"] = {"D": drift.D.copy(), "P": drift.P.copy(), "rate": drift.rate.copy(), "zs": snowc.at(F["t"])}
        snaps.append((F, sn)); Ls.append(F["L"])
        if roads5 is not None:
            s5 = snapshot_pair(roads5, F, P5, pos5_b)
            # troienele și stratul de zăpadă: din celula-părinte de 1 km (modelul de troiene rulează pe 1 km)
            s5["tro"] = {"D": sn["tro"]["D"][k5], "P": sn["tro"]["P"][k5], "zs": np.asarray(sn["tro"]["zs"])[k5]}
            snaps5.append(s5)
    try:
        g500_bounds = render_road500_frames(snaps5, Ls, G5 if roads5 is not None else None, i5) if roads5 is not None else None
    except Exception as exc:
        log.warning("cadrele de 500 m nu s-au generat: %s", exc); g500_bounds = None
    # inundații locale și viituri rapide (relief + ploaie observată + prognoză)
    flood = None
    oras = None
    relief_src = None
    try:
        if obs_rain:
            gi = gm.reshape(NY, NX)
            center = (round(float(GL[gi].mean()), 3), round(float(GO[gi].mean()), 3))
            HD = dfl.Hidro(HIDRO, GL, GO, center)
            relief_src = HD.src
            gol = gol_radar(obs_rain[-1][0], FC[0]["t"], np.asarray(FC[0]["T"]), np.asarray(FC[0]["Td"]))
            pts = dfl.cumulative(None, [(h, np.asarray(a, np.float64).ravel()) for h, a in obs_rain + gol],
                                 [(F["t"], np.asarray(F["rain"], np.float64).ravel()) for F in FC])
            flood = [dfl.hazard(HD, pts, F["t"], area.ravel(), gm) for (F, sn) in snaps]
            try:                                       # municipiul: treptele pentru străzi inundate (oras_galati.py)
                import oras_galati as og
                oras = og.calcul([(t, np.asarray(c)[gm]) for t, c in pts], [(L, F["t"]) for (F, sn), L in zip(snaps, Ls)],
                                 og.praguri(GL.ravel()[gm], GO.ravel()[gm]), np.asarray(FC[0]["rain"], np.float64).ravel()[gm])
            except Exception as e:
                log.warning("străzi inundate în municipiu: calculul a eșuat (%s)", e)
    except Exception as e:
        log.warning("inundații locale: calculul a eșuat (%s)", e)
        flood = None
    try:
        rt1 = route_matrix(GL.ravel()[idx], GO.ravel()[idx])
    except Exception as e:
        log.warning("tronsoane 1 km: %s", e); rt1 = None
    rec_t = recommend([s[1]["teren"] for s in snaps], Ls, rt1)
    rec_p = recommend([s[1]["pod"] for s in snaps], Ls)
    if roads5 is not None:
        try:
            rt5 = route_matrix(lat5a, lon5a)
        except Exception as e:
            log.warning("tronsoane 500 m: %s", e); rt5 = None
        rec5_t = recommend([s["teren"] for s in snaps5], Ls, rt5)
        rec5_p = recommend([s["pod"] for s in snaps5], Ls)
    # 3. ieșiri pe fereastră
    files = []; files5 = []
    for k_l, ((F, sn), L) in enumerate(zip(snaps, Ls)):
        def full(v, where=idx, fill=np.nan):
            a = np.full(NY * NX, fill, np.float32); a[where] = v; return a.reshape(NY, NX)
        t_ = sn["teren"]; p_ = sn["pod"]
        fields = [("st", full(t_["st"]), 1), ("rst", full(t_["Ts"]), 10), ("sn", full(t_["S"]), 10),
                  ("w", full(t_["W"]), 100), ("ice", full(t_["I"]), 100), ("fr", full(t_["frost"]), 100),
                  ("rec", full(rec_t[L]), 1),
                  ("stp", full(p_["st"], idx_b), 1), ("rsp", full(p_["Ts"], idx_b), 10), ("snp", full(p_["S"], idx_b), 10),
                  ("wp", full(p_["W"], idx_b), 100), ("icep", full(p_["I"], idx_b), 100), ("frp", full(p_["frost"], idx_b), 100),
                  ("recp", full(rec_p[L], idx_b), 1),
                  ("tro", full(np.round(sn["tro"]["D"] * 100.0)), 1), ("pbs", full(np.round(sn["tro"]["P"] * 100.0)), 1),
                  ("zs", full(np.round(sn["tro"]["zs"] * 100.0)), 1),
                  ("ta", F["T"], 10), ("td", F["Td"], 10), ("u", F["U"], 10), ("g", F["G"] * 3.6, 10), ("cl", F["CL"], 100),
                  ("rain", F["rain"], 100), ("snow", F["snow"], 100), ("frz", F["frz"].astype(np.float32), 1),
                  # zona calculată la 1 km (cercul de 60 km): harta pe țară o arată aici la 1 km, în locul celulelor de 2 km
                  ("zon", area.astype(np.float32), 1)]
        if flood is not None:
            fz = flood[k_l]
            fields += [("ff", fz["ff"].reshape(NY, NX), 1), ("ffp", fz["ffp"].reshape(NY, NX), 10),
                       ("ffd", fz["ffd"].reshape(NY, NX), 1), ("ffa", np.round(fz["ffa"]).reshape(NY, NX), 1),
                       ("ffr", fz["ffr"].reshape(NY, NX), 1), ("pl", fz["pl"].reshape(NY, NX), 1),
                       ("plp", fz["plp"].reshape(NY, NX), 10), ("pl3", fz["pl3"].reshape(NY, NX), 10)]
        if F.get("wu") is not None and F.get("wv") is not None:
            # direcția din care bate vântul (grade, 0 = nord, 90 = est), pentru animația vântului pe pagină
            wd = (np.degrees(np.arctan2(-F["wu"], -F["wv"])) + 360.0) % 360.0
            fields.append(("wd", np.where(np.hypot(F["wu"], F["wv"]) > 0.05, wd, np.nan).astype(np.float32), 10))
        nm = "d_%03d.dat" % L
        open(os.path.join(OUTD, nm + ".tmp"), "wb").write(pack(fields, NY, NX))
        put(os.path.join(OUTD, nm + ".tmp"), os.path.join(OUTD, nm))
        files.append({"L": L, "t": F["t"].strftime("%Y-%m-%dT%H:%MZ"), "f": nm, "src": F["src"],"imgw":F.get("imgw")})
        if roads5 is not None:
            s5 = snaps5[k_l]

            def full5(v, where=i5):
                a = np.full(H5 * W5, np.nan, np.float32); a[where] = v; return a.reshape(H5, W5)
            t5, p5 = s5["teren"], s5["pod"]
            f5 = [("st", full5(t5["st"]), 1), ("rst", full5(t5["Ts"]), 10), ("sn", full5(t5["S"]), 10),
                  ("w", full5(t5["W"]), 100), ("ice", full5(t5["I"]), 100), ("fr", full5(t5["frost"]), 100),
                  ("rec", full5(rec5_t[L]), 1),
                  ("stp", full5(p5["st"], i5_b), 1), ("rsp", full5(p5["Ts"], i5_b), 10), ("snp", full5(p5["S"], i5_b), 10),
                  ("wp", full5(p5["W"], i5_b), 100), ("icep", full5(p5["I"], i5_b), 100), ("frp", full5(p5["frost"], i5_b), 100),
                  ("recp", full5(rec5_p[L], i5_b), 1),
                  ("tro", full5(np.round(s5["tro"]["D"] * 100.0)), 1), ("pbs", full5(np.round(s5["tro"]["P"] * 100.0)), 1),
                  ("zs", full5(np.round(s5["tro"]["zs"] * 100.0)), 1),
                  ("ta", full5(PA5.get("T", F["T"]), ia5), 10), ("td", full5(PA5.get("Td", F["Td"]), ia5), 10),
                  ("u", full5(PA5.get("U", F["U"]), ia5), 10), ("g", full5(PA5.get("G", F["G"]) * 3.6, ia5), 10),
                  ("cl", full5(PA5.get("CL", F["CL"]), ia5), 100), ("rain", full5(PA5.get("rain", F["rain"]), ia5), 100),
                  ("snow", full5(PA5.get("snow", F["snow"]), ia5), 100),
                  ("frz", full5(PA5.get("frz", F["frz"]).astype(np.float32), ia5), 1),
                  ("in", in5.astype(np.float32), 1), ("mun", G5["mun"].astype(np.float32), 1)]
            nm5 = "h_%03d.dat" % L
            open(os.path.join(OUTD, nm5 + ".tmp"), "wb").write(pack(f5, H5, W5))
            put(os.path.join(OUTD, nm5 + ".tmp"), os.path.join(OUTD, nm5))
            files5.append({"L": L, "t": F["t"].strftime("%Y-%m-%dT%H:%MZ"), "f": nm5})
    # rezumat pentru Galați (celulele din municipiu) și alerte: celulele de 500 m ale municipiului din cercul de 10 km și,
    # pentru partea municipiului din afara cercului, celulele de 1 km
    G1 = np.load(os.path.join(DD, "galati_celule.npy"))
    if roads5 is not None:
        mun5 = G5["mun"].astype(bool).ravel()
        cov = np.zeros(NY * NX, bool); cov[PA5.par] = True             # celulele de 1 km acoperite de cercul de 500 m
        out1 = np.isin(idx, G1) & ~cov[idx]; out1b = np.isin(idx_b, G1) & ~cov[idx_b]
        gpts = Pts(y=PA5.y[mun5[ia5]], x=PA5.x[mun5[ia5]])
        g1o = G1[~cov[G1]]
        groups = [(snaps5, rec5_t, rec5_p, mun5[i5], mun5[i5_b])]
        groups.append(([sn for (F, sn) in snaps], rec_t, rec_p, out1, out1b))
        gust = lambda F: np.r_[gpts.get("G", F["G"]), np.asarray(F["G"]).ravel()[g1o]]
        gal = summary_galati(snaps, Ls, groups, gust)
        gal["rezolutie"] = {"m500": int(mun5[i5].sum()), "m500_pod": int(mun5[i5_b].sum()),
                            "km1": int(out1.sum()), "km1_pod": int(out1b.sum())}
    else:
        groups = [([sn for (F, sn) in snaps], rec_t, rec_p, np.isin(idx, G1), np.isin(idx_b, G1))]
        gal = summary_galati(snaps, Ls, groups, lambda F: np.asarray(F["G"]).ravel()[G1])
    gal["poduri"] = bridges_galati(snaps, Ls, rec_p, idx_b,
                                   (snaps5, rec5_p, i5_b, G5["geo"]) if roads5 is not None else None)
    if oras is not None:
        gal["oras"] = oras
    if flood is not None:
        gm2 = gm
        gal["inundatii"] = [{"L": L, "t": F["t"].strftime("%Y-%m-%dT%H:%MZ"),
                             "ff_max": int(np.nanmax(np.r_[fz["ff"][np.isfinite(fz["ff"])], 0])),
                             "ffr_max": int(np.nanmax(np.r_[fz["ffr"][np.isfinite(fz["ffr"])], 0])),
                             "pl_max": int(np.nanmax(np.r_[fz["pl"][gm2 & np.isfinite(fz["pl"])], 0])),
                             "plp_max": round(float(np.nanmax(np.r_[fz["plp"][gm2 & np.isfinite(fz["plp"])], 0])), 1)}
                            for (F, sn), L, fz in zip(snaps, Ls, flood)]
        # pentru mesajul de pe telefon: valea cu raportul cel mai mare și câte ore din ploaia ei sunt verificate cu pluviometre
        kf = max(range(len(flood)), key=lambda k: gal["inundatii"][k]["ffr_max"]); fz = flood[kf]
        if np.isfinite(fz["ffr"]).any():
            c = int(np.nanargmax(fz["ffr"])); d_ = int(fz["ffd"][c]); t_ = snaps[kf][0]["t"]
            ob = [h for h, _ in obs_rain if h > t_ - timedelta(hours=d_)]
            gal["inund_max"] = {"lat": round(float(GL.ravel()[c]), 3), "lon": round(float(GO.ravel()[c]), 3), "mm": round(float(fz["ffp"][c]), 1),
                                "h": d_, "t": t_.strftime("%Y-%m-%dT%H:%MZ"), "ore_obs": len(ob), "ore_pluv": sum(h in PLUV for h in ob)}
    meta = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "frame": tf.strftime("%Y-%m-%dT%H:%MZ"), "an": H.strftime("%Y-%m-%dT%H:00Z"), "an_src": an_src(store, H), **({"wis2": True} if wis2.MOD == "produse" else {}),
            "leads": files, "stari": dm.STARI, "stari_col": dm.STARI_COL, "recom": dm.RECOM, "recom_col": dm.RECOM_COL,
            "bounds": rg.BOUNDS, "center": rg.CENTER, "kx": rg.KX, "ky": rg.KY, "half": rg.HALF, "galati": gal,
            # centrul geometric al municipiului (centroidul poligonului OSM) și cele două zone (cercuri)
            "centru": [round(latc, 5), round(lonc, 5)], "r1_km": R1_KM,
            "r500": ({"leads": files5, "north": float(G5["geo"][0]), "west": float(G5["geo"][1]),
                      "dlat": float(G5["geo"][2]), "dlon": float(G5["geo"][3]), "h": int(H5), "w": int(W5),
                      "r_km": float(G5["geo"][8]), "celule": int(i5.size), "poduri": int(i5_b.size)}
                     if roads5 is not None else None),
            "verif_modele": ver,
            "inundatii": {"ok": flood is not None, "ore_obs": len(obs_rain), "relief": relief_src,
                          # pragurile IDF (mm) pe zonele din municipiul Galați: {zona: {T: [mm pe DURS]}}
                          "idf_zone_galati": {dfl.idf_ro.ROMAN[z]: {str(T): [round(float(dfl.idf_depth(T, d, z)), 1)
                                                                       for d in dfl.DURS] for T in dfl.TS}
                                              for z in sorted(set(int(v) for v in
                                                                  dfl.idf_ro.zone_at(GL.ravel()[gm], GO.ravel()[gm])))},
                          "durate": dfl.DURS},
            "troiene": {"zapada_sursa": snowc.src or [], "zapada_ok": snowc.data is not None, "fetch_m": dtr.FETCH_M,
                        "zona_max_cm": [int(round(float(sn["tro"]["D"].max() * 100))) if sn["tro"]["D"].size else 0
                                        for (F, sn) in snaps]}}
    with open(os.path.join(OUTD, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.DRUM=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    put(os.path.join(OUTD, "index.js.tmp"), os.path.join(OUTD, "index.js"))
    try:                                   # semnalul din sondajul de la București (19.12.2026), doar informare
        import sondaj
        sd = sondaj.write(OUTD, put)
        log.info("sondaj %s: %s", sd.get("t", "-"), {0: "fără strat cald", 1: "strat cald (și în ICON)", 2: "strat cald LIPSĂ în ICON"}.get(sd.get("semnal"), sd.get("motiv")))
    except Exception as e:
        log.warning("sondajul nu a putut fi citit (%s)", e)
    try:
        frame_leads = [int(F["L"]) for F in FC]
        model_names = sorted({rg.SM_MODELS[k[0]][0] for k in models_for(tf)})
        model_missing = sorted({"ALADIN", "ALARO", "ICON", "ECMWF"} - set(model_names))
        variants = {
            "V1_radar_2h": {"horizon_min": 120, "step_min": 10, "leads": [l for l in frame_leads if 0 <= l <= 120 and l % 10 == 0], "bounds": frame_bounds},
            "V2_hybrid_6h": {"horizon_min": 360, "step_min": 15, "leads": [l for l in frame_leads if 0 <= l <= 360 and l % 15 == 0], "bounds": frame_bounds},
            "V3_synoptic_12h": {"horizon_min": 720, "step_min": 60, "leads": [l for l in frame_leads if l % 60 == 0], "bounds": frame_bounds},
        }
        recent5 = [s for s, lead in zip(snaps5, Ls) if lead <= 720]
        status = {"status": "ok", "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "analysis_hour_utc": tf.strftime("%Y-%m-%dT%H:%MZ"), "radar_scan_utc": tf.strftime("%Y-%m-%dT%H:%MZ"),
                  "bounds": frame_bounds, "variants": variants, "models_active": model_names, "models_missing": model_missing,
                  "qpe_source": FC[0]["src"] if FC else "indisponibil", "stations_used": int(Fa["n"]),
                  "grid_500m": {"enabled": roads5 is not None, "radius_km": 10,
                                "bounds": g500_bounds,
                                "leads_min": [lead for lead in Ls if lead <= 720],
                                "min_Ts_12h_C": round(float(min(np.nanmin(s["teren"]["Ts"]) for s in recent5)), 1) if recent5 else None,
                                "max_ice_12h_mm": round(float(max(np.nanmax(s["teren"]["I"]) for s in recent5)), 2) if recent5 else None}}
        local_bridges = []
        for bridge in BRIDGES_GALATI:
            bridge_idx = idx_b if idx_b.size else idx
            bridge_lats, bridge_lons = GL.ravel()[bridge_idx], GO.ravel()[bridge_idx]
            dx = (bridge_lons - bridge["lon"]) * 111.0 * math.cos(math.radians(bridge["lat"]))
            dy = (bridge_lats - bridge["lat"]) * 111.0
            nearest = int(np.argmin(dx * dx + dy * dy))
            timeline = {}
            for F, snap in snaps:
                road = snap["pod"] if idx_b.size else snap["teren"]
                lead = str(int(F["L"]))
                timeline[lead] = {"Ts": float(road["Ts"][nearest]), "ice": float(road["I"][nearest]),
                                  "water": float(road["W"][nearest]), "frz": bool(road["frost"][nearest])}
            local_bridges.append(dict(bridge, timeline=timeline))
        write_json_atomic(os.path.join(OUTD, "status.json"), status)
        write_json_atomic(os.path.join(OUTD, "points_status.json"),
                          {"updated_utc": status["updated_utc"], "analysis_hour_utc": status["analysis_hour_utc"],
                           "stations": station_points(st, store, Hlast), "bridges": local_bridges})
    except Exception as exc:
        log.warning("status.json/points_status.json (Galați) nu s-au scris: %s", exc)
    log.info("hărți drumuri: %d termene (acum … +12 h), %d celule de 1 km (cercul de %.0f km), %d celule de 500 m, %.0f s; Galați: %s",
             len(files), idx.size, R1_KM, i5.size if roads5 is not None else 0, time.time() - t_start, gal.get("text", ""))
    try:
        alert(gal, now)
    except Exception as e:
        log.warning("alerta nu a putut fi trimisă (%s)", e)
    try:
        alert_flood(gal, now)
    except Exception as e:
        log.warning("alerta de inundații nu a putut fi trimisă (%s)", e)


# ---------------- harta pe toată țara (DRUM_ZONA=tara) ----------------
def cells_tara():
    """celulele de 2 km cu drumuri (OSM: autostrăzi, drumuri expres, principale, secundare, terțiare — aproximativ DN și
       DJ): pentru fiecare, celula de 1 km cu drumul cel mai important din ea (pe care rulează modelul de drum)"""
    R = np.load(os.path.join(DT, "drumuri_tara_1km_v2.npz"))
    road = R["road"]
    if road.shape != (NY, NX) or int(R["pr0"]) != rg.PR0 or int(R["pc0"]) != rg.PC0:
        raise RuntimeError("rețeaua de drumuri e pe altă fereastră (%s); trebuie refăcută" % (road.shape,))
    k = RES_TARA
    H2, W2 = -(-NY // k), -(-NX // k)
    pad = np.zeros((H2 * k, W2 * k), np.uint8); pad[:NY, :NX] = road
    blk = pad.reshape(H2, k, W2, k).transpose(0, 2, 1, 3).reshape(H2, W2, k * k)
    score = np.where(blk > 0, blk, 99)
    best = score.argmin(2)                              # prima celulă cu clasa cea mai bună (1 = autostradă)
    has = score.min(2) < 99
    bi, bj = np.nonzero(has)
    di, dj = best[bi, bj] // k, best[bi, bj] % k
    idx = (bi * k + di) * NX + (bj * k + dj)
    cls = score.min(2)[bi, bj].astype(np.uint8)
    return {"idx": idx, "bi": bi, "bj": bj, "cls": cls, "H2": H2, "W2": W2}


def ro_blocks(H2, W2):
    """blocurile de 2 km ale hărții pe țară al căror centru e în România (conturul = reuniunea județelor, INS, în
       romania_contur.py): câmpurile atmosferice se arată doar în țară (analiza folosește stațiile ANM)"""
    k = RES_TARA
    def bmean(a):
        p = np.full((H2 * k, W2 * k), np.nan); p[:NY, :NX] = a
        return np.nanmean(p.reshape(H2, k, W2, k), axis=(1, 3))
    with np.errstate(invalid="ignore"):
        la, lo = bmean(GL), bmean(GO)
    inside = np.zeros((H2, W2), bool)
    try:
        from romania_contur import INELE as rings       # reuniunea județelor (INS), simplificată
    except Exception as e:
        log.warning("țara: conturul României lipsește (%s): câmpurile atmosferice se arată doar peste drumuri", e)
        return None
    for r in rings:                                   # par / impar (ray casting), pe fiecare contur
        x = np.array([q[0] for q in r]); y = np.array([q[1] for q in r]); c = np.zeros((H2, W2), bool)
        for i in range(len(r) - 1):
            x0, y0, x1, y1 = x[i], y[i], x[i + 1], y[i + 1]
            if y0 == y1:
                continue
            cr = ((y0 > la) != (y1 > la)) & (lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0)
            c ^= cr
        inside |= c
    return inside


def area_field(a, H2, W2, bi, bj, idx, ok, rom, how="mean", scale=1.0):
    """câmpul pe toată țara la 2 km: media celor 4 celule de 1 km ale blocului (sau maximul, pentru semnalări);
       în blocurile cu drum, valoarea din celula drumului (aceeași cu care rulează modelul carosabilului)"""
    import warnings
    k = RES_TARA
    a = np.asarray(a, np.float64).reshape(NY, NX) * scale
    p = np.full((H2 * k, W2 * k), np.nan); p[:NY, :NX] = a
    b = p.reshape(H2, k, W2, k)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        m = np.nanmax(b, axis=(1, 3)) if how == "max" else np.nanmean(b, axis=(1, 3))
    if rom is not None:
        m[~rom] = np.nan
    else:                                             # fără contur: doar celulele cu drum, ca înainte
        m[:] = np.nan
    m[bi, bj] = np.where(ok, a.ravel()[idx], np.nan)  # blocurile cu drum (inclusiv cele de la graniță)
    return m.astype(np.float32)


def main_tara(now=None, baza=False):
    """baza: numai partea care se păstrează (vezi intai_baza), în cel mult 2/5 din timp"""
    t_start = time.time()
    budget = float(os.environ.get("DRUM_BUGET_S", "480")) * (0.4 if baza else 1.0)
    os.makedirs(DT, exist_ok=True); os.makedirs(OUT_TARA, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    if wis2.MOD == "produse":
        intai_baza(main_tara, now)
    elif not baza:
        wis2.sterge_starile(STATE, STATE_TR, PLOI_TARA)
    C = cells_tara()
    idx = C["idx"]; H2, W2 = C["H2"], C["W2"]
    lat_a, lon_a = GL.ravel()[idx], GO.ravel()[idx]
    pos_b = np.zeros(0, int)
    st, store = stations()
    cnt = {}
    for v in store.values():
        for k, r in v.items():
            if len(r) > 2 and r[2] is not None:
                cnt[k] = cnt.get(k, 0) + 1
    hours = sorted(k for k, c in cnt.items() if c >= 40)
    Hlast = datetime.strptime(hours[-1], "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    doy = now.timetuple().tm_yday
    roads = {"teren": dm.Road(idx.size, "teren", 5.0, doy)}
    ts = None
    try:
        S0 = np.load(wis2.cale_stare(STATE, True))
        if S0["idx"].shape == idx.shape and (S0["idx"] == idx).all():
            ts = datetime.strptime(str(S0["t"]), "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
            if Hlast - ts > timedelta(hours=SPIN_H) or ts > Hlast:
                ts = None
            else:
                roads["teren"].load({k2: S0["teren_" + k2] for k2 in ("T", "W", "I", "S", "frost")})
    except Exception:
        ts = None
    if ts is None:
        ts = Hlast - timedelta(hours=SPIN_TARA_H)
        Fa = analysis_hour(ts)
        if Fa is None:
            log.warning("țara: nu pot porni, lipsesc modelele la %s", ts)
            return
        t_init = Fa["T"].ravel()[idx]
        t_init = np.where(np.isfinite(t_init), t_init, np.nanmean(t_init))     # celule fără date de model: media
        roads = {"teren": dm.Road(idx.size, "teren", t_init, doy)}
        log.info("țara: pornire de la zero: %s UTC, %d celule de %d km cu drumuri", ts.strftime("%d.%m %H"), idx.size, RES_TARA)
    else:
        Fa = analysis_hour(ts)
    try:
        verify_models(min(Hlast, ora_statiilor(stations(brut=True)[1])), update=False)            # ponderile modelelor din verificarea hărții Galațiului
    except Exception as e:
        log.warning("țara: ponderile modelelor nu au putut fi citite (%s); ponderi egale", e)
        _W.clear()
    # zăpada de pe câmp (troiene): grilă de 0,5°, reîmprospătată la 3 ore
    snowc = dtr.SnowCover(os.path.join(DT, "zapada_sol.json"), lat_a, lon_a, step=0.5, max_age_s=3 * 3600)
    try:
        snowc.load(now)
    except Exception as e:
        log.warning("țara, troiene: stratul de zăpadă nu a putut fi citit (%s)", e)
    drift = dtr.Drift(idx.size)
    try:
        S1 = np.load(wis2.cale_stare(STATE_TR, True))
        if str(S1["t"]) == ts.strftime("%Y-%m-%dT%H") and S1["idx"].shape == idx.shape and (S1["idx"] == idx).all():
            drift.load({k: S1[k] for k in drift.state_dict()})
    except Exception:
        pass
    WMk = rg.water_mask()
    WMk = WMk[rg.PSL] if WMk is not None else None

    def drift_step(F, dt_h):
        g = {k: np.asarray(F[k]).ravel()[idx] for k in ("T", "U", "snow", "rain")}
        uw = dtr.upwind_water_mask(WMk, idx, NX, F.get("wu"), F.get("wv"))
        drift.step(dt_h, g["T"], g["U"], g["snow"], g["rain"], snowc.at(F["t"]), uw)

    def save_state(H):
        np.savez_compressed(STATE + ".tmp.npz", t=H.strftime("%Y-%m-%dT%H"), idx=idx,
                            **{"teren_" + k2: v for k2, v in roads["teren"].state_dict().items()})
        put(STATE + ".tmp.npz", wis2.cale_stare(STATE))
        np.savez_compressed(STATE_TR + ".tmp.npz", t=H.strftime("%Y-%m-%dT%H"), idx=idx, **drift.state_dict())
        put(STATE_TR + ".tmp.npz", wis2.cale_stare(STATE_TR))
    # 1. analizele orare; la pornirea de la zero se continuă la rulările următoare dacă timpul nu ajunge
    H = ts; nh = 0
    new_rain = {}                                   # ploaia orară analizată în această rulare (inundațiile pe țară)
    if Fa is not None:
        new_rain[Fa["t"]] = rain_known(Fa)
    while H < Hlast:
        if time.time() - t_start > 0.6 * budget:
            save_state(H)
            log.info("țara: analize orare %d, până la %s UTC; continui la rularea următoare (ultima oră a stațiilor %s UTC)",
                     nh, H.strftime("%d.%m %H"), Hlast.strftime("%d.%m %H"))
            return
        Fb = analysis_hour(H + timedelta(hours=1))
        if Fb is None or Fa is None:
            break
        new_rain[Fb["t"]] = rain_known(Fb)
        integrate_pair(roads, idx, pos_b, Fa, Fb, lat_a, lon_a)
        try:
            drift_step(Fb, 1.0)
        except Exception as e:
            log.warning("țara, troiene: pasul orar a eșuat (%s)", e)
        Fa = Fb; H = H + timedelta(hours=1); nh += 1
    save_state(H)
    log.info("țara: analize orare integrate: %d (până la %s UTC; stații %d; precipitații %s), %.0f s",
             nh, H.strftime("%d.%m %H"), Fa["n"], Fa["src"], time.time() - t_start)
    if baza:
        rain_history(H, new_rain, PLOI_TARA, deadline=t_start + 0.85 * budget)
        return
    # 2. prognoza 0–12 h
    tf, FC = forecast_series(now, Fa)
    try:
        frame_bounds = render_forecast_frames(tf, FC, national=True)
    except Exception as exc:
        log.warning("cadrele naționale nu s-au generat: %s", exc); frame_bounds = BOUNDS_RO
    snaps = []; Ls = []
    prev = Fa
    for F in FC:
        if F["t"] > prev["t"]:
            integrate_pair(roads, idx, pos_b, prev, F, lat_a, lon_a)
            try:
                drift_step(F, (F["t"] - prev["t"]).total_seconds() / 3600.0)
            except Exception as e:
                log.warning("țara, troiene: pasul de prognoză a eșuat (%s)", e)
            prev = F
        sn = snapshot_pair(roads, F, idx, pos_b)
        sn["tro"] = {"D": drift.D.copy(), "P": drift.P.copy(), "zs": snowc.at(F["t"])}
        snaps.append((F, sn)); Ls.append(F["L"])
    try:
        rtt = route_matrix(GL.ravel()[idx], GO.ravel()[idx])
    except Exception as e:
        log.warning("tronsoane țară: %s", e); rtt = None
    rec_t = recommend([s_[1]["teren"] for s_ in snaps], Ls, rtt)
    # 3. ieșirile pe grila de 2 km: starea drumului doar în celulele cu drumuri; aerul, vântul și precipitațiile pe toată
    # țara (media celor 4 celule de 1 km; peste drumuri, valoarea din celula drumului)
    bi, bj = C["bi"], C["bj"]
    rom = ro_blocks(H2, W2)

    files = []
    nfara = 0
    for (F, sn), L in zip(snaps, Ls):
        t_ = sn["teren"]
        g = lambda k: np.asarray(F[k]).ravel()[idx]
        ok = np.isfinite(g("T"))              # celulele fără date de model (marginea ferestrei) nu se arată
        nfara = max(nfara, int((~ok).sum()))

        def full(v, ok=ok):
            a = np.full((H2, W2), np.nan, np.float32); a[bi, bj] = np.where(ok, v, np.nan); return a
        fields = [("st", full(t_["st"]), 1), ("rec", full(rec_t[L]), 1), ("rst", full(t_["Ts"]), 10),
                  ("sn", full(t_["S"]), 10),
                  ("tro", full(np.round(sn["tro"]["D"] * 100.0)), 1), ("pbs", full(np.round(sn["tro"]["P"] * 100.0)), 1),
                  ("zs", full(np.round(sn["tro"]["zs"] * 100.0)), 1),
                  ]
        af = lambda key, how="mean", scale=1.0: area_field(F[key], H2, W2, bi, bj, idx, ok, rom, how, scale)
        fields += [("ta", af("T"), 10), ("td", af("Td"), 10), ("u", af("U", scale=3.6), 1), ("g", af("G", scale=3.6), 1),
                   ("rain", af("rain"), 10), ("snow", af("snow"), 10), ("frz", af("frz", "max"), 1)]
        if F.get("wu") is not None and F.get("wv") is not None:
            # direcția: din componentele medii ale blocului (media vectorială), ca vântul să nu se anuleze greșit
            wu, wv = af("wu"), af("wv")
            with np.errstate(invalid="ignore"):
                wd = (np.degrees(np.arctan2(-wu, -wv)) + 360.0) % 360.0
                fields.append(("wd", np.where(np.hypot(wu, wv) > 0.05, np.round(wd), np.nan).astype(np.float32), 1))
        nm = "t_%03d.dat" % L
        open(os.path.join(OUT_TARA, nm + ".tmp"), "wb").write(pack(fields, H2, W2))
        put(os.path.join(OUT_TARA, nm + ".tmp"), os.path.join(OUT_TARA, nm))
        files.append({"L": L, "t": F["t"].strftime("%Y-%m-%dT%H:%MZ"), "f": nm, "src": F["src"],"imgw":F.get("imgw")})
    for nm in os.listdir(OUT_TARA):                     # termene care nu mai există
        if nm.startswith("t_") and nm.endswith(".dat") and nm not in {f["f"] for f in files}:
            try:
                os.remove(os.path.join(OUT_TARA, nm))
            except OSError:
                pass
    # rezumat: câte celule au fiecare recomandare / stare la fiecare termen (km de drum aproximativ = celule × 2 km)
    rez = []
    for (F, sn), L in zip(snaps, Ls):
        ok = np.isfinite(np.asarray(F["T"]).ravel()[idx])
        rez.append({"L": L, "n": int(ok.sum()), "rec": np.bincount(rec_t[L][ok], minlength=len(dm.RECOM)).tolist(),
                    "st": np.bincount(sn["teren"]["st"][ok].astype(int), minlength=len(dm.STARI)).tolist(),
                    "ts_min": round(float(np.nanmin(sn["teren"]["Ts"][ok])), 1) if ok.any() else None})
    kx, ky = rg.KX, rg.KY
    c0la, c0lo = rg.CENTER
    # marginile grilei de 2 km: blocul (0, 0) acoperă rândurile 0–1 și coloanele 0–1 ale ferestrei de 1 km
    north = float(GL[0, 0]) + 0.5 / ky; west = float(GO[0, 0]) - 0.5 / kx
    meta = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "frame": tf.strftime("%Y-%m-%dT%H:%MZ"), "an": H.strftime("%Y-%m-%dT%H:00Z"), "an_src": an_src(store, H),
            "leads": files, "stari": dm.STARI, "stari_col": dm.STARI_COL, "recom": dm.RECOM, "recom_col": dm.RECOM_COL,
            "res": RES_TARA, "h": H2, "w": W2, "north": north, "west": west, "kx": kx, "ky": ky,
            "bounds": [west, north - H2 * RES_TARA / ky, west + W2 * RES_TARA / kx, north],
            "celule": int(idx.size), "clase": np.bincount(C["cls"], minlength=5).tolist(), "rezumat": rez,
            "troiene": {"zapada_sursa": snowc.src or [], "zapada_ok": snowc.data is not None}}
    with open(os.path.join(OUT_TARA, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.DRUMT=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    put(os.path.join(OUT_TARA, "index.js.tmp"), os.path.join(OUT_TARA, "index.js"))
    try:
        national_leads = [int(F["L"]) for F in FC if 120 <= int(F["L"]) <= 360 and int(F["L"]) % 15 == 0]
        model_names = sorted({rg.SM_MODELS[k[0]][0] for k in models_for(tf)})
        model_missing = sorted({"ALADIN", "ALARO", "ICON", "ECMWF"} - set(model_names))
        status = {"status": "ok", "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "analysis_hour_utc": tf.strftime("%Y-%m-%dT%H:%MZ"), "radar_scan_utc": tf.strftime("%Y-%m-%dT%H:%MZ"),
                  "bounds": BOUNDS_RO, "variants": {"RO_2_6h": {"horizon_min": 360, "step_min": 15,
                                                                  "leads": national_leads, "bounds": BOUNDS_RO}},
                  "models_active": model_names, "models_missing": model_missing, "qpe_source": FC[0]["src"] if FC else "indisponibil",
                  "stations_used": int(Fa["n"])}
        road_lats, road_lons = GL.ravel()[idx], GO.ravel()[idx]
        bridges = []
        for bridge in BRIDGES_RO:
            dx = (road_lons - bridge["lon"]) * 111.0 * math.cos(math.radians(bridge["lat"]))
            dy = (road_lats - bridge["lat"]) * 111.0
            nearest = int(np.argmin(dx * dx + dy * dy))
            timeline = {}
            for F, snap in snaps:
                lead = int(F["L"])
                if not 120 <= lead <= 360:
                    continue
                road = snap["teren"]
                ts_value, ice_value, water_value = float(road["Ts"][nearest]), float(road["I"][nearest]), float(road["W"][nearest])
                timeline[str(lead)] = {"Ts": ts_value if math.isfinite(ts_value) else None,
                                       "ice": ice_value if math.isfinite(ice_value) else None,
                                       "water": water_value if math.isfinite(water_value) else None,
                                       "frz": bool(road["frost"][nearest])}
            bridges.append(dict(bridge, timeline=timeline))
        write_json_atomic(os.path.join(OUT_TARA, "status.json"), status)
        write_json_atomic(os.path.join(OUT_TARA, "points_status.json"),
                          {"updated_utc": status["updated_utc"], "analysis_hour_utc": status["analysis_hour_utc"],
                           "stations": station_points(st, store, Hlast), "bridges": bridges})
    except Exception as exc:
        log.warning("status.json/points_status.json (țara) nu s-au scris: %s", exc)
    log.info("țara: %d termene, %d celule de %d km (fără date de model: %d), %.0f s; acum: %s", len(files), idx.size, RES_TARA, nfara, time.time() - t_start,
             ", ".join("%s %d" % (dm.RECOM[k], n) for k, n in enumerate(rez[0]["rec"]) if n))
    # 4. ploaia pentru inundațiile pe țară (inundatii_tara.py): măsurată în ultimele 12 ore (radar + pluviometre) și
    #    prognozată la aceleași termene ca harta (1 km, mm/h); orele lipsă se refac doar cât permite timpul rulării
    try:
        obs = rain_history(H, new_rain, PLOI_TARA, deadline=t_start + 0.85 * budget)
        obs = obs + (gol_radar(obs[-1][0], tf, np.asarray(FC[0]["T"]), np.asarray(FC[0]["Td"])) if obs else [])
        np.savez_compressed(FLUX_TARA + ".tmp.npz", **({"wis2": np.array(True)} if wis2.MOD == "produse" else {}), shape=np.array([NY, NX]), tf=tf.strftime("%Y-%m-%dT%H:%MZ"),
                            src=", ".join(sorted({F["src"] for F in FC})),
                            obs_t=np.array([h.strftime("%Y-%m-%dT%H:%MZ") for h, _ in obs]),
                            obs=np.array([np.round(a, 2) for _, a in obs], np.float16).reshape(len(obs), NY, NX),
                            fc_t=np.array([F["t"].strftime("%Y-%m-%dT%H:%MZ") for F in FC]),
                            fc=np.array([np.round(rain_known(F), 2) for F in FC],
                                        np.float16).reshape(len(FC), NY, NX))
        put(FLUX_TARA + ".tmp.npz", FLUX_TARA)
        log.info("țara: ploaia pentru inundații: %d ore măsurate (%s … %s), %d termene de prognoză",
                 len(obs), obs[0][0].strftime("%d.%m %H") if obs else "-", obs[-1][0].strftime("%d.%m %H") if obs else "-", len(FC))
    except Exception as e:
        log.warning("țara: ploaia pentru inundații nu a putut fi salvată (%s)", e)


# ---------------- alerte pe telefon (ntfy) ----------------
PAGE = "https://ionutbordeianu.github.io/harti-observatii/drumuri.html"
ALERT_ST = os.path.join(DD, "alerta.json")


def local_hm(iso):
    t = datetime.strptime(iso, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return t.astimezone(ZoneInfo("Europe/Bucharest")).strftime("%H:%M")
    except Exception:
        return t.strftime("%H:%M UTC")


def fmt_c(v):
    """temperatură cu o zecimală și virgulă; o valoare care se rotunjește la 0 se scrie cu 2 zecimale
       (ex. -0,04), ca o valoare sub 0 să nu apară „0,0” lângă „gheață”, și fără „-0,0”"""
    x = float(v)
    r = round(x, 1)
    if r == 0:
        return ("%.2f" % x).replace(".", ",") if abs(x) >= 0.005 else "0,0"   # ex. -0,04: sub 0, fără „-0,0”
    return ("%.1f" % r).replace(".", ",")


GATA_CONFIRM_MIN = 45      # „nu mai e nevoie” doar dacă riscul lipsește în rulări consecutive cel puțin atât timp


def alert(gal, now):
    """notificare pe telefon (aplicația ntfy, canalul din drumuri_date/ntfy_canal.txt) pentru Municipiul Galați:
       când nivelul cel mai mare din următoarele 12 h crește (sare preventiv → sare → plug + sare), când riscul
       dispare, și reamintire la 6 h cât timp e nevoie de sare sau plug"""
    p = os.path.join(DD, "ntfy_canal.txt")
    rows = gal.get("rows") or []
    # în cloud canalul vine dintr-un secret GitHub (NTFY_TOPIC), ca să nu apară în fișierele publice
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    if not topic and os.path.exists(p):
        topic = open(p, encoding="utf-8").read().strip()
    if not topic or not rows:
        return
    lvl = max(r["rec"] for r in rows)
    try:
        last = json.load(open(ALERT_ST, encoding="utf-8"))
    except Exception:
        last = {"lvl": 0, "t": "2000-01-01T00:00:00+00:00"}
    age_h = (now - datetime.fromisoformat(last["t"])).total_seconds() / 3600.0
    # histerezis: rulările se repetă la ~15 minute, iar câmpurile de lângă prag (carosabil în jur de 0 °C, urme
    # de precipitații) pot apărea și dispărea de la o rulare la alta. Fără histerezis, alertele alternau
    # „sare acum” / „nu mai e nevoie 12 h” la fiecare 15 minute (04.12.2026, 22:55–23:39).
    st_ = dict(last)
    why = None
    tmin12 = min((r["ts_min"] for r in rows if r["ts_min"] is not None), default=None)
    # histerezis și pe prag: alerta pornește la nivelul 2 (carosabil ≤ +1 °C cu apă, sau gheață), dar „nu mai e
    # nevoie” se trimite doar când în toate cele 12 h carosabilul rămâne peste +1 °C (și fără gheață/brumă/zăpadă).
    # Pe 05.12.2026 s-a trimis „nu mai e nevoie” la 04:41 cu minim prevăzut 0,6 °C, iar la 04:56 din nou „sare”.
    clar = lvl <= 1 and tmin12 is not None and tmin12 > 1.0
    if lvl < 2 and not clar and last["lvl"] >= 2:
        st_.pop("fara_risc_din", None)              # încă aproape de îngheț: riscul se consideră în continuare activ
    elif lvl >= 2:
        st_.pop("fara_risc_din", None)
        if lvl > last["lvl"]:
            why = "nou"
        elif lvl >= 3 and age_h >= 6:
            why = "reamintire"
        elif lvl < last["lvl"]:                      # scade, dar rămâne risc: se ține minte fără notificare
            st_["lvl"] = lvl
    elif last["lvl"] >= 2 and clar:
        since = st_.setdefault("fara_risc_din", now.isoformat())
        if (now - datetime.fromisoformat(since)).total_seconds() / 60.0 >= GATA_CONFIRM_MIN:
            why = "gata"
    if why is None:
        json.dump(st_, open(ALERT_ST, "w", encoding="utf-8"))
        return
    r0 = rows[0]
    lines = []
    if why == "gata":
        title = "Galați: nu mai e nevoie de sare sau plug (12 h)"
        lines.append("Acum: %s, carosabil %s °C. În 12 h: carosabil minim %s °C, fără gheață, brumă sau zăpadă prevăzute." % (
            dm.STARI[max(r0["st_max"], r0["stp_max"])], fmt_c(r0["ts_min"]),
            fmt_c(min(r["ts_min"] for r in rows if r["ts_min"] is not None))))
    else:
        title = "Galați: %s" % dm.RECOM[lvl] + (" (reamintire)" if why == "reamintire" else "")
        # recomandarea de la un termen privește următoarele 3 ore (intervenția se face înaintea stării periculoase),
        # deci „acum” înseamnă „intervenție acum”, nu „gheață acum”: se spun separat starea de acum și când apare
        # starea periculoasă
        bad = next((r for r in rows if max(r["st_max"], r["stp_max"]) >= 3), None)
        for k in (4, 3, 2):
            first = next((r for r in rows if r["rec"] >= k), None)
            if first and k <= lvl:
                if first is rows[0]:
                    cand = "intervenție acum"
                    if bad is not None and bad is not r0:     # starea periculoasă vine mai târziu: tratament preventiv
                        cand += " (preventiv, înainte de %s)" % local_hm(bad["t"])
                else:
                    cand = "de la " + local_hm(first["t"])
                lines.append("%s: %s" % (dm.RECOM[k].capitalize(), cand))
                if k == lvl:
                    break
        if bad is not None:
            lines.append("%s: %s." % ("Acum pe carosabil" if bad is r0 else "Prevăzut de la " + local_hm(bad["t"]),
                                      dm.STARI[max(bad["st_max"], bad["stp_max"])]))
        lines.append("Acum: %s; carosabil min %s °C%s%s." % (
            dm.STARI[max(r0["st_max"], r0["stp_max"])], fmt_c(r0["ts_min"]),
            ("; poduri min %s °C" % fmt_c(r0["tsp_min"])) if r0.get("tsp_min") is not None else "",
            ("; zăpadă până la %s mm apă" % fmt_c(r0["sn_max"])) if r0.get("sn_max", 0) >= 0.5 else ""))
        lines.append("În 12 h: carosabil minim %s °C." % fmt_c(tmin12))
        trm = max((r.get("tro_max") or 0) for r in rows)
        if trm >= 10:
            first = next(r for r in rows if (r.get("tro_max") or 0) >= 10)
            lines.append("Zăpadă spulberată: troiene posibile la obstacole până la %d cm (de la %s)." % (
                trm, "acum" if first is rows[0] else local_hm(first["t"])))
    body = json.dumps({"topic": topic, "title": title, "message": "\n".join(lines), "priority": 4 if lvl >= 3 else 3,
                       "tags": ["snowflake"] if lvl >= 2 else ["white_check_mark"], "click": PAGE}).encode("utf-8")
    import urllib.request
    req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json", "User-Agent": "HartiMeteo-Drumuri/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    json.dump({"lvl": lvl, "t": now.isoformat()}, open(ALERT_ST, "w", encoding="utf-8"))
    log.info("alertă trimisă (%s): %s", why, title)


ALERT_FL = os.path.join(DD, "alerta_inundatii_v2.json")
NIV_FL = ["sub ploaia de 5 ani", "peste ploaia de 5 ani", "peste ploaia de 10 ani", "peste ploaia de 20 de ani",
          "peste ploaia de 50 de ani", "peste ploaia de 100 de ani"]


def alert_flood(gal, now):
    """notificare separată pentru inundații locale: viituri rapide în zona de 40 km sau ploaie torențială în oraș,
       când nivelul maxim din următoarele 12 h crește și când dispare"""
    rows = gal.get("inundatii") or []
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    p = os.path.join(DD, "ntfy_canal.txt")
    if not topic and os.path.exists(p):
        topic = open(p, encoding="utf-8").read().strip()
    if not topic or not rows:
        return
    ff = max(r["ff_max"] for r in rows)
    og = gal.get("oras") or {}; ow = og.get("rows") or []
    pl = max([r["niv"] for r in ow] or [0]); ct = (og.get("continua") or {}).get("niv", 0)
    if ct >= 2:                                            # „dacă ploaia continuă” numai de la treapta 2 (mai puține alarme false)
        pl = max(pl, 1)
    lvl = max(ff, pl)
    try:
        last = json.load(open(ALERT_FL, encoding="utf-8"))
    except Exception:
        last = {"lvl": 0}
    # văile și orașul au trepte diferite: fiecare anunță singur când crește. „A trecut” vine abia după 60 de minute fără risc,
    # altfel ploile de la limita pragului ar trimite mesaje la fiecare rulare
    lf = last.get("ff", last.get("lvl", 0)); lp = last.get("oras", 0); acum = time.time()
    # ploaia nu e verificată cu pluviometrele la nicio oră: radarul singur poate greși de câteva ori (24.12.2026, EUMETNET
    # oprit), deci mesajul pleacă doar dacă riscul se menține la calculul următor și spune că nu e confirmat
    im = gal.get("inund_max") or {}
    nepluv = im.get("ore_obs", 0) > 0 and im.get("ore_pluv", 0) == 0
    if ff > lf or pl > lp:
        why = "nou"
        if nepluv:
            asp = last.get("astept") or {}
            if not 300 <= acum - asp.get("t", 0) <= 3600:
                if not 0 <= acum - asp.get("t", 0) < 300:
                    json.dump(dict(last, astept={"t": acum, "ff": ff, "oras": pl}), open(ALERT_FL, "w", encoding="utf-8"))
                return
            ff, pl = min(ff, asp["ff"]), min(pl, asp["oras"])
            if not (ff > lf or pl > lp):
                json.dump({k: v for k, v in last.items() if k != "astept"}, open(ALERT_FL, "w", encoding="utf-8"))
                return
            lvl = max(ff, pl)
    elif lvl == 0 and max(lf, lp) > 0:
        if acum - last.get("t0", 0) < 3600:
            return
        if not last.get("t0"):
            json.dump(dict(last, t0=acum), open(ALERT_FL, "w", encoding="utf-8"))
            return
        why = "gata"
    else:
        if last.get("t0") and lvl > 0:
            json.dump({"ff": lf, "oras": lp}, open(ALERT_FL, "w", encoding="utf-8"))
        return
    lines = []
    if why == "gata":
        title = "Galați: riscul de inundații locale a trecut (12 h)"
    else:
        title = ("Galați oraș: %s" % og["niv"][pl]) if pl else "Galați: risc de viituri rapide (%s)" % NIV_FL[ff]
        if ff:
            first = next(r for r in rows if r["ff_max"] >= ff)
            lines.append("Viituri rapide pe văi (zona de 40 km): %s, la %s." % (NIV_FL[ff], "acum" if first is rows[0] else local_hm(first["t"])))
            if im:
                lines.append("Cel mai mult: %s mm în %d h, la %s N, %s E." % tuple(str(im[k]).replace(".", ",") if k != "h" else im[k] for k in ("mm", "h", "lat", "lon")))
        if pl:
            first = next((r for r in ow if r["niv"] >= pl), None)
            if first:
                k = max(range(len(og["durate"])), key=lambda i: first["mm"][i] / og["praguri"][i][0])
                dt = og["durate"][k]
                lines.append("%s: %s mm în %s." % ("Acum" if first["L"] == 0 else "Pe la " + local_hm(first["t"]), str(first["mm"][k]).replace(".", ","),
                                                   "%d min" % (dt * 60) if dt < 1 else "%d h" % dt))
            if ct >= 2:
                lines.append("Dacă ploaia continuă încă %d min în ritmul de acum: %s." % (og["continua"]["peste_min"], og["niv"][ct]))
            lines.append("De urmărit: Valea Orașului, Barboși, Micro 19, IFR, Milcov. Oficial: ANM, ISU, RO-Alert.")
        if nepluv:
            title = "Neconfirmat · " + title
            lines.append("Estimare doar din radar: pluviometrele lipsesc acum, valoarea poate fi exagerată.")
    body = json.dumps({"topic": topic, "title": title, "message": "\n".join(lines) or "Nicio ploaie peste praguri în următoarele 12 ore.",
                       "priority": 4 if (ff >= 2 or pl >= 2) and not nepluv else 3, "tags": ["ocean"] if lvl else ["white_check_mark"],
                       "click": PAGE.rsplit("/", 1)[0] + "/inundatii.html#oras"}).encode("utf-8")
    import urllib.request
    req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json", "User-Agent": "HartiMeteo-Drumuri/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    json.dump({"ff": ff, "oras": pl}, open(ALERT_FL, "w", encoding="utf-8"))
    log.info("alertă inundații trimisă (%s): %s", why, title)


def integrate_pair(roads, idx, pos_b, F0, F1, lat_a, lon_a):
    P = idx if isinstance(idx, Pts) else Pts(idx)
    t0, t1 = F0["t"], F1["t"]
    nst = max(1, int(round((t1 - t0).total_seconds() / DT_S)))
    dt = (t1 - t0).total_seconds() / nst
    for i in range(nst):
        f = (i + 0.5) / nst
        tm = t0 + timedelta(seconds=dt * (i + 0.5))
        g = {k: P.get(k, interp(F0, F1, f, k)) for k in ("T", "Td", "U", "CL", "rain", "snow", "frz")}
        try:
            fg = np.nan_to_num(P.get("fog", interp(F0, F1, f, "fog")), nan=0.0)
        except Exception:
            fg = np.zeros(P.n, np.float32)
        g = {k: (np.nan_to_num(v, nan=(0.0 if k in ("rain", "snow") else np.nanmean(v) if np.isfinite(v).any() else 0.0)) if k != "frz" else v.astype(bool))
             for k, v in g.items()}
        cs = dm.solar_cos(lat_a, lon_a, tm)
        sw = 1361.0 * cs * 0.75 ** (1.0 / np.maximum(cs, 0.05)) * (cs > 0)
        args = (g["T"], np.minimum(g["Td"], g["T"]), g["U"], np.clip(g["CL"], 0, 1), sw, np.maximum(g["rain"], 0), np.maximum(g["snow"], 0), g["frz"])
        hl = (tm.hour + (3 if 4 <= tm.month <= 10 else 2)) % 24          # ora României (trafic de zi 6–22)
        day = 6 <= hl < 22
        fogdep = fg * 1e-3 * FOG_VS * 3600.0                      # g/m3 · m/s → mm/h
        fgn = fog_now(g["T"], g["Td"], g["U"], fg)
        roads["teren"].step(dt, *args, day=day, fogdep=fogdep, fog=fgn)
        if "pod" in roads:
            roads["pod"].step(dt, *[a[pos_b] for a in args], day=day, fogdep=fogdep[pos_b], fog=fgn[pos_b])


def snapshot_pair(roads, F, idx, pos_b):
    P = idx if isinstance(idx, Pts) else Pts(idx)
    frz = P.get("frz", F["frz"]).astype(bool)
    # ceață probabilă: aer aproape saturat (temperatura − punctul de rouă ≤ 0,5 °C) și vânt slab (≤ 4 m/s).
    # Picăturile de ceață se depun pe carosabilul rece și îngheață; modelele de drum (METRo, RoadSurf) calculează doar
    # depunerea din vapori, de aceea ceața cu carosabil ≤ 0 °C intră separat în recomandare (sare preventiv)
    try:
        Tp, Tdp, Up = P.get("T", F["T"]), P.get("Td", F["Td"]), P.get("U", F["U"])
        fog = (Tp - Tdp <= 0.5) & (Up <= 4.0)
        fog = np.where(np.isfinite(Tp), fog, False)
        if "fog" in F:
            fog = fog | (np.nan_to_num(P.get("fog", F["fog"])) > 0)
    except Exception:
        fog = np.zeros(P.n, bool)
    try:
        dzf = np.nan_to_num(P.get("dz", F["dz"].astype(np.float32))) > 0.5
    except Exception:
        dzf = np.zeros(P.n, bool)
    try:
        rnow = (np.nan_to_num(P.get("rain", F["rain"])) > 0.02) | (np.nan_to_num(P.get("snow", F["snow"])) > 0.05)
    except Exception:
        rnow = np.zeros(P.n, bool)
    try:        # în ceață carosabilul e umed (AND 525-2013 §4.1.1; observația de teren din 23.12.2026)
        rnow = rnow | fog_now(P.get("T", F["T"]), P.get("Td", F["Td"]), P.get("U", F["U"]),
                              P.get("fog", F["fog"]) if "fog" in F else None)
    except Exception:
        pass
    try:
        sd = np.nan_to_num(P.get("Tsd", F["Tsd"]), nan=0.0)
    except Exception:
        sd = np.zeros(P.n, np.float32)
    out = {}
    for kind, r in roads.items():
        fz = frz if kind == "teren" else frz[pos_b]
        fg = fog if kind == "teren" else fog[pos_b]
        sdk = sd if kind == "teren" else sd[pos_b]
        wsrc = (fog | dzf) if kind == "teren" else (fog | dzf)[pos_b]
        rnk = rnow if kind == "teren" else rnow[pos_b]
        out[kind] = {"Ts": r.Ts.copy(), "W": r.W.copy(), "I": r.I.copy(), "S": r.S.copy(), "frost": r.frost.copy(),
                     "st": dm.road_state(r.Ts, r.W, r.I, r.S, r.frost, fz, wsrc, rnk), "fog": fg, "sd": sdk,
                     "rn": rnk}
    return out


def bridges_galati(snaps, Ls, rec_p, idx_b, h5=None):
    """podurile din Municipiul Galați (OpenStreetMap, drumuri_date/poduri_galati.json): starea și temperatura
       carosabilului pe pod la fiecare termen — din modelul de pod al celulei de 500 m în care cade podul (în cercul
       de 10 km), altfel din celula lui de 1 km"""
    try:
        B = json.load(open(os.path.join(DD, "poduri_galati.json"), encoding="utf-8"))
    except Exception:
        return []
    out = []
    for b in B:
        rows = None
        if h5 is not None:
            snaps5, rec5_p, i5_b, geo = h5
            north, west, dlat, dlon, H5, W5 = geo[:6]
            i = int(math.floor((north - b["lat"]) / dlat)); j = int(math.floor((b["lon"] - west) / dlon))
            if 0 <= i < H5 and 0 <= j < W5:
                c = i * int(W5) + j
                k = np.searchsorted(i5_b, c)
                if k < i5_b.size and i5_b[k] == c:
                    rows = [{"L": L, "ts": round(float(s5["pod"]["Ts"][k]), 1), "st": int(s5["pod"]["st"][k]),
                             "rec": int(rec5_p[L][k]), "sn": round(float(s5["pod"]["S"][k]), 1),
                             "ice": round(float(s5["pod"]["I"][k]), 2), "water": round(float(s5["pod"]["W"][k]), 2),
                             "frz": bool(s5["pod"]["frost"][k]), "res": 500}
                            for s5, L in zip(snaps5, Ls)]
        if rows is None:
            k = np.searchsorted(idx_b, b["cell"])
            if k >= idx_b.size or idx_b[k] != b["cell"]:
                continue
            rows = [{"L": L, "ts": round(float(sn["pod"]["Ts"][k]), 1), "st": int(sn["pod"]["st"][k]), "rec": int(rec_p[L][k]),
                     "sn": round(float(sn["pod"]["S"][k]), 1), "ice": round(float(sn["pod"]["I"][k]), 2),
                     "water": round(float(sn["pod"]["W"][k]), 2), "frz": bool(sn["pod"]["frost"][k]), "res": 1000}
                    for (F, sn), L in zip(snaps, Ls)]
        out.append({"n": b["n"], "len": b["len"], "lat": b["lat"], "lon": b["lon"], "rows": rows})
    return out


def summary_galati(snaps, Ls, groups, gust):
    """celulele Municipiului Galați: cea mai rea stare și recomandarea pe termene. groups: [(instantanee pe termene,
       rec_teren, rec_pod, selecția teren, selecția pod)] — 500 m în cercul de 10 km, 1 km în rest; gust(F): rafala (m/s)"""
    rows = []
    for k_l, ((F, sn), L) in enumerate(zip(snaps, Ls)):
        st, ts, stb, tsb, rc, sm, tro, pbs = [], [], [], [], [], [], [], []
        for sl, rt, rp, sel, selb in groups:
            x = sl[k_l]
            st.append(x["teren"]["st"][sel]); ts.append(x["teren"]["Ts"][sel]); sm.append(x["teren"]["S"][sel])
            stb.append(x["pod"]["st"][selb]); tsb.append(x["pod"]["Ts"][selb])
            rc.append(rt[L][sel]); rc.append(rp[L][selb])
            if "tro" in x:
                tro.append(np.asarray(x["tro"]["D"])[sel]); pbs.append(np.asarray(x["tro"]["P"])[sel])
        st, ts, stb, tsb, rc, sm = (np.concatenate(v) for v in (st, ts, stb, tsb, rc, sm))
        tro = np.concatenate(tro) if tro else np.zeros(0); pbs = np.concatenate(pbs) if pbs else np.zeros(0)
        g = np.asarray(gust(F), np.float64); g = g[np.isfinite(g)]
        rows.append({"L": L, "t": F["t"].strftime("%Y-%m-%dT%H:%MZ"),
                     "ts_min": round(float(ts.min()), 1) if ts.size else None, "ts_med": round(float(np.median(ts)), 1) if ts.size else None,
                     "tsp_min": round(float(tsb.min()), 1) if tsb.size else None,
                     "st": int(np.bincount(st.astype(int), minlength=8).argmax()) if st.size else 0,
                     "st_max": int(st.max()) if st.size else 0,
                     "stp_max": int(stb.max()) if stb.size else 0,
                     "rec": int(rc.max()) if rc.size else 0,
                     "sn_max": round(float(sm.max()), 1) if sm.size else 0,
                     "tro_max": int(round(float(tro.max()) * 100)) if tro.size else 0,
                     "pbs_max": int(round(float(pbs.max()) * 100)) if pbs.size else 0,
                     "g_max": int(round(float(g.max()) * 3.6)) if g.size else None})
    r0 = rows[0]
    worst = max(rows, key=lambda r: r["rec"])
    text = "acum: %s, carosabil %s…%s °C; în 12 h cel mai mult: %s (%s)" % (
        dm.STARI[r0["st_max"]], r0["ts_min"], r0["ts_med"], dm.RECOM[worst["rec"]], worst["t"][11:16] + " UTC")
    return {"rows": rows, "text": text}


GRID5_NPY = os.path.join(HERE, "drumuri_500m_grila.npy")   # grila de 500 m livrată cu proiectul (construită și verificată o dată)
GRID5_GEO = os.path.join(HERE, "drumuri_500m_geo.npy")
GRID5_LAYERS = ("road", "bridge", "z", "mun", "inside", "lat", "lon", "y1", "x1")


def grid500():
    """grila de 500 m: întâi cea livrată cu proiectul (drumuri_500m_grila.npy + drumuri_500m_geo.npy: străzile OSM din
       14.12.2026, relieful Copernicus GLO-30, limita municipiului; datele brute nu sunt în memoria cloud), apoi
       drumuri_date/drumuri_500m.npz, apoi construirea cu drumuri_500m.py. None dacă nu se poate (harta rămâne la 1 km)."""
    try:
        if os.path.exists(GRID5_NPY) and os.path.exists(GRID5_GEO):
            A = np.load(GRID5_NPY); geo = np.load(GRID5_GEO)
            d = {k: A[i] for i, k in enumerate(GRID5_LAYERS)}
            d["road"] = d["road"].astype(np.uint8); d["bridge"] = d["bridge"] > 0.5
            d["mun"] = d["mun"] > 0.5; d["inside"] = d["inside"] > 0.5; d["z"] = d["z"].astype(np.float32)
            d["geo"] = geo
            return d
    except Exception as e:
        log.warning("grila de 500 m livrată nu a putut fi citită (%s)", e)
        print("drumuri: grila de 500 m livrată nu a putut fi citită (%s)" % e, flush=True)
    if not os.path.exists(G500):
        try:
            import drumuri_500m
            drumuri_500m.main()
        except Exception as e:
            log.warning("grila de 500 m nu a putut fi construită (%s); doar 1 km", e)
            print("drumuri: grila de 500 m nu a putut fi construită (%s); doar 1 km" % e, flush=True)
            return None
    try:
        d = np.load(G500)
        return {k: d[k] for k in d.files}
    except Exception as e:
        log.warning("grila de 500 m nu a putut fi citită (%s)", e)
        print("drumuri: grila de 500 m nu a putut fi citită (%s)" % e, flush=True)
        return None


def center_galati(gm):
    """centrul geometric al municipiului (centroidul poligonului OSM); dacă lipsește, media celulelor municipiului"""
    try:
        import drumuri_500m as d5
        L = json.load(open(os.path.join(d5.BRUT, "osm_galati_limita.json"), encoding="utf-8"))
        rel = [e for e in L["elements"] if e["type"] == "relation"][0]
        la, lo, _ = d5.centroid(d5.rings_of(rel))
        return la, lo
    except Exception as e:
        log.warning("centrul municipiului: poligonul OSM nu a putut fi citit (%s); media celulelor", e)
        gi = gm.reshape(NY, NX)
        return float(GL[gi].mean()), float(GO[gi].mean())


if __name__ == "__main__":
    os.makedirs(DD, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "drumuri_tara.log" if TARA else "drumuri.log"), encoding="utf-8")])
    # blocarea rulărilor suprapuse: „ocupat” = conținutul nu e 0 și fișierul are sub 30 de minute
    lock = os.path.join(DD, "ruleaza_tara.txt" if TARA else "ruleaza.txt")
    # ora pornirii se scrie în fișier: după restaurarea din cache-ul GitHub, data fișierului e ora restaurării, nu a
    # rulării, iar o rulare anulată lăsa blocarea „ocupată” la nesfârșit (20.12.2026: drumurile n-au mai rulat)
    try:
        parts = open(lock).read().split()
        busy = len(parts) == 2 and parts[0] != "0" and time.time() - float(parts[1]) < 30 * 60
    except (OSError, ValueError):
        busy = False
    if busy:
        print("drumuri: altă rulare e în curs (blocare %s)" % lock)
        sys.exit(0)
    open(lock, "w").write("%d %.0f" % (os.getpid(), time.time()))
    try:
        if TARA:
            os.makedirs(DT, exist_ok=True)
            import drumuri_tara_date
            if drumuri_tara_date.need():           # prima dată: rețeaua de drumuri (descărcare + citire); harta, la rularea următoare
                drumuri_tara_date.main()
            else:
                main_tara()
        else:
            main()
    except Exception:
        log.exception("drumuri: rularea a eșuat")
        import traceback
        traceback.print_exc()                       # și în jurnalul rulării din cloud (fișierul .log nu se păstrează)
    finally:
        try:
            open(lock, "w").write("0")
        except OSError:
            pass
