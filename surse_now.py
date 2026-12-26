"""Doar citește: întârzierea volumelor radar la ANM, rulările ALARO, avertizările, sateliții, OPERA."""
import collections, json, re, statistics as st, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
U = timezone.utc
def ia(u, t=60):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=t); return r.read(), r.headers
def P(*a): print("SN|", *a, flush=True)
def sec(n, f):
    P("=====", n)
    try: f()
    except Exception as e: P("EROARE", n, type(e).__name__, str(e)[:300])
import radar_galati as rg
HOST = "https://" + rg.HOST
def radar():
    import inspect; cod = [c for c in getattr(rg, "RADARE", None) or getattr(rg, "RADARS", {})]; P("radare", cod)
    s = ia(HOST + "/radar/")[0].decode("latin-1"); D = re.findall(r'<a href="([A-Za-z0-9_]+)/"', s); P("dosare", D)
    for d in D:
        s = ia(HOST + "/radar/%s/" % d)[0].decode("latin-1"); F = re.findall(r'<a href="([^"?/][^"]*)">[^<]*</a>\s+(\d{4}-\d\d-\d\d \d\d:\d\d)\s+(\S+)', s) or re.findall(r'<a href="([^"?/][^"]*)">[^<]*</a>\s+(\d\d-\w{3}-\d{4} \d\d:\d\d)\s+(\S+)', s)
        P(d, len(F), "exemple", F[-2:]); X = collections.defaultdict(list)
        for n, t, z in F[-6000:]:
            m = re.search(r"(20\d{12}|20\d{10})", n)
            if not m: continue
            o = datetime.strptime(m[1][:12], "%Y%m%d%H%M"); f = datetime.strptime(t, "%Y-%m-%d %H:%M" if t[4] == "-" else "%d-%b-%Y %H:%M"); X[o].append((f - o).total_seconds() / 60)
        y = [max(v) for v in X.values()]; y and P("   momentul din nume → ultimul fișier scris, min: mediana %.0f, 90%% %.0f, max %.0f; momente %d; pas %s" % (st.median(y), sorted(y)[int(.9 * len(y))], max(y), len(y), collections.Counter((b - a).total_seconds() / 60 for a, b in zip(sorted(X), sorted(X)[1:])).most_common(2)))
    # antetul volumului: ora de început și de sfârșit a scanării
    L = rg.listing(list(rg.RADARS)[0] if hasattr(rg, "RADARS") else D[0]); P("ultimele momente văzute de cod:", sorted(L)[-3:], "acum", datetime.now(U).strftime("%H:%M:%S"))
    T0 = time.time(); vaz = {}
    while time.time() - T0 < 900:                 # când apare fiecare moment nou în listă
        for d in D:
            try: s = ia(HOST + "/radar/%s/" % d, 20)[0].decode("latin-1")
            except Exception: continue
            c = collections.Counter(m[:12] for m in re.findall(r'href="[^"]*?(20\d{10,12})[^"]*"', s)); k = max(c)
            if (d, k) not in vaz: vaz[d, k] = time.time()
        time.sleep(12)
    z = [(k, d, round((t - datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=U).timestamp()) / 60, 1)) for (d, k), t in vaz.items() if t - T0 > 20]; P("primul fișier al unui moment nou apare după (min):", sorted(z)); z and P("mediana %.1f, max %.1f" % (st.median([q[2] for q in z]), max(q[2] for q in z)))
def alaro():
    src = open("_meteo/alaro_harti.py", encoding="utf-8").read(); b = re.search(r'^BASE *= *"([^"]+)"', src, re.M)[1]; h = ia(b)[0].decode("utf-8", "replace"); S = collections.defaultdict(list)
    for run, hh, dt, sz in re.findall(r"alaro4_grib_(\d{10})_(\d{2})</a>\s+(\S+\s+\S+)\s+(\S+)", h): S[run].append((hh, dt, sz))
    P("baza", b); [P(r, "fișiere", len(v), "goale", sum(x[2] in ("0", "-") for x in v), "ore", v[0][0], "…", v[-1][0], "scrise", v[0][1], "…", v[-1][1], "mărimi", collections.Counter(x[2] for x in v).most_common(5), "primele goale", [x[0] for x in v if x[2] in ("0", "-")][:6]) for r, v in sorted(S.items())]
