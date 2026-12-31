"""A doua copie a arhivei, pe ALT disc fizic, si proba de restaurare (T2-7).   python copie.py LITERA [--radacina D:\\Meteo_Arhiva] [--restaurare] [--fara-restaurare]
   Nu sterge si nu rescrie nimic: un fisier stricat in copie este pastrat sub alt nume si copiat din nou. Fiecare fisier copiat se reciteste si i se compara SHA-256 cu manifestul colectorului.
   Restaurarea: fisierele se citesc numai din copie, se scriu intr-un dosar nou pe D: (Restaurare_proba_...), se verifica SHA-256 la toate si se decodeaza un esantion. Dosarul probei ramane; il stergi tu daca vrei."""
import argparse, collections, ctypes, hashlib, json, os, random, re, shutil, sys
import colector_anm as c, colector_radar as r, masuri
from colector_anm import Nevalid, Oprire, acum, iso
BL = 1 << 22; RECITIRE = 20e9; INTREG = 10e9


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


def manifest(d):
    """(octetii manifestului pana la ultima linie intreaga, {cale: (sha256, octeti, intrarea)} ale fisierelor nedefecte)"""
    b = open(os.path.join(d, "manifest.jsonl"), "rb").read(); b = b[:b.rfind(b"\n") + 1]; M = [json.loads(x) for x in b.split(b"\n") if x.strip()]; rau = {m["cale"] for m in M if m["fel"] == "defect"}
    return b, {m["cale"]: (m["sha256"], m["octeti"], m) for m in M if m["fel"] == "arhivat" and m["cale"] not in rau}


def pune(sursa, dest, h):
    """copiere atomica, cu recitire de pe discul de destinatie. True = octetii copiati au SHA-256 din manifest"""
    os.makedirs(os.path.dirname(dest), exist_ok=True); t = dest + ".part"
    with open(sursa, "rb") as a, open(t, "wb") as b: shutil.copyfileobj(a, b, BL); b.flush(); os.fsync(b.fileno())
    if sha(t) != h: os.remove(t); return False                 # numai fisierul nostru temporar
    os.replace(t, dest); return True


def copiaza(rad, dest, P=print):
    t = iso(acum()); st = collections.Counter(); rau = []; f = os.path.join(dest, "verificari_copie.json")
    try: V = json.load(open(f))
    except (OSError, ValueError): V = {}
    A = {}
    for n, d in masuri.DOSARE:
        if os.path.isfile(os.path.join(rad, d, "manifest.jsonl")): A[d] = manifest(os.path.join(rad, d))
    if not A: raise Oprire(2, "Nu gasesc arhiva in " + rad)
    lip = sum(o for d, (_, F) in A.items() for k, (h, o, _) in F.items() if not os.path.exists(os.path.join(dest, d, k)))
    if shutil.disk_usage(dest).free < lip + 2e9: raise Oprire(4, "Pe discul copiei nu este loc: trebuie %.1f GB si inca 2 GB de rezerva. Nu s-a copiat nimic." % (lip / 1e9))
    P("De copiat acum: %.2f GB." % (lip / 1e9)); citit = 0; vechi = sorted(((V.get(d + "/" + k, ""), d, k) for d, (_, F) in A.items() for k in F if os.path.exists(os.path.join(dest, d, k))))
    for _, d, k in vechi:                                    # intai se recitesc copiile existente, cele mai demult verificate
        h, o, _m = A[d][1][k]; q = os.path.join(dest, d, k)
        if os.path.getsize(q) == o and citit >= RECITIRE: st["copii neverificate acum"] += 1; continue
        citit += o
        if os.path.getsize(q) == o and sha(q) == h: V[d + "/" + k] = t; st["copii recitite, bune"] += 1
        else: os.replace(q, q + ".stricat_" + re.sub(r"\D", "", t)); st["copii stricate, pastrate sub alt nume"] += 1
    for d, (b, F) in A.items():
        for k, (h, o, _) in F.items():
            s, q = os.path.join(rad, d, k), os.path.join(dest, d, k)
            if os.path.exists(q): continue
            if not os.path.isfile(s): rau.append(d + "/" + k + " lipseste la sursa"); continue
            if pune(s, q, h): V[d + "/" + k] = t; st["copiate si recitite"] += 1; st["octeti"] += o
            else: rau.append(d + "/" + k + " are alt SHA-256 decat manifestul")
        g = os.path.join(dest, d, "manifest.jsonl"); os.makedirs(os.path.dirname(g), exist_ok=True); open(g + ".part", "wb").write(b)
        if os.path.exists(g) and not b.startswith(open(g, "rb").read()): os.replace(g, g + ".alt_istoric_" + re.sub(r"\D", "", t))      # manifestul numai creste; altfel se pastreaza amandoua
        os.replace(g + ".part", g); st["manifeste"] += 1
    open(f + ".part", "w").write(json.dumps(V)); os.replace(f + ".part", f); return st, rau, A


