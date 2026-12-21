# -*- coding: utf-8 -*-
"""Pagina „Inundații” (toată România): trei surse publice, fiecare cu ce are mai bun.
   1. Cotele Dunării măsurate și prognozate 7 zile: AFDJ Galați (Administrația Fluvială a Dunării de Jos),
      fluxul XML public https://afdj.ro/ro/tabel_cotele_dunarii/xml; pragurile de apărare (cota de atenție, de inundație,
      de pericol) doar unde sunt publicate oficial (vezi PRAGURI_DUNARE).
   2. Prognoza oficială GloFAS (Copernicus, sistemul global al EFAS) pentru toate punctele de raportare din România:
      nivelul de alertă, probabilitatea maximă de depășire a debitelor de 2 / 5 / 20 de ani, tendința, vârful și
      hidrograful oficial, exact cum le publică Copernicus (serviciul WMS public GloFAS, fără prelucrări proprii).
      EFAS (rețeaua europeană) dă prognozele în timp real doar autorităților partenere; public, după 30 de zile.
   3. Avertizările și buletinele hidrologice INHGA (Institutul Național de Hidrologie și Gospodărire a Apelor,
      www.hidro.ro): ultimele atenționări / avertizări, cu intervalul lor, și stațiile peste cotele de apărare din
      buletinul zilnic."""
import os
import re
import sys
import json
import math
import time
import html
import logging
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(HERE, "inundatii")
log = logging.getLogger("inundatii")
UA = {"User-Agent": "HartiMeteo-Inundatii/1.0 (pagina publica de informare, Galati)"}
CENTER = (45.4353, 28.0080)
RADIUS_KM = 250.0

# pragurile de apărare (cm la mira stației), doar din surse oficiale:
#  Galați: Planul de analiză și acoperire a riscurilor al județului Galați, HCJ Galați nr. 28/26.02.2014 (tabelul stațiilor
#          hidrometrice: Dunărea la Galați CA 560, CI 600, CP 700);
#  Isaccea, Tulcea: „Tabel stații hidrometrice din bazinul hidrografic Dunăre-Litoral, județul Tulcea”, SGA Tulcea,
#          publicat de Prefectura Tulcea (2022): Isaccea 380 / 508 / 520, Tulcea 320 / 410 / 440;
#  Brăila: cota de atenție 560 și cota de inundație 610, comunicate de ISU Brăila și Căpitănia Portului Brăila;
#          cota de pericol nu am găsit-o publicată oficial, deci lipsește.
PRAGURI_DUNARE = {
    "Galati": {"ca": 560, "ci": 600, "cp": 700, "sursa": "PAAR județul Galați (HCJ 28/2014)"},
    "Braila": {"ca": 560, "ci": 610, "cp": None, "sursa": "ISU Brăila / Căpitănia Portului Brăila"},
    "Isaccea": {"ca": 380, "ci": 508, "cp": 520, "sursa": "SGA Tulcea (Prefectura Tulcea, 2022)"},
    "Tulcea": {"ca": 320, "ci": 410, "cp": 440, "sursa": "SGA Tulcea (Prefectura Tulcea, 2022)"},
}
NUME = {"Galati": "Galați", "Braila": "Brăila", "Harsova": "Hârșova", "Cernavoda": "Cernavodă", "Calarasi": "Călărași",
        "Oltenita": "Oltenița", "Turnu Magurele": "Turnu Măgurele", "Bazias": "Baziaș", "Orsova": "Orșova"}

# punctele de raportare GloFAS: găsite automat pe toată România (vezi descopera_puncte); lista de mai jos e doar rezerva
# pentru cazul în care căutarea nu merge (punctele din jurul Galațiului, identificate după codul stației G…)
PUNCTE_REZERVA = [
    ("G0578", "Lungoci", "Siret", "România", 45.5559, 27.5122),
    ("G0529", "Drăgești", "Siret", "România", 46.7258, 26.9461),
    ("G1835", "lângă Stănilești (46,66° N)", "Prut", "România", 46.664, 28.215),
    ("G0591", "Ceatal Izmail", "Dunărea", "România", 45.2167, 28.7167),
    ("G0615", "Hârșova", "Dunărea", "România", 44.6833, 27.945),
    ("G0627", "Silistra", "Dunărea", "România", 44.13, 27.26),
    ("G0632", "Ruse", "Dunărea", "România", 43.86, 25.95),
]
GLOFAS_WMS = "https://ows.globalfloods.eu/glofas-ows/ows.py"
GLOFAS_BBOX = (43.55, 20.15, 48.35, 29.9)          # România: lat sud, lon vest, lat nord, lon est
PUNCTE_F = os.path.join(HERE, "inundatii", "puncte_glofas.json")
PROGNOZE_F = os.path.join(HERE, "inundatii", "prognoze_glofas.json")
REDESCOPERA_ZILE = 7
RAURI = {"Danube": "Dunărea", "Maros": "Mureș", "Mures": "Mureș", "Szamos": "Someș", "Somes": "Someș", "Dniestr": "Nistru",
         "Dniester": "Nistru", "Tisza": "Tisa", "Arges": "Argeș", "Ialomita": "Ialomița", "Buzau": "Buzău", "Crisul": "Crișul",
         "Bistrita": "Bistrița", "Timis": "Timiș", "Bega": "Bega", "Barlad": "Bârlad", "Trotus": "Trotuș", "Moldova": "Moldova"}
TARI = {"Romania": "România", "Serbia": "Serbia", "Bulgaria": "Bulgaria", "Moldova, Republic of": "R. Moldova",
        "Ukraine": "Ucraina", "Hungary": "Ungaria"}
NUME_ST = {"Bazias": "Baziaș", "Harsova": "Hârșova", "Dragesti": "Drăgești", "Orsova 1971 Drobata Turnu Severin": "Orșova",
           "Tighina Bendery": "Tighina (Bender)"}
ALERTA = {"inactive": 0, "medium": 1, "high": 2, "severe": 3}

