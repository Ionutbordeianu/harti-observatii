"""CI-Guard: definiția obiectivă a unei celule convective noi, pe compozitele de 5 minute (1 km), și tabelul ei pe cutii. PROTOCOL_CI.md, secțiunile 3 și 4; scris înaintea oricărui scor.
   python initiere.py ruleaza FISIER_r_B.npz IESIRE [FISIERUL_ZILEI_URMATOARE] | aduna DOSAR
   NAȘTERE la momentul t0: (1) o arie de cel puțin 10 km² cu ≥ 35 dBZ; (2) niciun pixel ≥ 35 dBZ la cel mult 15 km în cele 10 minute dinainte și la cel mult 5 km în cele 30 de minute dinainte; (3) ACEEAȘI celulă persistă în următoarele două cadre:
   urmașul ei (arie ≥ 10 km², marginile la cel mult 6 km într-un cadru) se alege unu la unu, față de toate celulele cadrului; dacă și altă celulă ajunge în același urmaș și nu are altul al ei, este contopire, oricare ar fi cea aleasă. O despărțire se urmărește
   pe partea cu suprapunerea cea mai mare. Distanța dintre margini nu este viteza celulei: dacă centrul sare peste 10 km într-un cadru (120 km/h), asocierea este „deplasare neverosimilă”, deci nesigură. Pragul și (2) urmează Colbert și colab. (2019); aria și (3) sunt alegerea noastră.
   SIGURĂ numai dacă în fiecare din cele 6 cadre dinainte este măsurat ≥ 90 % atât din vecinătatea de 15 km, cât și din cea de 5 km a ÎNTREGII celule (nu a centrului), iar în cele două de după ≥ 90 % din vecinătatea de 10 km a URMAȘULUI din cadrul acela, nu a celulei inițiale (B47-8a); fără urmaș, a ultimei celule urmărite. Ce iese din grilă este nemăsurat. Altfel „nesigură”, cu motivul.
   CLASA se dă fiecărei cutii de 20 × 20 km, la fiecare emitere și termen, numai din datele emiterii și din termenul nominal (mijlocul ferestrei, L − 15), niciodată din locul sau ora nașterii. În jurul locului de unde vine aerul (raza 10 km + 18 km/h × L):
     adusa        exista deja ≥ 35 dBZ         intensificare   exista ecou ≥ 0,1 mm/h, dar sub 35 dBZ         noua   niciun ecou ≥ 0,1 mm/h         necunoscut   sub 90 % măsurat
   ADEVĂRUL „fără naștere” al unei cutii cere, pentru toate cadrele ferestrei, istoricul de 6 cadre și cele 2 de după, măsurate ≥ 90 % pe cutie și pe 15 km în jurul ei; altfel „nemăsurat”, nu negativ.
   Emiterile fără deplasare rămân în tabel, socotite pe loc și numărate separat: ele sunt mai ales zilele fără ecou."""
