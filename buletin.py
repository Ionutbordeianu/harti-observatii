"""Rezerva pentru orele de la stații: buletinul „Starea vremii” al ANM (meteoromania.ro), ultima oră.

22.12.2026: serviciul EUMETNET (MeteoGate) a rămas la 10 UTC toată seara, deși ANM publica fiecare oră în buletin.
Se folosește DOAR când EUMETNET e în urmă cu cel puțin LAG_H ore față de buletin (întârzierea obișnuită e sub o oră).
Din buletin se iau temperatura, umezeala (din care se calculează punctul de rouă: Magnus, coeficienții Alduchov și
Eskridge 1996), vântul mediu și direcția (16 sectoare). Rafala și precipitațiile nu există în buletin: rămân lipsă.
Rândul din buletin are 10 coloane, ultima = „buletin”; când EUMETNET revine, îl înlocuiește cu rândul complet."""
import html
import json
import logging
import math
import os
import re
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii"
MARK = "buletin"
LAG_H = 2
ZILE_ARHIVA = 5                      # cât se țin temperaturile puse deoparte; evaluare.py le folosește după 30 de ore
MIN_ST = 100                         # stații potrivite; mai puține = buletin incomplet sau schimbat, nu se folosește
DIRS = {d: i * 22.5 for i, d in enumerate(("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSV", "SV", "VSV",
                                           "V", "VNV", "NV", "NNV"))}
log = logging.getLogger("obs")


def norm(x):
    x = unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", x).split())


def from_buletin(row):
    return bool(row) and len(row) > 9 and row[9] == MARK


def dew_point(t, rh):
    g = math.log(rh / 100.0) + 17.625 * t / (243.04 + t)
    return round(243.04 * g / (17.625 - g), 1)


def wind(txt):
    """„3.9 m/s, directia : SSE” → (3.9, 157.5); „calm” → (0, None); altfel (None, None)"""
    txt = html.unescape(txt or "").strip()
    if txt.lower() == "calm":
        return 0.0, None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*m/s,\s*directia\s*:\s*([NSEV]+)", txt)
    if not m or m.group(2) not in DIRS or float(m.group(1)) > 75:
        return None, None
    return float(m.group(1)), DIRS[m.group(2)]


def parse(data, stations):
    """(ora UTC, {id: rând}, [nume nepotrivite]); stations: [id, nume, lon, lat, …]"""
    t = datetime.fromisoformat(data["date"])
    if t.tzinfo is None or t.minute or t.second:
        raise ValueError("ora buletinului nu este o oră fixă cu fus orar: %s" % data["date"])
    rows, miss, seen = {}, [], {}
    for f in data["features"]:
        p = f["properties"]
        if " ".join(html.unescape(p.get("actualizat") or "").split()) != t.strftime("%d-%m-%Y ora %H:%M"):
            continue                                 # stație rămasă la o oră mai veche
        x, y = map(float, f["geometry"]["coordinates"][:2])
        lon, lat = math.degrees(x / 6378137.0), math.degrees(math.atan(math.sinh(y / 6378137.0)))
        d = sorted((math.hypot((s[2] - lon) * 111.32 * math.cos(math.radians(lat)), (s[3] - lat) * 110.57), s[0], s[1]) for s in stations)[0]
        # aceeași stație: același nume la cel mult 5 km sau practic același punct
        if not (d[0] <= 0.3 or (d[0] <= 5.0 and norm(d[2]) == norm(p.get("nume")))):
            miss.append(p.get("nume")); continue
        try:
            ta = float(p["tempe"])
        except (KeyError, TypeError, ValueError):
            continue
        if not -45 <= ta <= 48:
            continue
        try:
            rh = float(p["umezeala"]); td = dew_point(ta, rh) if 1 <= rh <= 100 else None
        except (KeyError, TypeError, ValueError):
            td = None
        w, wd = wind(p.get("vant"))
        if d[1] in seen and seen[d[1]] <= d[0]:
            continue                                 # două puncte lângă aceeași stație: rămâne cel mai apropiat
        seen[d[1]] = d[0]
        rows[d[1]] = [w, None, ta, wd, None, td, None, None, None, MARK]
    return t.astimezone(timezone.utc), rows, miss


def last_full(store, n=40):
    """ultima oră primită de la EUMETNET la cel puțin n stații"""
    c = {}
    for rows in store.values():
        for k, r in rows.items():
            if 2 < len(r) <= 9 and r[2] is not None:  # nici buletinul, nici WIS2 (wis2.py)
                c[k] = c.get(k, 0) + 1
    return max((k for k, v in c.items() if v >= n), default="")


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "HartiMeteo/1.0 (ionutbordeianu.github.io)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def pastreaza(cale, data, stations, now):
    """Temperatura fiecărei ore din buletin, pusă deoparte pentru recuperare (evaluare.py), oricare ar fi starea EUMETNET. Fără ea, prima
       oră a fiecărei opriri se pierdea: buletinul are doar ora curentă, iar completarea pornește abia după LAG_H ore."""
    t, rows, _ = parse(data, stations)
    if len(rows) < MIN_ST or not timedelta(0) <= now - t <= timedelta(hours=3):
        return 0
    try:
        with open(cale, encoding="utf-8") as fh:
            B = json.load(fh)
    except (OSError, ValueError):
        B = {}
    lim = (now - timedelta(days=ZILE_ARHIVA)).strftime("%Y-%m-%dT%H")
    B = {h: x for h, x in B.items() if h >= lim}; B[t.strftime("%Y-%m-%dT%H")] = {s: r[2] for s, r in rows.items()}
    os.makedirs(os.path.dirname(cale), exist_ok=True)
    with open(cale + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(B, fh, separators=(",", ":"))
    os.replace(cale + ".tmp", cale)
    return len(rows)


def complete(store, stations, now=None, get=fetch, arhiva=None):
    """Adaugă în store ultima oră din buletin dacă EUMETNET e în urmă. Întoarce câte stații a completat. arhiva: fișierul în care
       se pune deoparte, la fiecare oră, temperatura din buletin; nu schimbă nimic din ce se publică."""
    now = now or datetime.now(timezone.utc)
    if arhiva:
        data = None
        try:
            data = get(); pastreaza(arhiva, data, stations, now)
        except Exception as e:
            log.warning("buletinul nu a putut fi pus deoparte (%s)", e)
        if data is not None:
            get = lambda: data
    last = last_full(store)
    if last > (now - timedelta(hours=LAG_H)).strftime("%Y-%m-%dT%H"):
        return 0                                     # EUMETNET e la zi: buletinul nici nu se cere
    t, rows, miss = parse(get(), stations)
    key = t.strftime("%Y-%m-%dT%H")
    if not timedelta(0) <= now - t <= timedelta(hours=3) or key <= last:
        log.info("buletinul ANM este de la %s UTC, nu se folosește", key); return 0
    if len(rows) < MIN_ST:
        log.warning("buletinul ANM: doar %d stații potrivite, nu se folosește", len(rows)); return 0
    n = 0
    for sid, r in rows.items():
        old = store.setdefault(sid, {}).get(key)
        if old and not from_buletin(old) and len(old) > 2 and old[2] is not None:
            continue                                 # măsurătoarea completă (EUMETNET sau WIS2) are întâietate
        store[sid][key] = r; n += 1
    log.warning("EUMETNET e oprit la %s UTC: ora %s UTC completată din buletinul ANM la %d stații (fără rafale și precipitații)%s",
                last or "–", key, n, "; nepotrivite: " + ", ".join(miss) if miss else "")
    return n
