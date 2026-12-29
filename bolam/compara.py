"""Doar citește. Compară BOLAM cu modelele folosite, după PROTOCOL.md. python compara.py <dosarul cu bolam_*.json>"""
import glob, json, sys, time, urllib.request as U
from datetime import datetime, timedelta, timezone
import numpy as np
D = [json.load(open(p)) for p in sorted(glob.glob(sys.argv[1] + "/**/bolam_*.json", recursive=True))]; S = json.load(open("_stare/arhiva_orara.json")); OM = {"ALADIN": "chmi_aladin_central_europe_2km", "ICON": "icon_eu", "ECMWF": "ecmwf_ifs"}; NM = ["BOLAM", "ALADIN", "ALARO", "ICON", "ECMWF"]; X = []
arr = lambda a: np.array([[np.nan if z is None else z for z in y] for y in a], float)
def om(m, d, t0):
    o = np.full((72, len(d["st"])), np.nan)
    for a in range(0, len(d["st"]), 60):
        q = slice(a, a + 60); u = "https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&run=%s&forecast_hours=73&hourly=precipitation&timezone=GMT&timeformat=unixtime" % (",".join("%.4f" % x for x in d["lat"][q]), ",".join("%.4f" % x for x in d["lon"][q]), ",".join("nan" for _ in d["lat"][q]), OM[m], t0.strftime("%Y-%m-%dT%H:%M"))
        for k in range(4):
            try: J = json.loads(U.urlopen(u, timeout=120).read()); break
            except Exception as x: J = None; print("BC|  ", m, t0.strftime("%d %H"), repr(x)[:90], getattr(x, "read", lambda: b"")()[:160]); time.sleep(25)
        for n, z in enumerate(J or []):
            for t, y in zip(z["hourly"]["time"], z["hourly"]["precipitation"]):
                h = (t - int(t0.timestamp())) // 3600
                if 1 <= h <= 72 and y is not None: o[h - 1, a + n] = y
        time.sleep(4)
    return o
for d in D:
    t0 = datetime.strptime(d["run"], "%Y%m%d%H").replace(tzinfo=timezone.utc); M = {"BOLAM": arr(d["BOLAM"]), "ALARO": arr(d["ALARO"]), **{m: om(m, d, t0) for m in OM}}; Y = np.full((72, len(d["st"])), np.nan)
    for h in range(72):
        k = (t0 + timedelta(hours=h + 1)).strftime("%Y-%m-%dT%H")
        for n, s in enumerate(d["st"]):
            r = (S.get(str(s)) or {}).get(k)
            if r and 5 <= len(r) <= 9 and r[4] is not None: Y[h, n] = r[4]
    print("BC| rularea", d["run"], "ore-stație:", {m: int(np.isfinite(v).sum()) for m, v in M.items()}, "măsurate", int(np.isfinite(Y).sum()))
    for z in range(3):
        for n in range(len(d["st"])):
            q = slice(24 * z, 24 * z + 24); ok = np.isfinite(Y[q, n]); w = [M[m][q, n][ok] for m in NM]
            if ok.sum() >= 20: X.append([int(d["run"]), z + 1, n, int((t0 + timedelta(days=z)).strftime("%Y%m%d")), np.hypot((d["lon"][n] - 28.05) * 78.1, (d["lat"][n] - 45.43) * 110.6), Y[q, n][ok].sum()] + [x.sum() if np.isfinite(x).all() else np.nan for x in w])
X = np.array(X, float); print("BC| cazuri", len(X), "pe model:", dict(zip(NM, np.isfinite(X[:, 6:]).sum(0).tolist()))); T = X[np.isfinite(X).all(1)]; print("BC| cazuri comune tuturor:", len(T), "rulări", sorted({int(r) for r in T[:, 0]}))
def sc(w, c):
    y, p = w[:, 5], w[:, 6 + c]; o = {"abatere": (p - y).mean(), "MAE": abs(p - y).mean(), "RMSE": ((p - y) ** 2).mean() ** .5, "r": np.corrcoef(p, y)[0, 1] if len(y) > 2 and y.std() and p.std() else np.nan}
    for L in (1, 5, 10):
        a, b, m = ((p >= L) & (y >= L)).sum(), ((p >= L) & (y < L)).sum(), ((p < L) & (y >= L)).sum(); e = (a + b) * (a + m) / len(y); o["ETS%d" % L] = (a - e) / (a + b + m - e) if a + b + m - e > 0 else np.nan
        o["POD%d" % L] = a / (a + m) if a + m else np.nan; o["FAR%d" % L] = b / (a + b) if a + b else np.nan
    return o
rng = np.random.default_rng(1)
for nume, z in [("ziua %d" % k, T[:, 1] == k) for k in (1, 2, 3)] + [("ziua 1, Galați 100 km", (T[:, 1] == 1) & (T[:, 4] <= 100))]:
    w = T[z]
    if len(w) < 10: print("BC|", nume, "prea puține cazuri:", len(w)); continue
    zi = sorted(set(w[:, 3])); print("BC| ==", nume, "cazuri", len(w), "zile", len(zi), "măsurat, medie %.2f mm; ≥ 1 mm: %d; ≥ 5: %d; ≥ 10: %d" % (w[:, 5].mean(), *[(w[:, 5] >= L).sum() for L in (1, 5, 10)])); R = [sc(w, c) for c in range(5)]
    for c, m in enumerate(NM): print("BC|   %-7s" % m, "; ".join("%s %.2f" % q for q in R[c].items()))
    B = [np.vstack([w[w[:, 3] == q] for q in rng.choice(zi, len(zi))]) for _ in range(1000)] if len(zi) > 2 else []
    for c in range(1, 5):
        if B: g = [abs(b[:, 6] - b[:, 5]).mean() - abs(b[:, 6 + c] - b[:, 5]).mean() for b in B]; print("BC|   MAE BOLAM − %s: %+.2f mm [%.2f, %.2f]" % (NM[c], R[0]["MAE"] - R[c]["MAE"], *np.percentile(g, [5, 95])))
    if nume == "ziua 1": print("BC| CRITERIUL din protocol:", "MAE", R[0]["MAE"] <= np.median([x["MAE"] for x in R[1:]]), "ETS1", R[0]["ETS1"] >= np.median([x["ETS1"] for x in R[1:]]))
