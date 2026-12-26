"""Doar citește: după integrarea PR 33 cu WIS2 oprit, nicio urmă WIS2 în starea producției și în paginile publicate. python fara_wis2.py <dosarul paginilor gh-pages>"""
import glob, json, os, re, sys
from schimb import apply_products
if os.path.exists("_produse/complet"): apply_products(os.getcwd())
P = sys.argv[1]; rau = []
def v(ce, ok, det=""): print("- %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
import wis2; print("## WIS2 oprit"); v("modul este oprit", wis2.MOD == "oprit", wis2.MOD)
D = ("radar_cache", "qpe", "radar", "data", "rezultate_precipitatii", "drumuri_date", "drumuri", "inundatii"); n = 0; u = []
for q in D:
    for a, _, F in os.walk(q):
        n += len(F); u += [os.path.join(a, f) for f in F if "wis2" in os.path.join(a, f).lower()]
v("niciun fișier WIS2 în stare", n > 1000 and not u, "%d fișiere%s" % (n, "; %s" % u[:5] if u else ""))
t = open("arhiva_orara.json", encoding="utf-8").read(); v("nicio valoare WIS2 în arhiva orară oficială", "wis2:" not in t, "%d stații" % len(json.loads(t)))
for nume, d in (("starea", "."), ("paginile publicate", P)):
    f, m, o = js(d + "/radar/frames.js"), js(d + "/radar/mg_index.js"), js(d + "/data/meta.js")
    v("%s: cadrele radar, pagina 0–8 h și observațiile sunt nemarcate" % nume, not any(x.get("wis2") for x in f["frames"]) and not m.get("wis2") and not o.get("wis2"), "%d cadre, ultimul %s; 0–8 h emisă %s; observații %s" % (len(f["frames"]), f["frames"][-1]["t"], m["issue"], o["updated"]))
    print("  drumuri: analiza %s, sursa %s; evaluare %s" % (*(js(d + "/drumuri/index.js").get(k) for k in ("an", "an_src")), js((d + "/evaluare" if d == P else "drumuri_date/evaluare_pagina") + "/index.js")["updated"])); v("%s: drumurile nu folosesc WIS2" % nume, js(d + "/drumuri/index.js").get("an_src") != "wis2")
import collections, numpy as np; print("  semnăturile analizelor orare:", dict(collections.Counter(str(np.load(x)["sig"])[:2] for x in glob.glob("rezultate_precipitatii/ora_*.npz"))))
print("REZULTAT WIS2 OPRIT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
