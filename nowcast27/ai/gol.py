"""Proba golului (PROTOCOL_AI): un disc de 60 km, plin de ploaie măsurată, se șterge din intrare și intră ca 0, exact cum intră golurile adevărate. Aceeași rețea, aceeași sămânță, cu și fără disc. python gol.py irene|rainnet|dgmr FISIER…
   Adevărul este radarul de la ora prognozei, măsurat peste tot. Inelele se numără de la marginea discului."""
import collections, datetime as dt, os, sys
import numpy as np
from scipy.ndimage import distance_transform_edt, uniform_filter
S = lambda *a: print("GO|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); RZ = 60; INEL = (("în disc", -1e9, 0), ("0–30 km", 0, 30), ("30–60 km", 30, 60), ("60–100 km", 60, 100)); PR = (.5, 2., 5.)
def irene():
    import torch; from huggingface_hub import hf_hub_download; from convgru_ensemble import RadarLightningModel as M; m = M.from_checkpoint(hf_hub_download("it4lia/irene", "model.ckpt", revision="6a37e54cebe0b5bb876490e88d4facc13197666e")); torch.set_num_threads(os.cpu_count())
    def f(x): torch.manual_seed(27); y = m.predict(x[-6:].astype(np.float32), 12, 1)[0]; return np.where(y <= .037, 0, y)
    return f
def rainnet():
    import hashlib, urllib.request as U; from rainnet import rainnet as rn; U.urlretrieve("https://zenodo.org/api/records/3630429/files/rainnet_weights.h5/content", "w.h5"); S("ponderi", hashlib.sha256(open("w.h5", "rb").read()).hexdigest()); H, W = 608, 896; m = rn(input_shape=(H, W, 4)); m.load_weights("w.h5")
    def f(x):
        h, w = x.shape[1:]; a, b = (H - h) // 2, (W - w) // 2; X = np.moveaxis(np.pad(np.log(x[-4:] / 12 + .01), ((0, 0), (a, H - h - a), (b, W - w - b)), mode="reflect"), 0, -1)[None].astype(np.float32); Y = []
        for _ in range(12): y = m.predict_on_batch(X); Y.append(np.maximum(np.exp(y[0, a:a + h, b:b + w, 0]) - .01, 0) * 12); X = np.concatenate([X[..., 1:], y], -1)
        return np.stack(Y)
    return f
def dgmr():
    import tensorflow as tf, dgmr as D; d, _ = D.ponderi(); mod = tf.saved_model.load(d); m = mod.signatures["default"]; nz = m.structured_input_signature[1]["z"].shape[1]
    def f(x): h, w = x.shape[1:]; a, b = (D.H - h) // 2, (D.W - w) // 2; s = np.s_[a:a + h, b:b + w]; z = np.zeros((1, 4, D.H, D.W, 1), np.float32); z[(0, slice(None), *s, 0)] = x[-4:]; return np.maximum(m(z=tf.zeros((1, nz)), labels_onehot=tf.ones((1, 1)), labels_cond_frames=tf.constant(z))["default"].numpy()[(0, slice(4, 16), *s, 0)], 0)
    return f
def main(nume, *F):
    g = {"irene": irene, "rainnet": rainnet, "dgmr": dgmr}[nume](); C = collections.defaultdict(lambda: np.zeros(3, np.int64)); n = 0; pas = int(os.environ.get("PAS", "24"))
    for f in F:
        q = np.load(f); z0 = dt.datetime.fromisoformat(os.path.basename(f)[4:14]).replace(hour=5, tzinfo=UTC); KM = {str(k): i for i, k in enumerate(q["cadre"])}; R = q["rate"]
        for k in range(12, 264, pas):
            t = [K(z0 + (k + j) * dt.timedelta(minutes=5)) for j in (*range(-5, 1), 6, 12)]
            if not all(x in KM for x in t): continue
            X = R[[KM[x] for x in t]]; ok = (X != 65535).all(0); X = np.where(X == 65535, 0, X / 100.).astype(np.float32); dg = distance_transform_edt(ok); fr = uniform_filter((X[5] >= .5).astype(float), 2 * RZ + 1); fr = np.where(dg > RZ + 100, fr, -1)      # discul și toate inelele stau în zona măsurată
            if fr.max() < .1: continue
            i, j = np.unravel_index(fr.argmax(), fr.shape); yy, xx = np.ogrid[:X.shape[1], :X.shape[2]]; d = np.hypot(yy - i, xx - j) - RZ; x0 = X[:6]; x1 = np.where(d <= 0, 0, x0); Y = {"întreg": g(x0), "cu gol": g(x1)}; n += 1
            for L, o in ((30, X[6]), (60, X[7])):
                for v, y in Y.items():
                    y = y[L // 5 - 1]
                    for z, a, b in INEL:
                        w = (d > a) & (d <= b)
                        for p in PR: A, B = y >= p, o >= p; C[L, z, p, v] += [(w & A & B).sum(), (w & ~A & B).sum(), (w & A & ~B).sum()]
    S(nume, "cazuri", n)
    for L in (30, 60):
        for z, *_ in INEL:
            for p in PR: a, b = C[L, z, p, "întreg"], C[L, z, p, "cu gol"]; S("%s +%d %s ≥ %g | POD %.3f → %.3f | FA %d → %d (%+.0f %%)" % (nume, L, z, p, a[0] / max(a[0] + a[1], 1), b[0] / max(b[0] + b[1], 1), a[2], b[2], 100 * (b[2] / max(a[2], 1) - 1)))
if __name__ == "__main__": main(*sys.argv[1:])
