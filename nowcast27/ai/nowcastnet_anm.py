"""NowcastNet (Zhang et al., Nature 2023; ponderile MRMS publicate, convertite de PaddlePaddle), fără reantrenare, pe compozite radar ANM. python nowcastnet_anm.py DOSAR_COD FISIER_r_B.npz IESIRE
   Ca în codul publicat: 9 cadre la 10 minute (t−80 … t), mm/h tăiate la 0–128, 20 de pași de 10 minute (+200 min); se păstrează 18 (+180). Câmpul de 590×877 km stă în mijlocul unui domeniu de 1024×1024 (varianta „large” a autorilor), restul 0. MEMBRI scenarii, sămânța 27"""
import datetime as dt, hashlib, importlib.util, json, os, resource, sys, time, types, urllib.request as U
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from codare import Nevalid, cod
S = lambda *a: print("AI|", *a, flush=True); UTC = dt.timezone.utc; K = lambda t: t.strftime("%Y%m%d%H%M"); URL = "https://paddle-org.bj.bcebos.com/paddlescience/models/nowcastnet/nowcastnet_pretrained.pdparams"; LAT = int(os.environ.get("LATURA", "1024")); M = int(os.environ.get("MEMBRI", "1")); ram = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
def retea(arh):
    """numai fișierul arhitecturii, cu o clasă de bază minimă în locul întregului PaddleScience"""
    import paddle
    class Arch(paddle.nn.Layer):
        def __init__(s): super().__init__(); s._input_transform = s._output_transform = None
    b = types.ModuleType("ppsci.arch.base"); b.Arch = Arch; a = types.ModuleType("ppsci.arch"); a.base = b; p = types.ModuleType("ppsci"); p.arch = a; sys.modules.update({"ppsci": p, "ppsci.arch": a, "ppsci.arch.base": b}); sp = importlib.util.spec_from_file_location("nn_arch", arh + "/ppsci/arch/nowcastnet.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    f = "nowcastnet_pretrained.pdparams"; t = time.time(); os.path.exists(f) or U.urlretrieve(URL, f); h = hashlib.sha256(open(f, "rb").read()).hexdigest(); n = m.NowcastNet(("input",), ("output",), image_height=LAT, image_width=LAT); W = paddle.load(f); A = n.state_dict(); lip, plus = sorted(set(A) - set(W)), sorted(set(W) - set(A)); forma = [k for k in A if k in W and list(A[k].shape) != list(W[k].shape)]
    S("ponderi", os.path.getsize(f), "octeți, SHA-256", h, "descărcate în %.0f s" % (time.time() - t), "| parametri %.1f M" % (sum(int(np.prod(v.shape)) for v in A.values()) / 1e6), "| lipsesc", lip[:6], len(lip), "| în plus", plus[:6], len(plus), "| altă formă", forma[:4]); assert not lip and not forma, "ponderile nu se potrivesc cu rețeaua"; n.set_state_dict(W); n.eval(); return paddle, n, h
def main(arh, f, ies):
    paddle, n, h = retea(arh); zi = os.path.basename(f)[4:14]; z0 = dt.datetime.fromisoformat(zi).replace(hour=5, tzinfo=UTC); q = np.load(f); KM = {str(k): i for i, k in enumerate(q["cadre"])}; R = q["rate"]; Hh, Ww = R.shape[1:]; a, b = (LAT - Hh) // 2, (LAT - Ww) // 2; s = np.s_[a:a + Hh, b:b + Ww]; O, T, lipsa, nev, O8, nev8, pes = {}, [], [], [], {}, [], {}
    for k in range(12, 300, 6):
        e = z0 + k * dt.timedelta(minutes=5)
        if os.environ.get("DOAR", K(e)) != K(e): continue
        C = [K(e - j * dt.timedelta(minutes=10)) for j in range(8, -1, -1)]
        if not all(c in KM for c in C): lipsa.append(K(e)); continue
        x = R[[KM[c] for c in C]]; z = np.zeros((1, 29, LAT, LAT, 2), np.float32); z[(0, slice(0, 9), *s, 0)] = np.where(x == 65535, 0, np.minimum(x / 100., 128)); paddle.seed(27); Y = []; t = time.time()
        with paddle.no_grad():
            for _ in range(M): Y.append(n.forward_tensor(paddle.to_tensor(z)).numpy()[(0, slice(0, 18), *s, 0)])
        T.append(time.time() - t); y = np.stack(Y); pes[K(e)] = [int((y > 128).sum()), int((y > 600).sum()), float(np.nanmax(y))]
        # varianta N128 (PROTOCOL_AI, 31.12.2026): valorile finite peste 128 mm/h, marginea intrării rețelei, se opresc la 128; NaN și infinitul rămân nevalide
        try: q8 = {K(e) + "_unic": cod(np.where(np.isfinite(y[0]), np.minimum(y[0], 128), y[0])), **({K(e) + "_medie": cod(np.clip(np.where(np.isfinite(y), y, np.nan), 0, 128).mean(0))} if M > 1 else {})}; O8.update(q8)
        except Nevalid as x_: nev8.append(K(e)); S(zi, K(e), "N128 NEVALIDĂ:", x_)
        try: q1 = {K(e) + "_unic": cod(y[0]), **({K(e) + "_medie": cod(np.maximum(y, 0).mean(0))} if M > 1 else {})}
        except Nevalid as x_: nev.append(K(e)); q1 = {}; S(zi, K(e), "NEVALIDĂ:", x_)
        O.update(q1)
        if k % 48 == 12 or "DOAR" in os.environ: v = z[(0, 8, *s, 0)]; S(zi, K(e), "%.0f s" % T[-1], "RAM %.1f GB" % ram(), "NaN", int(np.isnan(y).sum()), "| cantitatea față de acum: +10 %.2f, +60 %.2f, +120 %.2f, +180 %.2f" % tuple(np.maximum(y[0, i], 0).sum() / v.sum() for i in (0, 5, 11, 17)), "| maxim acum %.0f, +10 %.0f, +60 %.0f, +180 %.0f mm/h" % (v.max(), *(y[0, i].max() for i in (0, 5, 17))), "| corelația cu acum, la +10: %.3f" % np.corrcoef(y[0, 0].ravel(), v.ravel())[0, 1])
    for n_, O_, v_ in (("nowcastnet", O, nev), ("nowcastnet128", O8, nev8)):
        g = "%s/%s_%s.npz" % (ies, n_, zi); np.savez_compressed(g, meta=np.array(json.dumps({"model": "NowcastNet, MRMS, PaddleScience" + (", oprit la 128 mm/h" if O_ is O8 else ""), "sha256": h, "membri": M, "samanta": 27, "pas": 10, "pasi": 36, "secunde_mediana": float(np.median(T)) if T else None, "fara_intrari": lipsa, "nevalide": v_, "peste_128_600_maxim": pes, "istoric_min": list(range(-80, 1, 10))})), **O_); S(zi, n_, "GATA emiteri", len(T), "secunde pe emitere: median %.0f" % np.median(T) if T else "NICIUNA", "| fără intrări:", lipsa, "| nevalide:", v_, "| pixeli-pași > 128, > 600, maxim:", sum(x[0] for x in pes.values()), sum(x[1] for x in pes.values()), "%.0f" % max([x[2] for x in pes.values()] or [0]), "| %.0f MB" % (os.path.getsize(g) / 1e6))
if __name__ == "__main__": os.makedirs(sys.argv[3], exist_ok=True); main(*sys.argv[1:4])
