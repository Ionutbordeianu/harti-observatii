import bz2, tempfile
from collections import OrderedDict
import numpy as np, eccodes as ec
from comun import *
RO = (43.6, 48.3, 20.2, 29.8)
def citeste(raw, eticheta, maxim=400):
    D = OrderedDict(); grile = {}; nm = 0
    with tempfile.TemporaryFile() as f:
        f.write(raw); f.seek(0)
        while (g := ec.codes_grib_new_from_file(f)):
            nm += 1; G = lambda k, d=None: (ec.codes_get(g, k) if ec.codes_is_defined(g, k) else d)
            try:
                k = (G("shortName"), G("name"), G("units"), G("typeOfLevel"), G("stepType"), "%s-%s" % (G("startStep"), G("endStep")), "%s/%s/%s" % (G("discipline", "t" + str(G("table2Version", ""))), G("parameterCategory", ""), G("parameterNumber", G("indicatorOfParameter", ""))))
                gr = (G("gridType"), G("Ni"), G("Nj"), G("latitudeOfFirstGridPointInDegrees"), G("longitudeOfFirstGridPointInDegrees"), G("latitudeOfLastGridPointInDegrees"), G("longitudeOfLastGridPointInDegrees"), G("iDirectionIncrementInDegrees"), G("jDirectionIncrementInDegrees"), G("DxInMetres"), G("numberOfDataPoints")); 
                if gr not in grile:
                    try:
                        la, lo, v = ec.codes_grib_get_data and (None, None, None)
                    except Exception: pass
                    try:
                        la, lo = ec.codes_get_array(g, "latitudes"), ec.codes_get_array(g, "longitudes"); lo = np.where(lo > 180, lo - 360, lo); v = ec.codes_get_values(g); ok = np.isfinite(v) & (v != ec.codes_get(g, "missingValue")); m = (la >= RO[0]) & (la <= RO[1]) & (lo >= RO[2]) & (lo <= RO[3]); lat_ = np.round((la[m & ok] - RO[0]) / .25).astype(int); lon_ = np.round((lo[m & ok] - RO[2]) / .25).astype(int); cel = len(set(zip(lat_.tolist(), lon_.tolist()))); grile[gr] = dict(la=(round(float(la.min()), 2), round(float(la.max()), 2)), lo=(round(float(lo.min()), 2), round(float(lo.max()), 2)), acoperire_dreptunghi_Romania_proc=round(100 * cel / (20 * 39.4)))
                    except Exception as e: grile[gr] = repr(e)[:80]
                D.setdefault(k, []).append(G("level"))
            except Exception as e: S("  mesaj necitit", repr(e)[:120])
            ec.codes_release(g)
    S("FISIER", eticheta, "octeți", len(raw), "mesaje", nm); [S("  GRILA", a, b) for a, b in grile.items()]
    for k, l in list(D.items())[:maxim]: S("  C", "|".join(map(str, k)), "niveluri", sorted(set(l)) if len(set(l)) < 45 else "%d: %s…%s" % (len(set(l)), min(l), max(l)))
def anm():
    R = "https://opendata.geo.meteoromania.ro/"
    for p in ("", "modele-numerice/"):
        s, l, t = leg(R + p); S("ANM", p or "/", s, l[:60])
    s, l, t = leg(R + "modele-numerice/"); sub = [x for x in l if x.endswith("/") and not x.startswith(("/", "."))] or [x for x in l if "modele" in x]
    for d in sub[:8]:
        s, l2, t2 = leg(R + "modele-numerice/" + d if not d.startswith("/") else R[:-1] + d); S("  ", d, s, len(l2), l2[:4], l2[-4:]); S("   ", re.sub(r"<[^>]+>|\s+", " ", t2)[-700:])
        L = [x for x in l2 if x.endswith("/") and ".." not in x and not x.startswith("/")]
        for x in L[-4:]:
            s, l3, t3 = leg(R + "modele-numerice/" + d + x); S("     ", x, len(l3), l3[-3:], re.sub(r"<[^>]+>|\s+", " ", t3)[-260:])
