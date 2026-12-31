"""Modelele preantrenate față de metoda paginii și de candidatul înghețat (PROTOCOL_AI.md): python judeca.py zi FISIER_r_B.npz DOSAR_AI DOSAR_VIZ IESIRE | aduna DOSAR
   Aceleași 42 de emiteri, aceleași compozite, același adevăr. Un pixel fără prognoză și o emitere fără prognoză sunt ratate. Calibrare, nu admitere."""
import collections, datetime as dt, glob, hashlib, json, os, sys
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]
from codare import decod, taiata; import vizual as v; from candidat import d2, inghetat1, inghetat2, origine2; from scipy.ndimage import distance_transform_edt, uniform_filter
S = lambda *a: print("AJ|", *a, flush=True); K, D5, UTC, PR = v.K, v.D5, v.UTC, v.PR; PX = PR + (10., 20.); CLI = (.5, 2.5, 10., 50.); ZILE = ("2026-07-01", "2026-07-03", "2026-07-09", "2026-07-12", "2026-07-19", "2026-07-22", "2026-07-27", "2026-08-04", "2026-08-06", "2026-08-20", "2026-08-22", "2026-08-25", "2026-08-27"); LT = (15, 30, 45, 60, 90, 120, 150, 180); LS = (15, 30, 45, 60, 90, 120, 180); LC = (30, 60, 90, 120, 180); DOM = ("Galați 60 km", "Galați 100 km", "România"); FIX = ("202607221100", "202607191400", "202608271600", "202608060830", "202607031000")      # aceleași cinci emiteri ca în pagina de până acum
DOAR = os.environ.get("DOAR"); GOL = 50.; STR3 = ("departe", "langa", "necomun")                       # km până la cel mai apropiat pixel nemăsurat în cadrele de intrare; vezi PROTOCOL_AI, „Golurile”
f0 = lambda a: np.where(np.isfinite(a), a, -1.)


