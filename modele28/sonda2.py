"""Detalii pentru sursele care răspund: ECMWF 0,1° din oglinda AWS, domeniile față de România și Galați, licențe, parametri."""
import json, re, io, subprocess, sys, zipfile, urllib.request as U, datetime as dt, collections
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "numpy", "netCDF4", "eccodes", "openpyxl"])
import numpy as np
S = lambda *a: print("MO|", *a, flush=True); GL = (45.43, 28.05); RO = [(48.25, 26.7), (43.65, 25.3), (46.1, 20.3), (45.2, 29.7), (45.43, 28.05), (44.43, 26.1), (46.77, 23.6)]
def b(u, n=None, h={}):
    for k in range(3):
        try: return U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0 harti-observatii", **h}), timeout=90).read(n)
        except Exception as e: er = e
    S("  eroare", u, repr(er)[:150]); return b""
D = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1); z = D.strftime("%Y%m%d")
def ec():
    import eccodes as e
    for host in ("https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com", "https://data.ecmwf.int/forecasts"):
        if "amazonaws" in host:
            for g in ("0p25", "0p1"):
                t = b(f"{host}/?list-type=2&prefix={z}/00z/ifs/{g}/oper/&max-keys=1000").decode("utf8", "replace"); K = re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)<.*?<Size>(\d+)<", t); st = sorted({int(m) for k, _, _ in K for m in re.findall(r"-(\d+)h-oper-fc.grib2", k)}); S("AWS", g, len(K), "fișiere; pași", st, "GB %.1f" % (sum(int(x[2]) for x in K) / 1e9), "publicate", min((x[1] for x in K), default=None), max((x[1] for x in K), default=None))
                for r in ("06z", "12z", "18z"): t2 = b(f"{host}/?list-type=2&prefix={z}/{r}/ifs/{g}/&delimiter=/&max-keys=50").decode("utf8", "replace"); S("   ", r, re.findall(r"<Prefix>([^<]+)</Prefix>", t2)[1:])
        for g in ("0p25", "0p1"):
            u = f"{host}/{z}/00z/ifs/{g}/oper/{z}000000-6h-oper-fc"; R = [json.loads(l) for l in b(u + ".index").decode("utf8", "replace").splitlines() if l.startswith("{")]
            if not R: continue
            S(host.split("/")[2], g, len(R), "câmpuri la +6 h; sol:", sorted({x["param"] for x in R if x["levtype"] == "sfc"})); N = collections.defaultdict(set); [N[x["param"]].add(int(x["levelist"])) for x in R if x["levtype"] == "pl"]; S("   niveluri de presiune", g, {k: sorted(v) for k, v in N.items()}); S("   sol/adâncime", g, sorted({x["param"] for x in R if x["levtype"] not in ("sfc", "pl")}))
            for p in ("tp", "2t"):
                x = [y for y in R if y["param"] == p]
                if not x: continue
                x = x[0]; m = b(u + ".grib2", h={"Range": f"bytes={x['_offset']}-{x['_offset'] + x['_length'] - 1}"})
                if m[:4] != b"" and m[:4] == b"GRIB"[:4] if False else m[:4].decode("latin1") == "GRIB": i = e.codes_new_from_message(m); n = e.codes_grib_find_nearest(i, *GL)[0]; S("   ", p, "Ni×Nj", e.codes_get(i, "Ni"), e.codes_get(i, "Nj"), "pas", e.codes_get(i, "iDirectionIncrementInDegrees"), "octeți", len(m), "la Galați", round(n.value, 5), "punct", round(n.lat, 3), round(n.lon, 3), "%.1f km" % n.distance)
        break
def inside(la, lo, n):
    la, lo = np.asarray(la, float), np.asarray(lo, float); la, lo = (np.meshgrid(la, lo, indexing="ij") if la.ndim == 1 else (la, lo)); d = lambda a, o: float(np.min(np.hypot((la - a) * 111.2, (lo - o) * 111.2 * np.cos(np.radians(a))))); S("   domeniu", n, la.shape, "lat %.2f–%.2f lon %.2f–%.2f" % (la.min(), la.max(), lo.min(), lo.max()), "cel mai apropiat punct, km: Galați %.1f;" % d(*GL), "România (Botoșani N, Dunăre S, Vest, Deltă, Galați, București, Cluj):", [round(d(*x), 1) for x in RO])
