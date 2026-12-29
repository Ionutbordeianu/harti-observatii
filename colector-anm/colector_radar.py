"""Arhiva prospectiva pe D:, pentru NOWCAST PRO 2027: (1) prognoza operationala reala 0-8 h, exact cum a fost publicata; (2) volumele radar ANM native cu dubla polarizare.
   python colector_radar.py [--radacina D:\\Meteo_Arhiva] [--raport] [--verifica] [--jurnal]
ANM tine volumele circa 3 zile, deci orele pierdute cu laptopul oprit se recupereaza in acest timp. Prognoza se rescrie la 30 de minute: emiterile pierdute NU se mai pot recupera.
Tot setul (7 radare) are circa 5,8 GB pe zi; de aceea fiecare ora de radar este intai triata. Hotararea si masuratorile raman in manifest, deci o ora nepastrata nu inseamna "fara ploaie".
Coduri: 0 bine; 1 a ramas ceva; 2 dosar sau parametri; 3 serverul nu raspunde; 4 spatiu sau buget; 7 alta pornire in curs."""
import argparse, collections, datetime as dt, hashlib, io, json, os, random, re, sys, time, urllib.error
import colector_anm as c
from colector_anm import UTC, Nevalid, Oprire, acum, iso
H1 = dt.timedelta(hours=1); RADAR = os.environ.get("COLECTOR_RADAR", "https://opendata.meteoromania.ro/radar/"); PORTAL = os.environ.get("COLECTOR_PORTAL", "https://ionutbordeianu.github.io/harti-observatii/radar/")
PROD = ("dBZ", "ZDR", "KDP", "RhoHV", "V"); PRIM = ("BAR", "MED"); SEC = ("BUC", "BOB")      # Barnova si Medgidia acopera Galatiul; Bucuresti si Bobohalma, restul cercului de 400 km dinspre tara
PLOAIE_KM2, PUTERNIC_KM2 = 500., 25.                         # aria cu >= 20 dBZ, respectiv >= 40 dBZ, la 1-2 grade, intre 10 si 200 km
CALD = lambda t: 4 <= t.month <= 9
def buget_radar(t): return 15e9 if t < dt.datetime(2027, 5, 1, tzinfo=UTC) else 45e9       # 30 GB raman pentru sezonul convectiv


def hotarare(clasa, cod, h):
    """ce se pastreaza. h = inceputul orei, UTC"""
    if clasa == "puternic": return True
    if cod in SEC: return False
    if clasa in ("ploaie", "netriat"): return CALD(h) or h.hour % 3 == 0      # iarna, o ora din trei
    return h.hour == 12                                    # uscat: o ora pe zi, ca sa existe si cazuri uscate


def volum(b, prod):
    """verifica un volum ODIM; intoarce {elevatie: (valori, latimea portii in km)} cand h5py exista, altfel None"""
    if b[:8] != b"\x89HDF\r\n\x1a\n": raise Nevalid("nu este HDF5")
    try: import h5py, numpy as np
    except Exception: return None
    try:
        r = {}
        with h5py.File(io.BytesIO(b), "r") as f:
            D = [x for x in f if x.startswith("dataset")]
            if len(D) < 3: raise Nevalid("numai %d elevatii" % len(D))
            for x in D:
                a = f[x]["data1"]; v = a["data"][()]; w = a["what"].attrs if "what" in a else f[x]["what"].attrs; y = v * float(w["gain"]) + float(w["offset"]); y = np.where((v == w["nodata"]) | (v == w["undetect"]), np.nan, y); r[float(f[x]["where"].attrs["elangle"])] = (y, float(f[x]["where"].attrs["rscale"]) / 1000)
        return r
    except Nevalid: raise
    except Exception as e: raise Nevalid("h5py nu citeste volumul: %s" % str(e)[:80])


def arii(V):
    """(km2 cu >= 20 dBZ, km2 cu >= 40 dBZ) pe prima elevatie de cel putin 1 grad"""
    import numpy as np
    y, dr = V[min((e for e in V if e >= 1), default=max(V))]; r = (np.arange(y.shape[1]) + .5) * dr; A = np.where((r >= 10) & (r <= 200), r * dr * 2 * np.pi / y.shape[0], 0)[None]; z = np.nan_to_num(y, nan=-99.); return float((A * (z >= 20)).sum()), float((A * (z >= 40)).sum())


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


