"""Proba de 7 zile: măsurători pentru dimensionare. Citește surse publice, scrie numai rânduri de măsurători (și un manifest SINTETIC) pe ramura
`rezultate` a acestui depozit. Nu publică nicio valoare meteo și nu scrie nicăieri altundeva.  python proba.py <usor|aladin|modele> <dosar rezultate>"""
import base64, bz2, datetime as dt, glob, gzip, hashlib, io, json, math, os, re, resource, statistics, subprocess, sys, tempfile, time, urllib.request as U
UTC = dt.timezone.utc; T0 = time.time(); ACUM = dt.datetime.now(UTC); E = os.environ; AICI = os.path.dirname(os.path.abspath(__file__))
C = json.load(open(os.path.join(AICI, "proba.json"), encoding="utf-8")); FLUX, D = sys.argv[1:3]; RAND = []
ZI_MAX, TERMEN = C["octeti_pe_zi"], {"usor": 9, "aladin": 17, "modele": 17}[FLUX] * 60; PLAFON = {"usor": 200e6, "aladin": 700e6, "modele": 500e6}[FLUX]
z = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


class Oprit(Exception): pass


def scrie(**k):
    k = {"flux": FLUX, "rulare": E.get("GITHUB_RUN_ID", "local"), "commit": E.get("GITHUB_SHA", ""), "la": dt.datetime.now(UTC).isoformat(timespec="seconds"), **k}; RAND.append(k); print("PR|", json.dumps(k, ensure_ascii=False), flush=True)


def vechi(ore):
    """rândurile din ultimele `ore`; un fișier necitibil se numără, nu se ignoră"""
    L = []; lim = (ACUM - dt.timedelta(hours=ore)).isoformat(timespec="seconds")
    for f in glob.glob(D + "/randuri/*/*.jsonl"):
        for l in open(f, encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                if r["la"] >= lim: L.append(r)
    return sorted(L, key=lambda r: r["la"])


class Sursa:
    """o măsurătoare: cereri, octeți, erori, timpi. Nu depășește plafonul rulării, al zilei sau timpul."""
    total = 0; zi = 0
    def __init__(self, nume): self.n, self.cer, self.oct, self.cod, self.desc, self.t, self.info, self.rez, self.sha = nume, 0, 0, {}, 0., time.time(), {}, b"", hashlib.sha256()
    def ia(self, u, t=120, h=None, data=None, n=2):
        for k in range(n):
            if time.time() - T0 > TERMEN: raise Oprit("timpul rulării")
            if Sursa.total > PLAFON or Sursa.zi + Sursa.total > ZI_MAX: raise Oprit("bugetul de descărcare")
            a = time.time(); self.cer += 1; b = b""
            try:
                with U.urlopen(U.Request(u, data=data, headers={"User-Agent": "nowcast-proba (masuratori, 7 zile; github.com/Ionutbordeianu/nowcast-proba)", **(h or {})}), timeout=t) as r:
                    p = []
                    while (x := r.read(1 << 20)):
                        p.append(x); self.oct += len(x); Sursa.total += len(x)
                        if time.time() - T0 > TERMEN: raise Oprit("timpul rulării")
                        if Sursa.total > PLAFON or Sursa.zi + Sursa.total > ZI_MAX: raise Oprit("bugetul de descărcare")
                    b = b"".join(p); c = r.status
            except Oprit: self.desc += time.time() - a; raise
            except Exception as e: c = getattr(e, "code", 0) or type(e).__name__
            self.desc += time.time() - a; self.cod[str(c)] = self.cod.get(str(c), 0) + 1
            if c in (200, 206): self.sha.update(b); return b
            if c in (400, 401, 403, 404, 429): break
            time.sleep(3)
        raise OSError("%s %s" % (c, u.split("?")[0][-90:]))


def masoara(nume, f, ore429=()):
    if nume in ore429: return scrie(sursa=nume, stare="oprită: 429 de două ori la rând")
    s = Sursa(nume); st, m = "bine", ""
    try: f(s)
    except Oprit as e: st, m = "oprit", str(e)
    except Exception as e: st, m = "eșec", (type(e).__name__ + ": " + str(e))[:240]
    r = gzip.compress(s.rez, 6) if s.rez else b""
    scrie(sursa=nume, stare=st, motiv=m, cereri=s.cer, octeti=s.oct, coduri=s.cod, desc_s=round(s.desc, 1), prel_s=round(time.time() - s.t - s.desc, 1), mem_MB=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3), rezultat_B=len(r), sha256=s.sha.hexdigest() if s.oct else None, **s.info)


