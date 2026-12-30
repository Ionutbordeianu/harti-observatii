"""CI-Guard, inventarul surselor: ce exista în vara 2026, ce se publică azi, cu ce întârziere și ce este în fișiere. Doar citește. python ci_surse.py sateliti | ecmwf"""
import collections, datetime as dt, io, json, statistics as st, sys, time, urllib.parse as P, urllib.request as U, xml.etree.ElementTree as X
UTC = dt.timezone.utc; S = lambda *a: print("SU|", *a, flush=True); D = lambda *a: dt.datetime(*a, tzinfo=UTC); UA = {"User-Agent": "harti-observatii nowcast27 (cercetare)"}
def ia(u, h={}):
    for n in range(4):
        try:
            with U.urlopen(U.Request(u, headers={**UA, **h}), timeout=90) as r: return r.read()
        except Exception as e:
            if n == 3 or getattr(e, "code", 0) in (403, 404): raise
            time.sleep(4 * (n + 1))


def sateliti():
    import h5py, mtg
    try:
        j = json.loads(ia("https://api.eumetsat.int/data/browse/collections?format=json")); L = [(x.get("title", ""), x.get("href", "").split("/")[-1].split("?")[0]) for x in j.get("links", [])]; S("colecții", len(L))
        for t, h in L:
            if any(k in (t + h).lower() for k in ("irs", "water vapo", "tcwv", "instab", "moisture", "mtg")): S("   ", P.unquote(h), "|", t)
    except Exception as e: S("lista colecțiilor:", repr(e)[:150])
    def cate(c, a, b): return json.loads(ia("https://api.eumetsat.int/data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": c, "dtstart": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "dtend": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "si": 0, "c": 1})))
    for c, nume in (("0683", "Global Instability Indices"), ("0681", "CTTH"), ("0678", "Cloud Mask"), ("0680", "Cloud Type"), ("0684", "OCA"), ("0687", "LI, aria acumulată"), ("0691", "LI, fulgere"), ("0662", "FCI L1c"), ("1121", "Sentinel-3 OLCI, vapori de apă")):
        col = "EO:EUM:DAT:" + c
        try:
            N = {}
            for k in range(0, 92, 4): z = D(2026, 7, 1) + dt.timedelta(days=k); q = cate(col, z, z + dt.timedelta(days=1)); N[z.strftime("%m-%d")] = q.get("totalResults", (q.get("properties") or {}).get("totalResults"))
            v = [x for x in N.values() if x is not None]; t = dt.datetime.now(UTC); A = mtg.cauta(col, t - dt.timedelta(hours=30 if c == "1121" else 8), t); lat = sorted((x[1] - x[0]).total_seconds() / 60 for x in A); mb = [float(x[3]) / 1024 for x in A if x[3]]
            S("=====", col, nume, "| vara 2026, o zi din 4: %d zile, produse pe zi min %s, median %s, max %s" % (len(v), min(v, default=None), st.median(v) if v else None, max(v, default=None)), "| acum: %d produse, întârziere mediană %.1f min, p95 %.1f, max %.1f, MB median %.1f" % (len(A), st.median(lat), lat[int(.95 * (len(lat) - 1))], lat[-1], st.median(mb) if mb else -1) if lat else "| acum: niciun produs")
        except Exception as e: S("=====", col, nume, "eroare", repr(e)[:150])
    # Sentinel-3 deasupra zonei, 01.07–30.09.2026: cutia cercului de 400 km
    u = lambda si, a, b: "https://api.eumetsat.int/data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": "EO:EUM:DAT:1121", "dtstart": a, "dtend": b, "geo": "POLYGON((23 42,33 42,33 49,23 49,23 42))", "si": si, "c": 100}); Z = collections.defaultdict(list)
    try:
        for a, b in (("2026-07-01T00:00:00Z", "2026-07-31T23:59:59Z"), ("2026-08-01T00:00:00Z", "2026-08-31T23:59:59Z"), ("2026-09-01T00:00:00Z", "2026-09-30T23:59:59Z")):
            si = 0
            while True:
                F = json.loads(ia(u(si, a, b))).get("features", [])
                for f in F: p = f["properties"]; T = p["date"].split("/")[0]; o = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00")); pub = p.get("published") or p.get("updated"); Z[T[:10]].append((T[11:16], round((o(pub) - o(p["date"].split("/")[-1])).total_seconds() / 3600, 1), p["identifier"], round(float((p.get("productInformation") or {}).get("size") or 0) / 1024)))
                si += len(F)
                if len(F) < 100: break
        S("S3 în cutia de 400 km: zile cu treceri", len(Z), "| fișiere", sum(map(len, Z.values())), "| întârzierea, ore: median %.1f, min %.1f, max %.1f" % (st.median(x[1] for v in Z.values() for x in v), min(x[1] for v in Z.values() for x in v), max(x[1] for v in Z.values() for x in v)), "| ora trecerii UTC:", dict(sorted(collections.Counter(x[0][:2] for v in Z.values() for x in v).items())))
        for z in ("2026-07-01", "2026-07-03", "2026-07-12", "2026-07-22", "2026-08-25"): S("   ", z, Z.get(z, "nimic")[:4])
    except Exception as e: S("S3:", repr(e)[:200])
    for c in ("0683", "0678", "0680", "0684", "1121"):       # structura unui fișier
        col = "EO:EUM:DAT:" + c
        try:
            i = Z["2026-07-22"][0][2] if c == "1121" and Z.get("2026-07-22") else mtg.cauta(col, D(2026, 7, 22, 9), D(2026, 7, 22, 10))[0][2]; t0 = time.time(); F = mtg.adu(col, i); S("-----", col, i, "%.0f s" % (time.time() - t0), {k.split("/")[-1][-60:]: round(len(b) / 1e6, 2) for k, b in F.items()})
            for k, b in F.items():
                with h5py.File(io.BytesIO(b), "r") as f:
                    def arata(n, o):
                        if isinstance(o, h5py.Dataset) and o.ndim >= 1: S("    ", n, o.shape, o.dtype, {a: (x.decode()[:90] if isinstance(x := o.attrs[a], bytes) else str(x)[:90]) for a in ("long_name", "units", "scale_factor", "add_offset", "flag_meanings") if a in o.attrs})
                    f.visititems(arata)
        except Exception as e: S("-----", col, "eroare", repr(e)[:200])