import collections, datetime as dt, glob, json, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scipy.ndimage import distance_transform_edt, label, uniform_filter
from scipy.signal import fftconvolve
UTC = dt.timezone.utc; S = lambda *a: print("CI|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); TER = (30, 60, 90, 120, 150, 180); CLASE = ("noua", "intensificare", "adusa", "necunoscut"); PRAG, ARIE = 35., 10; raza = lambda L: 10. + 18. * L / 60
def disc(r): y, x = np.ogrid[-r:r + 1, -r:r + 1]; return y * y + x * x <= r * r
def arii(m): L, n = label(m, np.ones((3, 3))); s = np.bincount(L.ravel()); s[0] = 0; return L, [k for k in range(1, n + 1) if s[k] >= ARIE]
def departe(m): return distance_transform_edt(~m) if m.any() else np.full(m.shape, 1e9)


def acoperit(v, R): n = int(R); y, x = np.ogrid[-n:n + 1, -n:n + 1]; d = (y * y + x * x <= R * R).astype(np.float32); return np.round(fftconvolve(v.astype(np.float32), d, mode="same")) / d.sum()      # ca regim.py: în afara grilei = nemăsurat


def urmasi(A, B, dmax=6.):
    """asocierea unu la unu între ariile a două cadre: {a: b}, și {a: [candidații ei]}. Întâi suprapunerea cea mai mare, apoi marginile cele mai apropiate"""
    (La, ka), (Lb, kb) = A, B; P, C = [], {a: [] for a in ka}
    if not kb: return {}, C
    db = {b: departe(Lb == b) for b in kb}
    for a in ka:
        m = La == a
        for b in kb:
            d = float(db[b][m].min())
            if d <= dmax: P.append((-int((m & (Lb == b)).sum()), d, a, b)); C[a].append(b)
    r = {}                                                   # la egalitate decid distanța, apoi numărul de ordine; ambiguitatea o marchează nasteri()
    for _, _, a, b in sorted(P):
        if a not in r and b not in r.values(): r[a] = b
    return r, C


def nasteri(cadre, k, motive=False):
    """cadre(j) = (z în dBZ cu NaN unde nu este ecou, măsurat: bool) sau None; k = indicele cadrului judecat. Întoarce [(rând, coloană, km², sigur)], cu motivul nesiguranței dacă se cere"""
    C = {j: cadre(k + j) for j in range(-6, 3)}
    if C[0] is None: return []
    tare = lambda j: np.nan_to_num(C[j][0], nan=-99.) >= PRAG; L, B = A0 = arii(tare(0)); O = []
    if not B: return O
    ist = [j for j in range(-6, 0) if C[j] is not None]; d10 = [departe(tare(j)) for j in ist if j >= -2]; d30 = [departe(tare(j)) for j in ist]; N = [b for b in B if not (any(d[L == b].min() <= 15 for d in d10) or any(d[L == b].min() <= 5 for d in d30))]
    if not N: return O
    A = {0: A0, **{j: arii(tare(j)) for j in (1, 2) if C[j] is not None}}; U = {j: urmasi(A[j], A[j + 1]) for j in (0, 1) if j in A and j + 1 in A}
    for b in N:
        y, x = np.where(L == b); e = 16; y0, x0 = y.min() - e, x.min() - e; h, l = y.max() + e + 1 - y0, x.max() + e + 1 - x0
        def acop_ob(j, ob, r):                               # acoperirea în jurul oricărui obiect al grilei, cu ce iese din grilă nemăsurat
            y1, x1 = np.where(ob); g = int(r) + 1; a0, b0 = y1.min() - g, x1.min() - g; H_, W_ = y1.max() + g + 1 - a0, x1.max() + g + 1 - b0; Q = np.zeros((H_, W_), bool); Q[y1 - a0, x1 - b0] = True; D_ = departe(Q); v = np.zeros((H_, W_), bool); a_, b_ = np.arange(a0, a0 + H_), np.arange(b0, b0 + W_); p, q_ = (a_ >= 0) & (a_ < ob.shape[0]), (b_ >= 0) & (b_ < ob.shape[1]); v[np.ix_(p, q_)] = C[j][1][np.ix_(a_[p], b_[q_])]; return v[D_ <= r].mean()
        M = np.zeros((h, l), bool); M[y - y0, x - x0] = True; D = departe(M); ys, xs = np.arange(y0, y0 + h), np.arange(x0, x0 + l); iy, ix = (ys >= 0) & (ys < L.shape[0]), (xs >= 0) & (xs < L.shape[1])
        def acop(j, r): v = np.zeros((h, l), bool); v[np.ix_(iy, ix)] = C[j][1][np.ix_(ys[iy], xs[ix])]; return v[D <= r].mean()
        mo = []; q = b
        if len(ist) < 6: mo.append("cadru lipsă înainte")
        if any(min(acop(j, 15), acop(j, 5)) < .9 for j in ist): mo.append("nemăsurat înainte")
        cade = False
        for j in (1, 2):
            if j not in A: mo.append("cadru lipsă după"); break
            r, cd = U[j - 1]; ob = A[j - 1][0] == q; masurat = acop_ob(j, A[j][0] == r[q] if q in r else ob, 10) >= .9
            if not masurat: mo.append("nemăsurat după")
            if q in r:
                if any(r[q] in cd[x] and x not in r for x in cd if x != q): mo.append("contopire")
                if np.hypot(*(np.mean(np.where(A[j][0] == r[q]), 1) - np.mean(np.where(ob), 1))) > 10: mo.append("deplasare neverosimilă")
                q = r[q]; continue
            if cd[q]: mo.append("contopire")
            elif masurat: cade = True
            break
        if cade: continue
        o = int(round(y.mean())), int(round(x.mean())), len(y), not mo; O.append(o + ("; ".join(dict.fromkeys(mo)),) if motive else o)
    return O


def clase(rate, z, L, oy, ox):
    """clasa la termenul L pentru multe origini deodată (oy, ox = tablouri, în indicii grilei emiterii); → coduri 0 noua, 1 intensificare, 2 adusa, 3 necunoscut"""
    H, W = rate.shape; oy, ox = np.atleast_1d(np.asarray(oy, float)), np.atleast_1d(np.asarray(ox, float)); R = raza(L); bun = np.isfinite(oy) & np.isfinite(ox); i, j = (np.where(bun, np.round(np.where(bun, o, 0)), -1).astype(int) for o in (oy, ox)); inauntru = bun & (i >= 0) & (i < H) & (j >= 0) & (j < W); i, j = np.where(inauntru, i, 0), np.where(inauntru, j, 0)
    r = np.full(oy.shape, 3, np.uint8); m = inauntru & (acoperit(np.isfinite(rate), R)[i, j] >= .9); t = departe(np.nan_to_num(z, nan=-99.) >= PRAG)[i, j] <= R; e = departe(np.nan_to_num(rate) >= .1)[i, j] <= R; r[m] = np.where(t, 2, np.where(e, 1, 0))[m]; return r
def clasa(rate, z, L, oy, ox): return CLASE[int(clase(rate, z, L, [oy], [ox])[0])]


def tara(la, lo, inele):
    m = np.zeros(la.shape, bool)
    for I in inele:
        P = np.asarray(I, float)[:, :2]; q = np.zeros(la.shape, bool)
        for (x1, y1), (x2, y2) in zip(P, np.roll(P, -1, 0)):
            if y1 != y2: q ^= ((y1 > la) != (y2 > la)) & (lo < (x2 - x1) * (la - y1) / (y2 - y1) + x1)
        m |= q
    return m


def ancora(f, cadre):
    """05:00 UTC a zilei din NUMELE fișierului (r_B_AAAA-LL-ZZ.npz), nu primul cadru găsit: un prim cadru lipsă nu mută emiterile (B47-8b). Un cadru în afara celor 25 de ore ale zilei arată că fișierul este altul: eroare"""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})\.npz$", os.path.basename(f))
    if not m: raise ValueError("numele fișierului nu are data: " + f)
    z0 = dt.datetime(*map(int, m.groups()), 5, tzinfo=UTC); C = sorted(str(k) for k in cadre)
    if C and not (K(z0) <= C[0] and C[-1] <= K(z0 + dt.timedelta(hours=25))): raise ValueError("cadre din altă zi în " + f)
    return z0


