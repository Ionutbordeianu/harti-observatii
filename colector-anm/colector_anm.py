"""Colector local ANM Open Data (cercetare, NOWCAST PRO 2027). Numai biblioteca standard; ecCodes si h5py se folosesc daca exista, pentru decodare completa.
   python colector_anm.py [--dosar D:\\Meteo_Arhiva\\ANM_OpenData_2027] [--raport] [--verifica] [--numai-inventar]
Nu publica nimic, nu cere parole, nu sterge niciun fisier arhivat. Se opreste inainte sa treaca de buget sau de rezerva libera.
Coduri: 0 bine; 1 au ramas fisiere neaduse sau nevalide; 2 dosar sau parametri; 3 serverul nu raspunde; 4 spatiu sau buget; 7 alta pornire in curs."""
import argparse, collections, datetime as dt, email.utils, hashlib, json, os, random, re, shutil, sys, time, urllib.error, urllib.request as U
UTC = dt.timezone.utc; AICI = os.path.dirname(os.path.abspath(__file__)); MARCAJ = "COLECTOR_ANM.json"; BLOC = 1 << 20
acum = lambda: dt.datetime.now(UTC); iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")


BUGET_GB = 90      # aprobat de proprietar la 31.12.2026 (inainte 30): 90 + 25 prognoze + 45 radar = 160 GB, sub cei 200
class Oprire(Exception):
    def __init__(s, cod, text): super().__init__(text); s.cod = cod


class Nevalid(ValueError): pass


# ---------------- continutul: structura completa, rularea si termenul din fisier, nu din nume
def grib(b):
    """(rulari, termene, numar de mesaje, editii) din antete. Nevalid daca un mesaj este taiat sau intre mesaje sunt octeti straini"""
    p, n, R, H, E = 0, 0, set(), set(), set()
    while p < len(b):
        if b[p:p + 4] != b"GRIB":
            if not b[p:].strip(b"\0"): break
            raise Nevalid("octeti straini la pozitia %d" % p)
        if len(b) < p + 16: raise Nevalid("antet taiat")
        ed = b[p + 7]; L = int.from_bytes(b[p + 4:p + 7], "big") if ed == 1 else int.from_bytes(b[p + 8:p + 16], "big") if ed == 2 else 0
        if L < 40 or p + L > len(b): raise Nevalid("mesajul %d este taiat" % (n + 1))
        if b[p + L - 4:p + L] != b"7777": raise Nevalid("mesajul %d nu se incheie corect" % (n + 1))
        if ed == 1:
            s = p + 8; a, l, z, h, m, u, p1, p2, tr = b[s + 12], b[s + 13], b[s + 14], b[s + 15], b[s + 16], b[s + 17], b[s + 18], b[s + 19], b[s + 20]; an = (b[s + 24] - 1) * 100 + a; k = {0: 1 / 60, 1: 1, 2: 24, 10: 3, 11: 6, 12: 12}.get(u); t = (p1 << 8 | p2) if tr == 10 else p2 if tr in (2, 3, 4, 5) else p1
            if k is None: raise Nevalid("unitate de timp necunoscuta: %d" % u)
            t = t * k
        else:
            s = p + 16; x = {}
            while s < p + L - 4:
                q = int.from_bytes(b[s:s + 4], "big")
                if q < 5 or s + q > p + L - 4: raise Nevalid("sectiune gresita in mesajul %d" % (n + 1))
                x.setdefault(b[s + 4], s); s += q
            if not {1, 3, 4, 5, 7} <= set(x): raise Nevalid("lipsesc sectiuni in mesajul %d" % (n + 1))
            s = x[1]; an, l, z, h, m = int.from_bytes(b[s + 12:s + 14], "big"), b[s + 14], b[s + 15], b[s + 16], b[s + 17]; s = x[4]; tip = int.from_bytes(b[s + 7:s + 9], "big"); k = {0: 1 / 60, 1: 1, 2: 24, 13: 1 / 3600}.get(b[s + 17]); t = int.from_bytes(b[s + 18:s + 22], "big") * (k or 0)
            if tip == 8 and k:      # sfarsitul intervalului, data absoluta
                e = dt.datetime(int.from_bytes(b[s + 34:s + 36], "big"), *b[s + 36:s + 41], tzinfo=UTC); t = (e - dt.datetime(an, l, z, h, m, tzinfo=UTC)).total_seconds() / 3600
        try: R.add(dt.datetime(an, l, z, h, m, tzinfo=UTC))
        except ValueError: raise Nevalid("data nevalida in antet")
        H.add(round(t, 3)); E.add(ed); n += 1; p += L
    if not n: raise Nevalid("niciun mesaj GRIB")
    if len(R) != 1: raise Nevalid("mai multe rulari in acelasi fisier")
    return R.pop(), H, n, E