def chmi():
    R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/"; s, l, t = leg(R); S("CHMI", s, l)
    for d in [x for x in l if x.endswith("/") and not x.startswith(("/", "."))]:
        s, l2, t2 = leg(R + d); S("  ", d, l2[:30])
        x = [y for y in l2 if y.endswith("/") and not y.startswith(("/", "."))]
        if x:
            s, l3, t3 = leg(R + d + x[0]); S("    ", x[0], len(l3)); rows = re.findall(r'href="([^"]+)">[^<]*</a>\s+(\S+ \S+)\s+(\S+)', t3); [S("      ", *r) for r in rows[:140]]
            for y in [r[0] for r in rows if re.search(r"PRECIP|RAFAL|GUST|SNOW|CAPE|CLSMI|CLSVE", r[0], re.I)][:5]:
                s, h, b, dd = ia(R + d + x[0] + y, 240, cap=40_000_000); 
                try: citeste(bz2.decompress(b) if y.endswith("bz2") else b, d + y, 8)
                except Exception as e: S("       ", y, s, len(b), repr(e)[:120])
def ecmwf():
    B = "https://data.ecmwf.int/forecasts/"
    for k in range(4):
        z = ACUM - dt.timedelta(hours=9 + 12 * k); r = z.replace(hour=z.hour // 12 * 12); base = f"{B}{r:%Y%m%d}/{r:%H}z/"; s, l, t = leg(base)
        if s == 200: break
    S("ECMWF", base, s, l)
    for m in ("ifs/0p25/", "aifs-single/0p25/", "aifs-ens/0p25/"):
        s, l, t = leg(base + m); S(" ", m, s, [x.rstrip("/").split("/")[-1] for x in l])
        for st in ("oper", "enfo", "wave"):
            s, l2, t2 = leg(base + m + st + "/"); idx = sorted({x.split("/")[-1] for x in l2 if x.endswith(".index")}, key=lambda q: int((re.search(r"-(\d+)h", q) or [0, 0])[1]))
            if not idx: continue
            S("  ", m, st, "termene", [int((re.search(r"-(\d+)h", q) or [0, 0])[1]) for q in idx])
            for q in [x for x in idx if re.search(r"-(24|240|360)h", x)][:3]:
                b = ia(base + m + st + "/" + q)[2].decode(); J = [json.loads(z) for z in b.splitlines() if z.strip()]; D = {}
                for j in J: D.setdefault((j["param"], j["levtype"]), [set(), set(), set(), 0]); v = D[(j["param"], j["levtype"])]; v[0].add(str(j.get("levelist", ""))); v[1].add(j["step"]); v[2].add(str(j.get("number", ""))); v[3] += j["_length"]
                S("    ", q, "câmpuri", len(J), "MB", round(sum(j["_length"] for j in J) / 1e6)); 
                for a, v in sorted(D.items(), key=lambda q: q[0][1]): S("      ", a[0], a[1], "niveluri", sorted(v[0], key=lambda x: int(x or 0)), "pas", sorted(v[1]), "membri", len(v[2]), "MB %.1f" % (v[3] / 1e6))
    # semnificația câmpurilor acumulate și a rafalei
    q = [x for x in leg(base + "ifs/0p25/oper/")[1] if re.search(r"-24h-oper-fc\.index", x)]
    if q:
        n = q[0].split("/")[-1]; J = [json.loads(z) for z in ia(base + "ifs/0p25/oper/" + n)[2].decode().splitlines()]; raw = b""
        for j in J:
            if j["levtype"] in ("sfc", "sol"): raw += ia(base + "ifs/0p25/oper/" + n.replace(".index", ".grib2"), h={"Range": "bytes=%d-%d" % (j["_offset"], j["_offset"] + j["_length"] - 1)})[2]
        citeste(raw, "ECMWF IFS +24 h, suprafață")
def dwd():
    for m, ore in (("icon-eu", "00"), ("icon", "00"), ("icon-eu-eps", "00"), ("icon-d2", "00")):
        R = f"https://opendata.dwd.de/weather/nwp/{m}/grib/{ore}/"; s, l, t = leg(R); par = [x.strip("/") for x in l if x.endswith("/") and not x.startswith(("/", "."))]; S("DWD", m, s, len(par), par)
        for p in [x for x in ("tot_prec", "vmax_10m", "t_2m", "tmax_2m", "tmin_2m", "t_g", "td_2m", "h_snow", "snow_gsp", "rho_snow", "ww", "cape_ml", "cape_con", "cin_ml", "vis", "clct", "pmsl", "lpi_con_max", "lpi_max", "tqv", "twater", "sdi_2", "uh_max", "dbz_cmax", "echotop", "htop_con", "htop_sc", "hbas_con", "ceiling", "hzerocl", "snowlmt", "t_so", "w_so", "smi", "aswdir_s", "aswdifd_s", "rain_gsp", "rain_con", "snow_con", "grau_gsp", "prr_gsp", "prs_gsp", "u_10m", "relhum_2m", "fi", "t", "u", "relhum", "omega") if x in par]:
            s, l2, t2 = leg(R + p + "/"); f = [x for x in l2 if x.endswith(".bz2") and ("regular-lat-lon" in x or "eps" in m or "icosahedral" in x)]; st = sorted({int(x) for x in re.findall(r"_(\d{3})_", " ".join(f))}); r = re.findall(r'_(\d{3})_[^"]*">[^<]*</a>\s+(\S+ \S+)\s+(\S+)', t2); z = [int(x[2]) for x in r if x[2].isdigit()]; S("  P", m, p, "fișiere", len(f), "termene %d…%d (%d)" % (st[0], st[-1], len(st)) if st else "", "MB pe rulare", round(sum(z) / 1e6, 1), "ultimul scris", max([x[1] for x in r], default=None))
            if m == "icon-eu":
                q = [x for x in f if "_024_" in x]; 
                if q:
                    try: citeste(bz2.decompress(ia(R + p + "/" + q[0])[2]), f"icon-eu {p} +24", 3)
                    except Exception as e: S("   ", q[0], repr(e)[:100])
def imgw():
    R = "https://danepubliczne.imgw.pl/pl/datastore/"; L = lambda p: ia(R + "getFilesList", 120, P.urlencode(dict(productType="oper", path=p)).encode())
    vazut = []
    def mergi(p, ad):
        s, h, b, d = L(p); t = b.decode("utf8", "replace"); sub = sorted(set(re.findall(r"(?:data-path|path|data-dir)=[\"']([^\"']+)[\"']", t)) | {x for x in re.findall(r"(/?Oper/[A-Za-z0-9_./+-]+)", t)}); S("IMGW", p, s, len(t), "legături", len(sub), sub[:12], "" if sub else re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", t))[:900]); vazut.append((p, t)); return t
    for p in ("/", "/Oper", "/Oper/ALADIN", "/Oper/ALADIN/ALARO_pub", "/Oper/ALADIN/AROME_pub", "/Oper/COSMO", "/Oper/ICON", "/Oper/WRF", "/Oper/Synop", "/Oper/Polrad"): mergi(p, 0)
    for m in ("ALARO", "AROME"):
        t = L(f"/Oper/ALADIN/{m}_pub")[2].decode("utf8", "replace"); f = re.findall(r"fc(\d{8}_\d{2})\+(\d{3})gl\S*", t); run = max(a for a, b in f); H = sorted(int(b) for a, b in f if a == run); S("IMGW", m, "rulări", sorted({a for a, b in f}), "termene", H); nume = sorted(set(re.findall(r"[A-Za-z0-9_./+-]*fc" + run + r"\+[A-Za-z0-9_.+-]+", t)))[:4]; S("  nume", nume)
        for h in (6, 24):
            u = "getfiledown/" + P.quote(f"Oper/ALADIN/{m}_pub/fc{run}+{h:03d}gl")
            for c in (u, u + "ob", u + "ob_pub"):
                s, hh, b, d = ia(R + c, 240)
                if s == 200 and b[:4] == b"GRIB": citeste(b, f"IMGW {m} {run} +{h}"); break
            else: S("  nedescărcat", c, s, b[:100])
import sys
if __name__ == "__main__":
  for f in (anm, chmi, ecmwf, dwd, imgw):
    if f.__name__ in sys.argv[1:]: sigur(f)
