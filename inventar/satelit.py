from comun import *
from concurrent.futures import ThreadPoolExecutor
G = "https://view.eumetsat.int/geoserver/"
def straturi():
    x = ia(G + "ows?service=WMS&version=1.3.0&request=GetCapabilities", 120)[2].decode("utf8", "replace"); L = re.findall(r'<Layer[^>]*queryable="(\d)"[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>([^<]*)</Title>\s*(?:<Abstract>([^<]*)</Abstract>)?', x); S("EUMETView straturi", len(L))
    def una(r):
        q, n, t, a = r; ws, _, ln = n.partition(":"); o = {"n": n, "t": t, "a": re.sub(r"\s+", " ", a or "")[:170]}
        y = ia(f"{G}{ws}/{ln}/ows?service=WMS&version=1.3.0&request=GetCapabilities")[2].decode("utf8", "replace"); m = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', y); T = m.group(1).strip().split(",")[-1] if m else ""; o["timp"] = T
        try: e = T.split("/"); e = e[1] if len(e) > 1 else e[0]; o["intarziere_min"] = round((dt.datetime.now(UTC) - dt.datetime.fromisoformat(e.replace("Z", "+00:00"))).total_seconds() / 60)
        except Exception: e = None
        d = .01; v = dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers=n, query_layers=n, styles="", srs="EPSG:4326", bbox=f"{28.03-d},{45.47-d},{28.03+d},{45.47+d}", width=3, height=3, x=1, y=1, info_format="application/json")
        if e: v["time"] = e
        s, h, b, _ = ia(G + "ows?" + P.urlencode(v)); 
        try: f = json.loads(b)["features"]; o["punct"] = f[0]["properties"] if f else "gol"
        except Exception: o["punct"] = "%s %s" % (s, re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", b.decode("utf8", "replace")))[:90])
        return o
    with ThreadPoolExecutor(4) as ex:
        for o in ex.map(una, L): S("L", json.dumps(o, ensure_ascii=False)[:560])
def wcs():
    for ws in ("mtg_fd", "msg_fes", "eps", "osi_saf", "msg_iodc"):
        x = ia(f"{G}{ws}/wcs?service=WCS&version=2.0.1&request=GetCapabilities", 90)[2].decode("utf8", "replace"); ids = re.findall(r"CoverageId>([^<]+)<", x); S("WCS", ws, len(ids))
        if ws not in ("mtg_fd", "msg_fes"): continue
        for i in ids:
            y = ia(f"{G}{ws}/ows?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId={i}", 60)[2].decode("utf8", "replace"); S("  ", i, [(a, u) for a, u in zip(re.findall(r'<swe:field name="([^"]+)"', y), re.findall(r'uom code="([^"]*)"', y))], "nil", sorted(set(re.findall(r"<swe:nilValue[^>]*>([^<]*)<", y)))[:3])
def wfs():
    x = ia(G + "ows?service=WFS&version=2.0.0&request=GetCapabilities", 120)[2].decode("utf8", "replace"); T = re.findall(r"<FeatureType[^>]*>\s*<Name>([^<]+)</Name>", x); S("WFS", len(T), T)
    for n in T:
        if re.search("rdt|li_|lightning|afa|crr|ci", n, re.I):
            s, h, b, _ = ia(G + "ows?" + P.urlencode(dict(service="WFS", version="2.0.0", request="GetFeature", typeNames=n, count=1, outputFormat="application/json"))); S("  WFS", n, s, b.decode("utf8", "replace")[:700])
def store():
    s, h, b, _ = ia("https://api.eumetsat.int/data/browse/1.0.0/collections?format=json"); J = json.loads(b)["links"]; S("Data Store colecții", len(J))
    def una(l):
        try: j = json.loads(ia(l["href"])[2])["collection"]["properties"] if False else json.loads(ia(l["href"])[2]); p = j.get("collection", j).get("properties", j); return p.get("identifier"), p.get("title"), re.sub(r"\s+", " ", p.get("abstract", "") or "")[:130], str(p.get("date", ""))[:60]
        except Exception as e: return l.get("title"), repr(e)[:60], "", ""
    with ThreadPoolExecutor(6) as ex: R = list(ex.map(una, J))
    for r in R:
        if re.search(r"MTG|FCI|LI |Lightning|0 degree|H SAF|precip|snow|soil|cloud top|NWC|IRS|convect|instab|EPS-SG|Metop-SG|MWS|MWI", " ".join(map(str, r)), re.I): S("  DS", r)
def alte():
    for n, u in (("H SAF ftp anonim", "ftp://ftphsaf.meteoam.it/"), ("LSA SAF date", "https://datalsasaf.lsasvcs.ipma.pt/PRODUCTS/"), ("LSA SAF thredds", "https://thredds.lsasvcs.ipma.pt/thredds/catalog.html"), ("IMS zapada 1 km", "https://noaadata.apps.nsidc.org/NOAA/G02156/GIS/1km/%d/" % ACUM.year), ("IMS usicecenter", "https://usicecenter.gov/Products/ImsHome"), ("GIBS WMTS", "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/1.0.0/WMTSCapabilities.xml"), ("GSMaP", "https://sharaku.eorc.jaxa.jp/GSMaP/index.htm"), ("IMERG HTTPS", "https://jsimpsonhttps.pps.eosdis.nasa.gov/imerg/gis/early/"), ("OSI SAF", "https://thredds.met.no/thredds/osisaf/osisaf.html"), ("CLMS sol 1 km", "https://globalland.vito.be/download/manifest/swi_1km_v1_daily_netcdf/manifest_clms_global_swi_1km_v1_daily_netcdf_latest.txt"), ("CLMS zapada", "https://globalland.vito.be/download/manifest/sce_500m_v1_daily_netcdf/manifest_clms_global_sce_500m_v1_daily_netcdf_latest.txt"), ("CLMS lista", "https://globalland.vito.be/download/manifest/")):
        s, h, b, d = ia(u, 60, cap=9_000_000); t = b.decode("utf8", "replace"); S("ALT", n, s, h.get("content-type"), len(b), re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", t))[-260:] if "GIBS" not in n else sorted(set(re.findall(r"<ows:Identifier>([^<]*(?:IMERG|SMAP|Snow|Soil|Precip|Fire)[^<]*)<", t)))[:60])
for f in (straturi, wcs, wfs, store, alte): sigur(f)
