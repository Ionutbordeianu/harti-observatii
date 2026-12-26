"""Doar citește: ce parametri dau, pentru stațiile din România, ANM, EUMETNET, WIS2 și DWD. Descărcări reale."""
import collections, io, json, re, statistics as st, sys, time, urllib.parse, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import eccodes as ec
U = timezone.utc; acum = datetime.now(U)
def ia(u, t=60, h=None, head=False):
    for k in range(3):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)", **(h or {})}), timeout=t); return (r.read(), r.headers)
        except urllib.error.HTTPError as e:
            if e.code < 500: raise
            er = e
        except Exception as e: er = e
        time.sleep(2)
    raise er
def P(*a): print("SO|", *a, flush=True)
def sec(n, f):
    P("=====", n)
    try: f()
    except Exception as e: P("EROARE", n, type(e).__name__, str(e)[:300])
PAR = {"relativeHumidity": "umiditate relativă", "dewpointTemperature": "punct de rouă", "nonCoordinatePressure": "presiune la stație", "pressureReducedToMeanSeaLevel": "presiune la nivelul mării", "3HourPressureChange": "tendința 3 h", "characteristicOfPressureTendency": "caracteristica tendinței", "24HourPressureChange": "variația 24 h", "presentWeather": "fenomen prezent", "pastWeather1": "fenomen trecut", "cloudCoverTotal": "nebulozitate totală", "cloudAmount": "nori pe straturi", "heightOfBaseOfCloud": "baza norilor", "horizontalVisibility": "vizibilitate", "totalSnowDepth": "strat de zăpadă", "airTemperature": "temperatură", "windSpeed": "vânt", "stateOfGround": "starea solului", "totalSunshine": "insolație", "globalSolarRadiationIntegratedOverPeriodSpecified": "radiație globală", "lightning": "fulgere"}
def dec(b):
    """[{stație, oră, param: valoare}] din orice BUFR SYNOP"""
    out = []; i = 0
    while (i := b.find(b"BUFR", i)) >= 0:
        n = int.from_bytes(b[i + 4:i + 7], "big")
        try:
            h = ec.codes_new_from_message(b[i:i + n]); ec.codes_set(h, "unpack", 1); ns = ec.codes_get(h, "numberOfSubsets"); it = ec.codes_bufr_keys_iterator_new(h); r = {}; tp = None; K = ["blockNumber", "stationNumber"]
            if ns == 1:
                while ec.codes_bufr_keys_iterator_next(it):
                    k = ec.codes_bufr_keys_iterator_get_name(it); q = re.sub(r"^#\d+#", "", k)
                    if q not in PAR and q not in ("timePeriod", "blockNumber", "stationNumber", "year", "month", "day", "hour", "minute", "totalPrecipitationOrTotalWaterEquivalent", "maximumWindGustSpeed"): continue
                    try: x = ec.codes_get(h, k)
                    except Exception: continue
                    if x in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG): x = None
                    if q == "timePeriod": tp = x
                    elif x is None: pass
                    elif q.startswith("totalPrec"): r.setdefault("ploaie %s h" % (-tp if tp else "?"), x)
                    elif q == "maximumWindGustSpeed": r.setdefault("rafală %s min" % (-tp if tp else "?"), x)
                    else: r.setdefault(PAR.get(q, q), x)
                if "blockNumber" in r and "stationNumber" in r and "hour" in r: out.append(r)
            else:
                bl, sn, hh, dd, mm, yy = (list(ec.codes_get_array(h, "#1#" + k)) for k in ("blockNumber", "stationNumber", "hour", "day", "month", "year")); e_ = lambda L, i: int(L[i if len(L) > 1 else 0]); al = {k: (list(ec.codes_get_array(h, "#1#" + k)) if ec.codes_is_defined(h, "#1#" + k) else None) for k in PAR}
                for i_ in range(ns): out.append({"blockNumber": e_(bl, i_), "stationNumber": e_(sn, i_), "hour": e_(hh, i_), "day": e_(dd, i_), "month": e_(mm, i_), "year": e_(yy, i_), **{PAR[k]: v[i_ if len(v) > 1 else 0] for k, v in al.items() if v and v[i_ if len(v) > 1 else 0] not in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG)}})
            ec.codes_release(h)
        except Exception as e: out.append({"eroare": str(e)[:60]})
        i += max(n, 4)
    return out
