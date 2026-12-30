"""Bancul de dezvoltare 0–3 h, runda a treia, pe REFERINȚA APROXIMATIVĂ din vara 2026 (compozitele B, vara_referinta.py). Numai calibrare: nimic de aici nu este „față de producție” și nu admite un algoritm.
   python banc_0_3.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   Față de primele două runde (B47-4, B47-5): domeniul rămâne întreg; o variantă fără prognoză este None și se numără, nu devine persistență; adevărul cere și masca de calitate qvalid; ieșirile pysteps își păstrează NaN,
   iar pixelii a căror origine nu a fost măsurată sunt NaN; fiecare candidat se compară SEPARAT cu extrapolarea paginii, pe aceiași pixeli; regimul pixelului (regim.py) ține de termen și de transport.
     lag = extrapolarea paginii (referința)   pers = ultima imagine   sprog = S-PROG al motorului, prelungit la +180   sprog_cdf = S-PROG cu distribuția valorilor din extrapolare (pentru alarmele false slabe)
     anvil, linda = pysteps   steps_med = mediana a 12 membri STEPS   hibrid = S-PROG, iar unde el are ≥ 0,5 mm/h maximul cu ANVIL (ales după prima rundă, pe aceleași zile)
   SERVICIU = candidatul completat cu extrapolarea unde lipsește, pe pixelii cu adevăr unde există extrapolare. PERECHE = numai cazurile în care ambele acoperă ≥ 95 % din adevăr.
   COMBINAT (runda 5, reauditul 8223879833) = câmpul întreg al sistemului pe masca observației: candidat → extrapolare → nimic; ploaia fără nicio emisie este ratată, iar alarmele din afara extrapolării se numără.
     inghetat, inghetat_cdf = candidații înghețați ca un singur câmp explicit: S-PROG în regim convectiv, extrapolarea în rest. Definiția lor nu s-a schimbat; s-a schimbat numai socoteala.
   ADAPTIV = algoritmul ales pe regim și termen, cu ziua judecată lăsată afară; regula este în alege()."""
import collections, datetime as dt, glob, os, pickle, sys, time
import numpy as np
from scipy.ndimage import distance_transform_edt
UTC = dt.timezone.utc; S = lambda *a: print("B3|", *a, flush=True); TER = (15, 30, 60, 90, 120, 150, 180); PR = (.5, 2., 5.); CAND = ("pers", "sprog", "sprog_cdf", "anvil", "hibrid", "steps_med"); FARA = set(filter(None, os.environ.get("BANC_FARA", "").split(","))); CAND = tuple(v for v in CAND if v not in FARA) + ("inghetat", "inghetat_cdf"); LIN = () if "linda" in FARA else ("linda",); D5 = dt.timedelta(minutes=5); K = lambda t: t.strftime("%Y%m%d%H%M")
def d2(a): H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2; return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))          # NaN dacă unul dintre cei 4 pixeli lipsește


