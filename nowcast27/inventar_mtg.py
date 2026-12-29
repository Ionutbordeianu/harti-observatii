"""Data Store EUMETSAT, căutarea publică, fără cheie: câte produse există pe zi în vara 2026 și acum, mărimea lor, întârzierea publicării. Nu descarcă produse."""
import collections, datetime as dt, json, statistics as st, time, urllib.parse as P, urllib.request as U
S = lambda *a: print("MT|", *a, flush=True); C = {"EO:EUM:DAT:0681": "CTTH, temperatura și înălțimea vârfului norilor", "EO:EUM:DAT:0684": "OCA, analiza norilor", "EO:EUM:DAT:0687": "LI, suprafața cu fulgere acumulată", "EO:EUM:DAT:0662": "FCI L1c, canale", "EO:EUM:DAT:0691": "LI, fulgere"}
def cauta(col, a, b, cate=100):
    u = "https://api.eumetsat.int/data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": col, "dtstart": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "dtend": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "si": 0, "c": cate})
    for n in range(4):
        try: return json.loads(U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=60).read())
        except Exception as e: er = "%s %s" % (type(e).__name__, getattr(e, "code", "")); time.sleep(4)
    return {"eroare": er}
D = dt.datetime
for c, nume in C.items():
    j = cauta(c, D(2026, 7, 15), D(2026, 7, 16)); S("=====", c, nume, "| chei:", list(j)[:8], j.get("eroare", ""))
    if not j.get("features"): continue
    p = j["features"][0]["properties"]; S("proprietăți:", json.dumps(p, ensure_ascii=False)[:900])
    n = {}
    for k in range(92): z = D(2026, 7, 1) + dt.timedelta(days=k); q = cauta(c, z, z + dt.timedelta(days=1), cate=1); n[z.date()] = q.get("totalResults", (q.get("properties") or {}).get("totalResults")); time.sleep(.15)
    v = [x for x in n.values() if x is not None]; med = st.median(v) if v else 0; S("vara 2026: zile cu răspuns %d din 92, produse pe zi: min %s, median %s, max %s; zile sub 90 %% din median: %s" % (len(v), min(v, default=None), med, max(v, default=None), [str(z) for z, x in n.items() if x is not None and x < .9 * med][:20]))
    az = D.utcnow() if False else D.now(dt.timezone.utc).replace(tzinfo=None); j = cauta(c, az - dt.timedelta(hours=12), az); lat, mb = [], []
    for f in j.get("features", []):
        p = f["properties"]; T = p["date"].split("/")[-1].replace("Z", "+00:00"); u = (p.get("updated") or p.get("published") or "").replace("Z", "+00:00")
        if u: lat.append((D.fromisoformat(u) - D.fromisoformat(T)).total_seconds() / 60)
        x = (p.get("productInformation") or {}).get("size"); mb.append(x / 1024 if x else None)
    S("ultimele 12 h:", len(j.get("features", [])), "produse; întârziere (publicare − sfârșitul intervalului), minute: median %.1f, p95 %.1f, max %.1f" % (st.median(lat), sorted(lat)[int(.95 * len(lat))], max(lat)) if lat else "fără timp de publicare", "| MB median", st.median([x for x in mb if x]) if any(mb) else None)
