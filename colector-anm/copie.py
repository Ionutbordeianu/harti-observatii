"""A doua copie a arhivei, pe ALT disc fizic, si proba de restaurare (T2-7).   python copie.py LITERA [--radacina D:\\Meteo_Arhiva] [--restaurare] [--fara-restaurare]
   python copie.py --automat     copia zilnica: gaseste singur discul dupa semnul pus la prima copie; daca nu este conectat, noteaza si, dupa 2 zile, avertizeaza
   Nu sterge si nu rescrie nimic: un fisier stricat in copie este pastrat sub alt nume si copiat din nou. Fiecare fisier copiat se reciteste si i se compara SHA-256 cu manifestul colectorului.
   Restaurarea: fisierele se citesc numai din copie, se scriu intr-un dosar nou pe D: (Restaurare_proba_...), se verifica SHA-256 la toate si se decodeaza un esantion. Dosarul probei ramane; il stergi tu daca vrei."""
import argparse, collections, ctypes, datetime as dt, hashlib, json, mmap, os, random, re, shutil, sys, time, unicodedata, uuid
import colector_anm as c, colector_radar as r, masuri
from colector_anm import Nevalid, Oprire, acum, iso
BL = 1 << 22; RECITIRE = 20e9


def disc_fizic(cale):
    """numarul discului fizic al partitiei, sau None daca nu se poate dovedi (retea, dosar virtual)"""
    if os.name != "nt": return None
    from ctypes import wintypes as w
    class N(ctypes.Structure): _fields_ = [("tip", ctypes.c_ulong), ("numar", ctypes.c_ulong), ("partitie", ctypes.c_ulong)]
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateFileW.restype = w.HANDLE; k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]; k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]; k.CloseHandle.argtypes = [w.HANDLE]
    h = k.CreateFileW("\\\\.\\" + os.path.splitdrive(os.path.abspath(cale))[0], 0, 3, None, 3, 0, None)
    if h in (None, ctypes.c_void_p(-1).value): return None
    x, n = N(), w.DWORD()
    try: return (x.tip, x.numar) if k.DeviceIoControl(h, 0x2D1080, None, 0, ctypes.byref(x), ctypes.sizeof(x), ctypes.byref(n), None) else None
    finally: k.CloseHandle(h)


def sha(f):
    h = hashlib.sha256()
    with open(f, "rb") as g:
        while b := g.read(BL): h.update(b)
    return h.hexdigest()


FARA_CACHE = collections.Counter(); NEEX = []; SCHIMB = []


def sha_disc(f):
    """SHA-256 citit de pe suport, nu din memoria Windows: altfel, imediat dupa scriere, recitirea ar confirma numai memoria. Daca citirea directa nu este posibila, se citeste obisnuit si se numara separat"""
    try:
        h = hashlib.sha256()
        if os.name != "nt":
            with open(f, "rb") as g:
                os.fsync(g.fileno()); os.posix_fadvise(g.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                while b := g.read(BL): h.update(b)
        else:
            from ctypes import wintypes as w
            k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateFileW.restype = w.HANDLE; k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]; k.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]; k.CloseHandle.argtypes = [w.HANDLE]
            x = k.CreateFileW(os.path.abspath(f), 0x80000000, 1, None, 3, 0x20000000 | 0x08000000, None)      # FILE_FLAG_NO_BUFFERING | SEQUENTIAL_SCAN
            if x in (None, ctypes.c_void_p(-1).value): raise OSError("CreateFileW %d" % ctypes.get_last_error())
            m = mmap.mmap(-1, BL); q = (ctypes.c_char * BL).from_buffer(m); n = w.DWORD(); tot = 0      # memorie aliniata la pagina, ceruta de citirea directa
            try:
                while True:
                    if not k.ReadFile(x, q, BL, ctypes.byref(n), None):
                        if ctypes.get_last_error() == 38: break
                        raise OSError("ReadFile %d" % ctypes.get_last_error())
                    if not n.value: break
                    h.update(memoryview(m)[:n.value]); tot += n.value
                    if n.value < BL: break
            finally: k.CloseHandle(x); del q
            if tot != os.path.getsize(f): raise OSError("citire directa incompleta")
        FARA_CACHE["direct de pe disc"] += 1; return h.hexdigest()
    except (OSError, AttributeError, BufferError): FARA_CACHE["prin memoria sistemului"] += 1; return sha(f)


