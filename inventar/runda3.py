import gzip, tempfile, numpy as np, eccodes as ec
from comun import *
from modele import citeste
def curat(b): return re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", b.decode("utf8", "replace"), flags=re.S))
def anm():
    R = "https://opendata.geo.meteoromania.ro/stac/collections/ro.anm."
    for c in ("nwp.alaro4", "obs.surface.hourly", "obs.climate.daily", "grid.daily.nc", "radar.composite", "radar.volumes", "warnings", "stations"):
        s, h, b, _ = ia(R + c + ".json"); j = json.loads(b) if s == 200 else {}; S("STAC", c, s, j.get("license"), re.sub(r"\s+", " ", j.get("description", ""))[:900], json.dumps(j.get("extent", {}))[:200]); S("   active", [(k, v.get("href", "")[:140], v.get("title", "")[:60]) for k, v in (j.get("assets") or {}).items()][:14]); S("   variabile", json.dumps(j.get("cube:variables") or j.get("summaries") or {}, ensure_ascii=False)[:1100])
def alaro():
    B = "https://opendata.geo.meteoromania.ro/nwp/alaro4/"; t = ia(B)[2].decode("utf8", "replace")
    for r in ("2026122000", "2026122300", "2026122600", "2026122700"):
        f = sorted(set(re.findall(r'href="(alaro4_grib_' + r + r'_\d+)"', t))); S("ALARO", r, len(f), f[:1], f[-1:], re.findall(r'alaro4_grib_' + r + r'_\d+</a>\s*(?:</td>\s*<td[^>]*>)?\s*([^<\n]+)', t)[:2])
        if f:
            b = ia(B + (f[24] if len(f) > 24 else f[-1]), 240)[2]; S("   mărime", len(b))
            if len(b) > 1000: citeste(b, "ALARO ANM " + r + " " + (f[24] if len(f) > 24 else f[-1]))
def lsa():
    B = "https://datalsasaf.lsasvcs.ipma.pt"
    def dirs(u): t = ia(B + u)[2].decode("utf8", "replace"); return sorted({x for x in re.findall(r'href="([^"]+)"', t) if not x.startswith(("?", "http", "#")) and "Parent" not in x}), t
    l, t = dirs("/PRODUCTS/MTG/"); S("LSA MTG", l[:40]); l2, t2 = dirs("/PRODUCTS/MSG/"); S("LSA MSG", l2[:60]); S("LSA EPS", dirs("/PRODUCTS/EPS/")[0][:40])
    def coboara(u):
        for k in range(7):
            l, t = dirs(u); y = [x if x.startswith("/") else u + x for x in l if x.endswith("/") and (not x.startswith("/") or (x.startswith(u) and x != u))]; f = [x for x in l if not x.endswith("/") and re.search(r"NETCDF|HDF5|\.nc|\.h5|\.bz2", x, re.I)]
            if not y: return u, f
            q = [a for a in y if "NETCDF" in a.upper()] or sorted(y); u = q[-1]
        return u, f
    for p in [x for x in l + l2 if x.endswith("/")][:14]:
        u = p if p.startswith("/") else ("/PRODUCTS/MTG/" if p in l else "/PRODUCTS/MSG/") + p; e, f = coboara(u); S("   ", u, "→", e, len(f), f[-1:])
        if f: v = f[-1] if f[-1].startswith("/") else e + f[-1]; s, h, b, _ = ia(B + v, 60, n=1, cap=3000); S("      descărcare fără cont:", s, h.get("content-type"), h.get("content-length"), b[:8])
    W = "https://adaguc.lsasvcs.ipma.pt/adagucserver?dataset=MTG-LST&service=WMS&"; x = ia(W + "request=GetCapabilities&version=1.3.0")[2].decode("utf8", "replace"); n = re.findall(r"<Name>([^<]+)</Name>", x); tm = re.findall(r'<Dimension name="time"[^>]*>([^<]*)<', x); S("LSA WMS LST", n[:10], tm[0][-60:] if tm else "")
    if tm:
        T = tm[0].strip().split(",")[-1].split("/"); T = T[1] if len(T) > 1 else T[0]
        for q in [a for a in n if "LST" in a.upper()][:3]: s, h, b, _ = ia(W + P.urlencode(dict(request="GetFeatureInfo", version="1.1.1", layers=q, query_layers=q, srs="EPSG:4326", bbox="27.9,45.3,28.1,45.5", width=11, height=11, x=5, y=5, info_format="application/json", time=T, styles=""))); S("   LST Galați", q, T, s, h.get("access-control-allow-origin"), b[:300])
