# -*- coding: utf-8 -*-
"""Semnalele timpurii pe viitura din 14.09.2024 și pe vara 2024 (alarme false), județul Galați. Rulare manuală, fără efect
pe site. Ploaia modelelor e mult sub cea căzută: se scalează la 148,1 mm (Gănești) pentru noaptea viiturii."""
import json, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np
from types import SimpleNamespace
import drumuri_inundatii as dfl, inundatii_tara as it, inundatii_semnal as sg, verificare_boris as vb
UTC = timezone.utc


def ia(model, a, b):
    base = "https://historical-forecast-api.open-meteo.com/v1/forecast"; g = [(x, y) for x in vb.LA for y in vb.LO]; out = []
    for k in range(0, len(g), 36):
        p = g[k:k + 36]
        u = "%s?latitude=%s&longitude=%s&start_date=%s&end_date=%s&hourly=precipitation&timezone=GMT&models=%s" % (
            base, ",".join("%.2f" % q for q, _ in p), ",".join("%.2f" % q for _, q in p), a, b, model)
        for inc in range(4):
            try:
                d = json.loads(urllib.request.urlopen(u, timeout=90).read()); break
            except Exception as e:
                print("reîncerc", e); time.sleep(65)
        out += d; time.sleep(8)
    t = [datetime.fromisoformat(x).replace(tzinfo=UTC) for x in out[0]["hourly"]["time"]]
    P = np.array([[np.nan if v is None else v for v in x["hourly"]["precipitation"]] for x in out], float)
    return t, np.nan_to_num(P).reshape(vb.LA.size, vb.LO.size, -1)


def main():
    H = it.HidroTara(); D = it.DURS
    vlat = it.TOP - (H.ci // it.HX + 0.5) / it.HS; vlon = it.LEFT + (H.ci % it.HX + 0.5) / it.HS
    w = H.win[H.ci]; a, b = np.polyfit(w // it.NX, vlat, 1); e, f = np.polyfit(w % it.NX, vlon, 1)
    lat = a * (np.arange(it.N) // it.NX) + b; lon = e * (np.arange(it.N) % it.NX) + f
    y = (lat - vb.LA[0]) / .1; x = (lon - vb.LO[0]) / .1; ok = (y >= 0) & (y <= vb.LA.size - 1) & (x >= 0) & (x <= vb.LO.size - 1)
    y0 = np.clip(np.floor(y).astype(int), 0, vb.LA.size - 2); x0 = np.clip(np.floor(x).astype(int), 0, vb.LO.size - 2); fy, fx = y - y0, x - x0
    camp = lambda Q: np.where(ok, Q[y0, x0] * (1 - fy) * (1 - fx) + Q[y0 + 1, x0] * fy * (1 - fx) + Q[y0, x0 + 1] * (1 - fy) * fx + Q[y0 + 1, x0 + 1] * fy * fx, 0.0)
    zona = (vlat > 45.4) & (vlat < 46.2) & (vlon > 27.3) & (vlon < 28.2)
    print("văi în zonă:", int(zona.sum()), flush=True)
    # media pe bazin e liniară în ploaia celor 144 de puncte: o matrice, calculată o singură dată
    n = vb.LA.size * vb.LO.size
    M = np.concatenate([H.basin_mean(np.stack([camp(np.eye(1, n, k).reshape(vb.LA.size, vb.LO.size)) for k in range(q, min(q + 8, n))], 1))[zona]
                        for q in range(0, n, 8)], 1)
    Z = SimpleNamespace(rec=H.rec, area=H.area, tc=H.tc, ci=H.ci[zona], dur=H.dur[zona], thr=H.thr[zona])
    print("matrice", M.shape, "suma pe rând", M.sum(1).min().round(2), M.sum(1).max().round(2), flush=True)
    for model in ("icon_eu", "gfs_seamless", "meteofrance_seamless"):
        t, P = ia(model, "2024-06-01", "2024-09-30")
        ev = [i for i, q in enumerate(t) if datetime(2024, 9, 13, 5, tzinfo=UTC) < q <= datetime(2024, 9, 14, 9, tzinfo=UTC)]
        sc = 148.1 / P[:, :, ev].sum(-1).max(); print("\n## %s, scala %.2f, ploaie iun–sep (model, medie) %.0f mm" % (model, sc, P.sum(-1).mean()))
        B = np.maximum(M @ (P.reshape(n, -1) * sc), 0.0); C = np.cumsum(B, 1)
        cl = np.zeros(B.shape, np.int8); s1 = cl.copy(); s2 = cl.copy()
        for i in range(13, len(t)):
            if B[:, i - 12:i + 1].max() < 0.5:
                continue
            pb = [(t[j], C[:, j]) for j in range(i - 13, i + 1)]
            for kd, d in enumerate(D):
                q = Z.dur == d
                if q.any(): cl[q, i] = dfl.classify_thr(dfl.accum(pb, t[i], d)[q], Z.thr[q, kd, :])
            s1[:, i] = sg.scenariu(Z, pb, t[i], D)[0]; s2[:, i] = sg.din_amonte(Z, cl[:, i])
        for loc, la, lo in vb.LOC:
            m = (np.abs(vlat[zona] - la) < .03) & (np.abs(vlon[zona] - lo) < .04)
            pr = lambda A, v: next((t[i].astimezone(vb.RO).strftime("%H:%M") for i in ev if A[m, i].max() >= v), "—") if m.any() else "?"
            print("  %-18s | 5 ani: clasa %s, continuă %s, amonte %s | 20 ani: clasa %s, continuă %s, amonte %s" % (loc, pr(cl, 1), pr(s1, 1), pr(s2, 1), pr(cl, 3), pr(s1, 3), pr(s2, 3)))
        # alarme false: episoade pe vale în care scenariul dă ≥ prag, iar clasa reală nu ajunge la ≥ 1 în următoarele 6 h
        fara = [i for i in range(13, len(t) - 7) if i not in ev]
        for v in (1, 3):
            A = s1 >= v; st = A & ~np.c_[np.zeros((A.shape[0], 1), bool), A[:, :-1]]
            tot = fals = 0; zile = set(); zf = set()
            for i in fara:
                q = st[:, i]
                if q.any():
                    z = cl[q, i:i + 7].max(1) >= 1; tot += int(q.sum()); fals += int((~z).sum()); zile.add(t[i].date())
                    if not z.any(): zf.add(t[i].date())
            print("  vara (fără viitură), „continuă” ≥ clasa %d: %d porniri pe vale, %d fără depășire în 6 h; %d zile, din care %d complet false" % (v, tot, fals, len(zile), len(zf)))
        g = (cl >= 1)[:, fara].any(1).sum(); print("  zile cu clasa reală ≥ 1 în restul verii:", len({t[i].date() for i in fara if (cl[:, i] >= 1).any()}))


if __name__ == "__main__":
    main()
