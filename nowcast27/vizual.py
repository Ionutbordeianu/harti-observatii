"""Comparația experimentală 0–3 h, refăcută după reauditul 8234746144: extrapolarea paginii și candidatul ÎNGHEȚAT exact (candidat.py, aceeași funcție ca în banc), pe aceleași emiteri. Candidatul este NEADMIS; nimic nu se reglează aici.
   python vizual.py vara FISIER_r_B.npz IESIRE | aduna DOSAR [DOSARUL_RUNDEI_5] | iarna DOSAR IESIRE
   VARA (cele 13 zile de calibrare, iulie–august 2026): RECONSTRUCȚIE. „Operațional” = metoda paginii 0–3 h (nowcast_lag, neschimbată) rulată pe compozitele refăcute din volumele ANM arhivate, fără polarimetrie. Adevărul: aceleași compozite, la valabilitate.
   IARNA (29–30.12.2026): fișierul REAL publicat de portal, +30 … +480 min, față de compozitele A. Candidatul nu există acolo.
   Harta și scorurile clasice: 2 km, câmpul înghețat. Structura: 1 km, același candidat desfășurat (candidat.inghetat1). Celule = arii de ≥ 5 mm/h și ≥ 10 km².
   Inițierea: fiecare naștere se judecă la timpul EFECTIV de la emitere până la ea, din 5 în 5 minute; emiterile fără deplasare sau fără prognoză rămân, numărate separat. Alarmele false se numără pe cutiile negative măsurate (PROTOCOL_CI, secțiunea 4)."""