def lipite(q, u):
    """cadrele zilei, urmate de cele ale zilei următoare care lipsesc din ea: ferestrele de la capătul zilei au astfel adevăr"""
    X = {k: q[k] for k in ("cadre", "rate", "cls", "z", "qv")}
    if u is None: return X
    are = {str(k) for k in X["cadre"]}; n = [i for i, k in enumerate(u["cadre"]) if str(k) not in are and str(k) > max(are)][:40]; return {k: np.concatenate([X[k], u[k][n]]) for k in X} if n else X


def ruleaza(f, ies, urm=None, la_emitere=None):
    """la_emitere(dict): chemată la fiecare emitere, cu prognoza motorului și cutiile, ca alte evaluări să folosească exact aceeași emitere, aceleași nașteri și același adevăr"""
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg; from romania_contur import INELE
    q0 = np.load(f); z0 = ancora(f, q0["cadre"]); q = lipite(q0, np.load(urm) if urm and os.path.exists(urm) else None); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Z, Q = (q[k] for k in ("rate", "cls", "z", "qv")); sh = R.shape[1:]; cal = lambda n: np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool); P = rg.PSL; la, lo = rg.GLAT[P], rg.GLON[P]; y0, x0 = P[0].start or 0, P[1].start or 0; de = lambda n: np.where(R[n] == 65535, np.nan, R[n] / 100.).astype(np.float32); zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan)
    gl = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); ro = tara(la, lo, INELE); DOM = {"400 km": rg.INSIDE, "Galați 100 km": gl <= 100, "Galați 60 km": gl <= 60, "România": ro & rg.INSIDE}
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(n); x = np.full((rg.GH, rg.GW), np.nan, np.float32); x[P] = r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan); return x
    rg.NC_STEPS = 36; rg.load_comp = load_comp; zi = (z0 + dt.timedelta(hours=1)).date(); t_ = lambda k: K(z0 + k * D5); memo = {}
    def cadre(k):
        if k not in memo: m = t_(k); memo[k] = (np.where(cal(KM[m]), zv(KM[m]), np.nan), np.isfinite(de(KM[m])) & cal(KM[m])) if m in KM else None; [memo.pop(j) for j in list(memo) if j < k - 12]
        return memo[k]
    EV = [(k,) + e for k in range(12, 300 + 37) for e in nasteri(cadre, k, True)]; O = []; C20 = 20; ny, nx = sh[0] // C20, sh[1] // C20; cy, cx = (np.mgrid[:ny, :nx] * C20 + C20 // 2).reshape(2, -1); DC = {d: m[cy, cx] for d, m in DOM.items()}; foc = cy[DC["400 km"]] // C20 * nx + cx[DC["400 km"]] // C20; nc_ = len(foc); poz = np.full(ny * nx, -1); poz[foc] = np.arange(nc_)
    for k, i, j, km2, sigur, mo in EV:
        D = [d for d, m in DOM.items() if m[i, j]]
        if D: O.append({"k": k, "t": K(z0 + k * D5), "lat": round(float(la[i, j]), 3), "lon": round(float(lo[i, j]), 3), "km2": km2, "sigur": bool(sigur), "motiv": mo, "dom": D, "cutie": int(poz[i // C20 * nx + j // C20]) if i // C20 < ny and j // C20 < nx else -1})
    # tabelul: emitere × termen × cutie. Intrările vin numai din emitere; nașterile se pun după aceea, ca adevăr
    EM = [k for k in range(12, 25 * 12, 6) if t_(k) in KM]; X = np.full((len(EM), len(TER), nc_), 3, np.uint8); Y = np.full(X.shape, 3, np.uint8); mers = np.zeros(len(EM), np.uint8); Bz = np.zeros((len(EM), nc_), bool); y9, x9 = cy[foc], cx[foc]; pe = lambda A: A[:ny * C20, :nx * C20].reshape(ny, C20, nx, C20).transpose(0, 2, 1, 3).reshape(ny * nx, -1)[foc]; mas = {}
    def masurat(k):
        if k not in mas:                                     # cutia și 15 km în jurul ei; în afara grilei = nemăsurat
            m = t_(k); V = (cal(KM[m]) & np.isfinite(de(KM[m]))).astype(np.float32) if m in KM else None
            mas[k] = None if V is None else (pe(V).mean(1) >= .9) & ((uniform_filter(V, 51, mode="constant")[y9, x9]) >= .9)
        return mas[k]
    for a, k in enumerate(EM):
        n = KM[t_(k)]; r, z = np.where(cal(n), de(n), np.nan), np.where(cal(n), zv(n), np.nan); Bz[a] = (np.nan_to_num(pe(z), nan=-99.) >= PRAG).any(1)
        try: nc = rg.nowcast(t_(k))
        except Exception as e: nc = None; S(zi, t_(k), "nowcast:", repr(e)[:100])
        s = None if nc is None or not nc.get("mot") else (nc.get("steps") or rg.sl_steps(nc["mot"], 36)); mers[a] = s is not None
        for b, L in enumerate(TER):
            l = (L - 15) // 5; o = (y9, x9) if s is None else tuple(np.asarray(s[l - 1][c])[P][y9, x9].astype(float) - (y0, x0)[c] for c in (0, 1)); X[a, b] = clase(r, z, L, *o)
            F = range(k + L // 5 - 5, k + L // 5 + 1)
            q = [masurat(f) for f in range(F[0] - 6, F[-1] + 3)]; Y[a, b] = np.where(np.all(q, 0), 0, 3) if all(x is not None for x in q) else 3
            for o in O:
                if o["cutie"] >= 0 and o["k"] in F: Y[a, b, o["cutie"]] = 1 if o["sigur"] or Y[a, b, o["cutie"]] == 1 else 2
        if la_emitere: la_emitere(dict(k=k, a=a, m=t_(k), n=n, nc=nc, pasi=s, rate=r, z=z, KM=KM, R=R, C=C, de=de, zv=zv, cal=cal, load_comp=load_comp, z0=z0, y0=y0, x0=x0, EV=EV, X=X[a], Y=Y[a], tare=Bz[a], pe=pe, DOM=DOM, DC={d: DC[d][DC["400 km"]] for d in DOM}, cadre=cadre))
        del nc, s
    O = [o for o in O if 12 <= o["k"] < 300]; [o.pop("k") for o in O]; ap = {d: [int(sum((np.nan_to_num(zv(KM[t_(k)]), nan=-99.) >= PRAG)[m & cal(KM[t_(k)])].any() for k in range(12, 300) if t_(k) in KM)), round(float(np.mean([(cal(KM[t_(k)]) & np.isfinite(de(KM[t_(k)])))[m].mean() for k in range(12, 300, 12) if t_(k) in KM] or [0])), 3)] for d, m in DOM.items()}; json.dump({"cadre cu ≥ 35 dBZ, acoperire": ap, "cadre": sum(t_(k) in KM for k in range(12, 300)), "cu ziua următoare": len(KM) > 301}, open("%s/zi_%s.json" % (ies, zi), "w")); np.savez_compressed("%s/cutii_%s.npz" % (ies, zi), clasa=X, adevar=Y, deplasare=mers, tare=Bz, emiteri=np.array([t_(k) for k in EM]), lat=la[y9, x9], lon=lo[y9, x9], **{"dom_%d" % i: DC[d][DC["400 km"]] for i, d in enumerate(DOM)}, domenii=np.array(list(DOM)))
    json.dump(O, open("%s/ci_%s.json" % (ies, zi), "w")); S(zi, "nașteri în cercul de 400 km:", len(O), "sigure", sum(o["sigur"] for o in O), "| pe domenii:", {d: sum(d in o["dom"] and o["sigur"] for o in O) for d in DOM}, "| motive:", dict(collections.Counter(o["motiv"] for o in O if not o["sigur"])), "| emiteri", len(EM), "fără deplasare", int((mers == 0).sum()))


def aduna(dos):
    P = {os.path.basename(p)[3:-5]: json.load(open(p)) for p in sorted(glob.glob(dos + "/**/ci_*.json", recursive=True))}; T = {os.path.basename(p)[6:-4]: np.load(p) for p in sorted(glob.glob(dos + "/**/cutii_*.npz", recursive=True))}; ZZ = {os.path.basename(p)[3:-5]: json.load(open(p)) for p in sorted(glob.glob(dos + "/**/zi_*.json", recursive=True))}; S("zile", len(P), "tabele", len(T), "| fără ziua următoare lipită:", [z for z, v in ZZ.items() if not v["cu ziua următoare"]], "| cadre lipsă:", {z: 288 - v["cadre"] for z, v in ZZ.items() if v["cadre"] < 288}); D = ("400 km", "România", "Galați 100 km", "Galați 60 km")
    for d in D:
        X = {z: [o for o in v if d in o["dom"]] for z, v in P.items()}; S("=====", d, "nașteri sigure", sum(o["sigur"] for v in X.values() for o in v), "nesigure", sum(not o["sigur"] for v in X.values() for o in v), dict(collections.Counter(o["motiv"] for v in X.values() for o in v if not o["sigur"])), "| zile cu cel puțin una:", sum(any(o["sigur"] for o in v) for v in X.values()))
        S("   pe zile:", {z: sum(o["sigur"] for o in v) for z, v in X.items()}); A = {z: v["cadre cu ≥ 35 dBZ, acoperire"][d] for z, v in ZZ.items()}
        S("   zile fără niciun ecou ≥ 35 dBZ:", sum(a[0] == 0 for a in A.values()), "| zile cu acoperire sub 90 %:", [z for z, a in A.items() if a[1] < .9], "| acoperirea medie", round(float(np.mean([a[1] for a in A.values()])), 3) if A else "–")
        for b, L in enumerate(TER):
            c = collections.Counter(); zile = set(); fd = 0
            for z, q in T.items():
                m = q["dom_%d" % list(q["domenii"]).index(d)]; x, y, tare = q["clasa"][:, b][:, m], q["adevar"][:, b][:, m], q["tare"][:, m]
                for i, n in enumerate(CLASE):
                    for j, a in enumerate(("fara", "naștere", "nesigură", "nemăsurat")): c[n, a] += int(((x == i) & (y == j) & ~tare).sum())
                c["exclus", "≥ 35 dBZ în cutie"] += int((tare & (y != 3)).sum()); e = ((x == 0) & (y == 1) & ~tare); e.any() and zile.add(z); fd += int(e[q["deplasare"] == 0].sum())
            S("   +%d, cutii × emiteri:" % L, {n: "nașteri %d din %d, nesigure %d, nemăsurate %d" % (c[n, "naștere"], c[n, "naștere"] + c[n, "fara"], c[n, "nesigură"], c[n, "nemăsurat"]) for n in CLASE}, "cu ≥ 35 dBZ la emitere:", c["exclus", "≥ 35 dBZ în cutie"], "| zile cu naștere în clasa nouă:", len(zile), "| dintre ele, fără deplasare:", fd)


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
