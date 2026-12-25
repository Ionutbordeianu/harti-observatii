"""Doar citește: prima publicare ALARO în formatul 7. python verifica_f7.py <pagini noi> <pagini vechi (copia de siguranță)>"""
import base64, collections, glob, gzip, hashlib, json, os, sys
import numpy as np
sys.path.insert(0, os.getcwd()); import radar_galati as rg
N, V = sys.argv[1:3]; rau = []
def v(ce, ok, det=""): print("F7| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
ob = lambda p: json.loads((lambda t: t[t.index("]=") + 2:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
R = js(N + "/data/runs.js"); print("F7| rulări:", R); r = R[0]["run"]; d, dv = N + "/data/" + r, V + "/data/" + r; m = js(d + "/meta.js"); rev = m.get("rev"); hh = m["hours"]
v("meta: formatul 7, cu rev", m["format"] == 7 and bool(rev), "%s, rularea %s, %d ore, publicată %s" % (rev, r, len(hh), m["updated"]))
v("runs.js este al aceleiași publicări", R[0]["updated"] == m["updated"] and (R[0]["h0"], R[0]["h1"]) == (hh[0], hh[-1]))
O = {h: ob(d + "/h%02d.js" % h) for h in hh}; P = {h: ob(d + "/h%02d_p.js" % h) for h in hh}; G = [ob(p) for p in sorted(glob.glob(d + "/mg/*.js"))]
v("același rev în toate fișierele", all(x["rev"] == rev for L in (O.values(), P.values(), G) for x in L), "%d ore, %d niveluri, %d zone de meteogramă" % (len(O), len(P), len(G)))
v("intervale (h−1, h], identice în meta, ore și meteograme", all([O[h]["f"]["prectot"]["p1"], O[h]["f"]["prectot"]["p2"]] == q for h, q in zip(hh, m["pint"])) and all(x["pint"] == m["pint"] for x in G) and all(q == [a, b] for q, a, b in zip(m["pint"], [m["pint_raw"][0][0]] + hh[:-1], hh)), "primele %s, ANM %s" % (m["pint"][:2], m["pint_raw"][:2]))
g = m["grid"]; c = lambda o, n: (rg._unpack_med(o["f"][n]["d"], g["h"], g["w"]) + o["f"][n]["k0"]) * o["f"][n]["st"]
pr = {h: c(O[h], "prectot") for h in hh}; sn = {h: c(O[h], "lssnow") for h in hh}; cv = {h: c(O[h], "crain") for h in hh}
v("fără ploaie negativă; ninsoarea și aversele ≤ total", min(float(a.min()) for a in pr.values()) >= 0 and max(float((sn[h] - pr[h]).max()) for h in hh) <= .021 and max(float((cv[h] - pr[h]).max()) for h in hh) <= .021, "maxim într-o oră %.2f mm" % max(float(a.max()) for a in pr.values()))
if os.path.exists(dv + "/meta.js"):
    mv = js(dv + "/meta.js"); print("F7| înainte: formatul", mv["format"], len(mv["hours"]), "ore")
    if mv["hours"] == hh:
        w = c(ob(dv + "/h%02d.js" % hh[-1]), "prectot"); t = sum(pr.values()); print("F7| totalul rulării, medie pe hartă: formatul 6 %.3f mm, suma orelor în formatul 7 %.3f mm; maxim %.1f / %.1f" % (w.mean(), t.mean(), w.max(), t.max())); v("totalul rulării se păstrează (medie pe hartă, ±2%)", abs(t.mean() - w.mean()) <= .02 * w.mean() + .01)
        for k in (6, 24, 48):
            a, b = c(ob(dv + "/h%02d.js" % k), "prectot"), sum(pr[h] for h in hh if h <= k); print("F7|   până la +%d h: %.3f / %.3f mm" % (k, a.mean(), b.mean()))
        dif = {n for h in hh[::13] for n in O[h]["f"] if n not in ("prectot", "crain", "lssnow", "snc", "fzra") and O[h]["f"][n]["d"] != ob(dv + "/h%02d.js" % h)["f"][n]["d"]}; v("temperatura, vântul, norii și celelalte câmpuri neschimbate", not dif, dif or "6 ore comparate")
v("istoricul în formatul vechi, neatins", all(hashlib.sha256(open(p, "rb").read()).digest() == hashlib.sha256(open(p.replace(N, V, 1), "rb").read()).digest() for x in R[1:] for p in glob.glob(N + "/data/" + x["run"] + "/**/*.js", recursive=True)), [x["run"] for x in R[1:]])
print("F7| REZULTAT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
