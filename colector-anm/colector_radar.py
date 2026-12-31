"""Arhiva prospectiva pe D:, pentru NOWCAST PRO 2027: (1) prognoza operationala reala 0-8 h, exact cum a fost publicata; (2) volumele radar ANM native cu dubla polarizare.
   python colector_radar.py [--radacina D:\\Meteo_Arhiva] [--raport] [--verifica] [--jurnal]
ANM tine volumele circa 3 zile, deci orele pierdute cu laptopul oprit se recupereaza in acest timp. Prognoza se rescrie la 30 de minute: emiterile pierdute NU se mai pot recupera.
Tot setul (7 radare) are circa 5,8 GB pe zi; de aceea fiecare ora de radar este intai triata, pe toate cele 12 scanari. Masuratorile si hotararea raman in manifest, deci o ora nepastrata nu inseamna "fara ploaie".
O ora este "completa" numai cand toate fisierele asteptate sunt pe disc si verificate; altfel lipsurile, si numai ele, se cer din nou pana cand dispar de pe server.
Coduri, de la cel mai grav: 2 dosar, disc sau parametri; 4 spatiu sau buget; 5 date pierdute sau stricate, nerefacute (inclusiv ore incomplete definitiv); 3 un server nu raspunde; 1 a ramas ceva de adus;
8 nimic pastrat inca: nicio emitere sau nicio ora de radar, deci nicio dovada ca merge; 6 emiteri ale prognozei pierdute in ultimele 24 de ore (laptop oprit); 0 bine. 7: alta pornire in curs. Se intoarce codul cel mai grav; raportul le scrie pe toate."""
import argparse, collections, datetime as dt, hashlib, io, json, os, random, re, shutil, sys, threading, time, urllib.error
import colector_anm as c, masuri
from colector_anm import UTC, Nevalid, Oprire, acum, iso, temporare
H1 = dt.timedelta(hours=1); RADAR = os.environ.get("COLECTOR_RADAR", "https://opendata.meteoromania.ro/radar/"); PORTAL = os.environ.get("COLECTOR_PORTAL", "https://ionutbordeianu.github.io/harti-observatii/radar/")
PROD = ("dBZ", "ZDR", "KDP", "RhoHV", "V"); PRIM = ("BAR", "MED"); SEC = ("BUC", "BOB")      # Barnova si Medgidia acopera Galatiul; Bucuresti si Bobohalma, restul cercului de 400 km dinspre tara
MARIME = {"dBZ": "DBZH", "ZDR": "ZDR", "KDP": "KDP", "RhoHV": "RHOHV", "V": "VRADH"}; SCANARI = ["%02d" % m for m in range(0, 60, 5)]
GALATI = (45.4353, 28.0480); INCERCARI = 6                  # un fisier nevalid se cere din nou, de cel mult 6 ori
CALD = lambda t: 4 <= t.month <= 9
VERSIUNE = "2026-12-31 c (90 GB, praguri, RAM, completitudine, a doua copie)"
GRAV = (0, 6, 1, 3, 8, 5, 4, 2)                                 # de la bine la cel mai grav
def grav(*k): return max(k, key=lambda x: GRAV.index(x) if x in GRAV else len(GRAV))
def zi_martor(h): return h.toordinal() % 8 == dt.date(2027, 1, 4).toordinal() % 8      # din 8 in 8 zile, de la 4 ianuarie 2027, oricare ar fi vremea: reflectivitatea completa, 24 h, la Barnova si Medgidia
def versiuni(M):
    """(active, istorice, nerefacute): versiunea activa a fiecarui fisier; versiunile vechi stricate, inlocuite deja; cele stricate fara inlocuitor. Un fisier refacut are aceeasi cale, sub refacut_N/; la prognoza publicata trebuie sa aiba si acelasi SHA-256 ca originalul"""
    baza = lambda m: re.sub(r"refacut_\d+/", "", m["cale"]) + ("|" + m["sha256"] if m["url"].startswith("mg_") else ""); rau = {m["cale"] for m in M if m["fel"] == "defect"}; A = {m["cale"]: m for m in M if m["fel"] == "arhivat"}; ok = [m for k, m in A.items() if k not in rau]; are = {baza(m) for m in ok}; D = [m for k, m in A.items() if k in rau]
    return ok, [m for m in D if baza(m) in are], list({baza(m): m for m in D if baza(m) not in are}.values())
def buget_radar(t): return 15e9 if t < dt.datetime(2027, 5, 1, tzinfo=UTC) else 45e9       # 30 GB raman pentru sezonul convectiv


def clasa_orei(X):
    """X = masuratorile scanarilor: [km2 >= 10 dBZ, km2 >= 20, km2 >= 40, km2 >= 20 la 100 km de Galati, km2 >= 40 la 100 km de Galati]. Maximul fiecareia, pe toate scanarile masurate"""
    if not X: return "netriat"
    a10, a20, a40, g20, g40 = (max(x[k] for x in X) for k in range(5))
    if a40 >= 25: return "puternic"
    if a40 >= 10 or g40 >= 4: return "celula mica"
    if a20 >= 500 or g20 >= 100: return "ploaie"
    return "ecou slab" if a10 >= 500 or a20 >= 50 else "fara ecou"      # "fara ecou" nu inseamna "fara ploaie": masuratorile raman in manifest