def grib(raw):
    import eccodes as ec
    with tempfile.TemporaryFile() as f:
        f.write(raw); f.seek(0)
        while (g := ec.codes_grib_new_from_file(f)):
            try: yield ec, g
            finally: ec.codes_release(g)


def varsta(t): return round((dt.datetime.now(UTC) - t).total_seconds() / 60, 1)
leg = lambda b: re.findall(r'href="([^"?][^"]*)"', b.decode("utf8", "replace"))
# --- la 30 de minute
def radar(s):
    import h5py; B = "https://opendata.meteoromania.ro/radar/"; mom, lip = [], 0
    for c in ("MED", "BAR", "BUC", "BOB", "CRA", "TIM", "ORA"):
        ts = sorted(set(re.findall(c + r"_(\d{16})dBZ", s.ia(B + c + "/").decode("latin1"))))[-2]; mom.append(z("%s-%s-%sT%s:%s:00Z" % (ts[:4], ts[4:6], ts[6:8], ts[8:10], ts[10:12])))
        for q in ("dBZ", "V", "ZDR", "KDP", "RhoHV"):
            try: f = h5py.File(io.BytesIO(s.ia(f"{B}{c}/{c}_{ts}{q}.hdf"))); [f[k + "/data1/data"][...] for k in f if k.startswith("dataset")]
            except OSError: lip += 1
    s.info = {"ora_datelor": min(mom).isoformat(), "varsta_min": varsta(min(mom)), "lipsa": lip, "asteptate": 35}
def h40b(s):
    import tifffile, numpy as np; q = s.ia("https://view.eumetsat.int/geoserver/mtg_fd/h40b/ows?service=WMS&version=1.3.0&request=GetCapabilities").decode(); e = re.search(r'<Dimension name="time"[^>]*>([^<]*)<', q)[1].split("/")[1].strip(); s.info = {"ora_datelor": e, "varsta_min": varsta(z(e))}
    b = s.ia("https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE&subset=Lat(43.4,48.6)&subset=Long(20.0,30.0)&subset=time(%22" + e + "%22)"); a = tifffile.imread(io.BytesIO(b)); s.info["wcs_B"] = len(b); s.rez = np.stack([np.where(a[..., 0] == -99, -32768, np.round(a[..., 0] * 10)), a[..., 1]]).astype("<i2").tobytes()
def opera(s):
    import h5py; e = None
    for k in range(1, 9):
        t = ACUM.replace(minute=ACUM.minute // 15 * 15, second=0, microsecond=0) - dt.timedelta(minutes=15 * k)
        try: b = s.ia(t.strftime("https://s3.r1.cloud.eumetsat.int/openradar-24h/%Y/%m/%d/OPERA/COMP/OPERA@%Y%m%dT%H%M@0@ACRR.h5"), n=1); break
        except OSError as x: e = x
    else: raise e
    s.info = {"ora_datelor": t.isoformat(), "varsta_min": varsta(t), "termene_incercate": k}; s.rez = h5py.File(io.BytesIO(b))["dataset1/data1/data"][1100:1500, 1250:1750].astype("<f4").tobytes()
def eumetview(s):
    t = (ACUM - dt.timedelta(minutes=30)); t = t.replace(minute=t.minute // 10 * 10, second=0, microsecond=0); b = s.ia("https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.1.1&request=GetMap&layers=mtg_fd:ir105_hrfi&styles=&srs=EPSG:4326&bbox=18,42,32,50&width=1400&height=800&format=image/png&time=" + t.strftime("%Y-%m-%dT%H:%M:00.000Z"))
    if b[:4] != b"\x89PNG": raise ValueError("răspuns care nu este imagine")
    s.info = {"ora_datelor": t.isoformat(), "imagine_B": len(b)}
def statii(s):
    J = json.loads(s.ia("https://aviationweather.gov/api/data/metar?bbox=43.5,20.0,48.4,30.0&format=json&hours=2")); b = json.loads(s.ia("https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii")); s.info = {"metar_mesaje": len(J), "metar_aeroporturi": len({j["icaoId"] for j in J}), "buletin_statii": len(b.get("features", [])) if isinstance(b, dict) else len(b)}
def avertizari(s):
    j = json.loads(s.ia("https://opendata.geo.meteoromania.ro/data/warnings/current.geojson")); s.info = {"active": len(j["features"]), "ora_datelor": j.get("generated_at"), "varsta_min": varsta(z(j["generated_at"])) if j.get("generated_at") else None}
def cumule_sintetice(s):
    """72 de ore INVENTATE, pe grila reală de 1 km: numai timp, memorie și mărime"""
    import numpy as np, cumule as K; G = {"nume": "Galați 1 km, lat/lon", "h": 785, "w": 1023, "lat0": 49.19762251062675, "lon0": 18.22752671155614, "dlat": -0.009044044496697268, "dlon": 0.012801666607909823}; H = ACUM.replace(minute=0, second=0, microsecond=0); y, x = np.mgrid[:785, :1023]; P = {"commit": E.get("GITHUB_SHA") or "0" * 40, "rulare": E.get("GITHUB_RUN_ID", "0"), "metoda": "SINTETIC"}
    with tempfile.TemporaryDirectory() as d:
        a = K.Arhiva(d, "anm", G); rng = np.random.default_rng(int(H.timestamp()))
        for i in range(72): a.pune(H - dt.timedelta(hours=i), (np.maximum(0, np.sin(x / 90 + i / 3) * np.cos(y / 70 - i / 5) - .2) * rng.uniform(.8, 1.2, x.shape) * 4).astype("f4"), "corectat", H, "anm", a.grid_id, P)
        disc = sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)); t = time.time(); m = {}
        for n in K.INTERVALE: m[n] = len(gzip.compress(np.round(a.cumul(H, n)["mm"] * 10).astype("<i2").tobytes(), 6))
        s.info = {"arhiva_72h_B": disc, "harta_B": m, "cumule_s": round(time.time() - t, 1), "sintetic": True}
