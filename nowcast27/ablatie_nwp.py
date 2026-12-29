"""Condițiile auditului 8200259908, punctul 3: efectul modelelor care lipsesc din arhiva verii 2026 (ALARO-4, IMGW), măsurat separat de cel al polarimetriei. 2 × 4 combinații la aceeași emitere:
     radar: A = polarimetrie completă, B = numai dBZ și V      modele: toate | fără IMGW | fără ALARO | fără ALARO și IMGW
   Funcția operațională seamless este neschimbată; i se ascund numai modelele. Emiterile sunt în timp real, deci intră numai ce era disponibil atunci. Prognoza operațională de pe pagină se păstrează separat, exact cum a fost publicată.
   python ablatie_nwp.py ruleaza VARIANTA IESIRE EMITERI | operational IESIRE EMITERI | judeca DOSAR ORA_SFARSIT"""
import datetime as dt, glob, hashlib, json, os, sys, time, urllib.request as U
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import ablatie_radar as ab
S = lambda *a: print("AN|", *a, flush=True); K, H1, D5, UTC = ab.K, ab.H1, ab.D5, dt.timezone.utc; TER = (30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360, 390, 420, 450, 480); FARA = {"toate": (), "fara_IMGW": ("IMGW",), "fara_ALARO": ("ALARO",), "fara_ALARO_IMGW": ("ALARO", "IMGW")}; u16 = lambda G: np.where(np.isfinite(G), np.round(np.clip(G, 0, 600) * 100), 65535).astype(np.uint16)


class Motor:
    """aceeași ordine de prelucrare ca radar_galati.main; volumele citite direct de la ANM"""
    def __init__(s, var):
        import radar_galati as rg
        s.rg, s.var, s.ml, s.vpr, s.gata = rg, var, {}, {}, set(); c0 = rg.read_volume
        def read_volume(code, ts, prod, names):
            if prod != "Height" and prod not in ab.VAR[var]: raise FileNotFoundError("mărime absentă: " + prod)
            return c0(code, ts, prod, names)
        rg.read_volume = read_volume
    def cadru(s, t, L):
        rg, m = s.rg, K(t); per = {}; are = [c for c in rg.RCODES if m in L[c]]
        def unu(c):
            try: return c, rg.process_radar(c, L[c][m], t.minute % 30 == 0)
            except Exception as e: S(s.var, m, c, "necitit:", repr(e)[:100]); return c, None
        with ThreadPoolExecutor(3) as ex:
            for c, r in ex.map(unu, are):
                if r is None: continue
                if r.get("ml"): s.ml[c] = (t, r["ml"])
                if r.get("vobs") is not None: s.vpr[c] = rg.vpr_update(s.vpr.get(c), r["vobs"], t)
                per[c] = r
        if not per: return None
        mlr = {c: x for c, (q, x) in s.ml.items() if t - q <= 3 * H1}
        try: FL = rg.model_fl_grid(t)
        except Exception: FL = None
        for c, r in per.items():
            mlx, mlb, _ = rg.ml_for_radar(c, r, mlr.get(c), FL); st = s.vpr.get(c)
            if st and t - dt.datetime.fromisoformat(st["t"]) > 3 * H1: st = None
            fl = float(np.nanmedian(mlx[2])) if mlx is not None else None; rg.classify(r, mlx, rg.vpr_profile(st, fl if fl and fl > 0 else None, r["h0"]), mlb)
        rg.save_comp(m, rg.composite(per)); s.gata.add(m); return rg.load_comp(m)[rg.PSL]
    def lista(s): return {c: {ts[:12]: ts for ts, p in s.rg.listing(c).items() if set(ab.VAR["A"]) <= p} for c in s.rg.RCODES}


