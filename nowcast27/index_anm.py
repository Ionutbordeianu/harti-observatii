"""Ce publică acum ANM Open Data: rădăcina, catalogul, dosarele de prognoză, antetele serverului (Range, ETag). Numai citire."""
import json, re, urllib.request as U
S = lambda *a: print("IX|", *a, flush=True); B = "https://opendata.geo.meteoromania.ro/"
def ia(u, **h):
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)", **h}), timeout=60) as r: return r.status, dict(r.headers), r.read(3_000_000)
    except Exception as e: return getattr(e, "code", 0), {}, repr(e).encode()
for p in ("", "nwp/", "nwp/alaro4/", "stac/catalog.json", "stac/", "catalog/", "robots.txt", "data/", "radar/"):
    s, h, b = ia(B + p); t = b.decode("utf8", "replace"); S("=====", p or "/", s, h.get("Content-Type"), h.get("Server"), len(b)); L = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]*)</a>([^<\n]*)', t); S("  legături", len(L), [(a, c.strip()) for a, _, c in L[:14]]); 
    if not L: S("  text:", re.sub(r"\s+", " ", t)[:900])
s, h, b = ia(B + "stac/catalog.json"); 
if s == 200:
    J = json.loads(b); S("catalog:", J.get("title"), J.get("description", "")[:200])
    for l in J.get("links", []):
        if l.get("rel") in ("child", "item"):
            u = l["href"] if l["href"].startswith("http") else B + "stac/" + l["href"].lstrip("./"); s2, _, c = ia(u); 
            try: c = json.loads(c); S("  colecția", c.get("id"), "|", c.get("title"), "| licența", c.get("license"), "|", (c.get("extent") or {}).get("spatial"), "|", {k: str(v)[:80] for k, v in list((c.get("summaries") or {}).items())[:4]})
            except Exception as e: S("  ", u, s2, repr(e)[:80])
u = B + "nwp/alaro4/alaro4_grib_2026122900_06"; s, h, b = ia(u, Range="bytes=0-99"); S("Range:", s, {k: v for k, v in h.items() if k.lower() in ("content-range", "accept-ranges", "etag", "last-modified", "content-length", "content-type")}, len(b)); s, h, b = ia(u, **{"If-None-Match": h.get("ETag", h.get("Etag", "x"))}); S("cerere condiționată:", s)