REZERVAT = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)")


def cale_buna(k):
    """o cale din manifest nu are voie sa iasa din dosar si nici sa insemne alt fisier pe Windows"""
    P = k.split("/") if isinstance(k, str) else [""]; return all(p and p not in (".", "..") and p == p.rstrip(" .") and not re.search(r'[\\:*?"<>|\x00-\x1f]', p) and not REZERVAT.match(p) for p in P)


def citeste_manifest(b):
    """({cale: (sha256, octeti, intrarea)}, probleme). Caile nu se rescriu: doua care difera numai prin majuscule sau prin forma Unicode a diacriticelor sunt o coliziune, nu acelasi fisier"""
    M = []; rau = []; F = {}; C = {}
    for i, x in enumerate(b.split(b"\n"), 1):
        if x.strip():
            if c.linie_taiata(x) and not x.strip(b"\0 \r\t").endswith(b"}"): continue      # intrerupta de o pana de curent; fisierul ei, daca exista, apare la "neexplicate"
            try: M.append(json.loads(x)); M[-1]["fel"]
            except (ValueError, KeyError, TypeError): rau.append("linia %d din manifest nu se citeste" % i)
    M = [m for m in M if isinstance(m, dict) and "fel" in m]; df = {m.get("cale") for m in M if m["fel"] == "defect"}
    for m in M:
        if m["fel"] != "arhivat" or m.get("cale") in df: continue
        k, h, o = m.get("cale"), m.get("sha256"), m.get("octeti")
        if not cale_buna(k): rau.append("cale nepermisa in manifest: %r" % (k,)); continue
        if not re.fullmatch(r"[0-9a-f]{64}", str(h)) or not isinstance(o, int) or o < 0: rau.append(k + ": SHA-256 sau marime nevalida in manifest"); continue
        z = unicodedata.normalize("NFC", k).casefold()
        if C.setdefault(z, k) != k: rau.append("%s si %s sunt acelasi fisier pe Windows" % (C[z], k)); continue
        if k in F and F[k][:2] != (h, o): rau.append(k + ": doua inregistrari diferite in manifest"); continue
        F[k] = (h, o, m)
    return F, rau


def octeti(f): return octeti_si_rest(f)[0]


def octeti_si_rest(f, somn=time.sleep):
    """(octetii pana la ultima linie intreaga, a ramas o linie neterminata?). Colectorul poate scrie chiar acum: o linie neterminata se reciteste de trei ori"""
    for k in range(4):
        b = open(f, "rb").read(); n = b.rfind(b"\n") + 1
        if n == len(b): return b, False
        if k < 3: somn(1)
    return b[:n], True


def manifest(d): b = octeti(os.path.join(d, "manifest.jsonl")); return b, citeste_manifest(b)[0]


def legatura(p):
    """adevarat daca p este o legatura (symlink, junction sau alt punct de reparse): ar putea trimite in alta parte"""
    s = os.lstat(p); return os.path.islink(p) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


SERVICIU = re.compile(r"(manifest\.jsonl|COLECTOR_ANM\.json|colector\.lacat|verificare\.json(\.tmp)?)|(temp|rapoarte)/.*")
ALE_COPIEI = re.compile(r".*\.(stricat|vechi|alt_istoric)_\d+")


def inventar(q):
    """(fisierele de pe disc, legaturile). Nu se uita in manifest"""
    F, L = set(), []
    for r_, D, N in os.walk(q):
        for x in list(D):
            if legatura(os.path.join(r_, x)): D.remove(x); L.append(os.path.relpath(os.path.join(r_, x), q).replace("\\", "/"))
        for n in N:
            p = os.path.join(r_, n); k = os.path.relpath(p, q).replace("\\", "/")
            try: (L.append if legatura(p) else F.add)(k)
            except FileNotFoundError: pass
    return F, L


# dosarele vechi ale proprietarului, fara manifest: amprentele se calculeaza la sursa, la fiecare copie
ALTELE = ("ArhivaRadar", "arhiva-nowcast-D"); SARE = re.compile(r"(?i)(\.env.*|.*\.(key|pem|pfx|tmp|part))$"); AMP = "_amprente.jsonl"
sursa = lambda rad, d: os.path.join(os.path.dirname(os.path.abspath(rad)), d[7:]) if d.startswith("Altele/") else os.path.join(rad, d)
fis_man = lambda d: AMP if d.startswith("Altele/") else "manifest.jsonl"