def martor(h):
    """esantion fix, ales dupa data, niciodata dupa ecou: o ora pe zi, la un radar"""
    x = int(hashlib.sha256(h.strftime("nowcast2027 %Y%m%d").encode()).hexdigest(), 16); return PRIM[x // 24 % 2], x % 24


def hotarare(clasa, cod, h):
    """ce se pastreaza complet, dupa clasa orei sau esantionul fix. h = inceputul orei, UTC. Intoarce motivul sau None"""
    if clasa == "puternic": return clasa
    if cod in SEC: return None
    if clasa == "celula mica": return clasa
    if clasa == "ploaie" and (CALD(h) or h.hour % 3 == 0): return "ploaie, " + ("sezon cald" if CALD(h) else "o ora din trei")
    if clasa == "ecou slab" and h.hour % (3 if CALD(h) else 6) == 0: return "ecou slab, esantion"
    return "martor" if martor(h) == (cod, h.hour) else None


class Imagine(Nevalid):
    """ANM publica la 23:55, sub numele volumului, o imagine 700 x 700 la 500 m, nu volumul cu 12 elevatii (vazut in fiecare zi, la toate cele 4 radare). Volumul acela nu exista la sursa"""


def volum(b, prod, moment=None):
    """verifica un volum ODIM: marimea fizica si momentul din fisier trebuie sa fie cele din nume. Intoarce {elevatie: (valori, latimea portii in km, (lat, lon))}. Cere h5py"""
    import h5py, numpy as np
    if b[:8] != b"\x89HDF\r\n\x1a\n": raise Nevalid("nu este HDF5")
    tx = lambda v: v.decode() if isinstance(v, bytes) else str(v)
    try:
        r = {}
        with h5py.File(io.BytesIO(b), "r") as f:
            w = f["what"].attrs; t = tx(w["date"]) + tx(w["time"])[:4]
            if moment and t != moment: raise Nevalid("momentul din fisier este %s, nu %s" % (t, moment))
            if tx(w.get("object", "")) == "IMAGE": raise (Imagine if t[8:] == "2355" else Nevalid)("imagine, nu volum")
            loc = (float(f["where"].attrs["lat"]), float(f["where"].attrs["lon"])); D = [x for x in f if x.startswith("dataset")]
            if len(D) < 3: raise Nevalid("numai %d elevatii" % len(D))
            for x in D:
                a = f[x]["data1"]; v = a["data"][()]; w = a["what"].attrs if "what" in a else f[x]["what"].attrs; q = tx(w["quantity"])
                if q != MARIME[prod]: raise Nevalid("marimea din fisier este %s, nu %s" % (q, MARIME[prod]))
                y = v * float(w["gain"]) + float(w["offset"]); y = np.where((v == w["nodata"]) | (v == w["undetect"]), np.nan, y); r[float(f[x]["where"].attrs["elangle"])] = (y, float(f[x]["where"].attrs["rscale"]) / 1000, loc)
        return r
    except Nevalid: raise
    except Exception as e: raise Nevalid("h5py nu citeste volumul: %s" % str(e)[:80])


def arii(V):
    """masuratorile unei scanari (vezi clasa_orei), pe prima elevatie de cel putin 1 grad, intre 10 si 200 km de radar"""
    import numpy as np
    y, dr, (la, lo) = V[min((e for e in V if e >= 1), default=max(V))]; r = (np.arange(y.shape[1]) + .5) * dr; az = np.radians((np.arange(y.shape[0]) + .5) * 360 / y.shape[0])[:, None]; A = np.where((r >= 10) & (r <= 200), r * dr * 2 * np.pi / y.shape[0], 0)[None] * np.ones_like(az); z = np.nan_to_num(y, nan=-99.)
    G = np.hypot((la + np.cos(az) * r / 110.57 - GALATI[0]) * 110.57, (lo + np.sin(az) * r / (111.32 * np.cos(np.radians(la))) - GALATI[1]) * 111.32 * np.cos(np.radians(GALATI[0]))) <= 100
    return [round(float((A * m).sum())) for m in (z >= 10, z >= 20, z >= 40, (z >= 20) & G, (z >= 40) & G)]


def ia(R, u):
    with R.deschide(u) as r: b = r.read(); n = r.headers.get("Content-Length"); R.octeti += len(b); lm = r.headers.get("Last-Modified")
    if n and int(n) != len(b): raise ConnectionError("descarcare intrerupta")
    return b, lm


def scrie(ar, cale, b, **m):
    """fisier nou, atomic, recitit; nu rescrie niciodata alt continut"""
    f = ar.p(*cale.split("/")); h = hashlib.sha256(b).hexdigest(); os.makedirs(os.path.dirname(f), exist_ok=True)
    if os.path.exists(f):
        if hashlib.sha256(open(f, "rb").read()).hexdigest() != h: raise Oprire(2, "Fisier neasteptat, neatins: " + f)
    else:
        ar.spatiu(len(b)); os.makedirs(ar.p("temp"), exist_ok=True); t = ar.p("temp", h[:24] + ".part")
        with open(t, "wb") as g: g.write(b); g.flush(); os.fsync(g.fileno())
        os.replace(t, f)
        if hashlib.sha256(open(f, "rb").read()).hexdigest() != h: raise Oprire(2, "Discul nu pastreaza corect datele: " + f)
        ar.folosit += len(b)
    ar.noteaza(fel="arhivat", cale=cale, sha256=h, octeti=len(b), **m)


def index_mg(b): return json.loads(b.decode("utf-8").split("=", 1)[1].strip().rstrip(";"))


def intact(ar, m, tot=True):
    """tot=False: numai existenta si marimea (emiterile vechi; SHA-256 al lor se reciteste pe rand, in integritate)"""
    f = ar.p(*m["cale"].split("/")); return os.path.isfile(f) and os.path.getsize(f) == m["octeti"] and (not tot or hashlib.sha256(open(f, "rb").read()).hexdigest() == m["sha256"])


def pereche(ar, k, M=None, tot=True):
    """perechea operationala a emiterii k: ("originala" | "revizie" | None, {url: intrarea buna}). Originala: indexul si datele au amandoua SHA-256 din prima captura (o copie refacuta identic este buna). Nu se amesteca niciodata indexul unei versiuni cu datele alteia"""
    rau = {m["cale"] for m in ar.M if m["fel"] == "defect"} if M is None or not tot else set(); X = [m for m in (ar.M if M is None else M) if m["fel"] == "arhivat" and os.path.basename(m["cale"]).startswith(k + "_")]; O = {}; G = collections.defaultdict(dict)
    for m in X:
        d = os.path.basename(os.path.dirname(m["cale"]))
        if d.startswith("revizie_"): G[d][m["url"]] = m
        elif not d.startswith("refacut_"): O.setdefault(m["url"], m)
    if set(O) == set(PER):
        b = {u: next((m for m in X if m["url"] == u and m["sha256"] == O[u]["sha256"] and m["cale"] not in rau and intact(ar, m, tot)), None) for u in PER}
        if all(b.values()): return "originala", b
    for d in sorted(G, key=lambda x: int(x.split("_")[1]), reverse=True):      # aceeasi captura, dovedita de identificatorul comun, nu numai de dosar
        if set(G[d]) == set(PER) and len({m.get("pereche") for m in G[d].values()}) == 1 and all(m.get("pereche") for m in G[d].values()) and all(intact(ar, m, tot) for m in G[d].values()): return "revizie", G[d]
    return None, {}
PER = ("mg_index.js", "mg_ultima.dat")


def loc_liber(ar, dos, fel, k):
    """primul numar N pentru care dosarul fel_N nu are nimic al emiterii k, nici pe disc, nici in manifest: o scriere intrerupta nu se continua si nu se rescrie"""
    n = 1
    while any(os.path.exists(ar.p(*("%s%s_%d/%s_%s" % (dos, fel, n, k, u)).split("/"))) for u in PER) or any(m["fel"] == "arhivat" and m["cale"].startswith("%s%s_%d/%s_" % (dos, fel, n, k)) for m in ar.M): n += 1
    return n


def intrerupte(ar):
    """revizii cu un singur fisier sau cu identificatori diferiti (oprire intre cele doua scrieri): nu se folosesc si nu se sterg"""
    G = collections.defaultdict(dict)
    for m in ar.M:
        if m["fel"] == "arhivat" and "/revizie_" in m["cale"]: G[os.path.dirname(m["cale"]) + "/" + os.path.basename(m["cale"])[:12]][m["url"]] = m.get("pereche")
    return sorted(d for d, x in G.items() if set(x) != set(PER) or len(set(x.values())) != 1 or None in x.values())


def prognoza(ar, R):
    """emiterea de acum a paginii 0-8 h: mg_ultima.dat si mg_index.js (rularile si ponderile folosite). Indexul se citeste si dupa date: daca s-a schimbat intre timp, perechea nu se pastreaza.
    Emitere deja pastrata, dar stricata: se reface numai daca serverul da ACELASI continut (SHA-256 la amandoua fisierele); altfel perechea noua se pastreaza intreaga, separat, ca revizie, iar originalul ramane nerecuperabil"""
    ora = lambda: "?t=%d" % time.time(); nou = lambda: ar.noteaza(fel="emitere", cheie=k, intarziere_min=round((acum() - dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC)).total_seconds() / 60, 1), rulari=index_mg(x).get("run"))
    for _ in range(3):
        x, lm = ia(R, PORTAL + "mg_index.js" + ora()); k = index_mg(x)["key"]; are = any(m["fel"] == "emitere" and m["cheie"] == k for m in ar.M); fel, P = pereche(ar, k)
        if are and fel == "originala": return "neschimbata"
        b, lb = ia(R, PORTAL + "mg_ultima.dat" + ora()); y, _ = ia(R, PORTAL + "mg_index.js" + ora())
        if x == y and b: break
        R.somn(20)
    else: return "nestabila"
    vechi = [m for m in ar.M if m["fel"] == "arhivat" and os.path.basename(m["cale"]).startswith(k + "_")]; strain = lambda u: os.path.exists(f := ar.p(k[:6], k[6:8], "%s_%s" % (k, u))) and hashlib.sha256(open(f, "rb").read()).hexdigest() != sh[u]; Z = {"mg_index.js": (x, lm), "mg_ultima.dat": (b, lb)}; sh = {u: hashlib.sha256(z[0]).hexdigest() for u, z in Z.items()}; dos = "%s/%s/" % (k[:6], k[6:8])
    if vechi or any(strain(u) for u in PER):                 # strain: fisier scris inainte de o oprire, nenotat in manifest, cu alt continut; nu se atinge
        stiut = {m["cale"] for m in ar.M if m["fel"] == "defect"}; O = {}
        for m in vechi:
            if not re.search(r"/(refacut|revizie)_\d+/", m["cale"]): O.setdefault(m["url"], m)
            if not intact(ar, m) and m["cale"] not in stiut: ar.noteaza(fel="defect", url=m["url"], cale=m["cale"], motiv="stricat sau lipsa, gasit la emiterea curenta")
        for u in PER:                                        # prima captura, intrerupta intre cele doua scrieri: se incheie numai daca fisierul deja scris are exact octetii de acum
            if u not in O and set(O) == set(PER) - {u} and all(O[w]["sha256"] == sh[w] for w in O) and not strain(u): scrie(ar, dos + "%s_%s" % (k, u), Z[u][0], url=u, scris_pe_server=Z[u][1]); O[u] = ar.M[-1]; vechi.append(ar.M[-1]); ar.noteaza(fel="intregire", cheie=k, fisier=u, nota="captura intrerupta, incheiata cu acelasi continut")
        n = loc_liber(ar, dos, "refacut", k); ref = [u for u in PER if u in O and O[u]["sha256"] == sh[u] and not any(m["url"] == u and m["sha256"] == sh[u] and intact(ar, m) for m in vechi)]
        for u in ref: scrie(ar, "%srefacut_%d/%s_%s" % (dos, n, k, u), Z[u][0], url=u, scris_pe_server=Z[u][1])      # aceiasi octeti ca la prima captura, dovedit prin SHA-256
        if ref: ar.noteaza(fel="refacere", cheie=k, fisiere=ref)
        if set(O) == set(PER) and pereche(ar, k)[0] == "originala":
            if are: return "refacuta"
            nou(); return "noua"
        if fel == "revizie" and all(P[u]["sha256"] == sh[u] for u in PER):
            q = P[PER[0]]["pereche"]; any(m["fel"] == "revizie" and m["pereche"] == q for m in ar.M) or ar.noteaza(fel="revizie", cheie=k, pereche=q, sha_index=sh["mg_index.js"], sha_date=sh["mg_ultima.dat"], captat=None, nota="fisierele intregi, evenimentul lipsea: oprire inainte de notare")
            if are: return "neschimbata"
            nou(); return "noua"
        n = loc_liber(ar, dos, "revizie", k); id_ = "%s_r%d_%s" % (k, n, hashlib.sha256((sh["mg_index.js"] + sh["mg_ultima.dat"]).encode()).hexdigest()[:12])
        for u in PER: scrie(ar, "%srevizie_%d/%s_%s" % (dos, n, k, u), Z[u][0], url=u, scris_pe_server=Z[u][1], pereche=id_)
        ar.noteaza(fel="revizie", cheie=k, pereche=id_, sha_index=sh["mg_index.js"], sha_date=sh["mg_ultima.dat"], captat=iso(acum()), nota="aceeasi cheie, alt continut sau original de neconfirmat; originalul este nerecuperabil")
        if are: return "revizie pastrata, original nerecuperabil"
        nou(); return "noua"
    for u in PER: scrie(ar, dos + "%s_%s" % (k, u), Z[u][0], url=u, scris_pe_server=Z[u][1])
    nou(); return "noua"