def hu():
    import netCDF4 as nc
    for m in ("AROME", "WRF", "MEANDER", "FOCUS"):
        f = "/tmp/%s.nc" % m; open(f, "wb").write(b(f"https://odp.met.hu/weather/nwp/latlon/lonlat-{m}.nc"))
        try: q = nc.Dataset(f); v = {k.lower(): k for k in q.variables}; la = q[v.get("lat") or v.get("latitude")][:]; lo = q[v.get("lon") or v.get("longitude")][:]; inside(la, lo, "HungaroMet " + m)
        except Exception as e: S(m, repr(e)[:200])
        j = b(f"https://odp.met.hu/weather/nwp/{m}/{m.lower()}.json", 1500).decode("utf8", "replace"); S("   json", re.sub(r"\s+", " ", j)[:900])
        if m in ("AROME", "WRF"): L = re.findall(r'href="([^"?/]+\.zip)"', b(f"https://odp.met.hu/weather/nwp/{m}/nc/00/").decode("utf8", "replace")); S("   fișiere", len(set(L)), sorted({re.sub(r"[-_]\d{8}.*", "", x) for x in L})[:60], sorted(set(L))[-1:] )
def it():
    J = json.loads(b("https://meteohub.agenziaitaliameteo.it/api/datasets"))
    for d in J:
        if d["id"] in ("BOLAM", "MOLOCH", "MOLOCH_AIM", "WRF", "ICON_2I_RUC"):
            P = [tuple(map(float, x.split())) for x in re.findall(r"-?\d+\.\d+ -?\d+\.\d+", d.get("bounding") or "")]; ins = lambda la, lo: sum(((y0 > la) != (y1 > la)) and lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0 for (x0, y0), (x1, y1) in zip(P, P[1:] + P[:1])) % 2 == 1; S("IT", d["id"], d["description"], {k: v for k, v in d.items() if "licen" in k.lower() or "attrib" in k.lower()}, "contur lon %.1f–%.1f lat %.1f–%.1f" % (min(x[0] for x in P), max(x[0] for x in P), min(x[1] for x in P), max(x[1] for x in P)) if P else "fără contur", "conține Galați/România:", [ins(*x) for x in RO] if P else None)
    for u in ("https://meteohub.agenziaitaliameteo.it/api/datasets/BOLAM", "https://meteohub.agenziaitaliameteo.it/api/datasets/BOLAM/opendata", "https://meteohub.agenziaitaliameteo.it/api/datasets/MOLOCH/opendata", "https://meteohub.agenziaitaliameteo.it/api/datasets/MOLOCH_AIM/opendata", "https://meteohub.agenziaitaliameteo.it/api/licenses", "https://meteohub.agenziaitaliameteo.it/api/attributions", "https://meteohub.agenziaitaliameteo.it/nwp/MOLOCH_AIM/"): S("IT", u, re.sub(r"<[^>]+>|\s+", " ", b(u, 6000).decode("utf8", "replace"))[:1300])
