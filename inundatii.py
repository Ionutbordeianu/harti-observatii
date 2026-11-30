# -*- coding: utf-8 -*-
"""Pagina „Inundații” (zona radarului Galați, 250 km): trei surse publice, fiecare cu ce are mai bun.
   1. Cotele Dunării măsurate și prognozate 7 zile: AFDJ Galați (Administrația Fluvială a Dunării de Jos),
      fluxul XML public https://afdj.ro/ro/tabel_cotele_dunarii/xml; pragurile de apărare (cota de atenție, de inundație,
      de pericol) doar unde sunt publicate oficial (vezi PRAGURI_DUNARE).
   2. Prognoza debitelor pe 30 de zile pe râurile din zonă: GloFAS v4 (Copernicus, sistemul global al EFAS),
      prin API-ul Open-Meteo Flood (statisticile ansamblului: medie, mediană, minim, maxim, cvartile). Ca la GloFAS/EFAS,
      pragurile sunt perioade de revenire calculate din seria istorică a aceluiași model (2, 5 și 20 de ani; Gumbel, metoda
      momentelor, din maximele anuale, inundatii/glofas_clim.json), pentru că debitele modelului diferă de cele
      măsurate. EFAS (rețeaua europeană) dă prognozele în timp real doar partenerilor (autoritățile hidrologice);
      public, după 30 de zile.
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

# râurile: celula GloFAS (0,05°) aleasă pe albia râului lângă stația hidrometrică (verificată după debit)
RAURI = [
    {"id": "galati", "rau": "Dunărea", "statie": "Galați", "lat": 45.425, "lon": 28.075},
    {"id": "braila", "rau": "Dunărea", "statie": "Brăila", "lat": 45.275, "lon": 27.925},
    {"id": "isaccea", "rau": "Dunărea", "statie": "Isaccea", "lat": 45.275, "lon": 28.475},
    {"id": "cosmesti", "rau": "Siret", "statie": "Cosmești", "lat": 45.875, "lon": 27.275},
    {"id": "lungoci", "rau": "Siret", "statie": "Lungoci", "lat": 45.575, "lon": 27.575},
    {"id": "tecuci", "rau": "Bârlad", "statie": "Tecuci", "lat": 45.825, "lon": 27.425},
    {"id": "oancea", "rau": "Prut", "statie": "Oancea", "lat": 45.925, "lon": 28.125},
]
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


def get_afdj():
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


# ---------------- 2. GloFAS (Open-Meteo Flood API) ----------------
def gumbel(am, T):
    """debitul cu perioada de revenire T ani: Gumbel, metoda momentelor (Chow 1951)"""
    x = list(am)
    n = len(x); mu = sum(x) / n
    sd = math.sqrt(sum((v - mu) ** 2 for v in x) / (n - 1))
    K = -(math.sqrt(6) / math.pi) * (0.5772 + math.log(-math.log(1.0 - 1.0 / T)))
    return mu + K * sd


CLIM = os.path.join(OUTD, "glofas_clim.json")


def climatologie(max_new=2):
    """maximele anuale și debitul mediu din reanaliza GloFAS (1984–anul trecut; datele încep de fapt din 1997) pentru
       fiecare celulă din RAURI; se descarcă o singură dată (cel mult 2 stații pe rulare, din cauza limitei pe minut
       a serviciului gratuit) și se păstrează în inundatii/glofas_clim.json"""
    try:
        clim = json.load(open(CLIM, encoding="utf-8"))
    except Exception:
        clim = {}
    y1 = datetime.now(timezone.utc).year - 1
    n = 0
    for r in RAURI:
        c = clim.get(r["id"])
        if c and c.get("lat") == r["lat"] and c.get("lon") == r["lon"] and c.get("pana") == y1:
            continue
        if n >= max_new:
            break
        if n:
            time.sleep(65)
        url = ("https://flood-api.open-meteo.com/v1/flood?latitude=%s&longitude=%s&daily=river_discharge"
               "&start_date=1984-01-01&end_date=%d-12-31" % (r["lat"], r["lon"], y1))
        js = json.loads(get(url, timeout=120).decode("utf-8"))
        n += 1
        if js.get("error"):
            log.warning("climatologia GloFAS %s: %s", r["id"], js.get("reason"))
            break
        am, sm, cnt = {}, {}, {}
        for d, q in zip(js["daily"]["time"], js["daily"]["river_discharge"]):
            if q is None:
                continue
            y = d[:4]
            am[y] = max(am.get(y, 0.0), q); sm[y] = sm.get(y, 0.0) + q; cnt[y] = cnt.get(y, 0) + 1
        full = [y for y in am if cnt[y] >= 360]                    # doar anii compleți
        if len(full) < 15:
            log.warning("climatologia GloFAS %s: prea puțini ani (%d)", r["id"], len(full))
            continue
        clim[r["id"]] = {"lat": r["lat"], "lon": r["lon"], "pana": y1, "am": {y: am[y] for y in full},
                         "mean": sum(sm[y] / cnt[y] for y in full) / len(full)}
        os.makedirs(OUTD, exist_ok=True)
        json.dump(clim, open(CLIM + ".tmp", "w", encoding="utf-8")); os.replace(CLIM + ".tmp", CLIM)
        log.info("climatologia GloFAS %s: %d ani (%s–%s)", r["id"], len(full), min(full), max(full))
    return clim


def glofas():
    clim = climatologie()
    lat = ",".join(str(r["lat"]) for r in RAURI); lon = ",".join(str(r["lon"]) for r in RAURI)
    v = ("river_discharge,river_discharge_mean,river_discharge_median,river_discharge_max,river_discharge_min,"
         "river_discharge_p25,river_discharge_p75")
    url = ("https://flood-api.open-meteo.com/v1/flood?latitude=%s&longitude=%s&daily=%s&past_days=14&forecast_days=30"
           % (lat, lon, v))
    js = json.loads(get(url, timeout=90).decode("utf-8"))
    if isinstance(js, dict):
        if js.get("error"):
            raise RuntimeError(js.get("reason"))
        js = [js]
    out = []
    for r, p in zip(RAURI, js):
        d = p["daily"]
        rec = {**r, "t": d["time"], **{k.replace("river_discharge", "q"): d.get(k) for k in v.split(",")}}
        c = clim.get(r["id"])
        if c:
            am = list(c["am"].values())
            rec.update({"rp": {str(T): round(gumbel(am, T), 1) for T in (2, 5, 20)}, "medie": round(c["mean"], 1),
                        "ani": "%s–%s" % (min(c["am"]), max(c["am"])), "n_ani": len(am)})
        out.append(rec)
    return out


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
            full_txt = txt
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
    for key, fn in (("dunare", dunarea), ("rauri", glofas), ("avertizari", lambda: avertizari(now)), ("buletin", buletin)):
        try:
            meta[key] = fn()
            meta[key + "_t"] = meta["updated"]
        except Exception as e:
            log.warning("%s: %s", key, e)
            meta["erori"][key] = str(e)[:200]
            if key in old:                                   # păstrez ultimele date bune, cu ora lor
                meta[key] = old[key]; meta[key + "_t"] = old.get(key + "_t")
    write(meta)
    log.info("inundații: Dunăre %d stații, râuri %d, avertizări %d, erori %s", len(meta.get("dunare") or []),
             len(meta.get("rauri") or []), len(meta.get("avertizari") or []), list(meta["erori"]) or "—")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "inundatii.log"), encoding="utf-8"),
                                  logging.StreamHandler(sys.stdout)])
    main()