def integritate(ar, mb=300, t=None, cheie="url"):
    """manifestul nu dovedeste ca fisierul mai este pe disc. La fiecare pornire: existenta si marimea tuturor; SHA-256, pe rand, pentru cel mult mb megaocteti necontrolati de 7 zile.
    Intoarce {url: intrarea buna}; un fisier disparut sau stricat este notat "defect", nu se atinge si se cere din nou, cat timp mai este pe server"""
    t = t or acum(); f = ar.p("verificare.json"); ult = {m[cheie]: m for m in ar.M if m["fel"] == "arhivat"}; stiut = {m["cale"] for m in ar.M if m["fel"] == "defect"}
    try: V = json.load(open(f))
    except (OSError, ValueError): V = {}
    bune, n = {}, 0
    for u, m in sorted(ult.items(), key=lambda x: V.get(x[1]["cale"], "")):
        p = ar.p(*m["cale"].split("/")); er = None
        if m["cale"] in stiut: continue
        if not os.path.isfile(p): er = "lipseste de pe disc"
        elif os.path.getsize(p) != m["octeti"]: er = "alta marime pe disc"
        elif n < mb * 1e6 and V.get(m["cale"], "") < (t - dt.timedelta(days=7)).isoformat():
            n += m["octeti"]
            if hashlib.sha256(open(p, "rb").read()).hexdigest() != m["sha256"]: er = "alt continut pe disc"
            else: V[m["cale"]] = t.isoformat()
        if er: ar.noteaza(fel="defect", url=m["url"], cale=m["cale"], motiv=er)
        else: bune[u] = m
    if n: g = f + ".tmp"; json.dump(V, open(g, "w")); os.replace(g, f)
    return bune