def restaureaza(dest, unde, tot=True, sam=27):
    """citeste NUMAI copia. (numarul de fisiere, octeti, greseli SHA, decodate, greseli la decodare)"""
    er, dr, n, oc, dec = [], [], 0, 0, 0; R = random.Random(sam)
    for nume, d in masuri.DOSARE:
        if not os.path.isfile(os.path.join(dest, d, "manifest.jsonl")): continue
        b, F = manifest(os.path.join(dest, d)); K = sorted(F) if tot else sorted(R.sample(sorted(F), min(200, len(F)))); os.makedirs(os.path.join(unde, d)); open(os.path.join(unde, d, "manifest.jsonl"), "wb").write(b); E = set(R.sample(K, min(40, len(K))))
        for k in K:
            h, o, m = F[k]; q = os.path.join(unde, d, k); s = os.path.join(dest, d, k); n += 1; oc += o
            if not os.path.isfile(s) or not pune(s, q, h): er.append(d + "/" + k); continue
            if k in E:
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
    q = argparse.ArgumentParser(); q.add_argument("litera"); q.add_argument("--radacina", default=r"D:\Meteo_Arhiva"); q.add_argument("--restaurare", action="store_true"); q.add_argument("--fara-restaurare", action="store_true"); a = q.parse_args(a); proba = os.environ.get("COLECTOR_PROBA")
    try:
        x = a.litera.strip().strip('"'); x = x + ":\\" if re.fullmatch(r"[A-Za-z]", x) else x + "\\" if re.fullmatch(r"[A-Za-z]:", x) else x
        if x[:2].upper() == "E:" and not proba: raise Oprire(2, "Partitia E: nu se foloseste.")
        if not os.path.isdir(x): raise Oprire(2, "Nu gasesc discul %s. Conecteaza-l si incearca din nou." % x)
        s, d = disc_fizic(a.radacina), disc_fizic(x)
        if not proba and (s is None or d is None): raise Oprire(2, "Nu pot dovedi ca %s este alt disc fizic. Nu s-a copiat nimic." % x)
        if not proba and s == d: raise Oprire(2, "%s este pe ACELASI disc fizic ca arhiva (discul %d). O partitie nu este o a doua copie. Nu s-a copiat nimic." % (x, d[1]))
        dest = os.path.join(x, "Meteo_Arhiva_COPIE"); os.makedirs(dest, exist_ok=True); jur = os.path.join(a.radacina, "copie.jsonl")
        with c.Lacat(os.path.join(a.radacina, "copie.lacat")):
            def scrie(text, **m):
                y = json.dumps({"la": iso(acum()), "text": text, "disc_arhiva": s and s[1], "disc_copie": d and d[1], **m}, ensure_ascii=False) + "\n"
                for g in (jur, os.path.join(dest, "copie.jsonl")):
                    with open(g, "a", encoding="utf-8") as f: f.write(y); f.flush(); os.fsync(f.fileno())
                print(text)
            st, rau, A = copiaza(a.radacina, dest); N = sum(len(F) for _, F in A.values()); O = sum(o for _, F in A.values() for _, o, _ in F.values())
            scrie("COPIE pe %s, discul fizic %s (arhiva: discul %s): %d fisiere, %.2f GB in manifest; %s; probleme %d" % (x, d and d[1], s and s[1], N, O / 1e9, ", ".join("%s %s" % (k, v if k != "octeti" else "%.2f GB" % (v / 1e9)) for k, v in st.items() if k != "octeti") or "nimic nou", len(rau)), fel="copie", fisiere=N, octeti=O, stare=dict(st), probleme=rau[:50]); [print("  PROBLEMA:", y) for y in rau[:20]]
            try: are = any(json.loads(y).get("fel") == "restaurare" and json.loads(y).get("bun") for y in open(jur, encoding="utf-8"))
            except (OSError, ValueError): are = False
            if a.fara_restaurare or are and not a.restaurare: return 5 if rau else 0
            tot = O <= INTREG; liber = shutil.disk_usage(a.radacina).free
            if not proba and liber - min(O, INTREG) < 50e9: raise Oprire(4, "Pentru proba de restaurare nu raman 50 GB liberi pe disc. Copia este facuta.")
            u = os.path.join(os.path.dirname(os.path.abspath(a.radacina)), "Restaurare_proba_" + re.sub(r"\D", "", iso(acum()))); os.makedirs(u); print("Restaurez din copie in", u); n, oc, er, dec, dr = restaureaza(dest, u, tot); bun = not er and not dr and n > 0
            scrie("RESTAURARE %s din copie in %s: %d fisiere, %.2f GB; SHA-256 bune %d, gresite %d; decodate %d, gresite %d. REZULTAT: %s" % ("INTREAGA" if tot else "de proba, esantion", u, n, oc / 1e9, n - len(er), len(er), dec + len(dr), len(dr), "BUN" if bun else "GRESIT"), fel="restaurare", bun=bun, intreaga=tot, fisiere=n, octeti=oc, sha_gresite=er[:50], decodate=dec, decodare_gresita=dr[:50]); return 0 if bun and not rau else 5
    except Oprire as e: print(e); return e.cod


if __name__ == "__main__": sys.exit(main())