def tabel(R, nume):
    """R = {(stație, oră): dict}; la fiecare parametru: stații distincte, valori, pe ce ore"""
    O = sorted({o for _, o in R}); S = {s for s, _ in R}; C = collections.defaultdict(set); N = collections.Counter(); H = collections.defaultdict(collections.Counter)
    for (s, o), r in R.items():
        for k in r:
            if k in ("blockNumber", "stationNumber", "year", "month", "day", "hour", "minute"): continue
            C[k].add(s); N[k] += 1; H[k][o[-2:]] += 1
    P(nume, "stații", len(S), "ore", len(O), O[0] if O else "", "…", O[-1] if O else "", "mesaje", len(R))
    for k in sorted(C, key=lambda k: -N[k]):
        hh = H[k]; sin = sum(v for h, v in hh.items() if int(h) % 3 == 0); P("   %-28s stații %3d | valori %5d (%.0f%% din mesaje) | la orele: %s" % (k, len(C[k]), N[k], 100 * N[k] / len(R), "toate" if len(hh) >= 22 else ",".join(sorted(hh))), "| din care la ore sinoptice %.0f%%" % (100 * sin / N[k]))
def wis2():
    H = "https://wis2globalcache.s3.amazonaws.com/"; PF = "data/ro-meteoromania/"; K, t = [], ""
    while True:
        s = ia(H + "?list-type=2&max-keys=1000&prefix=" + PF + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""))[0].decode(); K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
        if not m: break
        t = m[1]
    P("colecții ANM în WIS2:", dict(collections.Counter(re.sub(r"[^/]*$", "", k) for k, _ in K)))
    L = {}; lim = (acum - timedelta(hours=25)).strftime("%Y%m%dT%H%M")
    for k, lm in K:
        m = re.search(r"WIGOS_(?:0-20000-0|0-642-20000)-(15\d{3})_(\d{8}T\d{4})", k)
        if m and m[2] >= lim: L.setdefault((m[1], m[2]), []).append((lm, k))
    A = {g: min(v)[0] for g, v in L.items()}; d = sorted((datetime.fromisoformat(lm.replace("Z", "+00:00")) - datetime.strptime(o, "%Y%m%dT%H%M").replace(tzinfo=U)).total_seconds() / 60 for (s, o), lm in A.items()); P("întârziere ora observației → disponibil în cache, min: mediana %.1f, 90%% %.1f, max %.1f; minutele orelor: %s; mesaje repetate %d" % (st.median(d), d[int(.9 * len(d))], d[-1], collections.Counter(o[-2:] for _, o in L), sum(len(v) > 1 for v in L.values())))
    with ThreadPoolExecutor(24) as ex: B = list(ex.map(lambda v: ia(H + urllib.parse.quote(max(v)[1]))[0], L.values()))
    R = {}
    for g, b in zip(L, B):
        x = dec(b); R[g[0], g[1][:11]] = x[0] if x else {}
    tabel(R, "WIS2, ANM, 24 h:"); g = max(o for s, o in R if s == "15310"); P("Galați", g, {k: v for k, v in R["15310", g].items()}); P("valori de fenomen prezent:", collections.Counter(r["fenomen prezent"] for r in R.values() if "fenomen prezent" in r).most_common(14)); P("toate cheile unui mesaj complet:", max((sorted(r) for r in R.values()), key=len))
def buletin():
    b, h = ia("https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii"); j = json.loads(b); F = [f["properties"] for f in j["features"]]; P("buletinul ANM: ora", j.get("date"), "stații", len(F), "antet Last-Modified", h.get("Last-Modified"), "acum", acum.strftime("%H:%M UTC")); C = collections.Counter()
    for p in F:
        for k, v in p.items(): C[k] += v not in (None, "", "indisponibil", "Indisponibil", "-", "N/A", False)
    P("câmpuri cu valoare:", dict(C)); P("exemplu:", next((p for p in F if p.get("nume", "").upper().startswith("GALA")), F[0])); 
    for k in ("fenomen_e", "nebulozitate", "zapada", "presiunetext", "umezeala"): P("  ", k, collections.Counter(str(p.get(k)) for p in F).most_common(8))
def ruteANM():
    j = json.loads(ia("https://www.meteoromania.ro/wp-json/")[0]); P("rute ANM:", [r for r in j["routes"] if "meteo" in r.lower() or "anm" in r.lower()][:60])
    for r in ("avertizari-nowcasting", "avertizari-generale", "starea-vremii", "prognoza-orase"):
        try: b, h = ia("https://www.meteoromania.ro/wp-json/meteoapi/v2/" + r); P(r, len(b), h.get("Content-Type"), b[:1500].decode("utf-8", "replace"))
        except Exception as e: P(r, "→", e)
