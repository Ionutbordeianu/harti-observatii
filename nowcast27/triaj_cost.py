"""B47-7: cât costă și cât prinde triajul pe toate cele 12 scanări față de numai 00 și 30, pe ultimele zile aflate pe server. Doar citește. Și atributele ODIM de care are nevoie validarea."""
import collections, io, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import h5py, numpy as np
sys.path.insert(0, "colector-anm"); import colector_anm as c, colector_radar as r
S = lambda *a: print("TC|", *a, flush=True); R = c.Retea(pauza=0); s = lambda v: v.decode() if isinstance(v, bytes) else str(v)
def ia(n, cod):
    for k in range(4):
        try:
            with R.deschide(r.RADAR + cod + "/" + n) as q: return q.read()
        except Exception as e: er = e; time.sleep(2 * (k + 1))
    return None
D = {}; LA = {"BAR": (47.012, 27.583), "MED": (44.244, 28.251), "BUC": (44.513, 26.077), "BOB": (46.360, 24.225)}
for cod in r.PRIM + r.SEC:
    L = R.lista(r.RADAR + cod + "/"); F = collections.defaultdict(dict)
    for n, _ in L:
        q = re.fullmatch(cod + r"_(\d{16})(\w+)\.hdf", n)
        if q: F[q[1][:12]][q[2]] = n
    if cod == "BAR":
        k = sorted(F)[-6]
        for p in r.PROD:
            with h5py.File(io.BytesIO(ia(F[k][p], cod)), "r") as f: a = f["dataset1/data1"]; S(p, "what", {x: s(v) for x, v in f["what"].attrs.items()}, "| dataset1/what", {x: s(v) for x, v in f["dataset1/what"].attrs.items()} if "what" in f["dataset1"] else "-", "| data1/what", {x: s(v) for x, v in a["what"].attrs.items()} if "what" in a else "-", "| elevații", sum(x.startswith("dataset") for x in f))
    def una(k):
        b = ia(F[k]["dBZ"], cod)
        try:
            y, dr = (lambda V: V[min((e for e in V if e >= 1), default=max(V))])(r.volum(b, "dBZ")); ra = (np.arange(y.shape[1]) + .5) * dr; az = np.radians((np.arange(y.shape[0]) + .5) * 360 / y.shape[0]); A = np.where((ra >= 10) & (ra <= 200), ra * dr * 2 * np.pi / y.shape[0], 0)[None] * np.ones((y.shape[0], 1)); la = LA[cod][0] + np.outer(np.cos(az), ra) / 110.57; lo = LA[cod][1] + np.outer(np.sin(az), ra) / 78.; gl = np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.) <= 100; z = np.nan_to_num(y, nan=-99.); return k, len(b), float((A * (z >= 20)).sum()), float((A * (z >= 40)).sum()), float((A * (z >= 40) * gl).sum()), float((A * (z >= 20) * gl).sum())
        except Exception as e: return k, 0, repr(e)[:60], None, None, None
    with ThreadPoolExecutor(8) as ex: X = [x for x in ex.map(una, sorted(k for k in F if "dBZ" in F[k]))]
    ok = [x for x in X if x[1]]; S(cod, "scanări", len(X), "necitite", len(X) - len(ok), "| MB pe zi numai pentru triaj: %.0f" % (sum(x[1] for x in ok) / len(ok) * 288 / 1e6)); H = collections.defaultdict(list); [H[x[0][:10]].append(x) for x in ok]; D[cod] = {h: [(x[0][10:],) + tuple(round(v) for v in x[2:]) for x in v] for h, v in H.items()}
    for nume, j, prag in (("≥ 40 dBZ, 25 km²", 2, 25), ("≥ 40 dBZ, 10 km²", 2, 10), ("≥ 40 dBZ la 100 km de Galați, 4 km²", 3, 4), ("≥ 20 dBZ, 500 km²", 1, 500), ("≥ 20 dBZ la Galați, 100 km²", 4, 100)):
        T = {h for h, v in D[cod].items() if any(x[j] >= prag for x in v)}; P = {h for h, v in D[cod].items() if any(x[j] >= prag for x in v if x[0] in ("00", "30"))}; S(cod, nume, "| ore, din 12 scanări: %d; din 00 și 30: %d; ratate: %d" % (len(T), len(P), len(T - P)), sorted(T - P)[:6])
json.dump(D, open("triaj.json", "w"))