import base64, collections, datetime as dt, glob, hashlib, io, json, os, pickle, sys
import numpy as np
from scipy.ndimage import binary_dilation, uniform_filter
import evaluator as ev, initiere as ini; from candidat import d2, origine2, inghetat2, inghetat1; from scipy.ndimage import distance_transform_edt, label
UTC = dt.timezone.utc; S = lambda *a: print("VZ|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); TER = (30, 60, 120, 180); PR = (.5, 2., 5.); SC = (1, 5, 11, 21); PRAGURI = (.1, .5, 1, 2, 5, 10, 20, 50); NUME = {"op": "operațional", "pro": "candidat"}
def cod(a): return np.where(np.isfinite(a), np.digitize(np.nan_to_num(a), PRAGURI), 15).astype(np.uint8)      # 0 = sub 0,1; 1 … 8 = clasele; 15 = nemăsurat


SC1 = (1, 3, 5, 11, 21, 41); PC, AC = 5., 10; TOATE = (30, 60, 90, 120, 150, 180)


def descrie(f, o, D, sc=SC, w=11):
    """numărătorile unei perechi pe domeniul D. f NaN = nu a emis nimic: ploaia de acolo este ratată, iar pixelii se numără separat. Sume, ca să se adune pe cazuri. „fin” = energia abaterii log10(rata) de la media pe w pixeli: o măsură relativă, nu „procent de structură”"""
    M = D & np.isfinite(o); r = {"px": int(M.sum())}; are = np.isfinite(f); F, O = np.where(are, f, 0.), np.nan_to_num(o); r["fara_emisie"] = int((M & ~are).sum()); r["ratat_neemis"] = int((M & ~are & (O >= 2)).sum()); r["suma"] = [float(F[M].sum()), float(O[M].sum())]
    for p in PR: a, b = (F >= p) & M, (O >= p) & M; r["t%g" % p] = [int((a & b).sum()), int((~a & b).sum()), int((a & ~b).sum())]
    r["fss"] = [list(ev.fss(F, O, M, 2., n)) for n in sc]; q = lambda x: float(np.percentile(x, 99)) if len(x) >= 25 else None; r["p99"] = [q(F[M][F[M] >= .5]), q(O[M][O[M] >= .5])]
    c = lambda X: np.log10(np.maximum(np.where(M, X, 0), .1)); I = M & (uniform_filter(M.astype(float), w, mode="constant") > .999); h = lambda X: float(((c(X) - uniform_filter(c(X), w, mode="nearest")) ** 2)[I].sum()); r["fin"] = [h(F), h(O)]      # fără marginile măștii
    return r


def arii(x, M): L, n = label((np.nan_to_num(x, nan=-1.) >= PC) & M, np.ones((3, 3))); s = np.bincount(L.ravel(), minlength=n + 1); bun = np.r_[False, s[1:] >= AC]; return np.where(bun[L], np.cumsum(bun)[L], 0), int(bun.sum())
def centre(L, n, x):
    """(rând, coloană, aria, maximul, media) pentru fiecare celulă 1 … n"""
    if not n: return np.zeros((0, 5))
    y, k = np.where(L > 0); q = L[y, k] - 1; v = x[y, k]; a = np.bincount(q, minlength=n).astype(float); m = np.full(n, -1.); np.maximum.at(m, q, v); return np.stack([np.bincount(q, y, n) / a, np.bincount(q, k, n) / a, a, m, np.bincount(q, v, n) / a], 1)


def celule(f, o, M, dmax=20., raport=.25, tot=False):
    """potrivire unu la unu a celulelor prognozate cu cele observate, la aceeași oră: centrele la cel mult dmax km (distanță euclidiană), aria mică ≥ raport din cea mare; întâi cele mai apropiate; tot=True: potrivirea globală, cu număr maxim de perechi și apoi distanță totală minimă. → sume: [n obs, n prog, perechi, Σ dy, Σ dx, Σ d, Σ log2 arie, Σ log2 maxim, Σ log2 medie, …]"""
    Lo, no = arii(o, M); Lf, nf = arii(np.where(np.isfinite(f), f, 0), M); A, B = centre(Lo, no, np.nan_to_num(o)), centre(Lf, nf, np.nan_to_num(f)); r = np.zeros(9); r[:2] = no, nf
    if no and nf:
        d = np.hypot(A[:, None, 0] - B[None, :, 0], A[:, None, 1] - B[None, :, 1]); q = np.minimum(A[:, None, 2], B[None, :, 2]) / np.maximum(A[:, None, 2], B[None, :, 2]); bun = (d <= dmax) & (q >= raport); i, j = np.where(bun); la, lb = set(), set()
        if tot: from scipy.optimize import linear_sum_assignment as lsa; i, j = lsa(np.where(bun, d, 1e6)); w = bun[i, j]; i, j = i[w], j[w]
        for k in np.argsort(d[i, j], kind="stable"):
            a, b = i[k], j[k]
            if a in la or b in lb: continue
            la.add(a); lb.add(b); r[2:] += [1, B[b, 0] - A[a, 0], B[b, 1] - A[a, 1], d[a, b], *np.log2(B[b, 2:] / A[a, 2:])]
    return r.tolist()


DISC3 = [(a, b) for a in range(-3, 4) for b in range(-3, 4) if a * a + b * b <= 9]
def evolutie(S_, M, toate=False):
    """viața celulelor dintr-o succesiune de câmpuri la 5 minute. Legătura a → b: marginile la cel mult 3 km; toate=True ia TOATE perechile de celule, altfel numai celula cea mai apropiată de fiecare pixel (poate pierde un al doilea părinte). → [cadre, celule, despărțiri, contopiri, apariții, dispariții, legături unice, Σ viteză km/h, Σ vy, Σ vx, Σ log2 maxim]. O apariție sau dispariție la marginea domeniului se numără la fel la toate variantele"""
    r = np.zeros(11); v = None
    for x in S_:
        if x is None: v = None; continue
        L, n = arii(x, M); c = centre(L, n, np.nan_to_num(x)); r[0] += 1; r[1] += n
        if v is not None:
            L0, n0, c0 = v; pr = np.zeros((0, 2), int)
            if n0 and n and toate:
                y, k = np.where(L > 0); w = L[y, k]; Q = np.pad(L0, 3); X = [np.stack([Q[y + 3 + a, k + 3 + b], w], 1) for a, b in DISC3]; X = np.concatenate(X); pr = np.unique(X[X[:, 0] > 0], axis=0)
            elif n0 and n: d, ix = distance_transform_edt(L0 == 0, return_indices=True); m = (L > 0) & (d <= 3); pr = np.unique(np.stack([L0[ix[0][m], ix[1][m]], L[m]], 1), axis=0)
            cop, par = np.bincount(pr[:, 0], minlength=n0 + 1) if len(pr) else np.zeros(n0 + 1, int), np.bincount(pr[:, 1], minlength=n + 1) if len(pr) else np.zeros(n + 1, int); r[2] += (cop > 1).sum(); r[3] += (par > 1).sum(); r[4] += (par[1:] == 0).sum(); r[5] += (cop[1:] == 0).sum()
            for a, b in pr:
                if cop[a] == 1 and par[b] == 1: w = (c[b - 1, :2] - c0[a - 1, :2]) * 12; r[6:] += [1, np.hypot(*w), w[0], w[1], np.log2(c[b - 1, 3] / c0[a - 1, 3])]
        v = L, n, c
    return r.tolist()


def aduna_d(L):
    r = {}
    for x in L:
        for k, v in x.items():
            if k == "p99": r.setdefault(k, []).append(v)
            else: r[k] = (np.asarray(v, float) + r[k]) if k in r else np.asarray(v, float)
    return r


def rand(r):
    d = lambda a, b: round(float(a / b), 3) if b else None; o = {"px": int(r["px"]), "fara_emisie": int(r["fara_emisie"]), "ratat_neemis": int(r["ratat_neemis"]), "cantitate": d(*r["suma"]), "fin": d(*r["fin"]), "fss": [d(b - a, b) for a, b in r["fss"]]}
    for p in PR: h, m, f = r["t%g" % p]; o["%g" % p] = {"H": int(h), "M": int(m), "F": int(f), "POD": d(h, h + m), "FAR": d(f, h + f), "CSI": d(h, h + m + f), "BIAS": d(h + f, h + m)}
    return o


def vara(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg, shutil; from regim import Regim; from romania_contur import INELE
    P = rg.PSL; la, lo = rg.GLAT[P], rg.GLON[P]; tr = ini.tara(la, lo, INELE); g = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); D1 = {"România": tr & rg.INSIDE, "Galați 100 km": g <= 100, "Galați 60 km": g <= 60}; DO = {k: d2(v.astype(np.float32)) >= .5 for k, v in D1.items()}; par = lambda a: a[:a.shape[0] // 2 * 2, :a.shape[1] // 2 * 2]; D1p = {k: par(v) for k, v in D1.items()}
    ro = d2(rg.INSIDE.astype(np.float32)) == 1; gk = np.hypot((d2(la) - 45.43) * 110.57, (d2(lo) - 28.05) * 78.2); DB = {"Romania": ro & (d2(tr.astype(np.float32)) >= .5), "Galati": ro & (gk <= 100), "Galati 60 km": ro & (gk <= 60)}      # măștile rundei 5, numai pentru proba de identitate
    y, x = np.where(g <= 160); ZG = np.s_[y.min():y.max() + 1, x.min():x.max() + 1]; MG = (g <= 150)[ZG]; ST, S1, CE, CG, EVO, EVG, NA, CT, ID, CD = [], [], [], [], [], [], [], [], {}, {}; nr = collections.Counter(); amp = hashlib.sha256()
    def scoruri(m, e, acum, ad, l1, al, L2_, pr1):
        """aceleași 42 de emiteri ca în bancul rundei 5, și cele fără cadru la emitere: acolo nu există prognoză, deci ploaia este ratată"""
        CD[m] = {"acum": acum}
        for L in TOATE:
            o1 = ad(K(e + dt.timedelta(minutes=L)))
            if o1 is None: continue
            o = d2(o1); j = L // 5; gol = np.full(o.shape, np.nan); a2 = gol if l1 is None else d2(l1(j)); b2 = gol if l1 is None else (al(j), L2_[j])[1]; amp.update(np.nan_to_num(b2, nan=-1.).astype(np.float32).tobytes())
            for d, M in DB.items():
                w = M & np.isfinite(o)
                if np.isfinite(o)[M].mean() < .5: continue
                for v, c in (("lag", a2), ("inghetat", b2)):
                    for p in PR: c_ = np.where(np.isfinite(c), c, -1.) >= p; o_ = np.nan_to_num(o, nan=-1.) >= p; i = "%s|%d|%s|%g" % (d, L, v, p); ID[i] = (np.array(ID.get(i, [0] * 4)) + [(w & c_ & o_).sum(), (w & ~c_ & o_).sum(), (w & c_ & ~o_).sum(), (w & ~c_ & ~o_).sum()]).tolist()
            if L not in TER: continue
            CD[m]["o%d" % L] = cod(o); a1, b1 = (np.full(par(o1).shape, np.nan),) * 2 if l1 is None else (par(l1(j)), pr1(j))
            for v, c, c1 in (("op", a2, a1), ("pro", b2, b1)):
                CD[m]["%s%d" % (v, L)] = cod(c)
                for d, M in DO.items():
                    if (np.isfinite(o) & M).sum() < .5 * M.sum(): continue
                    ST.append([m, L, v, d, descrie(c, o, M)]); S1.append([m, L, v, d, descrie(c1, par(o1), D1p[d], SC1, 21)]); CE.append([m, L, v, d, celule(c1, par(o1), D1p[d] & np.isfinite(par(o1)))]); CG.append([m, L, v, d, celule(c1, par(o1), D1p[d] & np.isfinite(par(o1)), tot=True)])
    ctx = {}
    def la_emitere(q):
        m, k, n, nc, KM = q["m"], q["k"], q["n"], q["nc"], q["KM"]; e = q["z0"] + k * D5; h = (k - 12) // 6; nr["emiteri"] += 1; de, zv, cal = q["de"], q["zv"], q["cal"]; ist = all(K(e - j * D5) in KM for j in (1, 2)); l1 = s1 = None; ales = {}; L2_ = {}
        ad = lambda t: None if t not in KM else np.where(cal(KM[t]), de(KM[t]), np.nan)
        if nc and nc.get("fc") and ist:
            r0 = q["load_comp"](m); full = lambda a, gol: (lambda x: (x.__setitem__(P, a), x)[1])(np.full((rg.GH, rg.GW), gol, np.float32)); Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": full(q["C"][n], 0).astype(np.uint8), "Z": full(np.where(np.isfinite(zv(n)), zv(n), -np.inf), np.nan), "qvalid": full(cal(n), 0).astype(bool)}
            nl = rg.nowcast_lag(nc, Cc)["fc"]; reg = Regim(r0[P], zv(n), cal(n)); l1 = lambda j: nl[j - 1][P]; s1 = lambda j: nc["fc"][j - 1][P]
            def al(j):
                if j not in ales: L2_[j], ales[j] = inghetat2(l1(j), s1(j), reg, 5 * j, origine2([nc["steps"][j - 1][c][P] for c in (0, 1)], q["y0"], q["x0"]))
                return ales[j]
            pr1 = lambda j: inghetat1(l1(j), s1(j), al(j))
        else: nr["fără prognoză"] += 1
        if h < 42:
            scoruri(m, e, cod(d2(np.where(cal(n), de(n), np.nan))), ad, l1, *((al, L2_, pr1) if l1 else (None, None, None))); ctx.update(ad=ad)
            if h % 2 == 0 and l1 is not None:                # evoluția: din oră în oră la Galați (150 km), din trei în trei ore în țară
                for d, zona, M in (("Galați 150 km", ZG, MG),) + ((("România", np.s_[:, :], D1["România"]),) if h % 6 == 0 else ()):
                    ob = [ad(K(e + i * D5)) for i in range(25)]
                    if any(x is None for x in ob): nr["evoluție fără toate cadrele"] += 1; continue
                    Mz = M & np.logical_and.reduce([np.isfinite(x[zona]) for x in ob]); ext = lambda a: np.pad(a, ((0, la.shape[0] - a.shape[0]), (0, la.shape[1] - a.shape[1])), constant_values=np.nan)
                    for v, sr in (("radar", ob), ("op", [ob[0]] + [l1(i) for i in range(1, 25)]), ("pro", [ob[0]] + [ext(pr1(i)) for i in range(1, 25)])): EVO.append([m, v, d, evolutie([x[zona] for x in sr], Mz)]); EVG.append([m, v, d, evolutie([x[zona] for x in sr], Mz, True)])
        # inițierea, la timpul efectiv
        rz = lambda j: tuple(np.asarray(q["pasi"][j - 1][c])[P] - (q["y0"], q["x0"])[c] for c in (0, 1)); yy, xx = np.ogrid[:la.shape[0], :la.shape[1]]
        for kb, i, j, km2, sig, mo in q["EV"]:
            l = kb - k
            if not sig or not 1 <= l <= 36 or not rg.INSIDE[i, j]: continue
            L = -(-l // 6) * 30; o = (i, j) if q["pasi"] is None else tuple(float(w[i, j]) for w in rz(l)); w = (yy - i) ** 2 + (xx - j) ** 2 <= 100; mx = lambda a: round(float(np.nanmax(a[w])), 2) if np.isfinite(a[w]).any() else None
            NA.append({"t": K(q["z0"] + kb * D5), "e": m, "L": L, "l": 5 * l, "lat": round(float(la[i, j]), 3), "lon": round(float(lo[i, j]), 3), "dom": [d for d, z_ in D1.items() if z_[i, j]], "clasa": ini.clasa(q["rate"], q["z"], 5 * l, *o), "deplasare": q["pasi"] is not None, "op": None if l1 is None else mx(l1(l)), "pro": None if l1 is None else mx(np.pad(pr1(l), ((0, la.shape[0] % 2), (0, la.shape[1] % 2)), constant_values=np.nan))})
        for b, L in enumerate(ini.TER):                      # cutiile: prognoza = cel puțin un pixel ≥ p în fereastra de 30 de minute a termenului, în cutie
            pas = range(L // 5 - 5, L // 5 + 1); F = {}
            if l1 is not None: F = {"op": np.max([np.nan_to_num(q["pe"](l1(i)), nan=-1.).max(1) for i in pas], 0), "pro": np.max([np.nan_to_num(q["pe"](np.pad(pr1(i), ((0, la.shape[0] % 2), (0, la.shape[1] % 2)), constant_values=np.nan)), nan=-1.).max(1) for i in pas], 0)}
            for d in D1:
                for c in range(4):
                    w = q["DC"][d] & (q["X"][b] == c) & ~q["tare"]
                    for s, a in ((1, "naștere"), (0, "negativ"), (2, "nesigur"), (3, "nemăsurat")):
                        u = w & (q["Y"][b] == s); CT.append([d, L, ini.CLASE[c], a, int(u.sum()), 0 if F else int(u.sum())] + [int((F[v][u] >= p).sum()) if F else 0 for v in ("op", "pro") for p in (2., 5.)])
    tmp = ies + "/_ini"; os.makedirs(tmp, exist_ok=True); ini.ruleaza(f, tmp, None, la_emitere); z0 = ini.ancora(f, np.load(f)["cadre"]); zi = z0.date(); C2 = collections.defaultdict(lambda: np.zeros(6, int))
    for d, L, c, a, *v in CT: C2["%s|%d|%s|%s" % (d, L, c, a)] += v
    for h in range(42):
        e = z0 + dt.timedelta(hours=1, minutes=30 * h)
        if K(e) not in CD: nr["fără cadru la emitere"] += 1; scoruri(K(e), e, np.full(DB["Romania"].shape, 15, np.uint8), ctx["ad"], None, None, None, None)
    json.dump({"zi": str(zi), "ST": ST, "S1": S1, "CE": CE, "CG": CG, "EVO": EVO, "EVG": EVG, "NA": NA, "CT": {k: v.tolist() for k, v in C2.items()}, "ID": ID, "nr": nr, "amprenta": amp.hexdigest(), "sha_date": hashlib.sha256(open(f, "rb").read()).hexdigest()}, open("%s/car_%s.json" % (ies, zi), "w")); np.savez_compressed("%s/harti_%s.npz" % (ies, zi), **{"%s_%s" % (m, k): a for m, x in CD.items() for k, a in x.items()}); shutil.rmtree(tmp); S(zi, dict(nr), "stări", len(ST), "nașteri × termene", len(NA), "amprenta câmpului înghețat", amp.hexdigest()[:16])


def png(a):
    from PIL import Image
    im = Image.fromarray(a, "P"); im.putpalette([v for i in range(256) for v in (i * 16 % 256,) * 3]); b = io.BytesIO(); im.save(b, "PNG", optimize=True, bits=4); return base64.b64encode(b.getvalue()).decode()
def scrie(nume, x):
    for i in range(0, len(x), 3500): print("VZB|%s|%d|%s" % (nume, i // 3500, x[i:i + 3500]), flush=True)


def identitate(J, r5):
    """câmpul de aici față de cel judecat în runda 5 (52775312549): aceleași lovite, ratate, false și corecte, pe zi, domeniu, termen și prag. Orice diferență oprește afirmația „candidatul exact”"""
    N = b = 0; dif = []
    for j in J:
        p = glob.glob(r5 + "/**/banc_%s.pkl" % j["zi"], recursive=True)
        if not p: dif.append((j["zi"], "lipsește runda 5")); continue
        E = pickle.load(open(p[0], "rb"))["E"]
        for k, v in j["ID"].items():
            d, L, w, pr = k.split("|"); c = E[d, "inghetat"]["C"].get((int(L), "toate", w, float(pr)), {}); a = [int(x) for x in sum(c.values())[:4]] if c else [0] * 4; N += 1
            if a == v: b += 1
            else: dif.append((j["zi"], k, a, v))
    S("IDENTITATE cu runda 5: %d tabele egale din %d" % (b, N), "| diferite:", dif[:6]); return {"egale": b, "total": N}


def aduna(dos, r5=None):
    J = [json.load(open(p)) for p in sorted(glob.glob(dos + "/**/car_*.json", recursive=True))]; S("zile", len(J), [j["zi"] for j in J]); zile = [j["zi"] for j in J]; T, T1 = {}, {}; g = np.random.default_rng(27); ix = g.integers(0, len(J), (2000, len(J))); IDT = identitate(J, r5) if r5 else None; dv = lambda a, b: np.divide(a, b, out=np.full(np.shape(a), np.nan), where=np.asarray(b) != 0); E = {}
    ic = lambda x: [round(float(v), 3) for v in np.nanpercentile(x, [2.5, 97.5])] if np.isfinite(x).any() else None
    for nume, Tt, sc in (("ST", T, SC), ("S1", T1, SC1)):
        G = collections.defaultdict(list)
        for j in J:
            for m, L, v, d, r in j[nume]: G[d, L, v].append((j["zi"], m, r)); nume == "ST" and E.__setitem__((m, L, v, d), r)
        for (d, L, v), X in G.items(): Tt["%s|%d|%s" % (d, L, v)] = rand(aduna_d([r for _, _, r in X]))
        for d, L in {k[:2] for k in G}:
            A, B = ({m: (z, r) for z, m, r in G[d, L, v]} for v in NUME); c = [m for m in A if m in B and None not in A[m][1]["p99"] and None not in B[m][1]["p99"]]; ob = [m for m in A if A[m][1]["p99"][1] is not None]
            q = {"p99_emiteri_comune": len(c), "p99": [round(float(np.median([x])), 1) for x in ([A[m][1]["p99"][0] for m in c], [B[m][1]["p99"][0] for m in c], [A[m][1]["p99"][1] for m in c])] if c else None, "emiteri_cu_ploaie_observata": len(ob), "ploaia_dispare": [sum(X[m][1]["p99"][0] is None for m in ob) for X in (A, B)]}
            zf = lambda X, n: np.array([sum((np.array(r["fss"][n]) for z, r in X.values() if z == zi), np.zeros(2)) for zi in zile]); fs = lambda X: 1 - dv(X[..., 0], X[..., 1]); q["dFSS"] = [ic(fs(zf(B, n)[ix].sum(1)) - fs(zf(A, n)[ix].sum(1))) for n in range(len(sc))]
            for p in PR: a, b = (np.array([sum((np.array(r["t%g" % p]) for z, r in X.values() if z == zi), np.zeros(3)) for zi in zile])[ix].sum(1) for X in (A, B)); q["%g" % p] = {"dPOD": ic(dv(b[:, 0], b[:, 0] + b[:, 1]) - dv(a[:, 0], a[:, 0] + a[:, 1])), "dFA": [int(x) for x in np.percentile(b[:, 2] - a[:, 2], [2.5, 97.5])]}
            Tt["%s|%d|dif" % (d, L)] = q
    CEL, EV_, CELG, EVG_ = {}, {}, {}, {}
    for ce_, Ct in (("CE", CEL), ("CG", CELG)):
      G = collections.defaultdict(lambda: np.zeros(9)); [G.__setitem__((d, L, v), G[d, L, v] + r) for j in J for m, L, v, d, r in j[ce_]]
      for (d, L, v), r in G.items(): n = max(r[2], 1); Ct["%s|%d|%s" % (d, L, v)] = {"observate": int(r[0]), "prognozate": int(r[1]), "perechi": int(r[2]), "abatere_nord_km": round(-r[3] / n, 1), "abatere_est_km": round(r[4] / n, 1), "distanta_km": round(r[5] / n, 1), "arie": round(2 ** (r[6] / n), 2), "maxim": round(2 ** (r[7] / n), 2), "medie": round(2 ** (r[8] / n), 2)}
    for ev_, Et in (("EVO", EV_), ("EVG", EVG_)):
      G = collections.defaultdict(lambda: np.zeros(11)); [G.__setitem__((d, v), G[d, v] + r) for j in J for m, v, d, r in j[ev_]]
      for (d, v), r in G.items(): n = max(r[6], 1); Et["%s|%s" % (d, v)] = {"secvente": int(sum(1 for j in J for x in j[ev_] if x[1] == v and x[2] == d)), "celule_pe_cadru": round(r[1] / max(r[0], 1), 1), **{k: round(100 * r[i] / max(r[1], 1), 1) for i, k in ((2, "despartiri"), (3, "contopiri"), (4, "aparitii"), (5, "disparitii"))}, "viteza": round(r[7] / n, 1), "vector_nord": round(-r[8] / n, 1), "vector_est": round(r[9] / n, 1), "maxim_pe_5min": round(2 ** (r[10] / n), 3), "legaturi": int(r[6])}
    NA = [b for j in J for b in j["NA"]]; I = {}; Q = {}
    for d in ("România", "Galați 100 km", "Galați 60 km"):
        for L in TOATE:
            for cl in ini.CLASE:
                x = [b for b in NA if d in b["dom"] and b["L"] == L and b["clasa"] == cl]; I["%s|%d|%s" % (d, L, cl)] = {"nasteri": len(x), "evenimente": len({(b["t"], b["lat"], b["lon"]) for b in x}), "zile": len({b["t"][:8] for b in x}), "fara_deplasare": sum(not b["deplasare"] for b in x), "fara_prognoza": sum(b["op"] is None and b["pro"] is None for b in x), "op": [sum((b["op"] or 0) >= p for b in x) for p in (2., 5.)], "pro": [sum((b["pro"] or 0) >= p for b in x) for p in (2., 5.)]}
    [Q.__setitem__(k, (np.array(Q.get(k, [0] * 6)) + v).tolist()) for j in J for k, v in j["CT"].items()]; nr = dict(sum((collections.Counter(j["nr"]) for j in J), collections.Counter())); S("emiteri", nr, "| nașteri × termene", len(NA))
    for d in ("România", "Galați 100 km"):
        for L in (60, 120, 180): S("INIȚIERE", d, "+%d" % L, {c: (I["%s|%d|%s" % (d, L, c)], "cutii negative %d, anunțate op ≥2: %d, pro ≥2: %d" % tuple(np.array(Q.get("%s|%d|%s|negativ" % (d, L, c), [0] * 6))[[0, 2, 4]])) for c in ("noua", "intensificare", "adusa")})
    for k, v in sorted(CEL.items()): S("CELULE", k, v)
    for k, v in sorted(EV_.items()): S("EVOLUȚIE", k, v)
    # cazurile: aceeași regulă ca în prima variantă; alese după REZULTAT, deci ilustrații, nu eșantion
    cs = lambda r, p: r["t%g" % p][0] / max(sum(r["t%g" % p]), 1); em = sorted({k[0] for k in E}); X = []
    for m in em:
        a, b = E.get((m, 60, "op", "Galați 100 km")), E.get((m, 60, "pro", "Galați 100 km")); c, d = E.get((m, 120, "op", "Galați 100 km")), E.get((m, 120, "pro", "Galați 100 km"))
        if a and c and sum(a["t2"][:2]) >= 200 and sum(c["t2"][:2]) >= 200: X.append((m, (cs(b, 2.) + cs(d, 2.) - cs(a, 2.) - cs(c, 2.)) / 2, b["t5"][2] + d["t5"][2] - a["t5"][2] - c["t5"][2]))
    CZ = []; lua = lambda n, m, w: CZ.append((n, m, w)) if m and all(x[1][:8] != m[:8] for x in CZ) else None
    for n, L in (("favorabil", sorted(X, key=lambda x: -x[1])), ("nefavorabil", sorted(X, key=lambda x: x[1])), ("alarme în plus", sorted(X, key=lambda x: -x[2]))):
        for x in L:
            if {"favorabil": x[1] <= 0, "nefavorabil": x[1] >= 0, "alarme în plus": x[2] <= 0}[n]: break
            k = len(CZ); lua(n, x[0], "ΔCSI mediu la +60/+120, ≥ 2 mm/h, Galați 100 km: %+.3f; Δ alarme false ≥ 5 mm/h: %+d pixeli" % x[1:])
            if len(CZ) > k: break
    for dom, n in (("România", "inițiere în țară"), ("Galați 100 km", "inițiere la Galați")):
        c = collections.Counter(b["e"] for b in NA if dom in b["dom"] and b["clasa"] == "noua" and b["L"] in (60, 120) and b["op"] is not None and b["e"] in em)
        for m, k in c.most_common():
            q = len(CZ); lua(n, m, "%d nașteri fără niciun ecou la emitere, în ferestrele +60 și +120" % k)
            if len(CZ) > q: break
    S("CAZURI", CZ); H = {}
    for p in glob.glob(dos + "/**/harti_*.npz", recursive=True): H.update({k: p for k in np.load(p).files})
    D = {"zile": zile, "identitate": IDT, "amprente": {j["zi"]: [j["amprenta"], j["sha_date"]] for j in J}, "emiteri": nr, "car": T, "car1": T1, "celule": CEL, "celule_global": CELG, "evolutie": EVG_, "evolutie_apropiat": EV_, "nasteri": I, "cutii": Q, "cazuri": [{"fel": n, "m": m, "motiv": w, "scoruri": {"%d|%s|%s" % (L, v, d): rand(aduna_d([E[m, L, v, d]])) for L in TER for v in NUME for d in ("România", "Galați 100 km", "Galați 60 km") if (m, L, v, d) in E}, "nasteri": [b for b in NA if b["e"] == m]} for n, m, w in CZ], "harti": {}}
    for n, m, _ in CZ:
        for k in ["acum"] + ["%s%d" % (a, L) for L in TER for a in ("o", "op", "pro")]:
            q = "%s_%s" % (m, k)
            if q in H: D["harti"]["harta_" + q] = png(np.load(H[q])[q])
    pune("vara", D)


def pune(nume, D):
    """rezultatul întreg, ca fișier (pentru pagina de sine stătătoare) și în jurnal, comprimat, cu SHA-256"""
    import gzip
    b = json.dumps(D, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode(); open("date_%s.json" % nume, "wb").write(b); S("DATE", nume, len(b), "octeți, SHA-256", hashlib.sha256(b).hexdigest()); scrie(nume, base64.b64encode(gzip.compress(b, 9, mtime=0)).decode())


def iarna(dos, ies):
    """portalul real, 29–30.12.2026. Cadrele A ale tuturor joburilor; o emitere cu fișierul publicat lipsă nu intră"""
    import radar_galati as rg; import ablatie_nwp as an; from romania_contur import INELE
    P = rg.PSL; la, lo = rg.GLAT[P], rg.GLON[P]; tr = ini.tara(la, lo, INELE); g = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); DO = {k: d2(v.astype(np.float32)) >= .5 for k, v in {"România": tr & rg.INSIDE, "Galați 100 km": g <= 100}.items()}; Y = {}; O = {}; TE = (30, 60, 120, 180, 240, 300, 360, 420, 480)
    for p in sorted(glob.glob(dos + "/**/n_A_*.npz", recursive=True)):
        z = np.load(p); Y.update({k[6:]: (p, k) for k in z.files if k.startswith("cadru_")})
    for p in glob.glob(dos + "/**/*_mg_ultima.dat", recursive=True): O[os.path.basename(p)[:12]] = p
    S("cadre", len(Y), "emiteri publicate", len(O), sorted(O)[:1], sorted(O)[-1:]); G = collections.defaultdict(list); E = {}; mem = {}
    def cad(t):
        if t not in Y: return None
        a = np.load(Y[t][0])[Y[t][1]]; return np.where(a == 65535, np.nan, a / 100.).astype(np.float32)
    PL = {t: round(float((d2(cad(t))[DO["România"]] >= .1).mean() * 100), 1) for t in sorted(Y) if t.endswith("00")}; S("aria cu ≥ 0,1 mm/h în România, %:", PL); H = {}
    for m in sorted(O):
        try: F = an.citeste_mg(open(O[m], "rb").read())
        except Exception as x: S(m, "necitit", repr(x)[:100]); continue
        t0 = dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC); H[m] = {}
        for L in TE:
            o = [cad(K(t0 + dt.timedelta(minutes=L + d))) for d in (-5, 0, 5)]; o = [x for x in o if x is not None]
            if len(o) < 2 or "f%d" % L not in F: continue
            with np.errstate(all="ignore"): import warnings; warnings.simplefilter("ignore"); o = d2(np.nanmean(o, 0))
            x = d2(F["f%d" % L]); H[m]["o%d" % L], H[m]["op%d" % L] = cod(o), cod(x)
            for d, M in DO.items():
                if (np.isfinite(o) & M).sum() >= .5 * M.sum(): r = descrie(x, o, M); G[d, L].append(r); E[m, L, d] = r
        a = cad(m)
        if a is not None: H[m]["acum"] = cod(d2(a))
    D = {"iarna": {"%s|%d" % k: {**rand(aduna_d(v)), "emiteri": len(v)} for k, v in G.items()}, "emiteri_publicate": len(O), "cadre": len(Y), "proveniența": {"prognoza": "fișierul publicat, capturat la emitere", "adevărul": "compozite A calculate în probă din volumele ANM, lot fără intrări înghețate"}, "sha": {m: hashlib.sha256(open(p, "rb").read()).hexdigest() for m, p in O.items()}, "harti": {}}; c = sorted(((sum(E[m, 180, "România"]["t0.5"][:2]) + sum(E[m, 360, "România"]["t0.5"][:2]) if (m, 360, "România") in E else -1, m) for m in H if (m, 180, "România") in E), reverse=True); S("cele mai ploioase emiteri", c[:5])
    if c: m = c[0][1]; D["caz"] = {"m": m, "scoruri": {"%d|%s" % (L, d): rand(aduna_d([E[m, L, d]])) for L in TE for d in DO if (m, L, d) in E}}; D["harti"] = {"iarnah_%s_%s" % (m, k): png(a) for k, a in H[m].items()}
    pune("iarna", D)


if __name__ == "__main__": {"vara": vara, "aduna": aduna, "iarna": iarna}[sys.argv[1]](*sys.argv[2:])