def altele():
    for u in ("https://opendata.shmu.sk/meteorology/weather/nwp/aladin/sk/", "https://opendata.shmu.sk/meteorology/weather/nwp/metadata/", "https://opendata.shmu.sk/meteorology/weather/nwp/aladin/sk/4.5km/", "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/", "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/", "https://opendata.dwd.de/weather/nwp/v1/", "https://opendata.dwd.de/weather/nwp/v1/m/", "https://dataset.api.hub.geosphere.at/v1/datasets", "https://dataset.api.hub.geosphere.at/v1/grid/forecast/nwp-v1-1h-2500m/metadata"): S(u, re.sub(r"<[^>]+>|\s+", " ", b(u, 60000).decode("utf8", "replace"))[:900])
    try:
        z = zipfile.ZipFile(io.BytesIO(b("https://meteo.arso.gov.si/uploads/probase/www/model/data/nwp_%s-0000.zip" % dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")))); S("ARSO", len(z.namelist()), z.namelist()[:4], "MB", sum(x.file_size for x in z.infolist()) / 1e6)
        import eccodes as e; open("/tmp/a.grb", "wb").write(z.read([x for x in z.namelist() if "grb" in x or "grib" in x or "." in x][0])); f = open("/tmp/a.grb", "rb"); P = set(); i = e.codes_grib_new_from_file(f); it = e.codes_grib_get_data(i); inside(np.array([x.lat for x in it]).reshape(-1, 1), np.array([x.lon for x in it]).reshape(-1, 1), "ARSO ALADIN")
        while i: P.add(e.codes_get(i, "shortName") + "@" + e.codes_get(i, "typeOfLevel")); i = e.codes_grib_new_from_file(f)
        S("   ARSO parametri", sorted(P))
    except Exception as x: S("ARSO", repr(x)[:300])
def ec2():
    import eccodes as e, time
    for g in ("0p1", "0p25"):
        for host in ("https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com", "https://storage.googleapis.com/ecmwf-open-data", "https://data.ecmwf.int/forecasts"):
            u = f"{host}/{z}/00z/ifs/{g}/oper/"; time.sleep(20); t = b(f"https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/?list-type=2&prefix={z}/00z/ifs/{g}/oper/&max-keys=400").decode("utf8", "replace"); K = re.findall(r"<Key>[^<]*/([^</]+)</Key>", t); S(g, "exemple", K[:6], len(K)); R = []
            c = [x for x in K if x.endswith(".index") and re.search(r"-6h-|-6h\b|-6-|_6h", x)] or [x for x in K if x.endswith(".index")][2:3] or [f"{z}000000-6h-oper-fc.index"]
            for x in c[:4]: q = [json.loads(l) for l in b(u + x).decode("utf8", "replace").splitlines() if l.startswith("{")]; R += q; S("  index", x, len(q), "MB %.1f" % (sum(y["_length"] for y in q) / 1e6))
            if not R: continue
            S(host.split("/")[2], g, len(R), "sol:", sorted({x["param"] for x in R if x["levtype"] == "sfc"})); N = collections.defaultdict(set); [N[x["param"]].add(int(x["levelist"])) for x in R if x["levtype"] == "pl"]; S("   presiune", g, {k: sorted(v) for k, v in N.items()}); S("   restul", g, sorted({(x["levtype"], x["param"]) for x in R if x["levtype"] not in ("sfc", "pl")}))
            for p in ("tp", "2t"):
                for x in [y for y in R if y["param"] == p][:1]:
                    m = b(u + c[0].replace(".index", ".grib2"), h={"Range": f"bytes={x['_offset']}-{x['_offset'] + x['_length'] - 1}"})
                    if m[:4] == b"GRIB": i = e.codes_new_from_message(m); n = e.codes_grib_find_nearest(i, *GL)[0]; S("   ", p, "grilă", e.codes_get(i, "Ni"), "×", e.codes_get(i, "Nj"), "pas", e.codes_get(i, "iDirectionIncrementInDegrees"), "octeți", len(m), "Galați", round(n.value, 5), round(n.lat, 3), round(n.lon, 3), "%.1f km" % n.distance)
            t = b(f"https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/?list-type=2&prefix={z}/12z/ifs/{g}/oper/&max-keys=1000").decode("utf8", "replace"); S("   12z", len(re.findall("<Key>", t)), sorted(set(re.findall(r"-(\d+)h?-", " ".join(re.findall(r"<Key>[^<]*/([^</]+)</Key>", t)))), key=int)[-12:], min(re.findall(r"<LastModified>([^<]+)", t), default=""), max(re.findall(r"<LastModified>([^<]+)", t), default="")); break
def bo():
    import eccodes as e
    J = json.loads(b("https://meteohub.agenziaitaliameteo.it/api/datasets/BOLAM/opendata")); S("BOLAM rulări", len(J), J[0]["date"], J[-1]["date"]); n = J[0]["filename"]
    for u in (f"https://meteohub.agenziaitaliameteo.it/api/opendata/{n}", f"https://meteohub.agenziaitaliameteo.it/api/datasets/BOLAM/opendata/{n}"):
        try: r = U.urlopen(U.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=120)
        except Exception as x: S(u, repr(x)[:120]); continue
        S(u, r.status, r.headers.get("Content-Length")); f = open("/tmp/b.grb", "wb"); tot = 0
        while tot < 400e6:
            c = r.read(1 << 20)
            if not c: break
            f.write(c); tot += len(c)
        f.close(); S("   citiți MB %.1f" % (tot / 1e6)); f = open("/tmp/b.grb", "rb"); P = collections.defaultdict(set); k = 0
        while True:
            try: i = e.codes_grib_new_from_file(f)
            except Exception as x: S("   sfârșit", repr(x)[:80]); break
            if not i: break
            P[(e.codes_get(i, "shortName"), e.codes_get(i, "typeOfLevel"), e.codes_get(i, "level"), e.codes_get(i, "stepType"))].add(e.codes_get(i, "stepRange")); k += 1
            if k == 1: S("   grilă", {q: e.codes_get(i, q) for q in ("gridType", "Ni", "Nj", "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees", "centre", "dataDate", "dataTime", "generatingProcessIdentifier")}); L = e.codes_grib_get_data(i); inside(np.array([x.lat for x in L]).reshape(-1, 1), np.array([x.lon for x in L]).reshape(-1, 1), "BOLAM")
            e.codes_release(i)
        S("   mesaje", k); [S("   ", *q, len(v), sorted(v, key=lambda x: int(re.split("-", str(x))[-1]))[:3], sorted(v, key=lambda x: int(re.split("-", str(x))[-1]))[-2:]) for q, v in sorted(P.items())]; break
    h = b("https://meteohub.agenziaitaliameteo.it/app/license").decode("utf8", "replace"); js = re.findall(r'src="([^"]+\.js)"', h); S("js", js)
    for u in ("https://meteohub.agenziaitaliameteo.it/api/license-groups", "https://meteohub.agenziaitaliameteo.it/api/licensegroups", "https://meteohub.agenziaitaliameteo.it/api/admin/licenses", "https://meteohub.agenziaitaliameteo.it/api/licences"): S(u, b(u, 1500)[:900])
    for x in js:
        t = b(x if x.startswith("http") else "https://meteohub.agenziaitaliameteo.it" + ("" if x.startswith("/") else "/app/") + x).decode("utf8", "replace"); S("  ", x, len(t), sorted(set(re.findall(r"/api/[a-z_\-/]+", t)))[:60], sorted(set(re.findall(r"[^\"']{0,60}CC[ -]BY[^\"']{0,80}", t)))[:12], sorted(set(re.findall(r"chunk-[A-Z0-9]+\.js", t)))[:5])
def sh():
    S(b("https://opendata.shmu.sk/meteorology/weather/nwp/metadata/OpenData_AladinSHMU_metadata.json").decode("utf8", "replace")[:3900])
def fin():
    import eccodes as e, time
    B = "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com"; u = f"{B}/{z}/00z/ifs/0p1/oper/{z}000000-6h-oper-fc-"
    for q in ("pl", "sfc"):
        for _ in range(6):
            t = b(u + q + ".index").decode("utf8", "replace")
            if t: break
            time.sleep(15)
        R = [json.loads(l) for l in t.splitlines() if l.startswith("{")]; N = collections.defaultdict(set); [N[x["param"]].add(int(x.get("levelist") or 0)) for x in R]; S("0p1", q, len(R), "MB %.1f" % (sum(x["_length"] for x in R) / 1e6), {k: sorted(v) for k, v in N.items()} if q == "pl" else "")
        for p in ("tp", "2t"):
            for x in [y for y in R if y["param"] == p]:
                for _ in range(6):
                    m = b(u + q + ".grib2", h={"Range": f"bytes={x['_offset']}-{x['_offset'] + x['_length'] - 1}"})
                    if m[:4] == b"GRIB": i = e.codes_new_from_message(m); n = e.codes_grib_find_nearest(i, *GL)[0]; S("   ", p, "grilă", e.codes_get(i, "Ni"), "×", e.codes_get(i, "Nj"), "pas", e.codes_get(i, "iDirectionIncrementInDegrees"), "octeți", len(m), "Galați", round(n.value, 5), round(n.lat, 3), round(n.lon, 3), "%.1f km" % n.distance); break
                    time.sleep(15)
    t = b("https://meteohub.agenziaitaliameteo.it/app/main.afbb817b1da3acfa.js").decode("utf8", "replace") or b("https://meteohub.agenziaitaliameteo.it/main.afbb817b1da3acfa.js").decode("utf8", "replace"); v = set()
    for m in re.finditer(r"BOLAM|Bolam|ISAC|CC BY-ND|ODbL|license_group|LicenseGroup", t): v.add(re.sub(r"\s+", " ", t[max(0, m.start() - 160):m.end() + 240]))
    S("main.js", len(t), len(v)); [S("  ", x) for x in sorted(v)[:16]]
    for l in ("en", "it"): S("ISAC", l, [re.sub(r"<[^>]+>|\s+", " ", x)[:500] for x in re.findall(r"(?is)(?:GFS|licens|Creative|disclaimer).{0,500}", b("https://www.isac.cnr.it/dinamica/projects/forecasts/index.html").decode("latin1"))][:6]); break
    j = json.loads(b("https://opendata.shmu.sk/meteorology/weather/nwp/metadata/OpenData_AladinSHMU_metadata.json").decode("utf8", "replace")); S("SHMU", json.dumps(j, ensure_ascii=False)[:2600])
    k = re.findall(r'href="([^"?/]+)"', b("https://opendata.shmu.sk/meteorology/weather/nwp/aladin/sk/4.5km/%s/0000/" % z).decode("utf8", "replace")); S("SHMU fișiere", len(k), k[:3])
    for x in [x for x in k if "gr" in x][:1]:
        f = b("https://opendata.shmu.sk/meteorology/weather/nwp/aladin/sk/4.5km/%s/0000/%s" % (z, x)); i = e.codes_new_from_message(f); L = e.codes_grib_get_data(i); inside(np.array([y.lat for y in L]).reshape(-1, 1), np.array([y.lon for y in L]).reshape(-1, 1), "SHMU ALADIN")
S("=====", "fin")
try: fin()
except Exception as x: S("eșec", repr(x)[:300])
