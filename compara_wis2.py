"""Doar citește: observațiile ANM din WIS2 (OMM) față de cele EUMETNET din arhivă, la aceleași stații și ore; apoi ce ar completa."""
import collections, json, re, sys
import numpy as np
D = json.load(open("wis2/_decodat.json")); A = json.load(open("arhiva_orara.json", encoding="utf-8")); VR = ("T", "vânt", "rafală 1 h", "direcție", "ploaie 1 h", "punct de rouă"); IX = (2, 0, 1, 3, 4, 5)
def rand(L):
    r, tp, z, pr = {}, None, None, {}
    for k, v in L:
        n = re.sub(r"^#\d+#", "", k)
        if n == "timePeriod": tp = v
        elif n == "airTemperature" and "T" not in r: r["T"] = v - 273.15
        elif n == "dewpointTemperature" and "punct de rouă" not in r: r["punct de rouă"] = v - 273.15
        elif n == "windSpeed" and tp == -10: r["vânt"] = v
        elif n == "windDirection" and tp == -10: r["direcție"] = v
        elif n == "maximumWindGustSpeed" and tp == -60: r["rafală 1 h"] = v
        elif n == "totalPrecipitationOrTotalWaterEquivalent" and tp is not None: pr[-tp] = max(v, 0.0) if v >= -.1001 else v
        elif n == "totalSnowDepth": r["zăpadă cm"] = 100 * v
    r["pr"] = pr
    if 1 in pr: r["ploaie 1 h"] = pr[1]
    return r
W = {tuple(k.split(" ")): rand(L) for k, L in D.items()}; json.dump({" ".join(k): v for k, v in W.items()}, open("wis2/_randuri.json", "w"))
H = lambda t: "%s-%s-%sT%s" % (t[:4], t[4:6], t[6:8], t[9:11])
print("stații în arhivă %d, în WIS2 %d, comune %d" % (len([x for x in A if x[0] != "_"]), len({s for s, _ in W}), len({s for s, _ in W} & set(A))))
E, buc = collections.defaultdict(list), collections.Counter()
for (s, t), r in W.items():
    x = A.get(s, {}).get(H(t))
    if not x: buc["fără rând în arhivă"] += 1; continue
    f = "buletin" if len(x) > 9 else "EUMETNET"
    for v, i in zip(VR, IX):
        a, b = x[i], r.get(v)
        E[f, v].append((s, H(t), a if isinstance(a, (int, float)) else None, b))
for (f, v), L in sorted(E.items()):
    P = [(s, t, a, b) for s, t, a, b in L if a is not None and b is not None]; d = np.array([b - a for *_, a, b in P]) if P else np.array([0.])
    if v == "vânt" or v.startswith("raf"):
        q = [b / a for *_, a, b in P if a > 2]; un = " raport median %.3f" % np.median(q) if q else ""
    else: un = ""
    if v == "direcție": d = (d + 180) % 360 - 180
    print("%-9s %-14s perechi %5d | egale (±0,051) %5.1f%% | dif. max %.2f, medie %.3f%s | numai în WIS2 %d, numai în arhivă %d" % (f, v, len(P), 100 * np.mean(np.abs(d) <= .051), np.abs(d).max(), np.abs(d).mean(), un, sum(a is None and b is not None for *_, a, b in L), sum(a is not None and b is None for *_, a, b in L)), [x for x in P if abs((x[3] - x[2] + 180) % 360 - 180 if v == "direcție" else x[3] - x[2]) > .051][:3])
print("\nploaia pe ore (UTC): stații cu ploaie 1 h / 3 h / 6 h în WIS2; în arhivă"); O = collections.defaultdict(lambda: [0] * 5)
for (s, t), r in W.items():
    o = O[H(t)]; o[0] += 1 in r["pr"]; o[1] += 3 in r["pr"]; o[2] += 6 in r["pr"]; o[4] += r["pr"].get(1, 0) > 0; x = A.get(s, {}).get(H(t)); o[3] += bool(x) and x[4] is not None
print("; ".join("%s %d/%d/%d; %d; cu ploaie %d" % (h[5:], *o) for h, o in sorted(O.items())))
C = collections.Counter()
for (s, t), r in W.items():
    p = r["pr"]; h = int(t[9:11])
    if h % 3 == 0 and 3 in p:
        z = [W.get((s, t[:9] + "%02d00" % (h - i)), {}).get("pr", {}).get(1) for i in (0, 1, 2)] if h >= 3 else [None]
        if None not in z: C["3 h = suma celor 3 ore" if abs(sum(z) - p[3]) <= .1501 else "3 h ≠ suma"] += 1; C["cu ploaie, " + ("egal" if abs(sum(z) - p[3]) <= .1501 else "diferit")] += p[3] > 0
        else: C["o oră lipsește"] += 1
print("coerența internă:", dict(C)); print("valori negative de ploaie:", sum(v < 0 for r in W.values() for v in r["pr"].values())); print("ploaie totală 24.12 03 UTC … 25.12:", {h: round(sum(r["pr"].get(1, 0) for (s, t), r in W.items() if H(t) == h), 1) for h in sorted({H(t) for _, t in W})})
