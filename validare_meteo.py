"""Doar citește: intensitatea radar cu și fără pluviometrele WIS2, față de măsurători care NU au intrat în corecție; apoi semnalul de sol.
   python validare_meteo.py <cod+stare> <qpe suplimentar> <mesaje BUFR ANM salvate>   (se rulează din dosarul probei)"""
import calendar, collections, glob, json, os, re, shutil, sys, time, urllib.parse, urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest import mock
import numpy as np
D, Q2, BUF = map(os.path.abspath, sys.argv[1:4]); os.chdir(D); sys.path.insert(0, D); os.environ["WIS2_MOD"] = "produse"
import radar_galati as g, wis2, inundatii_semnal as sg
P = lambda *a: print("MET|", *a, flush=True); key = lambda t: t.strftime("%Y%m%d%H"); kh = lambda t: t.strftime("%Y-%m-%dT%H"); U = timezone.utc
for f in glob.glob(Q2 + "/k1*_*.npz"):
    if not os.path.exists("qpe/" + os.path.basename(f)): shutil.copy(f, "qpe/")
AR = json.load(open("arhiva_orara.json")); W = wis2.citeste(); ST = json.loads(open("data/stations.js", encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
for p in glob.glob(BUF + "/**/WIGOS_*.bufr4", recursive=True):
    try: s, o, r, u = wis2.rand(open(p, "rb").read()); W.setdefault(o, {}).setdefault(s, {"v": ["", 0, ""], "e": "", "r": r})
    except Exception: pass
ID = [s[0] for s in ST]; LA = np.array([s[3] for s in ST], float); LO = np.array([s[2] for s in ST], float); RR = np.array([int(np.argmin(np.abs(g.GLAT[:, 0] - x))) for x in LA]); CC = np.array([int(np.argmin(np.abs(g.GLON[0, :] - x))) for x in LO])
ORE = sorted(datetime.strptime(o, "%Y-%m-%dT%H").replace(tzinfo=U) for o in W if sum(1 for y in W[o].values() if y["r"] and y["r"][4] is not None) >= 100); ORE = [t for t in ORE if os.path.exists(g.k1_path(key(t))) and all(os.path.exists(g.k1_path(key(t - timedelta(hours=k)))) for k in (1, 2, 3)) and t - timedelta(hours=2) >= ORE[0]]
FOLD = np.random.default_rng(20261226).permutation(len(ID)) % 10; TMP = os.path.join(D, "_fact"); os.makedirs(TMP, exist_ok=True); vd = wis2.vedere
wv = lambda s, o: (W.get(o, {}).get(s[-5:]) or {"r": None})["r"] or [None] * 7


def ora(t):
    """factorii folosiți pentru ora încheiată la t: numai ore de pluviometre încheiate cu cel puțin o oră înainte; apoi și fără stațiile fiecărui lot"""
    lucru = os.path.join(TMP, "l" + key(t)); os.makedirs(lucru + "/data", exist_ok=True); lim = kh(t - timedelta(hours=1)); shutil.copy("data/stations.js", lucru + "/data/stations.js"); ca = lucru + "/cache"; os.makedirs(ca, exist_ok=True)
    for f in os.listdir(g.CACHE):
        if f not in ("analiza_t.npz", "yw_ninsoare.npz", "wis2_yw_ninsoare.npz") and not re.match(r"(comp|fc|fx|sm_|nl_|zh_|nwp|inst|obs_conv|wis2)", f): os.path.exists(ca + "/" + f) or os.symlink(os.path.join(g.CACHE, f), ca + "/" + f)
    json.dump({s: {o: r for o, r in x.items() if o <= lim} for s, x in AR.items()}, open(lucru + "/arhiva_orara.json", "w")); Wt = {o: y for o, y in W.items() if o <= lim}; now = t - timedelta(minutes=30); scoase = set()
    def vedere(store, cale=None):
        V = vd(store)
        for s in scoase:
            if s in V: V[s] = {o: (list(r[:4]) + [None] + list(r[5:]) if len(r) > 4 else r) for o, r in V[s].items()}
        return V
    with mock.patch.multiple(g, HERE=lucru, CACHE=ca), mock.patch.object(wis2, "citeste", lambda cale=None: Wt), mock.patch.object(wis2, "vedere", vedere):
        g._YW.clear(); g._MET.clear(); g._YWS.clear(); b = g.yw_factor(now, False); p = g.yw_factor(now, True); un = np.ones(g.GLAT.shape, np.float32); fb = b[0] if b else un; fp = p[0] if p else un; cv = np.full(len(ID), np.nan)
        for k in range(10):
            i = np.nonzero(FOLD == k)[0]; scoase = {ID[j] for j in i}; [g._YW.pop(q) for q in [q for q in g._YW if q[1]]]; f = g.yw_factor(now, True); cv[i] = (f[0] if f else un)[RR[i], CC[i]]
    np.savez_compressed(TMP + "/f%s.npz" % key(t), b=fb.astype(np.float16), p=fp.astype(np.float16)); shutil.rmtree(lucru)
    with np.load(g.k1_path(key(t))) as d: a = d["mm"][RR, CC].astype(float)
    return key(t), a, fb[RR, CC], fp[RR, CC], cv, [p[1:4] if p else None, b[1:4] if b else None]


def sc(o, f, ore, nume, B=400):
    """scoruri + interval de 95% prin reeșantionarea orelor"""
    o, f, ore = map(np.asarray, (o, f, ore)); r = {"n": len(o), "măsurat": o.mean(), "radar": f.mean(), "bias": (f - o).mean(), "MAE": np.abs(f - o).mean(), "RMSE": np.sqrt(((f - o) ** 2).mean())}
    P("  %-26s n=%d, medie măsurată %.3f, radar %.3f, bias %+.3f, MAE %.3f, RMSE %.3f" % (nume, r["n"], *[r[k] for k in ("măsurat", "radar", "bias", "MAE", "RMSE")]))
    for z in (0.1, 0.5, 1.0): P("      prag %.1f mm: %s" % (z, tab(o >= z, f >= z)))
def tab(a, b): h, m, x = int((a & b).sum()), int((a & ~b).sum()), int((~a & b).sum()); q = lambda u, w: "%.2f" % (u / w) if w else "–"; return "detectate %d, ratate %d, alarme false %d; detectare %s, alarme false (FAR) %s, CSI %s" % (h, m, x, q(h, h + m), q(x, h + x), q(h, h + m + x))
def dif(o, a, b, ore, nume):
    o, a, b, ore = map(np.asarray, (o, a, b, ore)); u = np.unique(ore); G = [np.nonzero(ore == x)[0] for x in u]; R = np.random.default_rng(1); M, C = [], []; csi = lambda f, i: ((f[i] >= .1) & (o[i] >= .1)).sum() / max(((f[i] >= .1) | (o[i] >= .1)).sum(), 1)
    for _ in range(1000): i = np.concatenate([G[k] for k in R.integers(0, len(G), len(G))]); M.append(np.abs(b[i] - o[i]).mean() - np.abs(a[i] - o[i]).mean()); C.append(csi(b, i) - csi(a, i))
    P("  %s, cu WIS2 minus fără: MAE %+.4f mm [%+.4f; %+.4f], CSI la 0,1 mm %+.3f [%+.3f; %+.3f] (95%%, %d ore)" % (nume, np.abs(b - o).mean() - np.abs(a - o).mean(), *np.percentile(M, [2.5, 97.5]), csi(b, np.arange(len(o))) - csi(a, np.arange(len(o))), *np.percentile(C, [2.5, 97.5]), len(u)))


if __name__ == "__main__":
    P("ore validate:", len(ORE), kh(ORE[0]), "…", kh(ORE[-1]), "UTC; cumulul orar radar:", "cu evaporare" if g.evap_use() else "brut")
    with ProcessPoolExecutor(4, mp_context=__import__("multiprocessing").get_context("fork")) as ex: X = list(ex.map(ora, ORE))
    L = []
    for t, (k, a, fb, fp, cv, info) in zip(ORE, X):
        for j, s in enumerate(ID):
            r = wv(s, kh(t))
            if r[4] is not None and np.isfinite(a[j]): L.append((k, j, r[4], a[j], a[j] * fb[j], a[j] * fp[j], a[j] * cv[j], r[2] if r[2] is not None else np.nan))
    K = np.array([x[0] for x in L]); O, R0, RB, RP, RC, T = np.array([x[2:] for x in L], float).T; P("ore cu factor de bază:", sum(1 for x in X if x[5][1]), "din", len(X), "; cu factor WIS2:", sum(1 for x in X if x[5][0]))
    P("A. Pluviometrele ANM; ora verificată nu e folosită niciodată în factorul ei. „lot scos” = nici stația nu a intrat în factor")
    for nume, q in (("toate", np.ones(len(O), bool)), ("T ≥ 1 °C (ploaie)", T >= 1), ("ora 25.12 16 UTC", K == "2026122516")):
        if not q.sum(): continue
        P(" ", nume); sc(O[q], RB[q], K[q], "fără WIS2 (producția)"); sc(O[q], RP[q], K[q], "cu WIS2"); sc(O[q], RC[q], K[q], "cu WIS2, lot scos")
        if len(np.unique(K[q])) > 5: dif(O[q], RB[q], RC[q], K[q], nume + ", lot scos")
    F = {}
    def fac(t):
        k = key(t)
        if k not in F:
            with np.load(TMP + "/f%s.npz" % k) as d, np.load(g.k1_path(k)) as e: m = e["mm"].astype(np.float32); F[k] = (m * d["b"], m * d["p"])
        return F[k]
    cel = lambda la, lo: (int(round((la - g.GLAT[0, 0]) / (g.GLAT[1, 0] - g.GLAT[0, 0]))), int(round((lo - g.GLON[0, 0]) / (g.GLON[0, 1] - g.GLON[0, 0])))); inn = lambda i, j: 0 <= i < g.GLAT.shape[0] and 0 <= j < g.GLAT.shape[1]; SO = {key(t) for t in ORE}
    ia = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii"}), timeout=60).read()
    try:                                               # B. pluviometre din alte țări, alte servicii meteorologice, niciodată în corecție
        import eccodes as ec; NR = []; C = collections.Counter()
        def lista(c):
            tok, o = "", []
            while True:
                x = ia(wis2.URL + "?list-type=2&max-keys=1000&prefix=" + c + ("&continuation-token=" + urllib.parse.quote(tok, safe="") if tok else "")).decode(); o += re.findall(r"<Key>([^<]+)</Key>", x); m = re.search(r"<NextContinuationToken>([^<]+)<", x)
                if not m or len(o) > 60000: return o
                tok = m[1]
        KK = [k for c in ("bg-nimh", "rs-rhmz", "ua-hmc") for k in lista("data/%s/data/core/weather/surface-based-observations/synop/" % c)] + [k for k in lista("data/de-dwd-gts-to-wis2/data/core/weather/surface-based-observations/synop/") if re.search(r"-(33[6-9]\d\d|128\d\d|129\d\d|172\d\d)_", k)]
        KK = [k for k in KK if re.search(r"_(\d{8}T\d{2})", k) and re.search(r"_(\d{8}T\d{2})", k)[1].replace("T", "") in SO]; P("B. mesaje din alte țări în orele validate:", collections.Counter(k.split("/")[1] for k in KK))
        def des(k):
            out = []
            try:
                b = ia(wis2.URL + urllib.parse.quote(k)); i = 0
                while (i := b.find(b"BUFR", i)) >= 0:
                    n = int.from_bytes(b[i + 4:i + 7], "big"); h = ec.codes_new_from_message(b[i:i + n]); ec.codes_set(h, "unpack", 1); it = ec.codes_bufr_keys_iterator_new(h); la = lo = tp = None; pr = {}; dt = {}
                    while ec.codes_bufr_keys_iterator_next(it):
                        q = re.sub(r"^#\d+#", "", ec.codes_bufr_keys_iterator_get_name(it))
                        if q in ("latitude", "longitude", "timePeriod", "totalPrecipitationOrTotalWaterEquivalent", "year", "month", "day", "hour", "minute"):
                            x = ec.codes_get(h, ec.codes_bufr_keys_iterator_get_name(it)); x = None if x in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG) else x
                            if q == "latitude": la = la if la is not None else x
                            elif q == "longitude": lo = lo if lo is not None else x
                            elif q == "timePeriod": tp = x
                            elif q in ("year", "month", "day", "hour", "minute"): dt.setdefault(q, x)
                            elif x is not None and tp and -24 <= tp < 0 and x < 500: pr[-tp] = max(x, 0.0)
                    if pr and dt.get("minute") in (0, None): p = min(pr); out.append((k.split("/")[1], datetime(dt["year"], dt["month"], dt["day"], dt["hour"], tzinfo=U), la, lo, p, pr[p]))
                    ec.codes_release(h); i += max(n, 4)
            except Exception as e: return [("eroare", type(e).__name__)]
            return out
        with ThreadPoolExecutor(12) as ex: Y = [x for y in ex.map(des, KK) for x in y]
        P("  necitite:", collections.Counter(x[1] for x in Y if x[0] == "eroare"), "; durate:", collections.Counter(x[4] for x in Y if x[0] != "eroare").most_common(6)); vaz = set(); Z = []
        for x in Y:
            if x[0] == "eroare" or x[2] is None: continue
            c, t, la, lo, p, mm = x; i, j = cel(la, lo); tt = [t - timedelta(hours=q) for q in range(p)]
            if p > 6 or not inn(i, j) or (t, round(la, 2), round(lo, 2)) in vaz or not all(key(q) in SO for q in tt): continue
            a, b = (sum(fac(q)[w][i, j] for q in tt) for w in (0, 1))
            if np.isfinite(a) and np.isfinite(b): vaz.add((t, round(la, 2), round(lo, 2))); Z.append((key(t), c, p, mm, float(a), float(b), round(la, 2), round(lo, 2)))
        if Z:
            z = lambda i: np.array([x[i] for x in Z]); P("  perechi în aria radarului:", len(Z), "stații", len({x[6:] for x in Z}), dict(collections.Counter((x[1], x[2]) for x in Z))); sc(z(3), z(4), z(0), "fără WIS2"); sc(z(3), z(5), z(0), "cu WIS2"); dif(z(3), z(4), z(5), z(0), "alte țări"); P("  unități: mm pe durata raportată de stație (1–6 h)")
    except Exception as e: import traceback; traceback.print_exc(); P("B. nu s-a putut face:", type(e).__name__, e)
    try:                                               # C. METAR: aeroporturi, altă instituție, numai prezența precipitațiilor
        AER = "LROP LRBS LRCK LRTR LRAR LROD LRSM LRBM LRCL LRTM LRSB LRSV LRBC LRIA LRTC LRCV LRBV LUKK LBWN LBBG LYBE LYVR LHDC LHUD LHBP LBPL LBGO LUBL".split(); M = []
        for a in AER:
            try: M += json.loads(ia("https://aviationweather.gov/api/data/metar?format=json&hours=72&ids=" + a) or b"[]")
            except Exception as e: P("  ", a, e)
        G = collections.defaultdict(list); poz = {}
        for m in M:
            t = datetime.strptime(re.sub(r"\..*|Z$", "", m["reportTime"]).replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=U); f = t.replace(minute=0) + timedelta(hours=1 if t.minute else 0); w = m["rawOb"].split(" TEMPO ")[0].split(" BECMG ")[0]; G[m["icaoId"], f].append((bool(re.search(r" (RE)?[-+]?(VC)?(TS|SH|FZ)?(RA|SN|SG|PL|GR|GS|DZ)+", w)) and not re.search(r" VCSH", w), bool(re.search(r" [-+]?(FZ)?DZ(?!RA)", w)))); poz[m["icaoId"]] = m["lat"], m["lon"]
        z = []
        for (a, t), x in G.items():
            i, j = cel(*poz[a])
            if key(t) in SO and inn(i, j) and len(x) >= 2:
                b, p = (float(fac(t)[w][i, j]) for w in (0, 1))
                if np.isfinite(b): z.append((any(q[0] for q in x), b, p, all(q[1] for q in x if q[0]) and any(q[0] for q in x), a))
        o, b, p, dz = (np.array([x[k] for x in z]) for k in range(4)); P("C. METAR: %d ore-aeroport, %d aeroporturi, cu precipitații %d (din care numai burniță %d)" % (len(z), len({x[4] for x in z}), o.sum(), dz.sum()))
        for nume, q in (("toate", np.ones(len(o), bool)), ("fără burniță", ~dz)):
            for pr in (.05, .1, .5): P("  %s, radar ≥ %.2f mm: fără WIS2: %s | cu WIS2: %s" % (nume, pr, tab(o[q], b[q] >= pr), tab(o[q], p[q] >= pr)))
    except Exception as e: import traceback; traceback.print_exc(); P("C. nu s-a putut face:", type(e).__name__, e)
    # D. semnalul de sol: ploaia din 5 zile
    lim = ORE[-1]; brut = {s: {o: r for o, r in x.items() if o <= kh(lim)} for s, x in AR.items()}
    with mock.patch.object(wis2, "citeste", lambda cale=None: {o: y for o, y in W.items() if o <= kh(lim)}): V = vd(brut)
    kk = [kh(lim - timedelta(hours=k)) for k in range(120)]; val = lambda A, s: [A.get(s, {}).get(o, [None] * 9)[4] if len(A.get(s, {}).get(o, [])) > 4 else None for o in kk]; S5 = {}
    for j, s in enumerate(ID):
        x = [q for q in val(V, s) if q is not None]
        if len(x) >= 100: S5[j] = sum(x)
    J = np.array(sorted(S5)); y = np.array([S5[j] for j in J]); P("D. Semnalul de sol, 5 zile până la", kh(lim), ": stații cu cel puțin 100 din 120 de ore măsurate:", len(J), "; maxim %.1f mm; peste 28 mm: %d" % (y.max(), (y >= 28).sum()), sorted([(ST[j][1], round(S5[j], 1)) for j in J if S5[j] >= 20], key=lambda q: -q[1])[:12])
    pb = np.full(len(J), np.nan); pp = pb.copy()
    for k in range(10):
        i = np.nonzero(FOLD[J] == k)[0]; rest = [s for j, s in enumerate(ST) if FOLD[j] != k]
        for A, q in ((brut, pb), (V, pp)): z = sg.ploaie5(rest, A, lim, LA[J][i], LO[J][i]); q[i] = z[0] if z[0] is not None else np.nan
    for nume, q in (("fără WIS2", pb), ("cu WIS2", pp)):
        ok = np.isfinite(q); P("  %s, stația scoasă: n=%d, bias %+.1f mm, MAE %.1f mm" % (nume, ok.sum(), (q[ok] - y[ok]).mean() if ok.any() else np.nan, np.abs(q[ok] - y[ok]).mean() if ok.any() else np.nan)); [P("      prag %d mm: %s" % (z, tab(y[ok] >= z, q[ok] >= z))) for z in (10, 20, 28)]
    ga = sg.ploaie5(ST, V, lim, g.GLAT[g.PSL].ravel(), g.GLON[g.PSL].ravel())[0]; m = ga >= 28; la, lo = g.GLAT[g.PSL].ravel()[m], g.GLON[g.PSL].ravel()[m]; P("  celule de 1 km cu ≥ 28 mm: %d, între %.2f–%.2f°N, %.2f–%.2f°E" % (m.sum(), la.min(), la.max(), lo.min(), lo.max()) if m.any() else "  nicio celulă ≥ 28 mm")
    if m.any():                                        # ploaia totală radar, neatinsă de pluviometre, în aceeași zonă și perioadă
        d = np.hypot(LA - la.mean(), (LO - lo.mean()) * .7) * 111; P("  stațiile cele mai apropiate de zonă (mm în 5 zile, ore măsurate):", [(ST[j][1], "%.0f km" % d[j], round(sum(q for q in val(V, ID[j]) if q is not None), 1), sum(q is not None for q in val(V, ID[j])), "EUMETNET+buletin: %.1f/%d h" % (sum(q for q in val(brut, ID[j]) if q is not None), sum(q is not None for q in val(brut, ID[j])))) for j in np.argsort(d)[:6]])
        H = [t for t in (lim - timedelta(hours=k) for k in range(120)) if os.path.exists(g.k1_path(key(t)))]; R = np.zeros(g.GLAT.shape)
        for t in H:
            with np.load(g.k1_path(key(t))) as e: R += np.nan_to_num(e["mm"])
        P("  radarul singur, %d ore: medie în zonă %.1f mm, medie pe toată pagina %.1f mm" % (len(H), R[g.PSL].ravel()[m].mean(), R[g.PSL].mean()))
        gs = [sum(q for q in val(V, ID[j])[:len(H)] if q is not None) for j in range(len(ID))]; P("  corelația ploii radar cu pluviometrele, aceleași ore, la stații: %.2f" % np.corrcoef(R[RR, CC], gs)[0, 1])
    try:                                               # totalurile zilnice oficiale ANM (alt flux, validate), acolo unde ziua e publicată
        import obs_harti as oh; dd = oh.daily_csv([2026]); E = []
        for (s, zi), r in dd.items():
            if not r or r.get("r") is None or not "2026-12-20" <= zi: continue
            t0 = datetime.strptime(zi, "%Y-%m-%d").replace(tzinfo=U) + timedelta(hours=6); x = [V.get(s, {}).get(kh(t0 + timedelta(hours=k)), [None] * 9) for k in range(1, 25)]; x = [q[4] if len(q) > 4 else None for q in x]
            if None not in x: E.append((zi, r["r"], sum(x), any(wis2.din_wis2(V[s].get(kh(t0 + timedelta(hours=k))), "P") for k in range(1, 25))))
        ol = next(s[0] for s in ST if s[1] == 'Oltenița'); P('  Oltenița, totaluri zilnice oficiale ANM (06–06 UTC):', {zi: r.get('r') for (s, zi), r in sorted(dd.items()) if s == ol and '2026-12-20' <= zi})
        for zi in sorted({e[0] for e in E}): q = [e for e in E if e[0] == zi]; P("  total zilnic oficial ANM față de suma orară, ziua %s: %d stații, din care cu ore WIS2 %d, MAE %.2f mm, bias %+.2f" % (zi, len(q), sum(e[3] for e in q), np.mean([abs(e[1] - e[2]) for e in q]), np.mean([e[2] - e[1] for e in q])))
    except Exception as e: P("  totalurile zilnice oficiale:", type(e).__name__, e)
    P("REZULTAT: raportat (validare, fără prag de trecere)")
