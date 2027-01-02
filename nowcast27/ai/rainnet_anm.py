"""RainNet v1.0 (Ayzel, Scheffer și Heistermann, 2020; ponderile publicate, DWD RY), fără reantrenare, pe o zi de compozite radar ANM. python rainnet_anm.py FISIER_r_B.npz IESIRE
   Preprelucrarea din depozitul autorului: mm în 5 minute, ln(x + 0,01), margine oglindită; 4 cadre; un pas de 5 minute, repetat de 12 ori (+60 min). Determinist"""
import datetime as dt, hashlib, json, os, resource, sys, time, urllib.request as U
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from codare import Nevalid, cod
S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M")
def main(f, ies):
    from rainnet import rainnet
    J = json.load(U.urlopen("https://zenodo.org/api/records/3630429", timeout=60)); F = {x["key"]: x for x in J["files"]}; x = F["rainnet_weights.h5"]; U.urlretrieve(x["links"]["self"], "w.h5"); b = open("w.h5", "rb").read(); assert "md5:" + hashlib.md5(b).hexdigest() == x["checksum"]; h = hashlib.sha256(b).hexdigest(); S("ponderi", len(b), x["checksum"], "sha256", h, "licența", J["metadata"].get("license"))
    zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R = q["rate"]; Hh, Ww = R.shape[1:]; H, W = (-(-(n + 16) // 32) * 32 for n in (Hh, Ww)); a, b = (H - Hh) // 2, (W - Ww) // 2; m = rainnet(input_shape=(H, W, 4)); m.load_weights("w.h5"); g = m.predict_on_batch; O, T, lipsa, nev = {}, [], [], []
    for k in range(12, 300, 6):
        e = z0 + k * dt.timedelta(minutes=5); C = [K(e - j * dt.timedelta(minutes=5)) for j in range(3, -1, -1)]
        if os.environ.get("DOAR", K(e)) != K(e): continue
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        x = R[[KM[c] for c in C]]; x = np.where(x == 65535, 0, x / 1200.); X = np.moveaxis(np.pad(np.log(x + .01), ((0, 0), (a, H - Hh - a), (b, W - Ww - b)), mode="reflect"), 0, -1)[None].astype(np.float32); t = time.time(); Y = []
        for _ in range(12): y = g(X); Y.append(np.maximum(np.exp(y[0, a:a + Hh, b:b + Ww, 0]) - .01, 0) * 12); X = np.concatenate([X[..., 1:], y], -1)
        T.append(time.time() - t)
        try: O[K(e) + "_unic"] = cod(np.stack(Y))
        except Nevalid as x_: nev.append(K(e)); S(zi, K(e), "NEVALIDĂ:", x_); continue
        if k % 48 == 12: S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "| ≥ 0,5 mm/h: acum %.2f %%, +5 %.2f %%, +60 %.2f %%" % (100 * (x[-1] * 12 >= .5).mean(), 100 * (Y[0] >= .5).mean(), 100 * (Y[11] >= .5).mean()), "| maxim acum %.0f, +60 %.0f mm/h" % (x[-1].max() * 12, Y[11].max()))
    p = "%s/rainnet_%s.npz" % (ies, zi); np.savez_compressed(p, meta=np.array(json.dumps({"model": "RainNet v1.0, Zenodo 3630429", "sha256": h, "membri": 1, "pasi": 12, "secunde_mediana": float(np.median(T)), "fara_intrari": lipsa, "nevalide": nev, "istoric_min": [-15, -10, -5, 0]})), **O); S(zi, "GATA emiteri", len(T), "secunde pe emitere: median %.0f, max %.0f" % (np.median(T), max(T)), "| fără intrări:", lipsa, "| %.0f MB" % (os.path.getsize(p) / 1e6))
if __name__ == "__main__": os.makedirs(sys.argv[2], exist_ok=True); main(*sys.argv[1:3])
