"""Semnalul din sondajul aerologic de la București–Băneasa (WMO 15420), pentru pagina Drumuri Galați (19.12.2026).

Ce face, la fiecare rulare a drumuri.py:
  1. citește ultimul sondaj disponibil (00 sau 12 UTC) de la Universitatea Wyoming (weather.uwyo.edu, aceeași sursă
     folosită la verificarea din 19.12.2026: 37 de sondaje 1–19.12);
  2. caută în primii 3 km stratul cald (T > 0 °C) aflat deasupra unui strat rece (T ≤ 0 °C) de lângă sol — profilul
     clasic al ploii care îngheață / lapoviței (Bourgouin 2000, Wea. Forecasting 15; metoda ariilor: energia stratului
     cald, în J/kg, decide dacă fulgii se topesc);
  3. compară cu profilul ICON (Open-Meteo, aceeași oră și același punct, nivelurile de presiune 1000…700 hPa):
     la verificarea din 1–19.12, ICON a prins 7 din 9 astfel de situații și le-a ratat pe cele cu sol puțin sub 0 °C
     (10.12 și 16.12, 00 UTC).
Scrie drumuri/sondaj.js (window.SONDAJ). Doar informare: nu schimbă calculul stării drumurilor.
"""
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.request import Request, urlopen

ST_ID, ST_LAT, ST_LON, ST_NAME = "15420", 44.50, 26.13, "București–Băneasa"
UA = {"User-Agent": "HartiMeteo-Drumuri/1.0 (pagina publica de informare, Galati)"}
ZMAX = 3000.0            # m deasupra mării: stratul cald căutat sub această înălțime
G, CP = 9.80665, 1004.0
ICON_LEV = (1000, 975, 950, 925, 900, 850, 800, 700)


