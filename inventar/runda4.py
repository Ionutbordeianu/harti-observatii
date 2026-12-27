import gzip, bz2, tempfile, numpy as np, eccodes as ec
from comun import *
from modele import citeste
R = "https://danepubliczne.imgw.pl/pl/datastore/"
def L(p): return ia(R + "getFilesList", 120, P.urlencode(dict(productType="oper", path=p)).encode())[2].decode("utf8", "replace")
def icon_imgw():
    d = lambda p: sorted({x for x in re.findall(r"(/?Oper/[A-Za-z0-9_./+-]+)", L(p)) if x != p})
    for p in ("/Oper/COSMO/DanePubliczne_HVD/i2k5", "/Oper/COSMO/COSMO_HVD_00/00", "/Oper/COSMO/COSMO_HVD_00/01", "/Oper/COSMO/post_proc_2k5"):
        q = d(p); S("IMGW", p, len(q), q[:6], q[-3:])
        for x in (q[:1] if q else []):
            z = d(x); S("   ", x, len(z), z[:5], z[-2:])
            if z: w = d(z[-1]); S("     ", z[-1], len(w), w[:4], w[-2:])
    U_ = [p for p in ("/Oper/COSMO/DanePubliczne_HVD/i2k5", "/Oper/COSMO/COSMO_HVD_00/00")]
    for p in U_:
        q = p
        for k in range(5):
            z = d(q); 
            if not z: break
            q = z[len(z) // 2]
        s, h, b, _ = ia(R + "getfiledown/" + P.quote(q.lstrip("/")), 240, n=1); S("DESCĂRCARE", q, s, h.get("content-type"), len(b), b[:8])
        for f in (lambda x: x, bz2.decompress, gzip.decompress):
            try: y = f(b)
            except Exception: continue
            if y[:4] == b"GRIB": citeste(y, "IMGW " + q, 70); break
def icon():
    B = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/TOT_PREC/r/"; s, l, t = leg(B)
    for r in [x for x in l if x.startswith("20")]:
        f = [int(x) for x in re.findall(r"PT(\d{3})H", " ".join(set(leg(B + r + "s/")[1])))]; f = sorted(set(f)); S("ICON-EU", P.unquote(r), len(f), f[:3], f[-1:] , "pași", sorted({b - a for a, b in zip(f, f[1:])}), "scris", re.findall(r"\d\d-\w{3}-\d{4} \d\d:\d\d", leg(B + r + "s/")[2])[-1:])
    s, l, t = leg("https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/T/"); u = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/T/lvt1/"; S("niveluri", leg(u)[1][:6]); 
    for k in range(3):
        z = [x for x in leg(u)[1] if ".." not in x]; S("  ", u[-50:], len(z), z[:3], z[-3:]); u += z[0] if z[0].endswith("/") else ""
    B = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu-eps/p/TOT_PREC/r/"; 
    for r in [x for x in leg(B)[1] if x.startswith("20")]:
        f = sorted({int(x) for x in re.findall(r"PT(\d{3})H", " ".join(leg(B + r + "e/01/s/")[1]))}); S("EPS", P.unquote(r), "membri", len([x for x in leg(B + r + "e/")[1] if x != "../"]), f[:4], f[-1:])
def avert():
    G = "https://opendata.geo.meteoromania.ro/data/warnings/"
    s, h, b, _ = ia(G + "current.geojson"); j = json.loads(b); S("AVERT", s, h.get("access-control-allow-origin"), h.get("last-modified"), {k: v for k, v in j.items() if k != "features"}, len(j["features"])); [S("   ", json.dumps(f["properties"], ensure_ascii=False)[:600], f["geometry"] and f["geometry"]["type"]) for f in j["features"][:3]]
    s, l, t = leg(G + "archive/"); S("arhiva", s, l[:8], len(l)); s, h, b, _ = ia(G + "cap/feed.xml"); S("CAP", s, len(b), b[:300])
    s, h, b, _ = ia("https://odp.meteoromania.ro/edrapi/collections?f=json"); S("EDR ANM", s, [(c["id"], str(c.get("title"))[:70], list((c.get("parameter_names") or {}))[:24]) for c in json.loads(b).get("collections", [])] if s == 200 else b[:200])
    for v in ("snow", "sdur", "precip"): s, l, t = leg("https://opendata.meteoromania.ro/gridate/" + v + "/"); S("gridate", v, l[-2:], re.sub(r"<[^>]+>|\s+", " ", t)[-160:])
for f in (icon_imgw, icon, avert): sigur(f)