def cdn(s):
    """manifest SINTETIC publicat pe ramura `rezultate`, citit prin raw.githubusercontent.com (CDN real), cu clientul din PR #43"""
    import publicare_manifest as M; d = D + "/cdn"; m, _ = M.ultima_valida(d); vazut = m["versiune"] if m else 0; s.info = {"publicata_inainte": vazut}
    if m and E.get("GITHUB_REPOSITORY") and not E.get("FARA_CDN"):
        js = "const C=require('%s/manifest_client.js');new C(process.argv[1]).produs('exemplu').then(r=>console.log(JSON.stringify({v:r.produs.versiune_continut,ora:r.produs.publicat,rezerva:r.rezerva,erori:r.erori,n:r.octeti.byteLength})),e=>console.log(JSON.stringify({eroare:String(e.message).slice(0,200)})))" % AICI
        t = time.time(); r = subprocess.run(["node", "-e", js, "https://raw.githubusercontent.com/%s/rezultate/cdn/" % E["GITHUB_REPOSITORY"]], capture_output=True, text=True, timeout=120); s.cer += 3; s.info.update(citire=json.loads(r.stdout or '{"eroare":"fără răspuns"}'), citire_s=round(time.time() - t, 1), ultima_publicata=m["publicat"])
    b = os.urandom(20000); M.publica(d, "proba", {"exemplu": (b, "bin", {"nume": "EXEMPLU SINTETIC, nu date meteo", "categorie": "radar", "stare": "experimental", "tip": "estimat", "sursa": "generat aleator", "licenta": "fără", "mentiune": "EXEMPLU", "unitate": "fără", "activ": True, "valabil": ACUM.strftime("%Y-%m-%dT%H:%M:%SZ"), "versiune_continut": hashlib.sha256(b).hexdigest()})}, ACUM, {"commit": E.get("GITHUB_SHA") or "0" * 40, "rulare": E.get("GITHUB_RUN_ID", "0"), "sursa_date": "SINTETIC"}, vazut); s.info["fisiere_cdn"] = sum(len(f) for _, _, f in os.walk(d))
def productia(s):
    """numai citire: durata jobului radar și golurile din frames.js; de aici vine oprirea automată"""
    R = "https://api.github.com/repos/Ionutbordeianu/harti-observatii/actions/"; h = {"Authorization": "Bearer " + E["GH_TOKEN"]} if E.get("GH_TOKEN") else {}; v = {r["productie"][0] for r in ISTORIC if r.get("productie")}; n = 0
    for r in json.loads(s.ia(R + "workflows/actualizare.yml/runs?per_page=12", h=h))["workflow_runs"]:
        if str(r["id"]) in v or r["status"] != "completed": continue
        for j in json.loads(s.ia(R + "runs/%d/jobs" % r["id"], h=h))["jobs"]:
            if j["name"] == "radar" and j["conclusion"] == "success": scrie(sursa="productia-job", stare="bine", productie=[str(r["id"]), (z(j["completed_at"]) - z(j["started_at"])).total_seconds()]); n += 1
    t = s.ia("https://ionutbordeianu.github.io/harti-observatii/radar/frames.js").decode(); F = [z(f["t"]) for f in json.loads(t[t.index("=") + 1:].strip().rstrip(";"))["frames"]]; G = [[a.isoformat(), b.isoformat()] for a, b in zip(F, F[1:]) if (b - a).total_seconds() > 600 and a >= z(C["inceput"])]
    s.info = {"joburi_noi": n, "goluri": G, "varsta_min": varsta(F[-1])}
