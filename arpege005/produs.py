"""Pas fără cheie (B46-5): ce folosește portalul de fapt? Open-Meteo `meteofrance_arpege_europe`, aceeași rulare, față de fișierele oficiale 0,1° și 0,05°, la aceleași puncte. python produs.py <dosar GRIB>"""
import datetime as dt, glob, json, os, sys, time, urllib.request
import numpy as np
from cerut import cerute, ora, valideaza
P = lambda *a: print("AO|", *a, flush=True)
# (nume, latitudine, longitudine, altitudinea stației)
S = [("Galați", 45.473, 28.032, 69), ("Tecuci", 45.842, 27.409, 60), ("Brăila", 45.207, 27.920, 15), ("Tulcea", 45.191, 28.824, 4), ("Bârlad", 46.233, 27.644, 172), ("Focșani", 45.688, 27.200, 57), ("Iași", 47.171, 27.630, 102), ("București", 44.510, 26.078, 90), ("Constanța", 44.214, 28.646, 13), ("Cluj", 46.778, 23.571, 410), ("Craiova", 44.310, 23.867, 192), ("Timișoara", 45.771, 21.260, 86), ("Vârful Omu", 45.446, 25.457, 2504), ("Ceahlău", 46.978, 25.950, 1897), ("Predeal", 45.507, 25.584, 1090), ("Rarău", 47.450, 25.567, 1536)]
V = {"tp": ("precipitation", lambda x: x), "t2m": ("temperature_2m", lambda x: x - 273.15), "rh2m": ("relative_humidity_2m", lambda x: x), "rafala": ("wind_gusts_10m", lambda x: x), "presiune": ("pressure_msl", lambda x: x / 100), "nori": ("cloud_cover", lambda x: x)}
F = {}
for p in glob.glob(sys.argv[1] + "/**/*.grib2", recursive=True):
    r, n, v, h = os.path.basename(p)[:-6].split("_"); z = "%s-%s-%sT%s.00.00Z" % (r[:4], r[4:6], r[6:8], r[9:]); q = valideaza(open(p, "rb").read(), n, z, v, int(h), valori=True); F[z, n, v, int(h)] = np.array(q["valori"]).reshape(q["nj"], q["ni"])
B = {"0,1": ("01", .1), "0,05": ("005", .05)}
for z in sorted({k[0] for k in F}):
    for fel, el in (("brut (elevation=nan)", ",".join("nan" for _ in S)), ("ca portalul (altitudinea stației)", ",".join(str(s[3]) for s in S))):
        u = "https://single-runs-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&elevation=%s&run=%s&hourly=%s&models=meteofrance_arpege_europe&forecast_hours=73&wind_speed_unit=ms&timezone=GMT&timeformat=unixtime" % (",".join(str(s[1]) for s in S), ",".join(str(s[2]) for s in S), el, z[:13] + ":00", ",".join(v[0] for v in V.values())); j = None
        for k in range(4):
            try: j = json.loads(urllib.request.urlopen(u, timeout=60).read()); break
            except Exception as e: er = "%s %s" % (type(e).__name__, getattr(e, "read", lambda: b"")()[:160]); time.sleep(5)
        if j is None: P(z, fel, "nu răspunde:", er); continue
        t0 = int(ora(z).timestamp()); P(z, fel, "puncte", len(j), "unități", j[0]["hourly_units"], "| celula aleasă la Galați", (j[0]["latitude"], j[0]["longitude"], j[0].get("elevation")), "| ore de ploaie", sum(x is not None for x in j[0]["hourly"]["precipitation"]))
        for v, (om, f) in V.items():
            for nume, (n, d) in B.items():
                D, E, X = [], [], []
                for (z_, n_, v_, h), a in F.items():
                    if (z_, n_, v_) != (z, n, v): continue
                    for s, x in zip(S, j):
                        T = x["hourly"]["time"]; y = x["hourly"][om][T.index(t0 + 3600 * h)] if t0 + 3600 * h in T else None
                        if y is None: continue
                        J, I = (49 - s[1]) / d, (s[2] - 19) / d; D.append(y - f(a[int(round(J)), int(round(I))])); jc, ic = (49 - x["latitude"]) / d, (x["longitude"] - 19) / d; E.append(y - f(a[int(round(jc)), int(round(ic))])); j0, i0 = int(J), int(I); w, q = J - j0, I - i0; X.append(y - f(a[j0, i0] * (1 - w) * (1 - q) + a[j0 + 1, i0] * w * (1 - q) + a[j0, i0 + 1] * (1 - w) * q + a[j0 + 1, i0 + 1] * w * q))
                g = lambda e: "med %+.3f |max| %.3f, identice (≤ rotunjire) %.0f %%" % (np.mean(e), np.max(np.abs(e)), 100 * np.mean(np.abs(e) <= (.0505 if v != "rh2m" and v != "nori" else .505)))
                if D: P("  ", om, "față de oficial", nume, "n", len(D), "| celula cea mai apropiată:", g(D), "| celula declarată de Open-Meteo:", g(E), "| biliniar:", g(X))
        time.sleep(5)