def prognoza(ar, R):
    """emiterea de acum a paginii 0-8 h: mg_ultima.dat si mg_index.js (rularile si ponderile folosite). Indexul se citeste si dupa date: daca s-a schimbat intre timp, perechea nu se pastreaza"""
    ora = lambda: "?t=%d" % time.time()
    for _ in range(3):
        x, lm = ia(R, PORTAL + "mg_index.js" + ora()); k = index_mg(x)["key"]
        if any(m["fel"] == "emitere" and m["cheie"] == k for m in ar.M): return "neschimbata"
        b, lb = ia(R, PORTAL + "mg_ultima.dat" + ora()); y, _ = ia(R, PORTAL + "mg_index.js" + ora())
        if x == y and b: break
        R.somn(20)
    else: return "nestabila"
    d = "%s/%s/%s_" % (k[:6], k[6:8], k); em = dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC); scrie(ar, d + "mg_index.js", x, url="mg_index.js", scris_pe_server=lm); scrie(ar, d + "mg_ultima.dat", b, url="mg_ultima.dat", scris_pe_server=lb); ar.noteaza(fel="emitere", cheie=k, intarziere_min=round((acum() - em).total_seconds() / 60, 1), rulari=index_mg(x).get("run")); return "noua"


def ore_radar(ar, R, P=print, minute=20, ceas=time.monotonic, t=None):
    T = ceas() + 60 * minute; t = t or acum(); st = collections.Counter(); hot = {(m["radar"], m["ora"]) for m in ar.M if m["fel"] == "ora"}; lucru = []; gata = True
    for cod in PRIM + SEC:
        F = collections.defaultdict(dict)
        for n, _ in R.lista(RADAR + cod + "/"):
            q = re.fullmatch(cod + r"_(\d{16})(\w+)\.hdf", n)
            if q and q[2] in PROD: F[q[1][:12]].setdefault(q[2], n)
        for h in sorted({k[:10] for k in F}):
            h0 = dt.datetime.strptime(h, "%Y%m%d%H").replace(tzinfo=UTC); M = {k: F[k] for k in sorted(F) if k[:10] == h}
            if t < h0 + H1 + dt.timedelta(minutes=20) or (cod, h) in hot: continue
            if h == min(k[:10] for k in F) and len(M) < 12: continue       # ora de la capatul listei, deja stearsa in parte
            lucru.append((h, (PRIM + SEC).index(cod), cod, h0, M))
    for h, _, cod, h0, M in sorted(lucru, key=lambda x: x[:3]):
        if ceas() > T: st["ramase pentru data viitoare"] += 1; gata = False; continue
        try:
            X = {}; a20 = a40 = None; S = [k for k in (h + "00", h + "30") if "dBZ" in M.get(k, {})] or [k for k in M if "dBZ" in M[k]][:1]
            for k in S:
                n = M[k]["dBZ"]; X[n] = ia(R, RADAR + cod + "/" + n); V = volum(X[n][0], "dBZ")
                if V: q = arii(V); a20, a40 = max(a20 or 0, q[0]), max(a40 or 0, q[1])
            cls = "netriat" if a20 is None else "puternic" if a40 >= PUTERNIC_KM2 else "ploaie" if a20 >= PLOAIE_KM2 else "uscat"; da = hotarare(cls, cod, h0); nf = lip = 0
            if da:
                for k in sorted(M):
                    for p in PROD:
                        n = M[k].get(p)
                        if n is None: lip += 1; continue
                        b, lm = X.get(n) or ia(R, RADAR + cod + "/" + n)
                        try: volum(b, p)
                        except Nevalid as e: lip += 1; ar.noteaza(fel="nevalid", url=n, motiv=str(e), incercari=1); continue
                        scrie(ar, "%s/%s/%s/%s" % (h[:6], h[6:8], cod, n), b, url=n, scris_pe_server=lm); nf += 1
            ar.noteaza(fel="ora", radar=cod, ora=h, clasa=cls, km2_20dBZ=None if a20 is None else round(a20), km2_40dBZ=None if a40 is None else round(a40), pastrata=da, momente=len(M), fisiere=nf, lipsa=lip); st["%s%s" % (cls, " pastrate" if da else " numai masurate")] += 1
        except (ConnectionError, urllib.error.URLError, Nevalid) as e: st["neaduse"] += 1; gata = False; P("  ", cod, h, str(e)[:100])
    return st, gata


