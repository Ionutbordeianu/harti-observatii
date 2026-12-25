"""Proba de restaurare a copiei complete: tot ce trebuie pentru revenire se citește din arhivele descărcate, nu din starea vie.
   python verifica_copia.py <dosarul stării restaurate> <dosarul paginilor observatii> <dosarul paginilor meteo>"""
import glob, json, os, sys
import numpy as np
import evaluare as e
S, PO, PM = sys.argv[1:4]; rau = []
def v(ce, ok, det=""):
    print("- %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % det if det != "" else "")); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
D = lambda *a: os.path.join(S, *a); z = json.load(open(D("drumuri_date", "evaluare", "zile.json"), encoding="utf-8")); pag = D("drumuri_date", "evaluare_pagina")
v("arhiva zilnică oficială e validă", e.arhiva_buna(z), "%d zile, %d comparații, %s … %s" % (len(z), sum(a[0] for d in z.values() for a in d.values()), min(z), max(z)))
v("arhiva orară a stațiilor", True, "%d stații" % len(json.load(open(D("arhiva_orara.json"), encoding="utf-8"))))
w, p = e.weights(z), js(os.path.join(pag, "ponderi.js")); v("ponderile refăcute din copie sunt cele publicate", all(w[k] == p[k] for k in ("var", "grupe")), json.dumps(p["var"], ensure_ascii=False)); print("  evaluarea din copie: %s" % js(os.path.join(pag, "index.js"))["updated"])
n = 0
for x in glob.glob(D("drumuri_date", "evaluare", "*.npz")):
    with np.load(x) as q: n += len([q[k].shape for k in q.files]) > 0
v("prognozele reținute se citesc toate", n == len(glob.glob(D("drumuri_date", "evaluare", "*.npz"))), "%d fișiere" % n)
v("paginile harti-observatii", os.path.exists(os.path.join(PO, "evaluare", "zile.json")) and os.path.exists(os.path.join(PO, "meteograma.html")), "%d fișiere" % sum(len(f) for _, _, f in os.walk(PO)))
r = js(os.path.join(PM, "data", "runs.js")); ok = True
for x in r:
    m = js(os.path.join(PM, "data", x["run"], "meta.js")); d = os.path.join(PM, "data", x["run"]); ok &= all(os.path.exists(os.path.join(d, "h%02d%s.js" % (h, s))) for h in m["hours"] for s in ("", "_p")) and len(glob.glob(os.path.join(d, "mg", "*.js"))) > 0; print("  ALARO %s: formatul %s, %d ore, %s" % (x["run"], m.get("format"), len(m["hours"]), m.get("updated")))
v("paginile harti-meteo: meta, ore, niveluri și meteograme complete", ok, "%d rulări" % len(r))
sys.exit(1 if rau else 0)
