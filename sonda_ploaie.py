"""Doar citește: scorurile verificate ale prognozei 0–6 h, perioada observațiilor de ploaie și arhiva ALARO de la ANM."""
import collections, json, os, re, urllib.request
import evaluare as e
from schimb import apply_products
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
C = "radar_cache"; print("## 1. Radarul, cazuri cumulate"); V = json.load(open(C + "/verif_sm.json")); print("cazuri", V["n"], "din", V["since"], "bias", V.get("bias"), "rn", V["rn"])
for sch in ("s", "r"):
    for L in ("120", "180", "240", "360"):
        for thr in ("0.1", "0.5", "2.0"):
            for v in sorted(V[sch]):
                c = V[sch][v].get(L, {}).get(thr)
                if c and c[2] + c[3] > 0:
                    n, d, h, m, f = c; print("S|%s|%s|%s|%s|FSS %.3f|POD %.3f|FAR %.3f|CSI %.3f|BIAS %.2f|obs %d" % (sch, L, thr, v, 1 - n / d, h / (h + m), f / max(h + f, 1), h / (h + m + f), (h + f) / (h + m), h + m))
print("fișiere:", collections.Counter(re.sub(r"\d+", "#", x) for x in os.listdir(C)).most_common(60))
for x in ("audit_galati.json", "jurnal_galati.json"):
    print(x, os.path.exists(os.path.join(C, x)))
print("## 2. Observațiile"); S = json.load(open(e.STORE)); Z = {}
for w, r in S.items():
    if w.startswith("_"):
        continue
    for t, x in r.items():
        if len(x) <= 9 and x[4] is not None:
            a = Z.setdefault(t[:10], [0, 0, 0]); a[0] += 1; a[1] += x[4] >= .1; a[2] += x[4] >= 1
for z in sorted(Z):
    print("O|", z, *Z[z])
print("## 3. ALARO"); B = "https://opendata.geo.meteoromania.ro/modele-numerice/"
import alaro_harti as al
B = al.BASE; H = al.http(B).decode("utf-8", "replace"); print(B, len(H)); L = re.findall(r'href="([^"]+)"[^\n]*', H); print(len(L), L[:12], L[-6:]); print(H[:1500]); R = sorted(set(re.findall(r"alaro4_grib_(\d{10})_", H))); print(len(R), R[:4], R[-6:], collections.Counter(x[-2:] for x in R))
