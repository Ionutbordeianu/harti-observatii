"""Condițiile auditului 8200259908, punctele 1–2: cât se pierde fără polarimetrie, pe volume ANM complete și identice. Copie de cercetare; motorul (radar_galati.py de pe main) este importat neschimbat, numai cititorul de volume
   refuză mărimile pe care arhiva din vara 2026 nu le are. Lipsa rămâne lipsă (NaN), niciodată zero sau o valoare presupusă. TH nu este folosit de motor.
     A = dBZ, ZDR, KDP, RhoHV, V      B = dBZ, V      C = dBZ
   python ablatie_radar.py alege IESIRE | bloc START IESIRE | ruleaza VARIANTA START IESIRE | judeca DOSAR
   alege: blocurile de 6 h, NUMAI din pluviometrele orare, înaintea citirii radarului. ruleaza: aceeași ordine de prelucrare ca radar_galati.main, fără corecția cu pluviometrele (deci pluviometrele rămân independente)."""
import datetime as dt, glob, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("AB|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); H1 = dt.timedelta(hours=1); VAR = {"A": ("dBZ", "V", "ZDR", "KDP", "RhoHV"), "B": ("dBZ", "V"), "C": ("dBZ",)}
INCALZIRE, EMITERI, COADA = 1, 6, 3                          # ore: încălzirea stărilor, emiterile la :00 și :30, coada pentru verificarea la +3 h
LS, LL = (15, 30, 60, 90, 120), (15, 30, 60, 90, 120, 150, 180)


def pluvio():
    """{oră UTC: {stație: mm în ora încheiată atunci}}, {stație: (lat, lon)}; numai valorile măsurate"""
    A = json.load(open("arhiva_orara.json", encoding="utf-8")); st = json.loads(open("data/stations.js", encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]; P = {s[0]: (float(s[3]), float(s[2])) for s in st}; O = {}
    for s, q in A.items():
        if s in P:
            for t, r in q.items():
                if len(r) > 4 and r[4] is not None and 0 <= float(r[4]) < 200: O.setdefault(dt.datetime.strptime(t, "%Y-%m-%dT%H").replace(tzinfo=UTC), {})[s] = float(r[4])
    return O, P


def alege(ies):
    O, P = pluvio(); acum = dt.datetime.now(UTC); t0 = (acum - dt.timedelta(hours=66)).replace(minute=0, second=0, microsecond=0); t1 = acum - dt.timedelta(hours=COADA, minutes=40); gl = {s for s, (a, o) in P.items() if np.hypot((a - 45.43) * 110.57, (o - 28.05) * 78.2) <= 100}; B = []
    while t0.hour % 6: t0 += H1
    while t0 + 6 * H1 <= t1:
        X = [O.get(t0 + (h + 1) * H1, {}) for h in range(6)]; n = sum(len(x) for x in X)
        if n >= 6 * 100: B.append({"start": K(t0), "n": n, "umed": sum(v >= .1 for x in X for v in x.values()) / n, "ge2": sum(v >= 2 for x in X for v in x.values()), "gl": sum(v >= .1 for x in X for s, v in x.items() if s in gl)})
        else: S("bloc fără destule stații:", t0, n)
        t0 += 6 * H1
    for b in B: S(b)
    A = {}
    for fel, L in (("cel mai umed în țară", sorted(B, key=lambda b: (-b["umed"], b["start"]))), ("cel mai intens", sorted(B, key=lambda b: (-b["ge2"], b["start"]))), ("cel mai umed la Galați", sorted(B, key=lambda b: (-b["gl"], b["start"]))), ("cel mai uscat", sorted(B, key=lambda b: (b["umed"], b["start"])))):
        x = next((b for b in L if b["start"] not in A), None)
        if x: A[x["start"]] = fel
    S("ales:", A); os.makedirs(ies, exist_ok=True); json.dump({"blocuri": B, "ales": A}, open(ies + "/blocuri.json", "w"), ensure_ascii=False)
    if os.environ.get("GITHUB_OUTPUT"): open(os.environ["GITHUB_OUTPUT"], "a").write("blocuri=%s\n" % json.dumps(sorted(A)))


def cadre(start): t = dt.datetime.strptime(start, "%Y%m%d%H%M").replace(tzinfo=UTC); return t, [t - INCALZIRE * H1 + k * D5 for k in range(12 * (INCALZIRE + EMITERI + COADA) + 1)]


def bloc(start, ies):
    import hashlib, urllib.request as U, radar_galati as rg
    t, C = cadre(start); V = set(map(K, C)); d = os.path.abspath(ies + "/nativ"); os.makedirs(d); F = []
    for c in rg.RCODES:
        for ts, pr in rg.listing(c).items():
            if ts[:12] in V: F += [(c, ts, p) for p in VAR["A"] if p in pr]
    def adu(x):
        n = "%s_%s%s.hdf" % x
        for k in range(4):
            try:
                with U.urlopen(U.Request(rg.SRC + x[0] + "/" + n, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=90) as r: b = r.read(); assert len(b) == int(r.headers["Content-Length"])
                open(d + "/" + n, "wb").write(b); return n, len(b), hashlib.sha256(b).hexdigest()
            except Exception as e: er = e; time.sleep(3 * (k + 1))
        return n, 0, repr(er)
    with ThreadPoolExecutor(6) as ex: M = list(ex.map(adu, sorted(F)))
    json.dump({n: [o, h] for n, o, h in M}, open(ies + "/manifest.json", "w")); S(start, "fișiere", len(M), "GB %.2f" % (sum(o for _, o, _ in M) / 1e9), "neaduse", [m for m in M if not m[1]][:3], "| cadre × radare complete:", len(M) / 5, "din", len(C) * len(rg.RCODES))


def ruleaza(var, start, ies):
    os.environ["RADAR_LOCAL"] = os.path.abspath(ies + "/nativ"); import logging; logging.basicConfig(level=logging.ERROR); import radar_galati as rg
    citeste = rg.read_volume; stat = {"refuzate": 0}
    def read_volume(code, ts, prod, names):
        if prod != "Height" and prod not in VAR[var]: stat["refuzate"] += 1; raise FileNotFoundError("mărime absentă în varianta %s: %s" % (var, prod))
        return citeste(code, ts, prod, names)
    rg.read_volume = read_volume; t0, C = cadre(start); L = {c: {ts[:12]: ts for ts, p in rg.listing(c).items() if set(VAR["A"]) <= p} for c in rg.RCODES}; ml, vpr = {}, {}; R, CL, QV, Z, KM, F = [], [], [], [], [], {}; t9 = time.time(); fl_ = []; nml = 0
    for n, t in enumerate(C):
        m = K(t); are = [c for c in rg.RCODES if m in L[c]]; per = {}
        def unu(c):
            try: return c, rg.process_radar(c, L[c][m], n % 6 == 0)
            except Exception as e: S(var, m, c, "necitit:", repr(e)[:120]); return c, None
        with ThreadPoolExecutor(2) as ex: got = list(ex.map(unu, are))
        for c, r in got:
            if r is None: continue
            if r.get("ml"): ml[c] = (t, r["ml"]); nml += 1
            if r.get("vobs") is not None: vpr[c] = rg.vpr_update(vpr.get(c), r["vobs"], t)
            per[c] = r
        if not per: S(var, m, "fără niciun radar"); continue
        mlr = {c: x for c, (q, x) in ml.items() if t - q <= 3 * H1}
        try: FL = rg.model_fl_grid(t)
        except Exception as e: FL = None
        fl_.append(FL is not None)
        for c, r in per.items():
            mlx, mlb, nota = rg.ml_for_radar(c, r, mlr.get(c), FL); st = vpr.get(c)
            if st and t - dt.datetime.fromisoformat(st["t"]) > 3 * H1: st = None
            fl = float(np.nanmedian(mlx[2])) if mlx is not None else None; rg.classify(r, mlx, rg.vpr_profile(st, fl if fl and fl > 0 else None, r["h0"]), mlb)
        X = rg.composite(per); rg.save_comp(m, X); P = rg.PSL; q = rg.load_comp(m)[P]; KM.append(m); R.append(np.where(np.isfinite(q), np.round(np.clip(q, 0, 600) * 100), 65535).astype(np.uint16)); CL.append(X["cls"][P]); QV.append(np.packbits(X["qvalid"][P])); z = X["Z"][P]; Z.append(np.where(np.isfinite(z), np.clip(np.round(z * 2) + 40, 1, 254), 0).astype(np.uint8))
        if t0 <= t < t0 + EMITERI * H1 and t.minute in (0, 30):
            u = lambda G: np.where(np.isfinite(G), np.round(np.clip(G, 0, 600) * 100), 65535).astype(np.uint16); nc = rg.nowcast(m)
            if nc is None or not nc.get("fc"): F["fara_" + m] = np.array(str(nc.get("why") if nc else "lipsesc cadre")); continue
            nl = rg.nowcast_lag(nc, X)["fc"]
            for l in LS: F["s_%s_%03d" % (m, l)] = u(nc["fc"][l // 5 - 1][P])
            for l in LL: F["l_%s_%03d" % (m, l)] = u(nl[l // 5 - 1][P])
            for h in (1, 2, 3): F["h_%s_%d" % (m, h)] = u(np.mean([nl[k][P] for k in range(12 * (h - 1), 12 * h)], 0))
        if n in (0, 12, 60): S(var, m, "%.0f s" % (time.time() - t9), "radare", len(per), "umed ≥ 0,1: %d" % (np.nan_to_num(q) >= .1).sum())
    np.savez_compressed("%s/v_%s.npz" % (ies, var), cadre=np.array(KM), rate=np.array(R), cls=np.array(CL), qv=np.array(QV), z=np.array(Z), **F); S(var, start, "gata: cadre", len(KM), "| citiri refuzate", stat["refuzate"], "| strat de topire găsit de radar", nml, "| izoterma 0 °C din model la %.0f %% din cadre" % (100 * np.mean(fl_)), "| emiteri fără prognoză", sum(k.startswith("fara_") for k in F), "| %.0f s" % (time.time() - t9))


def judeca(dos):
    import radar_galati as rg; from scipy.ndimage import label
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)))); from dovada import scor
    la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; DOM = {"România": rg.INSIDE, "Galați 100 km": rg.INSIDE & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}; O, P = pluvio(); fel = json.load(open(glob.glob(dos + "/**/blocuri.json", recursive=True)[0]))["ales"]; PR = (.1, .5, 2., 5.); J = {}; TT = {}
    de = lambda a: np.where(a == 65535, np.nan, a / 100.).astype(np.float32); cont = lambda o, p: np.array([(o & p).sum(), (o & ~p).sum(), (~o & p).sum(), (~o & ~p).sum()], float); add = lambda k, x: J.__setitem__(k, J.get(k, 0) + x); f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x
    # stațiile: pixelul cel mai apropiat, numai în fereastră
    ST = {}
    for s, (a, o) in P.items():
        i, j = int(round((a - la[0, 0]) / (la[1, 0] - la[0, 0]))), int(round((o - lo[0, 0]) / (lo[0, 1] - lo[0, 0])))
        if 0 <= i < la.shape[0] and 0 <= j < la.shape[1] and rg.INSIDE[i, j]: ST[s] = (i, j, bool(DOM["Galați 100 km"][i, j]))
    G = []                                                   # stație × oră: bloc, Galați, pluviometru, A, B, C
    Q = []                                                   # prognoza orară: bloc, Galați, oră de termen, pluviometru, A, B, C
    for st in sorted(fel):
        V = {v: np.load(glob.glob("%s/**/%s/v_%s.npz" % (dos, st, v), recursive=True)[0]) for v in VAR}; KM = [str(x) for x in V["A"]["cadre"]]; assert all(list(map(str, V[v]["cadre"])) == KM for v in V), "alte cadre"; R = {v: V[v]["rate"] for v in V}; CLS = {v: V[v]["cls"] for v in V}; ZZ = {v: V[v]["z"] for v in V}; t0 = cadre(st)[0]; pos = {k: n for n, k in enumerate(KM)}
        for k, n in pos.items():
            if dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC) < t0: continue
            r = {v: de(R[v][n]) for v in V}
            for d, M in DOM.items():
                com = M & np.isfinite(r["A"]) & np.isfinite(r["B"]) & np.isfinite(r["C"])
                for v in V:
                    add(("masca", st, d, v), np.array([(M & np.isfinite(r[v])).sum(), M.sum(), (M & (CLS[v][n] == 1)).sum(), r[v][com].sum(), com.sum()], float))
                    for p in PR: add(("camp", st, d, v, p), cont(r["A"][com] >= p, r[v][com] >= p))
                    L, nn = label((ZZ[v][n] >= 110) & M); s = np.bincount(L.ravel())[1:]; s = s[s >= 4]; add(("celule", st, d, v), np.array([len(s), s.sum(), max([ZZ[v][n][M].max() / 2 - 20.])], float) * [1, 1, 0]); J["zmax", st, d, v] = max(J.get(("zmax", st, d, v), -99), ZZ[v][n][M].max() / 2 - 20.)
        for h in range(1, EMITERI + COADA + 1):
            T = t0 + h * H1; ks = [K(T - H1 + i * D5) for i in range(12)]; g = O.get(T, {})
            if not all(k in pos for k in ks): S("ora", T, "nu are toate cadrele"); continue
            N = {}; ac = {}
            for v in V: q = np.stack([de(R[v][pos[k]]) for k in ks]); N[v] = np.isfinite(q).sum(0); ac[v] = np.where(N[v] >= 10, np.nansum(q, 0) / np.maximum(N[v], 1), np.nan)
            for s, x in g.items():
                if s in ST: i, j, gl = ST[s]; G.append([st, gl, x] + [float(ac[v][i, j]) for v in VAR])
        for e in [t0 + k * dt.timedelta(minutes=30) for k in range(2 * EMITERI)]:
            m = K(e)
            for fam, LE in (("s", LS), ("l", LL)):
                for l in LE:
                    kv = K(e + dt.timedelta(minutes=l)); y = de(R["A"][pos[kv]]) if kv in pos else None; X = {v: de(V[v]["%s_%s_%03d" % (fam, m, l)]) if "%s_%s_%03d" % (fam, m, l) in V[v].files else None for v in V}; TT.setdefault((fam, l), [0, 0]); TT[fam, l][0] += 1
                    if y is None or any(x is None for x in X.values()): continue
                    TT[fam, l][1] += 1
                    for d, M in DOM.items():
                        com = M & np.isfinite(y) & np.logical_and.reduce([np.isfinite(x) for x in X.values()]); add(("ap", fam, l, d), np.array([com.sum(), (M & np.isfinite(y)).sum()], float))
                        for v in V:
                            for p in PR: add(("prog", fam, l, d, v, p), cont(y[com] >= p, X[v][com] >= p)); add(("prog", fam, l, d, v, p, st), cont(y[com] >= p, X[v][com] >= p))
            if e.minute == 0:
                for h in (1, 2, 3):
                    g = O.get(e + h * H1, {}); X = {v: de(V[v]["h_%s_%d" % (m, h)]) if "h_%s_%d" % (m, h) in V[v].files else None for v in V}
                    if any(x is None for x in X.values()): continue
                    for s, x in g.items():
                        if s in ST: i, j, gl = ST[s]; Q.append([st, gl, h, x] + [float(X[v][i, j]) for v in VAR])
    S("== 1. radarul însuși. A nu este adevărul: tabelul arată numai cât schimbă datele lipsă")
    for st in sorted(fel):
        for d in DOM:
            a = J["masca", st, d, "A"]; S(st, fel[st], d, "|", " | ".join("%s: văzut %.1f %%, ecou de sol %.2f %%, ploaie medie %.3f mm/h%s, celule ≥ 35 dBZ %d (arie %d km²), Z max %.0f" % (v, 100 * x[0] / x[1], 100 * x[2] / x[1], x[3] / max(x[4], 1), "" if v == "A" or not a[3] else " (%+.0f %%)" % (100 * (x[3] / a[3] - 1)), *J["celule", st, d, v][:2], J["zmax", st, d, v]) for v in VAR for x in [J["masca", st, d, v]]))
            for p in PR: S("   ≥", p, "|", " | ".join("%s: arie %+.0f %%, regăsit din A %s, în plus față de A %s" % (v, 100 * ((x[0] + x[2]) / max(x[0] + x[1], 1) - 1), f3(s["POD"]), f3(s["FAR"])) for v in "BC" for x in [J["camp", st, d, v, p]] for s in [scor(x)]), "| pixeli × cadre în A", int(J["camp", st, d, "A", p][0]))
    S("== 2. cumulul orar al radarului față de pluviometre (necorectat cu ele)")
    def tab(L, c0, nume):
        for d, f in (("România", lambda r: True), ("Galați 100 km", lambda r: r[1])):
            X = np.array([r[c0:] for r in L if f(r)], float)
            if not len(X): continue
            ok = np.isfinite(X).all(1); X = X[ok]; S(nume, d, "stație × oră", len(ok), "comune", int(ok.sum()), "| pluviometre medie %.3f mm" % X[:, 0].mean(), "|", " | ".join("%s: medie %.3f, MAE %.3f, corelație %s" % (v, X[:, 1 + k].mean(), np.abs(X[:, 1 + k] - X[:, 0]).mean(), f3(np.corrcoef(X[:, 0], X[:, 1 + k])[0, 1]) if X[:, 1 + k].std() and X[:, 0].std() else "–") for k, v in enumerate(VAR)))
            for p in (.1, .5, 2.): S("   ≥", p, "| evenimente", int((X[:, 0] >= p).sum()), "|", " | ".join("%s: POD %s FAR %s CSI %s FA %d" % (v, f3(s["POD"]), f3(s["FAR"]), f3(s["CSI"]), s["FA"]) for k, v in enumerate(VAR) for s in [scor(cont(X[:, 0] >= p, X[:, 1 + k] >= p))]))
    for st in sorted(fel): tab([r for r in G if r[0] == st], 2, st + " " + fel[st])
    tab(G, 2, "TOATE")
    for h in (1, 2, 3): tab([r for r in Q if r[2] == h], 3, "== 3. prognoza orei %d, extrapolare, față de pluviometre:" % h)
    S("== 4. prognoza 0–3 h față de radarul A, aceleași cazuri; s = S-PROG, l = extrapolarea de pe pagină; fără modele, fără corecția cu pluviometrele. A este avantajat: el dă și adevărul")
    for (fam, l), (n, b) in sorted(TT.items()):
        for d in DOM:
            if ("ap", fam, l, d) not in J: continue
            for p in PR:
                x = {v: scor(J["prog", fam, l, d, v, p]) for v in VAR}; S(fam, "+%d" % l, d, "≥", p, "| emiteri %d din %d, acoperire comună %.0f %%, pixeli observați %d" % (b, n, 100 * J["ap", fam, l, d][0] / J["ap", fam, l, d][1], J["prog", fam, l, d, "A", p][:2].sum()), "|", " | ".join("%s: POD %s FAR %s CSI %s FA %d" % (v, f3(s["POD"]), f3(s["FAR"]), f3(s["CSI"]), s["FA"]) for v, s in x.items()))
    json.dump({"|".join(map(str, k)): (x.tolist() if hasattr(x, "tolist") else x) for k, x in J.items()}, open("ablatie_radar.json", "w"))


if __name__ == "__main__": {"alege": alege, "bloc": bloc, "ruleaza": ruleaza, "judeca": judeca}[sys.argv[1]](*sys.argv[2:])