def amprente(q):
    L = []
    for r_, D, N in os.walk(q):
        D[:] = sorted(x for x in D if x.lower() not in (".git", "mediu", "venv", "__pycache__") and not os.path.islink(os.path.join(r_, x)))
        for n in sorted(N):
            p = os.path.join(r_, n)
            if SARE.match(n) or os.path.islink(p): continue
            L.append(json.dumps({"fel": "arhivat", "cale": os.path.relpath(p, q).replace("\\", "/"), "sha256": sha(p), "octeti": os.path.getsize(p)}, ensure_ascii=False))
    return ("\n".join(L) + "\n").encode() if L else b""


def muta(a, b):
    for k in range(6):
        try: return os.replace(a, b)
        except PermissionError:                              # antivirusul tine o clipa fisierul nou
            if k == 5: raise
            time.sleep(.5 * (k + 1))


def pune(s, dest, h):
    """copiere atomica, cu recitire de pe discul de destinatie. True = octetii copiati au SHA-256 din manifest"""
    os.makedirs(os.path.dirname(dest), exist_ok=True); t = dest + ".part"
    try:
        with open(s, "rb") as a, open(t, "wb") as b: shutil.copyfileobj(a, b, BL); b.flush(); os.fsync(b.fileno())
        if sha_disc(t) != h: return False
        muta(t, dest); return True
    finally:
        if os.path.exists(t):
            try: os.remove(t)                                # numai fisierul nostru temporar
            except OSError: pass


SEMN = "copie_id.txt"


def discuri(): return [x for x in (os.environ["COLECTOR_DISCURI"].split(os.pathsep) if os.environ.get("COLECTOR_DISCURI") else [k + ":\\" for k in "ABCDFGHIJKLMNOPQRSTUVWXYZ"]) if os.path.isdir(x)]


def semn(dest):
    f = os.path.join(dest, SEMN)
    if not os.path.isfile(f): open(f, "w").write(uuid.uuid4().hex)
    return open(f).read().strip()


def gaseste(rad):
    """radacina discului pe care s-a facut copia, oricare i-ar fi litera acum; None daca nu este conectat"""
    try: s = json.load(open(os.path.join(rad, "copie_disc.json")))["semn"]
    except (OSError, ValueError): raise Oprire(2, "Copia zilnica nu are inca un disc: porneste intai COPIE.cmd, o data.")
    for x in discuri():
        try:
            if open(os.path.join(x, "Meteo_Arhiva_COPIE", SEMN)).read().strip() == s: return x
        except OSError: pass


def avertizeaza(rad, N):
    class A: p = staticmethod(lambda *q: os.path.join(rad, masuri.DOSARE[0][1], *q))
    f = os.path.join(rad, "copie_alerta.txt"); zi = iso(acum())[:10]; v = open(f).read() if os.path.isfile(f) else ""
    if N and v != zi: open(f, "w").write(zi); masuri.anunta(A, N)


