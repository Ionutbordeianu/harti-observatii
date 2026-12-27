import sys, tempfile, bz2, numpy as np, eccodes as ec
from collections import Counter, OrderedDict
from comun import *
from modele import citeste
def curat(b): return re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", b.decode("utf8", "replace"), flags=re.S))
def anm():
    R = "https://opendata.geo.meteoromania.ro/"; s, h, b, _ = ia(R + "nwp/alaro4/"); t = b.decode("utf8", "replace"); f = sorted(set(re.findall(r'[A-Za-z0-9_./:-]+\.(?:grib2?|grb2?|nc)(?:\.gz)?', t))); S("ALARO pagina", s, len(f), f[:2], f[-2:])
    for u in ("stac/catalog.json", "catalog/dcat.jsonld"):
        s, h, b, _ = ia(R + u); t = b.decode("utf8", "replace"); S(u, s, len(t)); S("  titluri", sorted(set(re.findall(r'"(?:dct:title|title)"\s*:\s*(?:\[?\{?[^"]*"@value"\s*:\s*)?"([^"]{4,120})"', t)))[:60]); S("  adrese", sorted(set(re.findall(r'https?://opendata[^"\s]+', t)))[:60])
    S("TERMENI", curat(ia(R + "termeni/")[2])[-3800:][:2600])
    # ultima rulare care are conținut
    import urllib.request
    L = re.findall(r'href="([^"]*alaro[^"]*)"', ia(R + "nwp/alaro4/", h={"Accept": "text/html"})[2].decode("utf8", "replace"), re.I); S("legături alaro", len(L), L[:6])
def alaro():
    ns = {}; src = open("../_alaro.py").read() if False else None
    R = "https://opendata.geo.meteoromania.ro/nwp/alaro4/"
    s, h, b, _ = ia(R); t = b.decode("utf8", "replace"); r = sorted(set(re.findall(r"20\d{8}", t))); S("rulări în pagină", r[-12:], "fragment", [t[m.start() - 80:m.start() + 160].replace("\n", " ") for m in list(re.finditer(r"\.grb|\.grib|\.GRB", t))[:3]])
def radar_anm():
    R = "https://opendata.meteoromania.ro/radar/"
    for d in ("BAR", "MED", "BUC", "COMPOSITE"):
        t = ia(R + d + "/")[2].decode("latin-1"); F = re.findall(r'href="([^"]+)">[^<]*</a>\s+(\S+ \S+)\s+(\d+)', t); C = Counter(re.sub(r"^.*?\d{14,16}|^.*?\d{12}", "", a) for a, _, _ in F); T = sorted({re.search(r"\d{12}", a).group(0) for a, _, _ in F if re.search(r"\d{12}", a)}); S("ANM radar", d, "fișiere", len(F), "termene", len(T), T[:1], T[-1:], dict(C.most_common(20)), "MB total", round(sum(int(z) for _, _, z in F) / 1e6))
        if d == "BAR":
            import h5py
            for suf in list(C)[:14]:
                a = [x[0] for x in F if x[0].endswith(suf)][-1]
                try:
                    with h5py.File(io.BytesIO(ia(R + d + "/" + a)[2])) as z: ds = [k for k in z if k.startswith("dataset")]; S("  ", a, "seturi", len(ds), {z[f"{k}/data1/what"].attrs["quantity"].decode() for k in ds if "data1" in z[k]}, "elevații", sorted({round(float(z[k + "/where"].attrs["elangle"]), 1) for k in ds if "where" in z[k] and "elangle" in z[k + "/where"].attrs}))
                except Exception as e: S("  ", a, repr(e)[:80])
