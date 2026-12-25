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
    D.datetime = DT; time.time = lambda: T; os.makedirs(R, exist_ok=True); vechi = urllib.request.urlopen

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
        def fa():
            try: return hg(path, rng, tries)
            except FileNotFoundError: return None
        x = redat(("anm", path, rng), fa)
        if x is None: raise FileNotFoundError(path)
        return x
    rg.http_get = http_get; rg.listing = lambda c: {k: v for k, v in ls(c).items() if k[:12] <= M}; rg.refresh_stations = lambda *a: None
    if script == "radar_galati.py":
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
    print("FIX| %-10s %-7s %-20s cod %d, %.0f s%s" % (os.path.basename(d), mod, script + (" tara" if extra else ""), x.returncode, time.time() - t, "; probleme: %s" % er[:3] if er else "")); [print("FIX|     ", l[:220]) for l in dict.fromkeys(lin)]
    if x.returncode: print("\n".join(x.stdout.splitlines()[-25:]))
    for a, _, F in os.walk(d):                         # fișierele scrise acum primesc ora fixă: vârsta lor e aceeași în toți arborii
        for f in F:
            p = os.path.join(a, f)
            if not os.path.islink(p) and os.path.getmtime(p) > T: os.utime(p, (T, T))
    return x.returncode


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
                        with np.load(p, allow_pickle=True) as z: b = b"|".join(k.encode() + str((z[k].shape, z[k].dtype)).encode() + z[k].tobytes() for k in sorted(z.files) if k != "cand")      # cand: clipa reținerii, din ceasul fișierului
                    except Exception as e: b = b"stricat"
                else:
                    b = open(p, "rb").read()
                    if r == "data/meta.js": b = re.sub(rb'"updated": ?"[^"]*"', b"", b)
                    if f.endswith(".dat") and b[:2] == b"\x1f\x8b": b = gzip.decompress(b)
                F[r] = hashlib.sha256(b).hexdigest()
    return F