def effis():
    for l in ("mf010.fwi", "mf010.query"):
        for i in ("text/plain", "text/html", "application/vnd.ogc.gml"): s, h, b, _ = ia("https://maps.effis.emergency.copernicus.eu/effis?" + P.urlencode(dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers=l, query_layers=l, styles="", format="image/png", srs="EPSG:4326", bbox="28,45.4,28.2,45.6", width=11, height=11, x=5, y=5, info_format=i, time=ACUM.strftime("%Y-%m-%d")))); S("EFFIS", l, i, s, h.get("access-control-allow-origin"), curat(b)[:220])
def ens():
    B = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu-eps/p/TOT_PREC/r/"; s, l, t = leg(B); r = [x for x in l if x.startswith("20")]; u = B + r[0] + ""; 
    for k in range(3):
        s, l, t = leg(u); S("EPS", u[-60:], len(l), l[1:4], l[-1:]); 
        if any("grib2" in x for x in l): break
        u += [x for x in l if x != "../"][0]
    f = [x for x in l if "024H" in x]
    if f: b = ia(u + f[0], 200)[2]; citeste(b, "ICON-EU-EPS TOT_PREC +24", 3)
    B = f"https://data.ecmwf.int/forecasts/{ACUM:%Y%m%d}/00z/ifs/0p25/enfo/"; q = [x.split("/")[-1] for x in leg(B)[1] if "-240h-enfo-ep.index" in x]
    if q:
        J = [json.loads(z) for z in ia(B + q[0])[2].decode().splitlines()]; D = {}
        for j in J: D.setdefault((j["param"], j.get("type")), set()).add(j["step"])
        S("ECMWF probabilități", [(k, len(v), sorted(v)[:3]) for k, v in sorted(D.items())])
def ims():
    import tifffile
    B = f"https://noaadata.apps.nsidc.org/NOAA/G02156/GIS/1km/{ACUM.year}/"; f = sorted(set(re.findall(r'ims\d+_1km_GIS_v1\.3\.tif\.gz', ia(B)[2].decode())))[-1]; b = gzip.decompress(ia(B + f, 200)[2]); 
    with tifffile.TiffFile(io.BytesIO(b)) as z: a = z.asarray(); p = z.pages[0]; u, c = np.unique(a, return_counts=True); S("IMS", f, a.shape, a.dtype, dict(zip(u.tolist(), c.tolist())), {t.name: str(t.value)[:160] for t in p.tags.values() if t.name.startswith(("Model", "Geo"))})
def sondaj():
    for t in ("2026-12-27 00:00:00", "2026-12-26 00:00:00", "2026-12-26 12:00:00", "2026-12-20 00:00:00"):
        for x in ("", "&src=UNKNOWN", "&src=FM35"): s, h, b, _ = ia("https://weather.uwyo.edu/wsgi/sounding?datetime=%s&id=15420&type=TEXT:LIST%s" % (P.quote(t), x), 60, n=1); S("SONDAJ București", t, x, s, len(b), curat(b)[:120])
def om():
    for m, v in (("icon_eu", "visibility,wind_gusts_10m,precipitation,cape,convective_inhibition,lifted_index,weather_code,soil_moisture_0_to_1cm,snow_depth"), ("ecmwf_ifs025", "visibility,wind_gusts_10m,precipitation,cape,convective_inhibition,lifted_index,precipitation_type,snow_depth")):
        s, h, b, _ = ia(f"https://api.open-meteo.com/v1/forecast?latitude=45.45&longitude=28.05&hourly={v}&models={m}&forecast_days=1"); S("Open-Meteo", m, {k: q[12] for k, q in json.loads(b)["hourly"].items() if k != "time"} if s == 200 else b[:300])
import sys
for f in (anm, alaro, lsa, effis, ens, ims, sondaj, om):
    if f.__name__ in sys.argv[1:]: sigur(f)
