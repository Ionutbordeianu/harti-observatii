"""Doar citește: cât de des se întâlnește problema celor 12 pluviometre (analiza orară de bază rămasă după scăderea pluviometrelor)."""
import collections, glob, json, os, re, sys
import numpy as np
os.environ["WIS2_MOD"] = "produse"
import wis2, obs_harti as o
from schimb import apply_products
if os.path.exists("_produse/complet"): apply_products(os.getcwd())
A = json.load(open("arhiva_orara.json")); V = wis2.vedere(A); n = lambda S, k: sum(1 for x in S.values() for r in [x.get(k)] if r and len(r) > 4 and r[4] is not None)
F = {p: {re.search(r"(\d{10})\.npz", f)[1] for f in glob.glob("rezultate_precipitatii/%sora_*.npz" % p)} for p in ("", "wis2_")}; iso = lambda k: "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:])
b = [(iso(k), n(A, iso(k)), n(V, iso(k))) for k in sorted(F[""])]; w = [(iso(k), n(V, iso(k))) for k in sorted(F["wis2_"])]
print("M12| fișiere de bază: %d (%s … %s); cu sub 12 pluviometre acum: %s" % (len(b), b[0][0] if b else "", b[-1][0] if b else "", [x for x in b if x[1] < 12]))
print("M12| pluviometre la orele cu fișier de bază: minim %s; distribuția %s" % (min((x[1] for x in b), default=None), dict(collections.Counter(x[1] // 20 * 20 for x in b))))
print("M12| fișiere WIS2: %d (%s … %s); cu sub 12: %s" % (len(w), w[0][0] if w else "", w[-1][0] if w else "", [x for x in w if x[1] < 12]))
print("M12| ore în care produsele folosesc fișierul de bază (fără unul WIS2): %d" % len(F[""] - F["wis2_"]))
C = {"25.12 17:06": "_a/arhiva_orara.json", "26.12 09:37": "_b/arhiva_orara.json"}; K = {q: json.load(open(p)) for q, p in C.items() if os.path.exists(p)}; K["acum"] = A; Q = list(K); sc = collections.Counter(); caz = []
for a, z in zip(Q, Q[1:]):
    T = {t for x in K[a].values() for t in x} & {t for x in K[z].values() for t in x}
    for t in T:
        x, y = n(K[a], t), n(K[z], t); sc["ore comparate"] += 1; sc["scad"] += y < x
        if y < x: caz.append((a, z, t, x, y))
        sc["sub prag"] += x >= 12 > y
print("M12| între copii succesive ale arhivei de bază:", dict(sc), sorted(caz, key=lambda c: c[4] - c[3])[:6])