def hdf5(b):
    """rularea din atributul START_DATE; Nevalid daca fisierul este mai scurt decat spune el insusi"""
    v = b[8]; q = 8 if v in (2, 3) else 24 if v == 0 else 28; o = b[9] if v in (2, 3) else b[13]
    if o != 8 or v not in (0, 1, 2, 3): raise Nevalid("superbloc HDF5 necunoscut")
    sf = int.from_bytes(b[(28 if v in (2, 3) else q + 16):][:8], "little")
    if sf != len(b): raise Nevalid("HDF5 taiat: %d octeti din %d" % (len(b), sf))
    m = re.findall(rb"(\d{4}-\d\d-\d\d_\d\d):00:00", b); s = collections.Counter(m)
    if not s: raise Nevalid("rularea nu se gaseste in fisier")
    return dt.datetime.strptime(min(s).decode(), "%Y-%m-%d_%H").replace(tzinfo=UTC)


def adanc(b, fel):
    """decodare completa, daca bibliotecile exista: (eticheta, detalii)"""
    if os.environ.get("COLECTOR_PROBA") == "structura": return "structura", {}      # numai testele, cu fisiere construite
    if fel == "grib":
        try: import eccodes as ec
        except Exception: return "structura", {}
        P, p = [], 0
        while (p := b.find(b"GRIB", p)) >= 0:
            L = int.from_bytes(b[p + 4:p + 7], "big") if b[p + 7] == 1 else int.from_bytes(b[p + 8:p + 16], "big"); i = ec.codes_new_from_message(b[p:p + L])
            try:
                x = ec.codes_get_values(i); g = lambda k: ec.codes_get(i, k, ktype=str)
                if len(x) != ec.codes_get(i, "numberOfPoints") or not (x == x).all(): raise Nevalid("valori lipsa sau grila incompleta la mesajul %d" % (len(P) + 1))
                P.append("|".join((g("shortName"), g("typeOfLevel"), g("level"), g("stepType"), g("stepRange"))))
            except Nevalid: raise
            except Exception as e: raise Nevalid("ecCodes nu decodeaza mesajul %d: %s" % (len(P) + 1, str(e)[:80]))
            finally: ec.codes_release(i)
            p += L
        return "ecCodes", {"campuri": P}
    try: import h5py, io
    except Exception: return "structura", {}
    try:
        with h5py.File(io.BytesIO(b), "r") as f:
            N = []
            for k, d in f.items():
                if isinstance(d, h5py.Dataset): d[()] if d.size else None; N.append("%s%s" % (k, list(d.shape)))
            t = f["Times"][0].tobytes().decode() if "Times" in f else None; return "h5py", {"campuri": N, "valabil": t}
    except Exception as e: raise Nevalid("h5py nu citeste fisierul: %s" % str(e)[:80])


def valideaza(b, ore=None, ciclu=None, rulare=None):
    """{format, rulare, termen, valid, ...}; Nevalid cu motivul. ore, ciclu, rulare = ce spune numele fisierului; nepotrivirea este eroare"""
    if not b: raise Nevalid("fisier gol")
    if b[:4] == b"GRIB":
        r, H, n, E = grib(b); d = {"format": "GRIB%s" % "+".join(map(str, sorted(E))), "mesaje": n}; h = max(H)
        if ore is not None and abs(h - ore) > .01: raise Nevalid("termenul din fisier este +%g h, nu +%g h ca in nume" % (h, ore))
        q, x = adanc(b, "grib")
    elif b[:8] == b"\x89HDF\r\n\x1a\n":
        r = hdf5(b); d = {"format": "NetCDF4/HDF5"}; h = ore; q, x = adanc(b, "hdf5")
        if x.get("valabil") and h is not None and dt.datetime.strptime(x["valabil"], "%Y-%m-%d_%H:%M:%S").replace(tzinfo=UTC) != r + dt.timedelta(hours=h): raise Nevalid("ora valabila din fisier nu corespunde numelui")
    elif b[:3] == b"CDF": raise Nevalid("NetCDF clasic: neverificat, se pastreaza numai ca esantion")
    else: raise Nevalid("format necunoscut: %r" % b[:8])
    if rulare and r != rulare: raise Nevalid("alta rulare decat in nume: %s" % iso(r))
    if ciclu is not None and r.hour != ciclu: raise Nevalid("rularea de la %02d in dosarul ciclului %02d" % (r.hour, ciclu))
    return {**d, "rulare": iso(r), "termen_h": h, "valid": iso(r + dt.timedelta(hours=h)) if h is not None else None, "verificat_cu": q, **x}


