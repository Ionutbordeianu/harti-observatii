# -*- coding: utf-8 -*-
"""Verificarea metodei de inundații pe viitura din 13–14.09.2024 (județul Galați). Se rulează manual (verificare_boris.yml);
nu scrie nimic pe site. Ploaia: modelele din arhiva Open-Meteo (prognoze istorice și ERA5), orar, în 0,1°."""
import json, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np
import drumuri_inundatii as dfl, inundatii_tara as it

LOC = [("Cudalbi", 45.78, 27.70), ("Suhurlui", 45.72, 27.83), ("Pechea", 45.63, 27.80), ("Slobozia Conachi", 45.58, 27.80),
       ("Cuza Vodă", 45.53, 27.80), ("Costache Negri", 45.55, 27.72), ("Tudor Vladimirescu", 45.57, 27.64),
       ("Corni", 45.93, 27.83), ("Băneasa", 45.95, 27.93), ("Drăgușeni", 46.02, 27.76)]
LA = np.round(np.arange(45.3, 46.45, 0.1), 2); LO = np.round(np.arange(27.2, 28.35, 0.1), 2)
RO = timezone(timedelta(hours=3))


def ia(model):
    base = "https://archive-api.open-meteo.com/v1/archive" if model.startswith("era5") else "https://historical-forecast-api.open-meteo.com/v1/forecast"
    g = [(a, o) for a in LA for o in LO]; out = []
    for k in range(0, len(g), 72):
        p = g[k:k + 72]
        u = "%s?latitude=%s&longitude=%s&start_date=2024-09-12&end_date=2024-09-15&hourly=precipitation&timezone=GMT&models=%s" % (
            base, ",".join("%.2f" % a for a, _ in p), ",".join("%.2f" % o for _, o in p), model)
        d = json.loads(urllib.request.urlopen(u, timeout=90).read()); out += d if isinstance(d, list) else [d]; time.sleep(2)
    t = [datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for x in out[0]["hourly"]["time"]]
    P = np.array([[np.nan if v is None else v for v in x["hourly"]["precipitation"]] for x in out], float)
    return t, P.reshape(LA.size, LO.size, -1)


def main():
    H = it.HidroTara(); T = it.dfl  # noqa
    import radar_galati as rg
    N = it.N; NX = it.NX if hasattr(it, "NX") else None
    vlat = it.TOP - (H.ci // it.HX + 0.5) / it.HS; vlon = it.LEFT + (H.ci % it.HX + 0.5) / it.HS; ar = H.area[H.ci]
    # latitudinea / longitudinea fiecărei celule de 1 km: din văile ei (H.win), completat liniar
    w = H.win[H.ci]; r, c = w // it.NX, w % it.NX
    a, b = np.polyfit(r, vlat, 1); e, f = np.polyfit(c, vlon, 1)
    lat = a * (np.arange(N) // it.NX) + b; lon = e * (np.arange(N) % it.NX) + f
    y = (lat - LA[0]) / 0.1; x = (lon - LO[0]) / 0.1; ok = (y >= 0) & (y <= LA.size - 1) & (x >= 0) & (x <= LO.size - 1)
    y0 = np.clip(np.floor(y).astype(int), 0, LA.size - 2); x0 = np.clip(np.floor(x).astype(int), 0, LO.size - 2); fy = y - y0; fx = x - x0
    camp = lambda Q: np.where(ok, Q[y0, x0] * (1 - fy) * (1 - fx) + Q[y0 + 1, x0] * fy * (1 - fx) + Q[y0, x0 + 1] * (1 - fy) * fx + Q[y0 + 1, x0 + 1] * fy * fx, 0.0)
    for model in sys.argv[1:]:
        try:
            t, P = ia(model)
        except Exception as ex:
            print("##", model, "indisponibil:", str(ex)[:120]); continue
        if not np.isfinite(P).any():
            print("##", model, "fără date"); continue
        P = np.nan_to_num(P)
        k = [i for i, q in enumerate(t) if datetime(2024, 9, 13, 5, tzinfo=timezone.utc) < q <= datetime(2024, 9, 14, 9, tzinfo=timezone.utc)]
        tot = P[:, :, k].sum(-1); print("## %s: total 13.09 08:00 – 14.09 12:00 (ora României), maxim în zonă %.0f mm" % (model, tot.max()))
        ip = (int(round((45.7 - LA[0]) / .1)), int(round((27.8 - LO[0]) / .1)))
        print("   orar lângă Pechea (de la ora României %s):" % (t[k[0]].astimezone(RO).strftime("%d %H")), [round(float(v), 1) for v in P[ip[0], ip[1], k]])
        for scara, nume in ((1.0, "ploaia modelului"), (148.1 / tot.max(), "aceeași formă, scalată la 148,1 mm (Gănești, măsurat)")):
            obs = [(t[i], camp(P[:, :, i] * scara)) for i in range(k[0] - 12, k[-1] + 1)]
            pts = dfl.cumulative(None, obs, [])
            Cb = H.basin_mean(np.stack([p[1] for p in pts], axis=1)); pb = [(pts[j][0], Cb[:, j]) for j in range(len(pts))]
            R = [(t[i],) + tuple(it.hazard_at(H, pts, pb, t[i])[:3]) for i in k]
            print("  --", nume)
            for n, la, lo in LOC:
                m = (np.abs(vlat - la) < 0.03) & (np.abs(vlon - lo) < 0.04)
                if not m.any():
                    print("     %-18s fără vale" % n); continue
                cl = [int(q[1][m].max()) for q in R]; mx = max(cl); rr = max(float(q[2][m].max()) for q in R)
                ore = {v: next((R[j][0].astimezone(RO).strftime("%d.%m %H:%M") for j in range(len(cl)) if cl[j] >= v), None) for v in (1, 3, 5)}
                print("     %-18s bazin max %4.0f km² | clasa %d | raport %.2f | peste 5 ani: %s | 20 ani: %s | 100 ani: %s" % (n, ar[m].max(), mx, rr, ore[1], ore[3], ore[5]))


if __name__ == "__main__":
    main()
