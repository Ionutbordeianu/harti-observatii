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
for f in (ec, hu, it, altele):
    S("=====", f.__name__)
    try: f()
    except Exception as x: S("eșec", f.__name__, repr(x)[:300])
