"""Test controlat al golurilor de măsurare (reauditurile 8227615205 și 8227194201, PROTOCOL.md): același câmp, întreg și cu un gol injectat. python goluri.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   Numai zilele de calibrare iulie–august. Golul: disc de 30 km, nemăsurat în TOATE cadrele citite de motor, pus lângă ploaie, după date cunoscute la emitere (sămânță fixă), numai unde ultimele 4 cadre erau măsurate și valide (qvalid) pe 60 km în jur.
   Se compară, pe aceiași pixeli și cu același adevăr, S-PROG întreg cu S-PROG cu gol, și extrapolarea întreagă cu extrapolarea cu gol. Pixelii se împart după distanța dintre originea aerului și marginea golului; cei cu originea în gol nu intră.
   Este un efect cauzal al golului, nu un scor de admitere. Locul golului nu depinde de niciun scor sau adevăr viitor."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
from scipy.ndimage import distance_transform_edt, uniform_filter
UTC = dt.timezone.utc; S = lambda *a: print("GO|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); TER = (30, 60, 120, 180); PR = (.5, 2., 5.); BIN = ((0, 10), (10, 20), (20, 40), (40, 80), (80, 160)); RG = 30


def alege_gol(z, ok4, inside, g):
    """centrul golului (rând, coloană) sau None: un pixel cu tot discul de 60 km măsurat, la 30–60 km de un ecou ≥ 35 dBZ sau, dacă nu există, de unul ≥ 20 dBZ"""
    H, W = ok4.shape; bun = inside & (uniform_filter((ok4 & inside).astype(np.float32), 121, mode="constant") > .995)
    for p in (35., 20.):
        m = np.nan_to_num(z, nan=-99.) >= p
        if m.sum() < 10: continue
        d = distance_transform_edt(~m); C = np.argwhere(bun & (d >= RG) & (d <= 60))
        if len(C): return tuple(int(x) for x in C[g.integers(len(C))])
    return None


def tabele(o, V, D, praguri=PR):
    """{(variantă, bin, prag): [lovite, ratate, false, corecte, suma prognozei]} pe pixelii în care adevărul și TOATE variantele există; D = distanța originii de marginea golului (≤ 0 = în gol)"""
    M = np.isfinite(o) & np.logical_and.reduce([np.isfinite(x) for x in V.values()]); r = {}
    for n, (a, b) in enumerate(BIN):
        w = M & (D > a) & (D <= b)
        for v, x in V.items():
            for p in praguri: f, q = x[w] >= p, o[w] >= p; r[v, n, p] = [int((f & q).sum()), int((~f & q).sum()), int((f & ~q).sum()), int((~f & ~q).sum()), float(x[w].sum())]
    return r


def ruleaza(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Q, Z = (q[k] for k in ("rate", "cls", "qv", "z")); P = rg.PSL; sh = R.shape[1:]; y0, x0 = P[0].start or 0, P[1].start or 0; de = lambda n: np.where(R[n] == 65535, np.nan, R[n] / 100.).astype(np.float32); zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan); cal = lambda n: np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool); GOL = [None]
    def plin(a, gol=np.nan): x = np.full((rg.GH, rg.GW), gol, np.float32); x[P] = a; return x
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(n); r = r if GOL[0] is None else np.where(GOL[0], np.nan, r); return plin(r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan))
    rg.NC_STEPS = 36; rg.load_comp = load_comp; z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC) + dt.timedelta(hours=1); zi = z0.date(); g = np.random.default_rng(int(zi.strftime("%Y%m%d"))); ins = rg.INSIDE; T = collections.defaultdict(lambda: np.zeros(5)); nr = collections.Counter()
    def prog(m, n):
        nc = rg.nowcast(m)
        if nc is None or not nc.get("fc"): return None
        r0 = load_comp(m); c_ = cal(n) if GOL[0] is None else cal(n) & ~GOL[0]; Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": plin(C[n], 0).astype(np.uint8), "Z": plin(np.where(np.isfinite(zv(n)) & np.isfinite(r0[P]), zv(n), -np.inf)), "qvalid": plin(c_, 0).astype(bool)}; nl = rg.nowcast_lag(nc, Cc)["fc"]
        return {L: nc["fc"][L // 5 - 1][P].copy() for L in TER}, {L: nl[L // 5 - 1][P].copy() for L in TER}, {L: tuple(np.asarray(nc["steps"][L // 5 - 1][k])[P] - o for k, o in ((0, y0), (1, x0))) for L in TER}
    for h in range(0, 21):
        e = z0 + dt.timedelta(hours=h); m = K(e); F = [K(e - k * D5) for k in (3, 2, 1, 0)]; nr["emiteri"] += 1
        if not all(k in KM for k in F): nr["fără istoric"] += 1; continue
        n = KM[m]; ok4 = np.logical_and.reduce([np.isfinite(de(KM[k])) & cal(KM[k]) for k in F]); c = alege_gol(np.where(cal(n), zv(n), np.nan), ok4, ins, g)
        if c is None: nr["fără loc pentru gol"] += 1; continue
        y, x = np.ogrid[:sh[0], :sh[1]]; disc = (y - c[0]) ** 2 + (x - c[1]) ** 2 <= RG * RG; GOL[0] = None
        try: a = prog(m, n); GOL[0] = disc; b = prog(m, n)
        except Exception as x_: nr["eroare " + repr(x_)[:60]] += 1; continue
        finally: GOL[0] = None
        if a is None or b is None: nr["fără deplasare"] += 1; continue
        nr["teste"] += 1
        for L in TER:
            t = K(e + dt.timedelta(minutes=L))
            if t not in KM: nr["fără adevăr"] += 1; continue
            o = np.where(cal(KM[t]), de(KM[t]), np.nan); oy, ox = a[2][L]; D = np.where(np.isfinite(oy) & np.isfinite(ox), np.hypot(oy - c[0], ox - c[1]) - RG, np.nan); D = np.nan_to_num(D, nan=-1.)
            for k, v in tabele(o, {"sprog": a[0][L], "sprog+gol": b[0][L], "lag": a[1][L], "lag+gol": b[1][L]}, D).items(): T[(L,) + k] += v
    json.dump({"zi": str(zi), "nr": nr, "T": [[list(k), v.tolist()] for k, v in T.items()]}, open("%s/gol_%s.json" % (ies, zi), "w")); S(zi, dict(nr))


def aduna(dos):
    """blocul statistic este ziua; intervale numai orientative. Efectul golului = cu gol − întreg; „net” = efectul la S-PROG minus efectul la extrapolare"""
    J = [json.load(open(p)) for p in sorted(glob.glob(dos + "/**/gol_*.json", recursive=True))]; S("zile", len(J), dict(sum((collections.Counter(j["nr"]) for j in J), collections.Counter()))); X = [{tuple(k): np.array(v) for k, v in j["T"]} for j in J]; g = np.random.default_rng(27)
    pod = lambda t: t[..., 0] / (t[..., 0] + t[..., 1]); csi = lambda t: t[..., 0] / (t[..., 0] + t[..., 1] + t[..., 2]); VAR = ("sprog", "sprog+gol", "lag", "lag+gol")
    for L in TER:
        for p in PR:
            for n, (a, b) in enumerate(BIN):
                A = {v: np.array([x.get((L, v, n, p), np.zeros(5)) for x in X]) for v in VAR}; t = {v: A[v].sum(0) for v in VAR}; ob = t["sprog"][:2].sum()
                if ob == 0: S("+%d ≥ %g | %d–%d km | nimic observat" % (L, p, a, b)); continue
                i = g.integers(0, len(X), (1000, len(X)))
                with np.errstate(all="ignore"): ef = {w: pod(A[w + "+gol"][i].sum(1)) - pod(A[w][i].sum(1)) for w in ("sprog", "lag")}; net = np.nanpercentile(ef["sprog"] - ef["lag"], [2.5, 97.5])
                S("+%d ≥ %g | %d–%d km de gol | observați %d |" % (L, p, a, b, ob), " | ".join("%s POD %.3f→%.3f CSI %.3f→%.3f FA %d→%d ploaie ×%.2f" % (w, pod(t[w]), pod(t[w + "+gol"]), csi(t[w]), csi(t[w + "+gol"]), t[w][2], t[w + "+gol"][2], t[w + "+gol"][4] / max(t[w][4], 1e-9)) for w in ("sprog", "lag")), "| net POD %+.3f [%+.3f, %+.3f]" % (pod(t["sprog+gol"]) - pod(t["sprog"]) - pod(t["lag+gol"]) + pod(t["lag"]), *net), "" if ob >= 500 else "| NECONCLUDENT, prea rar")


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
