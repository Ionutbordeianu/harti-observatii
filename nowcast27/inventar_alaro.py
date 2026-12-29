"""ALARO-4 ANM, sursa oficială: ce rulări sunt acum pe server, cât sunt de întregi, când au fost publicate, ce conține fiecare fișier. Numai citire. python inventar_alaro.py"""
import collections, datetime as dt, email.utils as eu, re, statistics as st, urllib.request as U
import numpy as np, eccodes as ec
B = "https://opendata.geo.meteoromania.ro/nwp/alaro4/"; S = lambda *a: print("AA|", *a, flush=True); UTC = dt.timezone.utc
def ia(u, m="GET"):
    for k in range(4):
        try:
            with U.urlopen(U.Request(u, method=m, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120) as r: return r.headers, r.read()
        except Exception as e: er = e
    raise er
h, b = ia(B); t = b.decode("utf8", "replace"); S("lista, exemplu:", re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", t))[-260:]); N = sorted(set(re.findall(r"alaro4_grib_(\d{10})_(\d{2,3})", t))); R = collections.defaultdict(list); [R[r].append(int(x)) for r, x in N]
S("acum", dt.datetime.now(UTC).strftime("%d.%m %H:%M UTC"), "| rulări pe server:", len(R), min(R), max(R), "| ciclurile:", dict(collections.Counter(r[8:] for r in R))); Z = [dt.datetime.strptime(r, "%Y%m%d%H").date() for r in R]; lip = [str(min(Z) + dt.timedelta(days=k)) for k in range((max(Z) - min(Z)).days + 1) if min(Z) + dt.timedelta(days=k) not in Z]; S("zile lipsă între ele:", lip or "niciuna")
L, nec = [], []
for r in sorted(R):
    x = R[r]; q = {}; T = dt.datetime.strptime(r, "%Y%m%d%H").replace(tzinfo=UTC)
    for f in (min(x), 8, 24, max(x)):
        try: g, _ = ia("%salaro4_grib_%s_%02d" % (B, r, f), "HEAD"); q[f] = (int(g.get("Content-Length") or -1), (eu.parsedate_to_datetime(g["Last-Modified"]) - T).total_seconds() / 3600 if g.get("Last-Modified") else None)
        except Exception as e: q[f] = (-1, None)
    gol = [f for f, y in q.items() if y[0] <= 0]; a = [y[1] for y in q.values() if y[1] is not None]; S("rularea", r, "termene", len(x), "%d…%d" % (min(x), max(x)), "| MB la probe:", [round(y[0] / 1e6, 1) for y in q.values()], "| scrise la +%.1f … +%.1f h de la rulare" % (min(a), max(a)) if a else "| fără oră", "| GOALE: %s" % gol if gol else "")
    if a and not gol: L.append(max(a))
    if len(x) < 79 or gol: nec.append(r)
S("rulări neîntregi la probă:", nec or "niciuna"); S("ora ultimei scrieri, de la rulare: median %.1f h, min %.1f, max %.1f (republicările o măresc)" % (st.median(L), min(L), max(L)))
r = [x for x in sorted(R) if x not in nec][-1]
for f in (0, 1, 8, 9):
    _, b = ia("%salaro4_grib_%s_%02d" % (B, r, f)); p = 0; M = []
    while (p := b.find(b"GRIB", p)) >= 0:
        ed = b[p + 7]; n = int.from_bytes(b[p + 4:p + 7], "big") if ed == 1 else int.from_bytes(b[p + 8:p + 16], "big"); i = ec.codes_new_from_message(b[p:p + n]); g = lambda k: ec.codes_get(i, k, ktype=str) if ec.codes_is_defined(i, k) else "–"; v = ec.codes_get_values(i); M.append((g("indicatorOfParameter") if ed == 1 else g("paramId"), g("shortName"), g("indicatorOfTypeOfLevel") if ed == 1 else g("typeOfLevel"), g("level"), g("stepType"), g("stepRange"), "%.4g…%.4g" % (v.min(), v.max())))
        if len(M) == 1: S("fișierul", r, "+%d h" % f, "GRIB", ed, "grila", g("Ni"), "x", g("Nj"), "lat", g("latitudeOfFirstGridPointInDegrees"), g("latitudeOfLastGridPointInDegrees"), "lon", g("longitudeOfFirstGridPointInDegrees"), g("longitudeOfLastGridPointInDegrees"), "pas", g("iDirectionIncrementInDegrees"), g("jDirectionIncrementInDegrees"), "| MB %.1f" % (len(b) / 1e6))
        ec.codes_release(i); p += n
    S("  mesaje", len(M)); [S("   ", m) for m in M]