def prima_ora(f, pas):
    """ploaia primei ore, mm: fiecare imagine ține `pas` minute, intervalul pe care îl încheie. Numai pașii proprii ai modelului și numai cu toți prezenți: un pas lipsă = cumul lipsă, nu cumul mai mic"""
    assert 60 % pas == 0; return np.sum([f(m // 5) * (pas / 60.) for m in range(pas, 61, pas)], 0)


def zi(f, dai, dviz, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg, initiere as ini; from regim import Regim; from romania_contur import INELE
    P = rg.PSL; la, lo = rg.GLAT[P], rg.GLON[P]; IN = rg.INSIDE; tr = ini.tara(la, lo, INELE); g = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); D1 = {"Galați 60 km": g <= 60, "Galați 100 km": g <= 100, "România": tr & IN}; z0 = ini.ancora(f, np.load(f)["cadre"]); zz = str(z0.date()); os.makedirs(ies, exist_ok=True)
    ro = d2(IN.astype(np.float32)) == 1; gk = np.hypot((d2(la) - 45.43) * 110.57, (d2(lo) - 28.05) * 78.2); D2 = {"România": ro & (d2(tr.astype(np.float32)) >= .5), "Galați 100 km": ro & (gk <= 100), "Galați 60 km": ro & (gk <= 60)}; NR5 = {"România": "Romania", "Galați 100 km": "Galati", "Galați 60 km": "Galati 60 km"}
    AI = {}; META = {}
    for p in sorted(glob.glob(dai + "/**/*_%s.npz" % zz, recursive=True)): n = os.path.basename(p)[:-15]; AI[n] = np.load(p); META[n] = json.loads(str(AI[n]["meta"])); S(zz, n, META[n])
    ISTORIC = {"pagina": list(range(-25, 1, 5)), **{n: META[n].get("istoric_min") or {"irene": list(range(-25, 1, 5)), "irene36": list(range(-25, 1, 5)), "dgmr": [-15, -10, -5, 0], "rainnet": [-15, -10, -5, 0]}[n] for n in AI}}; EM = []
    par = lambda a: a[:a.shape[0] // 2 * 2, :a.shape[1] // 2 * 2]; ext = lambda a: np.pad(a, ((0, la.shape[0] - a.shape[0]), (0, la.shape[1] - a.shape[1])), constant_values=np.nan); C, IND = (collections.defaultdict(lambda: np.zeros(4, np.int64)) for _ in range(2)); STR, CEL, NA, CT, PB, HR = [], [], [], [], [], {}; M2, FS = {}, {}; CLS = collections.defaultdict(lambda: np.zeros((5, 5), np.int64)); nr = collections.Counter(); GA = {}; ctx = {}
    def produse(m, q=None):
        """{nume: funcția pas → câmp la 1 km, sau None dacă modelul nu ajunge acolo}"""
        X = {}
        if q is not None:
            k, n, nc, KM, de, zv, cal = (q[x] for x in ("k", "n", "nc", "KM", "de", "zv", "cal")); e = z0 + k * D5; acum = np.where(cal(n), de(n), np.nan); X["persistenta"] = lambda j: acum; ist = all(K(e - j * D5) in KM for j in (1, 2))
            if nc and nc.get("fc") and ist:
                r0 = q["load_comp"](m); full = lambda a, gol: (lambda x: (x.__setitem__(P, a), x)[1])(np.full((rg.GH, rg.GW), gol, np.float32)); Cc = {"rate": r0, "valid": np.isfinite(r0), "cls": full(q["C"][n], 0).astype(np.uint8), "Z": full(np.where(np.isfinite(zv(n)), zv(n), -np.inf), np.nan), "qvalid": full(cal(n), 0).astype(bool)}; nl = rg.nowcast_lag(nc, Cc)["fc"]; reg = Regim(r0[P], zv(n), cal(n)); X["pagina"] = lambda j: nl[j - 1][P]; mem = {}
                def pro(j):
                    if j not in mem: M2[m, j], a = inghetat2(nl[j - 1][P], nc["fc"][j - 1][P], reg, 5 * j, origine2([nc["steps"][j - 1][c][P] for c in (0, 1)], q["y0"], q["x0"])); mem[j] = ext(inghetat1(nl[j - 1][P], nc["fc"][j - 1][P], a))
                    return mem[j]
                X["candidat"] = pro
        MA = IN & ctx["cal"](ctx["KM"][m]) if m in ctx["KM"] else IN & False      # unde ultima imagine lipsește, rețeaua a primit 0: acolo nu are prognoză, deci nici alarme false „evitate”
        for n, Z in AI.items():
            for s in ("membru", "medie", "pmm", "z0", "unic"):
                c = "%s_%s" % (m, s)
                if c in ctx.setdefault("chei " + n, set(Z.files)):
                    Y = Z[c]
                    if taiata(Y): S(m, n, s, "NEVALIDĂ: valori tăiate la 600 mm/h, pixeli-pași", int(((Y >= 60000) & (Y != 65535)).sum()), "| se judecă drept fără prognoză"); continue
                    X["%s %s" % (n, s)] = (lambda Y, i: lambda j: (np.where(MA, decod(Y[i(j)]), np.nan) if i(j) >= 0 else np.full(MA.shape, np.nan)).astype(np.float32) if i(j) < len(Y) else None)(Y, (lambda pas: lambda j: j * 5 // pas - 1)(META[n].get("pas", 5)))
        return X
    TOT = ["persistenta", "pagina", "candidat"] + ["%s %s" % (n, s) for n in AI for s in ("membru", "medie", "pmm", "z0", "unic") if any(k.endswith("_" + s) for k in AI[n].files)]; PAS = {n: META[n]["pasi"] for n in AI}; maxp = lambda n: PAS.get(n.split(" ")[0], 36); are = lambda n, L: L <= 5 * maxp(n) and L % META.get(n.split(" ")[0], {}).get("pas", 5) == 0      # un model la 10 minute nu are +15 și +45; între pași, la nașteri și cutii, ține ultima imagine
    def adevar(t): KM, de, cal = ctx["KM"], ctx["de"], ctx["cal"]; return np.where(cal(KM[t]), de(KM[t]), np.nan) if t in KM else None
    def scor(m, X):
        e = dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC); gol = np.full(la.shape, np.nan)
        def langa(minute):
            """pixelii aflați la cel mult GOL km de o lipsă în ORICARE din cadrele cerute; un cadru lipsă = lipsă peste tot"""
            g_ = ~IN
            for t in (K(e + dt.timedelta(minutes=x)) for x in minute): g_ = g_ | (~ctx["cal"](ctx["KM"][t]) if t in ctx["KM"] else True)
            return d2((distance_transform_edt(~g_) <= GOL).astype(np.float32)) > 0
        LG = langa(sorted(set().union(*ISTORIC.values()))); NAT = {n: langa(h) for n, h in ISTORIC.items() if n != "pagina"}      # comun: reuniunea istoriilor, aceiași pixeli pentru toți; nativ: istoria fiecărei rețele, cu portalul alături
        for L in LT:
            o1 = adevar(K(e + dt.timedelta(minutes=L)))
            if o1 is None: nr["fără adevăr +%d" % L] += 1; continue
            o = d2(o1); j = L // 5; ok = {d: np.isfinite(o)[M].mean() >= .5 for d, M in D2.items()}
            Y1 = {n: X[n](j) if n in X else gol for n in TOT if are(n, L)}; Y2 = {n: M2.pop((m, j)) if n == "candidat" and (m, j) in M2 else d2(f1) for n, f1 in Y1.items()}; com = np.logical_and.reduce([np.isfinite(x) for x in Y2.values()]); PS = {"departe": com & ~LG, "langa": com & LG, "necomun": ~com}
            for n, f1 in Y1.items():
                f2 = Y2[n]; cod = v.cod(f2)
                if m in FIX and L in LS: HR["%s_%s_%d" % (m, n, L)] = cod
                for d, M in D2.items():
                    if not ok[d]: continue
                    w = M & np.isfinite(o)
                    if m in FIX and L in LS: FS["%s|%d|%s|%s" % (m, L, n, d)] = [[int(x) for x in ((w & a & b).sum(), (w & ~a & b).sum(), (w & a & ~b).sum())] for p in PR for a, b in ((f0(f2) >= p, f0(o) >= p),)]
                    for s, q_ in PS.items():
                        z = w & q_; IND[d, L, n, s] += [z.sum(), (z & ~np.isfinite(f2)).sum(), (z & ~np.isfinite(f2) & (f0(o) >= .5)).sum(), n not in X and s == "necomun"]
                        for p in PX: a, b = f0(f2) >= p, f0(o) >= p; C[d, L, n, p, s] += [(z & a & b).sum(), (z & ~a & b).sum(), (z & a & ~b).sum(), (z & ~a & ~b).sum()]
                    for r_, G_ in NAT.items():
                        if n != "pagina" and n.split(" ")[0] != r_: continue
                        for s, q_ in (("departe:" + r_, com & ~G_), ("langa:" + r_, com & G_)):
                            z = w & q_
                            for p in PR: a, b = f0(f2) >= p, f0(o) >= p; C[d, L, n, p, s] += [(z & a & b).sum(), (z & ~a & b).sum(), (z & a & ~b).sum(), (z & ~a & ~b).sum()]
                kf, ko = np.digitize(f0(f2), CLI), np.digitize(f0(o), CLI)
                for d, M in D2.items():
                    if ok[d]: w = M & np.isfinite(o) & com; CLS[d, L, n] += np.bincount(ko[w] * 5 + kf[w], minlength=25).reshape(5, 5)      # rândul = observat, coloana = prognozat; numai pixelii comuni
                if L in LS:
                    for d, M in D1.items():
                        if np.isfinite(o1[M]).mean() >= .5: STR.append([m, L, n, d, v.descrie(f1, o1, M, v.SC1, 21)])
                if L in LC:
                    for d, M in D1.items():
                        if np.isfinite(o1[M]).mean() >= .5: CEL.append([m, L, n, d, v.celule(f1, o1, M & np.isfinite(o1), tot=True)])
            if m in FIX and L in LS: HR["%s_radar_%d" % (m, L)] = v.cod(o)
            for n in AI:                                     # probabilitatea: 0 … 1, pe pixeli de 2 km; referința = metoda paginii, 0 sau 1
                c = "%s_prob" % m; i = L // 15 - 1
                if c not in ctx["chei " + n] and L <= 5 * PAS[n]: nr["fără probabilitate %s +%d" % (n, L)] += 1
                if c in ctx["chei " + n] and L <= 5 * PAS[n]:
                    q0 = AI[n][c][i]; mb = META[n]["membri"]; fp = q0 == 255; assert isinstance(mb, int) and mb >= 2 and q0.dtype.kind in "iu" and 0 <= int(q0.min()) and int(np.where(fp, 0, q0).max()) <= mb and (fp.any(0) == fp.all(0)).all() and not (q0[1:] > q0[:-1]).any(), "probabilitate nevalidă: %s %s +%d" % (n, m, L)
                    pb = np.where(fp, np.nan, q0 / mb); r = d2(X["pagina"](j)) if "pagina" in X else np.full(o.shape, np.nan)
                    for d, M in D2.items():
                        w0 = M & np.isfinite(o); w = w0 & com & np.isfinite(pb[0])                  # aceeași mască pentru rețea și pentru portal: măsurat, la intrare și la termen, și prognozat de toți
                        nr["Brier %s +%d %s: pixeli scoși, necomuni" % (n, L, d)] += int((w0 & ~com).sum())
                        if not ok[d] or not w.any(): continue
                        for a, p in enumerate(PR): y = o[w] >= p; q_ = pb[a][w]; b = np.round(q_ * 10).astype(int); PB.append([n, L, d, p, int(w.sum()), float(((q_ - y) ** 2).sum()), float(((f0(r)[w] >= p) != y).sum()), np.bincount(b, minlength=11).tolist(), np.bincount(b, y, 11).tolist()])
    fac = set()
    def la_emitere(q):
        m, k = q["m"], q["k"]
        if DOAR and m != DOAR: return
        ctx.update({x: q[x] for x in ("KM", "de", "cal")}); X = produse(m, q); fac.add(m); EM.append(m); nr["emiteri"] += 1; nr["fără metoda paginii"] += "pagina" not in X; [nr.__setitem__("fără " + n, nr["fără " + n] + 1) for n in TOT if n not in X]
        if (k - 12) // 6 < 42:
            scor(m, X)
            if m in FIX: HR["%s_acum_0" % m] = v.cod(d2(np.where(q["cal"](q["n"]), q["de"](q["n"]), np.nan)))
        if (k - 12) % 12 == 0:                               # emiterile la fix, 06 … 05 UTC: prima oră a fiecăreia, adunate pe ziua pluviometrică
            for n in TOT:
                s = prima_ora(X[n], META.get(n.split(" ")[0], {}).get("pas", 5)) if n in X else np.full(la.shape, np.nan); a = GA.setdefault(n, [np.zeros(la.shape), np.zeros(la.shape, int)]); a[0] += np.nan_to_num(s); a[1] += np.isfinite(s)
        rz = lambda j: tuple(np.asarray(q["pasi"][j - 1][c])[P] - (q["y0"], q["x0"])[c] for c in (0, 1)); yy, xx = np.ogrid[:la.shape[0], :la.shape[1]]
        for kb, i, j, km2, sig, mo in q["EV"]:               # nașterile, la timpul efectiv
            l = kb - k
            if not sig or not 1 <= l <= 36 or not IN[i, j]: continue
            o = (i, j) if q["pasi"] is None else tuple(float(w[i, j]) for w in rz(l)); w = (yy - i) ** 2 + (xx - j) ** 2 <= 100; NA.append({"t": K(z0 + kb * D5), "e": m, "l": 5 * l, "L": -(-l // 6) * 30, "lat": round(float(la[i, j]), 3), "lon": round(float(lo[i, j]), 3), "dom": [d for d, z_ in D1.items() if z_[i, j]], "clasa": ini.clasa(q["rate"], q["z"], 5 * l, *o), "p": {n: None if l > maxp(n) else round(float(np.nanmax(f0(X[n](l))[w])), 2) if n in X else 0. for n in TOT}})
        for b, L in enumerate(ini.TER):                  # cutiile fără naștere, din aceleași clase
            for n in TOT:
                if L // 5 > maxp(n): continue
                F = np.max([f0(q["pe"](X[n](i))).max(1) for i in range(L // 5 - 5, L // 5 + 1)], 0) if n in X else None
                for d in D1:
                    for c in range(3): u = q["DC"][d] & (q["X"][b] == c) & ~q["tare"] & (q["Y"][b] == 0); CT.append([d, L, ini.CLASE[c], n, int(u.sum()), int((F[u] >= 2).sum()) if F is not None else 0])
    tmp = ies + "/_ini"; os.makedirs(tmp, exist_ok=True); ini.ruleaza(f, tmp, None, la_emitere)
    for h in range(42):
        m = K(z0 + dt.timedelta(hours=1, minutes=30 * h))
        if m not in fac and not DOAR: nr["fără cadru la emitere"] += 1; scor(m, {})
    try: pl = [] if DOAR else pluvio(z0, GA, la, lo, D1)
    except Exception as x: pl = []; nr["PLUVIOMETRE NEPRELUATE"] += 1; S(zz, "pluviometre nepreluate:", repr(x)[:200])
    c2 = collections.defaultdict(lambda: np.zeros(2, np.int64)); [c2.__setitem__(tuple(x[:4]), c2[tuple(x[:4])] + x[4:]) for x in CT]; idt = [0, 0]; p = glob.glob(dviz + "/**/car_%s.json" % zz, recursive=True)
    if p:                                                    # controlul: metoda paginii și candidatul, față de tabelele rundei 5
        J = json.load(open(p[0]))["ID"]
        CT_ = collections.defaultdict(lambda: np.zeros(4, np.int64)); [CT_.__setitem__(k[:4], CT_[k[:4]] + x) for k, x in C.items() if k[4] in STR3]
        for (d, L, n, pr), x in CT_.items():
            if n in ("pagina", "candidat") and L in v.TOATE and pr in PR: idt[1] += 1; idt[0] += J["%s|%d|%s|%g" % (NR5[d], L, {"pagina": "lag", "candidat": "inghetat"}[n], pr)] == x.tolist()
    json.dump({"zi": zz, "C": [[*k, *map(int, x)] for k, x in C.items()], "CLS": [[*k, x.ravel().tolist()] for k, x in CLS.items()], "produse": TOT, "emiteri": EM, "IND": [[*k, *map(int, x)] for k, x in IND.items()], "FS": FS, "STR": STR, "CEL": CEL, "NA": NA, "CT": [[*k, *map(int, x)] for k, x in c2.items()], "PB": PB, "pluvio": pl, "nr": nr, "meta": META, "identitate": idt, "sha": hashlib.sha256(open(f, "rb").read()).hexdigest()}, open("%s/ai_%s.json" % (ies, zz), "w")); np.savez_compressed("%s/harti_%s.npz" % (ies, zz), **HR); __import__("shutil").rmtree(tmp); S(zz, "GATA", dict(nr), "| identice cu runda 5: %d din %d" % tuple(idt), "| nașteri", len(NA), "| stații", len(pl))


def pluvio(z0, GA, la, lo, D1):
    """[(domenii, pluviometrul 06–06 UTC, {produs: suma primelor ore, mm})], numai stațiile cu toate cele 24 de ore la toate produsele. Compară 24 de prognoze de o oră, nu o prognoză de 24 de ore"""
    import csv, io, vara_referinta as vr
    z = z0.date(); ST = {str(f.get("id") or f["properties"].get("id")): (f["properties"]["lat"], f["properties"]["lon"]) for f in json.loads(vr.ia(vr.B_ + "stations.geojson"))["features"]}; R = list(csv.DictReader(io.StringIO(vr.ia(vr.B_ + "by_year/%d.csv" % z.year).decode("utf8", "replace")))); idc = next(k for k in R[0] if k in ("wsi", "id", "station_id", "station", "wigos_id", "code")); O = []
    for r in R:
        if r["date"][:10] != str(z) or r["qc"].strip() != "0" or r["r"] in ("", "-999", "-999.0") or r[idc] not in ST: continue
        a, o = ST[r[idc]]; i, j = int(round((a - la[0, 0]) / (la[1, 0] - la[0, 0]))), int(round((o - lo[0, 0]) / (lo[0, 1] - lo[0, 0])))
        if 0 <= i < la.shape[0] and 0 <= j < la.shape[1] and all(x[1][i, j] == 24 for x in GA.values()): O.append([[d for d, M in D1.items() if M[i, j]], float(r["r"]), {n: round(float(x[0][i, j]), 2) for n, x in GA.items()}])
    return O


def pereche(J):
    """(zilele judecate, lipsurile, complet). Manifestul este fixat dinainte: ZILE, produsele din ASTEPTATE și cele 48 de emiteri ale fiecărei zile. Nu se deduce din ce s-a găsit. O zi străină nu ține locul uneia lipsă; o zi dublă este o eroare"""
    A = [x for x in os.environ.get("ASTEPTATE", "").split(",") if x]; z = [j["zi"] for j in J]; assert len(set(z)) == len(z), "zile duble"; h = lambda zi: [K(dt.datetime.fromisoformat(zi) + dt.timedelta(hours=6, minutes=30 * k)) for k in range(48)]; lp = {j["zi"]: [n for n in A if n not in j["produse"]] for j in J}
    lipsa = {"manifest": A or "LIPSĂ: produsele așteptate nu sunt fixate", "zile fără rezultat": [x for x in ZILE if x not in z], "zile străine, scoase": [x for x in z if x not in ZILE], "produse lipsă": {k: x for k, x in lp.items() if x}, "emiteri lipsă": {j["zi"]: [x for x in h(j["zi"]) if x not in j.get("emiteri", [])] for j in J if j["zi"] in ZILE and set(h(j["zi"])) - set(j.get("emiteri", []))}}
    B = [j for j in J if j["zi"] in ZILE and not lp[j["zi"]]]; return B, lipsa, bool(A) and {j["zi"] for j in B} == set(ZILE) and not lipsa["zile străine, scoase"] and not lipsa["emiteri lipsă"]


def aduna(dos):
    J, LP, GATA = pereche([json.load(open(p)) for p in sorted(glob.glob(dos + "/**/ai_*.json", recursive=True))]); S("LIPSĂ:", LP, "| zile judecate", len(J), "din", len(ZILE), "| COMPLET" if GATA else "| INCOMPLET: niciun verdict"); assert J; Z = [j["zi"] for j in J]; S("zile", len(J), Z, "| identice cu runda 5: %d din %d" % (sum(j["identitate"][0] for j in J), sum(j["identitate"][1] for j in J)), "| meta", J[0]["meta"]); nr = sum((collections.Counter(j["nr"]) for j in J), collections.Counter()); S(dict(nr)); g = np.random.default_rng(27); ix = g.integers(0, len(J), (2000, len(J))); dv = lambda a, b: np.divide(a, b, out=np.full(np.shape(a), np.nan), where=np.asarray(b) != 0); ic = lambda x: [round(float(y), 3) for y in np.nanpercentile(x, [2.5, 97.5])] if np.isfinite(x).any() else None; T = {}; D = {}
    Xs = collections.defaultdict(lambda: np.zeros((len(J), 4), np.int64)); TS = {}
    for i, j in enumerate(J):
        for d, L, n, p, s, *r in j["C"]:
            for s_ in (s,) if s not in STR3 else (s, "toate") + (("comun",) if s != "necomun" else ()): Xs[s_, d, L, n, p][i] += r
    for (s, d, L, n, p), x in sorted(Xs.items(), key=str):
        T = TS.setdefault(s, {}); h, m, f, t = x.sum(0); T["%s|%d|%s|%g" % (d, L, n, p)] = {"H": int(h), "M": int(m), "F": int(f), "POD": round(h / max(h + m, 1), 4), "FAR": round(f / max(h + f, 1), 4), "CSI": round(h / max(h + m + f, 1), 4), "BIAS": round((h + f) / max(h + m, 1), 3)}
        if n != "pagina": a, b = Xs[s, d, L, "pagina", p][ix].sum(1), x[ix].sum(1); T["%s|%d|%s|%g" % (d, L, n, p)].update(dPOD=ic(dv(b[:, 0], b[:, 0] + b[:, 1]) - dv(a[:, 0], a[:, 0] + a[:, 1])), dF=[int(y) for y in np.percentile(b[:, 2] - a[:, 2], [2.5, 97.5])], dCSI=ic(dv(b[:, 0], b[:, :3].sum(1)) - dv(a[:, 0], a[:, :3].sum(1))))
    IN_ = collections.defaultdict(lambda: np.zeros(4, np.int64)); [IN_.__setitem__("%s|%d|%s|%s" % (d, L, n, s), IN_["%s|%d|%s|%s" % (d, L, n, s)] + r) for j in J for d, L, n, s, *r in j["IND"]]; T = TS["toate"]
    N = [n for n in dict.fromkeys(k.split("|")[2] for k in T)]
    for s, T in ((s, TS[s]) for s in (*(x for x in ("toate", "comun", "departe", "langa", "necomun") if x in TS), *sorted(x for x in TS if ":" in x))):
      for d in DOM:
        for L in LT:
            for p in PX if ':' not in s else PR: S("%s +%d %s ≥ %g |" % (s, L, d, p), " | ".join("%s POD %.3f FA %d CSI %.3f%s" % (n, r["POD"], r["F"], r["CSI"], "" if n == "pagina" else " dPOD %s dFA %s dCSI %s" % (r["dPOD"], r["dF"], r["dCSI"])) for n in N if (r := T.get("%s|%d|%s|%g" % (d, L, n, p)))))
    T = TS["toate"]
    for k, x in sorted(IN_.items()): S("INDISPONIBIL [pixeli judecați, fără prognoză, din ei cu ploaie ≥ 0,5, emiteri fără prognoză]", k, x.tolist())
    G = collections.defaultdict(list); [G[d, L, n].append(r) for j in J for m, L, n, d, r in j["STR"]]; ST = {}
    for (d, L, n), r in G.items(): com = [x["p99"] for x in r if None not in x["p99"]]; q = v.rand(v.aduna_d(r)); ST["%s|%d|%s" % (d, L, n)] = {"fss": q["fss"], "fin": q["fin"], "cantitate": q["cantitate"], "p99": [round(float(np.median(x)), 1) for x in zip(*com)] if com else None, "n99": len(com), "dispare": sum(x["p99"][0] is None for x in r if x["p99"][1] is not None), "cu_ploaie": sum(x["p99"][1] is not None for x in r)}
    G = collections.defaultdict(lambda: np.zeros(9)); [G.__setitem__((d, L, n), G[d, L, n] + r) for j in J for m, L, n, d, r in j["CEL"]]; CE = {"%s|%d|%s" % k: {"observate": int(r[0]), "prognozate": int(r[1]), "perechi": int(r[2]), "distanta_km": round(float(r[5] / max(r[2], 1)), 1), "maxim": round(float(2 ** (r[7] / max(r[2], 1))), 2), "arie": round(float(2 ** (r[6] / max(r[2], 1))), 2)} for k, r in G.items()}
    NAS = {}
    for d in DOM:
        for c in ("noua", "intensificare", "adusa"):
            for L in (30, 60, 90, 120, 150, 180):
                x = [b for j in J for b in j["NA"] if d in b["dom"] and b["clasa"] == c and b["L"] == L]; NAS["%s|%d|%s" % (d, L, c)] = {"n": len(x), "zile": len({b["t"][:8] for b in x}), "prinse": {n: sum(b["p"][n] >= 2 for b in x) for n in N if all(b["p"].get(n) is not None for b in x)}}
    CT = collections.defaultdict(lambda: np.zeros(2, np.int64)); [CT.__setitem__("%s|%d|%s|%s" % (d, L, c, n), CT["%s|%d|%s|%s" % (d, L, c, n)] + r) for j in J for d, L, c, n, *r in j["CT"]]; PB = {}
    G = collections.defaultdict(list); [G[n, L, d, p].append(r) for j in J for n, L, d, p, *r in j["PB"]]
    for (n, L, d, p), r in G.items(): a = sum(np.array(x[3]) for x in r); b = sum(np.array(x[4]) for x in r); k = sum(x[0] for x in r); PB["%s|%d|%s|%g" % (n, L, d, p)] = {"brier": round(sum(x[1] for x in r) / k, 5), "brier_pagina": round(sum(x[2] for x in r) / k, 5), "frecventa": round(float(b.sum() / k), 5), "fiabilitate": [[i / 10, int(a[i]), round(float(b[i] / a[i]), 3) if a[i] else None] for i in range(11)]}
    CL = collections.defaultdict(lambda: np.zeros((5, 5), np.int64)); [CL.__setitem__("%s|%d|%s" % (d, L, n), CL["%s|%d|%s" % (d, L, n)] + np.reshape(x, (5, 5))) for j in J for d, L, n, x in j["CLS"]]; NC = ("fără", "slabă", "moderată", "puternică", "violentă")
    for k, x in sorted(CL.items()): S("CLASE, observat →", k, {NC[i]: {"pixeli": int(x[i].sum()), "aceeași clasă": round(float(x[i, i] / x[i].sum()), 3) if x[i].sum() else None, "prinsă ≥ 0,5": round(float(x[i, 1:].sum() / x[i].sum()), 3) if x[i].sum() else None, "prognozați": int(x[:, i].sum()), "din ei fără ploaie": int(x[0, i])} for i in range(1, 5)})
    PL = {}
    for d in DOM:
        Y = [(o, x) for j in J for dm, o, x in j["pluvio"] if d in dm]
        if not Y: continue
        o = np.array([y[0] for y in Y])
        for n in Y[0][1]: f = np.array([y[1][n] for y in Y]); PL["%s|%s" % (d, n)] = {"perechi": len(o), "pluviometru": round(float(o.mean()), 2), "prognoza": round(float(f.mean()), 2), "mae": round(float(abs(f - o).mean()), 2), **{"%g" % p: [int(((o >= p) & (f >= p)).sum()), int(((o >= p) & (f < p)).sum()), int(((o < p) & (f >= p)).sum())] for p in (1, 10, 20)}}
    for nume, q in (("STRUCTURA", ST), ("CELULE", CE), ("NAȘTERI", NAS), ("PLUVIO", PL), ("PROB", {k: {a: b for a, b in x.items()} for k, x in PB.items()})):
        for k, x in sorted(q.items()): S(nume, k, x)
    for k, x in sorted(CT.items()): S("CUTII FĂRĂ NAȘTERE", k, x.tolist())
    H = {}
    for p in glob.glob(dos + "/**/harti_*.npz", recursive=True): z = np.load(p); H.update({k: v.png(z[k]) for k in z.files})
    v.pune("ai", {"lipsa": LP, "complet": GATA, "clase": {k: x.tolist() for k, x in CL.items()}, "zile": Z, "tabele": TS, "indisponibil": {k: x.tolist() for k, x in IN_.items()}, "structura": ST, "celule": CE, "nasteri": NAS, "cutii": {k: x.tolist() for k, x in CT.items()}, "prob": PB, "pluvio": PL, "harti": H, "caz_scor": {k: x for j in J for k, x in j.get("FS", {}).items()}, "nr": nr, "meta": J[0]["meta"], "identitate": [sum(j["identitate"][i] for j in J) for i in (0, 1)]})
if __name__ == "__main__": {"zi": zi, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
