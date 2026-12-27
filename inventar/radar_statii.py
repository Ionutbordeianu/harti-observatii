import h5py, numpy as np
from collections import Counter, defaultdict
from comun import *
B = "https://s3.r1.cloud.eumetsat.int/openradar-24h/"
def lista(p, delim="/", tok=None):
    q = {"list-type": 2, "prefix": p, "max-keys": 1000}; q.update({"delimiter": delim} if delim else {}); K, X = [], []
    while True:
        if tok: q["continuation-token"] = tok
        x = ia(B + "?" + P.urlencode(q))[2].decode("utf8", "replace"); X += re.findall(r"<CommonPrefixes><Prefix>([^<]+)", x); K += re.findall(r"<Key>([^<]+)</Key>.*?<LastModified>([^<]+)</LastModified>.*?<Size>(\d+)", x); m = re.search(r"<NextContinuationToken>([^<]+)", x)
        if not m: return X, K
        tok = m.group(1)
def volum(b, et):
    with h5py.File(io.BytesIO(b)) as z:
        w = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in z["what"].attrs.items()}; Q = defaultdict(list); geo = {}
        for d in sorted(k for k in z if k.startswith("dataset")):
            e = z[d + "/where"].attrs if "where" in z[d] else {}; el = float(e.get("elangle", -1)); geo[el] = (int(e.get("nbins", 0)), float(e.get("rscale", 0)), int(e.get("nrays", 0)))
            for q in z[d]:
                if q.startswith("data"): a = z[f"{d}/{q}/what"].attrs; Q[a["quantity"].decode()].append(round(el, 1))
        S("  VOLUM", et, w.get("object"), w.get("source"), w.get("date"), w.get("time")); [S("    ", q, "elevații", sorted(set(e))) for q, e in Q.items()]; S("     geometrie", dict(list(sorted(geo.items()))[:12])); h = z["how"].attrs if "how" in z else {}; S("     how", {k: str(v)[:60] for k, v in list(h.items())[:20]})
def opera_ro():
    D = ACUM.strftime("%Y/%m/%d/")
    for r in ("RO", "HU", "PL", "HR", "BG", "RS", "MD", "UA"):
        for q in lista(D + r + "/")[0]:
            for v in lista(q)[0]:
                K = lista(v, None)[1]; 
                if not K: continue
                T = sorted({re.search(r"@(\d{8}T\d{4})", k).group(1) for k, _, _ in K}); inz = sorted((dt.datetime.fromisoformat(m.replace("Z", "+00:00")) - dt.datetime.strptime(re.search(r"@(\d{8}T\d{4})", k).group(1), "%Y%m%dT%H%M").replace(tzinfo=UTC)).total_seconds() / 60 for k, m, _ in K); S("OPERA", v, "fișiere", len(K), "termene", len(T), T[-1], "MB azi", round(sum(int(z) for _, _, z in K) / 1e6), "întârziere mediană min", round(inz[len(inz) // 2], 1)); S("   ", [k.split("/")[-1] for k, _, _ in K[-3:]], Counter(k.split("@")[-1] for k, _, _ in K).most_common(12))
                if r == "RO" and ("robar" in v or "romed" in v): 
                    t = T[-3]; [volum(ia(B + k)[2], k.split("/")[-1]) for k, _, _ in [x for x in K if t in x[0]][:3]]
def anm():
    for u in ("https://opendata.meteoromania.ro/", "https://opendata.meteoromania.ro/radar/", "https://opendata.geo.meteoromania.ro/", "https://opendata.geo.meteoromania.ro/observatii/"):
        s, l, t = leg(u); S("ANM", u, s, l[:40], re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", t))[:900])
def metar():
    s, h, b, _ = ia("https://aviationweather.gov/api/data/metar?bbox=43.5,20.0,48.4,30.0&format=json&hours=2"); 
    try:
        J = json.loads(b); C = Counter(j["icaoId"] for j in J); S("METAR aviationweather", s, len(J), dict(C)); r = [j for j in J if j["icaoId"].startswith("LR")]; S("  exemplu", json.dumps(r[0])[:900] if r else None); S("  câmpuri", sorted({k for j in r for k in j if j[k] not in (None, "")}))
    except Exception as e: S("METAR", s, b[:200])
    s, h, b, _ = ia("https://aviationweather.gov/api/data/taf?bbox=43.5,20.0,48.4,30.0&format=json"); S("TAF", s, Counter(j.get("icaoId") for j in json.loads(b)) if s == 200 else b[:100])
def sondaje():
    for st in ("15420", "15120", "15480", "12843", "12982", "13275", "33791", "33837", "15614"):
        for hh in ("00", "12"):
            t = (ACUM - dt.timedelta(hours=6)).replace(hour=int(hh)); t = t if t < ACUM - dt.timedelta(hours=2) else t - dt.timedelta(days=1); s, h, b, _ = ia("https://weather.uwyo.edu/wsgi/sounding?" + P.urlencode(dict(datetime=t.strftime("%Y-%m-%d %H:00:00"), id=st, type="TEXT:LIST", src="BUFR")), 60, n=1); x = b.decode("utf8", "replace"); S("SONDAJ", st, t.strftime("%d.%m %H"), s, len(x), "linii", len(re.findall(r"\n\s*\d+\.\d\s", x)), re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", x))[:130])
def imgw():
    for e in ("synop", "meteo", "hydro", "warningsmeteo"):
        s, h, b, _ = ia("https://danepubliczne.imgw.pl/api/data/" + e); 
        try: J = json.loads(b); S("IMGW", e, s, len(J), json.dumps(J[0], ensure_ascii=False)[:600])
        except Exception: S("IMGW", e, s, b[:150])
def cnair_aer():
    for n, u in (("calitateaer.ro", "https://www.calitateaer.ro/"), ("EEA parquet api", "https://eeadmz1-downloads-api-appservice.azurewebsites.net/City?countries=RO"), ("ANAR/INHGA", "https://www.hidro.ro/"), ("ISMN", "https://ismn.earth/en/"), ("radiație WRDC", "http://wrdc.mgo.rssi.ru/"), ("DWD SYNOP bufr", "https://opendata.dwd.de/weather/weather_reports/synoptic/international/"), ("NOAA ISD-lite 15420", f"https://www.ncei.noaa.gov/pub/data/noaa/isd-lite/{ACUM.year}/"), ("Meteomanz robots", "http://www.meteomanz.com/robots.txt")):
        s, h, b, _ = ia(u, 40, cap=3_000_000); S("ALT", n, s, h.get("content-type"), len(b), re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", b[:4000].decode("utf8", "replace")))[:260])
for f in (opera_ro, anm, metar, sondaje, imgw, cnair_aer): sigur(f)
