import bz2, sys, os, hashlib, subprocess, tempfile, base64; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "inventar"))
from comun import *; import numpy as np, eccodes as ec
def mesaje(raw, geo=None):
    with tempfile.TemporaryFile() as f:
        f.write(raw); f.seek(0)
        while (g := ec.codes_grib_new_from_file(f)):
            G = lambda k: ec.codes_get(g, k) if ec.codes_is_defined(g, k) else None; v = ec.codes_get_values(g); la, lo = geo if geo else tuple(ec.codes_get_array(g, k) for k in ("latitudes", "longitudes")); geo = (la, np.where(lo > 180, lo - 360, lo)); yield G, v, *geo; ec.codes_release(g)
RO = lambda la, lo: (la > 43.6) & (la < 48.3) & (lo > 20.2) & (lo < 29.8)
def aladin():
    geo = None
    R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/"
    for u in (R, "https://opendata.chmi.cz/meteorology/weather/", R + "Lambert_2.3km/"): S("CHMI", u, [x for x in leg(u)[1] if not x.startswith(("/", ".."))][:30])
    for x in [x for x in leg(R)[1] if re.search(r"\.(txt|md|html?|csv|json|pdf)$", x, re.I)]:
        b = ia(R + x)[2]; S("  DOC", x, len(b), hashlib.sha256(b).hexdigest()[:16])
        if x.lower().endswith("pdf"): open("/tmp/d.pdf", "wb").write(b); b = subprocess.run(["pdftotext", "-layout", "/tmp/d.pdf", "-"], capture_output=True).stdout
        t = b.decode("utf8", "replace"); [S("     ", l.strip()[:300]) for l in t.splitlines() if re.search(r"PREC|RAIN|NEIGE|SNOW|accum|kumul|úhrn|srážk|CAPE|RAF|gust|náraz", l, re.I)][:60]
    t = leg(R + "Lambert_2.3km/00/")[2]; F = re.findall(r'href="(ALADLAMB4opendata_(\d{10})_([A-Z0-9_]+)\.grb\.bz2)"', t); run = max(f[1] for f in F); N = sorted({f[2] for f in F if f[1] == run}); S("rulare", run, "CAPE/convecție", [n for n in N if re.search("CAPE|CIN|CIEN|FLASH", n)], "PREC", [n for n in N if re.search("PREC|RAIN|NEIGE|SNOW|GRAUP", n)])
    D = {}
    for p in [n for n in N if re.search(r"^SURFPREC_TOTAL$|^SURFRAINFALL$|CAPE", n)]:
        b = ia(R + "Lambert_2.3km/00/" + "ALADLAMB4opendata_%s_%s.grb.bz2" % (run, p), 300)[2]; X = []; st = []
        for G, v, la, lo in mesaje(bz2.decompress(b), geo): geo = (la, lo); k = RO(la, lo); X.append(np.where(v[k] > 9e3, np.nan, v[k]) if "CAPE" not in p else v[k]); st.append(int(G("step") if G("step") is not None else len(st))); hd = {q: G(q) for q in ("name", "shortName", "parameterName", "units", "stepType", "typeOfStatisticalProcessing", "discipline", "parameterCategory", "parameterNumber", "indicatorOfParameter", "table2Version", "typeOfLevel", "level", "bitsPerValue", "binaryScaleFactor", "decimalScaleFactor")}
        X = np.array(X); D[p] = X; S("ALADIN", p, "sha256", hashlib.sha256(b).hexdigest()[:16], X.shape, "termene", st[0], st[1], "…", st[-1], hd)
        if re.search("PREC|RAIN|SNOW|GRAUP", p):
            d = np.diff(X, axis=0); w = X[-1] > .1; q = np.array([2. ** (hd["binaryScaleFactor"] or 0) / 10 ** (hd["decimalScaleFactor"] or 0)]); S("   pe CELULĂ în România: celule", X.shape[1], "| celule care scad vreodată", int((d < 0).any(0).sum()), "| cea mai mare scădere", float(d.min()), "pas de împachetare ~", float(q[0]), "| scăderi peste 0,01 mm:", int((d < -.01).any(0).sum()))
            oprit = (d[:-3] > .05) & (abs(d[1:-2]) < .01) & (abs(d[2:-1]) < .01) & (abs(d[3:]) < .01); S("   celule cu ploaie care s-a oprit ≥ 3 h și valoarea a rămas pe loc (un câmp instantaneu ar fi revenit la 0):", int(oprit.any(0).sum()), "| celule ude la final", int(w.sum()), "| prima oră, maxim", float(X[0].max()), float(X[1].max()), "ultima", float(X[-1].max()), "| cea mai mare creștere orară", float(d.max()))
    if "SURFPREC_TOTAL" in D and "SURFRAINFALL" in D: d = D["SURFPREC_TOTAL"] - D["SURFRAINFALL"]; S("   total − ploaie: min", float(d.min()), "max", float(d.max()))
