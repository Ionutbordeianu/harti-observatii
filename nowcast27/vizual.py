"""Prezentarea din 31.12.2026: produsul operațional 0–3 h și candidatul NOWCAST PRO 2027 (S-PROG în regim convectiv, înghețat, NEADMIS), pe aceleași emiteri; și caracteristicile meteorologice ale fiecăruia. Doar citește; nu reglează nimic.
   python vizual.py vara FISIER_r_B.npz IESIRE | aduna DOSAR | iarna DOSAR IESIRE
   VARA (cele 13 zile de calibrare, iulie–august 2026): RECONSTRUCȚIE. „Operațional” = metoda paginii 0–3 h (nowcast_lag, neschimbată) rulată pe compozitele refăcute din volumele ANM arhivate, fără polarimetrie; nu este fișierul publicat atunci. Adevărul: aceleași compozite, la ora valabilității.
   IARNA (29–30.12.2026): fișierul REAL publicat de portal (mg_ultima.dat), +30 … +480 min, față de compozitele A calculate din volumele ANM. Aici candidatul nu există: nu se arată nimic în locul lui.
   Caracteristicile: aria (BIAS), cantitatea, maximele, obiectele, deplasarea lor, structura fină (varianța sub 20 km), FSS pe scări, și anticiparea nașterilor convective fără ecou la emitere."""