def raport(P_, RA, zi=None):
    zi = zi or acum().strftime("%Y-%m-%d"); z = zi.replace("-", ""); L = ["RAPORT PROGNOZE SI RADAR, %s (UTC), scris la %s" % (zi, iso(acum())), ""]; bun = True
    E = [m for m in P_.M if m["fel"] == "emitere"]; A = sorted(m["cheie"] for m in E if m["cheie"][:8] == z); cer = [z + "%02d%02d" % (h, k) for h in range(24) for k in (0, 30)]; cer = [k for k in cer if dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC) < acum() - dt.timedelta(minutes=45) and E and k >= min(m["cheie"] for m in E)]
    L += ["Prognoza operationala 0-8 h: %d emiteri pastrate azi; pierdute de la prima pornire: %s" % (len(A), ", ".join(k[8:] for k in cer if k not in A) or "niciuna"), "  total %d emiteri, %.2f GB din %.0f GB" % (len(E), P_.folosit / 1e9, P_.buget / 1e9), ""]
    O = [m for m in RA.M if m["fel"] == "ora"]; L.append("Radar nativ cu dubla polarizare: %.2f GB din %.0f GB (limita de acum; 45 GB de la 1 mai)" % (RA.folosit / 1e9, RA.buget / 1e9))
    for d in sorted({m["ora"][:8] for m in O})[-5:]:
        for cod in PRIM + SEC:
            x = [m for m in O if m["ora"][:8] == d and m["radar"] == cod]
            if x: L.append("  %s %s: ore masurate %d, pastrate %d; %s; volume lipsa %d" % (d, cod, len(x), sum(m["pastrata"] for m in x), ", ".join("%s %d" % y for y in sorted(collections.Counter(m["clasa"] for m in x).items())), sum(m["lipsa"] for m in x)))
    n = {m["ora"][:8] for m in O}; r = sum(m["octeti"] for m in RA.M if m["fel"] == "arhivat") / max(len(n), 1); L.append("  medie %.2f GB pe zi de date; la acest ritm limita ajunge inca circa %.0f zile" % (r / 1e9, max(RA.buget - RA.folosit, 0) / r if r else 0))
    if any(m["clasa"] == "netriat" for m in O): L.append("  h5py lipseste: orele nu au putut fi triate.")
    for nume, ar in (("prognoze", P_), ("radar", RA)):
        F = [m for m in ar.M if m["fel"] == "arhivat"]; T = random.Random(zi).sample(F, min(20, len(F))); b = [m["cale"] for m in T if not os.path.isfile(ar.p(m["cale"])) or hashlib.sha256(open(ar.p(m["cale"]), "rb").read()).hexdigest() != m["sha256"]]; bun &= not b; L.append("Proba de citire, %s: %d fisiere, %d bune%s" % (nume, len(T), len(T) - len(b), "; STRICATE: " + ", ".join(b) if b else ""))
    return "\n".join(L) + "\n", bun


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
                for ar in (PR, RA): n, b, s = c.verifica(ar); print("%s: %d fisiere, %d bune, %d stricate sau lipsa, %d straine" % (ar.d, n, n - len(b), len(b), len(s))); cod |= bool(b)
                return int(cod)
            if not a.raport:
                try: print("Prognoza operationala:", s := prognoza(PR, c.Retea())); cod = int(s == "nestabila")
                except (ConnectionError, urllib.error.URLError, ValueError, KeyError) as e: print("Prognoza operationala: necitita acum (%s)" % str(e)[:100]); cod = 3
                except Oprire as e: PR.noteaza(fel="oprire", cod=e.cod, motiv=str(e)); print(e); cod = e.cod
                try: st, gata = ore_radar(RA, c.Retea(pauza=.15), minute=a.minute); print("Ore de radar:", ", ".join("%s %d" % x for x in sorted(st.items())) or "nimic nou"); cod = cod or int(not gata)
                except (ConnectionError, urllib.error.URLError) as e: print("Radar: serverul ANM nu raspunde (%s)" % str(e)[:100]); cod = cod or 3
                except Oprire as e: RA.noteaza(fel="oprire", cod=e.cod, motiv=str(e)); print(e); cod = e.cod
            t, bun = raport(PR, RA); f = PR.p("rapoarte", "RAPORT_RADAR_%s.txt" % acum().strftime("%Y%m%d")); open(f, "w", encoding="utf-8").write(t); a.raport and print(t); cod = cod or int(not bun); print("Raport:", f, "| Cod:", cod); return cod
    except Oprire as e: print(e); return e.cod


if __name__ == "__main__": sys.exit(main())
