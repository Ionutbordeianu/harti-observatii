"""Doar citește: RDT vara peste România, retenția și mărimea volumelor radar ANM, polul GIS al avertizărilor nowcasting."""
import collections, json, re, time, urllib.parse, urllib.request
from datetime import datetime
def ia(u, t=90): return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii"}), timeout=t).read()
def P(*a): print("S4|", *a, flush=True)
G = "https://view.eumetsat.int/geoserver/wfs?service=WFS&version=1.0.0&request=GetFeature&typeName=msg_fes:rdt&outputFormat=application/json&maxFeatures=4000&CQL_FILTER="
for a, b in (("2026-06-01", "2026-06-11"), ("2026-06-11", "2026-07-01"), ("2026-07-01", "2026-07-15"), ("2026-07-15", "2026-08-01"), ("2026-08-01", "2026-08-20"), ("2026-09-01", "2026-09-30"), ("2026-12-20", "2026-12-27")):
    for g in ("20.2,43.6,29.9,48.4",):
        try: F = json.loads(ia(G + urllib.parse.quote("time DURING %sT00:00:00Z/%sT00:00:00Z AND BBOX(the_geom,%s)" % (a, b, g))))["features"]; T = sorted(f["properties"]["time"] for f in F); P("RDT", a, b, g, len(F), "zile", len({t[:10] for t in T}), T[:1], T[-1:], collections.Counter(f["properties"]["PhaseLife"] for f in F).most_common(5), F and F[0]["geometry"]["coordinates"][0][0][0])
        except Exception as e: P("RDT", a, g, "→", str(e)[:150])
B = "https://opendata.meteoromania.ro/radar/"; tot = 0
for d in ("BAR", "BOB", "BUC", "CRA", "MED", "ORA", "TIM", "COMPOSITE"):
    F = re.findall(r'<a href="([^"?/]+)">[^<]*</a>\s+\S+ \S+\s+(\S+)', ia(B + d + "/").decode("latin-1")); s = sum(float(z[:-1]) * {"K": 1e3, "M": 1e6, "G": 1e9}[z[-1]] if z[-1] in "KMG" else float(z) for _, z in F if z != "-"); t = sorted(m[1] for n, _ in F if (m := re.search(r"_(\d{12})", n))); h = (datetime.strptime(t[-1], "%Y%m%d%H%M") - datetime.strptime(t[0], "%Y%m%d%H%M")).total_seconds() / 3600; tot += s / h * 24; P(d, "fișiere", len(F), "reținere h %.0f" % h, "MB/zi %.0f" % (s / h * 24 / 1e6), "momente", collections.Counter(re.sub(r"^.*\d{14,16}", "", n) for n, _ in F).most_common(9))
P("total MB/zi %.0f" % (tot / 1e6)); v = None
for k in range(3):
    s = ia("https://www.meteoromania.ro/avertizari-nowcasting-xml-gis.php").decode(); n = ia("https://www.meteoromania.ro/avertizari-nowcasting-xml.php").decode(); P(time.strftime("%H:%M:%S"), "GIS:", re.findall(r'(?:numarAvertizare|avertizareId|dataInceput|dataCreareAvertizare)="([^"]*)"', s), "poligoane", s.count("MULTIPOLYGON"), "| lista:", re.findall(r'creat="([^"]*)"', n)); time.sleep(100)
