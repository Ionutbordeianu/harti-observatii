"""Resurse măsurate pe un pas al fiecărei surse: octeți, descărcare, decodare și decupare pe România, memorie, mărimea rezultatului. Un proces separat pentru fiecare."""
import sys, os, time, json, subprocess, resource, io, gzip, re, bz2, tempfile, shutil, zipfile, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "inventar"))
P_ = ["aladin", "ecmwf", "icon", "h40b", "li", "ctth", "gii", "opera", "radar"]
if len(sys.argv) < 2:
    for p in P_:
        r = subprocess.run([sys.executable, __file__, p], capture_output=True, text=True, timeout=700); t = r.stdout.strip().splitlines()[-1:] or [r.stderr.strip()[-300:]]
        for s in [v for k, v in os.environ.items() if k.startswith("EUMETSAT_") and v]: t[0] = t[0].replace(s, "***")
        print("RS|", p, t[0], flush=True); [print("RS|   ", l, flush=True) for l in r.stdout.splitlines() if l.startswith("INC")]
    sys.exit()
from comun import *; import numpy as np
T = {"desc": 0., "oct": 0, "n": 0}
def d(u, **k):
    t = time.time(); s, h, b, _ = ia(u, 300, **k); T["desc"] += time.time() - t; T["oct"] += len(b); T["n"] += 1
    if s not in (200, 206): raise SystemExit("cod %s %s" % (s, u[-80:]))
    return b
def grib(raw, n=None):
    import eccodes as ec
    with tempfile.TemporaryFile() as f:
        f.write(raw); f.seek(0)
        while (g := ec.codes_grib_new_from_file(f)): yield ec, g; ec.codes_release(g)
def mag(cid):
    import eumdac; from eumdac.token import v1_urls; from datetime import datetime, timedelta, timezone
    E = os.environ; ds = eumdac.DataStore(eumdac.AccessToken((E["EUMETSAT_KEY"], E["EUMETSAT_SECRET"]), urls=v1_urls())); now = datetime.now(timezone.utc).replace(tzinfo=None); L = sorted((x for x, _ in zip(ds.get_collection(cid).search(dtstart=now - timedelta(hours=2), dtend=now), range(30))), key=lambda x: x.sensing_start); D = tempfile.mkdtemp(); f = D + "/p"; t = time.time()
    with L[-1].open() as r, open(f, "wb") as w: shutil.copyfileobj(r, w)
    T["desc"] += time.time() - t; T["oct"] += os.path.getsize(f); T["n"] += 1
    if zipfile.is_zipfile(f): zipfile.ZipFile(f).extractall(D)
    import h5py, hdf5plugin; return [h5py.File(g) for g in sorted(glob.glob(D + "/**/*", recursive=True)) if os.path.isfile(g) and h5py.is_hdf5(g)]
def geos(h):                                            # decupaj pe România după unghiurile grilei FCI
    x, y = h["x"], h["y"]; return x, y
p = sys.argv[1]; t0 = time.time(); out = b""
if p == "aladin":
    R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/00/"; q = re.findall(r'href="(ALADLAMB4opendata_\d{10}_SURFPREC_TOTAL\.grb\.bz2)"', d(R).decode()); raw = bz2.decompress(d(R + sorted(q)[-1])); A = []; k = None
    for ec, g in grib(raw):
        if k is None: la, lo = ec.codes_get_array(g, "latitudes"), ec.codes_get_array(g, "longitudes"); lo = np.where(lo > 180, lo - 360, lo); k = (la > 43.5) & (la < 48.4) & (lo > 20) & (lo < 30)
        A.append(np.round(ec.codes_get_values(g)[k] * 10).astype("<i2"))
    out = np.array(A).tobytes(); what = "precipitații, toată rularea de 72 h, 1 câmp"
elif p == "ecmwf":
    z = ACUM - dt.timedelta(hours=10); B = f"https://data.ecmwf.int/forecasts/{z:%Y%m%d}/{z.hour//12*12:02d}z/ifs/0p25/oper/{z:%Y%m%d}{z.hour//12*12:02d}0000-"; A = []
    for h in range(3, 73, 3):
        J = [json.loads(l) for l in d(B + f"{h}h-oper-fc.index").decode().splitlines() if l.strip()]; j = next(j for j in J if j["param"] == "tp"); raw = d(B + f"{h}h-oper-fc.grib2", h={"Range": "bytes=%d-%d" % (j["_offset"], j["_offset"] + j["_length"] - 1)})
        for ec, g in grib(raw): A.append(np.round(ec.codes_get_values(g).reshape(721, 1440)[166:187, 800:842] * 1e4).astype("<i2"))
    out = np.array(A).tobytes(); what = "precipitații, 24 de termene până la +72 h, 1 câmp"