def emiteri(n):
    a = dt.datetime.now(UTC); t = a.replace(minute=a.minute // 30 * 30, second=0, microsecond=0)
    if a - t > dt.timedelta(minutes=20): t += dt.timedelta(minutes=30)
    return [t + k * dt.timedelta(minutes=30) for k in range(n)]
def asteapta(t):
    while dt.datetime.now(UTC) < t: time.sleep(10)


def ruleaza(var, ies, n):
    M = Motor(var); rg = M.rg; os.makedirs(ies, exist_ok=True); runs, im = rg.sm_runs, rg.imgw_models; nume = [m[0] for m in rg.SM_MODELS]; rg.sm_cleanup = lambda k: None; assert "ALARO" in nume; urm = None
    for t in [dt.datetime.fromisoformat(x) for x in n.split(",")]:
        asteapta(t + dt.timedelta(minutes=16)); L = M.lista(); F = {}; urm = urm or t - H1; t9 = time.time()
        while urm <= t: q = M.cadru(urm, L); q is None or F.__setitem__("cadru_" + K(urm), u16(q)); urm += D5
        rg._IMGW.clear(); m = K(t); ok = {}; nc = rg.nowcast(m)          # grila IMGW se recitește la fiecare emitere, ca în producție
        for f, fara in FARA.items():
            rg.sm_runs = lambda mi, tt: [] if nume[mi] in fara else runs(mi, tt); rg.imgw_models = (lambda *a: []) if "IMGW" in fara else im
            try: o = rg.seamless(m, t, nc)
            except Exception as e: S(var, m, f, "eșec:", repr(e)[:200]); o = None
            if o is None: ok[f] = None; continue
            for l in TER:
                if l in o["f"]: F["p_%s_%03d" % (f, l)] = u16(o["f"][l])
            ok[f] = {"modele": o["run"], "imgw": o["imgw"], "s0": o["s0"], "cal": o["cal"], "w": {l: o["w"][l] for l in (180, 240, 360, 480) if l in o["w"]}}
            if f == "toate":
                for l in TER:
                    if l in o["E"]: F["p_radar_%03d" % l] = u16(o["E"][l])
        F["stare"] = np.array(json.dumps(ok, ensure_ascii=False, default=str)); np.savez_compressed("%s/n_%s_%s.npz" % (ies, var, m), **F); S(var, m, "%.0f s" % (time.time() - t9), "gata la", dt.datetime.now(UTC).strftime("%H:%M"), {f: (len(x["modele"].split(", ")), x["imgw"], x["w"]) if x else None for f, x in ok.items()})


def operational(ies, n):
    """prognoza operațională reală 0–8 h, octeții publicați: mg_ultima.dat cu mg_index.js (rulările și ponderile folosite) și …_N.dat al aceleiași emiteri; prima recepție și SHA-256. mg_ultima.dat se rescrie la 30 min:
       se păstrează numai dacă indexul spune aceeași emitere și înainte, și după descărcare"""
    d = ies + "/operational"; os.makedirs(d, exist_ok=True); B = "https://ionutbordeianu.github.io/harti-observatii/radar/"; ia = lambda f: U.urlopen(U.Request(B + f + "?x=%d" % time.time(), headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=60).read(); cheie = lambda x: json.loads(x.decode().split("=", 1)[1].strip().rstrip(";"))["key"]
    for t in [dt.datetime.fromisoformat(x) for x in n.split(",")]:
        m = K(t); are = {}; er = ""
        while dt.datetime.now(UTC) < t + dt.timedelta(minutes=34) and len(are) < 2:
            try:
                if "mg" not in are:
                    x = ia("mg_index.js")
                    if cheie(x) == m:
                        b = ia("mg_ultima.dat"); y = ia("mg_index.js")
                        if cheie(y) == m and x == y: are["mg"] = {"mg_ultima.dat": b, "mg_index.js": x}
                if "N" not in are: are["N"] = {"N.dat": ia(m + "_N.dat")}
            except Exception as e: er = repr(e)[:80]
            for k in are:
                for f, b in are[k].items():
                    q = "%s/%s_%s" % (d, m, f)
                    if not os.path.exists(q): open(q, "wb").write(b); json.dump({"emitere": m, "fisier": f, "prima_receptie": dt.datetime.now(UTC).isoformat(), "octeti": len(b), "sha256": hashlib.sha256(b).hexdigest()}, open(q + ".json", "w"))
            len(are) < 2 and time.sleep(40)
        S("operațional", m, "păstrate:", sorted(are), "la", dt.datetime.now(UTC).strftime("%H:%M"), er)


def judeca(dos, sfarsit):
    """adevărul: radarul A (cadrele de 5 min ale probei, completate din volumele ANM) și, separat, pluviometrele orare"""
    import radar_galati as rg; from dovada import scor
    la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; DOM = {"România": rg.INSIDE, "Galați 100 km": rg.INSIDE & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}; de = lambda a: np.where(a == 65535, np.nan, a / 100.).astype(np.float32); f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x
    N = {}; Y = {}
    for p in sorted(glob.glob(dos + "/**/n_*.npz", recursive=True)):
        z = np.load(p); v, m = os.path.basename(p)[2:-4].split("_"); N[v, m] = z
        if v == "A": Y.update({k[6:]: z[k] for k in z.files if k.startswith("cadru_")})
    E = sorted(m for v, m in N if v == "A" and ("B", m) in N); fin = min(dt.datetime.strptime(sfarsit, "%Y%m%d%H%M").replace(tzinfo=UTC), dt.datetime.now(UTC) - dt.timedelta(minutes=20)); t = dt.datetime.strptime(E[0], "%Y%m%d%H%M").replace(tzinfo=UTC); lip = []
    while t <= fin: K(t) in Y or lip.append(t); t += D5
    S("emiteri", len(E), E[0], "…", E[-1], "| cadre de adevăr", len(Y), "de refăcut", len(lip)); M = Motor("A"); L = M.lista(); t9 = time.time()
    for t in sorted({x - k * D5 for x in lip[:1] for k in range(1, 13)} | set(lip)):
        q = M.cadru(t, L)
        if q is not None: Y.setdefault(K(t), u16(q))
    S("cadre de adevăr acum", len(Y), "%.0f s" % (time.time() - t9)); O, P = ab.pluvio(); ST = {}
    for s, (a, o) in P.items():
        i, j = int(round((a - la[0, 0]) / (la[1, 0] - la[0, 0]))), int(round((o - lo[0, 0]) / (lo[0, 1] - lo[0, 0])))
        if 0 <= i < la.shape[0] and 0 <= j < la.shape[1] and rg.INSIDE[i, j]: ST[s] = (i, j)
    C = [(v, f) for v in "AB" for f in FARA]; J, Q, nr = {}, {}, {}
    for m in E:
        t = dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC)
        for h in range(1, 9):
            a, b = h * 60 - 30, h * 60; kk = [K(t + dt.timedelta(minutes=b - 60 + 5 * i)) for i in range(12)]; nr.setdefault(h, [0, 0]); nr[h][0] += 1
            X = {c: np.mean([de(N[c[0], m]["p_%s_%03d" % (c[1], l)]) for l in (a, b)], 0) if all("p_%s_%03d" % (c[1], l) in N[c[0], m].files for l in (a, b)) else None for c in C}
            if any(x is None for x in X.values()) or not all(k in Y for k in kk): continue
            y = np.stack([de(Y[k]) for k in kk]); y = np.where(np.isfinite(y).sum(0) >= 10, np.nanmean(y, 0), np.nan); nr[h][1] += 1; g = O.get(t + dt.timedelta(minutes=b), {}) if t.minute == 0 else {}
            for d, D in DOM.items():
                w = D & np.isfinite(y) & np.logical_and.reduce([np.isfinite(x) for x in X.values()])
                for c, x in X.items():
                    for p in (.1, .5, 2.):
                        o, q = y[w] >= p, x[w] >= p; k = h, d, p, c; J[k] = J.get(k, 0) + np.array([(o & q).sum(), (o & ~q).sum(), (~o & q).sum(), (~o & ~q).sum()], float)
            for s, r in g.items():
                if s in ST and all(np.isfinite(x[ST[s]]) for x in X.values()):
                    for c, x in X.items():
                        for p in (.1, .5):
                            o, q = r >= p, x[ST[s]] >= p; k = h, p, c; Q[k] = Q.get(k, 0) + np.array([o & q, o & ~q, ~o & q, ~o & ~q], float)
    S("cumulul orei h: media termenelor h−30 și h, față de cumulul radar al orei. Emiterile sunt la 30 min, deci NU sunt independente"); lin = lambda D, k: " | ".join("%s %s: POD %s FAR %s CSI %s FA %d" % (c + (f3(s["POD"]), f3(s["FAR"]), f3(s["CSI"]), s["FA"])) for c in C for s in [scor(D[k + (c,)])])
    for h in range(1, 9):
        S("ora +%d: emiteri evaluate %d din %d" % (h, nr[h][1], nr[h][0]))
        for d in DOM:
            for p in (.1, .5, 2.):
                if (h, d, p, C[0]) in J: S("  radar", d, "≥", p, "observați", int(J[h, d, p, C[0]][:2].sum()), "|", lin(J, (h, d, p)))
        for p in (.1, .5):
            if (h, p, C[0]) in Q: S("  pluviometre ≥", p, "observate", int(Q[h, p, C[0]][:2].sum()), "din", int(Q[h, p, C[0]].sum()), "|", lin(Q, (h, p)))


if __name__ == "__main__":
    if sys.argv[1] == "emiteri": print(",".join(t.isoformat() for t in emiteri(int(sys.argv[2]))))
    else: {"ruleaza": ruleaza, "operational": operational, "judeca": judeca}[sys.argv[1]](*sys.argv[2:])