def ruleaza(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg; from evaluator import Evaluare; from regim import REGIM, Regim; from initiere import tara; from romania_contur import INELE
    from pysteps.nowcasts import anvil, linda, steps; from pysteps.postprocessing.probmatching import nonparam_match_empirical_cdf as cdf
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Q, Z = (q[k] for k in ("rate", "cls", "qv", "z")); P = rg.PSL; sh = R.shape[1:]; de = lambda a: np.where(a == 65535, np.nan, a / 100.).astype(np.float32); y0, x0 = P[0].start or 0, P[1].start or 0
    def plin(a, gol=np.nan): x = np.full((rg.GH, rg.GW), gol, np.float32); x[P] = a; return x
    zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan); cal = lambda n: np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool)
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(R[n]); return plin(r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan))
    rg.NC_STEPS = 36; rg.load_comp = load_comp; la, lo = d2(rg.GLAT[P]), d2(rg.GLON[P]); ro = d2(rg.INSIDE.astype(np.float32)) == 1; gkm = np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2); tara = d2(tara(rg.GLAT[P], rg.GLON[P], INELE).astype(np.float32)) >= .5; DOM = {"400 km": ro, "Romania": ro & tara, "Galati": ro & (gkm <= 100), "Galati 60 km": ro & (gkm <= 60)}; sus = rg.GLAT[1, 0] > rg.GLAT[0, 0]
    E = {(d, v): Evaluare("lag", praguri=PR, scari=(5,)) for d in DOM for v in CAND}; E.update({(d + " ore fixe", v): Evaluare("lag", praguri=PR, scari=(5,)) for d in DOM for v in CAND + LIN if LIN}); z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC) + dt.timedelta(hours=1); zi = z0.date(); nr = collections.Counter(); T = collections.Counter(); X0 = {v: dict.fromkeys(TER) for v in ("lag",) + CAND + LIN}
    def adevar(t):
        if t not in KM: return None
        n = KM[t]; return d2(np.where(cal(n), de(R[n]), np.nan))
    for e in [z0 + k * dt.timedelta(minutes=30) for k in range(42)]:             # ultima emitere: +180 min rămâne în zi
        m = K(e); ist = [K(e - k * D5) for k in (10, 5, 0)]; X = {v: dict(x) for v, x in X0.items()}; reg = None; nr["emiteri"] += 1; nc = None
        if not all(k in KM for k in ist): nr["fără istoric: nicio prognoză"] += 1
        else:
            try: nc = rg.nowcast(m)
            except Exception as x: nr["nowcast: " + repr(x)[:60]] += 1
            n = KM[m]; r0 = load_comp(m); reg = Regim(r0[P], zv(n), cal(n)); X["pers"] = {L: d2(r0[P]) for L in TER}
            if nc is None or not nc.get("fc"): nr["fără deplasare: numai persistența"] += 1; nc = None
        if nc is not None:
            regm = Regim(r0[P], zv(n), cal(n), True);
            Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": plin(C[n], 0).astype(np.uint8), "Z": plin(np.where(np.isfinite(zv(n)), zv(n), -np.inf)), "qvalid": plin(cal(n), 0).astype(bool)}; t = time.time(); nl = rg.nowcast_lag(nc, Cc)["fc"]; T["lag"] += time.time() - t; X["lag"] = {L: d2(nl[L // 5 - 1][P]) for L in TER}; X["sprog"] = {L: d2(nc["fc"][L // 5 - 1][P]) for L in TER}
            V = np.stack([d2(nc["mot"]["u"][P].astype(np.float32)), d2(nc["mot"]["v"][P].astype(np.float32)) * (1 if sus else -1)]) / 12 / 2; B = [d2(load_comp(k)[P]) for k in [K(e - 3 * D5)] * (K(e - 3 * D5) in KM) + ist]; ok = np.isfinite(B[-1]) & np.isfinite(B[-2]) & np.isfinite(B[-3]); I = np.stack([np.nan_to_num(b) for b in B]).astype(float); I[I < .1] = 0; db = np.where(I > 0, 10 * np.log10(np.maximum(I, .1)), -15.)      # filtrele spectrale cer câmp plin; pixelii nemăsurați se scot după aceea, prin origine
            oyx = {L: tuple(d2(nc["steps"][L // 5 - 1][k][P].astype(np.float32)) - o for k, o in ((0, y0), (1, x0))) for L in TER}
            def origine(L):
                a, b = (np.where(np.isfinite(w), np.round((np.nan_to_num(w) - .5) / 2), -1).astype(int) for w in oyx[L]); g = (a >= 0) & (a < ok.shape[0]) & (b >= 0) & (b < ok.shape[1]); return g & ok[np.clip(a, 0, ok.shape[0] - 1), np.clip(b, 0, ok.shape[1] - 1)]
            OR = {L: origine(L) for L in TER}
            dg = distance_transform_edt(ok) * 2 if not ok.all() else np.full(ok.shape, 1e9)
            def HAL(w): a, b = (np.where(np.isfinite(x), np.round((np.nan_to_num(x) - .5) / 2), -1).astype(int) for x in w); g = (a >= 0) & (a < ok.shape[0]) & (b >= 0) & (b < ok.shape[1]); return g & (dg[np.clip(a, 0, ok.shape[0] - 1), np.clip(b, 0, ok.shape[1] - 1)] <= 20)      # originea la cel mult 20 km de un gol: acolo filtrele spectrale au primit zero în loc de „nemăsurat”
            F = {"anvil": lambda: anvil.forecast(I, V, 36, n_cascade_levels=6, ar_order=2, num_workers=2) if len(I) == 4 else None, "linda": lambda: linda.forecast(I[-3:], V, 36, kmperpixel=2., timestep=5, add_perturbations=False, use_multiprocessing=False, num_workers=2, feature_kwargs={"threshold": 1.5, "min_sigma": 1, "max_sigma": 5}) if e.minute == 0 else None,
                 "steps_med": lambda: 10 ** (steps.forecast(db[-3:], V, 36, n_ens_members=12, n_cascade_levels=6, precip_thr=-10., kmperpixel=2., timestep=5, seed=27, num_workers=4) / 10)}
            for v, fa in F.items():
                if v in FARA: continue
                t = time.time()
                try: y = fa()
                except Exception as x: nr[v + " eșec: " + repr(x)[:90]] += 1; y = None
                T[v] += time.time() - t; nr[v + (" calculat" if y is not None else " absent")] += 1
                if y is None: continue
                if v == "steps_med": g = np.isfinite(y).all(0); y = np.where(g, np.median(np.where(np.nan_to_num(y) < .1, 0, np.nan_to_num(y)), 0), np.nan)
                X[v] = {L: np.where(OR[L], y[L // 5 - 1], np.nan) for L in TER}
            for L in TER:
                a, b = X["sprog"][L], X.get("anvil", {}).get(L); X.setdefault("hibrid", {})[L] = None if b is None else np.where((a >= .5) & np.isfinite(b), np.fmax(a, b), a); g = np.isfinite(a) & np.isfinite(X["lag"][L]); y = np.full(a.shape, np.nan)
                if g.sum() > 100 and (X["lag"][L][g] > 0).any(): y[g] = cdf(np.where(a[g] < .01, 0., a[g]).astype(float), X["lag"][L][g].astype(float))
                X["sprog_cdf"][L] = y if g.sum() > 100 else None
                c0 = reg.la(L, *oyx[L]) == 0; l = X["lag"][L]; fg = regm.la(L, *oyx[L]) == 0; nr["pixeli convectivi"] += int((c0 & ro).sum()); nr["… alt regim dacă fondul Steiner se face numai din măsurat"] += int(((c0 != fg) & ro).sum())
                for w, y in (("inghetat", X["sprog"][L]), ("inghetat_cdf", X["sprog_cdf"][L])): X[w][L] = l if y is None else np.where(c0 & np.isfinite(y), y, l)
        for L in TER:
            o = adevar(K(e + dt.timedelta(minutes=L))); k = None if reg is None or nc is None else reg.la(L, *oyx[L])
            px = {r: (k == j) if k is not None else np.full(ro.shape, r == "necunoscut") for j, r in enumerate(REGIM)}
            px["lângă goluri"] = np.zeros(ro.shape, bool) if k is None else HAL(oyx[L])
            for d, D in DOM.items():
                nr["pixeli în domeniu " + d] += int(D.sum())
                if o is not None:
                    g = D & np.isfinite(o); l = X["lag"][L]; fara = g if l is None else g & ~np.isfinite(l); nr["pixeli cu adevăr " + d] += int(g.sum()); nr["… fără extrapolare " + d] += int(fara.sum())
                    for p in PR: nr["observat ≥ %g %s +%d" % (p, d, L)] += int((o[g] >= p).sum()); nr["… fără extrapolare ≥ %g %s +%d" % (p, d, L)] += int((o[fara] >= p).sum())
                for v in CAND: E[d, v].adauga(m, zi, L, o, {"lag": X["lag"][L], v: X[v][L]}, D, pixeli=px)
                if e.minute == 0 and LIN:
                    for v in CAND + LIN: E[d + " ore fixe", v].adauga(m, zi, L, o, {"lag": X["lag"][L], v: X[v][L]}, D, pixeli=px)
        if e.minute == 0 and e.hour % 6 == 0: S(m, dict(T))
    pickle.dump({"zi": zi, "E": {d: {k: getattr(x, k) for k in ("T", "F", "Q", "N", "S", "R", "C", "X", "stari", "acop")} for d, x in E.items()}, "nr": nr}, open("%s/banc_%s.pkl" % (ies, zi), "wb")); S(zi, {k: v for k, v in nr.items() if "+" not in k}); S(zi, "secunde", {k: round(v) for k, v in T.items()})


DOMENII = ("400 km", "Romania", "Galati", "Galati 60 km"); LOCAL = tuple(filter(None, os.environ.get("BANC_LOCAL", "").split(","))) or ("2026-07-01", "2026-07-03", "2026-07-12", "2026-07-22", "2026-08-25"); REG = ("convectiv", "moderat", "slab", "fara ecou", "necunoscut")


def schimbare(a, b, r):
    """variația alarmelor false; din zero nu se dă procent: 0 → 0 nu este o reducere"""
    return "nicio alarmă" if a == b == 0 else "%+.0f %%, interval nedefinit: unele reeșantionări au 0 alarme la referință" % (100 * (b / a - 1)) if a and not np.isfinite(r).all() else "%+d, fără procent: referința are 0" % b if a == 0 else "%+.0f %% [%+.0f, %+.0f]" % (100 * (b / a - 1), 100 * (r[0] - 1), 100 * (r[1] - 1))


def alege(TB, cand, porti=()):
    """TB[variantă] = [prag → tabelul lovite, ratate, false, corecte], numai din zilele de învățare. Regula, fixată înaintea rundei: dintre variantele fără mai multe alarme false decât extrapolarea la NICIUNUL dintre praguri și fără POD mai mic la niciunul, cea cu CSI mediu mai mare; altfel extrapolarea.
       porti = același tabel pe fiecare domeniu protejat (România, Galați 100 km, Galați 60 km): și acolo, la fiecare prag, fără mai multe alarme false și fără CSI mai mic. Câștigul din țară nu compensează o pierdere locală"""
    from dovada import scor
    a = [scor(t) for t in TB["lag"]]; m = lambda s: np.nanmean([x["CSI"] for x in s]) if np.isfinite([x["CSI"] for x in s]).any() else -1; bun, val = "lag", m(a)
    for v in cand:
        b = [scor(t) for t in TB[v]]
        if all(scor(u)["FA"] <= scor(t)["FA"] and not scor(u)["CSI"] < scor(t)["CSI"] for q in porti for t, u in zip(q["lag"], q[v])) and all(y["FA"] <= x["FA"] and t[0] >= u[0] for x, y, t, u in zip(a, b, TB[v], TB["lag"])) and m(b) > val: bun, val = v, m(b)
    return bun


def aduna(dos):
    """blocul statistic: ziua (zilele alese sunt la cel puțin 2 zile una de alta). Fără corecție pentru teste multiple: intervale orientative"""
    from dovada import scor
    f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x; Pk = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(dos + "/**/banc_*.pkl", recursive=True))]; S("zile", len(Pk), [str(p["zi"]) for p in Pk]); nr = sum((p["nr"] for p in Pk), collections.Counter()); S({k: v for k, v in nr.items() if "+" not in k}); g = np.random.default_rng(27); nul = np.zeros(4)
    for d in DOMENII: S("ACOPERIRE", d, "| observat fără nicio extrapolare, % din observat:", "; ".join("+%d: %s" % (L, " / ".join("%.0f" % (100 * nr["… fără extrapolare ≥ %g %s +%d" % (p, d, L)] / max(nr["observat ≥ %g %s +%d" % (p, d, L)], 1)) for p in PR)) for L in TER))
    def linie(nume, A, B):
        A, B = np.array(A, float), np.array(B, float); assert np.array_equal(A.sum(1), B.sum(1)) and np.array_equal(A[:, 0] + A[:, 1], B[:, 0] + B[:, 1]), nume + ": alți pixeli"
        if A[:, :3].sum() + B[:, 2].sum() == 0: A.sum() and nume.startswith("COMBINAT") and S(nume, "| zile %d, nimic observat, nimic prognozat: FA 0→0, corecte uscate %d" % (len(A), A[:, 3].sum())); return
        rar = A[:, :2].sum() < 100 or A[:, 2].sum() + B[:, 2].sum() < 100       # se tipărește, dar nu se judecă
        a, b = scor(A.sum(0)), scor(B.sum(0)); i = g.integers(0, len(A), (1000, len(A))); x, y = scor(A[i].sum(1)), scor(B[i].sum(1)); ci = lambda k: "[%+.3f, %+.3f]" % tuple(np.nanpercentile(y[k] - x[k], [2.5, 97.5])) if np.isfinite(y[k] - x[k]).any() else "–"; r = np.percentile(y["FA"] / x["FA"], [2.5, 97.5]) if (x["FA"] > 0).all() else np.full(2, np.nan)
        S(nume, "| zile %d, observați %d" % (len(A), A[:, :2].sum()), "| POD %s→%s %s" % (f3(a["POD"]), f3(b["POD"]), ci("POD")), "| CSI %s→%s %s" % (f3(a["CSI"]), f3(b["CSI"]), ci("CSI")), "| FA %d→%d (%s)" % (a["FA"], b["FA"], schimbare(a["FA"], b["FA"], r)), "ΔFA %+d [%+.0f, %+.0f]" % (b["FA"] - a["FA"], *np.percentile(y["FA"] - x["FA"], [2.5, 97.5])), "| zile cu FA mai mari %d" % (B[:, 2] > A[:, 2]).sum(), "| NECONCLUDENT, prea rar" if rar else "")
    verd = []
    for d in DOMENII + (tuple(d + " ore fixe" for d in DOMENII) if LIN else ()):
        cand = CAND + (LIN if "ore" in d else ())
        for v in cand: st = sum((p["E"][d, v]["stari"] for p in Pk), collections.Counter()); S("STĂRI", d, v, {"+%d" % L: {s: n for (l, s), n in st.items() if l == L} for L in (60, 120, 180)})
        G = lambda q, v, tab, L, sr, w, p: q["E"][d, v][tab].get((L, sr, w, p), {}).get(q["zi"], nul)
        for nume, Q in (("TOATE", Pk), ("LOCAL", [p for p in Pk if str(p["zi"]) in LOCAL])):
            if not Q: continue
            for L in TER:
                for v in (cand if "ore" not in d else LIN + ("sprog", "anvil")):
                    for sr in ("toate",) + REG:
                        for p in PR: linie("SERVICIU %s %s | %s | %s +%d ≥ %g" % (nume, d, sr, v, L, p), [G(q, v, "S", L, sr, "lag", p) for q in Q], [G(q, v, "S", L, sr, v, p) for q in Q])
                    for sr in ("toate", "lângă goluri"):
                        for p in PR:
                            X6, Y6 = (np.array([(lambda w: np.r_[w, np.zeros(6 - len(w))])(G(q, v, "C", L, sr, w, p)) for q in Q]) for w in ("lag", v)); linie("COMBINAT %s %s | %s | %s +%d ≥ %g" % (nume, d, sr, v, L, p), X6[:, :4], Y6[:, :4])
                            if sr == "toate" and v.startswith("inghetat"): verd.append((nume, d, v, L, p, X6.sum(0), Y6.sum(0)))
                    for p in PR: linie("PERECHE %s %s | toate | %s +%d ≥ %g" % (nume, d, v, L, p), [G(q, v, "T", L, "toate", "lag", p) for q in Q], [G(q, v, "T", L, "toate", v, p) for q in Q])
        for w in ("sprog", "sprog_cdf") if "ore" not in d else ():       # candidații înghețați (PROTOCOL, 30.12.2026): S-PROG numai în regim convectiv, extrapolarea în rest
            for L in TER:
                for p in PR:
                    for nume, Q in (("TOATE", Pk), ("LOCAL", [q for q in Pk if str(q["zi"]) in LOCAL])):
                        if Q: linie("ÎNGHEȚAT %s %s | %s în convectiv | +%d ≥ %g" % (nume, d, w, L, p), [sum((G(q, w, "S", L, sr, "lag", p) for sr in REG), nul) for q in Q], [sum((G(q, w, "S", L, sr, w if sr == "convectiv" else "lag", p) for sr in REG), nul) for q in Q])
        dl = "400 km" + (" ore fixe" if "ore" in d else "")                   # alegerea se învață pe toată țara, din celelalte zile, și se judecă la Galați
        for L in TER:
            A, B, ales = [], [], collections.defaultdict(collections.Counter); Ar, Br = collections.defaultdict(list), collections.defaultdict(list)
            for q in Pk:
                alt = [x for x in Pk if x["zi"] != q["zi"]]; a = np.zeros((3, 4)); b = np.zeros((3, 4))
                for sr in REG:
                    hd = lambda D_, w, v, p: sum((x["E"][D_, v]["S"].get((L, sr, w, p), {}).get(x["zi"], nul) for x in alt), nul)
                    h = lambda w, v, p: sum((x["E"][dl, v]["S"].get((L, sr, w, p), {}).get(x["zi"], nul) for x in alt), nul); TB = {"lag": [h("lag", "sprog", p) for p in PR], **{v: [h(v, v, p) for p in PR] for v in cand}}; porti = [{"lag": [hd(D_, "lag", "sprog", p) for p in PR], **{v: [hd(D_, v, v, p) for p in PR] for v in cand}} for D_ in (y_ + (" ore fixe" if "ore" in d else "") for y_ in ("Romania", "Galati", "Galati 60 km"))]; w = "lag" if sr in ("fara ecou", "necunoscut") else alege(TB, [v for v in cand if not v.startswith("inghetat")], porti); ales[sr][w] += 1; x = np.array([G(q, "sprog", "S", L, sr, "lag", p) for p in PR]); y = x if w == "lag" else np.array([G(q, w, "S", L, sr, w, p) for p in PR]); a += x; b += y; Ar[sr].append(x); Br[sr].append(y)
                A.append(a); B.append(b)
            S("ALES", d, "+%d" % L, {k: dict(v) for k, v in ales.items() if set(v) != {"lag"}})
            for i, p in enumerate(PR):
                for nume, f in (("TOATE", lambda z: True), ("LOCAL", lambda z: str(z) in LOCAL)):
                    j = [n for n, q in enumerate(Pk) if f(q["zi"])]
                    if j:
                        linie("ADAPTIV %s %s | toate | +%d ≥ %g" % (nume, d, L, p), [A[n][i] for n in j], [B[n][i] for n in j])
                        for sr in REG[:3]: linie("ADAPTIV %s %s | %s | +%d ≥ %g" % (nume, d, sr, L, p), [Ar[sr][n][i] for n in j], [Br[sr][n][i] for n in j])

    # verdictul pe SISTEMUL COMBINAT, regula proprietarului (30.12.2026): separat pe domeniu, termen și prag, fără compensare
    for v in ("inghetat", "inghetat_cdf"):
        for d in DOMENII[1:]:
            for nume in ("TOATE", "LOCAL"):
                V = [(L, p, a, b) for n, D_, w, L, p, a, b in verd if (n, D_, w) == (nume, d, v)]; csi = lambda t: float(t[0] / max(t[:3].sum(), 1)); fa = [(L, p, int(a[2]), int(b[2])) for L, p, a, b in V if b[2] > a[2]]; cs = [(L, p, round(csi(a), 3), round(csi(b), 3)) for L, p, a, b in V if csi(b) < csi(a)]; pod = [(L, p) for L, p, a, b in V if b[0] < a[0]]; z = [(L, p, "%+.1f pp" % (100 * (b[0] - a[0]) / max(a[:2].sum(), 1))) for L, p, a, b in V if L in (120, 180)]
                V and S("VERDICT COMBINAT", nume, d, "|", v, "| combinații", len(V), "|", "FĂRĂ CREȘTERE" if not fa else "CREȘTERE ÎN %d" % len(fa), "| FA mai mari", fa, "| CSI mai mic", cs, "| detectări mai puține", pod, "| POD la +120, +180", z, "| ratate fără nicio emisie, % din observat", {L: round(100 * float(b[4]) / max(a[:2].sum(), 1), 1) for L, p, a, b in V if p == 2.})


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
