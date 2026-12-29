"""Radar OPERA pentru protocolul 2, cu manifest pe termen: ACRR la orele întregi (adevăr) și la emitere −15 min; RATE la emitere −15, −30, −45 min; calitatea decodificată cu gain/offset
   și masca nodata / undetect păstrată la amândouă. aduna_radar2.py PRIMA_ZI ZILE K N DIR. Fără scoruri; raportează numai câte puncte au ecou, absență confirmată, necunoscut."""
import concurrent.futures as cf, datetime as dt, hashlib, io, json, os, sys, urllib.parse as P
import h5py, numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]
import reguli as p; from comun import CUT, OP, ia, opera_ij
SARCINA = "pl.imgw.quality.qi_total"


def campul(b, k, t):
    """(valori: NaN = nodata, 0 = undetect; QI 0…1, NaN = fără; antetul). ValueError dacă antetul nu este cel cerut"""
    tx = lambda v: v.decode() if isinstance(v, bytes) else v; nr = lambda w, n: float(np.asarray(w[n]).ravel()[0]); r0, r1, c0, c1 = CUT
    with h5py.File(io.BytesIO(b), "r") as f:
        g = f["dataset1/data1"]; w = g["what"].attrs; q = g["quality1"]; v = q["what"].attrs; r = f["what"].attrs
        if tx(w["quantity"]) != k or tx(r["date"]) + tx(r["time"])[:4] != t.strftime("%Y%m%d%H%M"): raise ValueError("altă mărime sau alt termen")
        if tx(q["how"].attrs["task"]) != SARCINA: raise ValueError("altă sarcină de calitate")
        a = g["data"][r0:r1, c0:c1].astype(np.float64); nd, un = nr(w, "nodata"), nr(w, "undetect"); x = np.where(a == nd, np.nan, np.where(a == un, 0.0, a * nr(w, "gain") + nr(w, "offset"))); x[~np.isfinite(a)] = np.nan
        if np.nanmin(np.where(np.isfinite(x), x, 0)) < 0: raise ValueError("valori negative în afara codurilor")
        z = q["data"][r0:r1, c0:c1].astype(np.float64); y = z * nr(v, "gain") + nr(v, "offset"); y[~np.isfinite(z)] = np.nan
        if "nodata" in v: y[z == nr(v, "nodata")] = np.nan
        if np.isfinite(y).any() and (np.nanmin(y) < 0 or np.nanmax(y) > 1): raise ValueError("QI în afara 0…1")
        return x.astype(np.float32), y.astype(np.float32)


def puncte():
    c = np.load(os.path.join(A, "..", "..", "romania_contur_inel.npy")); c = c if c[:, 0].max() < 40 else c[:, ::-1]; la, lo = [x.ravel() for x in np.meshgrid(np.arange(43.6, 48.3, .09), np.arange(20.2, 29.8, .127), indexing="ij")]; m = np.zeros(la.size, bool)
    for (x0, y0), (x1, y1) in zip(c, np.roll(c, -1, 0)):
        if y0 != y1: m ^= ((y0 > la) != (y1 > la)) & (lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0)
    la, lo = la[m], lo[m]; j, i = opera_ij(la, lo); d = np.hypot((la - 45.43) * 111.2, (lo - 28.05) * 111.2 * np.cos(np.radians(45.43))); return np.round(j).astype(int) - CUT[0], np.round(i).astype(int) - CUT[2], d <= 100


def main():
    Z0, N, K, M, D = dt.date.fromisoformat(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; os.makedirs(D, exist_ok=True); J, I, GL = puncte(); F = (CUT[1] - CUT[0], CUT[3] - CUT[2]); print("R2| puncte România", J.size, "Galați 100 km", int(GL.sum())); tot = {}
    for z in [Z0 + dt.timedelta(days=k) for k in range(N)][K::M]:
        t0 = dt.datetime(z.year, z.month, z.day); m15 = dt.timedelta(minutes=15); C = [("acrr", (h,), "ACRR", t0 + h * p.H) for h in range(24)] + [("acrr15", (h,), "ACRR", t0 + 3 * h * p.H - m15) for h in range(8)] + [("rate", (h, k), "RATE", t0 + 3 * h * p.H - (k + 1) * m15) for h in range(8) for k in range(3)]
        O = {n: np.full(s + F, np.nan, np.float16) for n, s in (("acrr", (24,)), ("acrr15", (8,)), ("rate", (8, 3)))}; Q = {n: np.full(o.shape, 255, np.uint8) for n, o in O.items()}; man = []

        def unul(c):
            n, ix, k, t = c; r = {"camp": n, "index": ix, "termen": t.strftime("%Y%m%d%H%M"), "sursa": k}; s, b = ia(OP + t.strftime("%Y/%m/%d/OPERA/COMP/") + P.quote(t.strftime("OPERA@%Y%m%dT%H%M@0@") + k + ".h5"))
            if s != 200: return {**r, "stare": "lipsă", "motiv": "cod %s" % s}, None
            try: x, q = campul(b, k, t)
            except Exception as e: return {**r, "stare": "nevalid", "motiv": "%s: %s" % (type(e).__name__, str(e)[:80])}, None
            return {**r, "stare": "valid", "sha256": hashlib.sha256(b).hexdigest(), "octeti": len(b), "vazut": round(float(np.isfinite(x).mean()), 4), "qi_mediu": round(float(np.nanmean(q)), 3)}, (x, q)
        with cf.ThreadPoolExecutor(8) as ex:
            for r, d in ex.map(unul, C):
                man.append(r)
                if d is None: continue
                O[r["camp"]][r["index"]] = np.minimum(d[0], 6e4); Q[r["camp"]][r["index"]] = np.where(np.isfinite(d[1]), np.rint(np.nan_to_num(d[1]) * 100), 255)
        np.savez_compressed("%s/radar2_%s.npz" % (D, z.strftime("%Y%m%d")), **O, **{"qi_" + k: v for k, v in Q.items()}, manifest=json.dumps(man)); s = {}
        for h in range(8):
            q = np.where(Q["rate"][h, 0] == 255, np.nan, Q["rate"][h, 0] / 100.0)
            for qm in (.3, .5, .7):
                c = p.clase(O["rate"][h, 0].astype(np.float32), q, qm)[0][J, I]
                for dom, k in (("RO", np.ones(J.size, bool)), ("GL", GL)):
                    for nume, v in (("ecou", 1), ("fără", 0), ("necunoscut", -1)): s[dom, qm, nume] = s.get((dom, qm, nume), 0) + int((c[k] == v).sum())
        for k, v in s.items(): tot[k] = tot.get(k, 0) + v
        rele = [(r["sursa"], r["termen"], r["motiv"]) for r in man if r["stare"] != "valid"]; print("R2|", z, "valide", sum(r["stare"] == "valid" for r in man), "din", len(man), rele[:3], flush=True)
    for (dom, qm, n), v in tot.items(): print("R2T|", dom, qm, n, v, flush=True)


if __name__ == "__main__": main()
