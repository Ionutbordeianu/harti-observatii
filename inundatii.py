# -*- coding: utf-8 -*-
"""Pagina „Inundații” (zona radarului Galați, 250 km): trei surse publice, fiecare cu ce are mai bun.
   1. Cotele Dunării măsurate și prognozate 7 zile: AFDJ Galați (Administrația Fluvială a Dunării de Jos),
      fluxul XML public https://afdj.ro/ro/tabel_cotele_dunarii/xml; pragurile de apărare (cota de atenție, de inundație,
      de pericol) doar unde sunt publicate oficial (vezi PRAGURI_DUNARE).
   2. Prognoza oficială GloFAS (Copernicus, sistemul global al EFAS) pentru punctele de raportare fixe din zona radarului:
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

# punctele de raportare fixe GloFAS aflate la cel mult 250 km de Galați (lista oficială din harta GloFAS).
# Se identifică după codul stației GloFAS (G…), care rămâne același: „Point ID” (SI…) s-a renumerotat la 01.12.2026
# (ex. Hârșova SI000738 → SI000731), iar căutarea după vechiul Point ID a oprit actualizarea la 30.11.
# cod stație, stația, râul, țara, coordonatele stației
PUNCTE_GLOFAS = [
    ("G0578", "Lungoci", "Siret", "România", 45.5559, 27.5122),
    ("G0529", "Drăgești", "Siret", "România", 46.7258, 26.9461),
    ("G1835", "lângă Stănilești (46,66° N)", "Prut", "România / R. Moldova", 46.664, 28.215),
    ("G0591", "Ceatal Izmail", "Dunărea", "România / Ucraina", 45.2167, 28.7167),
    ("G0615", "Hârșova", "Dunărea", "România", 44.6833, 27.945),
    ("G0627", "Silistra", "Dunărea", "România / Bulgaria", 44.13, 27.26),
    ("G0632", "Ruse", "Dunărea", "România / Bulgaria", 43.86, 25.95),
    ("G0525", "Tighina (Bender)", "Nistru", "R. Moldova", 46.8306, 29.4711),
    ("G1942", "lângă Slobozia (46,66° N)", "Nistru", "R. Moldova", 46.664, 29.745),
]
GLOFAS_WMS = "https://ows.globalfloods.eu/glofas-ows/ows.py"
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
def _cells(tbl):
    return [_text(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", tbl)]


def glofas_punct(pid, lat, lon, day):
    d = 0.02
    url = ("%s?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetFeatureInfo&LAYERS=RPG_U&QUERY_LAYERS=RPG_U&STYLES=&CRS=EPSG:4326"
           "&BBOX=%.4f,%.4f,%.4f,%.4f&WIDTH=101&HEIGHT=101&I=50&J=50&INFO_FORMAT=text/html&FEATURE_COUNT=5"
           "&TIME=%sT00:00:00Z" % (GLOFAS_WMS, lat - d, lon - d, lat + d, lon + d, day))
    page = get(url, timeout=60).decode("utf-8", "replace")
    mi = re.search(r'(?is)<table[^>]*summary="Point Information".*?</table>', page)
    ci = _cells(mi.group(0)) if mi else []
    # stația răspunsului trebuie să fie chiar punctul nostru (codul G… și coordonatele)
    try:
        same = len(ci) >= 9 and ci[0].strip() == pid and abs(float(ci[8]) - lat) < 0.01 and abs(float(ci[7]) - lon) < 0.01
    except ValueError:
        same = False
    if not same:
        return None
    m = re.search(r'(?is)<table[^>]*summary="Point Forecast".*?</table>', page)
    if not m:
        return None
    tbl = m.group(0)
    c = _cells(tbl)
    if len(c) < 6:
        return None
    probs = [int(x) for x in re.findall(r"\d+", c[1])][:3]
    mt = re.search(r'src="[^"]*/([A-Za-z]+)Arrow\.gif"', tbl)
    tend = {"Rising": "în creștere", "Falling": "în scădere", "Stable": "staționar", "Steady": "staționar",
            "Constant": "staționar"}.get(mt.group(1) if mt else "", None)
    alert = c[2].strip()
    peak = c[5].strip()
    # GloFAS scrie vârful ca „in 3 days (on …)” sau „in 8-10 days (on …)” (interval de zile)
    mp = re.match(r"in (\d+)(?:\s*-\s*(\d+))? days? \(on (\d{4})-(\d{2})-(\d{2})\)", peak)
    if mp:
        n1, n2 = int(mp.group(1)), mp.group(2)
        span = ("%d–%s zile" % (n1, n2)) if n2 else ("%d %s" % (n1, "zi" if n1 == 1 else "zile"))
        peak_ro = "peste %s (pe %s.%s.%s)" % (span, mp.group(5), mp.group(4), mp.group(3))
    elif peak.lower().startswith("as currently ongoing"):
        peak_ro = "acum (cel mai mare debit e la începutul prognozei, apoi scade)"
    else:
        peak_ro = peak
    dis = re.search(r'src="(https://ows\.globalfloods\.eu/glofas-ows/\?[^"]*_Dis_[^"]*\.svg)"', page)
    return {"point_id": ci[5].strip(), "data": c[0].strip(), "prob": probs if len(probs) == 3 else None, "alerta": alert,
            "nivel": ALERTA.get(alert.lower()), "pas_max": None if c[3].strip().lower() == "no data" else c[3].strip(),
            "tendinta": tend, "varf": peak_ro, "varf_en": peak,
            "hidrograf": html.unescape(dis.group(1)) if dis else None}


def glofas():
    """prognoza oficială GloFAS: ziua de azi (rularea de 00 UTC apare dimineața); dacă încă nu e publicată, cea de ieri"""
    today = datetime.now(timezone.utc).date()
    out = []
    for day in (today, today - timedelta(days=1)):
        p0 = PUNCTE_GLOFAS[0]
        if glofas_punct(p0[0], p0[4], p0[5], day.isoformat()) is None:
            continue
        for pid, st, rau, tara, lat, lon in PUNCTE_GLOFAS:
            try:
                info = glofas_punct(pid, lat, lon, day.isoformat())
            except Exception as e:
                log.info("GloFAS %s: %s", pid, e)
                info = None
            out.append({"id": pid, "statie": st, "rau": rau, "tara": tara, "lat": lat, "lon": lon,
                        "dist_km": round(km_from_galati(lat, lon)), **(info or {"eroare": True})})
        return {"zi": day.isoformat(), "puncte": out}
    raise RuntimeError("prognoza GloFAS nu e disponibilă pentru azi sau ieri")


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
    write(meta)
    log.info("inundații: GloFAS %d puncte, avertizări %d, erori %s",
             len((meta.get("glofas") or {}).get("puncte") or []), len(meta.get("avertizari") or []), list(meta["erori"]) or "—")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "inundatii.log"), encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])
    main()