import base64, collections, datetime as dt, glob, io, json, os, sys
import numpy as np
from scipy.ndimage import binary_dilation, uniform_filter
import evaluator as ev, initiere as ini
UTC = dt.timezone.utc; S = lambda *a: print("VZ|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); TER = (30, 60, 120, 180); PR = (.5, 2., 5.); SC = (1, 5, 11, 21); PRAGURI = (.1, .5, 1, 2, 5, 10, 20, 50); NUME = {"op": "operațional", "pro": "candidat"}
def d2(a): H, W = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2; return a[:H, :W].reshape(H // 2, 2, W // 2, 2).mean((1, 3))
def cod(a): return np.where(np.isfinite(a), np.digitize(np.nan_to_num(a), PRAGURI), 15).astype(np.uint8)      # 0 = sub 0,1; 1 … 8 = clasele; 15 = nemăsurat


def descrie(f, o, D):
    """toate numărătorile unei perechi prognoză–observație pe domeniul D (grila de 2 km). f poate lipsi: atunci nu a anunțat nimic. Sume, ca să se poată aduna pe cazuri"""
    M = D & np.isfinite(o); r = {"px": int(M.sum())}; are = np.isfinite(f); F, O = np.where(are, f, 0.), np.nan_to_num(o); r["fara_emisie"] = int((M & ~are).sum()); r["suma"] = [float(F[M].sum()), float(O[M].sum())]
    for p in PR: a, b = (F >= p) & M, (O >= p) & M; r["t%g" % p] = [int((a & b).sum()), int((~a & b).sum()), int((a & ~b).sum())]
    r["fss"] = [list(ev.fss(F, O, M, 2., n)) for n in SC]; q = lambda x: float(np.percentile(x, 99)) if len(x) >= 25 else None; r["p99"] = [q(F[M][F[M] >= .5]), q(O[M][O[M] >= .5])]
    c = lambda X: np.log10(np.maximum(np.where(M, X, 0), .1)); h = lambda X: float(((c(X) - uniform_filter(c(X), 11, mode="nearest")) ** 2)[M].sum()); r["fin"] = [h(F), h(O)]                                   # structura fină: abaterea de la media pe 22 km, în log10
    x = ev.obiecte(np.where(M, F, np.nan), np.where(M, O, np.nan), M, 2., min_pix=5, dist=5); r["ob"] = [x["lovite"], x["ratate"], x["false"]]; return r


def aduna_d(L):
    r = {}
    for x in L:
        for k, v in x.items():
            if k == "p99": r.setdefault(k, []).append(v)
            else: r[k] = (np.asarray(v, float) + r[k]) if k in r else np.asarray(v, float)
    return r


def rand(r):
    """un rând de caracteristici, din sume"""
    d = lambda a, b: round(float(a / b), 3) if b else None; o = {"px": int(r["px"]), "cantitate": d(*r["suma"]), "fin": d(*r["fin"]), "fss": [d(b - a, b) for a, b in r["fss"]]}
    for p in PR: h, m, f = r["t%g" % p]; o["%g" % p] = {"H": int(h), "M": int(m), "F": int(f), "POD": d(h, h + m), "FAR": d(f, h + f), "CSI": d(h, h + m + f), "BIAS": d(h + f, h + m)}
    a = [x for x in r["p99"] if None not in x]; o["p99"] = [round(float(np.median([x[i] for x in a])), 1) for i in (0, 1)] + [len(a)] if a else None; h, m, f = r["ob"]; o["obiecte"] = {"lovite": int(h), "ratate": int(m), "false": int(f)}; return o


def vara(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg; from regim import Regim; from romania_contur import INELE
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Q, Z = (q[k] for k in ("rate", "cls", "qv", "z")); P = rg.PSL; sh = R.shape[1:]; y0, x0 = P[0].start or 0, P[1].start or 0; de = lambda n: np.where(R[n] == 65535, np.nan, R[n] / 100.).astype(np.float32); zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan); cal = lambda n: np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool)
    def plin(a, gol=np.nan): x = np.full((rg.GH, rg.GW), gol, np.float32); x[P] = a; return x
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(n); return plin(r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan))
    rg.NC_STEPS = 36; rg.load_comp = load_comp; z5 = ini.ancora(f, q["cadre"]); zi = z5.date(); la, lo = rg.GLAT[P], rg.GLON[P]; tr = ini.tara(la, lo, INELE); g = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); D1 = {"România": tr & rg.INSIDE, "Galați 100 km": g <= 100, "Galați 60 km": g <= 60}; DO = {k: d2(v.astype(np.float32)) >= .5 for k, v in D1.items()}
    ad = lambda t: None if t not in KM else np.where(cal(KM[t]), de(KM[t]), np.nan); EM, ST, CD, F1 = [], [], {}, {}
    for h in range(42):
        e = z5 + dt.timedelta(minutes=60 + 30 * h); m = K(e)
        if m not in KM: continue
        try: nc = rg.nowcast(m)
        except Exception: nc = None
        n = KM[m]; r0 = load_comp(m); X = {v: dict.fromkeys(TER) for v in NUME}; or_ = {}
        if nc and nc.get("fc"):
            Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": plin(C[n], 0).astype(np.uint8), "Z": plin(np.where(np.isfinite(zv(n)), zv(n), -np.inf)), "qvalid": plin(cal(n), 0).astype(bool)}; nl = rg.nowcast_lag(nc, Cc)["fc"]; reg = Regim(r0[P], zv(n), cal(n))
            for L in TER:
                o = tuple(np.asarray(nc["steps"][L // 5 - 1][k])[P].astype(np.float32) - w for k, w in ((0, y0), (1, x0))); or_[L] = o; l, s = nl[L // 5 - 1][P], nc["fc"][L // 5 - 1][P]; X["op"][L] = l; X["pro"][L] = np.where((reg.la(L, *o) == 0) & np.isfinite(s), s, l)
            F1[m] = X, or_
        CD[m] = {"acum": cod(d2(np.where(cal(n), de(n), np.nan)))}
        for L in TER:
            t = K(e + dt.timedelta(minutes=L)); o = ad(t)
            if o is None: continue
            o = d2(o); CD[m]["o%d" % L] = cod(o)
            for v in NUME:
                x = np.full(o.shape, np.nan) if X[v][L] is None else d2(X[v][L]); CD[m]["%s%d" % (v, L)] = cod(x)
                for d, M in DO.items():
                    if (np.isfinite(o) & M).sum() >= .5 * M.sum(): ST.append([m, L, v, d, descrie(x, o, M)])
    # inițierea: fiecare naștere sigură, la fiecare termen, din emiterea de dinainte; clasa se judecă din datele emiterii
    tz = lambda k: K(z5 + k * D5); cadre = lambda k: (lambda n: (np.where(cal(n), zv(n), np.nan), np.isfinite(de(n)) & cal(n)))(KM[tz(k)]) if tz(k) in KM else None; memo = {}
    def cm(k):
        if k not in memo: memo[k] = cadre(k); [memo.pop(j) for j in list(memo) if j < k - 12]
        return memo[k]
    yy, xx = np.ogrid[:sh[0], :sh[1]]; NA = []
    for k in range(12, 298):
        for i, j, km2, sig in ini.nasteri(cm, k):
            if not sig or not rg.INSIDE[i, j]: continue
            b = {"t": tz(k), "lat": round(float(la[i, j]), 3), "lon": round(float(lo[i, j]), 3), "km2": km2, "dom": [d for d, w in D1.items() if w[i, j]], "L": {}}; w = (yy - i) ** 2 + (xx - j) ** 2 <= 100
            for L in TER:
                e = z5 + k * D5 - dt.timedelta(minutes=L); e -= dt.timedelta(minutes=e.minute % 30); l = min(TER, key=lambda y: abs(y - ((z5 + k * D5 - e).total_seconds() / 60)))
                if K(e) not in F1: continue
                X, o = F1[K(e)]; n = KM[K(e)]; cl = ini.clasa(np.where(cal(n), de(n), np.nan), np.where(cal(n), zv(n), np.nan), L, float(o[l][0][i, j]), float(o[l][1][i, j])); b["L"][L] = [K(e), cl] + [round(float(np.nanmax(np.where(w, X[v][l], np.nan))), 2) if np.isfinite(X[v][l][w]).any() else None for v in NUME]      # maximul prognozat la 10 km de locul nașterii
            NA.append(b)
    json.dump({"zi": str(zi), "ST": ST, "NA": NA}, open("%s/car_%s.json" % (ies, zi), "w")); np.savez_compressed("%s/harti_%s.npz" % (ies, zi), **{"%s_%s" % (m, k): a for m, x in CD.items() for k, a in x.items()}); S(zi, "emiteri", len(CD), "stări", len(ST), "nașteri", len(NA))


def png(a):
    from PIL import Image
    im = Image.fromarray(a, "P"); im.putpalette([v for i in range(256) for v in (i * 16 % 256,) * 3]); b = io.BytesIO(); im.save(b, "PNG", optimize=True, bits=4); return base64.b64encode(b.getvalue()).decode()
def scrie(nume, x):
    for i in range(0, len(x), 3500): print("VZB|%s|%d|%s" % (nume, i // 3500, x[i:i + 3500]), flush=True)


def aduna(dos):
    J = [json.load(open(p)) for p in sorted(glob.glob(dos + "/**/car_*.json", recursive=True))]; S("zile", len(J), [j["zi"] for j in J]); G = collections.defaultdict(list); E = {}
    for j in J:
        for m, L, v, d, r in j["ST"]: G[d, L, v].append((j["zi"], r)); E[m, L, v, d] = r
    T = {"%s|%d|%s" % k: rand(aduna_d([r for _, r in v])) for k, v in G.items()}
    g = np.random.default_rng(27); zile = sorted({j["zi"] for j in J})                        # intervale pe zile, pentru diferența candidat − operațional
    for d in ("România", "Galați 100 km", "Galați 60 km"):
        for L in TER:
            for p in PR:
                A = {v: np.array([sum((np.array(r["t%g" % p]) for z, r in G[d, L, v] if z == zi), np.zeros(3)) for zi in zile]) for v in NUME}; i = g.integers(0, len(zile), (2000, len(zile))); s = lambda X: (X[..., 0] / (X[..., 0] + X[..., 1]), X[..., 2])
                with np.errstate(all="ignore"): a, b = s(A["op"][i].sum(1)), s(A["pro"][i].sum(1))
                T["%s|%d|dif|%g" % (d, L, p)] = {"dPOD": [round(float(x), 3) for x in np.nanpercentile(b[0] - a[0], [2.5, 97.5])], "dFA": [int(x) for x in np.percentile(b[1] - a[1], [2.5, 97.5])]}
    scrie("caracteristici", json.dumps(T, ensure_ascii=False, separators=(",", ":")))
    NA = [b for j in J for b in j["NA"]]; I = {}
    for d in ("România", "Galați 100 km", "Galați 60 km"):
        for L in TER:
            for cl in ("noua", "intensificare", "adusa"):
                x = [b["L"][str(L)] for b in NA if d in b["dom"] and str(L) in b["L"] and b["L"][str(L)][1] == cl]; I["%s|%d|%s" % (d, L, cl)] = [len(x)] + [sum(y[k] is not None and y[k] >= p for y in x) for k in (2, 3) for p in (2., 5.)]
    scrie("nasteri", json.dumps(I, ensure_ascii=False)); S("nașteri sigure", len(NA))
    # cazurile: alese după REZULTAT, ca să arate și ce merge, și ce nu; regula este fixă și scrisă aici
    cs = lambda r, p: r["t%g" % p][0] / max(sum(r["t%g" % p]), 1); em = sorted({k[0] for k in E}); X = []
    for m in em:
        a, b = E.get((m, 60, "op", "Galați 100 km")), E.get((m, 60, "pro", "Galați 100 km")); c, d = E.get((m, 120, "op", "Galați 100 km")), E.get((m, 120, "pro", "Galați 100 km"))
        if a and c and sum(a["t2"][:2]) >= 200 and sum(c["t2"][:2]) >= 200: X.append((m, (cs(b, 2.) + cs(d, 2.) - cs(a, 2.) - cs(c, 2.)) / 2, b["t5"][2] + d["t5"][2] - a["t5"][2] - c["t5"][2]))
    CZ = []; lua = lambda n, m, w: CZ.append((n, m, w)) if m and all(x[1][:8] != m[:8] for x in CZ) else None
    for n, L in (("favorabil", sorted(X, key=lambda x: -x[1])), ("nefavorabil", sorted(X, key=lambda x: x[1])), ("alarme în plus", sorted(X, key=lambda x: -x[2]))):
        for x in L:
            if {"favorabil": x[1] <= 0, "nefavorabil": x[1] >= 0, "alarme în plus": x[2] <= 0}[n]: break      # dacă nu există un astfel de caz, nu se numește altul așa
            k = len(CZ); lua(n, x[0], "ΔCSI mediu la +60/+120, ≥ 2 mm/h, Galați 100 km: %+.3f; Δ alarme false ≥ 5 mm/h: %+d pixeli" % x[1:])
            if len(CZ) > k: break
    for dom, n in (("România", "inițiere în țară"), ("Galați 100 km", "inițiere la Galați")):
        c = collections.Counter(v[0] for b in NA if dom in b["dom"] for L, v in b["L"].items() if v[1] == "noua" and int(L) in (60, 120))
        for m, k in c.most_common(): 
            q = len(CZ); lua(n, m, "%d nașteri fără niciun ecou la emitere, la +60/+120" % k)
            if len(CZ) > q: break
    S("CAZURI", CZ); H = {}
    for p in glob.glob(dos + "/**/harti_*.npz", recursive=True): H.update({k: p for k in np.load(p).files})
    scrie("cazuri", json.dumps([{"fel": n, "m": m, "motiv": w, "scoruri": {"%d|%s|%s" % (L, v, d): rand(aduna_d([E[m, L, v, d]])) for L in TER for v in NUME for d in ("România", "Galați 100 km") if (m, L, v, d) in E}, "nasteri": [{"t": b["t"], "lat": b["lat"], "lon": b["lon"], "L": int(L), "clasa": v[1], "op": v[2], "pro": v[3]} for b in NA for L, v in b["L"].items() if v[0] == m]} for n, m, w in CZ], ensure_ascii=False, separators=(",", ":")))
    for n, m, _ in CZ:
        for k in ["acum"] + ["%s%d" % (a, L) for L in TER for a in ("o", "op", "pro")]:
            q = "%s_%s" % (m, k)
            if q in H: scrie("harta_" + q, png(np.load(H[q])[q]))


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
    scrie("iarna", json.dumps({"%s|%d" % k: {**rand(aduna_d(v)), "emiteri": len(v)} for k, v in G.items()}, ensure_ascii=False, separators=(",", ":"))); c = sorted(((sum(E[m, 180, "România"]["t0.5"][:2]) + sum(E[m, 360, "România"]["t0.5"][:2]) if (m, 360, "România") in E else -1, m) for m in H if (m, 180, "România") in E), reverse=True); S("cele mai ploioase emiteri", c[:5])
    if c:
        m = c[0][1]; scrie("iarna_caz", json.dumps({"m": m, "scoruri": {"%d|%s" % (L, d): rand(aduna_d([E[m, L, d]])) for L in TE for d in DO if (m, L, d) in E}}, ensure_ascii=False, separators=(",", ":"))); [scrie("iarnah_%s_%s" % (m, k), png(a)) for k, a in H[m].items()]


if __name__ == "__main__": {"vara": vara, "aduna": aduna, "iarna": iarna}[sys.argv[1]](*sys.argv[2:])