# râuri, județe și bazine din zona radarului (pentru a marca avertizările care o privesc)
ZONA = ["Dunăre", "Dunărea", "Siret", "Prut", "Bârlad", "Buzău", "Putna", "Trotuș", "Râmnicu Sărat", "Rm. Sărat",
        "Călmățui", "Ialomița", "Dobrogea", "Galați", "Brăila", "Tulcea", "Vrancea", "Vaslui", "Buzău", "Constanța",
        "Bacău", "Iași"]


def get(url, timeout=60, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            if i == tries - 1:
                raise
            log.info("%s: reîncerc (%s)", url, e)
            time.sleep(5 * (i + 1))


def km_from_galati(lat, lon):
    return math.hypot((lat - CENTER[0]) * 110.57, (lon - CENTER[1]) * 111.32 * math.cos(math.radians(CENTER[0])))


# ---------------- 1. Dunărea (AFDJ) ----------------
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/142.0.0.0 Safari/537.36",
           "Accept": "text/xml,application/xml,text/html;q=0.9,*/*;q=0.8", "Accept-Language": "ro-RO,ro;q=0.9,en;q=0.8"}


CRON_TITLU_AFDJ = "AFDJ cotele Dunării (orar)"
CRON_MAX_VARSTA = 3 * 3600          # răspunsul salvat de cron-job.org se folosește doar dacă are cel mult 3 ore


def _is_afdj_xml(data):
    return bool(data) and (data.lstrip()[:5] == b"<?xml" or b"<response" in data[:200])


def get_afdj_cron():
    """AFDJ refuză cererile din GitHub Actions; tabelul îl descarcă o programare din contul cron-job.org
       (titlul CRON_TITLU_AFDJ, cu răspunsurile salvate), iar aici se citește ultimul răspuns reușit prin API-ul
       cron-job.org (GET /jobs, /jobs/<id>/history, /jobs/<id>/history/<identifier>). Cheia API e secretul CRONJOB_KEY."""
    key = os.environ.get("CRONJOB_KEY", "").strip()
    if not key:
        raise RuntimeError("lipsește secretul CRONJOB_KEY (programarea AFDJ din cron-job.org nu e configurată)")
    h = {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "HartiMeteo"}

    def cj(path):
        req = urllib.request.Request("https://api.cron-job.org" + path, headers=h)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    jid = next((j["jobId"] for j in cj("/jobs").get("jobs", []) if j.get("title") == CRON_TITLU_AFDJ), None)
    if jid is None:
        raise RuntimeError("în cron-job.org nu există programarea „%s”" % CRON_TITLU_AFDJ)
    now = time.time()
    hist = sorted(cj("/jobs/%s/history" % jid).get("history", []), key=lambda x: x.get("date", 0), reverse=True)
    for it in hist:
        if now - it.get("date", 0) > CRON_MAX_VARSTA:
            break
        if it.get("status") == 1 and it.get("httpStatus") == 200:
            det = cj("/jobs/%s/history/%s" % (jid, it["identifier"])).get("jobHistoryDetails") or {}
            body = (det.get("body") or "").encode("utf-8")
            if _is_afdj_xml(body):
                log.info("AFDJ: tabel citit prin cron-job.org (descărcat la %s UTC)",
                         time.strftime("%Y-%m-%d %H:%M", time.gmtime(it["date"])))
                return body
            raise RuntimeError("cron-job.org a salvat un răspuns care nu e XML-ul AFDJ")
    last = hist[0] if hist else {}
    raise RuntimeError("cron-job.org nu are un răspuns AFDJ reușit în ultimele 3 ore (ultima stare: %s %s, HTTP %s)"
                       % (last.get("status"), last.get("statusText"), last.get("httpStatus")))


def get_afdj():
    """întâi direct; dacă AFDJ refuză (Cloudflare 403 din GitHub Actions), prin răspunsul salvat de cron-job.org"""
    try:
        return get_afdj_direct()
    except Exception as e:
        log.info("AFDJ direct: %s; încerc prin cron-job.org", e)
        return get_afdj_cron()


def get_afdj_direct():
    """site-ul AFDJ e în spatele Cloudflare, care a refuzat (403) cererile cu identificarea scriptului; se încearcă
       cu antetele unui browser obișnuit, pe ambele adrese"""
    err = None
    for url in ("https://afdj.ro/ro/tabel_cotele_dunarii/xml", "https://www.afdj.ro/ro/tabel_cotele_dunarii/xml"):
        try:
            req = urllib.request.Request(url, headers=BROWSER)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if data.lstrip()[:5] == b"<?xml" or b"<response" in data[:200]:
                return data
            err = RuntimeError("răspuns care nu e XML (probabil pagina de verificare Cloudflare)")
        except Exception as e:
            err = e
        time.sleep(3)
    raise err


def dunarea():
    raw = get_afdj()
    root = ET.fromstring(raw)
    out = []

    def val(it, tag):
        e = it.find(tag)
        if e is None:
            return None
        v = e.find("value")
        return (v.text if v is not None else e.text)

    for it in root.findall("item"):
        name = (val(it, "title") or "").strip()
        geo = val(it, "field_geolocation_demo_single") or ""
        lat = lon = None
        try:
            g = it.find("field_geolocation_demo_single")
            lat = float(g.find("lat").text); lon = float(g.find("lng").text)
        except Exception:
            m = re.search(r"(-?\d+\.\d+),\s*(-?\d+\.\d+)", geo)
            if m:
                lat, lon = float(m.group(1)), float(m.group(2))
        try:
            cota = int(float(val(it, "field_cota")))
        except Exception:
            continue
        def num(tag):
            try:
                return int(float(val(it, tag)))
            except Exception:
                return None
        tend = [num("field_tendinta_%dh" % h) for h in (24, 48, 72, 96, 120, 144, 168)]
        if all(t in (None, 0) for t in tend):
            tend = None                                   # stația nu are prognoză (toate valorile 0)
        rec = {"id": name, "nume": NUME.get(name, name), "km": num("field_km"), "cota": cota,
               "var": num("field_variatia"), "temp": val(it, "field_temperatura_masurata"),
               "data": val(it, "field_field_data_actualiz_cote"), "data_prog": val(it, "field_data_actualizare_prognoze"),
               "prog": tend, "lat": lat, "lon": lon}
        if name in PRAGURI_DUNARE:
            rec["praguri"] = PRAGURI_DUNARE[name]
        if lat is not None and km_from_galati(lat, lon) <= RADIUS_KM:
            rec["dist_km"] = round(km_from_galati(lat, lon))
            out.append(rec)
    out.sort(key=lambda r: r["km"] if r["km"] is not None else 9999)
    return out


