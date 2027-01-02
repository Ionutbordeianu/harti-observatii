"""Prima probă: se descarcă, se încarcă, rulează? RAM, timp, octeți. python proba.py irene|dgmr FISIER_r_B.npz"""
import glob, hashlib, json, os, resource, sys, time, urllib.parse as P, urllib.request as U
import numpy as np
S = lambda *a: print("AI|", *a, flush=True); ram = lambda: "%.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6); sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
def intrare(f, k0, n):
    q = np.load(f); R = q["rate"][k0 - n + 1:k0 + 1]; x = np.where(R == 65535, np.nan, R / 100.).astype(np.float32); S("cadrele", [str(c) for c in q["cadre"][k0 - n + 1:k0 + 1]], x.shape, "| nemăsurat %.2f %%" % (100 * np.isnan(x).mean()), "| maxim %.1f, percentila 99,9 %.1f mm/h, ≥ 0,5: %.2f %%" % (np.nanmax(x), np.nanpercentile(x, 99.9), 100 * (x >= .5).mean())); return x, q
def irene(f):
    import torch; from huggingface_hub import hf_hub_download, HfApi; from convgru_ensemble import RadarLightningModel as M
    i = HfApi().model_info("it4lia/irene", files_metadata=True); S("HF", i.id, i.sha, str(i.last_modified), {s.rfilename: s.size for s in i.siblings}, "licența", (i.card_data or {}).get("license")); p = hf_hub_download("it4lia/irene", "model.ckpt", revision=i.sha); S("ponderi", os.path.getsize(p), sha(p)); torch.manual_seed(27); torch.set_num_threads(os.cpu_count()); m = M.from_checkpoint(p); S({k: v for k, v in dict(m.hparams).items() if isinstance(v, (int, float, str, bool, type(None)))}, "parametri", sum(x.numel() for x in m.parameters()), "RAM", ram())
    x, q = intrare(f, 84, 6)
    for n, e in ((12, 1), (12, 10), (36, 10)): t = time.time(); y = m.predict(np.nan_to_num(x), n, e); S("pași", n, "membri", e, "%.1f s" % (time.time() - t), "RAM", ram(), y.shape, "minim %.3f maxim %.1f" % (y.min(), y.max()), "≥ 0,5 la +60: %.2f %%" % (100 * (y[:, 11] >= .5).mean()), "NaN", int(np.isnan(y).sum()))
def dgmr(f):
    B = "https://storage.googleapis.com/dm-nowcasting-example-data"; import xml.etree.ElementTree as X; ns = "{http://doc.s3.amazonaws.com/2006-03-01}"; L = [(c.find(ns + "Key").text, int(c.find(ns + "Size").text)) for c in X.fromstring(U.urlopen(B + "?prefix=tfhub_snapshots/", timeout=60).read()).iter(ns + "Contents")]; D = {}; [D.setdefault(k.split("/")[1], []).append((k, s)) for k, s in L]; S("dimensiuni publicate", {k: (len(v), sum(s for _, s in v)) for k, v in D.items()})
    d = sys.argv[3] if len(sys.argv) > 3 else "1536x1280"
    for k, s in D[d]:
        if k.endswith("/"): continue
        os.makedirs(os.path.dirname("dgmr_w/" + k), exist_ok=True); U.urlretrieve(B + "/" + P.quote(k), "dgmr_w/" + k)
    S("ponderi", d, {k.split("/", 2)[2]: (s, sha("dgmr_w/" + k)[:16]) for k, s in D[d] if not k.endswith("/")}); import tensorflow as tf; S("tensorflow", tf.__version__); mod = tf.saved_model.load("dgmr_w/tfhub_snapshots/" + d); m = mod.signatures["default"]; sg = m.structured_input_signature[1]; S("semnătura", sg); H, W = map(int, d.split("x")); x, q = intrare(f, 84, 4); x = np.nan_to_num(x); h, w = x.shape[1:]; z = np.zeros((4, H, W), np.float32); a, b = (H - h) // 2, (W - w) // 2; z[:, max(a, 0):max(a, 0) + min(h, H), max(b, 0):max(b, 0) + min(w, W)] = x[:, max(-a, 0):max(-a, 0) + min(h, H), max(-b, 0):max(-b, 0) + min(w, W)]
    for _ in range(2): t = time.time(); y = m(z=tf.zeros((1, sg["z"].shape[1])), labels_onehot=tf.ones((1, 1)), labels_cond_frames=tf.constant(z[None, ..., None]))["default"].numpy()[0, ..., 0]; S("%.1f s" % (time.time() - t), "RAM", ram(), y.shape, "primele 4 cadre = intrarea:", float(np.abs(y[:4] - z).max()), "minim %.3f maxim %.1f" % (y.min(), y.max()), "≥ 0,5 la +60: %.2f %%" % (100 * (y[4 + 11] >= .5).mean()))
S("procesoare", os.cpu_count(), "| RAM totală", open("/proc/meminfo").readline().split()[1]); {"irene": irene, "dgmr": dgmr}[sys.argv[1]](sys.argv[2])
