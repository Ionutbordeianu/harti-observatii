"""DGMR (DeepMind; ponderile publicate, instantaneul 1536×1280, rulat ca în original-dgmr de la Météo-France: z = 0, un singur membru), fără reantrenare, pe o zi de compozite radar ANM. python dgmr.py FISIER_r_B.npz IESIRE
   48 de emiteri; 4 cadre de intrare; 18 pași de 5 minute (+90 min). Câmpul de 590×877 km stă în mijlocul domeniului rețelei, restul este 0. Ieșirea: mm/h × 100, uint16"""
import datetime as dt, hashlib, json, os, resource, sys, time, urllib.parse as P, urllib.request as U
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from codare import Nevalid, cod
S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); B = "https://storage.googleapis.com/dm-nowcasting-example-data/"; H, W = 1536, 1280; SHA = "f08e1548a750d790"
def ponderi():
    import xml.etree.ElementTree as X
    for c in X.fromstring(U.urlopen(B + "?prefix=tfhub_snapshots/1536x1280/", timeout=60).read()).iter("{http://doc.s3.amazonaws.com/2006-03-01}Contents"):
        k = c.find("{http://doc.s3.amazonaws.com/2006-03-01}Key").text
        if not k.endswith("/"): os.makedirs(os.path.dirname("w/" + k), exist_ok=True); U.urlretrieve(B + P.quote(k), "w/" + k)
    d = "w/tfhub_snapshots/1536x1280"; h = hashlib.sha256(open(d + "/variables/variables.data-00000-of-00001", "rb").read()).hexdigest(); assert h.startswith(SHA), h; return d, h
def main(f, ies):
    import tensorflow as tf
    d, h = ponderi(); mod = tf.saved_model.load(d); m = mod.signatures["default"]; nz = m.structured_input_signature[1]["z"].shape[1]; zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R = q["rate"]; a, b = (H - R.shape[1]) // 2, (W - R.shape[2]) // 2; s = np.s_[a:a + R.shape[1], b:b + R.shape[2]]; O, T, lipsa, nev = {}, [], [], []; g = "%s/dgmr_%s.npz" % (ies, zi)
    for k in range(12, 300, 6):
        e = z0 + k * dt.timedelta(minutes=5); C = [K(e - j * dt.timedelta(minutes=5)) for j in range(3, -1, -1)]
        if os.environ.get("DOAR", K(e)) != K(e): continue
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        x = R[[KM[c] for c in C]]; z = np.zeros((1, 4, H, W, 1), np.float32); z[(0, slice(None), *s, 0)] = np.where(x == 65535, 0, x / 100.); t = time.time(); y = m(z=tf.zeros((1, nz)), labels_onehot=tf.ones((1, 1)), labels_cond_frames=tf.constant(z))["default"].numpy()[(0, slice(4, None), *s, 0)]; T.append(time.time() - t)
        try: O[K(e) + "_z0"] = cod(y)
        except Nevalid as x_: nev.append(K(e)); S(zi, K(e), "NEVALIDĂ:", x_); continue
        if k % 48 == 12: S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "NaN", int(np.isnan(y).sum()), "| ≥ 0,5 mm/h: acum %.2f %%, +60 %.2f %%, +90 %.2f %%" % tuple(100 * (v >= .5).mean() for v in (z[(0, 3, *s, 0)], y[11], y[17])))
    np.savez_compressed(g, meta=np.array(json.dumps({"model": "dm-nowcasting 1536x1280 (DGMR)", "sha256": h, "membri": 1, "z": 0, "pasi": 18, "secunde_mediana": float(np.median(T)), "fara_intrari": lipsa, "nevalide": nev, "istoric_min": [-15, -10, -5, 0]})), **O); S(zi, "GATA emiteri", len(T), "secunde pe emitere: median %.0f, max %.0f" % (np.median(T), max(T)), "| fără intrări:", lipsa, "| %.0f MB" % (os.path.getsize(g) / 1e6))
if __name__ == "__main__": os.makedirs(sys.argv[2], exist_ok=True); main(*sys.argv[1:3])