def ecmwf():
    B = "https://data.ecmwf.int/forecasts/"; z = ACUM - dt.timedelta(hours=10); r = z.replace(hour=z.hour // 12 * 12); base = f"{B}{r:%Y%m%d}/{r:%H}z/ifs/0p25/oper/"; idx = sorted({x.split("/")[-1] for x in leg(base)[1] if x.endswith(".index")}, key=lambda q: int(re.search(r"-(\d+)h", q)[1])); I = {}
    for q in idx: I[int(re.search(r"-(\d+)h", q)[1])] = (q, [json.loads(l) for l in ia(base + q)[2].decode().splitlines() if l.strip()])
    S("ECMWF", base, "pași", list(I)); g = {}
    for k, (q, J) in I.items():
        for j in J:
            if re.search("fg|cape|cin", j["param"]): g.setdefault(j["param"], []).append(k)
    S("  parametri rafală/CAPE și pașii la care există", {k: (len(v), v[0], v[-1]) for k, v in g.items()})
    def cam(k, p):
        q, J = I[k]; j = [j for j in J if j["param"] == p]
        if not j: return None
        j = j[0]; return next(mesaje(ia(base + q.replace(".index", ".grib2"), h={"Range": "bytes=%d-%d" % (j["_offset"], j["_offset"] + j["_length"] - 1)})[2]))
    A = {}
    for k in (3, 24, 48, 90, 93, 96, 120, 144, 150, 240):
        if k not in I: continue
        o = {}
        for p in ("10fg", "10fg3", "10u", "10v"):
            x = cam(k, p)
            if x: G, v, la, lo = x; o[p] = v; A[k, p] = v
            if x and "fg" in p: S("  +%d" % k, p, {q: G(q) for q in ("name", "stepType", "startStep", "endStep", "lengthOfTimeRange", "indicatorOfUnitForTimeRange", "typeOfStatisticalProcessing", "bitsPerValue")})
        ws = np.hypot(o["10u"], o["10v"]); s = "" 
        if "10fg" in o: s += " 10fg/vânt instantaneu mediana %.2f; 10fg < vânt instantaneu în %.2f %% din puncte;" % (np.median(o["10fg"][ws > 3] / ws[ws > 3]), 100 * (o["10fg"] < ws - .1).mean())
        if "10fg" in o and "10fg3" in o: d = o["10fg3"] - o["10fg"]; s += " 10fg3−10fg: identice %.1f %%, 10fg3 mai mare cu >0,2 m/s în %.1f %%, 10fg mai mare în %.2f %%, medie %.2f" % (100 * (abs(d) < .13).mean(), 100 * (d > .2).mean(), 100 * (d < -.2).mean(), d.mean())
        S("  +%d" % k, s)
    for a, b in ((21, 24), (45, 48), (93, 96), (141, 144)):                 # maximul pe 3 h ar trebui să fie ≥ vântul mediu de la ÎNCEPUTUL intervalului aproape peste tot; un maxim pe 1 h nu
        u, v, f = cam(a, "10u"), cam(a, "10v"), cam(b, "10fg") or cam(b, "10fg3")
        if u and v and f: w = np.hypot(u[1], v[1]); m = w > 5; S("  rafala de la +%d față de vântul de la +%d: rafală mai mică decât vântul de la început în %.1f %% din puncte (vânt > 5 m/s)" % (b, a, 100 * (f[1][m] < w[m]).mean()))
    for p in ("mucape", "cape", "mlcape50", "mlcape100", "mxcape6", "mucin"):
        x = cam(24, p)
        if x: G, v, la, lo = x; k = RO(la, lo); S("  CAPE ECMWF", p, {q: G(q) for q in ("name", "units", "typeOfLevel", "level", "topLevel", "bottomLevel", "paramId")}, "România min/medie/max", v[k].min(), round(float(v[k].mean()), 1), v[k].max(), "lipsă", int((v[k] > 9e3).sum()))
def doc():
    for u, q in (("https://www.dwd.de/DWD/forschung/nwv/fepub/icon_database_main.pdf", r"CAPE_ML|CAPE_CON|CIN_ML|VMAX_10M|TOT_PREC|mixed layer CAPE|50 ?hPa"), ("https://user.eumetsat.int/s3/eup-strapi-media/LI_Level_2_Data_Operational_Dissemination_Validation_Report_pub2_bd35cd8ccf.pdf", r"false alarm|detection efficiency|limitation|known|cloud-to-ground|confidence"), ("https://user.eumetsat.int/s3/eup-strapi-media/MTG_LI_Level_2_Format_Specification_12c067c926.pdf", r"accumulated_flash|flash_accum|filter_conf|duration|number_of_(events|groups)|flash_time|group_time|UTC")):
        s, h, b, d = ia(u, 200); S("DOC", u, s, len(b), hashlib.sha256(b).hexdigest()[:16]); open("/tmp/x.pdf", "wb").write(b); t = subprocess.run(["pdftotext", "-layout", "/tmp/x.pdf", "-"], capture_output=True).stdout.decode("utf8", "replace").splitlines(); n = 0; ult = -9
        for i, l in enumerate(t):
            if re.search(q, l, re.I) and i > ult + 2 and n < 26: S("   ", i, " / ".join(re.sub(r"\s+", " ", y).strip()[:190] for y in t[i:i + 4] if y.strip())); n += 1; ult = i
    b = ia("https://user.eumetsat.int/resources/user-guides/mtg-li-level-2-data-guide", 100)[2].decode("utf8", "replace"); t = re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", b, flags=re.S))
    for q in ("false", "intra-cloud", "cloud-to-ground", "limitation", "filter confidence", "10 minutes", "30 seconds", "parallax", "not provide"): S("  LI ghid:", q, [t[max(0, m.start() - 160):m.end() + 200] for m in list(re.finditer(q, t, re.I))[:2]])
def palete():
    J = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "exemple", "palete_precipitatii.json"))); OK = [v["praguri"] for k, v in J.items() if isinstance(v, dict)]
    for m in ("harti-aladin", "harti-icon", "harti-ecmwf", "harti-meteo"):
        B = f"https://ionutbordeianu.github.io/{m}/"; s, h, b, _ = ia(B); T = {"index": b.decode("utf8", "replace")}; S("PAGINA", m, s, len(b), hashlib.sha256(b).hexdigest()[:16], h.get("last-modified"))
        for x in set(re.findall(r'(?:src|href)="([^":?]+\.(?:js|json|html))', T["index"])): q = ia(B + x); T[x] = q[2].decode("utf8", "replace") if q[0] == 200 and len(q[2]) < 4e6 else ""
        S("   fișiere", {k: len(v) for k, v in T.items()})
        for n, t in T.items():
            for r in re.finditer(r"[\"']?(\w+)[\"']?\s*:\s*\{\s*[\"']?bp[\"']?\s*:\s*(\[[^\]]*\])\s*,\s*[\"']?c[\"']?\s*:\s*(\[\[.*?\]\])", t):
                try: bp, c = json.loads(r[2]), json.loads(r[3])
                except ValueError: continue
                for k, v in J.items():
                    if isinstance(v, dict) and (r[1] in ("pr", "ps") or bp == v["praguri"]): S("   ", n, "scara", r[1], "vs", k, "praguri", bp == v["praguri"], "culori", c == v["rgba"], "" if bp == v["praguri"] else (bp, c) if r[1] in ("pr", "ps") else "")
            for q in (r"[^\n]{0,160}(?:OM\.pr\b|OM\.ps\b)[^\n]{0,200}", r"[^\n]{0,80}(?:mm/3|mm/6|cumul|Precipita)[^\n]{0,160}"): [S("      ", n, re.sub(r"\s+", " ", x)[:360]) for x in re.findall(q, t)[:9]]