def copiaza(rad, dest, P=print, recitire=RECITIRE):
    """(contor, probleme, {dosar: (octetii manifestului, fisierele)}, {cale: ultima verificare}). Se lucreaza pe manifestul citit la inceput; ce apare in timpul copiei intra la urmatoarea"""
    t = iso(acum()); st = collections.Counter(); rau = []; f = os.path.join(dest, "verificari_copie.json"); A = {}
    try: V = json.load(open(f))
    except (OSError, ValueError): V = {}
    I = {d: inventar(os.path.join(rad, d)) for _, d in masuri.DOSARE if os.path.isdir(os.path.join(rad, d))}      # inaintea manifestelor: un fisier se scrie intai pe disc, apoi in manifest
    for n, d in masuri.DOSARE:
        m = os.path.join(rad, d, "manifest.jsonl")
        if not os.path.isfile(m): rau.append(d + ": lipseste manifestul, obligatoriu"); continue
        b, rest = octeti_si_rest(m); F, r = citeste_manifest(b); A[d] = b, F; rau += [d + ": " + x for x in r] + ([d + ": manifestul se termina cu o linie taiata"] if rest else [])
    if not A: raise Oprire(2, "Nu gasesc arhiva in " + rad)
    for x in ALTELE:
        d = "Altele/" + x
        if os.path.isdir(sursa(rad, d)) and (b := amprente(sursa(rad, d))): F, r = citeste_manifest(b); A[d] = b, F; rau += [d + ": " + y for y in r]
    lip = sum(o for d, (_, F) in A.items() for k, (h, o, _) in F.items() if not os.path.exists(os.path.join(dest, d, k)))
    if shutil.disk_usage(dest).free < lip + 2e9: raise Oprire(4, "Pe discul copiei nu este loc: trebuie %.1f GB si inca 2 GB de rezerva. Nu s-a copiat nimic." % (lip / 1e9))
    P("De copiat acum: %.2f GB." % (lip / 1e9)); citit = 0; vechi = sorted((V.get(d + "/" + k, ""), d, k) for d, (_, F) in A.items() for k in F if os.path.exists(os.path.join(dest, d, k)))
    def gresit(x, e):
        if not os.path.isdir(dest): raise e                  # discul a fost scos: ne oprim; altfel numai fisierul acesta are o problema
        rau.append("%s: nu s-a putut citi sau scrie (%s)" % (x, str(e)[:80]))
    for _, d, k in vechi:                                    # intai se recitesc copiile existente, cele mai demult verificate
        h, o, _m = A[d][1][k]; q = os.path.join(dest, d, k)
        try:
            if os.path.getsize(q) == o and citit >= recitire: st["copii neverificate acum"] += 1; continue
            citit += o
            if os.path.getsize(q) == o and sha_disc(q) == h: V[d + "/" + k] = t; st["copii recitite, bune"] += 1
            else: muta(q, q + (".vechi_" if d.startswith("Altele/") else ".stricat_") + re.sub(r"\D", "", t)); V.pop(d + "/" + k, None); st["variante vechi, pastrate" if d.startswith("Altele/") else "copii stricate, pastrate sub alt nume"] += 1
        except OSError as e: V.pop(d + "/" + k, None); gresit(d + "/" + k, e)
    for d, (b, F) in A.items():
        for k, (h, o, _) in list(F.items()):
            s, q = os.path.join(sursa(rad, d), k), os.path.join(dest, d, k)
            try:
                if os.path.exists(q): continue
                if not os.path.isfile(s): rau.append(d + "/" + k + " lipseste la sursa"); continue
                if pune(s, q, h): V[d + "/" + k] = t; st["copiate si recitite"] += 1; st["octeti"] += o
                elif not d.startswith("Altele/"): rau.append(d + "/" + k + " are alt SHA-256 decat manifestul")
                else:                                        # jurnalul altui program, scris chiar acum: se ia varianta de acum, cu amprenta ei
                    for _i in range(5):
                        h2 = sha(s); o2 = os.path.getsize(s)
                        if pune(s, q, h2): F[k] = (h2, os.path.getsize(q), {"fel": "arhivat", "cale": k, "sha256": h2, "octeti": os.path.getsize(q)}); V[d + "/" + k] = t; st["copiate si recitite"] += 1; st["octeti"] += o2; st["luate din nou, se schimbau in timpul copierii"] += 1; break
                    else: SCHIMB.append(d + "/" + k)
            except OSError as e: gresit(d + "/" + k, e)
        if d.startswith("Altele/"):
            for x in [x for x in SCHIMB if x.startswith(d + "/")]: F.pop(x[len(d) + 1:], None)
            b = "".join(json.dumps({"fel": "arhivat", "cale": k, "sha256": h, "octeti": o}, ensure_ascii=False) + "\n" for k, (h, o, _) in F.items()).encode(); A[d] = b, F
        g = os.path.join(dest, d, fis_man(d)); os.makedirs(os.path.dirname(g), exist_ok=True)
        with open(g + ".part", "wb") as z: z.write(b); z.flush(); os.fsync(z.fileno())
        if os.path.exists(g) and not d.startswith("Altele/") and not b.startswith(open(g, "rb").read()): muta(g, g + ".alt_istoric_" + re.sub(r"\D", "", t)); rau.append(d + ": manifestul de pe D: nu mai continua pe cel din copie; s-au pastrat amandoua")
        muta(g + ".part", g); st["manifeste"] += 1
        with open(f + ".part", "w") as z: json.dump(V, z)
        muta(f + ".part", f)
    for d, (F, L) in I.items():
        rau += ["%s/%s este o legatura spre alt loc; nu se urmeaza" % (d, k) for k in L]
        if d not in A: continue
        cale = lambda: {json.loads(x).get("cale") for x in octeti(os.path.join(rad, d, "manifest.jsonl")).split(b"\n") if x.strip() and not (c.linie_taiata(x) and not x.strip().endswith(b"}"))}
        x = {k for k in F - cale() if not SERVICIU.fullmatch(k)}
        if x: time.sleep(0 if os.environ.get("COLECTOR_PROBA") else 3); x -= cale()
        st["neexplicate, necopiate"] += len(x); NEEX.extend(d + "/" + k for k in sorted(x))
        y = {k for k in inventar(os.path.join(dest, d))[0] - set(A[d][1]) if k != "manifest.jsonl" and not ALE_COPIEI.fullmatch(k)}; st["in copie, dar nu in manifest"] += len(y)
    for d in A: st["fisiere de serviciu si alte fisiere fara manifest, necopiate"] += 0 if d.startswith("Altele/") else sum(os.path.relpath(os.path.join(r_, n), sursa(rad, d)).replace("\\", "/") not in A[d][1] for r_, _, N in os.walk(sursa(rad, d)) for n in N)
    return st, rau, A, V