# ---------------- 2. GloFAS oficial (Copernicus) ----------------
#   Punctele de raportare se găsesc automat pe toată România: harta punctelor (WMS GetMap, stratul RPG_U) se citește
#   ca imagine, fiecare simbol dă o poziție, iar la fiecare poziție se cere fișa punctului (GetFeatureInfo). Căutarea
#   se reface săptămânal și imediat ce serviciul GloFAS își schimbă straturile (de ex. la trecerea la GloFAS v5, care
#   adaugă mii de puncte noi, de la 150 km² de bazin în sus), deci lista urmează singură versiunea operațională.
def _tabele(page, summary):
    """tabelele HTML cu summary dat: listă de (poziție, {antet: celula HTML})"""
    out = []
    for m in re.finditer(r'(?is)<table[^>]*summary="%s"[^>]*>(.*?)</table>' % re.escape(summary), page):
        rows = re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", m.group(1))
        if len(rows) < 2:
            continue
        hdr = [_text(x) for x in re.findall(r"(?is)<th[^>]*>(.*?)</th>", rows[0])]
        val = re.findall(r"(?is)<td[^>]*>(.*?)</td>", rows[1])
        out.append((m.start(), dict(zip(hdr, val))))
    return out


def _cheie(d, *parti):
    """valoarea (text) din coloana al cărei antet conține toate fragmentele date (antetele pot varia între versiuni)"""
    for k, v in d.items():
        if all(p.lower() in k.lower() for p in parti):
            return v
    return None