def dwd():
    B = "https://opendata.dwd.de/weather/nwp/v1/m/"; s, l, t = leg(B); S("DWD v1", s, l)
    for m in ("icon-eu", "icon-eu-eps", "icon"):
        s, l, t = leg(f"{B}{m}/p/"); par = [P.unquote(x.strip("/")) for x in l if x.endswith("/") and ".." not in x and not x.startswith("/")]; S("DWD", m, s, len(par), par)
        if m == "icon": continue
        for p in ("TOT_PREC", "VMAX_10M", "T_2M", "TMAX_2M", "TMIN_2M", "T_G", "TD_2M", "H_SNOW", "SNOW_GSP", "SNOW_CON", "RHO_SNOW", "WW", "CAPE_ML", "CAPE_CON", "CIN_ML", "CLCT", "PMSL", "LPI_CON_MAX", "LPI", "TQV", "W_SO", "T_SO", "SMI", "ASWDIR_S", "HZEROCL", "SNOWLMT", "CEILING", "HTOP_CON", "RAIN_GSP", "RAIN_CON", "GRAU_GSP", "FI", "U", "V", "T", "RELHUM", "QV", "OMEGA", "UH_MAX", "SDI_2", "PRR_GSP", "PRS_GSP", "PRR_CON", "PRS_CON"):
            if p not in par: S("  -", m, p, "NU există"); continue
            s, l2, t2 = leg(f"{B}{m}/p/{p}/r/"); r = [x for x in l2 if re.match(r"20\d\d", x)]; 
            if not r: S("  P", m, p, s, l2[-4:], t2[-200:]); s, l2, t2 = leg(f"{B}{m}/p/{p}/"); S("    ", l2[:8]); continue
            u = f"{B}{m}/p/{p}/r/{r[-2 if len(r) > 1 else -1]}s/"; s, l3, t3 = leg(u); q = [x for x in l3 if x.endswith("grib2")]; z = [int(x) for x in re.findall(r"\s(\d+)\s*(?:<|\n|$)", t3)]
            S("  P", m, p, "rulări", len(r), P.unquote(r[-1]), "termene", len(q), q[0] if q else "", q[-1] if q else "", "MB", round(sum(z) / 1e6, 1))
            c = [x for x in q if "PT024H" in x]
            if c and p in ("TOT_PREC", "VMAX_10M", "TMAX_2M", "SNOW_GSP", "H_SNOW", "CAPE_ML", "FI", "ASWDIR_S", "WW", "T_2M"):
                raw = ia(u + c[0], 200)[2]
                with tempfile.TemporaryFile() as f:
                    f.write(raw); f.seek(0); g = ec.codes_grib_new_from_file(f); G = lambda k: ec.codes_get(g, k) if ec.codes_is_defined(g, k) else None; S("     GRIB", p, len(raw), [G(k) for k in ("shortName", "units", "typeOfLevel", "stepType", "startStep", "endStep", "gridType", "numberOfDataPoints", "numberOfVGridUsed", "numberOfGridUsed")], "min/med/max", round(float(np.min(v := ec.codes_get_values(g))), 3), round(float(np.mean(v)), 3), round(float(np.max(v)), 3))
def lsa():
    B = "https://datalsasaf.lsasvcs.ipma.pt/PRODUCTS/"
    for d in ("MTG/", "MSG/", "EPS/"):
        s, l, t = leg(B + d); x = [a for a in l if a.endswith("/") and not a.startswith(("/", ".."))]; S("LSA", d, s, x)
        for p in x[:22]:
            u, k = B + d + p, 0
            while k < 5:
                s, l2, t2 = leg(u); y = [a for a in l2 if a.endswith("/") and not a.startswith(("/", "..")) and "PRODUCTS" not in a and a != "NATIVE/"] or [a for a in l2 if a == "NATIVE/"]; f = [a for a in l2 if re.search(r"\.(nc|bz2|h5|HDF5)$", a, re.I) or a.startswith(("NETCDF4", "HDF5", "S-LSA"))]
                if f and not y: break
                if not y: break
                n = [a for a in y if re.match(r"\d+/$", a)]; u += "NETCDF/" if "NETCDF/" in y else (n or y)[-1]; k += 1
            S("   ", d, p, u[len(B):], len(f), f[-1:] if f else l2[-2:])
            if f and p in x[:3]: s, h, b, _ = ia(u + f[-1], 60, cap=2000); S("      descărcare fără cont", s, len(b), b[:12], h.get("content-length"))
def imgw():
    R = "https://danepubliczne.imgw.pl/pl/datastore/"; L = lambda p: ia(R + "getFilesList", 120, P.urlencode(dict(productType="oper", path=p)).encode())[2].decode("utf8", "replace")
    d = lambda p: sorted({x for x in re.findall(r"(/?Oper/[A-Za-z0-9_./+-]+)", L(p)) if x != p}); S("IMGW dosare", d("/Oper"))
    for p in ("/Oper/COSMO/DanePubliczne_HVD", "/Oper/COSMO/COSMO_HVD_00", "/Oper/Nowcasting", "/Oper/Polrad/Produkty", "/Oper/Polrad/Produkty/HVD", "/Oper/Aktynometria", "/Oper/Aerologia"): q = d(p); S("  ", p, len(q), q[:8], q[-2:])
    for m, hh in (("ALARO", 24), ("AROME", 24)):
        t = L(f"/Oper/ALADIN/{m}_pub"); run = max(re.findall(r"fc(\d{8}_\d{2})\+\d{3}gl", t)); raw = ia(R + "getfiledown/" + f"Oper/ALADIN/{m}_pub/fc{run}+{hh:03d}gl", 240)[2]
        with tempfile.TemporaryFile() as f:
            f.write(raw); f.seek(0)
            while (g := ec.codes_grib_new_from_file(f)):
                c = ec.codes_get(g, "indicatorOfParameter")
                if c in (29, 99, 150, 154, 163, 164, 63, 62, 78, 79) or (c in (33, 34) and ec.codes_get(g, "level") == 10): v = ec.codes_get_values(g); v = v[v != ec.codes_get(g, "missingValue")]; S("  COD", m, run, c, ec.codes_get(g, "typeOfLevel"), ec.codes_get(g, "level"), ec.codes_get(g, "stepRange"), "min/med/max", *[round(float(x), 3) for x in (v.min(), v.mean(), v.max())])
                ec.codes_release(g)
    for tag in ("icon", "ICON"): s, h, b, _ = ia(f"https://tilesources-b.imgw.pl/{tag}/metadata.json", 30, n=1); S("tile", tag, s, b[:120])
