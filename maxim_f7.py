"""Doar citește. De unde vine scăderea maximului ALARO (75,2 → 65,3 mm) la trecerea în formatul 7: recalculează ambele metode din fișierele GRIB ale ANM.
   python maxim_f7.py <pagini noi> <pagini vechi>   (din dosarul codului harti-meteo)"""
import base64, gzip, json, os, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.path.insert(0, os.getcwd()); sys.path.insert(0, sys.argv[3]); import alaro_harti as a, radar_galati as rg
N, V = sys.argv[1:3]; run = sys.argv[4]; rau = []
def v(ce, ok, det=""): print("MAX| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
ob = lambda p: json.loads((lambda t: t[t.index("]=") + 2:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
m = js(N + "/data/" + run + "/meta.js"); g = m["grid"]; hh = m["hours"]; c = lambda o: (rg._unpack_med(o["f"]["prectot"]["d"], g["h"], g["w"]) + o["f"]["prectot"]["k0"]) * o["f"]["prectot"]["st"]
f6 = c(ob(V + "/data/%s/h%02d.js" % (run, hh[-1]))); P7 = np.stack([c(ob(N + "/data/%s/h%02d.js" % (run, h))) for h in hh]); f7 = P7.sum(0); st = ob(N + "/data/%s/h01.js" % run)["f"]["prectot"]["st"]
def ora(h):
    F = a.crop(a.derive(a.fetch_hour(run, h))); C = np.clip(F["prectot"]["v"], 0, None).astype(np.float32); U = {k: dict(f) for k, f in F.items()}; U["prectot"] = dict(F["prectot"], v=np.ones_like(C)); R = a.refine_fields(U)
    return C, R["prectot"]["v"].astype(np.float32)                 # cumulul ANM pe grila modelului; factorul de relief al orei (rafinarea unei ploi de 1 mm)
with ThreadPoolExecutor(3) as ex: X = list(ex.map(ora, hh))
C = np.stack([x[0] for x in X]); K = np.stack([x[1] for x in X]); mx = np.maximum.accumulate(C, 0); D = np.diff(np.concatenate([np.zeros_like(mx[:1]), mx]), axis=0); Df = np.stack([a.to_fine(d) for d in D])
A6 = a.to_fine(C[-1]) * K[-1]; H7 = Df * K; A7 = H7.sum(0)
v("formatul 6 publicat = cumulul ANM × factorul ultimei ore", np.abs(A6 - f6).max() <= .06, "diferența maximă %.3f mm pe %d celule" % (np.abs(A6 - f6).max(), f6.size))
v("formatul 7 publicat = suma (ploaia orei × factorul aceleiași ore)", np.abs(H7 - P7).max() <= st / 2 + 1e-3 and np.abs(A7 - f7).max() <= len(hh) * st / 2 + .01, "pe oră cel mult %.4f mm (pasul de scriere %.3f), pe total %.3f mm" % (np.abs(H7 - P7).max(), st, np.abs(A7 - f7).max()))
brut = a.to_fine(C[-1]); print("MAX| ANM fără relief: medie %.3f, maxim %.1f mm; formatul 6: %.3f / %.1f; formatul 7: %.3f / %.1f" % (brut.mean(), brut.max(), f6.mean(), f6.max(), f7.mean(), f7.max()))
def celula(q, nume):
    j, i = np.unravel_index(np.argmax(q), q.shape); d = Df[:, j, i]; k = K[:, j, i]; w = (d * k).sum() / max(d.sum(), 1e-9); print("MAX| celula maximului din %s: %.3f°N %.3f°E" % (nume, a.FLAT0 + j * a.FDLAT, a.FLON0 + i * a.FDLON), "relief %.0f m" % a.relief()[j, i])
    print("MAX|   ploaia ANM %.2f mm; factorul ultimei ore (+%d h) %.3f → %.1f mm (publicat %.1f); factorul mediu, cântărit cu ploaia fiecărei ore, %.3f → %.1f mm (publicat %.1f)" % (d.sum(), hh[-1], k[-1], d.sum() * k[-1], f6[j, i], w, d.sum() * w, f7[j, i]))
    print("MAX|   orele cu cea mai multă ploaie: " + "; ".join("+%d h %.2f mm × %.3f" % (hh[n], d[n], k[n]) for n in sorted(np.argsort(-d)[:10]))); print("MAX|   ploaia din ultimele 6 ore: %.2f mm; factorul: minim %.3f, maxim %.3f" % (d[-6:].sum(), k.min(), k.max())); return j, i
celula(f6, "formatul 6"); celula(f7, "formatul 7")
dif = f7 - f6; print("MAX| diferența f7 − f6 pe hartă: medie %.3f, minim %.1f, maxim %+.1f mm; celule cu scădere peste 1 mm %d, cu creștere peste 1 mm %d din %d" % (dif.mean(), dif.min(), dif.max(), (dif < -1).sum(), (dif > 1).sum(), dif.size))
f6h = np.stack([a.to_fine(c_) * k for c_, k in zip(C, K)]); neg = np.diff(f6h, axis=0); print("MAX| formatul 6: cumulul „scădea” de la o oră la alta (imposibil fizic) în %d celule-oră peste 0,1 mm, cel mult %.1f mm; în formatul 7: %d valori orare negative" % ((neg < -.1).sum(), -neg.min(), (P7 < 0).sum()))
print("MAX| REZULTAT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
