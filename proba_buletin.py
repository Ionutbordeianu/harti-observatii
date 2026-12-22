"""Probă: doar citește și afișează; nu scrie și nu publică nimic."""
import json, urllib.request, logging, sys
from datetime import datetime, timezone
import buletin as b
logging.basicConfig(level=logging.INFO, stream=sys.stdout)
U = "https://ionutbordeianu.github.io/harti-observatii/data/stations.js"
s = urllib.request.urlopen(U, timeout=60).read().decode(); D = json.loads(s[s.index("=") + 1:].strip().rstrip(";")); st = D["st"]
raw = b.fetch(); print("buletin", raw["date"], len(raw["features"]))
t, rows, miss = b.parse(raw, st)
print("potrivite", len(rows), "din", len(st), "fără pereche în buletin:", [x[1] for x in st if x[0] not in rows]); print("doar în buletin:", miss)
for x in st:
    if x[1] in ("Galați", "Brăila", "Tecuci", "Focșani", "Bârlad", "Târgu Jiu", "Târgoviște", "Constanța", "Constanța Dig", "Vârfu Omu", "Obârșia Lotrului", "Brașov"): print(x[1], rows.get(x[0]))
E_ = "https://api.meteogate.eu/eu-eumetnet-surface-observations/collections/observations/locations/"
for i in ("0-20000-0-15310", "0-20000-0-15420", "0-20000-0-15333"):
    try:
        j = json.loads(urllib.request.urlopen(E_ + i, timeout=60).read()); tv = [v for c in (j.get("coverages") or [j]) for v in c["domain"]["axes"]["t"]["values"]]
        print("EUMETNET", i, min(tv), max(tv))
    except Exception as e: print("EUMETNET", i, e)
print("acum", datetime.now(timezone.utc)); print(json.dumps({"date": raw["date"], "features": [f for f in raw["features"]]}, ensure_ascii=False)[:0])
import base64, gzip; print("ARH", base64.b64encode(gzip.compress(json.dumps(raw, ensure_ascii=False).encode())).decode())