def _get(url, timeout=40):
    with urlopen(Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def parse_wyoming(html):
    """rândurile (p hPa, z m, T °C) din tabelul TEXT:LIST; [] dacă nu există sondaj"""
    m = re.search(r"<pre[^>]*>(.*?)</pre>", html, re.S | re.I)      # pagina folosește <PRE> (majuscule)
    if not m:
        return []
    rows = []
    for line in unescape(m.group(1)).splitlines():
        a = line.split()
        if len(a) < 3:
            continue
        try:
            p, z, t = float(a[0]), float(a[1]), float(a[2])
        except ValueError:
            continue
        if p > 100 and len(line) >= 21 and line[14:21].strip():     # coloana TEMP completată
            rows.append((p, z, t))
    return rows


def analyse(prof):
    """prof: listă (z m, T °C, p hPa) crescător în z. Întoarce izoterma de 0 °C (cea mai înaltă trecere sub 5 km),
       T la sol, și stratul cald ridicat (bază, vârf, Tmax, energia pozitivă J/kg) dacă există sub ZMAX"""
    prof = sorted(prof)
    if len(prof) < 3:
        return None
    z0 = None
    for (z1, t1, _), (z2, t2, _) in zip(prof, prof[1:]):
        if z2 > 5000:
            break
        if t1 >= 0 > t2:
            z0 = z1 + (z2 - z1) * t1 / (t1 - t2)
    cold_below = False; warm = None
    for k, (z, t, p) in enumerate(prof):
        if z > ZMAX:
            break
        if t <= 0:
            if warm is not None:
                break
            cold_below = True
        elif cold_below:
            if warm is None:
                warm = {"baza": z, "varf": z, "tmax": t, "e": 0.0}
            warm["varf"] = z; warm["tmax"] = max(warm["tmax"], t)
            # energia pozitivă a stratului (metoda ariilor, Bourgouin 2000): cp · ΔT · ln(p1/p2) pe intervale
            if k > 0:
                zp, tp, pp = prof[k - 1]
                tm = max((t + max(tp, 0.0)) / 2.0, 0.0)
                warm["e"] += CP * tm * math.log(pp / p) if pp > p else 0.0
    if warm is not None:
        warm = {k: (round(v, 1) if k in ("tmax", "e") else int(round(v))) for k, v in warm.items()}
    return {"z0": None if z0 is None else int(round(z0)), "tsol": round(prof[0][1], 1), "cald": warm}


def latest_sounding(now):
    """ultimul sondaj publicat (încearcă 12/00 UTC de azi și ieri); adresa wsgi a Universității Wyoming. Întoarce (moment, rânduri, motivele eșecurilor)"""
    base = now.replace(minute=0, second=0, microsecond=0)
    base -= timedelta(hours=base.hour % 12)
    why = []
    for k in range(4):
        t = base - timedelta(hours=12 * k)
        urls = ("https://weather.uwyo.edu/wsgi/sounding?datetime=%s&id=%s&type=TEXT:LIST"
                % (t.strftime("%Y-%m-%d%%20%H:%M:%S"), ST_ID),)
        for url in urls:
            try:
                html = _get(url)
                rows = parse_wyoming(html)
                if len(rows) >= 10:
                    return t, rows, why
                why.append("%s %s: %d rânduri (%d octeți)" % (t.strftime("%d.%m %HZ"), url.split("/")[3], len(rows), len(html)))
            except Exception as e:
                why.append("%s %s: %s" % (t.strftime("%d.%m %HZ"), url.split("/")[3], str(e)[:80]))
    return None, [], why


def icon_profile(t):
    """profilul ICON la ora t (Open-Meteo, cel mai bun model ICON pentru punct): (z, T, p) pe nivelurile de presiune
       de deasupra solului, plus T la 2 m la altitudinea stației"""
    h = ["temperature_2m", "surface_pressure"] + ["temperature_%dhPa" % L for L in ICON_LEV] + \
        ["geopotential_height_%dhPa" % L for L in ICON_LEV]
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%.2f&longitude=%.2f&hourly=%s&models=icon_seamless"
           "&past_days=2&forecast_days=1&timezone=GMT" % (ST_LAT, ST_LON, ",".join(h)))
    j = json.loads(_get(url))
    H = j["hourly"]; key = t.strftime("%Y-%m-%dT%H:00")
    if key not in H["time"]:
        return None
    i = H["time"].index(key)
    zs = float(j.get("elevation", 91.0)); ps = H["surface_pressure"][i]
    prof = [(zs + 2, H["temperature_2m"][i], ps)]
    for L in ICON_LEV:
        z, T = H["geopotential_height_%dhPa" % L][i], H["temperature_%dhPa" % L][i]
        if z is None or T is None or ps is None or L >= ps:
            continue
        prof.append((z, T, float(L)))
    return prof


def build(now=None):
    now = now or datetime.now(timezone.utc)
    t, rows, why = latest_sounding(now)
    if t is None:
        return {"ok": False, "motiv": "sondajul de la %s nu este disponibil acum" % ST_NAME, "detalii": why[:8]}
    obs = analyse([(z, T, p) for p, z, T in rows])
    out = {"ok": True, "statie": ST_NAME, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "obs": obs, "model": None,
           "sursa": "Universitatea Wyoming (sondaj); ICON prin Open-Meteo (model)"}
    try:
        mp = icon_profile(t)
        out["model"] = analyse(mp) if mp else None
    except Exception as e:
        out["model_err"] = str(e)[:120]
    o, m = obs, out["model"]
    if o and o["cald"]:
        if m is not None and not m["cald"]:
            out["semnal"] = 2      # strat cald măsurat, modelul nu îl are: risc de polei subestimat
        else:
            out["semnal"] = 1      # strat cald măsurat, și modelul îl are
    else:
        out["semnal"] = 0
    return out


def write(outd, put=None):
    rec = build()
    rec["actualizat"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    tmp = os.path.join(outd, "sondaj.js.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("window.SONDAJ=" + json.dumps(rec, ensure_ascii=False) + ";\n")
    dst = os.path.join(outd, "sondaj.js")
    (put or os.replace)(tmp, dst)
    return rec


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1))
