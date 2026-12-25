"""Doar citește: integritatea oficială după PR 32. python dupa_integrare.py <copia de bază> <dosarul codului din main dinainte (81cbe93)>"""
import glob, importlib.util, json, os, sys
import numpy as np
import evaluare as e
from schimb import apply_products
if os.path.exists("_produse/complet"): apply_products(e.HERE)
B, V = sys.argv[1:3]; rau = []
def v(ce, ok, det=""):
    print("- %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
B0, P0 = os.path.join(B, "drumuri_date/evaluare"), os.path.join(B, "drumuri_date/evaluare_pagina"); PR = e.ED + "_proba"
sp = importlib.util.spec_from_file_location("vechi", os.path.join(V, "evaluare.py")); vechi = importlib.util.module_from_spec(sp); sp.loader.exec_module(vechi)
z0, z1, zp = (json.load(open(p, encoding="utf-8")) for p in (B0 + "/zile.json", e.ED + "/zile.json", e.OUTE + "/zile.json")); N = lambda z: sum(a[0] for d in z.values() for a in d.values())
print("## După integrarea PR 32\n- evaluarea de bază %s; cea de acum %s" % (js(P0 + "/index.js")["updated"], js(e.OUTE + "/index.js")["updated"]))
v("arhiva zilnică oficială e validă și e cea publicată", e.arhiva_buna(z1) and z1 == zp, "%d zile, %d comparații; în bază %d" % (len(z1), N(z1), N(z0)))
v("nicio comparație oficială nu a dispărut", all(z1.get(d, {}).get(k, [0])[0] >= a[0] for d in z0 for k, a in z0[d].items()))
v("seria experimentală lipsește din fișierele oficiale", not any("ALARO orar" in open(p, encoding="utf-8").read() for p in glob.glob(e.ED + "/*.json") + glob.glob(e.OUTE + "/*.js*")) and not glob.glob(e.ED + "/*ALARO orar*") and not os.path.exists(e.ED + "/capturat_alaro_orar.json"))
p0, p1 = js(P0 + "/ponderi.js"), js(e.OUTE + "/ponderi.js"); w = vechi.weights(z1)
v("ponderile publicate = codul de dinainte pe aceeași arhivă", all(w[k] == p1[k] for k in ("var", "grupe")))
m = max([abs(p1["var"][x][k] - p0["var"].get(x, {}).get(k, 0)) for x in p1["var"] for k in p1["var"][x]] or [0]); print("  schimbarea cea mai mare față de bază: %.4f" % m)
c0, c1 = (json.load(open(d + "/capturat_modele.json", encoding="utf-8")) for d in (B0, e.ED)); noi = sorted(set(c1) - set(c0)); print("- captura modelelor: %d rulări în evidență, noi: %s" % (len(c1), ", ".join("%s (%s)" % (k, "gata" if c1[k].get("gata") else "în curs") for k in noi) or "niciuna"))
F0, F1 = ({os.path.basename(x) for x in glob.glob(d + "/p_*.npz")} for d in (B0, e.ED)); print("- prognoze oficiale noi: %s" % (", ".join(sorted(F1 - F0)) or "niciuna"))
dif = []
for f in sorted(x for x in F0 & F1 if "_ALARO_" in x):
    with np.load(os.path.join(B0, f)) as a, np.load(os.path.join(e.ED, f)) as b:
        dif += [f for k in ("vt", "lead", "T", "W", "G", "P", "pdur") if a[k].shape != b[k].shape or not np.array_equal(a[k], b[k], equal_nan=True)]
v("prognozele oficiale ALARO reținute deja sunt neatinse", not dif, dif or "%d fișiere" % len([x for x in F0 & F1 if "_ALARO_" in x]))
if os.path.isdir(PR):
    z = e.load_json(PR + "/zile.json", {}); S = {}
    for d in z.values():
        for k, a in d.items(): s = S.setdefault(k.split("|")[1], [0, 0.0]); s[0] += a[0]; s[1] += a[2]
    v("proba are numai seriile ei", all(k.startswith("ALARO orar") for k in S) and all("ALARO orar" in x for x in glob.glob(PR + "/p_*.npz"))); print("  proba: %d fișiere, %s; în evidență %s" % (len(glob.glob(PR + "/p_*.npz")), {k: (a[0], round(a[1] / max(a[0], 1), 3)) for k, a in S.items()} or "nicio comparație încă", {r: {s: len(h) for s, h in x.items()} for r, x in e.load_json(PR + "/capturat_alaro_orar.json", {}).items()}))
else:
    print("- proba nu a pornit încă")
print("REZULTAT PR32:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(1 if rau else 0)