def chmi():
    R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/"
    for hh in ("00/", "12/"):
        t = leg(R + hh)[2]; F = re.findall(r'href="(ALADLAMB4opendata_(\d{10})_([A-Z0-9_]+)\.grb\.bz2)">[^<]*</a>\s+(\S+ \S+)\s+(\d+)', t); run = max(f[1] for f in F); X = [f for f in F if f[1] == run]; S("CHMI", hh, run, len(X), "MB", round(sum(int(f[4]) for f in X) / 1e6), "scris", min(f[3] for f in X), max(f[3] for f in X)); 
        if hh == "00/": S("  suprafață", [f[2] for f in X if not re.match(r"P\d{5}", f[2])]); S("  niveluri hPa", sorted({int(f[2][1:6]) // 100 or 1000 for f in X if re.match(r"P\d{5}", f[2])}), sorted({f[2][6:] for f in X if re.match(r"P\d{5}", f[2])}))
        if hh == "00/":
            for p in ("SURFPREC_TOTAL", "CLSU_RAF_MOD_XFU", "SURFRESERV_NEIGE", "SURFRAINFALL", "SURFDIAG_FLASH", "CLS_VISICLD", "CLPVEIND_MOD_XFU"):
                q = [f for f in X if f[2] == p]
                if not q: S("  lipsește", p); continue
                raw = bz2.decompress(ia(R + hh + q[0][0], 300)[2]); o = []
                with tempfile.TemporaryFile() as f:
                    f.write(raw); f.seek(0); 
                    while (g := ec.codes_grib_new_from_file(f)): v = ec.codes_get_values(g); o.append((ec.codes_get(g, "stepType"), ec.codes_get(g, "stepRange"), ec.codes_get(g, "units"), ec.codes_get(g, "typeOfLevel"), ec.codes_get(g, "level"), round(float(v.mean()), 4), round(float(v.max()), 2))); ec.codes_release(g)
                S("  GRIB", p, len(o), o[0], o[min(24, len(o) - 1)], o[-1])
def diverse():
    s, h, b, _ = ia("https://api.open-meteo.com/v1/forecast?latitude=45.45&longitude=28.05&hourly=visibility,wind_gusts_10m,precipitation,snowfall,cape,freezing_level_height,soil_moisture_0_to_1cm,soil_temperature_0cm,lifted_index,convective_inhibition,weather_code&models=icon_eu,ecmwf_ifs025,chmi_aladin_central_europe&forecast_days=1"); S("Open-Meteo", s, {k: [v[0], v[12]] for k, v in json.loads(b)["hourly"].items() if k != "time"} if s == 200 else b[:300])
    S("Open-Meteo licență", curat(ia("https://open-meteo.com/en/licence")[2])[:1500]); S("Open-Meteo prețuri", [curat(x.encode()) for x in re.findall(r".{120}(?:10.?000|non-commercial).{160}", ia("https://open-meteo.com/en/terms")[2].decode("utf8", "replace"))][:4])
    for u, q in (("https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits", r"[^.]{0,120}(?:1 GB|100 GB|10 builds|10 minutes)[^.]{0,160}"), ("https://docs.github.com/en/actions/reference/limits", r"[^.]{0,140}(?:10 GB|1,000 requests|256 jobs|6 hours|15,000)[^.]{0,140}")): S("GitHub", u[-24:], [x.strip() for x in re.findall(q, curat(ia(u)[2]))][:9])
    for l in ("mf010.fwi",): s, h, b, _ = ia("https://maps.effis.emergency.copernicus.eu/effis?" + P.urlencode(dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers=l, query_layers=l, srs="EPSG:4326", bbox="28,45.4,28.2,45.6", width=11, height=11, x=5, y=5, info_format="text/plain", time=ACUM.strftime("%Y-%m-%d")))); S("EFFIS FWI", s, b[:300])
    for u in ("https://wis2-gdc.weather.gc.ca/collections/wis2-discovery-metadata/items?f=json&limit=100&q=Romania", "https://gdc.wis.cma.cn/collections/wis2-discovery-metadata/items?f=json&limit=100&q=Romania"):
        s, h, b, _ = ia(u)
        if s == 200: S("WIS2 GDC", [(f["id"], f["properties"].get("title", "")[:70]) for f in json.loads(b)["features"]]); break
        S("WIS2 GDC", s, b[:100])
    x = ia("https://lsa-saf.eumetsat.int/data/map-service/")[2].decode("utf8", "replace"); w = sorted(set(re.findall(r'https?://[^"\'\s<>]+[wW][mM][sS][^"\'\s<>]*', x))); S("LSA WMS", w[:14])
    for u in ("https://drought.emergency.copernicus.eu/tumbo/edo/download/", "https://drought.emergency.copernicus.eu/api/wms?service=WMS&request=GetCapabilities&version=1.3.0&map=DO_WMS", "https://hsaf.meteoam.it/User/Register"): s, h, b, _ = ia(u); S("ALT", u, s, curat(b)[:300])
for f in (anm, alaro, radar_anm, dwd, lsa, imgw, chmi, diverse):
    if f.__name__ in sys.argv[1:]: sigur(f)
