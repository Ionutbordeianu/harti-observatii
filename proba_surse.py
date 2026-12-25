"""Doar citește: ce surse publice trimit acum observații din România. Nimic nu intră în arhivă."""
import collections, json, re, sys, tempfile, time, urllib.error, urllib.request
from datetime import datetime, timezone
UA = {"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}
def ia(u, n=None, t=60):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t) as r: return r.status, r.read(n) if n else r.read()
    except urllib.error.HTTPError as x: return x.code, x.read()[:300]
    except Exception as x: return type(x).__name__ + ": " + str(x)[:120], b""
print("ACUM", datetime.now(timezone.utc).strftime("%FT%TZ"))
print("\n## 1. ANM: starea vremii (JSON)")
c, b = ia("https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii"); print(c, len(b))
try:
    F = json.loads(b)["features"]; print(len(F), "stații;", json.dumps(F[0], ensure_ascii=False)[:900]); print(collections.Counter(str(f["properties"].get("actualizat")) for f in F).most_common(4))
except Exception as x: print("necitit:", x, b[:200])
print("\n## 2. ANM: portalurile de date deschise")
for u in ("https://opendata.geo.meteoromania.ro/data/status/stations_daily.json", "https://opendata.meteoromania.ro/", "https://opendata.geo.meteoromania.ro/catalog/ro.anm.obs.surface.hourly/", "https://opendata.geo.meteoromania.ro/api/"):
    c, b = ia(u); s = b.decode("utf-8", "replace"); print(u, c, len(b), s[:400].replace("\n", " ") if u.endswith("json") else sorted(set(re.findall(r'(?:href|src)="([^"#]+(?:csv|json|parquet|zip|data[^"]*))"', s)))[:40])
print("\n## 3. NOAA: SYNOP GTS")
for u in ("https://tgftp.nws.noaa.gov/data/raw/sm/", "https://tgftp.nws.noaa.gov/data/raw/si/", "https://tgftp.nws.noaa.gov/data/raw/sn/", "https://tgftp.nws.noaa.gov/data/raw/is/"):
    c, b = ia(u); s = b.decode("latin1"); L = re.findall(r'href="([^"]*(?:ro|yrbk|lrom|bucu)[^"]*)"[^\n]*', s, re.I); print(u, c, len(b), L[:20])
    for f in L[:6]:
        c, x = ia(u + f); t = x.decode("latin1", "replace"); print("  ", f, c, len(x), repr(t[:240]), "stații 15:", len(set(re.findall(r"\b15\d{3}\b", t))))
print("\n## 4. NOAA: METAR România")
c, b = ia("https://aviationweather.gov/api/data/metar?bbox=43.6,20.2,48.4,29.9&format=json&hours=3"); 
try: J = json.loads(b); print(c, len(J), sorted({x["icaoId"] for x in J}), max(x["reportTime"] for x in J), json.dumps(J[0])[:500])
except Exception as x: print(c, x, b[:200])
print("\n## 5. DWD: SYNOP internațional")
R = "https://opendata.dwd.de/weather/weather_reports/synoptic/"
c, b = ia(R); print(c, re.findall(r'href="([^"]+)"', b.decode()))
c, b = ia(R + "international/"); s = b.decode("latin1"); L = re.findall(r'href="([^"?/][^"]*)"[^\n]*?(\d\d-\w{3}-\d{4} \d\d:\d\d(?::\d\d)?)\s+(\d+)', s); print(c, len(L), L[:4], L[-4:]); json.dump(L, open("dwd.json", "w"))
print(collections.Counter(re.sub(r"\d{6,}", "#", x[0]) for x in L).most_common(12))
print("\n## 6. WIS2 (OMM): colecții pentru România")
for h in ("https://wis2-gdc.weather.gc.ca", "https://gdc.wis.cma.cn/api"):
    for q in ("Romania", "ro-meteoromania", "meteoromania"):
        c, b = ia(h + "/collections/wis2-discovery-metadata/items?f=json&limit=30&q=" + q)
        try: J = json.loads(b); print(h, q, c, J.get("numberMatched"), [(f["id"], f["properties"].get("wmo:dataPolicy"), [l.get("channel") or l["href"] for l in f["links"]][:3]) for f in J["features"]][:8])
        except Exception as x: print(h, q, c, x, b[:150])
print("\n## 7. WIS2 pe AWS: cache-ul global")
B = "https://wis2globalcache.s3.amazonaws.com/?list-type=2&max-keys=1000"
c, b = ia(B + "&delimiter=/"); s = b.decode(); P = re.findall(r"<Prefix>([^<]+)</Prefix>", s); print(c, len(P), P[:60], re.findall(r"<Key>([^<]+)", s)[:5])
for p in P[:3]:
    c, b = ia(B + "&delimiter=/&prefix=" + p); Q = re.findall(r"<Prefix>([^<]+)</Prefix>", b.decode()); print("  ", p, len(Q), Q[:12]); 
    for q in [x for x in Q if re.search(r"ro-|/ro|romania|eumetnet|meteoalarm", x)][:6] or Q[1:2]:
        c, b = ia(B + "&prefix=" + q); K = re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)", b.decode()); print("     ", q, len(K), K[:3])