# ---------------- arhiva
def linie_taiata(x):
    """o inregistrare a noastra intrerupta de o pana de curent: numai zerouri sau un inceput de inregistrare fara sfarsit. Orice alta linie necitibila ramane eroare"""
    y = x.strip(b"\0 \r\t"); return not y or y.startswith(b'{"la":"') and not y.endswith(b"}")


class Arhiva:
    def __init__(s, dosar, buget, liber, nou=True):
        s.d = os.path.abspath(dosar); s.buget, s.liber = buget, liber; u = os.path.splitdrive(s.d)[0]
        if u.upper() == "E:": raise Oprire(2, "Partitia E: nu se foloseste.")
        if u and not os.path.isdir(u + os.sep): raise Oprire(2, "Partitia %s nu este disponibila. Nu s-a scris nimic." % u)
        if os.path.exists(s.d) and os.listdir(s.d) and not os.path.isfile(s.p(MARCAJ)): raise Oprire(2, "Dosarul %s exista si are alte fisiere. Nu le ating; alege alt dosar." % s.d)
        s.M = []; s.taiate = 0; s.man = s.p("manifest.jsonl"); s.folosit = 0
        if os.path.isfile(s.man):
            with open(s.man, "rb") as f: X = f.read().split(b"\n")
            for i, x in enumerate(X):
                if not x.strip(): continue
                try: s.M.append(json.loads(x))
                except ValueError:
                    s.taiate += 1
                    if not linie_taiata(x): raise Oprire(2, "manifest.jsonl are linia %d stricata. Nu s-a scris nimic; trimite fisierul." % (i + 1))
                    if i == len(X) - 1:
                        with open(s.man, "ab") as f: f.write(b"\n")   # ultima linie, taiata de o pana de curent: ramane, dar nu se foloseste nici acum, nici la pornirile urmatoare
        elif nou:
            if shutil.disk_usage(s.parinte()).free < liber + 64 * BLOC: raise Oprire(4, "Pe disc nu raman %.0f GB liberi. Nu s-a scris nimic." % (liber / 1e9))
            os.makedirs(s.d, exist_ok=True); json.dump({"program": "colector_anm", "creat": iso(acum()), "nota": "Date ANM Open Data, CC BY 4.0. Nu sterge manifest.jsonl."}, open(s.p(MARCAJ), "w"))
        s.folosit = sum(os.path.getsize(os.path.join(a, f)) for a, _, F in os.walk(s.d) for f in F) if os.path.isdir(s.d) else 0
        s.sha = {m["sha256"]: m for m in s.M if m["fel"] == "arhivat"}; s.vazut = {m["url"]: m for m in s.M if m["fel"] in ("arhivat", "duplicat", "nevalid")}; s.prima = {}
        for m in s.M:
            if m["fel"] == "aparut": s.prima[m["url"], m["index"]] = m["la"]

    def p(s, *a): return os.path.join(s.d, *a)
    def parinte(s):
        q = s.d
        while not os.path.isdir(q): q = os.path.dirname(q)
        return q
    def spatiu(s, octeti):
        """inainte de fiecare bloc: bugetul propriu si rezerva libera a discului"""
        if s.folosit + octeti > s.buget: raise Oprire(4, "BUGET: colectorul are %.2f GB din %.0f GB. Colectarea se opreste; nimic nu s-a sters." % (s.folosit / 1e9, s.buget / 1e9))
        f = shutil.disk_usage(s.parinte()).free
        if f - octeti < s.liber: raise Oprire(4, "SPATIU: raman %.2f GB liberi, iar rezerva este %.0f GB. Colectarea se opreste; nimic nu s-a sters." % (f / 1e9, s.liber / 1e9))
    def noteaza(s, **m):
        b = (json.dumps({"la": iso(acum()), **m}, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
        with open(s.man, "ab") as f: f.write(b); f.flush(); os.fsync(f.fileno())
        s.folosit += len(b); m = json.loads(b); s.M.append(m); return m


class Lacat:
    def __init__(s, p): s.p = p
    def __enter__(s):
        s.f = open(s.p, "a+b")
        try:
            if os.name == "nt": import msvcrt; s.f.seek(0); msvcrt.locking(s.f.fileno(), msvcrt.LK_NBLCK, 1)
            else: import fcntl; fcntl.flock(s.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: s.f.close(); raise Oprire(7, "Alta pornire este in curs.")
        return s
    def __exit__(s, *a): s.f.close()


# ---------------- reteaua: o singura legatura, pauza intre cereri, asteptare dupa erori
class Plafon(Exception): """fisierul ar trece de limita modelelor noi, dupa marimea REALA anuntata de server; nu s-a descarcat"""


class Retea:
    def __init__(s, pauza=.4, incercari=4, somn=time.sleep, termen=60): s.pauza, s.n, s.somn, s.t = pauza, incercari, somn, termen; s.cereri = s.octeti = s.erori = s.rand = 0
    def deschide(s, u, **h):
        er = None
        for k in range(s.n):
            if s.rand >= 12: raise Oprire(3, "Serverul ANM nu raspunde (%s). Reiau la pornirea urmatoare." % er)
            s.somn(s.pauza); s.cereri += 1
            try: r = U.urlopen(U.Request(u, headers={"User-Agent": "arhiva-cercetare-nowcast (uz propriu)", **h}), timeout=s.t); s.rand = 0; return r
            except urllib.error.HTTPError as e:
                er = "cod %d" % e.code
                if e.code in (304, 404, 403, 410, 416): s.rand = 0; raise
                ra = e.headers.get("Retry-After", ""); a = min(int(ra), 600) if ra.isdigit() else 5 * 3 ** k
            except Exception as e: er = type(e).__name__; a = 5 * 3 ** k
            s.erori += 1; s.rand += 1
            if k + 1 < s.n: s.somn(a)
        raise ConnectionError(er)

    def lista(s, u):
        """indexul nginx: [(nume, data ora marimea afisata)]; ConnectionError daca nu este un index intreg"""
        with s.deschide(u) as r: t = r.read().decode("utf-8", "replace")
        if "<h1>Index of" not in t or "</html>" not in t: raise ConnectionError("indexul este incomplet")
        return [(a, " ".join(c.split())) for a, c in re.findall(r'<a href="([^"?/][^"]*)">[^<]*</a>([^\n<]*)', t) if not a.startswith("..")]

    def adu(s, u, part, ar, maxim=None):
        """descarca in `part`, cu reluare numai daca fisierul de pe server este acelasi (If-Range cu ETag). Intoarce antetele. Marimea trebuie sa fie exact cea anuntata"""
        eticheta = part + ".etag"
        for k in range(s.n):
            de = os.path.getsize(part) if os.path.exists(part) and os.path.exists(eticheta) else 0; et = open(eticheta, encoding="utf-8").read() if de else ""; h = {"Range": "bytes=%d-" % de, "If-Range": et} if de and et else {}
            try: r = s.deschide(u, **h)
            except urllib.error.HTTPError as e:
                if e.code != 416: raise
                open(part, "wb").close(); os.remove(eticheta); continue
            try:
                with r:
                    a = dict((x.lower(), y) for x, y in r.headers.items()); reia = r.status == 206 and h; tot = int(a["content-range"].split("/")[1]) if reia else int(a.get("content-length", -1)); de = de if reia else 0
                    if tot < 0: raise Nevalid("serverul nu anunta marimea")
                    if maxim is not None and tot > maxim: raise Plafon("%d octeti, raman %d" % (tot, maxim))
                    ar.spatiu(tot - de); open(eticheta, "w", encoding="utf-8").write(a.get("etag", ""))
                    with open(part, "ab" if reia else "wb") as f:
                        while b := r.read(BLOC):
                            if maxim is not None and de + len(b) > maxim: raise Plafon("%d octeti PRIMITI, raman %d" % (de + len(b), maxim))
                            ar.spatiu(len(b)); f.write(b); s.octeti += len(b); de += len(b)
                        f.flush(); os.fsync(f.fileno())
                if de == tot: os.remove(eticheta); return a, tot
                if de > tot: raise Nevalid("mai multi octeti decat a anuntat serverul")
            except (Nevalid, Oprire, Plafon): raise
            except Exception: pass
            s.erori += 1; s.somn(5 * 3 ** k)
        raise ConnectionError("descarcare intrerupta")


# ---------------- colectarea
def descopera(R, S):
    """({model: [(cale, index)]}, dosarele necunoscute). Coboara cel mult un nivel sub dosarul modelului"""
    O, N = {}, {}
    for a, _ in R.lista(S["radacina"]):
        if not a.endswith("/"): continue
        m = a[:-1]; L = []
        try:
            for b, i in R.lista(S["radacina"] + a):
                if b.endswith("/"): L += [(b + c, j) for c, j in R.lista(S["radacina"] + a + b) if not c.endswith("/")]
                else: L.append((b, i))
        except (ConnectionError, urllib.error.HTTPError) as e: L = [(None, "index necitit: %s" % e)]
        (O if m in S["modele"] else N)[m] = L
    return O, N


def din_nume(q, c):
    m = re.fullmatch(q["fisier"], c)
    if not m: return None
    g = m.groupdict(); return {"ore": int(g["ore"]) if g.get("ore") else 24 * int(g["zi"]) + int(g["ora"]), "ciclu": int(g["ciclu"]) if g.get("ciclu") else None, "rulare": dt.datetime.strptime(g["rulare"], "%Y%m%d%H").replace(tzinfo=UTC) if g.get("rulare") else None}


def curata_cale(x): return re.sub(r"[^A-Za-z0-9._-]", "_", x).strip(". ") or "_"


def loc_nou(ar, S, model, azi):
    """octetii care mai incap pentru un model nou: limita zilei si limita tuturor modelelor noi, dupa marimile reale din manifest"""
    A = [m for m in ar.M if m["fel"] == "arhivat" and m["model"] not in S["modele"]]; return int(min(S["necunoscute"]["mb_pe_zi_si_model"] * 1e6 - sum(m["octeti"] for m in A if m["model"] == model and m["la"][:10] == azi), S["necunoscute"]["gb_in_total"] * 1e9 - sum(m["octeti"] for m in A)))


def unul(ar, R, S, model, cale, idx, nume, st):
    """un fisier: 'nou', 'duplicat', 'nevalid', 'neschimbat', 'disparut'"""
    u = S["radacina"] + model + "/" + cale; v = ar.vazut.get(u)
    if v and v["index"] == idx and v["fel"] != "nevalid": return "neschimbat"
    if v and v["fel"] == "nevalid" and v["index"] == idx and v.get("incercari", 1) >= 3: return "nevalid"
    if (u, idx) not in ar.prima: ar.prima[u, idx] = ar.noteaza(fel="aparut", url=u, index=idx)["la"]
    os.makedirs(ar.p("temp"), exist_ok=True); part = ar.p("temp", hashlib.sha256(u.encode()).hexdigest()[:24] + ".part")
    marime = lambda: sum(os.path.getsize(q) for q in (part, part + ".etag") if os.path.exists(q)); de_la = marime()
    try: a, tot = R.adu(u, part, ar, None if nume is not None else loc_nou(ar, S, model, iso(acum())[:10]))
    except urllib.error.HTTPError: ar.folosit += marime() - de_la; return "disparut"
    except ConnectionError: ar.folosit += marime() - de_la; raise      # partea adusa RAMANE in temp, pentru reluare, si se numara in spatiul folosit
    except (Plafon, Nevalid) as e:                           # raspuns prea mare sau fara marime: refuz controlat, fara urme pe disc
        for q in (part, part + ".etag"):
            if os.path.exists(q): os.remove(q)               # numai fisierul nostru temporar, neterminat
        ar.folosit -= de_la
        if isinstance(e, Plafon): return "peste limita zilei"
        ar.vazut[u] = ar.noteaza(fel="nevalid", url=u, model=model, index=idx, motiv=str(e), incercari=(v.get("incercari", 1) + 1 if v and v["fel"] == "nevalid" and v["index"] == idx else 1)); st["motive"][str(e)] += 1; return "nevalid"
    ar.folosit -= de_la; b = open(part, "rb").read(); h = hashlib.sha256(b).hexdigest(); lm = a.get("last-modified"); c = {"url": u, "model": model, "index": idx, "octeti": tot, "sha256": h, "etag": a.get("etag"), "scris_pe_server": iso(email.utils.parsedate_to_datetime(lm)) if lm else None, "prima_observare": ar.prima[u, idx], "receptie": iso(acum())}
    if h in ar.sha: ar.vazut[u] = ar.noteaza(fel="duplicat", cale=ar.sha[h]["cale"], **c); os.remove(part); return "duplicat"
    try: d = valideaza(b, **(nume or {}))
    except Nevalid as e:
        d = None; motiv = str(e)
        if nume is not None:                                 # poate fi inca in scriere: se cere din nou la pornirile urmatoare, de cel mult trei ori
            ar.vazut[u] = ar.noteaza(fel="nevalid", motiv=motiv, incercari=(v.get("incercari", 1) + 1 if v and v["fel"] == "nevalid" and v["index"] == idx else 1), **c); os.remove(part); st["motive"][motiv] += 1; return "nevalid"
        d = {"format": "necunoscut", "rulare": None, "termen_h": None, "valid": None, "verificat_cu": "nimic", "motiv": motiv}
    r = d["rulare"]; dos = ar.p(curata_cale(model), re.sub(r"[-:TZ]", "", r)[:10] if r else "esantion"); os.makedirs(dos, exist_ok=True); n = "_".join(curata_cale(x) for x in cale.split("/")); f = os.path.join(dos, n)
    if os.path.exists(f):
        q = os.path.splitext(n); f = os.path.join(dos, "%s__rev_%s%s" % (q[0], h[:12], q[1])); d["revizie"] = True
        if os.path.exists(f) and hashlib.sha256(open(f, "rb").read()).hexdigest() != h: raise Oprire(2, "Fisier neasteptat, neatins: " + f)
    os.replace(part, f)
    if hashlib.sha256(open(f, "rb").read()).hexdigest() != h: raise Oprire(2, "Discul nu pastreaza corect datele: " + f)
    ar.folosit += tot; m = ar.noteaza(fel="arhivat", cale=os.path.relpath(f, ar.d).replace("\\", "/"), **c, **d); ar.vazut[u] = ar.sha[h] = m; st["octeti"] += tot; return "revizie" if d.get("revizie") else "nou"


def colecteaza(ar, R, S, P=print, minute=170, ceas=time.monotonic):
    st = {"octeti": 0, "pe_server": {}, "motive": collections.Counter(), "modele": {}}; T = ceas() + 60 * minute; O, N = descopera(R, S); t = acum(); gata = True
    lipsa = sorted(set(S["modele"]) - set(O))
    if lipsa: P("Pe server nu sunt acum:", ", ".join(lipsa))
    lucru = []
    for m, L in O.items():
        q = S["modele"][m]; c = collections.Counter(); st["modele"][m] = c
        for x, i in L:
            if x is None: c["index necitit"] += 1; gata = False; continue
            g = din_nume(q, x)
            if g is None: c["nume necunoscut"] += 1; continue
            st["pe_server"][m] = max(st["pe_server"].get(m, 0), g["ore"])
            if g["ore"] > q["pana_la"] or g["rulare"] and q.get("zile_inapoi") and t - g["rulare"] > dt.timedelta(days=q["zile_inapoi"]): c["in afara selectiei"] += 1; continue
            lucru.append((q["ordine"], g["ore"], m, x, i, g))
    if N: P("PRODUSE NOI ANM, arhivate automat, in limita lor:", ", ".join("%s (%d fisiere)" % (m, len(L)) for m, L in sorted(N.items())))
    azi = iso(t)[:10]; nat = lambda x: [int(q) if q.isdigit() else q for q in re.split(r"(\d+)", x or "")]; nou_tot = sum(y["octeti"] for y in ar.M if y["fel"] == "arhivat" and y["model"] not in S["modele"]) / 1e6
    for m, L in N.items():                                   # model nou, cu nume inca necunoscute: fisierele intregi, in ordinea naturala a numelor (rularea si termenele mici intai), cel mult q MB pe zi si model; restul se numara
        c = st["modele"].setdefault(m + " (NOU)", collections.Counter()); c["fisiere pe server"] = len(L); mb = sum(y["octeti"] for y in ar.M if y["fel"] == "arhivat" and y["model"] == m and y["la"][:10] == azi) / 1e6; ar.noteaza(fel="inventar", model=m, fisiere=[[x, i] for x, i in L][:400]) if not any(y["fel"] == "inventar" and y["model"] == m and y["la"][:10] == azi for y in ar.M) else None
        for x, i in sorted((y for y in L if y[0]), key=lambda y: nat(y[0])):
            k = re.search(r"([\d.]+)([KMG]?)$", i); v = float(k[1]) * {"": 1e-6, "K": 1e-3, "M": 1, "G": 1e3}[k[2]] if k else 0
            z = ar.vazut.get(S["radacina"] + m + "/" + x)
            if z and z["index"] == i and z["fel"] != "nevalid": continue
            if mb + v <= S["necunoscute"]["mb_pe_zi_si_model"] and nou_tot + v <= 1000 * S["necunoscute"]["gb_in_total"]: mb += v; nou_tot += v; lucru.append((9, len(lucru), m, x, i, None))
            else: c["peste limita zilei"] += 1
    try:
        for _, _, m, x, i, g in sorted(lucru, key=lambda y: (y[0], y[1], y[2], y[3])):
            c = st["modele"][m if g is not None else m + " (NOU)"]
            if ceas() > T: c["ramase pentru data viitoare"] += 1; gata = False; continue
            try: s = unul(ar, R, S, m, x, i, g, st)
            except ConnectionError: s = "neadus"
            c[s] += 1; gata &= s not in ("neadus", "nevalid")
    finally:
        ar.noteaza(fel="pornire", pe_server_pana_la=st["pe_server"], cereri=R.cereri, erori=R.erori, octeti=st["octeti"], modele={k: dict(v) for k, v in st["modele"].items()}, motive=dict(st["motive"]))
        for m, c in sorted(st["modele"].items()): P("%-18s %s" % (m, ", ".join("%s %d" % x for x in c.items()) or "nimic"))
    return st, gata


def temporare(ar, nume=""):
    """fisierele neterminate din temp: raman pentru reluare, ocupa loc si nu sunt arhiva"""
    F = [e for e in os.scandir(ar.p("temp"))] if os.path.isdir(ar.p("temp")) else []; F = [(e.name, e.stat().st_size, e.stat().st_mtime) for e in F if e.is_file()]
    return ["Fisiere temporare%s: %d, %.1f MB, numarate in spatiul folosit; cel mai vechi din %s. Se reiau la pornirea urmatoare; nu sunt arhivate" % (nume and ", " + nume, len(F), sum(x[1] for x in F) / 1e6, dt.datetime.fromtimestamp(min(x[2] for x in F), UTC).strftime("%Y-%m-%d %H:%M"))] if F else []


def raport(ar, S, zi=None, proba=20):
    """raportul zilei (UTC): ce s-a gasit, ce lipseste, intarzierea reala, spatiul, proba de citire"""
    zi = zi or acum().strftime("%Y-%m-%d"); A = [m for m in ar.M if m["fel"] == "arhivat"]; Z = [m for m in A if m["la"][:10] == zi]; L = ["RAPORT COLECTOR ANM, %s (UTC), scris la %s" % (zi, iso(acum())), "Dosar: " + ar.d, ""]; W = [m for m in ar.M if m["fel"] == "pornire" and m["la"][:10] == zi]
    L.append("Porniri: %d; cereri %d, erori de retea %d" % (len(W), sum(m["cereri"] for m in W), sum(m["erori"] for m in W))); du = sum(m["fel"] == "duplicat" and m["la"][:10] == zi for m in ar.M); rau = [m for m in ar.M if m["fel"] == "nevalid" and m["la"][:10] == zi]
    n = len(Z) + len(rau); L.append("Arhivate azi: %d fisiere, %.2f GB; revizii %d, duplicate %d, nevalide %d; reusita %s" % (len(Z), sum(m["octeti"] for m in Z) / 1e9, sum(bool(m.get("revizie")) for m in Z), du, len(rau), "%.1f %%" % (100 * len(Z) / n) if n else "-"))
    if rau: L.append("  motive: " + "; ".join("%s x%d" % x for x in collections.Counter(m["motiv"] for m in rau).most_common(5)))
    L.append("Folosit: %.2f GB din bugetul de %.0f GB (%.1f %%; avertizari la 70, 85 si 95 %%); liber pe disc: %.1f GB, rezerva %.0f GB" % (ar.folosit / 1e9, ar.buget / 1e9, 100 * ar.folosit / ar.buget, shutil.disk_usage(ar.parinte()).free / 1e9, ar.liber / 1e9)); D = collections.Counter(m["la"][:10] for m in A); G = collections.Counter(); [G.update({m["la"][:10]: m["octeti"]}) for m in A]
    if len(D) >= 2: v = sorted(G)[1:]; r = sum(G[x] for x in v) / len(v); L.append("Consum mediu: %.2f GB pe zi; bugetul ajunge circa %.0f zile" % (r / 1e9, max(ar.buget - ar.folosit, 0) / r if r else 0))
    L += temporare(ar)
    L += ["", "MODEL / RULARE: termene arhivate din selectia ceruta, intarzierea scrierii pe server"]; K = collections.defaultdict(list); [K[m["model"], m["rulare"]].append(m) for m in A if m["rulare"]]
    for (mo, r), x in sorted(K.items(), key=lambda y: (y[0][0], y[0][1])):
        if r[:10] < (dt.date.fromisoformat(zi) - dt.timedelta(days=3)).isoformat(): continue
        H = sorted({m["termen_h"] for m in x}); q = S["modele"].get(mo); f = [h for h in range(int(min(q["pana_la"], max(H))) + 1) if h not in H] if q else []; i = [(dt.datetime.fromisoformat(m["scris_pe_server"].replace("Z", "+00:00")) - dt.datetime.fromisoformat(r.replace("Z", "+00:00"))).total_seconds() / 3600 for m in x if m["scris_pe_server"]]
        P_ = next((m["pe_server_pana_la"].get(mo) for m in reversed(ar.M) if m["fel"] == "pornire" and m.get("pe_server_pana_la")), None); L.append("  %-11s %s: %d termene, +%g ... +%g h%s; din selectie lipsesc %s; scris la +%.1f ... +%.1f h; verificat cu %s" % (mo, r[:13], len(H), H[0], H[-1], " (FILTRAT +0 ... +%d h, din +0 ... +%g h pe server)" % (q["pana_la"], P_) if q and P_ and P_ > q["pana_la"] else "", ", ".join(map(str, f[:12])) + (" ..." if len(f) > 12 else "") if f else "niciunul", min(i, default=0), max(i, default=0), "/".join(sorted({m["verificat_cu"] for m in x}))))
    E = sorted({m["model"] for m in A if m["model"] not in S["modele"]}); E and L.append("\nMODELE NOI, arhivate in limita a 400 MB pe zi fiecare: " + ", ".join(E) + ". Anunta-l pe Claude.")
    T = random.Random(zi).sample(A, min(proba, len(A))); b = [m for m in T if not os.path.isfile(ar.p(m["cale"])) or hashlib.sha256(open(ar.p(m["cale"]), "rb").read()).hexdigest() != m["sha256"]]; L += ["", "Proba de citire: %d fisiere alese la intamplare, %d bune%s" % (len(T), len(T) - len(b), "" if not b else "; STRICATE: " + ", ".join(m["cale"] for m in b))]
    return "\n".join(L) + "\n", not b


def verifica(ar):
    baza = lambda m: re.sub(r"refacut_\d+/", "", m["cale"]) + ("|" + m["sha256"] if m["url"].startswith("mg_") else ""); rau = {m["cale"] for m in ar.M if m["fel"] == "defect"}; T = [m for m in ar.M if m["fel"] == "arhivat"]; ok = {baza(m) for m in T if m["cale"] not in rau}; A = [m for m in T if m["cale"] not in rau or baza(m) not in ok]      # o versiune stricata, deja refacuta, nu se mai socoteste
    b = [m["cale"] for m in A if not os.path.isfile(ar.p(m["cale"])) or hashlib.sha256(open(ar.p(m["cale"]), "rb").read()).hexdigest() != m["sha256"]]; are = {m["cale"] for m in T}; s = [os.path.relpath(os.path.join(a, f), ar.d).replace("\\", "/") for a, _, F in os.walk(ar.d) for f in F]; s = [x for x in s if "/" in x and x not in are and not x.startswith(("temp/", "rapoarte/"))]; return len(A), b, s


def main(a=None):
    q = argparse.ArgumentParser(); q.add_argument("--dosar", default=r"D:\Meteo_Arhiva\ANM_OpenData_2027"); q.add_argument("--surse", default=os.path.join(AICI, "surse.json")); q.add_argument("--buget-gb", type=float, default=BUGET_GB); q.add_argument("--liber-gb", type=float, default=50); q.add_argument("--minute", type=float, default=170)
    q.add_argument("--raport", action="store_true"); q.add_argument("--verifica", action="store_true"); q.add_argument("--numai-inventar", action="store_true"); q.add_argument("--jurnal", action="store_true"); a = q.parse_args(a)
    try:
        if a.liber_gb < 50 and not os.environ.get("COLECTOR_PROBA") or a.buget_gb > BUGET_GB and not os.environ.get("COLECTOR_PROBA"): raise Oprire(2, "Rezerva minima este 50 GB, iar bugetul maxim %d GB. Se pot numai inaspri." % BUGET_GB)
        S = json.load(open(a.surse, encoding="utf-8"))
        if a.numai_inventar:
            O, N = descopera(Retea(), S); [print("%-12s%s %d fisiere pe server" % (m, " (NOU)" if m in N else "", len(L))) for m, L in sorted({**O, **N}.items())]; print("Numai inventar: nu s-a scris nimic."); return 0
        ar = Arhiva(a.dosar, a.buget_gb * 1e9, a.liber_gb * 1e9)
        with Lacat(ar.p("colector.lacat")):
            ar = Arhiva(a.dosar, a.buget_gb * 1e9, a.liber_gb * 1e9); os.makedirs(ar.p("rapoarte"), exist_ok=True)
            if a.jurnal: sys.stdout = sys.stderr = open(ar.p("rapoarte", "jurnal_%s.txt" % acum().strftime("%Y%m")), "a", encoding="utf-8", buffering=1)
            print("---", iso(acum()), ar.d, flush=True)
            if a.verifica: n, b, s = verifica(ar); print("Verificate %d fisiere: %d bune, %d stricate sau lipsa, %d straine, neatinse." % (n, n - len(b), len(b), len(s))); [print("  STRICAT:", x) for x in b[:50]]; return int(bool(b))
            cod = 0; import masuri
            if not a.raport:
                masuri.inceput(ar, "anm")
                try: st, gata = colecteaza(ar, Retea(), S, minute=a.minute); cod = int(not gata); print("Adusi %.2f GB; folositi %.2f GB." % (st["octeti"] / 1e9, ar.folosit / 1e9))
                except (ConnectionError, urllib.error.URLError) as e: raise Oprire(3, "Serverul ANM nu raspunde (%s)." % e)
                except Oprire as e: ar.noteaza(fel="oprire", cod=e.cod, motiv=str(e)); print(e); cod = e.cod
            t, bun = raport(ar, S); f = ar.p("rapoarte", "RAPORT_%s.txt" % acum().strftime("%Y%m%d")); open(f, "w", encoding="utf-8").write(t); a.raport and print(t); print("Raport:", f, "| Cod:", cod or int(not bun)); cod = cod or int(not bun); N = [] if a.raport else masuri.praguri(ar, "Prognozele ANM"); a.raport or masuri.sfarsit(ar, "anm", cod)
        masuri.anunta(ar, N); return cod
    except Oprire as e: print(e); return e.cod


if __name__ == "__main__": sys.exit(main())
