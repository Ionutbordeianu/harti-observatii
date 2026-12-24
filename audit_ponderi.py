"""Ploaia cumulată ALARO, rularea 23.12: de unde vin diferențele negative. Doar citește pagina publică."""
import collections
import numpy as np
import evaluare as e
print("Acum")
base = e.SITE + "harti-meteo/data/2026122300"; m = e.js_obj(e.http(base + "/meta.js").decode()); g = m["grid"]; print({k: v for k, v in m.items() if k not in ("hours", "pint", "grid")} if len(str(m)) < 6000 else list(m)); print(g)
IDS, LON, LAT, N = e.stations(); i = np.round((LON - g["lon0"]) / g["dlon"]).astype(int); j = np.round((LAT - g["lat0"]) / g["dlat"]).astype(int); Q, ST = {0: np.zeros((g["h"], g["w"]))}, {}
for h, (a, b) in zip(m["hours"], m["pint"]):
    if h <= 72:
        f = e.js_obj(e.http(base + "/h%02d.js" % h, timeout=90).decode())["f"]["prectot"]; Q[h] = e.field(f, g["h"], g["w"]); ST[h] = f["st"]
print("pasul de împachetare (mm):", collections.Counter(ST.values())); print("minimul câmpului:", min(q.min() for q in Q.values()))
D = np.stack([Q[h] - Q[h - 1] for h in range(1, 73)]); P = D[:, j, i]; C = np.stack([Q[h - 1] for h in range(1, 73)]); CP = C[:, j, i]
print("cu grilă:", D.shape, "negative", int((D < -1e-9).sum()), "%.3f%%" % (100 * (D < -1e-9).mean())); mar = [0, .0501, .1001, .2001, .5001, 1.001, 2, 5, 100]
for nm, x in (("grila", D), ("stațiile", P)):
    y = -x[x < -1e-9]; print("-", nm, "negative", len(y), {"%g–%g" % (a, b): int(((y > a) & (y <= b)).sum()) for a, b in zip(mar, mar[1:])}, "maxim %.2f" % y.max(), "sumă %.1f" % y.sum(), "| sumă pozitive %.1f" % x[x > 0].sum())
print("valorile exacte la stații:", sorted(collections.Counter(np.round(P[P < -1e-9], 3).tolist()).items()))
print("pe ore, la stații (ora: câte, cel mai mic):", {h + 1: (int((P[h] < -1e-9).sum()), round(float(P[h].min()), 2)) for h in range(72) if (P[h] < -1e-9).any()})
print("pe ore, în grilă (%):", {h + 1: round(100 * float((D[h] < -1e-9).mean()), 1) for h in range(72)})
n = P < -.05; print("sub −0,05:", int(n.sum()), "stații", int(n.any(0).sum()), "| cumul înainte: median %.2f" % np.median(CP[n])); r = -P[n] / np.maximum(CP[n], .01); print("raport față de cumul: median %.3f max %.3f" % (np.median(r), r.max()))
k = np.argsort(P, None)[:12]
for q in k:
    h, s = np.unravel_index(q, P.shape); print("  ", N[s], "ora", h + 1, "serie", [round(float(Q[x][j[s], i[s]]), 2) for x in range(max(0, h - 3), min(73, h + 6))], "| vecini d:", np.round(D[h][j[s] - 1:j[s] + 2, i[s] - 1:i[s] + 2], 2).tolist())
h, a, b = np.unravel_index(D.argmin(), D.shape); print("cel mai mic din grilă", D.min(), "ora", h + 1, "serie", [round(float(Q[x][a, b]), 2) for x in range(max(0, h - 3), min(73, h + 5))])
# precipitația nu se poate micșora: câte puncte își recapătă valoarea? câte rămân sub maximul de dinainte la 72 h
M = np.maximum.accumulate(np.stack([Q[x] for x in range(73)])); print("la 72 h, punctele sub maximul anterior: %.2f%%, cu cel mult %.2f mm" % (100 * (Q[72] < M[-1] - 1e-9).mean(), (M[-1] - Q[72]).max()))
print("alte câmpuri în fișier:", sorted(e.js_obj(e.http(base + "/h24.js", timeout=90).decode())["f"]))