def ore_radar(ar, R, P=print, minute=20, ceas=time.monotonic, t=None):
    """(1) masoara fiecare scanare, o singura data; (2) hotaraste ce fisiere se asteapta din fiecare ora; (3) aduce numai ce lipseste. Starea se reface din manifest si din lista serverului, la fiecare pornire"""
    try: import h5py, numpy  # noqa: F401
    except Exception: P("RADAR OPRIT: lipseste h5py, deci volumele nu se pot verifica. Sterge dosarul mediu din dosarul programului si porneste din nou PORNESTE_RADAR.cmd."); return collections.Counter({"oprit, lipseste h5py": 1}), False
    T0 = ceas(); T = T0 + 60 * minute; t = t or acum(); st = collections.Counter(); gata = True; are = set(integritate(ar)); defecte = {m["url"] for m in ar.M if m["fel"] == "defect"}; rau = collections.Counter(m["url"] for m in ar.M if m["fel"] == "nevalid"); tri = collections.defaultdict(dict); ult = {}; tampon = {}; img = set()
    for m in ar.M:
        if m["fel"] == "triaj": tri[m["radar"], m["ora"]].update(m["scanari"])
        elif m["fel"] == "stare": ult[m["radar"], m["ora"]] = m
        elif m["fel"] == "imagine": img.add(m["url"])
    F = {}; capat = {}; ora = lambda h: dt.datetime.strptime(h, "%Y%m%d%H").replace(tzinfo=UTC); plus = lambda h, k: (ora(h) + k * H1).strftime("%Y%m%d%H")
    for cod in PRIM + SEC:
        N = {}
        for n, _ in R.lista(RADAR + cod + "/"):
            q = re.fullmatch(cod + r"_(\d{16})(\w+)\.hdf", n)
            if q and q[2] in PROD: N.setdefault((q[1][:12], q[2]), n)
        F[cod] = N; capat[cod] = min((k for k, _ in N), default=None)
    def adu(cod, k, p):
        n = F[cod][k, p]
        if n in tampon: return tampon.pop(n)
        x = ia(R, RADAR + cod + "/" + n)
        try: V = volum(x[0], p, k)
        except Imagine as e: img.add(n); ar.noteaza(fel="imagine", url=n, motiv=str(e)); return x, None
        except Nevalid as e: rau[n] += 1; ar.noteaza(fel="nevalid", url=n, motiv=str(e), incercari=rau[n]); st["fisiere nevalide"] += 1; return None
        return x, V
    # 1. triajul: toate scanarile orelor incheiate, de la cea mai veche; cel mult 60 % din timp, ca sa ramana si pentru fisiere
    ore = []                                                 # toate orele dintre capatul listei si acum, si cele fara niciun fisier pe server
    for i, cod in enumerate(PRIM + SEC):
        h = capat[cod] and capat[cod][:10]
        if not h: st["radare fara fisiere pe server"] += 1; gata = False
        while h and t >= ora(h) + H1 + dt.timedelta(minutes=10): ore.append((h, i, cod)); h = plus(h, 1)
    ore.sort()
    for h, _, cod in ore:
        X = {}
        try:
            for m in SCANARI:
                n = F[cod].get((h + m, "dBZ"))
                if n is None or m in tri[cod, h] or n in img or rau[n] >= INCERCARI: continue
                if ceas() > T0 + 36 * minute: st["scanari de masurat data viitoare"] += 1; gata = False; continue
                y = adu(cod, h + m, "dBZ")
                if y and y[1]:
                    X[m] = arii(y[1])
                    if sum(len(b[0][0]) for b in tampon.values()) < 150e6: tampon[n] = (y[0], None)
        except (ConnectionError, urllib.error.URLError) as e: st["scanari neaduse"] += 1; gata = False; P("  ", cod, h, "triaj:", str(e)[:100])
        if X: tri[cod, h].update(X); ar.noteaza(fel="triaj", radar=cod, ora=h, scanari=X); st["scanari masurate"] += len(X)
    # 2. ce se asteapta din fiecare ora: tot (5 marimi), numai reflectivitatea (contextul episoadelor) sau nimic
    cl = {k: clasa_orei(list(v.values())) for k, v in tri.items()}; mot = {k: hotarare(cl[k], k[0], ora(k[1])) for k in cl}; tot = {k: m for k, m in mot.items() if m}; ctx = {}
    for cod, h in [k for k in cl if cl[k] in ("puternic", "celula mica") and (k[0] in PRIM or cl[k] == "puternic")]:
        for c2 in {cod, *PRIM}:
            for q in (-2, -1): c2 == cod and tot.setdefault((c2, plus(h, q)), "istoricul episodului")      # intrarile de dinainte
            for q in range(-3, 9): ctx.setdefault((c2, plus(h, q)), "contextul episodului, -3 ... +8 h")    # adevarul radar pana la +8 h
    for cod, h in cl:
        if cod in PRIM and zi_martor(ora(h)): ctx.setdefault((cod, h), "zi martor, oricare ar fi vremea")
    # 3. fisierele
    lucru = {(h, i, cod) for h, i, cod in ore} | {(h, (PRIM + SEC).index(cod), cod) for (cod, h), m in ult.items() if m["stare"] == "incomplet"} | {(u[4:14], (PRIM + SEC).index(u[:3]), u[:3]) for u in defecte - are}
    for h, _, cod in sorted(lucru):
        k = cod, h; X = tri.get(k, {}); mod = "tot" if k in tot else "reflectivitate" if k in ctx else "nimic"; cer = [(m, p) for m in SCANARI for p in (PROD if mod == "tot" else PROD[:1] if mod != "nimic" else ())]; lip = []; nou = 0
        for m, p in cer:
            n = F[cod].get((h + m, p)); url = n or next((u for u in are if u.startswith("%s_%s%s" % (cod, h, m)) and u.endswith(p + ".hdf") and u[len(cod) + 17:-4] == p), None)
            if url in are: continue
            if n is None: lip.append(m + p); continue
            if rau[n] >= INCERCARI: lip.append(m + p + "!"); continue
            if ceas() > T: lip.append(m + p); gata = False; st["fisiere ramase pentru data viitoare"] += 1; continue
            try: y = adu(cod, h + m, p)
            except (ConnectionError, urllib.error.URLError) as e: lip.append(m + p); st["fisiere neaduse"] += 1; gata = False; P("  ", n, str(e)[:100]); continue
            if y is None: lip.append(m + p); continue
            scrie(ar, "%s/%s/%s/%s%s" % (h[:6], h[6:8], cod, "refacut_%d/" % sum(x["fel"] == "defect" and x["url"] == n for x in ar.M) if n in defecte else "", n), y[0][0], url=n, scris_pe_server=y[0][1], **({"imagine": True} if n in img else {})); are.add(n); nou += 1
        im = [m for m in SCANARI if F[cod].get((h + m, "dBZ")) in img or m not in X and any(u.startswith("%s_%s%s" % (cod, h, m)) for u in img)]; nem = [m for m in SCANARI if m not in X and m not in im]; expirat = capat[cod] is not None and h < capat[cod][:10]; intreg = not lip and not nem
        s = {"clasa": cl.get(k, "netriat"), "mod": mod, "motiv": tot.get(k) or ctx.get(k), "stare": "complet" if intreg else "incomplet definitiv" if expirat else "incomplet", "asteptate": len(cer), "lipsa": lip, "scanari_nemasurate": nem, "fara_volum_la_sursa": im, "maxime": [max(x[i] for x in X.values()) for i in range(5)] if X else None}
        st["fisiere noi"] += nou; v = ult.get(k)
        if v is None or any(v.get(a) != s[a] for a in s): ult[k] = ar.noteaza(fel="stare", radar=cod, ora=h, **s); st["ore " + s["stare"]] += 1
    d = defecte - are
    if d: st["fisiere defecte pe disc, inca nerefacute"] = len(d)
    if any(m["stare"] == "incomplet" for m in ult.values()): gata = False      # cod 1 cat timp mai este ceva de recuperat
    return st, gata


