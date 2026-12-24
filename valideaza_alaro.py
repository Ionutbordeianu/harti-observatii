"""Doar citește. 1) pagina ALARO refăcută cu sursa corectată (fără publicare); 2) ploaia la 1–2, 3–4 și 5–6 h pe rulări independente, 5 modele."""
import base64, io, json, os, sys, time
from datetime import datetime, timedelta, timezone
import numpy as np
import evaluare as e
from schimb import apply_products

UTC = timezone.utc; X = {}; print("Acum", datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"))
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
S = json.load(open(e.STORE, encoding="utf-8")); IDS, LON, LAT, NUME = e.stations(); IDS = [str(x) for x in IDS]; NS = len(IDS)


def pas1():
    sys.path.insert(0, os.path.abspath("harti-meteo")); import alaro_harti as al, re
    H = al.http(al.BASE).decode("utf-8", "replace"); print("rulări ALARO la ANM:", sorted(set(re.findall(r"alaro4_grib_(\d{10})_", H)))); t0 = time.time(); al.update(True); print("pagina refăcută în %.0f s" % (time.time() - t0))
    m = al.current_meta(); g = m["grid"]; print("format", m["format"], "rularea", m["run"], "intervale", m["pint"][:4], "…", m["pint"][-2:]); i = np.round((LON - g["lon0"]) / g["dlon"]).astype(int); j = np.round((LAT - g["lat0"]) / g["dlat"]).astype(int); A, T = [], 0
    d = next(p for p in (al.DATA, os.path.join(al.DATA, m["run"])) if os.path.exists(os.path.join(p, "h01.js"))); V = {k: [] for k in ("fzra", "snc")}
    for h in m["hours"]:
        f = e.js_obj(open(os.path.join(d, "h%02d.js" % h), encoding="utf-8").read())["f"]; q = e.field(f["prectot"], g["h"], g["w"]); T = T + q; A.append(q[j, i])
        for k in V:
            V[k].append(e.field(f[k], g["h"], g["w"])[j, i])
    v = e.SITE + "harti-meteo/data/" + m["run"]; h = m["hours"][-1]; w = e.js_obj(e.http(v + "/h%02d.js" % h, timeout=90).decode())["f"]; q = e.field(w["prectot"], g["h"], g["w"])
    print("totalul pe +%d h, media zonei: suma orelor %.3f mm, cumulul paginii vechi %.3f mm; minimul orar %.3f" % (h, T.mean(), q.mean(), min(float(a.min()) for a in A)))
    N = [0, 0]
    for k, h in enumerate(m["hours"]):
        w = e.js_obj(e.http(v + "/h%02d.js" % h, timeout=90).decode())["f"]; o = e.field(w["fzra"], g["h"], g["w"])[j, i]; N[0] += int((o >= .1).sum()); N[1] += int((V["fzra"][k] >= .1).sum())
    print("ploaie care îngheață ≥ 0,1 mm la stații, ore-stație: pagina de azi %d, corect %d" % tuple(N)); X["ALARO_P_sursa_noua"] = np.round(np.array(A), 2).astype(np.float32); X["ore_sursa"] = np.array(m["hours"])


def pas2():
    ale = sorted(set(range(0, NS, 8)) | {n for n, x in enumerate(NUME) if str(x) in ("Galați", "Brăila", "Tecuci", "Bârlad")})[:24]; alt = e.station_alt(); OM = {"ICON": "icon_eu", "ECMWF": "ecmwf_ifs", **{n: m for n, m, _, _ in e.OM_MODELS}}; M = list(OM)
    R = [datetime(2026, 12, z, o, tzinfo=UTC) for z in range(13, 24) for o in (0, 12)]; P = np.full((len(R), len(M), 6, len(ale)), np.nan); Y = np.full((len(R), 6, len(ale)), np.nan)
    t0 = time.time(); esec = 0
    for a in sorted(range(len(R)), key=lambda q: (q * 7) % len(R)):       # răspândite pe toată perioada, dacă nu ajunge timpul
        ref = R[a]
        if time.time() - t0 > 900:
            print('  timp epuizat'); break
        for k in range(6):
            for n, s in enumerate(ale):
                y = e.obs_value(S.get(IDS[s]), ref + timedelta(hours=k + 1), "P"); Y[a, k, n] = np.nan if y is None else y
        if not np.isfinite(Y[a]).any():
            print("  fără măsurători:", ref); continue
        for b, m in enumerate(M):
            el = ",".join("nan" if m in ("ICON", "ECMWF") or not np.isfinite(alt[n]) else "%.0f" % alt[n] for n in ale)
            u = ("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&run=%s&forecast_hours=7&hourly=precipitation&timezone=GMT&timeformat=unixtime"
                 % (",".join("%.4f" % LAT[n] for n in ale), ",".join("%.4f" % LON[n] for n in ale), el, OM[m], ref.strftime("%Y-%m-%dT%H:%M")))
            for pr in range(2):
                try:
                    J = json.loads(e.http(u, timeout=60, tries=1)); break
                except Exception as x:
                    J = None; er = x; esec += 1; time.sleep(20)
            if J is None:
                print("  ", m, ref.strftime("%d %H"), str(er)[:60]); continue
            for n, x in enumerate(J):
                for t, y in zip(x["hourly"]["time"], x["hourly"]["precipitation"]):
                    h = (t - int(ref.timestamp())) // 3600
                    if 1 <= h <= 6 and y is not None:
                        P[a, b, h - 1, n] = y
            time.sleep(3.5)
    X.update(P=P.astype(np.float32), Y=Y.astype(np.float32), MODELE=np.array(M), RULARI=np.array([r.strftime("%Y%m%d%H") for r in R]), STATII=np.array([IDS[n] for n in ale])); print("rulări complete:", int(np.isfinite(P).any((2, 3)).all(1).sum()), "din", len(R), "| cazuri:", int((np.isfinite(P).all(1) & np.isfinite(Y)).sum()))


for f in ((pas1,) if sys.argv[1] == '1' else (pas2,)):
    try:
        f()
    except Exception as x:
        import traceback; print("NU A MERS", type(x).__name__, x); traceback.print_exc(file=sys.stdout)
f = io.BytesIO(); np.savez_compressed(f, **X); b = base64.b64encode(f.getvalue()).decode(); print("INTRARI_INCEPUT"); [print("I:" + b[k:k + 6000]) for k in range(0, len(b), 6000)]; print("INTRARI_SFARSIT")
