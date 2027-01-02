"""IRENE (it4lia/irene, FBK), ponderile publicate, fără reantrenare, pe o zi de compozite radar ANM. python irene.py FISIER_r_B.npz IESIRE PASI
   48 de emiteri, din 30 în 30 de minute; 6 cadre de intrare; 10 membri; sămânța 27. Ieșirea: mm/h × 100, uint16, 65535 = în afara acoperirii radarului; probabilitatea = câți membri din 10 trec pragul, după media pe 2 km."""
import datetime as dt, hashlib, json, os, resource, sys, time
import numpy as np, torch
from huggingface_hub import hf_hub_download
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from codare import Nevalid, cod
from convgru_ensemble import RadarLightningModel
REV, SHA = "6a37e54cebe0b5bb876490e88d4facc13197666e", "58df5c2d43e131b632ec9cf41e66465b7c7167202a851a4aaa84951308f74699"; S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); M = 10; PR = (.5, 2., 5.)
def d2(a): H, W = a.shape[-2] // 2 * 2, a.shape[-1] // 2 * 2; return a[..., :H, :W].reshape(*a.shape[:-2], H // 2, 2, W // 2, 2).mean((-3, -1))
def pmm(y):
    """media ansamblului, cu distribuția tuturor membrilor (Ebert, 2001): rangurile din medie, valorile din membri"""
    m = y.mean(0).ravel(); v = np.sort(y.ravel())[y.shape[0] // 2::y.shape[0]]; r = np.empty(m.size, np.float32); r[np.argsort(m, kind="stable")] = v; return r.reshape(y.shape[1:])
def main(f, ies, pasi):
    pasi = int(pasi); zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R = q["rate"]; p = hf_hub_download("it4lia/irene", "model.ckpt", revision=REV); assert hashlib.sha256(open(p, "rb").read()).hexdigest() == SHA; torch.set_num_threads(os.cpu_count()); m = RadarLightningModel.from_checkpoint(p); O = {}; T = []; lipsa = []; nev = []
    for k in range(12, 300, 6):
        e = z0 + k * dt.timedelta(minutes=5); C = [K(e - j * dt.timedelta(minutes=5)) for j in range(5, -1, -1)]
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        x = R[[KM[c] for c in C]]; are = x[-1] != 65535; x = np.where(x == 65535, 0, x / 100.).astype(np.float32); torch.manual_seed(27); t = time.time(); y = m.predict(x, pasi, M); T.append(time.time() - t); y[y <= .037] = 0                 # 0 dBZ este zeroul rețelei, nu 0,036 mm/h de ploaie
        if not np.isfinite(y).all() or y.max() > 600: nev.append(K(e)); S(zi, K(e), "NEVALIDĂ: nefinite", int((~np.isfinite(y)).sum()), "maxim", float(np.nanmax(y))); continue      # înaintea mediei și a probabilității, care ar ascunde lipsa
        O.update({K(e) + "_membru": cod(y[0])} if pasi == 12 else {}); O[K(e) + "_medie"] = cod(y.mean(0)); O[K(e) + "_pmm"] = np.stack([cod(pmm(y[:, i])) for i in range(pasi)]); O[K(e) + "_prob"] = np.stack([(d2(y[:, i]) >= p_).sum(0) for i in range(2, pasi, 3) for p_ in PR]).astype(np.uint8).reshape(-1, 3, x.shape[1] // 2, x.shape[2] // 2)
        if k % 48 == 12: S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6), "| ≥ 0,5 mm/h: acum %.2f %%, membrul +60 %.2f %%, media +60 %.2f %%" % (100 * (x[-1] >= .5).mean(), 100 * (y[0, 11] >= .5).mean(), 100 * (y[:, 11].mean(0) >= .5).mean()))
    g = "%s/irene%s_%s.npz" % (ies, "" if pasi == 12 else pasi, zi); np.savez_compressed(g, meta=np.array(json.dumps({"model": "it4lia/irene", "revizia": REV, "sha256": SHA, "membri": M, "samanta": 27, "pasi": pasi, "secunde_mediana": float(np.median(T)), "fara_intrari": lipsa, "nevalide": nev, "istoric_min": list(range(-25, 1, 5))})), **O); S(zi, "GATA emiteri", len(T), "secunde pe emitere: median %.0f, max %.0f" % (np.median(T), max(T)), "| fără intrări:", lipsa, "| %.0f MB" % (os.path.getsize(g) / 1e6))
if __name__ == "__main__": os.makedirs(sys.argv[2], exist_ok=True); main(*sys.argv[1:4])