def emiteri_pierdute(P_, t=None):
    """emiterile :00 si :30 din ultimele 24 de ore, de la prima pastrata incoace, care nu sunt pe disc"""
    t = t or acum(); A = {m["cheie"] for m in P_.M if m["fel"] == "emitere"}; x = t.replace(minute=t.minute // 30 * 30, second=0, microsecond=0); K = [(x - k * dt.timedelta(minutes=30)) for k in range(49)]
    return sorted(k.strftime("%Y%m%d%H%M") for k in K if dt.timedelta(minutes=45) < t - k <= dt.timedelta(hours=24) and A and min(A) <= k.strftime("%Y%m%d%H%M") not in A)


def dovezi(P_, RA):
    """ce se poate citi acum de pe disc: ({emitere: "originala" | "revizie" | None}, ultima captura a prognozei, (ultimul volum radar, eroarea la recitire sau None) sau None, orele triate fara fisier de pastrat). O ora triata nu este dovada ca arhivarea volumelor merge"""
    E = {m["cheie"]: None for m in P_.M if m["fel"] == "emitere"}; G = collections.defaultdict(list); [G[os.path.basename(m["cale"])[:12]].append(m) for m in P_.M if m["fel"] == "arhivat"]
    ult = set(sorted(E)[-48:]); [E.__setitem__(k, pereche(P_, k, G[k], k in ult)[0]) for k in E]      # SHA-256 la ultimele 48 de emiteri
    F = [m for m in P_.M if m["fel"] == "arhivat"]; A = [m for m in RA.M if m["fel"] == "arhivat" and not m.get("imagine")]; V = None
    if A:
        m = A[-1]; q = re.fullmatch(r"[A-Z]{3}_(\d{12})\d{4}(\w+)\.hdf", m["url"])
        try: b = open(RA.p(*m["cale"].split("/")), "rb").read(); er = None if hashlib.sha256(b).hexdigest() == m["sha256"] else "alt SHA-256"; er or volum(b, q[2], q[1])
        except (Nevalid, OSError, ImportError) as e: er = str(e)[:80] or type(e).__name__
        V = m, er
    return E, F[-1] if F else None, V, sum(m["fel"] == "stare" and m["mod"] == "nimic" for m in RA.M)


def stare(P_, RA, t=None):
    """[(cod, text)] din ce este acum in manifest si pe disc, fara retea; lista goala = nimic de semnalat"""
    L = []; O = {(m["radar"], m["ora"]): m for m in RA.M if m["fel"] == "stare"}.values()
    for nume, ar in (("prognoze", P_), ("radar", RA)):
        A, _, N = versiuni(ar.M); N = [m["cale"] for m in N]; lip = [m["cale"] for m in A if not os.path.isfile(ar.p(*m["cale"].split("/"))) or os.path.getsize(ar.p(*m["cale"].split("/"))) != m["octeti"]]
        if N or lip: L.append((5, "%s: %d fisiere disparute sau stricate, nerefacute%s: %s" % (nume, len(N) + len(lip), " (nerecuperabile daca emiterea nu mai este cea publicata)" if ar is P_ else "", ", ".join((N + lip)[:4]))))
    E, F, V, _ = dovezi(P_, RA)
    if not any(E.values()): L.append((8, "prognoza: nicio pereche intreaga pe disc; arhivarea nu este probata"))
    if rau := sorted(k for k, f in E.items() if f != "originala"): L.append((5, "prognoza: %d emiteri fara perechea originala intreaga (%d au numai o revizie, separata): %s" % (len(rau), sum(E[k] == "revizie" for k in rau), ", ".join(rau[-6:]))))
    if V is None: L.append((8, "radar: niciun volum pe disc; arhivarea nu este probata%s" % (" (%d ore triate, fara fisier de pastrat: triajul merge)" % sum(m["mod"] == "nimic" for m in O) if O else "")))
    elif V[1]: L.append((5, "radar: ultimul volum nu se citeste: %s, %s" % (V[0]["cale"], V[1])))
    d = [m for m in O if m["stare"] == "incomplet definitiv"]; i = [m for m in O if m["stare"] == "incomplet"]
    if d: L.append((5, "radar: %d ore incomplete definitiv (fisierele nu mai sunt pe server): %s" % (len(d), ", ".join("%s %s" % (m["radar"], m["ora"]) for m in sorted(d, key=lambda m: m["ora"])[-6:]))))
    if i: L.append((1, "radar: %d ore inca incomplete, se reiau" % len(i)))
    e = emiteri_pierdute(P_, t)
    if e: L.append((6, "prognoza: %d emiteri pierdute in ultimele 24 de ore: %s" % (len(e), ", ".join(k[6:8] + " " + k[8:] for k in e[-12:]))))
    return L


def raport(P_, RA, zi=None):
    zi = zi or acum().strftime("%Y-%m-%d"); z = zi.replace("-", ""); L = ["RAPORT PROGNOZE SI RADAR, %s (UTC), scris la %s" % (zi, iso(acum())), ""]; bun = True
    E = [m for m in P_.M if m["fel"] == "emitere"]; A = sorted(m["cheie"] for m in E if m["cheie"][:8] == z); cer = [z + "%02d%02d" % (h, k) for h in range(24) for k in (0, 30)]; cer = [k for k in cer if dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC) < acum() - dt.timedelta(minutes=45) and E and k >= min(m["cheie"] for m in E)]
    L += ["Prognoza operationala 0-8 h: %d emiteri pastrate azi; pierdute de la prima pornire: %s" % (len(A), ", ".join(k[8:] for k in cer if k not in A) or "niciuna"), "  total %d emiteri, %.2f GB din %.0f GB" % (len(E), P_.folosit / 1e9, P_.buget / 1e9), ""]
    I = sorted(m["intarziere_min"] for m in E if m["cheie"][:8] == z)
    if E: L.insert(-1, "  ultima emitere pastrata: %s UTC, veche de %.0f minute; intarzierea aducerii azi, percentila 95: %s minute" % (max(m["cheie"] for m in E), (acum() - dt.datetime.strptime(max(m["cheie"] for m in E), "%Y%m%d%H%M").replace(tzinfo=UTC)).total_seconds() / 60, "%.0f" % I[int(.95 * (len(I) - 1) + .5)] if I else "-"))
    L.insert(-1, "  liber pe disc: %.1f GB; rezerva %.0f GB" % (shutil.disk_usage(P_.parinte()).free / 1e9, P_.liber / 1e9))
    O = list({(m["radar"], m["ora"]): m for m in RA.M if m["fel"] == "stare"}.values()); L.append("Radar nativ cu dubla polarizare: %.2f GB din %.0f GB (limita de acum; 45 GB de la 1 mai)" % (RA.folosit / 1e9, RA.buget / 1e9))
    for d in sorted({m["ora"][:8] for m in O})[-5:]:
        for cod in PRIM + SEC:
            x = [m for m in O if m["ora"][:8] == d and m["radar"] == cod]; n_ = collections.Counter(m["stare"] for m in x)
            if x: L.append("  %s %s: ore %d (complete %d, incomplete %d, incomplete definitiv %d); pastrate tot %d, numai reflectivitatea %d; %s; fisiere lipsa %d, scanari nemasurate %d" % (d, cod, len(x), n_["complet"], n_["incomplet"], n_["incomplet definitiv"], sum(m["mod"] == "tot" for m in x), sum(m["mod"] == "reflectivitate" for m in x), ", ".join("%s %d" % y for y in sorted(collections.Counter(m["clasa"] for m in x).items())), sum(len(m["lipsa"]) for m in x), sum(len(m["scanari_nemasurate"]) for m in x)))
    q = [m for m in O if m["lipsa"] or m["scanari_nemasurate"]]; q and L.append("  ore cu lipsuri: " + "; ".join("%s %s %s" % (m["radar"], m["ora"], ",".join(m["lipsa"][:4] + ["masurare " + y for y in m["scanari_nemasurate"][:3]])) for m in sorted(q, key=lambda m: m["ora"])[-12:]))
    for nume, ar in (("prognoze", P_), ("radar", RA)):
        A_, V_, N_ = versiuni(ar.M); mo = {m["cale"]: m["motiv"] for m in ar.M if m["fel"] == "defect"}
        try: W = json.load(open(ar.p("verificare.json")))
        except (OSError, ValueError): W = {}
        w = sorted(W[m["cale"]] for m in A_ if m["cale"] in W)
        L.append("  integritate, %s: %d fisiere active, defecte nerefacute %d%s; defecte istorice, deja refacute %d; SHA-256 recitit la %d, cel mai vechi %s, ultimul %s" % (nume, len(A_), len(N_), " (" + "; ".join("%s: %s" % (m["cale"], mo[m["cale"]]) for m in N_[:5]) + ")" if N_ else "", len(V_), len(w), w[0][:16] if w else "-", w[-1][:16] if w else "-"))
    q = sum(len(m.get("fara_volum_la_sursa", [])) for m in O); q and L.append("  scanari fara volum la sursa (ANM pune o imagine, la 23:55): %d; orele lor sunt complete in rest" % q)
    n = {m["ora"][:8] for m in O}; r = sum(m["octeti"] for m in RA.M if m["fel"] == "arhivat") / max(len(n), 1); L.append("  medie %.2f GB pe zi de date; la acest ritm limita ajunge inca circa %.0f zile" % (r / 1e9, max(RA.buget - RA.folosit, 0) / r if r else 0)); v = sum(m["fel"] == "ora" for m in RA.M); v and L.append("  fise din varianta veche, reexaminate cat timp volumele sunt pe server: %d" % v)
    for nume, ar in (("prognoze", P_), ("radar", RA)):
        F = versiuni(ar.M)[0]; T = random.Random(zi).sample(F, min(20, len(F))); b = [m["cale"] for m in T if not os.path.isfile(ar.p(m["cale"])) or hashlib.sha256(open(ar.p(m["cale"]), "rb").read()).hexdigest() != m["sha256"]]; bun &= not b; L.append("Proba de citire, %s: %d fisiere, %d bune%s" % (nume, len(T), len(T) - len(b), "; STRICATE: " + ", ".join(b) if b else ""))
    W = intrerupte(P_); W and L.append("Revizii intrerupte de o oprire, nefolosite si nesterse: %d (%s)" % (len(W), ", ".join(W[-4:])))
    for nume, ar in (("prognoze", P_), ("radar", RA)): L += temporare(ar, nume)
    X = stare(P_, RA) + ([] if bun else [(5, "proba de citire a gasit fisiere stricate")]); k = grav(0, *(c_ for c_, _ in X)); L += ["", "STARE: cod %d%s" % (k, "" if X else ", nimic de semnalat")] + ["  [%d] %s" % x for x in sorted(X, key=lambda x: -GRAV.index(x[0]))]
    return "\n".join(L) + "\n", k