# --- modele
def aladin(p):
    def f(s):
        import numpy as np; R = "https://opendata.chmi.cz/meteorology/weather/nwp_aladin/Lambert_2.3km/%02d/" % ORA_RULARE; q = sorted(re.findall(r'"(ALADLAMB4opendata_(\d{10})_%s\.grb\.bz2)"' % p, s.ia(R).decode()), key=lambda a: a[1])[-1]; s.info = {"rulare_model": q[1]}; raw = bz2.decompress(s.ia(R + q[0], 300)); k, A = None, []
        for ec, g in grib(raw):
            if k is None: la, lo = ec.codes_get_array(g, "latitudes"), ec.codes_get_array(g, "longitudes"); lo = np.where(lo > 180, lo - 360, lo); k = (la > 43.5) & (la < 48.4) & (lo > 20) & (lo < 30)
            v = ec.codes_get_values(g)[k]; A.append(np.where(np.abs(v) > 3e4 / 10, -32768, np.round(v * 10)).astype("<i2") if "CAPE" not in p else np.round(np.clip(v, 0, 32000)).astype("<i2"))
        s.rez = np.array(A).tobytes(); s.info.update(termene=len(A), ultima_rulare=q[1] == (ACUM.strftime("%Y%m%d") + "%02d" % ORA_RULARE))
    return f
def icon(p):
    def f(s):
        import numpy as np; R = f"https://opendata.dwd.de/weather/nwp/v1/m/icon-eu/p/{p}/r/"; r = sorted(x.split("/r/")[-1].strip("/") for x in leg(s.ia(R)) if re.search(r"20\d\d-\d\d-\d\dT(00|06|12|18)", x)); u = R + r[-1] + "/s/"; L = sorted(x.split("/")[-1] for x in leg(s.ia(u)) if "grib" in x.lower()); s.info = {"rulare_model": r[-1], "termene_listate": len(L)}; A = []
        for x in L:
            raw = s.ia(u + x); raw = bz2.decompress(raw) if x.endswith("bz2") else raw
            for ec, g in grib(raw): A.append(np.round(ec.codes_get_values(g)[::14] * 10).astype("<i2"))
        s.rez = np.array(A).tobytes(); s.info["termene"] = len(A)
    return f