rau = []
def v(ce, ok, det=""): print("FIX| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
def deosebiri(A, B): return sorted(k for k in set(A) | set(B) if A.get(k) != B.get(k))
def pe_fel(L): return dict(collections.Counter(re.sub(r"\d{6,}", "#", x) for x in L).most_common(12))
def arbore(nume, cod, stare):
    d = os.path.abspath(nume); shutil.copytree(stare, d, symlinks=True); shutil.copytree(cod, d, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git")); return d


ADAPT = r"^(radar_cache|qpe)/(?!wis2_baza_)"          # toată starea radarului, nu doar verificările
def radar(M, B, V, S, arh):
    AR = json.load(open(arh)); st0 = json.load(open(S + "/qpe/stare.json")); ult = max(st0["done"]); import calendar
    ep = lambda k: calendar.timegm(time.strptime(k[:12], "%Y%m%d%H%M")); T0 = (ep(ult) // 1800 + 1) * 1800; T0 += 1800 if T0 - ep(ult) < 900 else 0; N = int(os.environ.get("MOMENTE", "6")); MO = [T0 + 1800 * k for k in range(N)]
    SEC = {"main": ["oprit"] * N, "oprit": ["oprit"] * N, "arhiva": ["arhiva"] * N, "produse": ["produse"] * N, "trecere": ["oprit", "arhiva", "produse", "produse", "oprit", "oprit"][6 - N:], "vechi": ["produse"] * N}
    D = {n: arbore("T_" + n, {"main": M, "vechi": V}.get(n, B), S) for n in SEC}; W = json.load(open(D["produse"] + "/drumuri_date/wis2/arhiva.json")) if os.path.exists(D["produse"] + "/drumuri_date/wis2/arhiva.json") else {}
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
            q = deosebiri(a(X["main"]), a(X[n])); v("%s (%s) = main: %d fișiere, toată starea radarului (radar_cache, qpe)" % (n, SEC[n][k], len(a(X["main"]))), not q, pe_fel(q)); q = [z for z in deosebiri(X["main"], X[n]) if z.startswith("captura")]; v("%s: prognoza reținută de evaluarea oficială = main" % n, not q and any(z.startswith("captura/radar_") for z in X["main"]), q); q = [z for z in deosebiri(X["main"], X[n]) if not re.search(ADAPT, z) and "wis2_baza" not in z]; print("FIX|      restul deosebirilor:", pe_fel(q))
        q = deosebiri(a(X["main"]), a(X["vechi"])); print("FIX| ⚠ versiunea dinainte (87f9bdc), produse: %d fișiere adaptive diferite de main:" % len(q), pe_fel(q))
        if SEC["trecere"][k] == "oprit": q = [z for z in deosebiri(X["main"], X["trecere"]) if "wis2_baza" not in z]; print("FIX| %s după oprire, deosebiri rămase față de main:" % ("✅" if not q else "·"), pe_fel(q))
        sys.path.insert(0, os.path.abspath(M)); import numpy as np, evaluare as e
        for n in ("produse", "vechi"):
            J = json.load(open(D[n] + "/radar/frames.json"))["frames"][-1]["key"]; A, Q = (e.unpack_rgd("%s/radar/%s_C.dat" % (D[z], J))[0]["rate"] for z in ("main", n)); print("FIX|      intensitatea afișată %s față de main: medie %.4f → %.4f mm/h, celule schimbate %d" % (n, np.nanmean(A), np.nanmean(Q), (np.nan_to_num(A) != np.nan_to_num(Q)).sum()))
    for f in ("nl_verif.json", "verif_sm.json", "verif_ext.json", "nl_fiab.json"):
        p = {n: open(D[n] + "/radar_cache/" + f, "rb").read() for n in D if os.path.exists(D[n] + "/radar_cache/" + f)}; s = {n: hashlib.sha256(b).hexdigest()[:16] for n, b in p.items()}; i = open(S + "/radar_cache/" + f, "rb").read() if os.path.exists(S + "/radar_cache/" + f) else b""
        print("FIX| %s: la început %s; după cele %d momente: %s" % (f, hashlib.sha256(i).hexdigest()[:16], N, s)); f in ("nl_verif.json", "verif_sm.json", "nl_fiab.json") and v(f + " s-a schimbat în timpul probei (verificările chiar au rulat)", "main" in p and p["main"] != i)
        if p: v(f + ": identic în main, oprit, arhiva, produse, trecere", len({s.get(n) for n in s if n != "vechi"}) == 1)


PASI = (("obs_harti.py", {}), ("drumuri.py", {}), ("drumuri.py", {"DRUM_ZONA": "tara"}), ("inundatii_tara.py", {}), ("evaluare.py", {}))
def moduri(M, B, S):
    SEC = {"main": ["oprit"] * 3, "arhiva": ["arhiva"] * 3, "produse": ["produse"] * 3, "trecere": ["produse", "oprit", "oprit"], "invers": ["oprit", "produse", "oprit"], "pauza_t": ["", "oprit", "oprit"], "pauza_i": ["oprit", "", "oprit"]}      # pauza_*: codul din main, rulat la fel la fiecare pas, dar cu starea drumurilor readusă la cea dinaintea pasului în care celălalt arbore are WIS2 pornit: exact ce trebuie să lase în urmă WIS2
    SEC = {n: x for n, x in SEC.items() if n in os.environ.get("ARBORI", " ".join(SEC)).split()}; STARE = [a + "/" + b for a, L in (("drumuri_date", ("stare_drum_v2", "stare_troiene", "stare_drum_500m_v2", "ploaie_ore")), ("drumuri_date/tara", ("stare_drum_v2", "stare_troiene", "ploaie_ore_tara"))) for b in (x + ".npz" for x in L)]
    D = {n: arbore("T_" + n, M if n == "main" or n.startswith("pauza") else B, S) for n in SEC}; T0 = int(time.time()) // 60 * 60; doar = ("data", "arhiva_orara.json", "drumuri", "drumuri_date", "rezultate_precipitatii", "inundatii", "radar_cache")
    OF = r"^arhiva_orara\.json$|^drumuri_date/(evaluare|evaluare_pagina|evaluare_proba)/|^drumuri_date/verif_modele\.json$|^radar_cache/(nl_|verif|inst_)"
    for k in range(3):
        T = T0 + 2100 * k; print("FIX| ===== pasul %d, ceas %s UTC" % (k + 1, time.strftime("%d.%m %H:%M", time.gmtime(T))), {n: s[k] for n, s in SEC.items()})
        PZ = [n for n in SEC if not SEC[n][k]]
        for n in PZ:
            for f in STARE:
                if os.path.exists(D[n] + "/" + f): shutil.copy2(D[n] + "/" + f, D[n] + "/" + f + ".inainte")
        for sc, ex_ in PASI:
            c = [ruleaza(D["main"], "oprit", T, sc, "1", ex_)]
            with ThreadPoolExecutor(4) as ex: c += list(ex.map(lambda n: ruleaza(D[n], SEC[n][k] or "oprit", T, sc, "0", ex_), [n for n in SEC if n != "main"]))
            v("%s%s: toate rulările s-au încheiat" % (sc, " (țara)" if ex_ else ""), not any(c), c)
        for n in PZ:
            for f in STARE:
                p = D[n] + "/" + f; os.replace(p + ".inainte", p) if os.path.exists(p + ".inainte") else os.path.exists(p) and os.remove(p)
        X = {n: {q: z for q, z in amprente(d, doar).items()} for n, d in D.items()}; o = lambda F: {q: z for q, z in F.items() if re.search(OF, q)}
        for n in SEC:
            if n == "main" or n.startswith("pauza"): continue
            q = deosebiri(o(X["main"]), o(X[n])); v("%s (%s): arhiva oficială, evaluarea, ponderile, prognozele reținute și ponderile Drumuri = main, %d fișiere" % (n, SEC[n][k], len(o(X["main"]))), not q, pe_fel(q))
            q = [z for z in deosebiri(X["main"], X[n]) if not re.search(r"(^|/)wis2_", z)]; T_ = "%s (%s): %d deosebiri față de main în toate cele %d fișiere" % (n, SEC[n][k], len(q), len(X["main"]))
            if n == "arhiva" or n == "invers" and k == 0: v(T_, not q, pe_fel(q))
            elif SEC[n][k] == "oprit": print("FIX| %s %s:" % ("✅" if not q else "·", "după oprire, " + T_), pe_fel(q)); ultim = q
            else: print("FIX| ", T_ + ":", pe_fel(q))
            if SEC[n][k] == "oprit" and "produse" in SEC[n][:k]:
                p = "pauza_t" if n == "trecere" else "pauza_i"; q = [z for z in deosebiri(X[p], X[n]) if not re.search(r"(^|/)wis2_", z)]
                c = [z for z in q if "/nwpd_" in z]; print("FIX|      câmpuri de model decodate, păstrate ca să nu fie citite din nou: %d numai într-un arbore, %d cu alt conținut" % (sum((z in X[p]) != (z in X[n]) for z in c), sum(z in X[p] and z in X[n] for z in c))); q = [z for z in q if z not in c or z in X[p] and z in X[n]]
                v("%s: după oprire, toate cele %d fișiere sunt ca în main cu starea drumurilor dinaintea WIS2" % (n, len(X[p])), not q, "%d %s" % (len(q), pe_fel(q)) if q else "")
                w = [z for z in X[n] if re.search(r"(^|/)wis2_", z)]; print("FIX|      fișiere WIS2 rămase pe disc, necitite cu WIS2 oprit:", len(w), pe_fel(w))


if sys.argv[1] == "copil": copil(*sys.argv[2:5]); sys.exit()
globals()[sys.argv[1]](*map(os.path.abspath, sys.argv[2:])); print("FIX| REZULTAT %s:" % sys.argv[1], "PICĂ " + "; ".join(dict.fromkeys(rau)) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
