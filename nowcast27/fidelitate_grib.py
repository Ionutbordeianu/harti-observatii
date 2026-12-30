"""Prima citire a unui model nou (ICON-IL 2,8 km al IMS, când va fi primit; merge la orice GRIB). Nu dă ponderi și nu judecă modelul. python fidelitate_grib.py FISIER [FISIER ...]
   Spune: rularea, grila, acoperirea cercului de 400 km și a zonei Galați, mărimile cu unități și niveluri, termenele, felul fiecărui interval (cumul de la început, pe oră, instantaneu), valorile lipsă și verificările fizice simple.
   Ora din nume nu se crede: rularea vine din conținut. Disponibilitatea nu se poate afla din fișier: se notează la prima recepție."""
import collections, datetime as dt, sys
import numpy as np
S = lambda *a: print("GR|", *a, flush=True); GL = (45.4353, 28.0480)
LIMITE = {"K": (170, 340), "%": (-1, 110), "Pa": (0, 1.1e5), "m s**-1": (-150, 150), "kg m**-2": (-1e-3, 2000), "kg kg**-1": (-1e-4, .05), "J kg**-1": (-2000, 9000)}


def mesaje(b):
    import eccodes as ec
    p = 0
    while (p := b.find(b"GRIB", p)) >= 0:
        ed = b[p + 7]; n = int.from_bytes(b[p + 4:p + 7], "big") if ed == 1 else int.from_bytes(b[p + 8:p + 16], "big")
        if ed not in (1, 2) or p + n > len(b) or b[p + n - 4:p + n] != b"7777": yield None; p += 4; continue      # fișier tăiat sau 4 octeți întâmplători
        i = ec.codes_new_from_message(b[p:p + n])
        try:
            g = lambda k, d=None: ec.codes_get(i, k) if ec.codes_is_defined(i, k) else d; ec.codes_set(i, "missingValue", 9.999e20); v = ec.codes_get_values(i); v = np.where(v == 9.999e20, np.nan, v); m = {k: g(k) for k in ("shortName", "name", "units", "typeOfLevel", "level", "stepType", "startStep", "endStep", "dataDate", "dataTime", "gridType", "Ni", "Nj", "centre", "generatingProcessIdentifier")}; m["ed"] = ed; m["v"] = v
            try: m["la"], m["lo"] = ec.codes_get_array(i, "latitudes"), (ec.codes_get_array(i, "longitudes") + 180) % 360 - 180
            except ec.CodesInternalError: m["la"] = m["lo"] = None              # grilă nestructurată: coordonatele vin din fișierul de grilă
            yield m
        finally: ec.codes_release(i)
        p += n


def acoperire(la, lo, v, raza, pas=10.):
    """partea din disc care are o valoare a modelului la cel mult 1,5 × pasul grilei"""
    from scipy.spatial import cKDTree
    k = np.cos(np.radians(GL[0])) * 111.32; ok = np.isfinite(v) & (np.hypot((la - GL[0]) * 110.57, (lo - GL[1]) * k) <= raza + 60)
    if ok.sum() < 4: return 0., None
    P = np.stack([la[ok] * 110.57, lo[ok] * k], 1); T = cKDTree(P); g = np.median(T.query(P[::max(len(P) // 2000, 1)], k=2)[0][:, 1]); y, x = np.mgrid[-raza:raza + 1:pas, -raza:raza + 1:pas]; d = np.hypot(y, x) <= raza; e = T.query(np.stack([y[d] + GL[0] * 110.57, x[d] + GL[1] * k], 1))[0]; return float((e <= 1.5 * g).mean()), float(g)


def raport(fisiere):
    M = [m for f in fisiere for m in mesaje(open(f, "rb").read())]; rau = sum(m is None for m in M); M = [m for m in M if m]; R = {"mesaje": len(M), "stricate": rau, "probleme": []}
    if not M: R["probleme"].append("niciun mesaj GRIB"); return R
    R["rulari"] = sorted({"%08d %04d" % (m["dataDate"], m["dataTime"]) for m in M}); R["grile"] = dict(collections.Counter("%s %sx%s" % (m["gridType"], m["Ni"], m["Nj"]) for m in M)); R["centru"] = sorted({str(m["centre"]) for m in M}); m = M[0]
    if len(R["rulari"]) > 1: R["probleme"].append("mai multe rulări amestecate")
    if rau: R["probleme"].append("%d mesaje tăiate sau stricate" % rau)
    if m["la"] is None: R["probleme"].append("fără coordonate în fișier: cere fișierul de grilă")
    else:
        for nume, r in (("400 km", 400), ("Galați 100 km", 100), ("Galați 60 km", 60)): a, g = acoperire(np.asarray(m["la"]), np.asarray(m["lo"]), m["v"], r); R["acoperire " + nume] = round(a, 3); R["pas km"] = g and round(g, 2)
        if R["acoperire 400 km"] < .99: R["probleme"].append("nu acoperă tot cercul de 400 km")
    C = collections.defaultdict(list); [C[m["shortName"], m["units"], m["typeOfLevel"], m["stepType"]].append(m) for m in M]; R["marimi"] = {}
    for k, L in sorted(C.items()):
        niv = sorted({m["level"] for m in L}); t = sorted({(m["startStep"], m["endStep"]) for m in L}); v = np.array([(np.nanmin(m["v"]), np.nanmax(m["v"])) if np.isfinite(m["v"]).any() else (np.nan, np.nan) for m in L]); R["marimi"][k] = {"niveluri": niv, "termene": t, "min": float(np.nanmin(v[:, 0])) if np.isfinite(v).any() else None, "max": float(np.nanmax(v[:, 1])) if np.isfinite(v).any() else None, "lipsa %": round(100 * float(np.mean([np.isnan(m["v"]).mean() for m in L])), 1)}
        a, b = LIMITE.get(k[1], (-np.inf, np.inf))
        if np.isfinite(v).any() and (np.nanmin(v) < a or np.nanmax(v) > b): R["probleme"].append("%s (%s) în afara limitelor fizice: %.3g … %.3g" % (k[0], k[1], np.nanmin(v), np.nanmax(v)))
        if k[3] == "accum" and len(t) > 1:
            z = [x for x, _ in t]; R["marimi"][k]["fel"] = "cumul de la începutul rulării" if len(set(z)) == 1 else "pe intervale" if all(x[1] == y[0] for x, y in zip(t, t[1:])) else "neregulat"
            if len(set(z)) == 1 and len(niv) == 1:
                S_ = sorted(L, key=lambda m: m["endStep"]); d = min(float(np.nanmin(y["v"] - x["v"])) for x, y in zip(S_, S_[1:]))
                if d < -.05: R["probleme"].append("%s: cumulul scade cu %.2f între termene" % (k[0], -d))
            if R["marimi"][k]["fel"] == "neregulat": R["probleme"].append("%s: intervalele cumulului nu se leagă" % k[0])
    return R


if __name__ == "__main__":
    R = raport(sys.argv[1:]); [S(k, v) for k, v in R.items() if k not in ("marimi", "probleme")]; [S("  ", k, v) for k, v in R.get("marimi", {}).items()]; S("PROBLEME:", R["probleme"] or "niciuna găsită")
    S("citit la", dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "| notează ora primei recepții: din fișier nu se poate afla")