def sarcini():
    """starea celor doua sarcini Windows, numai citita"""
    if os.name != "nt": return ["sarcini programate: numai pe Windows"]
    import subprocess; L = []
    for n in ("Colector ANM Open Data", "Colector radar si prognoze"):
        try: x = subprocess.run(["powershell", "-NoProfile", "-Command", "$t=Get-ScheduledTask -TaskName '%s' -ErrorAction Stop; $i=$t|Get-ScheduledTaskInfo; '{0}; ultima pornire {1:yyyy-MM-dd HH:mm}, rezultat {2}; urmatoarea {3:yyyy-MM-dd HH:mm}' -f $t.State,$i.LastRunTime,$i.LastTaskResult,$i.NextRunTime" % n], capture_output=True, text=True, timeout=60); L.append("%s: %s" % (n, x.stdout.strip() if x.returncode == 0 and x.stdout.strip() else "NU ESTE PROGRAMATA"))
        except Exception as e: L.append("%s: necitita (%s)" % (n, type(e).__name__))
    return L


def rezumat(rad, P_, RA, cod):
    """cele cateva randuri pentru poza. Manifestul ANM se citeste direct, fara lacat si fara nicio scriere"""
    E = sorted(m["cheie"] for m in P_.M if m["fel"] == "emitere"); O = {(m["radar"], m["ora"]): m for m in RA.M if m["fel"] == "stare"}.values(); C = sorted(m["ora"] for m in O if m["stare"] == "complet"); n = collections.Counter(m["stare"] for m in O); ani = []; f = os.path.join(rad, "ANM_OpenData_2027", "manifest.jsonl")
    if os.path.isfile(f):
        for x in open(f, "rb"):
            try: m = json.loads(x)
            except ValueError: continue
            if m.get("fel") == "arhivat": ani.append(m)
    v = lambda k: "%s-%s-%s %s:%s UTC" % (k[:4], k[4:6], k[6:8], k[8:10], k[10:12] or "00"); sh = lambda p: hashlib.sha256(open(os.path.join(c.AICI, p), "rb").read().replace(b"\r\n", b"\n")).hexdigest()[:8]; pierdute = len(emiteri_pierdute(P_))
    L = ["", "=============== REZUMAT PENTRU POZA ===============", "versiunea: %s; amprente %s %s" % (VERSIUNE, sh("colector_radar.py"), sh("colector_anm.py")), "scris la: %s; dosar %s" % (iso(acum()), rad), "liber pe disc: %.1f GB; rezerva %.0f GB" % (shutil.disk_usage(P_.parinte()).free / 1e9, P_.liber / 1e9)] + sarcini()
    L.append("prognoza 0-8 h: %s; pierdute in 24 h: %d" % ("%d emiteri, prima %s, ultima %s" % (len(E), v(E[0]), v(E[-1])) if E else "NIMIC PASTRAT", pierdute)); L.append("radar: %s; complete %d, incomplete %d, definitiv incomplete %d; %.2f GB" % ("ultima ora completa " + v(C[-1]) if C else "NICIO ORA COMPLETA", n["complet"], n["incomplet"], n["incomplet definitiv"], RA.folosit / 1e9))
    E_, F_, V_, _ = dovezi(P_, RA); ve = lambda m: "%s, acum %.1f h, SHA %s" % (m["la"], (acum() - dt.datetime.fromisoformat(m["la"].replace("Z", "+00:00"))).total_seconds() / 3600, m["sha256"][:12])
    L.append("perechi index + date citite acum: %d originale intregi, %d numai revizie, %d fara; ultima captura %s" % (sum(f == "originala" for f in E_.values()), sum(f == "revizie" for f in E_.values()), sum(f is None for f in E_.values()), ve(F_) if F_ else "-")); L.append("volume radar: %s; ore triate fara fisier de pastrat %d" % ("%d pastrate; ultimul %s, %s, recitire %s" % (sum(m["fel"] == "arhivat" for m in RA.M), V_[0]["url"], ve(V_[0]), V_[1] or "buna") if V_ else "NICIUNUL PASTRAT, arhivarea neprobata", sum(m["mod"] == "nimic" for m in O)))
    L.append("prognoze ANM: %s" % ("%d fisiere, %.2f GB, ultimul la %s" % (len(ani), sum(m["octeti"] for m in ani) / 1e9, ani[-1]["la"]) if ani else "NIMIC PASTRAT: porneste PORNESTE_COLECTOR.cmd")); L.append("fisiere stricate sau disparute, nerefacute: prognoze %d, radar %d" % tuple(len(versiuni(x.M)[2]) for x in (P_, RA))); L.append("STAREA FINALA: cod %d" % cod); return "\n".join(L + ["===================================================", ""])