def h40b():
    b = None; W = "https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE&subset=Lat(43.4,48.6)&subset=Long(20.0,30.0)&subset=time(%222026-12-24T12:50:00.000Z%22)"
    s, h, b, d = ia(W, 120); S("H40B", s, len(b), hashlib.sha256(b).hexdigest()); x = base64.b64encode(b).decode(); [S("B64", i, x[i:i + 1500]) for i in range(0, len(x), 1500)]
    import tifffile; p = tifffile.TiffFile(io.BytesIO(b)).pages[0]; S("etichete", {t.name: str(t.value)[:200] for t in p.tags.values()})
    s, h, b, d = ia("https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=DescribeCoverage&coverageId=mtg_fd__h40b", 100); S("DescribeCoverage", s, re.sub(r"\s+", " ", b.decode("utf8", "replace"))[:3800])
def istoric():
    # ce rămâne descărcabil în urmă, separat de „funcționează acum”
    for u in ("https://opendata.meteoromania.ro/radar/BUC/", "https://opendata.geo.meteoromania.ro/observatii/", "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/TOT_PREC/r/", "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/", "https://data.ecmwf.int/forecasts/"):
        s, l, t = leg(u); q = sorted(re.findall(r"20\d{2}-?\d{2}-?\d{2}T?\d{0,4}", t)); S("ISTORIC", u, s, len(l), q[0] if q else None, q[-1] if q else None, len(set(x[:10] for x in q)))
    for z in (0, 1, 2, 7, 30, 150):
        d = ACUM - dt.timedelta(days=z, hours=2); o = d.replace(minute=0); s = ia(o.strftime("https://s3.r1.cloud.eumetsat.int/openradar-24h/%Y/%m/%d/OPERA/COMP/OPERA@%Y%m%dT%H%M@0@ACRR.h5"), 60, n=1)[0]; e = ia(f"https://data.ecmwf.int/forecasts/{d:%Y%m%d}/00z/ifs/0p25/oper/", 30, n=1)[0]; w = ia("https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE&subset=Lat(45,45.5)&subset=Long(25,25.5)&subset=time(%22" + (d - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:00:00.000Z") + "%22)", 90, n=1)[0]; g = ia("https://raw.githubusercontent.com/Ionutbordeianu/harti-observatii/main/README.md", 20, n=1)[0]; S("  acum", z, "zile: OPERA 24h", s, "ECMWF", e, "H40B WCS", w)
sigur({"aladin": aladin, "ecmwf": ecmwf, "doc": doc, "palete": palete, "h40b": h40b, "istoric": istoric}[sys.argv[1]])