def _num(x):
    try:
        return float(_text(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _gfi(lat, lon, day, d=0.02, n=5):
    url = ("%s?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetFeatureInfo&LAYERS=RPG_U&QUERY_LAYERS=RPG_U&STYLES=&CRS=EPSG:4326"
           "&BBOX=%.4f,%.4f,%.4f,%.4f&WIDTH=101&HEIGHT=101&I=50&J=50&INFO_FORMAT=text/html&FEATURE_COUNT=%d"
           "&TIME=%sT00:00:00Z" % (GLOFAS_WMS, lat - d, lon - d, lat + d, lon + d, n, day))
    return get(url, timeout=60).decode("utf-8", "replace")


def _info(d):
    """fișa punctului (tabelul „Point Information”)"""
    t = lambda *k: _text(_cheie(d, *k) or "")
    return {"id": t("station id"), "tara_en": t("country"), "bazin": t("basin"), "rau_en": t("river"),
            "statie_en": t("station name"), "point_id": t("point id"), "arie": _num(_cheie(d, "drainage area") or ""),
            "lon": _num(_cheie(d, "longitude") or ""), "lat": _num(_cheie(d, "latitude") or "")}


def glofas_semnatura():
    """straturile serviciului WMS GloFAS (se schimbă la o versiune nouă) și versiunea: în v5, straturile „GloFAS Lakes and
       Reservoirs” și „GloFAS Reservoir Impact” devin unul singur (notele de lansare ECMWF ale GloFAS v5)"""
    cap = get(GLOFAS_WMS + "?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetCapabilities", timeout=120).decode("utf-8", "replace")
    titles = sorted(set(re.findall(r"<Title>([^<]+)</Title>", cap)))
    v4 = "GloFAS Lakes and Reservoirs" in titles and "GloFAS Reservoir Impact" in titles
    import hashlib
    return hashlib.sha1("\n".join(titles).encode()).hexdigest()[:12], ("4" if v4 else "5")


def _simboluri(bb, W, day, nivel=0):
    """pozițiile simbolurilor de pe harta punctelor (lat, lon); unde simbolurile se suprapun, se mărește zona"""
    from PIL import Image
    import io
    import numpy as np
    from scipy import ndimage
    la0, lo0, la1, lo1 = bb
    H = max(50, int(round(W * (la1 - la0) / (lo1 - lo0) / math.cos(math.radians((la0 + la1) / 2)))))
    url = ("%s?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=RPG_U&STYLES=&CRS=EPSG:4326&BBOX=%.4f,%.4f,%.4f,%.4f"
           "&WIDTH=%d&HEIGHT=%d&FORMAT=image/png&TRANSPARENT=true&TIME=%sT00:00:00Z" % (GLOFAS_WMS, la0, lo0, la1, lo1, W, H, day))
    a = np.array(Image.open(io.BytesIO(get(url, timeout=120))).convert("RGBA"))
    lab, n = ndimage.label(a[..., 3] > 0)
    out = []
    for sl in ndimage.find_objects(lab):
        ys, xs = sl
        h, w = ys.stop - ys.start, xs.stop - xs.start
        cy, cx = (ys.start + ys.stop) / 2.0, (xs.start + xs.stop) / 2.0
        lat, lon = la1 - cy / H * (la1 - la0), lo0 + cx / W * (lo1 - lo0)
        if (h > 40 or w > 40) and nivel < 3:
            # mai multe simboluri lipite: aceeași zonă la o scară de 4 ori mai mare (simbolurile au mărime fixă în pixeli)
            dla = (ys.stop - ys.start) / H * (la1 - la0) / 2 + 0.02; dlo = (xs.stop - xs.start) / W * (lo1 - lo0) / 2 + 0.02
            out += _simboluri((lat - dla, lon - dlo, lat + dla, lon + dlo), 4 * max(int(w), int(h)), day, nivel + 1)
        else:
            out.append((lat, lon))
    return out


def _vrem_punct(info):
    """România (și Dunărea de la Baziaș în jos, Prutul pe toată lungimea), plus punctele din raza de 250 km a Galațiului"""
    if info["lat"] is None or info["lon"] is None:
        return False
    if info["tara_en"] == "Romania":
        return True
    if info["rau_en"] == "Danube" and info["lon"] >= 21.3:
        return True
    if info["rau_en"] == "Prut":
        return True
    return km_from_galati(info["lat"], info["lon"]) <= RADIUS_KM


def descopera_puncte(day, budget_s=240):
    t0 = time.time()
    la0, lo0, la1, lo1 = GLOFAS_BBOX
    pos = []
    for a, b in ((la0, (la0 + la1) / 2 + 0.15), ((la0 + la1) / 2 - 0.15, la1)):            # 2 × 2 plăci, cu suprapunere
        for c, d in ((lo0, (lo0 + lo1) / 2 + 0.15), ((lo0 + lo1) / 2 - 0.15, lo1)):
            pos += _simboluri((a, c, b, d), 2000, day)
    found = {}
    tried = []
    for lat, lon in pos:
        if any(abs(lat - p[0]) < 0.004 and abs(lon - p[1]) < 0.004 for p in tried):
            continue
        tried.append((lat, lon))
        if time.time() - t0 > budget_s:
            log.warning("GloFAS: căutarea punctelor s-a oprit după %d s (%d / %d poziții)", budget_s, len(tried), len(pos))
            break
        try:
            page = _gfi(lat, lon, day, d=0.05, n=10)
        except Exception as e:
            log.info("GloFAS: fișa de la %.3f, %.3f: %s", lat, lon, e)
            continue
        for _, d in _tabele(page, "Point Information"):
            inf = _info(d)
            if inf["id"] and inf["id"] not in found and _vrem_punct(inf):
                found[inf["id"]] = inf
    pts = []
    for inf in found.values():
        st = inf["statie_en"]
        rau = RAURI.get(inf["rau_en"], inf["rau_en"])
        if inf["arie"] and inf["arie"] >= 500000:       # GloFAS v5 (13.12.2026) dă râul „Ialomița” la Ceatal Izmail, bazin 807 000 km²
            rau = "Dunărea"
        if not st or st.upper() in ("NA", "N/A", "-"):
            st = "lângă %s (%s° N, %s° E)" % (rau, ("%.2f" % inf["lat"]).replace(".", ","), ("%.2f" % inf["lon"]).replace(".", ","))
        pts.append({"id": inf["id"], "statie": NUME_ST.get(st, st), "rau": rau, "tara": TARI.get(inf["tara_en"], inf["tara_en"]),
                    "bazin": RAURI.get(inf["bazin"], inf["bazin"]), "lat": inf["lat"], "lon": inf["lon"],
                    "arie_km2": inf["arie"], "point_id": inf["point_id"]})
    pts.sort(key=lambda p: (p["rau"] != "Dunărea", p["rau"], -p["lat"]))
    log.info("GloFAS: %d puncte de raportare găsite (%d simboluri, %d fișe cerute) în %.0f s", len(pts), len(pos), len(tried), time.time() - t0)
    return pts


def glofas_punct(p, day):
    """prognoza oficială a unui punct, exact cum o publică GloFAS; None dacă fișa punctului nu e pentru ziua cerută"""
    page = _gfi(p["lat"], p["lon"], day)
    infos = _tabele(page, "Point Information"); fcs = _tabele(page, "Point Forecast")
    for k, (pos, d) in enumerate(infos):
        inf = _info(d)
        if inf["id"] != p["id"] or inf["lat"] is None or abs(inf["lat"] - p["lat"]) > 0.01 or abs(inf["lon"] - p["lon"]) > 0.01:
            continue
        nxt = infos[k + 1][0] if k + 1 < len(infos) else len(page)
        fc = next((f for (fp, f) in fcs if pos < fp < nxt), None)
        if fc is None:
            return None
        t = lambda *kk: _text(_cheie(fc, *kk) or "")
        data = t("forecast date")
        if data != day:
            return None
        probs = [int(x) for x in re.findall(r"\d+", t("maximum probability"))][:3]
        mt = re.search(r'([A-Za-z]+)Arrow\.gif', _cheie(fc, "tendency") or "")
        tend = {"Rising": "în creștere", "Falling": "în scădere", "Stable": "staționar", "Steady": "staționar",
                "Constant": "staționar"}.get(mt.group(1) if mt else "", None)
        alert = t("alert level")
        peak = t("peak")
        mp = re.match(r"in (\d+)(?:\s*-\s*(\d+))? days? \(on (\d{4})-(\d{2})-(\d{2})\)", peak)
        if mp:
            n1, n2 = int(mp.group(1)), mp.group(2)
            span = ("%d–%s zile" % (n1, n2)) if n2 else ("%d %s" % (n1, "zi" if n1 == 1 else "zile"))
            peak_ro = "peste %s (pe %s.%s.%s)" % (span, mp.group(5), mp.group(4), mp.group(3))
        elif peak.lower().startswith("as currently ongoing"):
            peak_ro = "acum (cel mai mare debit e la începutul prognozei, apoi scade)"
        else:
            peak_ro = peak
        pid = inf["point_id"]
        dis = re.search(r'src="(https://ows\.globalfloods\.eu/glofas-ows/\?[^"]*%s_Dis_[^"]*\.svg)"' % re.escape(pid), page) if pid else None
        pas = t("max probability step")
        return {"point_id": pid, "data": data, "prob": probs if len(probs) == 3 else None, "alerta": alert,
                "nivel": ALERTA.get(alert.lower()), "pas_max": None if pas.lower() in ("no data", "") else pas,
                "tendinta": tend, "varf": peak_ro, "varf_en": peak, "hidrograf": html.unescape(dis.group(1)) if dis else None}
    return None


def _citeste(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def _scrie(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path + ".tmp", "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(path + ".tmp", path)


def glofas(budget_s=300):
    """prognoza oficială GloFAS pe toată România: ziua de azi (rularea de 00 UTC apare dimineața), altfel cea de ieri;
       fiecare punct se citește o singură dată pe zi (GloFAS se actualizează zilnic)"""
    t0 = time.time()
    today = datetime.now(timezone.utc).date()
    P = _citeste(PUNCTE_F) or {}
    sig = ver = None
    try:
        sig, ver = glofas_semnatura()
    except Exception as e:
        log.info("GloFAS: straturile serviciului nu au putut fi citite (%s)", e)
    vechi = not P.get("puncte") or (sig and P.get("semnatura") != sig) or \
        (datetime.now(timezone.utc) - datetime.fromisoformat(P.get("t", "2000-01-01T00:00:00+00:00"))).days >= REDESCOPERA_ZILE
    def probe(lst):
        ref = (lst or [{"id": r[0], "lat": r[4], "lon": r[5]} for r in PUNCTE_REZERVA])[0]
        for dd in (today, today - timedelta(days=1)):
            try:
                if glofas_punct(ref, dd.isoformat()) is not None:
                    return dd.isoformat()
            except Exception as e:
                log.info("GloFAS %s: %s", dd, e)
        return None
    day = probe(P.get("puncte"))
    if day is None:
        # 13.12.2026: din 09.12 GloFAS a schimbat identificatorii și pozițiile punctelor (trecerea la v5), iar punctul de
        # probă nu mai era găsit, deci prognoza rămânea blocată pe 08.12. Când proba eșuează, punctele se caută din nou.
        for dd in (today, today - timedelta(days=1)):
            try:
                pts = descopera_puncte(dd.isoformat())
            except Exception as e:
                log.warning("GloFAS: căutarea punctelor pentru %s a eșuat (%s)", dd, e)
                continue
            if len(pts) >= 5 and probe(pts):
                P = {"t": datetime.now(timezone.utc).isoformat(), "semnatura": sig, "versiune": ver, "puncte": pts}
                _scrie(PUNCTE_F, P)
                day = probe(pts); vechi = False
                log.info("GloFAS: lista punctelor refăcută (%d puncte, identificatori noi)", len(pts))
                break
    if day is None:
        raise RuntimeError("prognoza GloFAS nu e disponibilă pentru azi sau ieri")
    if vechi:
        try:
            pts = descopera_puncte(day)
            if len(pts) >= max(5, int(0.5 * len(P.get("puncte") or []))):     # o căutare eșuată nu șterge lista bună
                P = {"t": datetime.now(timezone.utc).isoformat(), "semnatura": sig, "versiune": ver, "puncte": pts}
                _scrie(PUNCTE_F, P)
        except Exception as e:
            log.warning("GloFAS: căutarea punctelor a eșuat (%s); rămâne lista veche", e)
    pts = P.get("puncte") or [{"id": r[0], "statie": r[1], "rau": r[2], "tara": r[3], "lat": r[4], "lon": r[5]} for r in PUNCTE_REZERVA]
    F = _citeste(PROGNOZE_F) or {}
    if F.get("zi") != day:
        F = {"zi": day, "p": {}}
    for p in pts:
        if p["id"] in F["p"]:
            continue
        if time.time() - t0 > budget_s:
            log.warning("GloFAS: timpul s-a terminat; restul punctelor la rularea următoare")
            break
        try:
            info = glofas_punct(p, day)
        except Exception as e:
            log.info("GloFAS %s: %s", p["id"], e)
            info = None
        if info is not None:
            F["p"][p["id"]] = info
    _scrie(PROGNOZE_F, F)
    out = []
    for p in pts:
        info = F["p"].get(p["id"])
        out.append({**{k: p.get(k) for k in ("id", "statie", "rau", "tara", "bazin", "lat", "lon", "arie_km2")},
                    "tara": tara_punct(p),
                    "dist_km": round(km_from_galati(p["lat"], p["lon"])), **(info or {"eroare": True})})
    return {"zi": day, "puncte": out, "versiune": P.get("versiune") or ver, "cautare": P.get("t"),
            "n_citite": sum(1 for p in out if not p.get("eroare"))}


# țara punctului GloFAS din poziție, nu din fișa GloFAS (21.12.2026: fișele dădeau „Namibia” pentru punctele din
# R. Moldova, „Ucraina” la Isaccea, „Serbia” la Orșova, „Bulgaria” la Bechet și Turnu Măgurele). Pe Dunărea de graniță
# punctul stă pe firul apei, deci contează malul stației: localitățile de pe malul românesc sunt date mai jos.
MAL_RO = {"BAZIAS", "MOLDOVA VECHE", "ORSOVA", "DROBETA", "TURNU SEVERIN", "GRUIA", "CALAFAT", "BECHET", "CORABIA",
          "TURNU MAGURELE", "ZIMNICEA", "GIURGIU", "OLTENITA", "CALARASI", "CERNAVODA", "HARSOVA", "BRAILA", "GALATI",
          "ISACCEA", "TULCEA", "SULINA", "CEATAL", "DRAGESTI"}
MAL_ALT = {"LOM": "Bulgaria", "SVISTOV": "Bulgaria", "RUSE": "Bulgaria", "SILISTRA": "Bulgaria", "VIDIN": "Bulgaria",
           "RENI": "Ucraina", "IZMAYIL": "Ucraina", "IZMAIL": "Ucraina", "KILIYA": "Ucraina", "KILIA": "Ucraina",
           "BANATSKA PALANKA": "Serbia", "GRADISTE": "Serbia", "PRAHOVO": "Serbia"}
_RO_INELE = None


def _in_ro(lat, lon):
    global _RO_INELE
    if _RO_INELE is None:
        # conturul României (din romania_contur.json; .npy pentru că programul de urcare nu urcă fișiere .json)
        try:
            import numpy as _np
            _RO_INELE = [_np.load(os.path.join(HERE, "romania_contur_inel.npy")).tolist()]
        except Exception as e:
            log.warning("conturul României lipsește (%s): țara se ia doar după numele stației", e)
            _RO_INELE = []
    inside = False
    for ring in _RO_INELE:
        n = len(ring)
        for i in range(n):
            x1, y1 = ring[i]; x2, y2 = ring[(i + 1) % n]
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def tara_punct(p):
    import unicodedata
    nm = unicodedata.normalize("NFKD", str(p.get("statie") or "")).encode("ascii", "ignore").decode().upper()
    import re
    words = " %s " % re.sub(r"[^A-Z]+", " ", nm)                # cuvinte întregi: „Reni” nu e în „Coșereni”
    if any(" %s " % k in words for k in MAL_RO):
        return "România"
    for k, v in MAL_ALT.items():
        if " %s " % k in words:
            return v
    lat, lon = p.get("lat"), p.get("lon")
    if lat is None or lon is None:
        return p.get("tara")
    if _in_ro(lat, lon):
        return "România"
    if 45.4 <= lat <= 48.5 and 26.6 <= lon <= 30.2:          # la est de Prut: Republica Moldova
        return "R. Moldova"
    if lat >= 48.0 or (lon >= 28.2 and lat < 45.6):          # nordul Bucovinei / sudul Basarabiei: Ucraina
        return "Ucraina"
    return p.get("tara")


# ---------------- 3. INHGA ----------------
def _text(fragment):
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", fragment)
    s = re.sub(r"(?i)<sup>\s*3\s*</sup>", "³", s).replace("<sup>2</sup>", "²")
    s = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</tr>|</li>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r" ([,.;:)])", r"\1", s).replace("( ", "(")
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def _links(page, kind):
    return list(dict.fromkeys(re.findall(r'href="(https://www\.hidro\.ro/%s/[^"#]+)"' % kind, page)))


def _article(url):
    """(titlul, textul, imaginile) articolului; titlul și autorul ascunși din antet se scot din text"""
    page = get(url).decode("utf-8", "replace")
    m = re.search(r'(?is)<div class="page-content">(.*?)</article>', page) or re.search(r"(?is)<article.*?</article>", page)
    body = m.group(1) if m and m.groups() else (m.group(0) if m else page)
    mt = re.search(r'(?is)<span class="entry-title"[^>]*>(.*?)</span>', body)
    title = _text(mt.group(1)) if mt else ""
    body = re.sub(r'(?is)<span class="(entry-title|updated)"[^>]*>.*?</span>', " ", body)
    body = re.sub(r'(?is)<span class="vcard"[^>]*>.*?</span>\s*</span>', " ", body)
    imgs = re.findall(r'(https://www\.hidro\.ro/wp-content/uploads/[^"\s]+?\.(?:png|jpg|jpeg))', body)
    return title, _text(body), list(dict.fromkeys(imgs))


def _dt(s):
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})\s*ora\s*(\d{1,2})[:.](\d{2})", s)
    if not m:
        return None
    d, mo, y, h, mi = map(int, m.groups())
    try:
        from zoneinfo import ZoneInfo
        return datetime(y, mo, d, h % 24, mi, tzinfo=ZoneInfo("Europe/Bucharest")) + timedelta(days=1 if h == 24 else 0)
    except Exception:
        return None


def avertizari(now):
    out = []
    for kind, label in (("avertizare-hidrologica", "hidrologică"), ("avertizare-hidrologica-imediata", "fenomene imediate")):
        page = get("https://www.hidro.ro/warning_type/%s/" % kind).decode("utf-8", "replace")
        for url in _links(page, "warning")[:3]:
            try:
                title0, txt, imgs = _article(url)
            except Exception as e:
                log.info("avertizare %s: %s", url, e)
                continue
            cut = re.search(r"Direc[țţ]ie emitent", txt)
            txt = txt[:cut.start()] if cut else txt            # legenda codurilor (de la sfârșit) nu intră în analiză
            title = title0 or next((l.strip() for l in txt.split("\n") if re.match(r"(?i)\s*(ATEN|AVERTIZ|INFORMARE)", l)), url.rsplit("/", 2)[-2])
            m = re.search(r"(?is)MOMENTUL PRODUCERII FENOMENELOR VIZATE:\s*(.*?)\n", txt + "\n")
            interval = m.group(1).strip() if m else ""
            m2 = re.search(r"(?is)Data:\s*(.+?)\n", txt[txt.find("MOMENTUL"):] + "\n") if "MOMENTUL" in txt else None
            if m2:
                interval = m2.group(1).strip()
            ts = re.findall(r"\d{2}\.\d{2}\.\d{4}\s*ora\s*\d{1,2}[:.]\d{2}", interval)
            t0 = _dt(ts[0]) if ts else None; t1 = _dt(ts[-1]) if len(ts) > 1 else None
            mb = re.search(r"(?is)BAZINELE HIDROGRAFICE VIZATE:\s*(.*?)\n", txt + "\n")
            coduri = sorted(set(re.findall(r"COD (GALBEN|PORTOCALIU|ROȘU|ROŞU)", txt)), key=["GALBEN", "PORTOCALIU", "ROȘU", "ROŞU"].index)
            mfen = re.search(r"(?is)FENOMENELE VIZATE:\s*(.*?)\n", txt + "\n")
            zona = sorted({z for z in ZONA if re.search(r"\b%s\b" % re.escape(z), txt)})
            # textul codurilor: paragrafele care încep cu „COD …” și intervalul / râurile de după ele
            parts = re.findall(r"(?s)(COD (?:GALBEN|PORTOCALIU|ROȘU|ROŞU)\s*\n?\s*.*?)(?=\n\s*COD |\n\s*Harta|\n\s*Se menționează|\Z)", txt)
            out.append({"tip": label, "titlu": title, "url": url, "interval": interval,
                        "t0": t0.isoformat() if t0 else None, "t1": t1.isoformat() if t1 else None,
                        "activa": bool(t1 and t1 >= now), "bazine": mb.group(1).strip() if mb else "",
                        "fenomene": mfen.group(1).strip() if mfen else "", "coduri": [c.replace("ROŞU", "ROȘU") for c in coduri],
                        "detalii": [re.sub(r"\s+", " ", p).strip()[:1500] for p in parts][:4],
                        "zona": zona, "harta": imgs[0] if imgs else None})
    out.sort(key=lambda a: a["t0"] or "", reverse=True)
    return out


def buletin():
    page = get("https://www.hidro.ro/bulletin_type/buletin-hidrologic-informativ/").decode("utf-8", "replace")
    links = _links(page, "bulletin")
    if not links:
        return None
    title, txt, _ = _article(links[0])
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    peste = [l for l in lines if re.search(r"(?i)peste\s+COTA|COTEI DE|cota de (atenție|inundație|pericol)", l)]
    return {"url": links[0], "titlu": title, "text": lines[:40], "peste_cote": peste}


def write(meta):
    os.makedirs(OUTD, exist_ok=True)
    tmp = os.path.join(OUTD, "index.js.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("window.INUND=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    os.replace(tmp, os.path.join(OUTD, "index.js"))


# ---------------- alerta pe telefon (ntfy) pentru râurile din jurul Galațiului (20.12.2026) ----------------
# Pragul: probabilitatea GloFAS (oficială, din ansamblul ECMWF) ca debitul să depășească pe cel care revine o dată la
# 5 ani să fie ≥ GA_P_ON % într-un punct de raportare aflat la cel mult GA_KM km de Galați (Dunărea la Galați, Brăila,
# Reni, Isaccea; Siretul și Prutul inferior). Fără mesaje repetate: se trimite la intrarea unui punct în alertă sau la
# creșterea nivelului (5 → 20 de ani), și „încheiat” când toate punctele au coborât sub GA_P_OFF % (histerezis).
GA_CENTER, GA_KM, GA_P_ON, GA_P_OFF = (45.435, 28.008), 80.0, 50, 30
GA_ST = os.path.join(OUTD, "alerta_glofas.json")
GA_PAGE = "https://ionutbordeianu.github.io/harti-observatii/inundatii.html"


def _km(a, b):
    import math
    p = math.pi / 180
    return 6371.0 * 2 * math.asin(math.sqrt(math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2))


def glofas_alerta(gf, now):
    topic = (os.environ.get("NTFY_TOPIC") or "").strip()
    pts = [p for p in (gf.get("puncte") or []) if p.get("prob") and p.get("lat") is not None
           and _km(GA_CENTER, (p["lat"], p["lon"])) <= GA_KM]
    try:
        last = json.load(open(GA_ST, encoding="utf-8"))
    except Exception:
        last = {"activ": {}}
    if not pts:
        return
    act = {}
    for p in pts:
        p5, p20 = p["prob"][1], p["prob"][2]
        lvl = 2 if p20 >= GA_P_ON else (1 if p5 >= GA_P_ON else 0)
        prev = last["activ"].get(p["point_id"], 0)
        if lvl == 0 and prev and p5 >= GA_P_OFF:            # histerezis: rămâne în alertă până coboară sub GA_P_OFF
            lvl = prev
        if lvl:
            act[p["point_id"]] = lvl
    # un punct aflat în alertă dar fără date acum (probabilitate lipsă / punct negăsit) rămâne în alertă: lipsa datelor
    # nu înseamnă că riscul a trecut (auditul din 21.12.2026)
    have = {p["point_id"] for p in pts}
    lipsa = [pid for pid in last["activ"] if pid not in have]
    for pid in lipsa:
        act[pid] = last["activ"][pid]
    if lipsa:
        log.warning("alertă GloFAS: %d puncte aflate în alertă nu au date acum; alerta rămâne activă", len(lipsa))
    noi = [p for p in pts if act.get(p["point_id"], 0) > last["activ"].get(p["point_id"], 0)]
    gata = bool(last["activ"]) and not act
    st = {"activ": act, "t": now.isoformat(), "zi": gf.get("zi")}
    if (noi or gata) and topic:
        if noi:
            title = "Râuri, zona Galați: risc de viitură (GloFAS)"
            lines = ["%s la %s: probabilitate %d %% pentru debitul de 5 ani, %d %% pentru 20 de ani%s." % (
                p.get("rau", "?"), p.get("statie", "?"), p["prob"][1], p["prob"][2],
                (", vârf %s" % p["varf"]) if p.get("varf") else "") for p in noi]
            lines.append("Prognoza oficială GloFAS (Copernicus) din %s; verifică buletinul INHGA." % gf.get("zi", "?"))
            pr, tags = 4, ["ocean"]
        else:
            title = "Râuri, zona Galați: riscul de viitură a trecut (GloFAS)"
            lines = ["Niciun punct GloFAS din jurul Galațiului nu mai depășește %d %% pentru debitul de 5 ani." % GA_P_OFF]
            pr, tags = 3, ["white_check_mark"]
        import urllib.request
        body = json.dumps({"topic": topic, "title": title, "message": "\n".join(lines), "priority": pr, "tags": tags,
                           "click": GA_PAGE}).encode("utf-8")
        req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json",
                                                                            "User-Agent": "HartiMeteo-Inundatii/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
        log.info("alertă GloFAS trimisă: %s", title)
    json.dump(st, open(GA_ST, "w", encoding="utf-8"))


# ---------------- verificarea GloFAS cu debitul măsurat la Baziaș (20.12.2026) ----------------
# Singurul debit măsurat publicat zilnic de INHGA (buletinul de la ora 07, „secțiunea Baziaș … valoarea de N m³/s”),
# la intrarea Dunării în țară. Comparat cu debitul GloFAS al celulei Dunării de la Baziaș (Open-Meteo, Flood API,
# GloFAS v4; celula găsită pe 20.12.2026 ca cea mai apropiată cu debit ≥ 60 % din maximul vecinătății): buletinul din
# ziua D descrie intervalul D−1 07:00 → D 07:00, deci se compară cu media GloFAS a zilei D−1. Scoruri pe ultimele
# VB_ZILE zile: abaterea medie, eroarea medie absolută, corelația și eficiența Nash–Sutcliffe (Nash & Sutcliffe 1970).
VB_CELL, VB_ZILE = (44.825, 21.325), 90
VB_F = os.path.join(OUTD, "baz_masurat.json")
VB_RE = re.compile(r"Bazia[șş]\)[\s\S]{0,220}?valoarea de\s*(\d[\d\s.]*)\s*m", re.I)


def _vb_val(txt):
    m = VB_RE.search(txt or "")
    return int(re.sub(r"[\s.]", "", m.group(1))) if m else None


def verif_baz(now, bul, budget_s=60):        # rularea are 7 min (cloud_obs.py), GloFAS folosește până la 5; restul zilelor lipsă se completează la rulările următoare
    t0 = time.time()
    try:
        obs = json.load(open(VB_F, encoding="utf-8"))
    except Exception:
        obs = {}
    if bul and bul.get("titlu"):
        md = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", bul["titlu"])
        v = _vb_val("\n".join(bul.get("text") or []))
        if md and v:
            obs["%s-%s-%s" % (md.group(3), md.group(2), md.group(1))] = v
    # completarea zilelor lipsă din ultimele VB_ZILE (prima dată: toate; apoi doar ce lipsește), cu limită de timp
    for k in range(1, VB_ZILE + 1):
        d = (now - timedelta(days=k)).date()
        key = d.isoformat()
        if key in obs or time.time() - t0 > budget_s:
            continue
        url = "https://www.hidro.ro/bulletin/situatia-hidrologica-pe-rauri-si-dunare-in-data-de-%s-ora-07-00/" % d.strftime("%d-%m-%Y")
        try:
            obs[key] = _vb_val(_article(url)[1])
        except Exception:
            obs[key] = None
    lim = (now - timedelta(days=VB_ZILE + 5)).date().isoformat()
    obs = {k: v for k, v in obs.items() if k >= lim}
    json.dump(obs, open(VB_F, "w", encoding="utf-8"))
    days = sorted(k for k, v in obs.items() if v)
    if len(days) < 10:
        return {"n": len(days), "motiv": "prea puține buletine cu debitul de la Baziaș"}
    start = (datetime.fromisoformat(days[0]) - timedelta(days=1)).date().isoformat()
    url = ("https://flood-api.open-meteo.com/v1/flood?latitude=%.3f&longitude=%.3f&daily=river_discharge&start_date=%s&end_date=%s"
           % (VB_CELL[0], VB_CELL[1], start, now.date().isoformat()))
    j = json.loads(get(url, timeout=60))
    G = {t: q for t, q in zip(j["daily"]["time"], j["daily"]["river_discharge"]) if q is not None}
    rows = []
    for k in days:
        kp = (datetime.fromisoformat(k) - timedelta(days=1)).date().isoformat()
        if kp in G:
            rows.append([k, obs[k], round(G[kp])])
    n = len(rows)
    if n < 10:
        return {"n": n, "motiv": "prea puține zile comune"}
    o = [r[1] for r in rows]; g = [r[2] for r in rows]
    mo, mg = sum(o) / n, sum(g) / n
    sxy = sum((a - mo) * (b - mg) for a, b in zip(o, g)); sxx = sum((a - mo) ** 2 for a in o); syy = sum((b - mg) ** 2 for b in g)
    bias = mg - mo; mae = sum(abs(b - a) for a, b in zip(o, g)) / n
    return {"n": n, "de_la": rows[0][0], "pana_la": rows[-1][0], "obs_med": round(mo), "glofas_med": round(mg),
            "abatere": round(bias), "abatere_pct": round(100 * bias / mo, 1), "eroare": round(mae), "eroare_pct": round(100 * mae / mo, 1),
            "r": round(sxy / math.sqrt(sxx * syy), 3) if sxx > 0 and syy > 0 else None,
            "nse": round(1 - sum((b - a) ** 2 for a, b in zip(o, g)) / sxx, 3) if sxx > 0 else None,
            "ultimele": rows[-10:], "celula": VB_CELL,
            "sursa": "INHGA (buletinul zilnic, debitul la Baziaș) · GloFAS v4 prin Open-Meteo Flood API"}


def main():
    now = datetime.now(timezone.utc)
    try:
        old = json.loads(open(os.path.join(OUTD, "index.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
    except Exception:
        old = {}
    meta = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "erori": {}}
    for key, fn in (("glofas", glofas), ("avertizari", lambda: avertizari(now)), ("buletin", buletin)):
        try:
            meta[key] = fn()
            meta[key + "_t"] = meta["updated"]
        except Exception as e:
            log.warning("%s: %s", key, e)
            meta["erori"][key] = str(e)[:200]
            if key in old:                                   # păstrez ultimele date bune, cu ora lor
                meta[key] = old[key]; meta[key + "_t"] = old.get(key + "_t")
    try:
        meta["verif_baz"] = verif_baz(now, meta.get("buletin"))
    except Exception as e:
        log.warning("verificarea GloFAS la Baziaș: %s", e)
        if "verif_baz" in old:
            meta["verif_baz"] = old["verif_baz"]
    write(meta)
    try:
        glofas_alerta(meta.get("glofas") or {}, now)
    except Exception as e:
        log.warning("alerta GloFAS: %s", e)
    log.info("inundații: GloFAS %d puncte, avertizări %d, erori %s",
             len((meta.get("glofas") or {}).get("puncte") or []), len(meta.get("avertizari") or []), list(meta["erori"]) or "—")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "inundatii.log"), encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])
    main()