def main(a=None):
    q = argparse.ArgumentParser(); q.add_argument("--radacina", default=r"D:\Meteo_Arhiva"); q.add_argument("--liber-gb", type=float, default=50); q.add_argument("--minute", type=float, default=20); q.add_argument("--raport", action="store_true"); q.add_argument("--verifica", action="store_true"); q.add_argument("--jurnal", action="store_true"); a = q.parse_args(a)
    try:
        if a.liber_gb < 50 and not os.environ.get("COLECTOR_PROBA"): raise Oprire(2, "Rezerva minima este 50 GB. Se poate numai mari.")
        dp, dr = os.path.join(a.radacina, "Prognoze_Operationale_2027"), os.path.join(a.radacina, "Radar_Polarimetric_2027"); fa = lambda: (c.Arhiva(dp, 25e9, a.liber_gb * 1e9), c.Arhiva(dr, buget_radar(acum()), a.liber_gb * 1e9)); PR, RA = fa()
        with c.Lacat(PR.p("colector.lacat")):
            PR, RA = fa(); os.makedirs(PR.p("rapoarte"), exist_ok=True)
            if a.jurnal: sys.stdout = sys.stderr = open(PR.p("rapoarte", "jurnal_%s.txt" % acum().strftime("%Y%m")), "a", encoding="utf-8", buffering=1)
            print("---", iso(acum()), a.radacina, flush=True); cod = 0
            if a.verifica:
                for ar in (PR, RA): n, b, s = c.verifica(ar); print("%s: %d fisiere, %d bune, %d stricate sau lipsa, %d straine" % (ar.d, n, n - len(b), len(b), len(s))); cod = grav(cod, 5 if b else 0)
                n = b = 0
                for m in versiuni(RA.M)[0]:
                    if not m.get("imagine"):
                        n += 1; q = re.fullmatch(r"[A-Z]{3}_(\d{12})\d{4}(\w+)\.hdf", m["url"])
                        try: volum(open(RA.p(m["cale"]), "rb").read(), q[2], q[1])
                        except (Nevalid, OSError) as e: b += 1; print("  NEVALID:", m["cale"], e)
                print("Radar, marimea si momentul din fisier: %d citite, %d nepotrivite" % (n, b)); cod = grav(cod, 5 if b else 0, *(k for k, _ in stare(PR, RA)))
                print("Cod:", cod); return cod
            if not a.raport:
                rez = {}; inc = []; masuri.inceput(PR, "radar"); integritate(PR, cheie="cale")
                def radar():
                    try: st, gata = ore_radar(RA, c.Retea(pauza=.05), minute=a.minute); rez.update(text="Ore de radar: " + (", ".join("%s %d" % x for x in sorted(st.items())) or "nimic nou"), cod=int(not gata))
                    except (ConnectionError, urllib.error.URLError) as e: rez.update(text="Radar: serverul ANM nu raspunde (%s)" % str(e)[:100], cod=3)
                    except Oprire as e: RA.noteaza(fel="oprire", cod=e.cod, motiv=str(e)); rez.update(text=str(e), cod=e.cod)
                    except Exception as e: rez.update(text="Radar: eroare neprevazuta %r" % e, cod=1)
                f = threading.Thread(target=radar, daemon=True); f.start(); s0 = None; lim = time.monotonic() + 60 * a.minute + 900
                while True:                                  # prognoza se cauta la 5 minute, oricat ar dura radarul
                    try: s = prognoza(PR, c.Retea()); cod = int(s == "nestabila")
                    except (ConnectionError, urllib.error.URLError, ValueError, KeyError) as e: s = "necitita acum (%s)" % str(e)[:100]; cod = 3
                    except Oprire as e: PR.noteaza(fel="oprire", cod=e.cod, motiv=str(e)); s = str(e); cod = e.cod
                    if cod and (not inc or inc[-1][1:] != [cod, s]): inc.append([iso(acum()), cod, s])
                    if s != s0: print("Prognoza operationala:", s, flush=True); s0 = s
                    f.join(300)
                    if not f.is_alive() or time.monotonic() > lim: break
                print(rez.get("text", "Radar: nu a terminat la timp; reia la pornirea urmatoare")); cod = grav(cod, rez.get("cod", 1), *(k for _, k, _ in inc if k in (2, 4)));
                if inc: PR.noteaza(fel="incidente", lista=inc[-20:]); print("INCIDENTE in aceasta pornire, chiar daca au trecut: " + "; ".join("%s cod %d %s" % tuple(x) for x in inc[-6:]))
                RA = c.Arhiva(dr, buget_radar(acum()), a.liber_gb * 1e9)
            t, bun = raport(PR, RA); f = PR.p("rapoarte", "RAPORT_RADAR_%s.txt" % acum().strftime("%Y%m%d")); open(f, "w", encoding="utf-8").write(t); a.raport and print(t + rezumat(a.radacina, PR, RA, bun)); cod = grav(cod, bun); print("Raport:", f, "| Cod:", cod); N = [] if a.raport else masuri.praguri(PR, "Prognoza publicata") + masuri.praguri(RA, "Volumele radar"); a.raport or masuri.sfarsit(PR, "radar", cod)
        masuri.anunta(PR, N); return cod
    except Oprire as e: print(e); return e.cod


if __name__ == "__main__": sys.exit(main())