def restaureaza(dest, unde, tot=True, sam=27, orig=None, erori_orig=None):
    """citeste NUMAI copia; daca se da orig, reciteste separat si originalul, pentru comparatia in trei. (numarul de fisiere, octeti, greseli SHA, decodate, greseli la decodare)"""
    er, dr, n, oc, dec = [], [], 0, 0, 0; R = random.Random(sam)
    for nume, d in masuri.DOSARE + tuple(("ALTELE", "Altele/" + x) for x in ALTELE):
        if not os.path.isfile(os.path.join(dest, d, fis_man(d))):
            if nume != "ALTELE": er.append(d + ": manifestul lipseste din copie")
            continue
        b = octeti(os.path.join(dest, d, fis_man(d))); F, r_ = citeste_manifest(b); er += [d + ": " + x for x in r_]; K = sorted(F) if tot else sorted(R.sample(sorted(F), min(200, len(F)))); os.makedirs(os.path.join(unde, d)); open(os.path.join(unde, d, fis_man(d)), "wb").write(b); E = set(R.sample(K, min(40, len(K))))
        for k in K:
            h, o, m = F[k]; q = os.path.join(unde, d, k); s = os.path.join(dest, d, k); n += 1; oc += o
            try: bun = os.path.isfile(s) and pune(s, q, h)
            except OSError: bun = False
            if orig and tot:
                z = os.path.join(sursa(orig, d), k)
                try: ok = sha_disc(z) == h
                except OSError: ok = False
                if not ok and not (d.startswith("Altele/") and os.path.isfile(z)): erori_orig.append(d + "/" + k)      # acolo originalul se poate schimba firesc dupa copie
            if not bun: er.append(d + "/" + k); continue
            if k in E and nume != "ALTELE":
                try:
                    x = open(q, "rb").read()
                    if nume == "ANM" and m.get("rulare"): c.valideaza(x)
                    elif nume == "RADAR" and not m.get("imagine"): z = re.fullmatch(r"[A-Z]{3}_(\d{12})\d{4}(\w+)\.hdf", m["url"]); r.volum(x, z[2], z[1])
                    elif nume == "PROGNOZE" and m["url"].endswith(".js"): r.index_mg(x)
                    else: continue
                    dec += 1
                except Exception as e: dr.append("%s/%s: %s" % (d, k, str(e)[:80]))
    return n, oc, er, dec, dr


