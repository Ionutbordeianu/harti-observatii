"""Numai masuratoare: cat scade marimea fisierelor ANM prin compresie fara pierderi (zlib, lzma). Ajuta la hotararea bugetului; colectorul pastreaza fisierele native."""
import lzma, time, zlib, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import colector_anm as c, json
S = json.load(open(os.path.join(c.AICI, "surse.json"), encoding="utf-8")); R = c.Retea(); O, _ = c.descopera(R, S); T = [0, 0, 0]; zi = 0
for m, L in O.items():
    X = [(x, c.din_nume(S["modele"][m], x)) for x, _ in L if x]; X = [(x, g) for x, g in X if g and g["ore"] <= S["modele"][m]["pana_la"]]; X = [y for y in X if not y[1]["rulare"] or y[1]["rulare"] == max(z[1]["rulare"] for z in X)]; A = [y for y in X if y[1]["ore"] in (3, 12)][:3]; a = [0, 0, 0]; t = 0
    for x, _ in A: b = R.deschide(S["radacina"] + m + "/" + x).read(); a[0] += len(b); a[1] += len(zlib.compress(b, 6)); z = time.time(); a[2] += len(lzma.compress(b, preset=6)); t += time.time() - z
    if a[0]: zi += a[0] / len(A) * len(X); print("MC| %-11s fisiere pe zi %3d, %.0f MB pe zi | zlib %.0f %%, lzma %.0f %% din original, %.1f s pe fisier" % (m, len(X), a[0] / len(A) * len(X) / 1e6, 100 * a[1] / a[0], 100 * a[2] / a[0], t / len(A))); T = [p + q for p, q in zip(T, a)]
print("MC| total estimat %.2f GB pe zi cu selectia actuala; bugetul de 90 GB ajunge %.0f zile" % (zi / 1e9, 90e9 / zi))