def nowc():
    b = ia("https://www.meteoromania.ro/wp-json/meteoapi/v2/avertizari-nowcasting")[0]; j = json.loads(b); A = j.get("avertizare") if isinstance(j, dict) else []; A = A if isinstance(A, list) else [A]; P("chei", list(j) if isinstance(j, dict) else j, "avertizări", len(A))
    for a in A: x = a["@attributes"]; P({k: (v if len(str(v)) < 160 else str(v)[:160] + "…%d" % len(v)) for k, v in x.items()}, [k for k in a if k != "@attributes"])
    for u in ("https://www.meteoromania.ro/avertizari-nowcasting/", "https://www.meteoromania.ro/avertizari/"):
        try: h = ia(u)[0].decode("utf-8", "replace"); P(u, len(h), sorted(set(re.findall(r"[^\"' ]*(?:geojson|\.kml|wms|wfs|geoserver|polig|coordGis|now-?casting)[^\"' ]{0,80}", h)))[:25])
        except Exception as e: P(u, "→", e)
def deschise():
    for B in ("https://opendata.meteoromania.ro/", "https://opendata.geo.meteoromania.ro/"):
        def lst(u): h = ia(u)[0].decode("latin-1"); return [x for x in re.findall(r'href="([^"?]+)"', h) if not x.startswith(("/", "http", ".."))]
        try: L = lst(B); P(B, L)
        except Exception as e: P(B, "→", e); continue
        for d in L:
            if not d.endswith("/"): continue
            try:
                M = lst(B + d); P("  ", d, len(M), M[:10], "…", M[-2:])
                for f in M[:14]:
                    if f.endswith("/"): N = lst(B + d + f); P("      ", d + f, len(N), N[:5], "…", N[-2:])
            except Exception as e: P("  ", d, "→", e)
def avert():
    j = json.loads(ia("https://feeds.meteoalarm.org/api/v1/warnings/feeds-romania")[0]); W = [w["alert"] for w in j["warnings"]]; P("MeteoAlarm România:", len(W), "mesaje"); C = collections.Counter(); 
    for a in W:
        for i in a["info"]:
            if not i.get("language", "").lower().startswith("ro"): continue
            ar = i.get("area", []); d = (datetime.fromisoformat(i["expires"]) - datetime.fromisoformat(i.get("onset") or i["effective"])).total_seconds() / 3600; C["durată ≤ 6 h" if d <= 6 else "durată > 6 h"] += 1; C["cu poligon"] += any(x.get("polygon") for x in ar); C["cu coduri"] += any(x.get("geocode") for x in ar); C[i.get("event")] += 1
    P(dict(C)); W and P("exemplu", json.dumps(W[0], ensure_ascii=False)[:1800])
def satelit():
    s = ia("https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.3.0&request=GetCapabilities", 120)[0].decode("utf-8", "replace"); L = re.findall(r"<Layer[^>]*>\s*<Name>([^<]+)</Name>\s*<Title>([^<]*)</Title>", s); P("straturi EUMETView", len(L)); P([x for x in L if re.search(r"mtg_|msg_fes|li_|rdt|cth|cma|ctt|crr|hsaf|h60|h63|precip|convect|lightning", (x[0] + x[1]).lower())][:120])
    for n in ("mtg_fd:ir105_hrfi", "mtg_fd:li_afa", "msg_fes:cth", "mtg_fd:rgb_convection"):
        a, b = n.split(":")
        try: q = ia("https://view.eumetsat.int/geoserver/%s/%s/ows?service=WMS&version=1.3.0&request=GetCapabilities" % (a, b))[0].decode(); m = re.search(r'<Dimension name="time"[^>]*default="([^"]+)"[^>]*>([^<]{0,400})', q); d = datetime.fromisoformat(m[1].replace("Z", "+00:00")); P(n, "ultima imagine", m[1], "vechime min %.0f" % ((datetime.now(U) - d).total_seconds() / 60), m[2][-90:])
        except Exception as e: P(n, "→", str(e)[:120])
def opera():
    for u in ("https://s3.r1.cloud.eumetsat.int/openradar-24h/?list-type=2&delimiter=/", "https://s3.r1.cloud.eumetsat.int/openradar-24h/?list-type=2&max-keys=1000&prefix=" + datetime.now(U).strftime("%Y/%m/%d/")):
        s = ia(u)[0].decode(); P(u[-60:], re.findall(r"<Prefix>([^<]+)</Prefix>", s)[:30], len(re.findall("<Key>", s)), re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)", s)[-4:])
sec("ALARO", alaro); sec("Nowcasting ANM", nowc); sec("Date deschise ANM", deschise); sec("Avertizări", avert); sec("Satelit", satelit); sec("OPERA", opera); sec("Radar ANM", radar)