def ecmwf(s):
    import numpy as np; q = ACUM - dt.timedelta(hours=9); r = q.replace(hour=q.hour // 12 * 12); B = f"https://data.ecmwf.int/forecasts/{r:%Y%m%d}/{r:%H}z/ifs/0p25/oper/{r:%Y%m%d%H}0000-"; A = {}; s.info = {"rulare_model": f"{r:%Y%m%d%H}"}
    for h in range(3, 73, 3):
        J = [json.loads(l) for l in s.ia(B + f"{h}h-oper-fc.index").decode().splitlines() if l.strip()]
        for p in ("tp", "10fg", "2t", "msl", "mucape"):
            for j in [j for j in J if j["param"] == p][:1]:
                for ec, g in grib(s.ia(B + f"{h}h-oper-fc.grib2", h={"Range": "bytes=%d-%d" % (j["_offset"], j["_offset"] + j["_length"] - 1)})): A.setdefault(p, []).append(ec.codes_get_values(g).reshape(721, 1440)[166:187, 800:842].astype("<f4"))
    s.info["campuri"] = {k: len(v) for k, v in A.items()}; s.rez = b"".join(np.array(v).tobytes() for v in A.values())
def alaro(s):
    t = s.ia("https://opendata.geo.meteoromania.ro/nwp/alaro4/").decode("utf8", "replace"); f = sorted(set(re.findall(r"[A-Za-z0-9_./:%-]+\.(?:grib2?|grb2?|nc)(?:\.gz)?", t))); s.info = {"fisiere_listate": len(f), "pagina_B": len(t)}
    if not f: raise ValueError("niciun fișier listat")
    x = max(f, key=lambda a: (re.findall(r"20\d{8}", a) or [""])[-1] + a); u = x if x.startswith("http") else "https://opendata.geo.meteoromania.ro" + x if x.startswith("/") else "https://opendata.geo.meteoromania.ro/nwp/alaro4/" + x; s.info["ultimul"] = u[-100:]; s.cer += 1
    try:
        with U.urlopen(U.Request(u, method="HEAD"), timeout=60) as r: s.info["ultimul_B"] = int(r.headers.get("Content-Length") or 0)
    except Exception as e: s.info["ultimul_eroare"] = str(getattr(e, "code", "") or e)[:80]
def imgw(s):
    from urllib.parse import urlencode; s.info = {}
    for m in ("ALARO", "AROME"):
        t = s.ia("https://danepubliczne.imgw.pl/pl/datastore/getFilesList", data=urlencode(dict(productType="oper", path=f"/Oper/ALADIN/{m}_pub")).encode()).decode("utf8", "replace"); f = re.findall(r"fc(\d{8}_\d{2})\+(\d{3})gl", t); s.info[m] = {"rulare": max(a for a, _ in f), "termene": len({b for a, b in f if a == max(f)[0]})} if f else None


def opriri(L):
    """motivul opririi definitive, sau None"""
    d = [r["productie"][1] for r in L if r.get("productie") and r["la"] >= C["inceput"]]
    for r in L:
        if r["sursa"] == "productia" and r.get("goluri"): return "gol de peste 10 minute în radarul public: %s" % r["goluri"][0]
    d = [r["productie"][1] for r in L if r.get("productie") and z(r["la"]) >= ACUM - dt.timedelta(hours=24)]
    if len(d) >= 60 and statistics.median(d) > 1.10 * C["radar_mediana_s"]: return "mediana jobului radar: %.0f s, față de %.0f s înainte" % (statistics.median(d), C["radar_mediana_s"])
    return None


os.makedirs(D + "/randuri", exist_ok=True); OP = D + "/OPRIT.json"
if os.path.exists(OP) or C.get("oprit"): print("PR| proba este oprită:", open(OP, encoding="utf-8").read() if os.path.exists(OP) else "din proba.json"); sys.exit()
if not z(C["inceput"]) <= ACUM < z(C["sfarsit"]): print("PR| în afara perioadei", C["inceput"], C["sfarsit"]); sys.exit()
ISTORIC = vechi(24 * 8); AZI = ACUM.strftime("%Y-%m-%d"); Sursa.zi = sum(r.get("octeti", 0) for r in ISTORIC if r["la"][:10] == AZI); ORA_RULARE = ((ACUM.hour - 4) % 24) // 6 * 6
P429 = set()
for n in {r["sursa"] for r in ISTORIC}:
    q = [r for r in ISTORIC if r["sursa"] == n and r.get("coduri")][-2:]
    if len(q) == 2 and all("429" in r["coduri"] for r in q): P429.add(n)
prog = E.get("PROGRAM", ""); scrie(sursa="rularea", stare="bine", programat=prog, creat=E.get("CREAT"), eveniment=E.get("GITHUB_EVENT_NAME"), azi_octeti=Sursa.zi)
if FLUX == "usor":
    L = [("productia", productia), ("radar-volume", radar), ("h40b", h40b), ("opera", opera), ("eumetview", eumetview), ("cdn", cdn)]
    if ACUM.minute < 30 or E.get("TOT"): L += [("statii", statii), ("avertizari", avertizari), ("cumule-sintetice", cumule_sintetice)]
elif FLUX == "aladin": L = [("aladin-" + p, aladin(p)) for p in ("SURFPREC_TOTAL", "CLSU_RAF_MOD_XFU", "SURFCAPE_POS_F00")]
else: L = [("icon-TOT_PREC", icon("TOT_PREC")), ("icon-VMAX_10M", icon("VMAX_10M")), ("alaro-anm", alaro), ("imgw", imgw)] + ([("ecmwf", ecmwf)] if (ACUM.hour // 6) % 2 or E.get("TOT") else [])
for n, f in L:
    if E.get("DOAR", n) == n: masoara(n, f, P429)
m = opriri(ISTORIC + RAND)
if m: scrie(sursa="oprire", stare="oprită", motiv=m); open(OP, "w", encoding="utf-8").write(json.dumps({"la": ACUM.isoformat(), "motiv": m}, ensure_ascii=False))
scrie(sursa="final", stare="bine", octeti_total=Sursa.total, durata_s=round(time.time() - T0, 1)); d = D + "/randuri/" + AZI; os.makedirs(d, exist_ok=True)
with open(d + "/%s-%s-%s.jsonl" % (FLUX, E.get("GITHUB_RUN_ID", "local"), E.get("GITHUB_RUN_ATTEMPT", "1")), "w", encoding="utf-8") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in RAND))
