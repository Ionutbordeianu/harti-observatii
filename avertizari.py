# -*- coding: utf-8 -*-
"""Avertizările meteo oficiale ANM, pentru aplicația de telefon.

ANM (autoritatea de avertizare a României în registrul OMM, WMO Register of Alerting Authorities) își publică
avertizările în formatul standard CAP 1.2 (Common Alerting Protocol) prin MeteoAlarm (EUMETNET). Fluxul nu poate fi
citit direct din pagină (nu permite cereri din alte site-uri), așa că rularea din cloud îl citește și scrie
radar/avertizari.js, publicat odată cu pagina radar.

Se păstrează doar avertizările în vigoare sau viitoare (expires > acum), de cel puțin cod galben (awareness_level ≥ 2;
nivelul 1 = verde = fără avertizare), textul în limba română, județele (NUTS3) și intervalul. Mesajele care au fost
actualizate sau anulate (referite în câmpul „references” al unui mesaj mai nou) se elimină."""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://feeds.meteoalarm.org/api/v1/warnings/feeds-romania"
OUT = os.path.join(HERE, "radar", "avertizari.js")
TIP = {"wind": "vânt puternic", "snow-ice": "ninsoare / polei", "thunderstorm": "furtuni", "fog": "ceață",
       "high-temperature": "caniculă", "low-temperature": "ger", "coastalevent": "fenomene costiere",
       "forest-fire": "incendii de vegetație", "avalanches": "avalanșe", "rain": "ploi", "flooding": "inundații",
       "rain-flood": "ploi și inundații"}
COD = {2: "galben", 3: "portocaliu", 4: "roșu"}


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def main():
    now = datetime.now(timezone.utc)
    req = urllib.request.Request(URL, headers={"User-Agent": "HartiMeteo/2.0 (aplicatie)"})
    data = json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8"))
    if not isinstance(data.get("warnings"), list):
        raise ValueError("Format MeteoAlarm necunoscut")
    alerts = [w["alert"] for w in data["warnings"]]
    if any(not a.get("status") for a in alerts):
        raise ValueError("Mesaj CAP fără stare")
    replaced = set()
    for a in alerts:
        for ref in str(a.get("references") or "").split():
            parts = ref.split(",")
            if len(parts) >= 2:
                replaced.add(parts[1])
    out = []
    for a in alerts:
        if a.get("status") != "Actual" or a.get("msgType") == "Cancel" or a.get("identifier") in replaced:
            continue
        infos = a.get("info") or []
        info = next((i for i in infos if str(i.get("language", "")).lower().startswith("ro")), infos[0] if infos else None)
        if not info:
            raise ValueError("Mesaj CAP fără informații")
        par = {p.get("valueName"): str(p.get("value", "")) for p in info.get("parameter") or []}
        try:
            lvl = int(par["awareness_level"].split(";")[0])
        except ValueError as exc:
            raise ValueError("Nivel CAP invalid") from exc
        if lvl < 2:
            continue
        typ = par.get("awareness_type", "").split(";")[-1].strip()
        try:
            onset = ts(info.get("onset") or info.get("effective")); exp = ts(info["expires"])
        except Exception as exc:
            raise ValueError("Interval CAP invalid") from exc
        if exp <= now:
            continue
        areas = [ar.get("areaDesc") for ar in info.get("area") or [] if ar.get("areaDesc")]
        out.append({"id": a.get("identifier"), "lvl": lvl, "cod": COD.get(lvl, str(lvl)), "tip": TIP.get(typ, typ), "t": typ,
                    "de": onset.strftime("%Y-%m-%dT%H:%M:%SZ"), "pana": exp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "emis": ts(a.get("sent")).strftime("%Y-%m-%dT%H:%M:%SZ") if a.get("sent") else None,
                    "titlu": (info.get("headline") or "").strip(), "text": (info.get("description") or "").strip(),
                    "instr": (info.get("instruction") or "").strip(), "jud": areas})
    out.sort(key=lambda w: (-w["lvl"], w["de"]))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("window.AVERT=" + json.dumps({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sursa": "ANM prin MeteoAlarm (CAP)",
                                                "w": out}, ensure_ascii=False, separators=(",", ":")) + ";\n")
    os.replace(tmp, OUT)
    print("avertizări ANM în vigoare sau viitoare (cel puțin cod galben): %d din %d mesaje" % (len(out), len(alerts)))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:                 # fluxul indisponibil: rămâne fișierul anterior (aplicația arată ora lui)
        print("avertizările nu pot fi citite acum: %s" % e)
        sys.exit(1)