elif p == "icon":
    R = "https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/TOT_PREC/r/"; r = sorted(x for x in leg(R)[1] if re.search(r"20\d\d", x))
    t = r[-2]; u = R + t.split("/r/")[-1].strip("/") + "/s/"; s = sorted(x for x in leg(u)[1] if "grib" in x.lower()); A = []
    for x in s[:49]:
        raw = d(u + x.split("/")[-1]); raw = bz2.decompress(raw) if x.endswith("bz2") else raw
        for ec, g in grib(raw): A.append(np.round(ec.codes_get_values(g)[::14] * 10).astype("<i2"))
    out = np.array(A).tobytes(); what = "precipitații, %d termene, 1 câmp (rezultatul: 1/14 din celule, cât dreptunghiul României)" % len(A)
elif p == "h40b":
    q = ia("https://view.eumetsat.int/geoserver/mtg_fd/h40b/ows?service=WMS&version=1.3.0&request=GetCapabilities")[2].decode(); e = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', q)[1].split("/")[1].strip()
    import tifffile; b = d("https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE&subset=Lat(43.4,48.6)&subset=Long(20.0,30.0)&subset=time(%22" + e + "%22)"); a = tifffile.imread(io.BytesIO(b)); out = np.stack([np.round(a[..., 0] * 10), a[..., 1]]).astype("<i2").tobytes(); what = "un termen"
elif p == "li":
    Z = mag("EO:EUM:DAT:0691")[0]; g = lambda n: Z[n][...]; sc = float(np.ravel(Z["flash_filter_confidence"].attrs["scale_factor"])[0]); c = g("flash_filter_confidence") * sc; n = g("number_of_groups").astype(float); du = g("flash_duration"); e = g("number_of_events").astype(float)
    print("INC încrederea fulgerului față de numărul de grupuri/evenimente/durată, mediane:", [("%.1f–%.1f" % (a, a + .2), int(m.sum()), float(np.median(n[m])), float(np.median(e[m])), float(np.median(du[m]))) for a in (0, .2, .4, .6, .8) if (m := (c >= a) & (c < a + .2 + (a == .8))).any()], "corelația rangurilor cu grupurile %.2f" % np.corrcoef(np.argsort(np.argsort(c)), np.argsort(np.argsort(n)))[0, 1]); print("INC toate atributele", {k: str(np.ravel(v)[0])[:300] for k, v in Z["flash_filter_confidence"].attrs.items() if k not in ("DIMENSION_LIST",)}, {k: str(np.ravel(v)[0])[:120] for k, v in Z.attrs.items()} )
    la, lo = g("latitude") * .0027, g("longitude") * .0027; m = (la > 43) & (la < 49) & (lo > 19) & (lo < 31); print("INC fulgere în jurul României în acest ciclu:", int(m.sum()), "din", len(la)); out = json.dumps([[round(float(x), 2), round(float(y), 2)] for x, y in zip(la[m], lo[m])]).encode(); what = "un ciclu de 10 min"
elif p in ("ctth", "gii"):
    Z = mag("EO:EUM:DAT:0681" if p == "ctth" else "EO:EUM:DAT:0683"); n = 0; o = []
    for z in Z:
        def v(nm, x):
            import h5py
            if isinstance(x, h5py.Dataset) and x.ndim == 2 and x.shape[0] > 500: H, W = x.shape; o.append(x[int(H * .80):int(H * .88), int(W * .60):int(W * .72)].tobytes())
        z.visititems(v)
    out = b"".join(o); what = "un ciclu, fereastră aproximativă a României, %d câmpuri" % len(o)
elif p == "opera":
    import h5py; t = ACUM.replace(minute=0, second=0) - dt.timedelta(hours=1); a = h5py.File(io.BytesIO(d(t.strftime("https://s3.r1.cloud.eumetsat.int/openradar-24h/%Y/%m/%d/OPERA/COMP/OPERA@%Y%m%dT%H%M@0@ACRR.h5"))))["dataset1/data1/data"][1100:1500, 1250:1750]; out = np.round(a * 10).astype("<i2").tobytes(); what = "un cumul de 1 h"
elif p == "radar":
    import h5py; B = "https://opendata.meteoromania.ro/radar/"
    for c in ("MED", "BAR", "BUC", "BOB", "CRA", "TIM", "ORA"):
        t = d(B + c + "/").decode("latin1"); ts = sorted(set(re.findall(c + r"_(\d{16})dBZ", t)))[-2]
        for q in ("dBZ", "V", "ZDR", "KDP", "RhoHV"):
            f = h5py.File(io.BytesIO(d(B + f"{c}/{c}_{ts}{q}.hdf"))); [f[k + "/data1/data"][...] for k in f if k.startswith("dataset")]
    what = "un moment, 7 radare × 5 mărimi, toate elevațiile (numai citire)"
z = gzip.compress(out, 6) if out else b""
print(what, "| cereri %d, %.2f MB, descărcare %.1f s, restul %.1f s, memorie maximă %.0f MB, rezultat pentru România %.0f kB" % (T["n"], T["oct"] / 1e6, T["desc"], time.time() - t0 - T["desc"], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3, len(z) / 1e3))