def ecmwf():
    """ECMWF open data, oglinda AWS: se păstrează vara 2026? Ce mărimi, cu ce pas, și când a fost publicat fiecare fișier (LastModified)"""
    B = "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/"; ns = "{http://s3.amazonaws.com/doc/2006-03-01/}"
    def lista(pref):
        K, tok = [], None
        while True:
            r = X.fromstring(ia(B + "?list-type=2&max-keys=1000&prefix=" + P.quote(pref) + ("&continuation-token=" + P.quote(tok, safe="") if tok else ""))); K += [(c.find(ns + "Key").text, int(c.find(ns + "Size").text), c.find(ns + "LastModified").text) for c in r.iter(ns + "Contents")]; q = r.find(ns + "NextContinuationToken"); tok = q.text if q is not None else None
            if not tok: return K
    lat = collections.defaultdict(list); lipsa = []
    for k in range(92):
        z = dt.date(2026, 7, 1) + dt.timedelta(days=k)
        for h in ("00", "06", "12", "18"):
            fel = "oper" if h in ("00", "12") else "scda"; T = z.strftime("%Y%m%d"); L = []
            for fluxul in (fel, "oper"):
                L = lista("%s/%sz/ifs/0p25/%s/" % (T, h, fluxul))
                if L: break
            Q = {int(a.split("-")[1][:-1]): (b, c) for a, b, c in ((x[0].split("/")[-1], x[1], x[2]) for x in L) if a.endswith("-fc.grib2")}
            if not all(s in Q for s in range(3, 25, 3)): lipsa.append(T + h); continue
            t0 = D(z.year, z.month, z.day, int(h)); lat[h].append(max((dt.datetime.fromisoformat(Q[s][1].replace("Z", "+00:00")) - t0).total_seconds() / 3600 for s in range(3, 25, 3)))
    S("ECMWF AWS, vara 2026: rulări complete +3…+24:", {h: len(v) for h, v in lat.items()}, "din 92; lipsă", len(lipsa), lipsa[:8]); S("   publicarea pe AWS după ora rulării, ore: ", {h: "median %.1f, p95 %.1f, max %.1f" % (st.median(v), sorted(v)[int(.95 * (len(v) - 1))], max(v)) for h, v in lat.items()})
    for T, h in (("20260722", "12"), ("20260501", "12")):
        try:
            L = lista("%s/%sz/ifs/0p25/oper/" % (T, h)); i = next(x[0] for x in L if x[0].endswith("-6h-oper-fc.index")); M = [json.loads(r) for r in ia(B + i).decode().splitlines()]; G = collections.defaultdict(list); [G[m["param"]].append((m.get("levelist") or m["levtype"], m["_length"])) for m in M]; S(T + h, "termene", len([x for x in L if x[0].endswith("fc.index")]), "| mărimi:", {p: ([str(a) for a, _ in v] if len(v) < 14 else len(v), round(sum(b for _, b in v) / 1e6, 1)) for p, v in sorted(G.items())})
        except Exception as e: S(T, h, repr(e)[:150])
if __name__ == "__main__": {"sateliti": sateliti, "ecmwf": ecmwf}[sys.argv[1]]()
