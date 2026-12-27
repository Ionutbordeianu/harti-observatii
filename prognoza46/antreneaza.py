"""antreneaza.py TR IESIRE VARIANTA(A|B) SCHEMA(inainte|blocuri) BLOC [PRAG_MM] [FARA=grup,grup]. Antrenare pe calibrarea blocului, prag din predicții încrucișate, predicție pe bloc."""
import datetime as dt, glob, json, os, sys, time
import numpy as np
from algoritm import MARJA, TALG, Prognoza46, consens, prag
from comun import ZI0, ZI1, zile
_a = sys.argv if len(sys.argv) > 5 else [""] * 5 + ["0"]; TRD, IES, VAR, SCH, BL = _a[1], _a[2], _a[3], _a[4], int(_a[5]); MM = float(sys.argv[6]) if len(sys.argv) > 6 else 0.5; FARA = [x for x in (sys.argv[7] if len(sys.argv) > 7 else "").split(",") if x]
VAL0 = dt.date(2026, 10, 12); LUNG = 4


def fclim_cauzal(t, Y, BM, term):
    """factorul mediu observat / model brut, ca în producție (limite 0,2–1,5; inițial 0,6): din ore încheiate până la emitere, memoria înjumătățită la fiecare emitere"""
    R = np.nanmean(BM[:, :, :, 2], 1); n = len(t); num = np.zeros(n); den = np.zeros(n)
    for j in range(n):
        for l, L in enumerate(term):
            ok = np.isfinite(Y[j, l]) & np.isfinite(R[j, l])
            for k in np.where((t >= t[j] + L) & (t < t[j] + L + 36))[0]: w = 0.5 ** ((t[k] - t[j] - L) // 3); num[k] += w * Y[j, l][ok].sum(); den[k] += w * R[j, l][ok].sum()
    return np.where(den > 50, np.clip(num / np.maximum(den, 1e-9), 0.2, 1.5), 0.6)


def referinta(BM, fc, term, cal="Q"):
    """intensitatea referinței [emitere, termen, punct]: rularea nouă 1, cea veche 0,5"""
    a = np.exp(-np.asarray(term) * 60.0 / 180.0)[None, None, :, None] if cal == "Q" else 1.0; f = fc[:, None, None, None]; K = BM[:, :, :, 0] + BM[:, :, :, 1] * f; G = BM[:, :, :, 2] * f; C = a * K + (1 - a) * G
    w = np.array([1, .5] * 3)[None, :, None, None] * np.isfinite(C); s = w.sum(1); return np.where(s > 0, np.nansum(np.nan_to_num(C) * w, 1) / np.maximum(s, 1e-9), np.nan)


def incarca():
    P = sorted(glob.glob(f"{TRD}/**/tr_*.npz", recursive=True)); D = {k: [] for k in ("t", "Y", "X" + VAR, "BM")}
    for p in P:
        z = np.load(p)
        for k in D: D[k].append(z[k])
        assert not D["t"][:-1] or list(z["nume"]) == nume; nume, term, pla, plo = list(z["nume"]), list(z["term"]), z["pla"], z["plo"]
    D = {k: np.concatenate(v) for k, v in D.items()}; D["X"] = D.pop("X" + VAR); return D, nume, term, pla, plo


def main():
    os.makedirs(IES, exist_ok=True); t0 = time.time(); D, nume, term, pla, plo = incarca(); T = [dt.datetime.strptime(s, "%Y%m%d%H") for s in D["t"]]; to = np.array([(x - dt.datetime(2026, 9, 1)).total_seconds() / 3600 for x in T]); zi = np.array([x.toordinal() for x in T])
    il = [term.index(L) for L in TALG]; Y = D["Y"][:, :, 0]; fc = fclim_cauzal(to, Y, D["BM"], term); B = {c: referinta(D["BM"], fc, term, c) for c in "QK"}; brut = np.nanmean(D["BM"][:, :, :, 2], 1)
    X = D["X"]; cs = consens(X, nume, Y[:, il], to, MM); X = np.concatenate([X, cs.astype(np.float16)], -1); nume = nume + ["consens", "dezacord"]
    if FARA: k = [i for i, n in enumerate(nume) if n in ("consens", "ecou_km") or not any(n.startswith(f) for f in FARA)]; X = X[..., k]; nume = [nume[i] for i in k]
    if SCH == "inainte": z0 = VAL0 + dt.timedelta(days=LUNG * BL); z1 = min(z0 + dt.timedelta(days=LUNG - 1), ZI1); cal = zi < z0.toordinal() - 1
    else: z0 = ZI0 + dt.timedelta(days=LUNG * BL); z1 = min(z0 + dt.timedelta(days=LUNG - 1), ZI1); cal = (zi < z0.toordinal() - 1) | (zi > z1.toordinal() + 1)
    val = (zi >= z0.toordinal()) & (zi <= z1.toordinal()); assert not (cal & val).any(); assert SCH != "inainte" or zi[cal].max() < zi[val].min() - 1
    Ya, Ba = Y[:, il], B["Q"][:, il]; ok = np.isfinite(Ya) & np.isfinite(Ba); np_ = X.shape[2]
    rar = np.zeros(np_, bool); rar[::3] = True                         # antrenare pe o treime din puncte (dependența spațială le face redundante); evaluare pe toate
    ax = np.broadcast_to(np.arange(len(T))[:, None, None], ok.shape); al = np.broadcast_to(np.arange(3)[None, :, None], ok.shape)
    kt = ok & cal[:, None, None] & rar; Xt = X[kt].astype(np.float32); yt = Ya[kt] >= MM; bt = Ba[kt] >= MM; zt = zi[ax[kt]]; lt = al[kt]
    u = np.unique(zt); fold = {z: (i // 3) % 5 for i, z in enumerate(u)}; ft = np.array([fold[z] for z in zt]); po = np.full(yt.size, np.nan)   # blocuri de 3 zile
    for f in range(5):
        if (ft == f).any(): po[ft == f] = Prognoza46().fit(Xt[ft != f], yt[ft != f].astype(int), zt[ft != f], nume).p(Xt[ft == f])
    TH = []; TS = []; ct = Xt[:, nume.index("consens")]
    for l in range(3):
        k = lt == l; fa = int((bt[k] & ~yt[k]).sum()); TH.append(prag(po[k], yt[k], MARJA * fa)); kk = k & np.isfinite(ct); TS.append(prag(ct[kk], yt[kk], MARJA * fa))
    M = Prognoza46().fit(Xt, yt.astype(int), zt, nume); kv = ok & val[:, None, None]; Xv = X[kv].astype(np.float32); pv = M.p(Xv); lv = al[kv]; iv, pc = ax[kv], np.nonzero(kv)[2]; c = lambda A: A[:, il][kv].astype(np.float32)
    np.savez_compressed(f"{IES}/pr_{VAR}_{SCH}_{MM}_{'-'.join(x.strip('_') for x in FARA) or 'tot'}_{BL:02d}.npz", p=pv.astype(np.float32), da=pv >= np.array(TH)[lv], simplu=Xv[:, nume.index("consens")] >= np.array(TS)[lv], ref=c(B["Q"]), refK=c(B["K"]), brut=c(brut), y=Ya[kv].astype(np.float32), mx=D["Y"][:, :, 1][:, il][kv], ecou=Xv[:, nume.index("ecou_km")], L=np.array(TALG)[lv], t=D["t"][iv], pct=pc.astype(np.int16), praguri=np.array(TH), prag_simplu=np.array(TS))
    if BL == 0: np.savez_compressed(f"{IES}/alte_{VAR}_{SCH}_{MM}.npz", t=D["t"], Y=Y.astype(np.float16), Q=B["Q"].astype(np.float16), K=B["K"].astype(np.float16), fclim=fc, pla=pla, plo=plo, term=term)
    # fără scoruri de validare aici: numai calibrarea
    r = [(int((bt[lt == l] & yt[lt == l]).sum()), int((bt[lt == l] & ~yt[lt == l]).sum()), int(((po >= TH[l]) & (lt == l) & yt).sum()), int(((po >= TH[l]) & (lt == l) & ~yt).sum()), int(yt[lt == l].sum())) for l in range(3)]
    print("AN|", VAR, SCH, MM, FARA, "bloc", BL, z0, z1, "calibrare", u.size, "zile", yt.size, "rânduri; prag", np.round(TH, 4).tolist(), "calibrare încrucișată [ref lovituri, ref alarme, nou lovituri, nou alarme, ploi]", r, "ramuri", list(M.R), "fclim %.2f–%.2f" % (fc.min(), fc.max()), "%.0f s" % (time.time() - t0), flush=True)
    if BL == (7 if SCH == "inainte" else 0):
        g = M.G[0].m.coef_[0]; print("AN| logistic, cele mai mari ponderi:", sorted([(round(float(a), 2), (nume + ["lipsă"] * len(M.G[0].ind) + ["consens×" + n for n in nume])[i]) for i, a in enumerate(g)], key=lambda q: -abs(q[0]))[:25], flush=True)


if __name__ == "__main__": main()