def main(a=None):
    q = argparse.ArgumentParser(); q.add_argument("litera", nargs="?"); q.add_argument("--automat", action="store_true"); q.add_argument("--radacina", default=r"D:\Meteo_Arhiva"); q.add_argument("--restaurare", action="store_true"); q.add_argument("--fara-restaurare", action="store_true"); a = q.parse_args(a); proba = os.environ.get("COLECTOR_PROBA")
    try:
        if not a.automat and not a.litera: raise Oprire(2, "Scrie litera discului copiei.")
        if a.automat:
            a.fara_restaurare = True; a.litera = gaseste(a.radacina)
            if not a.litera:
                f = os.path.join(a.radacina, "copie.jsonl"); B = [m for m in masuri.jsonl(f) if m["fel"] == "copie" and not m["probleme"]]; u = B[-1]["la"] if B else None; y = {"la": iso(acum()), "fel": "disc lipsa", "text": "Discul copiei nu este conectat. Ultima copie buna: %s." % (u or "niciuna")}
                with open(f, "a", encoding="utf-8") as g: g.write(json.dumps(y, ensure_ascii=False) + "\n")
                print(y["text"])
                if not u or acum() - masuri.la(u) > dt.timedelta(days=2): avertizeaza(a.radacina, [y["text"] + " Conecteaza-l: copia se reia singura maine la 12:20, sau acum, cu COPIE.cmd."])
                return 3
        x = a.litera.strip().strip('"'); x = x + ":\\" if re.fullmatch(r"[A-Za-z]", x) else x + "\\" if re.fullmatch(r"[A-Za-z]:", x) else x
        if x[:2].upper() == "E:" and not proba: raise Oprire(2, "Partitia E: nu se foloseste.")
        NEEX.clear(); SCHIMB.clear(); FARA_CACHE.clear()
        if os.path.isdir(a.radacina) and legatura(a.radacina): raise Oprire(2, "Dosarul arhivei este o legatura spre alt loc. Nu s-a copiat nimic.")
        if not os.path.isdir(x): raise Oprire(2, "Nu gasesc discul %s. Conecteaza-l si incearca din nou." % x)
        s, d = disc_fizic(a.radacina), disc_fizic(x)
        if not proba and (s is None or d is None): raise Oprire(2, "Nu pot dovedi ca %s este alt disc fizic. Nu s-a copiat nimic." % x)
        if not proba and s == d: raise Oprire(2, "%s este pe ACELASI disc fizic ca arhiva (discul %d). O partitie nu este o a doua copie. Nu s-a copiat nimic." % (x, d[1]))
        dest = os.path.join(x, "Meteo_Arhiva_COPIE"); os.makedirs(dest, exist_ok=True)
        if os.path.realpath(dest) != os.path.realpath(x).rstrip("\\/") + os.sep + "Meteo_Arhiva_COPIE": raise Oprire(2, "Dosarul copiei trimite in alta parte. Nu s-a copiat nimic.")
        json.dump({"semn": semn(dest)}, open(os.path.join(a.radacina, "copie_disc.json"), "w")); jur = os.path.join(a.radacina, "copie.jsonl")
        with c.Lacat(os.path.join(a.radacina, "copie.lacat")):
            def scrie(text, **m):
                y = json.dumps({"la": iso(acum()), "text": text, "disc_arhiva": s and s[1], "disc_copie": d and d[1], **m}, ensure_ascii=False) + "\n"
                for g in (jur, os.path.join(dest, "copie.jsonl")):
                    with open(g, "a", encoding="utf-8") as f: f.write(y); f.flush(); os.fsync(f.fileno())
                print(text)
            st, rau, A, V = copiaza(a.radacina, dest, recitire=RECITIRE); W = [V[k] for k in (d + "/" + k for d, (_, F) in A.items() for k in F) if k in V]; lb = shutil.disk_usage(x).free; N = sum(len(F) for _, F in A.values()); O = sum(o for _, F in A.values() for _, o, _ in F.values())
            scrie("COPIE pe %s, discul fizic %s (arhiva: discul %s): %d fisiere, %.2f GB in manifest; %s; probleme %d" % (x, d and d[1], s and s[1], N, O / 1e9, ", ".join("%s %s" % (k, v if k != "octeti" else "%.2f GB" % (v / 1e9)) for k, v in st.items() if k != "octeti") or "nimic nou", len(rau)), fel="copie", fisiere=N, octeti=O, verificate=len(W), citire=dict(FARA_CACHE), manifeste={d: hashlib.sha256(b).hexdigest() for d, (b, _) in A.items()}, cea_mai_veche=min(W, default=None), liber=lb, automat=a.automat, stare=dict(st), probleme=rau[:50]); [print("  PROBLEMA:", y) for y in rau[:20]]
            azi = st["copii recitite, bune"] + st["copiate si recitite"]; motive = [x for x, da in (("%d probleme" % len(rau), rau), ("%d fisiere nerecitite acum" % (N - azi), azi != N), ("%d fisiere pe disc fara inregistrare in manifest" % len(NEEX), NEEX), ("%d fisiere in plus in copie" % st["in copie, dar nu in manifest"], st["in copie, dar nu in manifest"]), ("%d fisiere se schimbau continuu si nu s-au copiat" % len(SCHIMB), SCHIMB), ("%d citiri prin memoria sistemului, nu direct de pe disc" % FARA_CACHE["prin memoria sistemului"], FARA_CACHE["prin memoria sistemului"])) if da]
            rez = "PASS_VERIFY_FULL" if not motive else "VERIFICARE PARTIALA" if not rau else "ESEC"; scrie("VERIFICAREA COPIEI: %s, %d din %d%s" % (rez, azi, N, "" if not motive else ": " + "; ".join(motive)), fel="verificare", rezultat=rez, fisiere=N, verificate_acum=azi, motive=motive, neexplicate=NEEX[:50]); [print("  FARA INREGISTRARE:", y) for y in NEEX[:10]]
            al = (["Copia arhivei are %d probleme. Porneste VEZI_RAPORT.cmd si trimite raportul." % len(rau)] if rau else []) + (["Pe discul copiei mai sunt %.1f GB. Pregateste un disc mai mare." % (lb / 1e9)] if lb < 8e9 else []); avertizeaza(a.radacina, al)
            try: are = any(json.loads(y).get("rezultat") == "PASS_RESTORE_FULL" for y in open(jur, encoding="utf-8"))
            except (OSError, ValueError): are = False
            k0 = 5 if rau else 6 if motive else 0            # 6: copia este buna, dar dovada nu este completa
            if a.fara_restaurare or are and not a.restaurare: return k0
            liber = shutil.disk_usage(a.radacina).free; tot = bool(proba) or liber - O >= 50e9
            if not tot and liber - 1e9 < 50e9: raise Oprire(4, "Pentru proba de restaurare nu raman 50 GB liberi pe disc. Copia este facuta.")
            u = os.path.join(os.path.dirname(os.path.abspath(a.radacina)), "Restaurare_proba_" + re.sub(r"\D", "", iso(acum())))
            while os.path.exists(u): u += "b"
            os.makedirs(u); print("Restaurez din copie in", u); eo = []; n, oc, er, dec, dr = restaureaza(dest, u, tot, orig=a.radacina, erori_orig=eo); bun = not er and not dr and n > 0
            rez = "ESEC" if not bun or eo else "PASS_RESTORE_FULL" if tot and n == N and not motive and not FARA_CACHE["prin memoria sistemului"] else "RESTAURARE INTREAGA, DOVADA INCOMPLETA" if tot and n == N else "PASS_RESTORE_SAMPLE"
            scrie("RESTAURARE %s din copie in %s: %d din %d fisiere, %.2f GB; SHA-256 bune %d, gresite %d; originale recitite cu probleme %d; decodate %d, gresite %d. REZULTAT: %s" % ("INTREAGA" if tot else "de proba, ESANTION (nu este loc pentru toata)", u, n, N, oc / 1e9, n - len(er), len(er), len(eo), dec + len(dr), len(dr), rez), fel="restaurare", rezultat=rez, bun=bun and not eo, intreaga=tot, fisiere=n, din=N, octeti=oc, sha_gresite=er[:50], originale_gresite=eo[:50], decodate=dec, decodare_gresita=dr[:50]); return 5 if rez == "ESEC" or rau else 0 if rez == "PASS_RESTORE_FULL" else 6
    except Oprire as e:
        print(e)
        if a.automat and os.path.isdir(a.radacina): avertizeaza(a.radacina, ["Copia zilnica nu s-a facut. " + str(e)])
        return e.cod
    except OSError as e: t = "Copia s-a intrerupt (discul scos sau plin?): %s. Originalele nu sunt atinse; la urmatoarea pornire continua." % str(e)[:150]; print(t); open(os.path.join(a.radacina, "copie.jsonl"), "a", encoding="utf-8").write(json.dumps({"la": iso(acum()), "fel": "intrerupta", "text": t}, ensure_ascii=False) + "\n"); avertizeaza(a.radacina, [t]); return 5


if __name__ == "__main__": sys.exit(main())
