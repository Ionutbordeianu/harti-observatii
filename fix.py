"""Doar citește producția. Aceleași date pentru toți arborii: ceas fix, răspunsurile rețelei păstrate la prima cerere și redate identic, fiecare pas în proces nou.
   python fix.py radar  <cod main> <cod ramura> <cod ramura dinainte> <starea> <arhiva orară de acum>
   python fix.py moduri <cod main> <cod ramura> <starea>"""
import collections, hashlib, io, json, os, pickle, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = os.environ.get("FIX_RETEA", "/tmp/retea"); E = {**{k: v for k, v in os.environ.items() if not re.search("TOKEN|KEY|NTFY", k)}, **{k: "1" for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}}


def copil(T, script, prima):
    import datetime as D, http.client, urllib.error, urllib.request
    real, T, timp = D.datetime, float(T), time.time

    class DT(real):
        @classmethod
        def now(cls, tz=None): return cls.fromtimestamp(T, tz)
        @classmethod
        def utcnow(cls): return cls.fromtimestamp(T, D.timezone.utc).replace(tzinfo=None)
    D.datetime = DT; time.time = lambda: T; R = os.environ.get("RASPUNSURI", globals()["R"]); os.makedirs(R, exist_ok=True); vechi = urllib.request.urlopen

    def redat(cheie, fa):
        p = os.path.join(R, hashlib.sha256(repr(cheie).encode()).hexdigest())
        if not os.path.exists(p):
            x = fa(); q = "%s.%d.%s" % (p, os.getpid(), os.urandom(4).hex())
            with open(q, "wb") as fh: pickle.dump(x, fh)
            try: os.link(q, p)                        # prima scriere câștigă
            except FileExistsError: pass
            os.remove(q)
            if prima != "1": print("FIX| cerere nouă, nefăcută de main:", str(cheie)[:200])
        with open(p, "rb") as fh: return pickle.load(fh)

    class Rasp(io.BytesIO):
        def __init__(self, url, st, h, b): super().__init__(b); self.url, self.status, self.code = url, st, st; self.headers = http.client.HTTPMessage(); [self.headers.add_header(*z) for z in h]
        def getheader(self, n, d=None): return self.headers.get(n, d)
        def info(self): return self.headers
        def geturl(self): return self.url
        def getcode(self): return self.status

    def urlopen(req, data=None, timeout=60, **k):
        q = req if isinstance(req, urllib.request.Request) else urllib.request.Request(req, data=data); u = q.full_url
        if "api.github.com" in u or "ntfy" in u: raise OSError("scrierea în afară este oprită în probă")
        if os.environ.get("FIX_INGHET") and u != os.environ["FIX_INGHET"]: raise urllib.error.URLError("intrare înghețată: nicio completare din rețea")
        def fa():
            for i in range(3):
                try:
                    with vechi(q, data=data if not isinstance(req, str) else None, timeout=max(timeout, 60), **k) as r: return ("ok", r.status, list(r.headers.items()), r.read())
                except urllib.error.HTTPError as e:
                    if e.code < 500 and e.code != 429: return ("http", e.code, [], e.read())
                    x = ("http", e.code, [], b"")
                except Exception as e: x = ("err", str(e), [], b"")
                time.sleep(2)
            return x
        f, st, h, b = redat((u, q.data, q.get_header("Range")), fa)
        if f == "http": raise urllib.error.HTTPError(u, st, "păstrat", http.client.HTTPMessage(), io.BytesIO(b))
        if f == "err": raise urllib.error.URLError(st)
        return Rasp(u, st, h, b)
    urllib.request.urlopen = urlopen; sys.path.insert(0, os.getcwd()); sys.argv = [script]
    import logging; logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    import radar_galati as rg
    hg, ls = rg.http_get, rg.listing; M = real.fromtimestamp(T - 360, D.timezone.utc).strftime("%Y%m%d%H%M")

    def http_get(path, rng=None, tries=4):
        if os.environ.get("FIX_INGHET"): raise FileNotFoundError(path)
        def fa():
            try: return hg(path, rng, tries)
            except FileNotFoundError: return None
        x = redat(("anm", path, rng), fa)
        if x is None: raise FileNotFoundError(path)
        return x
    rg.http_get = http_get; rg.listing = lambda c: {} if os.environ.get("FIX_INGHET") else {k: v for k, v in ls(c).items() if k[:12] <= M}; rg.refresh_stations = lambda *a: None
    if script == "radar_oprire":
        rg.RUN_T0 = T; rg.main(); sys.exit()
    if script == "radar_galati.py":
        if os.environ.get("POARTA"): import poarta46; poarta46.inregistreaza(rg, os.environ["POARTA"])
        rg.RUN_T0 = T; rg.main()
        n = json.load(open("radar/frames.json"))["frames"][-1]; import numpy as np; print("FIX| cadrul", n["key"], "prognoză" if n["nowcast"] else "fără prognoză", "yw", n.get("yw"), "WIS2" if n.get("wis2") else "")
        # prognoza reținută de evaluarea oficială din acest cadru
        import evaluare as e; st = json.loads(open("data/stations.js", encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]; os.makedirs("captura", exist_ok=True); e.ED = os.path.abspath("captura")
        e.save_pending = lambda src, name, issue, ids, vt, lead, V, pdur: np.savez("captura/%s_%s.npz" % (src, issue), vt=vt, lead=lead, **{k: np.asarray(z) for k, z in V.items()})
        e.capture_radar([x[0] for x in st], np.array([x[2] for x in st], float), np.array([x[3] for x in st], float))
    else:
        import runpy; runpy.run_path(script, run_name="__main__")


def ruleaza(d, mod, T, script, prima, extra={}):
    t = time.time(); x = subprocess.run([sys.executable, "-u", os.path.abspath(__file__), "copil", str(T), script, prima], cwd=d, env={**E, **extra, "WIS2_MOD": mod, "HARTI_CLOUD": "1", "RADAR_SEPARAT": "1"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=2400)
    er = re.findall(r"^.*(?:Traceback|Error:|a eșuat).*$", x.stdout, re.M); lin = re.findall(r"^FIX\|.*$|^.*(?:corecția intensității cu pluv|corecția afișată|WIS2 \(OMM).*$", x.stdout, re.M)
    print("FIX| %-10s %-7s %-20s cod %d, %.0f s%s" % (os.path.basename(d), mod, script + (" tara" if "DRUM_ZONA" in extra else ""), x.returncode, time.time() - t, "; probleme: %s" % er[:3] if er else "")); [print("FIX|     ", l[:220]) for l in dict.fromkeys(lin)]
    if x.returncode: print("\n".join(x.stdout.splitlines()[-25:]))
    for a, _, F in os.walk(d):                         # fișierele scrise acum primesc ora fixă: vârsta lor e aceeași în toți arborii
        for f in F:
            p = os.path.join(a, f)
            if not os.path.islink(p) and os.path.getmtime(p) > T: os.utime(p, (T, T))
    return x.returncode


FARA = ()
SARE = re.compile(r"(^|/)(__pycache__|\.git|captura_)|\.(py|log|pyc|html|yml|md|sha256)$|^drumuri_date/wis2/|lock|lacat|ruleaza")
def amprente(d, doar):
    """conținutul fiecărui fișier; la npz, tablourile (fără ora din arhiva zip); la JSON, fără câmpurile cu durata rulării"""
    import numpy as np, gzip
    F = {}
    for q in doar:
        for a, _, N in os.walk(os.path.join(d, q)) if os.path.isdir(os.path.join(d, q)) else [(d, 0, [q])]:
            for f in N:
                p = os.path.join(a, f); r = os.path.relpath(p, d)
                if SARE.search(r) or not os.path.exists(p): continue
                if f.endswith(".npz"):
                    try:
                        with np.load(p, allow_pickle=True) as z: b = b"|".join(k.encode() + str((z[k].shape, z[k].dtype)).encode() + z[k].tobytes() for k in sorted(z.files) if k != "cand" and k not in FARA)      # cand: clipa reținerii, din ceasul fișierului
                    except Exception as e: b = b"stricat"
                else:
                    b = open(p, "rb").read()
                    if r == "data/meta.js": b = re.sub(rb'"updated": ?"[^"]*"', b"", b)
                    if f.endswith(".dat") and b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
                F[r] = hashlib.sha256(b).hexdigest()
    return F


U0 = "https://opendata.geo.meteoromania.ro/data/stations/stations.geojson"
rau = []
def v(ce, ok, det=""): print("FIX| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
def deosebiri(A, B): return sorted(k for k in set(A) | set(B) if A.get(k) != B.get(k))
def pe_fel(L): return dict(collections.Counter(re.sub(r"\d{6,}", "#", x) for x in L).most_common(12))
def cod_audit(M, B):
    """dovada că se rulează commitul auditat: HEAD, arbore curat și aceleași fișiere în fiecare copie"""
    for n, d, v_ in (("main", M, os.environ.get("SHA_MAIN")), ("ramura", B, os.environ.get("SHA_AUDIT"))):
        g = lambda *a: subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, check=True).stdout.strip(); v("codul %s este commitul cerut, nemodificat" % n, g("rev-parse", "HEAD") == v_ and not g("status", "--porcelain", "--untracked-files=no"), "%s, arborele %s" % (g("rev-parse", "HEAD"), g("rev-parse", "HEAD^{tree}")))
def cod_copii(D, M, B, V=None):
    for n, d in D.items():
        c = V if n == "vechi" else M if n == "main" else B; F = [f for f in subprocess.run(["git", "-C", c, "ls-files", "*.py"], capture_output=True, text=True, check=True).stdout.split("\n") if f and "/" not in f]; q = [f for f in F if open(c + "/" + f, "rb").read() != open(d + "/" + f, "rb").read()]; v("%s a rulat codul din %s: %d fișiere .py identice" % (n, os.path.basename(c), len(F)), not q, q[:5])
def adauga_ore(d, AR, W, T, dela):
    """orele de după `dela`, care nu există încă: rândurile reale EUMETNET / WIS2 de la aceeași oră din zile întregi anterioare. Aceleași în toți arborii"""
    import calendar; h = lambda t: calendar.timegm(time.strptime(t, "%Y-%m-%dT%H")); s_ = lambda x: time.strftime("%Y-%m-%dT%H", time.gmtime(x)); A = json.load(open(d + "/arhiva_orara.json")); p = d + "/drumuri_date/wis2/arhiva.json"; w = json.load(open(p)) if os.path.exists(p) else {}
    pline = lambda o: sum(1 for x in AR.values() if o in x and len(x[o]) <= 9 and x[o][4] is not None) >= 80
    x = h(dela) + 3600
    while x + 1800 <= T:
        y = next(x - 86400 * k for k in range(1, 12) if pline(s_(x - 86400 * k))); z = next((x - 86400 * k for k in range(1, 12) if len(W.get(s_(x - 86400 * k), {})) >= 100), None)
        for s0, q in AR.items():
            if s_(y) in q: A.setdefault(s0, {})[s_(x)] = q[s_(y)]
        if z: w[s_(x)] = W[s_(z)]
        x += 3600
    os.makedirs(os.path.dirname(p), exist_ok=True)
    for f, o in ((d + "/arhiva_orara.json", A), (p, w)): json.dump(o, open(f, "w"), separators=(",", ":")); os.utime(f, (T - 60, T - 60))
def muta_radarul(d, T):
    """ultimul cadru radar primește ora probei, la fel în toți arborii: altfel, la +6 … +108 h, ploaia ar fi prea veche și viiturile nu s-ar mai recalcula"""
    p = d + "/radar/"; q = json.load(open(p + "frames.json")); f = dict(q["frames"][-1]); m = T // 300 * 300 - 300; k = time.strftime("%Y%m%d%H%M", time.gmtime(m)); o = f["key"]
    if k <= o: return
    for x in ("_C.dat", "_N.dat"):
        if os.path.exists(p + o + x): shutil.copyfile(p + o + x, p + k + x); os.utime(p + k + x, (T - 60, T - 60))
    f.update(key=k, t=time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(m))); q["frames"].append(f)
    open(p + "frames.json", "w").write(json.dumps(q)); open(p + "frames.js", "w").write("window.RADAR_STATE=" + json.dumps(q) + ";\n")
def arbore(nume, cod, stare):
    d = os.path.abspath(nume); shutil.copytree(stare, d, symlinks=True); shutil.copytree(cod, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git")); return d


ADAPT = r"^(radar_cache|qpe)/(?!wis2_)"          # toată starea radarului, nu doar verificările
def radar(M, B, V, S, arh):
    AR = json.load(open(arh)); st0 = json.load(open(S + "/qpe/stare.json")); ult = max(st0["done"]); import calendar
    ep = lambda k: calendar.timegm(time.strptime(k[:12], "%Y%m%d%H%M")); T0 = (ep(ult) // 1800 + 1) * 1800; T0 += 1800 if T0 - ep(ult) < 900 else 0; N = int(os.environ.get("MOMENTE", "6")); MO = [T0 + 1800 * k for k in range(N)]
    SEC = {"main": ["oprit"] * N, "oprit": ["oprit"] * N, "arhiva": ["arhiva"] * N, "produse": ["produse"] * N, "trecere": ["oprit", "arhiva", "produse", "produse", "oprit", "oprit"][6 - N:], "vechi": ["produse"] * N}
    D = {n: arbore("T_" + n, {"main": M, "vechi": V}.get(n, B), S) for n in SEC}; W = json.load(open(D["produse"] + "/drumuri_date/wis2/arhiva.json")) if os.path.exists(D["produse"] + "/drumuri_date/wis2/arhiva.json") else {}
    cod_audit(M, B); cod_copii(D, M, B, V)
    print("FIX| starea: ultimul moment radar %s; momentele probei: %s; ore WIS2 %d" % (ult, [time.strftime("%d.%m %H:%M", time.gmtime(x)) for x in MO], len(W)))
    for k, m in enumerate(MO):
        T = m + 360; h = lambda t: calendar.timegm(time.strptime(t, "%Y-%m-%dT%H"))
        for n, d in D.items():
            json.dump({s: {t: r for t, r in x.items() if h(t) + 1800 <= T} for s, x in AR.items()}, open(d + "/arhiva_orara.json", "w"), separators=(",", ":")); os.makedirs(d + "/drumuri_date/wis2", exist_ok=True); json.dump({t: y for t, y in W.items() if h(t) + 720 <= T}, open(d + "/drumuri_date/wis2/arhiva.json", "w"), separators=(",", ":"))
            for f in ("arhiva_orara.json", "drumuri_date/wis2/arhiva.json"): os.utime(d + "/" + f, (T - 60, T - 60))
        print("FIX| ===== momentul", time.strftime("%d.%m %H:%M UTC", time.gmtime(m)), {n: s[k] for n, s in SEC.items()}); c = [ruleaza(D["main"], "oprit", T, "radar_galati.py", "1")]
        with ThreadPoolExecutor(4) as ex: c += list(ex.map(lambda n: ruleaza(D[n], SEC[n][k], T, "radar_galati.py", "0"), [n for n in SEC if n != "main"]))
        v("toate rulările s-au încheiat", not any(c), c); X = {n: amprente(d, ("radar_cache", "qpe", "radar", "captura", "rezultate_precipitatii")) for n, d in D.items()}; a = lambda F: {q: z for q, z in F.items() if re.search(ADAPT, q)}
        for n in ("oprit", "arhiva"): q = deosebiri(X["main"], X[n]); v("WIS2 %s = main: toate cele %d fișiere radar (stare, cadre, prognoze)" % (n, len(X["main"])), not q, pe_fel(q))
        for n in ("produse", "trecere"):
            q = deosebiri(a(X["main"]), a(X[n])); v("%s (%s) = main: %d fișiere, toată starea radarului (radar_cache, qpe)" % (n, SEC[n][k], len(a(X["main"]))), not q, pe_fel(q)); q = [z for z in deosebiri(X["main"], X[n]) if z.startswith("captura")]; v("%s: prognoza reținută de evaluarea oficială = main" % n, not q and any(z.startswith("captura/radar_") for z in X["main"]), q); q = [z for z in deosebiri(X["main"], X[n]) if not re.search(ADAPT, z) and "wis2_" not in z]; print("FIX|      restul deosebirilor:", pe_fel(q))
        q = deosebiri(a(X["main"]), a(X["vechi"])); print("FIX| ⚠ versiunea dinainte (87f9bdc), produse: %d fișiere adaptive diferite de main:" % len(q), pe_fel(q))
        if SEC["trecere"][k] == "oprit": q = [z for z in deosebiri(X["main"], X["trecere"]) if "wis2_" not in z]; print("FIX| %s după oprire, deosebiri rămase față de main:" % ("✅" if not q else "·"), pe_fel(q))
        sys.path.insert(0, os.path.abspath(M)); import numpy as np, evaluare as e
        for n in ("produse", "vechi"):
            J = json.load(open(D[n] + "/radar/frames.json"))["frames"][-1]["key"]; A, Q = (e.unpack_rgd("%s/radar/%s_C.dat" % (D[z], J))[0]["rate"] for z in ("main", n)); print("FIX|      intensitatea afișată %s față de main: medie %.4f → %.4f mm/h, celule schimbate %d" % (n, np.nanmean(A), np.nanmean(Q), (np.nan_to_num(A) != np.nan_to_num(Q)).sum()))
    for f in ("nl_verif.json", "verif_sm.json", "verif_ext.json", "nl_fiab.json"):
        p = {n: open(D[n] + "/radar_cache/" + f, "rb").read() for n in D if os.path.exists(D[n] + "/radar_cache/" + f)}; s = {n: hashlib.sha256(b).hexdigest()[:16] for n, b in p.items()}; i = open(S + "/radar_cache/" + f, "rb").read() if os.path.exists(S + "/radar_cache/" + f) else b""
        print("FIX| %s: la început %s; după cele %d momente: %s" % (f, hashlib.sha256(i).hexdigest()[:16], N, s)); f in ("nl_verif.json", "verif_sm.json", "nl_fiab.json") and v(f + " s-a schimbat în timpul probei (verificările chiar au rulat)", "main" in p and p["main"] != i)
        if p: v(f + ": identic în main, oprit, arhiva, produse, trecere", len({s.get(n) for n in s if n != "vechi"}) == 1)


OF = r"^arhiva_orara\.json$|^drumuri_date/(evaluare|evaluare_pagina|evaluare_proba)/|^drumuri_date/verif_modele\.json$|^radar_cache/(nl_|verif|inst_)"
PASI = (("obs_harti.py", {}), ("drumuri.py", {}), ("drumuri.py", {"DRUM_ZONA": "tara"}), ("inundatii_tara.py", {}), ("evaluare.py", {}))
def moduri(M, B, S):
    """WIS2 pornit 36 h, apoi oprit; la 6, 24, 48 și 72 h după ultima rulare cu WIS2, față de un main care a mers neîntrerupt"""
    ORE = (0, 20, 36, 42, 60, 84, 108); SEC = {"main": ["oprit"] * 7, "arhiva": ["arhiva"] * 7, "produse": ["produse"] * 7, "trecere": ["produse"] * 3 + ["oprit"] * 4, "repornire": ["oprit", "produse", "oprit", "produse", "oprit", "oprit", "oprit"]}; SEC = {n: x for n, x in SEC.items() if n in os.environ.get("ARBORI", " ".join(SEC)).split()}
    D = {n: arbore("T_" + n, M if n == "main" else B, S) for n in SEC}; cod_audit(M, B); cod_copii(D, M, B); T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri", "drumuri_date", "rezultate_precipitatii", "inundatii", "radar_cache"); AR = json.load(open(S + "/arhiva_orara.json")); W = json.load(open(S + "/drumuri_date/wis2/arhiva.json")); ult = max(o for x in AR.values() for o in x if o <= time.strftime("%Y-%m-%dT%H", time.gmtime(T0)))
    for k, o in enumerate(ORE):
        T = T0 + 3600 * o; print("FIX| ===== pasul %d, ceas +%d h, %s UTC" % (k + 1, o, time.strftime("%d.%m %H:%M", time.gmtime(T))), {n: s[k] for n, s in SEC.items()})
        for d in D.values(): adauga_ore(d, AR, W, T, ult); muta_radarul(d, T)
        for sc, ex_ in PASI:
            c = [ruleaza(D["main"], "oprit", T, sc, "1", ex_)]
            with ThreadPoolExecutor(4) as ex: c += list(ex.map(lambda n: ruleaza(D[n], SEC[n][k], T, sc, "0", ex_), [n for n in SEC if n != "main"]))
            v("%s%s: toate rulările s-au încheiat" % (sc, " (țara)" if ex_ else ""), not any(c), c)
        X = {n: amprente(d, doar) for n, d in D.items()}; of = lambda F: {q: z for q, z in F.items() if re.search(OF, q)}; import numpy as np
        t = {n: str(np.load(D[n] + "/drumuri_date/stare_drum_v2.npz")["t"]) for n in D}; print("FIX|      ora stării de bază a drumurilor:", t)
        ix = {n: json.loads(open(D[n] + "/inundatii/tara/index.js").read().split("=", 1)[1].rstrip().rstrip(";"))["updated"] for n in D}; v("viiturile s-au recalculat la acest pas în toți arborii", set(ix.values()) == {time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T))}, ix)
        for n in SEC:
            if n == "main": continue
            q = deosebiri(of(X["main"]), of(X[n])); v("%s (%s): arhiva oficială, evaluarea, ponderile, prognozele reținute și ponderile Drumuri = main, %d fișiere" % (n, SEC[n][k], len(of(X["main"]))), not q, pe_fel(q))
            q = [z for z in deosebiri(X["main"], X[n]) if re.search(r"(^|/)stare_(drum|troiene)|(^|/)ploaie_ore|(^|/)ora_\d", z)]; v("%s (%s): starea de bază (drumuri, troiene, ploaie orară, analize orare) = main neîntrerupt" % (n, SEC[n][k]), not q, pe_fel(q))
            q = [z for z in deosebiri(X["main"], X[n]) if not re.search(r"(^|/)wis2_", z)]; c = [z for z in q if "/nwpd_" in z and not (z in X["main"] and z in X[n])]; q = [z for z in q if z not in c]; j = "%s (%s): %d deosebiri față de main în toate cele %d fișiere" % (n, SEC[n][k], len(q), len(X["main"]))
            if SEC[n][k] == "produse": print("FIX|     ", j + ", așteptate:", pe_fel(q)); v("%s: WIS2 chiar schimbă produsele" % n, bool(q))
            else: on = [ORE[i] for i in range(k) if SEC[n][i] == "produse"]; v(j + (", la %d h după ultima rulare cu WIS2" % (o - on[-1]) if on else ""), not q, pe_fel(q)); w = [z for z in X[n] if re.search(r"(^|/)wis2_stare|(^|/)wis2_ploaie", z)]; v("%s: nu rămâne nicio stare de drum a WIS2" % n, not w, w[:4])
            if c: print("FIX|      câmpuri de model decodate, aflate numai într-un arbore (fără efect, nu conțin stații):", len(c))


def poarta(M, S):
    """PR #45 și #47, poarta 1: motorul de pe main rulează pe starea reală, câte o copie nouă la fiecare moment; intrările și ieșirile lui seamless se rețin și se refac în alt proces.
       Un moment contează numai dacă îmbinarea cu modelele chiar a rulat: codul 0 cu „rămâne prognoza radar de 2 ore” este eșec"""
    import calendar; ult = max(json.load(open(S + "/qpe/stare.json"))["done"]); ep = calendar.timegm(time.strptime(ult[:12], "%Y%m%d%H%M")); T0 = (ep // 1800 + 1) * 1800; P = os.path.abspath("poarta"); os.makedirs(P); N = int(os.environ.get("MOMENTE", "4"))
    MO = [T0 + 1800 * k for k in range(N)]
    for k, m in enumerate(MO):
        while time.time() < m + 1080: time.sleep(20)                 # după 15 min motorul face cadrul și cu radarele lipsă
        D = arbore("T_poarta%d" % k, M, S); shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poarta46.py"), D); c = ruleaza(D, "oprit", m + 1000, "radar_galati.py", "1", {"POARTA": P, "POARTA_PANA_LA": time.strftime("%Y%m%d%H%M", time.gmtime(m)), "RASPUNSURI": os.path.abspath("raspunsuri_%d" % k)}); n = "p_%s.pkl" % time.strftime("%Y%m%d%H%M", time.gmtime(m)); v("momentul %s: îmbinarea a rulat și a fost reținută" % time.strftime("%d.%m %H:%M", time.gmtime(m)), c == 0 and n in os.listdir(P), sorted(os.listdir(P)))
    D = os.path.abspath("T_poarta0"); x = subprocess.run([sys.executable, "-u", "-W", "ignore", "poarta46.py", P], cwd=D, env=E); v("fiecare termen refăcut identic", x.returncode == 0)


def lant(M, B, S, arh):
    """Radar cu WIS2 → Drumuri → captura de bază → evaluare.py, cap-coadă, cu capturi lipsă, incomplete și stricate; apoi numărarea oficială"""
    import calendar, numpy as np; ep = lambda k: calendar.timegm(time.strptime(k[:12], "%Y%m%d%H%M")); h = lambda t: calendar.timegm(time.strptime(t, "%Y-%m-%dT%H")); AR = json.load(open(arh)); W = json.load(open(S + "/drumuri_date/wis2/arhiva.json")); ult = max(json.load(open(S + "/qpe/stare.json"))["done"]); T0 = (ep(ult) // 1800 + 1) * 1800; T0 += 1800 if T0 - ep(ult) < 900 else 0
    D = {"main": arbore("T_main", M, S), "produse": arbore("T_produse", B, S)}; cod_audit(M, B); MOD = lambda n: "oprit" if n == "main" else "produse"; vechi = {n: set(os.listdir(d + "/drumuri_date/evaluare")) for n, d in D.items()}["main"]
    def baza(n): k = json.load(open(D[n] + "/radar/frames.json"))["frames"][-1]["key"]; return D[n] + "/radar_cache/wis2_baza_%s.dat" % k
    def incomplet(p):
        sys.path.insert(0, B); import evaluare as e, gzip, struct; F, H = e.unpack_rgd(p); b = gzip.decompress(open(p, "rb").read()); n = struct.unpack("<I", b[4:8])[0]; H2 = dict(H, f=H["f"][:-1]); j = json.dumps(H2).encode(); open(p, "wb").write(gzip.compress(b[:4] + struct.pack("<I", len(j)) + j + b[8 + n:len(b) - 2 * H["h"] * H["w"]]))
    taie = lambda p: open(p, "r+b").truncate(os.path.getsize(p) * 2 // 3); C = "/drumuri_date/wis2_captura/"
    def octet(p): x = bytearray(open(p, "rb").read()); x[len(x) // 2] ^= 255; open(p, "wb").write(bytes(x))
    STR = {"radar_lipsa": (0, lambda n: os.remove(baza(n))), "radar_trunchiat": (0, lambda n: taie(baza(n))), "radar_incomplet": (0, lambda n: incomplet(baza(n))), "radar_stricat": (0, lambda n: octet(baza(n))), "cuprins_lipsa": (1, lambda n: os.remove(D[n] + C + "index.js")), "termen_lipsa": (1, lambda n: os.remove(D[n] + C + "d_060.dat")), "termen_trunchiat": (1, lambda n: taie(D[n] + C + "d_060.dat")), "termen_stricat": (1, lambda n: octet(D[n] + C + "d_060.dat"))}
    fork = lambda n: D.__setitem__(n, shutil.copytree(D["produse"], os.path.abspath("T_" + n), symlinks=True))
    def pas(sc, T, L):
        c = [ruleaza(D["main"], "oprit", T, sc, "1")] if "main" in L else []
        with ThreadPoolExecutor(4) as ex: c += list(ex.map(lambda n: ruleaza(D[n], MOD(n), T, sc, "0"), [n for n in L if n != "main"]))
        v("%s: %d rulări încheiate" % (sc, len(c)), not any(c), c)
    def date(T):
        for d in D.values():
            json.dump({s: {t: r for t, r in x.items() if h(t) + 1800 <= T} for s, x in AR.items()}, open(d + "/arhiva_orara.json", "w"), separators=(",", ":")); json.dump({t: y for t, y in W.items() if h(t) + 720 <= T}, open(d + "/drumuri_date/wis2/arhiva.json", "w"), separators=(",", ":"))
            for f in ("/arhiva_orara.json", "/drumuri_date/wis2/arhiva.json"): os.utime(d + f, (T - 60, T - 60))
    def prog(n): F = amprente(D[n], ("drumuri_date/evaluare",)); return {os.path.basename(k): x for k, x in F.items() if os.path.basename(k).startswith("p_") and os.path.basename(k) not in vechi}
    for k in range(2):
        T = T0 + 3600 * k + 360; print("FIX| ===== ciclul %d, %s UTC" % (k + 1, time.strftime("%d.%m %H:%M", time.gmtime(T)))); date(T); pas("radar_galati.py", T, list(D)); fr = json.load(open(D["produse"] + "/radar/frames.json"))["frames"][-1]; v("cadrul radar folosește WIS2 și are fișierul de bază", fr.get("wis2") is True and os.path.exists(baza("produse")), fr["key"])
        if k == 0:
            for n, (u, f) in STR.items():
                if u == 0: fork(n); f(n)
        pas("drumuri.py", T, list(D)); m = open(D["produse"] + "/drumuri/index.js").read(); v("Drumuri a pornit de la cadrul radar cu WIS2", '"wis2": true' in m and time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(ep(fr["key"]))) in m[:400])
        if k == 0:
            for n, (u, f) in STR.items():
                if u == 1: fork(n); f(n)
        pas("evaluare.py", T, list(D)); P = {n: prog(n) for n in D}; fel = lambda F: dict(collections.Counter(x.split("_")[1] for x in F)); print("FIX|      prognoze reținute de la începutul probei:", {n: fel(x) for n, x in P.items()})
        v("ciclul %d: produse reține exact prognozele din main, cu aceleași valori" % (k + 1), P["produse"] == P["main"] and {"radar", "drumuri"} <= set(fel(P["main"])), fel(P["main"]))
        for n, (u, f) in STR.items():
            lip = {x for x in P["main"] if x not in P[n]}; v("%s, ciclul %d: lipsesc numai prognozele capturii stricate; celelalte au valorile din main" % (n, k + 1), all(P["main"].get(x) == y for x, y in P[n].items()) and sorted(x.split("_")[1] for x in lip) == (["drumuri", "radar"] if u == 0 else ["drumuri"]), sorted(lip))
    print("FIX| ===== oprire, fără niciun volum radar nou")                 # aceeași oră a imaginii, un minut mai târziu
    for n in ("oprire", "oprire_goala"): shutil.copytree(D["produse"], os.path.abspath("T_" + n), symlinks=True)
    p = "T_oprire_goala/radar/"; q = json.load(open(p + "frames.json")); cu = {x["key"] for x in q["frames"] if x.get("wis2")}; [os.remove(p + x) for x in os.listdir(p) if re.match(r"\d{12}_", x) and x[:12] not in cu]; q["frames"] = [x for x in q["frames"] if x["key"] in cu]; json.dump(q, open(p + "frames.json", "w")); open(p + "frames.js", "w").write("window.RADAR_STATE=" + json.dumps(q) + ";\n")      # ca după mai mult de 3 ore cu WIS2: toate cadrele sunt corectate
    for n in ("oprire", "oprire_goala"):
        d = os.path.abspath("T_" + n); st = lambda: json.load(open(d + "/radar/frames.json"))["frames"]; a = st(); c = ruleaza(d, "oprit", T + 60, "radar_oprire", "0"); b = st(); dat = {x[:12] for x in os.listdir(d + "/radar") if re.match(r"\d{12}_", x)}; mg = open(d + "/radar/mg_index.js").read()
        v("%s: cadrele cu WIS2 au dispărut la prima rulare, deși nu e nicio imagine nouă" % n, c == 0 and any(x.get("wis2") for x in a) and [x for x in a if not x.get("wis2")] == b and dat <= {x["key"] for x in b}, "%d → %d cadre; fișiere fără cadru: %s" % (len(a), len(b), sorted(dat - {x["key"] for x in b})[:3])); v("%s: pagina 0–8 h este cea fără WIS2, a aceluiași moment" % n, '"wis2"' not in mg and re.sub(r'"updated": "[^"]*"', "", mg) == re.sub(r'"updated": "[^"]*"', "", open(D["main"] + "/radar/mg_index.js").read()) and open(d + "/radar/mg_ultima.dat", "rb").read()[10:] == open(D["main"] + "/radar/mg_ultima.dat", "rb").read()[10:])
        c = ruleaza(d, "oprit", T + 120, "drumuri.py", "0"); m = open(d + "/drumuri/index.js").read(); v("%s: Drumuri rulează și nu mai folosește WIS2" % n, c == 0 and '"wis2"' not in m and time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(T + 120)) in m[:200]); shutil.rmtree(d)
    T = T0 + 3600 * 14; print("FIX| ===== numărarea oficială, cu observații EUMETNET (rândurile reale de la aceleași ore din zile anterioare), %s UTC" % time.strftime("%d.%m %H:%M", time.gmtime(T))); u0 = time.strftime("%Y-%m-%dT%H", time.gmtime(T0 - 3600))
    date(T0 + 360)
    for d in D.values(): adauga_ore(d, AR, W, T, u0)
    pas("evaluare.py", T, list(D)); Z = {n: json.load(open(d + "/drumuri_date/evaluare/zile.json")) for n, d in D.items()}; Z0 = json.load(open(S + "/drumuri_date/evaluare/zile.json"))
    def num(z): c = collections.Counter(); [c.update({k.split("|")[0]: x[0]}) for q in z.values() for k, x in q.items()]; return dict(c)
    N0 = num(Z0); N = {n: {k: x - N0.get(k, 0) for k, x in num(z).items()} for n, z in Z.items()}; print("FIX| comparații oficiale noi, pe surse:", N); v("produse: statisticile oficiale (număr, sume, tabele de contingență) identice cu main", Z["produse"] == Z["main"] and N["main"].get("radar", 0) > 0 and N["main"].get("drumuri", 0) > 0, N["main"])
    pond = lambda n: re.sub(r'"updated": "[^"]*"', "", open(D[n] + "/drumuri_date/evaluare_pagina/ponderi.js").read())
    for n in D: v("%s: ponderile publicate = main" % n, pond(n) == pond("main"))
    for n, (u, f) in STR.items():
        mo = lambda z: {(d, k): x for d, q in z.items() for k, x in q.items() if k.split("|")[0] == "modele"}; v("%s: modelele se numără la fel; Radar și Drumuri au numai mai puține comparații, niciodată altele" % n, mo(Z[n]) == mo(Z["main"]) and all(N[n].get(s_, 0) <= N["main"][s_] for s_ in ("radar", "drumuri")) and N[n]["drumuri"] < N["main"]["drumuri"] and (N[n]["radar"] < N["main"]["radar"]) == (u == 0), {s_: "%d din %d" % (N[n].get(s_, 0), N["main"][s_]) for s_ in ("radar", "drumuri")})


def ritm(M, B, S, arh):
    """Durata radarului în regim: câte o singură imagine nouă (5 minute), fără alte procese în paralel, rețeaua deja redată. Limita procesului este 500 s, iar volumele vin la 300 s"""
    import calendar, statistics; ep = lambda k: calendar.timegm(time.strptime(k[:12], "%Y%m%d%H%M")); h = lambda t: calendar.timegm(time.strptime(t, "%Y-%m-%dT%H")); AR = json.load(open(arh)); W = json.load(open(S + "/drumuri_date/wis2/arhiva.json")); ult = max(json.load(open(S + "/qpe/stare.json"))["done"]); T0 = (ep(ult) // 1800 + 1) * 1800; D = {"cald": arbore("T_cald", M, S), "main": arbore("T_main", M, S), "oprit": arbore("T_oprit", B, S), "produse": arbore("T_produse", B, S)}; cod_audit(M, B); R_ = {n: [] for n in D}
    for k in range(7):
        T = T0 + 300 * k + 360
        for n, d in D.items():
            for f, X in (("/arhiva_orara.json", {s: {t: r for t, r in x.items() if h(t) + 1800 <= T} for s, x in AR.items()}), ("/drumuri_date/wis2/arhiva.json", {t: y for t, y in W.items() if h(t) + 720 <= T})): os.makedirs(os.path.dirname(d + f), exist_ok=True); json.dump(X, open(d + f, "w"), separators=(",", ":")); os.utime(d + f, (T - 60, T - 60))
            t = time.time(); c = ruleaza(d, "produse" if n == "produse" else "oprit", T, "radar_galati.py", "1" if n == "cald" else "0"); k and R_[n].append(time.time() - t); c and rau.append(n)
    med = {n: statistics.median(x) for n, x in R_.items() if n != "cald"}; print("FIX| durate, s (6 imagini consecutive):", {n: [round(z) for z in x] for n, x in R_.items() if n != "cald"}, "; mediane", {n: round(x) for n, x in med.items()})
    v("oprit nu încetinește radarul (cel mult 10% față de main)", med["oprit"] <= 1.1 * med["main"], "%+.0f s" % (med["oprit"] - med["main"])); v("cu WIS2 radarul rămâne sub 300 s la fiecare imagine", max(R_["produse"]) < 300, "%+.0f s față de main; maxim %.0f s" % (med["produse"] - med["main"], max(R_["produse"])))


def analiza(M, B, S, W2):
    """PR-ul mic al analizei orare: codul nou trebuie să dea exact ce dă main când nu are nimic păstrat; apoi durata, la prima rulare și la următoarea"""
    import glob, numpy as np; T = int(time.time()) // 60 * 60
    # EUMETNET lipsește de la 24.12 03 UTC, deci producția nu mai face analize orare; pentru probă, golurile se umplu cu măsurătorile ANM reale luate din WIS2
    x = subprocess.run([sys.executable, "-c", "import json,wis2,sys; A=wis2.vedere(json.load(open(sys.argv[1]))); A={s:{t:r[:9] for t,r in x.items()} for s,x in A.items()}; json.dump(A,open(sys.argv[1],'w'),separators=(',',':')); print(sum(1 for x in A.values() for r in x.values() if len(r)>4 and r[4] is not None))", S + "/arhiva_orara.json"], cwd=W2, env={**os.environ, "WIS2_MOD": "produse"}, capture_output=True, text=True); v("arhiva probei are pluviometre", x.returncode == 0, x.stdout.strip() + x.stderr[-300:])
    m0 = arbore("T_main", M, S); v("main, rulare pregătitoare: analizele se păstrează cu amprenta veche", ruleaza(m0, "oprit", T - 60, "obs_harti.py", "1") == 0); D = {"main": m0, "main_gol": arbore("T_main_gol", M, m0), "ramura": arbore("T_ramura", B, m0)}; cod_audit(M, B); n0 = [f for f in glob.glob(D["main_gol"] + "/rezultate_precipitatii/ora_*.npz")]; [os.remove(f) for f in n0]; print("FIX| analize orare păstrate în producție:", len(n0))
    def P(n): return {os.path.basename(f): np.load(f) for f in glob.glob(D[n] + "/rezultate_precipitatii/ora_*.npz")}
    for k in range(2):
        for n in D:
            t = time.time(); v("%s: obs_harti.py s-a încheiat, rularea %d" % (n, k + 1), ruleaza(D[n], "oprit", T + 60 * k, "obs_harti.py", "1" if n == "main" and not k else "0") == 0, "%.0f s" % (time.time() - t))
        X = {n: P(n) for n in D}; C = {n: collections.Counter(str(z["sig"])[:2] for z in x.values()) for n, x in X.items()}; print("FIX|      amprente:", {n: dict(c) for n, c in C.items()})
        com = [f for f in X["ramura"] if f in X["main_gol"]]; q = [f for f in com if str(X["ramura"][f]["sig"]).startswith("v4") and not all(np.array_equal(X["ramura"][f][c], X["main_gol"][f][c], equal_nan=c == "P") for c in ("P", "method"))]; v("analizele refăcute de codul nou = cele calculate de main de la zero (%d)" % len(com), bool(com) and not q, q[:5])
        q = [f for f in X["ramura"] if f in X["main"] and not np.array_equal(X["ramura"][f]["P"], X["main"][f]["P"], equal_nan=True)]; print("FIX| analize păstrate de producție care diferă de calculul exact: %d din %d" % (len(q), len(X["main"])), [(f, "%.2f mm cel mult" % np.nanmax(np.abs(X["ramura"][f]["P"] - X["main"][f]["P"]))) for f in q[:12]])
        A = {n: {z: y for z, y in amprente(d, ("data", "arhiva_orara.json", "drumuri_date", "radar_cache", "qpe", "rezultate_precipitatii")).items() if "/ora_" not in z} for n, d in D.items()}; q = deosebiri(A["ramura"], A["main_gol"]); v("toate celelalte %d fișiere (hărți, arhiva oficială, evaluare, ponderi, starea radarului) = main fără analize păstrate" % len(A["main"]), not q, pe_fel(q)); q = deosebiri(A["ramura"], A["main"]); print("FIX|      față de main cu analizele păstrate:", len(q), pe_fel(q)); v("arhiva oficială, evaluarea, ponderile și starea radarului = main", not [z for z in q if not z.startswith("data/")], [z for z in q if not z.startswith("data/")][:5])


def compat(M, B, V, S):
    """ramura cu noul main integrat: oprit = noul main; cu WIS2 = commitul dinainte de actualizare (numai semnătura analizelor orare diferă); după oprire = noul main"""
    global FARA
    SEC = {"main": ("oprit",) * 3, "oprit": ("oprit",) * 3, "vechi": ("produse", "produse", "oprit"), "acum": ("produse", "produse", "oprit")}; PA = (0, 2) if os.environ.get("SCURT") else (0, 1, 2); SEC = {n: x for n, x in SEC.items() if n in ("main", "acum") or not os.environ.get("SCURT")}; D = {n: arbore("T_" + n, {"main": M, "vechi": V}.get(n, B), S) for n in SEC}; cod_audit(M, B); cod_copii(D, M, B, V)
    T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri", "drumuri_date", "rezultate_precipitatii", "inundatii", "radar_cache"); st = lambda d: json.loads(open(d + "/data/stations.js", encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))
    for k in PA:
        T = T0 + 3600 * (0, 1, 7)[k]; print("FIX| ===== pasul %d, ceas %s UTC" % (k + 1, time.strftime("%d.%m %H:%M", time.gmtime(T))), {n: x[k] for n, x in SEC.items()}); [muta_radarul(d, T) for d in D.values()]
        for sc, ex_ in PASI:
            c = [ruleaza(D["main"], "oprit", T, sc, "1", ex_)]
            with ThreadPoolExecutor(3) as ex: c += list(ex.map(lambda n: ruleaza(D[n], SEC[n][k], T, sc, "0", ex_), list(SEC)[1:]))
            v("%s%s: toate rulările s-au încheiat" % (sc, " (țara)" if ex_ else ""), not any(c), c)
        FARA = (); X = {n: amprente(D[n], doar) for n in ("main", "oprit", "acum") if n in D}; FARA = ("sig",); Y = {n: amprente(D[n], doar) for n in ("vechi", "acum") if n in D}; npz = lambda q: [z for z in q if not re.search(r"/nwpd_", z)]
        if "oprit" in D: q = npz(deosebiri(X["main"], X["oprit"])); v("WIS2 oprit = noul main, %d fișiere, cu tot cu semnături" % len(X["main"]), not q, pe_fel(q))
        if "vechi" in D: q = npz(deosebiri(Y["vechi"], Y["acum"])); v("ramura actualizată = ramura dinainte (%s), %d fișiere" % (SEC["acum"][k], len(Y["acum"])), not q, pe_fel(q))
        q = [z for z in deosebiri(X["main"], X["acum"]) if re.search(OF, z)]; v("%s: arhiva oficială, evaluarea și ponderile = noul main" % SEC["acum"][k], not q, pe_fel(q))
        import glob, numpy as np; print("FIX|      semnături:", {n: dict(collections.Counter(("wis2 " if "wis2_" in f else "") + str(np.load(f)["sig"])[:2] for f in glob.glob(D[n] + "/rezultate_precipitatii/*ora_*.npz"))) for n in D})
        if SEC["acum"][k] == "oprit": q = npz(deosebiri(X["main"], X["acum"])); w = [z for z in q if re.search(r"(^|/)wis2_", z)]; q = [z for z in q if z not in w]; v("după oprire: 0 deosebiri față de noul main în cele %d fișiere" % len(X["main"]), not q, pe_fel(q)); print("FIX|      fișiere proprii WIS2, necitite cu WIS2 oprit:", len(w), dict(collections.Counter(os.path.dirname(z) for z in w))); continue
        a, b = st(D["main"])["h"], st(D["acum"])["h"]; ids = [x[0] for x in st(D["acum"])["st"]]; BA = json.load(open(D["main"] + "/arhiva_orara.json")); print("RECUP| proveniența valorilor fără WIS2, ultimele 48 h:", dict(collections.Counter("buletin" if len(x[o]) > 9 else "EUMETNET" for x in BA.values() for o in sorted(b)[-48:] if o in x and x[o][2] is not None))); ore = sorted(b)[-48:]; n = lambda x, c: sum(1 for o in ore for z in (x.get(o) or {}).get(c, []) if z is not None)
        for c, nume in (("pr", "precipitații orare"), ("g", "rafale"), ("t", "temperaturi")):
            if n(b, c): print("RECUP| %s, ultimele %d ore (%s … %s): %d valori la stații fără WIS2, %d cu WIS2; suma %.1f → %.1f" % (nume, len(ore), ore[0], ore[-1], n(a, c), n(b, c), *(sum(z for o in ore for z in (x.get(o) or {}).get(c, []) if z is not None) for x in (a, b))))
            q = [(ids[i], o, z, b[o][c][i], "buletin" if len(BA[ids[i]][o]) > 9 else "EUMETNET") for o in ore for i, z in enumerate((a.get(o) or {}).get(c, [])) if z is not None and b[o][c][i] != z]
            if n(b, c): v("%s: nicio valoare EUMETNET existentă nu a fost schimbată" % nume, not [x for x in q if x[4] == "EUMETNET"], [x for x in q if x[4] == "EUMETNET"][:4]); print("FIX|      valori din buletinul orar ANM înlocuite cu mesajul WIS2:", len(q), q[:6])


def completare(M, B, S):
    """orele salvate din 24.12: ce se schimbă pe pagini față de main cu WIS2 pornit, ce nu are voie să se schimbe, și oprirea"""
    import gzip, glob
    SEC = {"main": M, "ramura": B}; D = {n: arbore("T_" + n, c, S) for n, c in SEC.items()}; T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri", "drumuri_date", "rezultate_precipitatii", "inundatii", "radar_cache")
    js = lambda p: json.loads((lambda t: t[t.index("=", t.index("window.")) + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read())); C = json.loads(gzip.open(D["ramura"] + "/wis2_completare.json.gz").read())
    for k, (ore, mod) in enumerate(((0, "produse"), (6, "oprit"))):
        T = T0 + 3600 * ore; print("FIX| ===== pasul %d, ceas %s UTC, WIS2 %s" % (k + 1, time.strftime("%d.%m %H:%M", time.gmtime(T)), mod)); [muta_radarul(d, T) for d in D.values()]
        for sc, ex_ in PASI:
            t = time.time(); a = ruleaza(D["main"], mod, T, sc, "1", ex_); t1 = time.time(); c = ruleaza(D["ramura"], mod, T, sc, "0", ex_); v("%s%s: s-a încheiat, main %.0f s, ramura %.0f s" % (sc, " (țara)" if ex_ else "", t1 - t, time.time() - t1), not a and not c, (a, c))
        X = {n: amprente(d, doar) for n, d in D.items()}; q = [z for z in deosebiri(X["main"], X["ramura"]) if not re.search(r"/nwpd_", z)]
        if mod == "oprit": w = [z for z in q if "wis2" in z]; v("cu WIS2 oprit: 0 deosebiri față de main în %d fișiere" % len(X["main"]), not [z for z in q if z not in w], pe_fel([z for z in q if z not in w])); print("FIX|      fișiere proprii WIS2, necitite:", pe_fel(w)); continue
        print("FIX|      fișiere schimbate de completare:", pe_fel(q)); o = [z for z in q if re.search(OF, z)]; v("arhiva oficială, evaluarea și ponderile: neschimbate", not o, pe_fel(o))
        a, b = js(D["main"] + "/data/stations.js"), js(D["ramura"] + "/data/stations.js"); ids = [x[0] for x in b["st"]]; BA = json.load(open(D["ramura"] + "/arhiva_orara.json")); N = collections.Counter(); r = []
        for t, z in b["h"].items():
            for i, s in enumerate(ids):
                w = ((C.get(t) or {}).get(s[-5:]) or {}).get("r") or [None] * 7; e = (BA[s].get(t) or []) if len(BA[s].get(t) or []) <= 9 else []
                for f, j, m_, nz in (("pr", 4, 1, 1), ("g", 1, 3.6, 0), ("w", 0, 3.6, 0), ("t", 2, 1, 1)):
                    x, y = a["h"][t][f][i], z[f][i]
                    if x == y: N[f, "la fel"] += 1; continue
                    ok = t in C and w[j] is not None and y is not None and abs(y - w[j] * m_) <= .5 * 10 ** -nz + 1e-6 and (len(e) <= j or e[j] is None); N[f, "adăugate" if x is None else "înlocuiesc buletinul"] += ok; ok or r.append((s, t, f, x, y, w[j]))
        v("stațiile: orice valoare nouă este exact cea din mesajul salvat, în orele lipsă; restul e neschimbat, EUMETNET rămâne", not r, "%s %s" % ({"%s %s" % k_: n for k_, n in sorted(N.items())}, r[:5]))
        i = next(i for i, x in enumerate(b["st"]) if x[1].startswith("Olten")); print("FIX| Oltenița, ploaia zilnică înainte → acum:", {d: (a["d"][d]["r"][i], b["d"][d]["r"][i]) for d in sorted(b["d"])[-5:] if b["d"][d].get("r") and a["d"].get(d, {}).get("r")})
        print("FIX| stații cu ziua completă înainte → acum:", {d: (sum(x is not None for x in a["d"][d]["r"]), sum(x is not None for x in b["d"][d]["r"])) for d in sorted(b["d"])[-5:] if b["d"][d].get("r") and a["d"].get(d, {}).get("r")})
        for n in D: j = js(D[n] + "/inundatii/tara/index.js"); print("FIX| viituri, %s: actualizat %s, sol %s, semnal acum %s; văi %s" % (n, j["updated"], j["semnale"]["sol"], j["rezumat"][0]["semnal"].get("so"), j["rezumat"][0]["vai"][:6]))


def lista_anm(S):
    import urllib.request
    try: urllib.request.urlopen(U0, timeout=40).read(); print("FIX| lista stațiilor ANM: de la server")
    except Exception as e:                    # 28.12.2026, de la 17:17 UTC: serverul ANM închide conexiunea; aceeași listă, din ultima stare publicată, pentru toți arborii
        J = json.loads(open(S + "/data/stations.js", encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))["st"]; b = json.dumps({"features": [{"id": x[0], "properties": {"name": x[1], "lon": x[2], "lat": x[3], "elevation_m": x[4]}} for x in J]}).encode()
        os.makedirs(R, exist_ok=True); pickle.dump(("ok", 200, [], b), open(os.path.join(R, hashlib.sha256(repr((U0, None, None)).encode()).hexdigest()), "wb")); print("FIX| lista stațiilor ANM: serverul nu răspunde (%s); %d stații din ultima stare, la fel pentru toți arborii; exemplu %s" % (e, len(J), J[0]))


def eum42(M, B, S):
    """PR #42 față de main, pe aceleași răspunsuri ale rețelei: arhiva, produsele, proveniența, WIS2 și evaluarea oficială trebuie să fie identice"""
    lista_anm(S); T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri_date", "rezultate_precipitatii"); st = lambda d: json.load(open(d + "/drumuri_date/evaluare/zile.json"))
    for mod in ("produse", "oprit"):
        D = {"main": arbore("U_main_" + mod, M, S), "ramura": arbore("U_ramura_" + mod, B, S)}
        for k, (sc, dt) in enumerate((("obs_harti.py", 0), ("evaluare.py", 300), ("obs_harti.py", 1800), ("evaluare.py", 2100))):
            for n, p in (("main", "1"), ("ramura", "0")): v("WIS2 %s, %s, pasul %d, %s: s-a încheiat" % (mod, sc, k + 1, n), not ruleaza(D[n], mod, T0 + dt, sc, p))
            X = {n: amprente(d, doar) for n, d in D.items()}; q = deosebiri(X["main"], X["ramura"]); v("WIS2 %s, după pasul %d: 0 deosebiri față de main în %d fișiere (evaluare: %d)" % (mod, k + 1, len(X["main"]), sum("evaluare" in f for f in X["main"])), not q, q[:5])
        A = {n: json.load(open(d + "/arhiva_orara.json")) for n, d in D.items()}; v("WIS2 %s: fiecare stație–oră–variabilă și proveniența sunt identice (%d stații)" % (mod, len(A["main"])), A["main"] == A["ramura"]); v("WIS2 %s: sumele oficiale identice" % mod, st(D["main"]) == st(D["ramura"]), "%d zile" % len(st(D["main"])))


def schimburi(D, B, P, mod, a, u, sh):
    """B38-4 și reapariția analizelor, pe starea reală: schimb.py al ramurii, fiecare pas în proces nou, copii separate"""
    py = lambda c, *z: subprocess.run([sys.executable, "-W", "ignore", "-c", c, *map(str, z)], cwd=B, env={**E, "WIS2_MOD": mod}, capture_output=True, text=True); RP = "/rezultate_precipitatii"
    car = lambda d, r=RP: {f: sh(d + r + "/carantina/" + f) for f in os.listdir(d + r + "/carantina")} if os.path.isdir(d + r + "/carantina") else {}
    def stare(nume, din): d = os.path.abspath(nume); shutil.rmtree(d, ignore_errors=True); os.makedirs(d + "/radar_cache"); shutil.copytree(din + RP, d + RP); shutil.copy(din + "/arhiva_orara.json", d); return d
    ST = "import schimb,sys; schimb.stage(sys.argv[1])"; AP = "import schimb,sys; print('PRELUAT' if schimb.apply_products(sys.argv[1]) else 'NEPRELUAT')"
    RAD = "import sys,numpy as np,radar_galati as g\ng.RES=sys.argv[1]\nfor h in sys.argv[2:]: print(g.adjust_hour_1km(np.ones(g.GLAT.shape,np.float32),h)[1])"
    # ce folosește radarul la o oră: „baza” (analiza orară de bază), „wis2” (analiza WIS2 separată, făcută din perechile ei) sau „nimic”
    CE_F = "import sys,os,numpy as np,radar_galati as g\ng.RES=sys.argv[1]\nfor h in sys.argv[2:]:\n p=os.path.basename(g.wis2.cale_ora(g.RES,h)); m=g.adjust_hour_1km(np.ones(g.GLAT.shape,np.float32),h)[1]; print('nimic' if m is None else 'wis2' if p.startswith('wis2_') else 'baza')"
    fol = lambda d, *o: (lambda x: x.stdout.split() if x.returncode == 0 else [x.stderr[-300:]])(py(CE_F, d + RP, *o)); are_b = lambda d, h: os.path.exists(d + RP + "/ora_%s.npz" % h); are_w = lambda d, h: mod != "oprit" and os.path.exists(d + RP + "/wis2_ora_%s.npz" % h); astept = lambda d, h, act: "wis2" if are_w(d, h) else "baza" if act else "nimic"
    C = car(D["ramura"]); pr = "WIS2 %s, schimb: " % mod; ore = (a, u); mut = lambda x, y: (shutil.rmtree(y + "/_produse", ignore_errors=True), shutil.move(x + "/_produse", y + "/_produse"))
    # 1. set abandonat cu singurul exemplar
    for nume, marc in (("expirat", "%.0f" % (time.time() - 7 * 3600)), ("fără marcaj", None), ("marcaj corupt", "x")):
        s, b = stare("S1", D["ramura"]), stare("S2", D["ramura"]); shutil.rmtree(b + RP + "/carantina"); x = py(ST, s); mut(s, b); f = b + "/_produse/complet"; os.remove(f) if marc is None else open(f, "w").write(marc); n0 = {q: sh(b + RP + "/" + q) for q in os.listdir(b + RP) if os.path.isfile(b + RP + "/" + q)}; y = py(AP, b)
        v(pr + "set %s cu singurele exemplare: respins, dar cele %d fișiere din carantină au trecut în stare, SHA-256 identic; analizele stării neschimbate" % (nume, len(C)), x.returncode == y.returncode == 0 and "NEPRELUAT" in y.stdout and len(C) == 4 and car(b) == C and n0 == {q: sh(b + RP + "/" + q) for q in n0}, (x.stderr + y.stderr)[-300:])
    # 2. reîmpachetare peste un set nepreluat
    s, b = stare("S1", D["ramura"]), stare("S2", D["ramura"]); shutil.rmtree(b + RP + "/carantina"); py(ST, s); mut(s, b); x = py(ST, b); v(pr + "reîmpachetare: exemplarele sunt în setul nou", x.returncode == 0 and car(b + "/_produse") == C, x.stderr[-300:])
    # 3. un set făcut din starea dinaintea invalidării aduce din nou analizele active
    s, b = stare("S1", P), stare("S2", D["ramura"]); v(pr + "setul vechi chiar are analizele active, iar radarul le-ar folosi", all(os.path.exists(s + RP + "/ora_%s.npz" % h) for h in ore) and "None" not in py(RAD, s + RP, *ore).stdout); py(ST, s); mut(s, b); y = py(AP, b); z = py(RAD, b + RP, *ore)
    v(pr + "după preluarea lui, radarul nu folosește analizele invalidate, iar carantina este întreagă", "NEPRELUAT" not in y.stdout and "PRELUAT" in y.stdout and z.stdout.split() == ["None", "None"] and set(C.items()) <= set(car(b).items()), (y.stdout + y.stderr + z.stdout + z.stderr)[-300:])
    rest = lambda d: {q: sh(d + RP + "/" + q) for q in os.listdir(d + RP) if q.endswith(".npz") and q not in ["ora_%s.npz" % h for h in ore]}; v(pr + "celelalte analize ale setului au trecut neschimbate", rest(b) == rest(P) and len(rest(b)) > 5, len(rest(b)))
    # B38-5: starea are o invalidare mai nouă a aceleiași analize; setul vine cu una veche, revalidată, și cu analiza activă
    CE = """import sys,json,shutil,schimb;from pathlib import Path
r,p,ora,m,rev=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4],sys.argv[5]
f=[x for x in (r/'carantina').glob('ora_'+ora+'_*.json')][0]; j=json.loads(f.read_text()); j['mutat']=m; j['id']=m; f.write_text(json.dumps(j))
if rev!='-': shutil.copy(p/('ora_'+ora+'.npz'),r); (r/'revalidari.json').write_text(json.dumps({ora:{'sha256':j['sha256'],'la':rev,'generatie':schimb.ore_invalidate(r)[ora][1]}}))"""
    for nume, vs, vb, activ in (("invalidarea nouă este în stare", ("2026-12-29T10:00:00Z", "2026-12-29T11:00:00Z"), ("2026-12-29T12:00:00Z", "-"), False), ("invalidarea nouă este în set", ("2026-12-29T12:00:00Z", "-"), ("2026-12-29T10:00:00Z", "2026-12-29T11:00:00Z"), False), ("revalidare după ultima invalidare", ("2026-12-29T12:00:00Z", "2026-12-29T13:00:00Z"), ("2026-12-29T10:00:00Z", "-"), True)):
        s, b = stare("S1", D["ramura"]), stare("S2", D["ramura"]); e = [py(CE, d + RP, P + RP, a, *v_) for d, v_ in ((s, vs), (b, vb))]; py(ST, s); mut(s, b); y = py(AP, b); z = fol(b, a); ok = are_b(b, a) == activ and z == [astept(b, a, activ)]
        v(pr + "%s: analiza de bază a orei %s %s; radarul folosește: %s" % (nume, a, "este activă" if activ else "nu este activă", z), ok and not any(q.returncode for q in e) and "NEPRELUAT" not in y.stdout and set(x[:-5] for x in C if x.endswith(".json")) <= set(car(b)), (y.stdout + y.stderr + "".join(q.stderr for q in e))[-300:])
    # 4. readusă la cerere: rămâne activă și după un schimb; se pornește din starea ramurii, unde ambele ore sunt numai în carantină
    b = stare("S2", D["ramura"]); v(pr + "înainte de readucere nicio analiză de bază a celor două ore nu este activă", not are_b(b, a) and not are_b(b, u))
    x = py("import obs_harti as o,sys; o.RES_DIR=sys.argv[1]; o.restaureaza_analiza(sys.argv[2])", b + RP, a); py(ST, b); s = stare("S1", D["ramura"]); mut(b, s); y = py(AP, s); z = fol(s, *ore); v(pr + "analiza readusă la cerere rămâne activă după schimb, cealaltă nu; radarul folosește: %s" % z, x.returncode == 0 and are_b(s, a) and not are_b(s, u) and z == [astept(s, a, True), astept(s, u, False)] and sh(s + RP + "/ora_%s.npz" % a) == sh(P + RP + "/ora_%s.npz" % a), (x.stderr + y.stdout)[-300:])


def doisprezece(M, B, S):
    """1. starea reală: ramura = main. 2. o oră recentă scade la 11 pluviometre: ramura șterge numai analiza ei; radarul lipsă sau ora incompletă nu șterg nimic"""
    import glob; W = {**os.environ, "WIS2_MOD": "produse"}; T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri_date", "rezultate_precipitatii"); ora = lambda d: sorted(os.path.basename(f) for f in glob.glob(d + "/rezultate_precipitatii/*ora_*.npz"))
    lista_anm(S)
    D = {"main": arbore("T_main", M, S), "ramura": arbore("T_ramura", B, S)}
    for n, p in (("main", "1"), ("ramura", "0")): v("starea reală, WIS2 pornit, %s: s-a încheiat" % n, not ruleaza(D[n], "produse", T0, "obs_harti.py", p))
    X = {n: amprente(d, doar) for n, d in D.items()}; q = deosebiri(X["main"], X["ramura"]); v("starea reală: 0 deosebiri față de main în %d fișiere" % len(X["main"]), not q, pe_fel(q))
    P = arbore("T_pregatire", M, S); x = subprocess.run([sys.executable, "-c", "import json,wis2; A=wis2.vedere(json.load(open('arhiva_orara.json'))); json.dump({s:{t:r[:9] for t,r in x.items()} for s,x in A.items()},open('arhiva_orara.json','w'))"], cwd=P, env=W, capture_output=True, text=True); v("pregătire: arhiva de bază cu pluviometre recente", x.returncode == 0, x.stderr[-200:]); [os.remove(f) for f in glob.glob(P + "/rezultate_precipitatii/wis2_ora_*")]
    v("pregătire: main face analizele de bază", not ruleaza(P, "oprit", T0, "obs_harti.py", "1")); U = [f[4:14] for f in ora(P) if f[4:14] >= time.strftime("%Y%m%d%H", time.gmtime(T0 - 30 * 3600))]; print("FIX|      analize de bază din ultimele 30 h:", len(U)); V = U[:-3]
    if len(V) < 5: print("FIX| REZULTAT doisprezece: NU SE POATE PROBA ACUM: prea puține analize de bază; nu spune nimic despre cod"); sys.exit(3)
    E["FIX_INGHET"] = U0; W["FIX_INGHET"] = U0; print("FIX|      de aici intrările sunt înghețate: nicio cerere nouă sau păstrată, în afară de lista stațiilor; aceleași fișiere pentru toți arborii")
    a, r, i, u = V[-2], V[-4], V[-1], V[-3]; iso = lambda k: "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:])
    A = json.load(open(P + "/arhiva_orara.json")); n = lambda k, c: sum(1 for x in A.values() for y in [x.get(iso(k))] if y and len(y) > c and y[c] is not None); inainte = {k: (n(k, 4), n(k, 2)) for k in (a, r, i)}
    for k in (a, r, i):
        c = t = 0
        for x in A.values():
            y = x.get(iso(k))
            if not y: continue
            if len(y) > 4 and y[4] is not None: c += 1; y[4] = y[4] if c <= 11 else None
            if k == i and y[2] is not None: t += 1; y[2] = y[2] if t <= 15 else None
    # ora u: 12 pluviometre valide, iar la unul radarul nu are valoare (auditul PR #38)
    g12 = []
    for s_, x in A.items():
        y = x.get(iso(u))
        if y and len(y) > 4 and y[4] is not None: g12.append((s_, y))
    cod = """import sys,json,os,numpy as np,obs_harti as o
from datetime import datetime,timezone
u=sys.argv[1]; T=datetime.strptime(u,'%Y%m%d%H').replace(tzinfo=timezone.utc); st={x[0]:x for x in json.loads(open('data/stations.js',encoding='utf-8').read().split('=',1)[1].strip().rstrip(';'))['st']}
def camp():
    a,b=o.radar_pair(T); return a if b is None else b if a is None else np.where(np.isfinite(a),a,b)
S=[s for s in sys.argv[2].split(',') if s in st]; j,i=o.gauge_cells([st[s][2] for s in S],[st[s][3] for s in S]); R=camp(); ok=[k for k in range(len(S)) if np.isfinite(R[j[k],i[k]])]; al=[]
for k in ok:
    if (j[k],i[k]) not in {(j[q],i[q]) for q in al}: al.append(k)
al=al[:12]; q=al[0]
for d in (o.QPE_DIR,o.RCACHE):
    for f in os.listdir(d):
        if u in f and f.endswith(('.npy','.npz')):
            p=os.path.join(d,f); z=np.load(p)
            if f.endswith('.npy'):
                z=z.astype(np.float32); z[j[q],i[q]]=np.nan; np.save(p,z)
            else:
                z={k:z[k] for k in z.files}
                for k,v in z.items():
                    if v.shape==R.shape and v.dtype.kind=='f': v=v.copy(); v[j[q],i[q]]=np.nan; z[k]=v
                np.savez_compressed(p,**z)
R=camp(); print(json.dumps({'statii':[S[k] for k in al],'perechi':int(sum(np.isfinite(R[j[k],i[k]]) for k in al)),'radar la statii':int(np.isfinite(R[j,i]).sum())}))"""
    x = subprocess.run([sys.executable, "-c", cod, u, ",".join(s_ for s_, _ in g12)], cwd=P, env=W, capture_output=True, text=True); z = json.loads(x.stdout.splitlines()[-1]) if x.returncode == 0 else {}; v("pregătire: ora %s are 12 pluviometre și 11 perechi" % u, len(z.get("statii", [])) == 12 and z["perechi"] == 11, {k: n_ for k, n_ in z.items() if k != "statii"} or x.stderr[-400:])
    for s_, y in g12:
        if s_ not in z.get("statii", []): y[4] = None
    json.dump(A, open(P + "/arhiva_orara.json", "w")); rad = [f for f in glob.glob(P + "/**/*%s*.np[yz]" % r, recursive=True) if "ora_" not in f]; [os.remove(f) for f in rad]; print("FIX|      scade la 11: %s; la 11 și fără radar (%d fișiere scoase): %s; la 11 și numai 15 temperaturi: %s; înainte (pluviometre, temperaturi) %s, după %s" % (a, len(rad), r, i, inainte, {k: (n(k, 4), n(k, 2)) for k in (a, r, i)}))
    for mod in ("oprit", "produse"):
        D = {"main": arbore("T_main_" + mod, M, P), "ramura": arbore("T_ramura_" + mod, B, P)}; o0 = ora(P)
        for q_, p in (("main", "1"), ("ramura", "0")): v("cazul construit, WIS2 %s, %s: s-a încheiat" % (mod, q_), not ruleaza(D[q_], mod, T0, "obs_harti.py", p))
        dg = """import sys,json,numpy as np,obs_harti as o
from datetime import datetime,timezone
st={x[0]:x for x in json.loads(open('data/stations.js',encoding='utf-8').read().split('=',1)[1].strip().rstrip(';'))['st']}; A=json.load(open('arhiva_orara.json'))
for u in sys.argv[1:]:
    T=datetime.strptime(u,'%Y%m%d%H').replace(tzinfo=timezone.utc); k=T.strftime('%Y-%m-%dT%H'); S=[s for s in A if s in st and A[s].get(k) and len(A[s][k])>4 and A[s][k][4] is not None]; a,b=o.radar_pair(T); f=lambda R: None if R is None else int(np.isfinite(R[o.gauge_cells([st[s][2] for s in S],[st[s][3] for s in S])]).sum()); print(u,'pluviometre',len(S),'cu radar propriu',f(a),'cu radar ANM',f(b),end='; ')"""
        x = subprocess.run([sys.executable, "-c", dg, a, u, r, i], cwd=D["ramura"], env=E, capture_output=True, text=True); print("FIX|      după rulare:", x.stdout or x.stderr[-300:])
        pr = dict((q_.split()[0], q_.split()) for q_ in x.stdout.split("; ") if q_.strip()); v("WIS2 %s: cazul a rămas cel construit: 11 pluviometre; 12 cu 11 perechi; fără radar; oră incompletă" % mod, pr.get(a, [0]*3)[2] == "11" and pr.get(u, [0]*3)[2] == "12" and pr.get(u, [0]*7)[6] == "11" and pr.get(r, [0]*7)[6] == "None" and pr.get(i, [0]*3)[2] == "11", x.stdout)
        O = {k: set(ora(d)) for k, d in D.items()}; X = {k: amprente(d, doar) for k, d in D.items()}; q = deosebiri(X["main"], X["ramura"]); e = {"ora_%s.npz" % a, "ora_%s.npz" % u}; v("WIS2 %s: main păstrează analizele vechi" % mod, e <= O["main"]); v("WIS2 %s: ramura șterge numai analizele celor două ore (11 pluviometre; 12 pluviometre, dar 11 perechi); radarul lipsă și ora incompletă nu șterg" % mod, O["main"] - O["ramura"] == e and not O["ramura"] - O["main"] and {"ora_%s.npz" % r, "ora_%s.npz" % i} <= O["ramura"], sorted(O["main"] ^ O["ramura"])); cn = [z for z in q if re.search("/carantina/|/revalidari.json$", z)]; v("WIS2 %s: nicio altă deosebire în afara carantinei" % mod, {z.split("/")[-1] for z in q if z not in cn} == e, [z for z in q if z not in cn][:5])
        cq = D["ramura"] + "/rezultate_precipitatii/carantina/"; fise = {f: json.load(open(cq + f)) for f in sorted(os.listdir(cq)) if f.endswith(".json")}; sh = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest(); print("FIX|      fișe:", list(fise.values()))
        v("WIS2 %s: carantina are exact cele două analize, octet cu octet ca înainte, cu 11 perechi în fișă" % mod, {"ora_%s.npz" % j["ora"] for j in fise.values()} == e and len(os.listdir(cq)) == 4 and all(sh(cq + f[:-5]) == j["sha256"] == sh(P + "/rezultate_precipitatii/ora_%s.npz" % j["ora"]) and j["perechi"] == 11 for f, j in fise.items()))
        c1 = {f: sh(cq + f) for f in os.listdir(cq)}
        for q_, p in (("main", "1"), ("ramura", "0")): v("WIS2 %s, a doua rulare, %s: s-a încheiat" % (mod, q_), not ruleaza(D[q_], mod, T0 + 600, "obs_harti.py", p))
        X = {k: amprente(d, doar) for k, d in D.items()}; q = [z for z in deosebiri(X["main"], X["ramura"]) if not re.search("/carantina/|/revalidari.json$", z)]; v("WIS2 %s, a doua rulare: aceleași două deosebiri, carantina neschimbată" % mod, {z.split("/")[-1] for z in q} == e and c1 == {f: sh(cq + f) for f in os.listdir(cq)}, q[:5])
        for q_, p in (("main", "1"), ("ramura", "0")): v("WIS2 %s, evaluarea oficială, %s: s-a încheiat" % (mod, q_), not ruleaza(D[q_], mod, T0 + 900, "evaluare.py", p))
        ev = {k: {f: z for f, z in amprente(d, ("drumuri_date",)).items() if "eval" in f} for k, d in D.items()}; v("WIS2 %s: evaluarea oficială identică cu main în %d fișiere" % (mod, len(ev["main"])), len(ev["main"]) > 0 and ev["main"] == ev["ramura"], deosebiri(ev["main"], ev["ramura"])[:5])
        schimburi(D, B, P, mod, a, u, sh)
        for k_ in (a, u):
            x = subprocess.run([sys.executable, "obs_harti.py", "--restaureaza", k_], cwd=D["ramura"], env=E, capture_output=True, text=True); v("WIS2 %s: ora %s restaurată prin comandă" % (mod, k_), x.returncode == 0, x.stderr[-200:] if x.returncode else "")
        X = {k: amprente(d, doar) for k, d in D.items()}; q = [z for z in deosebiri(X["main"], X["ramura"]) if not re.search("/carantina/|/revalidari.json$", z)]; v("WIS2 %s: după restaurare starea este identică cu cea de pe main" % mod, not q, q[:5])
        if mod == "oprit":                       # revenirea la codul de pe main peste starea ramurii
            I = arbore("T_inapoi", M, D["ramura"]); v("revenire: codul de pe main peste starea ramurii, s-a încheiat", not ruleaza(I, mod, T0 + 1200, "obs_harti.py", "1") and not ruleaza(D["main"], mod, T0 + 1200, "obs_harti.py", "1")); q = [z for z in deosebiri(amprente(I, doar), amprente(D["main"], doar)) if not re.search("/carantina/|/revalidari.json$", z)]; v("revenire: 0 deosebiri", not q, q[:5])


if sys.argv[1] == "copil": copil(*sys.argv[2:5]); sys.exit()
globals()[sys.argv[1]](*map(os.path.abspath, sys.argv[2:])); print("FIX| REZULTAT %s:" % sys.argv[1], "PICĂ " + "; ".join(dict.fromkeys(rau)) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
