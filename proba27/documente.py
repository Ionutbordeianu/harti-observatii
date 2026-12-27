import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "inventar"))
from comun import *; import hashlib, openpyxl
R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/"
def chmi():
    b = ia(R + "Popis_obsahu.xlsx")[2]; S("Popis_obsahu.xlsx", len(b), hashlib.sha256(b).hexdigest()[:16]); w = openpyxl.load_workbook(io.BytesIO(b), read_only=True)
    for s in w:
        for i, r in enumerate(s.iter_rows(values_only=True)):
            t = " | ".join(str(x).strip() for x in r if x is not None)
            if i < 6 or re.search(r"PREC|RAIN|NEIGE|SNOW|sráž|kumul|akum|suma|CAPE|CIEN|RAF|náraz|poryv|FLASH|od začátku", t, re.I): S("  ", s.title, i, t[:420])
    for f in ("grib2table", "gribtab"):
        t = ia(R + f)[2]; S(f, len(t), hashlib.sha256(t).hexdigest()[:16]); [S("  ", l[:200]) for l in t.decode("utf8", "replace").splitlines() if re.search(r"PREC|RAIN|NEIGE|SNOW|CAPE|CIEN|RAF|:(61|64|66|130|133):", l)][:30]
def anm():
    for c in ("obs.surface.hourly", "obs.climate.daily", "radar.composite", "radar.volumes"):
        for base in ("https://opendata.meteoromania.ro/stac/collections/", "https://odp.meteoromania.ro/stac/collections/", "https://odp.meteoromania.ro/stac/"):
            s, h, b, _ = ia(base + c + ("" if base.endswith("s/") else ".json"), 30, n=1)
            if s == 200:
                try: j = json.loads(b); S("STAC", base, c, json.dumps(j.get("extent", {}))[:300], re.sub(r"\s+", " ", j.get("description", ""))[:500]); break
                except ValueError: pass
    s, h, b, _ = ia("https://odp.meteoromania.ro/edrapi/collections?f=json"); 
    for c in json.loads(b)["collections"]: S("EDR", c["id"], json.dumps(c.get("extent", {}))[:260], list((c.get("data_queries") or {})), list(c.get("parameter_names") or {})[:30])
    for z in ("2026-12-01", "2026-08-15", "2026-07-25"):
        for c in json.loads(b)["collections"][:4]:
            s, h, x, _ = ia("https://odp.meteoromania.ro/edrapi/collections/%s/area?coords=%s&datetime=%sT12:00:00Z/%sT15:00:00Z&f=json" % (P.quote(c["id"]), P.quote("POLYGON((25 44,27 44,27 46,25 46,25 44))"), z, z), 60, n=1); S("  EDR istoric", c["id"], z, s, len(x), re.sub(r"\s+", " ", x[:220].decode("utf8", "replace")))
sigur(chmi); sigur(anm)
