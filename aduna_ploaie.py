"""Doar citește. Ploaia orară la stații: măsurători, ALARO (ANM, rulările 00 UTC, cumulul brut) și alte modele pe aceleași rulări."""
import base64, http.client, io, json, os, ssl, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import numpy as np
import alaro_harti as al, evaluare as e
from schimb import apply_products
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
UTC = timezone.utc; S = json.load(open(e.STORE)); IDS, LON, LAT, _ = e.stations(); IDS = [str(x) for x in IDS]; NS = len(IDS)
R = [datetime(2026, 12, z, tzinfo=UTC) for z in range(13, 25)]; H = list(range(1, 31)); X = {}
Y = np.full((len(R), len(H), NS), np.nan, np.float32)
for a, r in enumerate(R):
    for b, h in enumerate(H):
        for n, w in enumerate(IDS):
            v = e.obs_value(S.get(w), r + timedelta(hours=h), "P"); Y[a, b, n] = np.nan if v is None else v
print("măsurători", int(np.isfinite(Y).sum()), "≥0,1:", int((Y >= .1).sum()), "≥1:", int((Y >= 1).sum()))
u = urllib.parse.urlparse(al.BASE); cheie = [k for k, v in al.WANT.items() if v == "prectot"][0]
II, JJ = np.round((LON - al.LON1) / al.DLON).astype(int), np.round((LAT - al.LAT1) / al.DLAT).astype(int)


def ploaia(x):
    """caută mesajul ploii după antete, cu cereri parțiale pe aceeași conexiune; întoarce cumulul la stații"""
    a, h = x; nume = u.path + "alaro4_grib_%s_%02d" % (R[a].strftime("%Y%m%d%H"), h)
    for inc in range(3):
        try:
            c = http.client.HTTPSConnection(u.netloc, timeout=60); o = n = 0

            def ia(i, j):
                c.request("GET", nume, headers={"Range": "bytes=%d-%d" % (i, j), "User-Agent": "HartiALARO4/1.0"}); q = c.getresponse(); b = q.read(); return q.status, b
            while True:
                s, b = ia(o, o + 63); n += 1
                if s != 206 or b[:4] != b"GRIB":
                    return x, None, "status %s după %d mesaje" % (s, n)
                L = b[4] << 16 | b[5] << 8 | b[6]; P = b[8:]
                if (P[8], P[9], P[10] << 8 | P[11]) == cheie:
                    s, b = ia(o, o + L - 1); out = {}; al.parse_messages(b, out); f = out["prectot"]; return x, (f["v"], f["p1"], f["p2"], n, o), None
                o += L
        except Exception as er:
            err = "%s %s" % (type(er).__name__, er); time.sleep(3)
    return x, None, err


A = np.full((len(R), len(H), NS), np.nan, np.float32); t0 = time.time(); prob = []
with ThreadPoolExecutor(6) as ex:
    for (a, h), v, er in ex.map(ploaia, [(a, h) for a in range(len(R)) for h in range(1, 31)]):
        if v is None:
            prob.append((R[a].day, h, er)); continue
        f, p1, p2, n, o = v
        if (p1, p2) != (0, h):
            prob.append((R[a].day, h, "interval %s-%s" % (p1, p2))); continue
        A[a, h - 1] = f[JJ, II]
print("ALARO: %.0f s; câmpuri %d; probleme %d %s" % (time.time() - t0, int(np.isfinite(A[:, :, 0]).sum()), len(prob), prob[:8]))
alt = e.station_alt(); M = {"ICON": "icon_eu", "ECMWF": "ecmwf_ifs", "ARPEGE": "meteofrance_arpege_europe"}; P = np.full((len(M), len(R), len(H), NS), np.nan, np.float32)
for m, (nm, idm) in enumerate(M.items()):
    for a, r in enumerate(R):
        el = ",".join("nan" if nm in ("ICON", "ECMWF") or not np.isfinite(alt[n]) else "%.0f" % alt[n] for n in range(NS))
        q = ("https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&models=%s&run=%s&forecast_hours=31&hourly=precipitation&timezone=GMT&timeformat=unixtime"
             % (",".join("%.3f" % x for x in LAT), ",".join("%.3f" % x for x in LON), el, idm, r.strftime("%Y-%m-%dT%H:%M")))
        for inc in range(3):
            try:
                J = json.loads(e.http(q, timeout=90, tries=1)); break
            except Exception as er:
                J = None; print("  ", nm, r.day, str(er)[:80]); time.sleep(45)
        for n, x in enumerate(J or []):
            for t, y in zip(x["hourly"]["time"], x["hourly"]["precipitation"]):
                h = (t - int(r.timestamp())) // 3600
                if 1 <= h <= 30 and y is not None:
                    P[m, a, h - 1, n] = y
        time.sleep(17)
    print(nm, "valori", int(np.isfinite(P[m]).sum()))
f = io.BytesIO(); np.savez_compressed(f, Y=Y, A=A, P=P, M=np.array(list(M)), IDS=np.array(IDS), LON=LON, LAT=LAT, R=np.array([r.strftime("%Y%m%d%H") for r in R])); b = base64.b64encode(f.getvalue()).decode()
print("INTRARI_INCEPUT"); [print("I:" + b[k:k + 6000]) for k in range(0, len(b), 6000)]; print("INTRARI_SFARSIT")