def eumetnet():
    for b in ("https://api.meteogate.eu/eu-eumetnet-surface-observations/collections/observations", "https://observations.meteogate.eu/collections/observations"):
        try:
            x = json.loads(ia(b)[0]); P(b, "ore", x.get("extent", {}).get("temporal", {}).get("interval"), "parametri", len(x.get("parameter_names", {}))); 
        except Exception as e: P(b, "→", e); continue
        for nume, bb in (("România", "20.2,43.6,29.9,48.4"), ("Ungaria", "16.1,45.7,22.9,48.6"), ("Bulgaria", "22.3,41.2,28.7,44.2"), ("Germania", "6,47.3,15,55"), ("Olanda", "4,51.8,5.5,52.8")):
            try:
                f = json.loads(ia(b + "/locations?bbox=" + bb)[0])["features"]; ro = [q for q in f if re.search(r"-15\d{3}$", str(q.get("id")))]; P("  ", nume, "stații", len(f), "românești", len(ro), "exemplu", f[0].get("id") if f else None); pp = collections.Counter(p.split(":")[0] for q in f for p in (q["properties"].get("parameter-name") or [])); pp and P("      parametri:", dict(pp))
            except Exception as e: P("  ", nume, "→", e)
def dwd():
    B = "https://opendata.dwd.de/weather/weather_reports/"
    for d in ("", "synoptic/", "synoptic/international/", "synoptic/international/json/"):
        try: s = ia(B + d)[0].decode("latin-1"); F = re.findall(r'href="([^"?/][^"]*)"', s); P(d or "rădăcina", len(F), F[:8], "…", F[-3:])
        except Exception as e: P(d, "→", e)
    s = ia(B + "synoptic/international/")[0].decode("latin-1"); F = re.findall(r'href="([^"?/][^"]*\.(?:bin|bufr|buf|gz|bz2|json|txt|zip)[^"]*)">[^<]*</a>\s+(\S+ \S+)\s+(\S+)', s); P("fișiere", len(F), F[:3], F[-3:]); R = {}; er = collections.Counter(); D = []
    import bz2, gzip
    for n, t, z in [f for f in F if ".bin" in f[0]]:
        try: b = ia(B + "synoptic/international/" + n)[0]
        except Exception as e: er[str(e)[:40]] += 1; continue
        b = bz2.decompress(b) if n.endswith("bz2") else gzip.decompress(b) if n.endswith("gz") else b
        try: ft = datetime.strptime(t[:17], "%d-%b-%Y %H:%M").replace(tzinfo=U)
        except ValueError: ft = None
        for r in dec(b):
            if r.get("blockNumber") == 15 and r.get("stationNumber", 0) < 500: o = "%04d%02d%02dT%02d" % tuple(r[k] for k in ("year", "month", "day", "hour")); R[r["stationNumber"], o] = r; ft and D.append((ft - datetime.strptime(o, "%Y%m%dT%H").replace(tzinfo=U)).total_seconds() / 60)
            elif "eroare" in r or "subseturi" in r: er[str(r)[:50]] += 1
            else: er["alte țări, bloc %s" % r.get("blockNumber")] += 1
    tx = collections.Counter(); 
    for n, t, z in [f for f in F if f[0].endswith(".txt") and "latest" not in f[0]]:
        b = ia(B + "synoptic/international/" + n)[0].decode("latin-1"); tx["fișiere text"] += 1; q = re.findall(r"^(15[0-4]\d\d) ([/\d ]+)", b, re.M); tx["rapoarte românești în text"] += len(q); q and len(tx) < 6 and tx.update(["exemplu " + " ".join(q[0])[:80]])
    P("text FM-12:", dict(tx))
    P("erori/altele:", er.most_common(6)); R and tabel(R, "DWD, mesaje GTS, România:"); D and P("întârziere DWD, min: mediana %.0f, max %.0f" % (st.median(D), max(D)))
def gtsdwd():
    H = "https://wis2globalcache.s3.amazonaws.com/"; s = ia(H + "?list-type=2&delimiter=/&prefix=data/de-dwd-gts-to-wis2/data/core/weather/")[0].decode(); P("DWD GTS în WIS2:", re.findall(r"<Prefix>([^<]+)</Prefix>", s)[:12]); K, t = [], ""
    while len(K) < 60000:
        s = ia(H + "?list-type=2&max-keys=1000&prefix=data/de-dwd-gts-to-wis2/data/core/weather/surface-based-observations/synop/" + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""))[0].decode(); K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
        if not m: break
        t = m[1]
    Q = [k for k in K if re.search(r"-15[0-4]\d\d_", k[0])]; P("mesaje SYNOP prin DWD:", len(K), "românești", len(Q), Q[:2])
def anmdeschis():
    B = "https://opendata.geo.meteoromania.ro"
    def lst(u): s = ia(B + u)[0].decode("latin-1"); return re.findall(r'<a href="([^"?/][^"]*)">[^<]*</a>\s+(\S+ \S+)\s+(\S+)', s)
    R = lst("/"); P("rădăcina ANM:", R)
    for n, t, z in R:
        if n.endswith("/"):
            try: x = lst("/" + n); P("  /" + n, len(x), x[:12], "…", x[-2:])
            except Exception as e: P("  /" + n, e)
sec("DWD", dwd)
