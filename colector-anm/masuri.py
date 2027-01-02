"""Masuratorile cerute de proprietar la 31.12.2026: memoria de varf a fiecarei porniri, pragurile 70 / 85 / 95 % din limita, volumul pe zi si pe sursa, intreruperile si completitudinea fata de ce trebuia sa existe.
   python masuri.py [--radacina D:\\Meteo_Arhiva]   scrie DOVEZI_AUDIT.txt si DOVEZI_AUDIT.zip (rapoartele, jurnalele si manifestele). Nu sterge si nu modifica nicio data meteorologica."""
import argparse, collections, csv, ctypes, datetime as dt, hashlib, json, os, shutil, subprocess, sys, time, zipfile
import colector_anm as c
from colector_anm import UTC, acum, iso
PRAGURI = (70, 85, 95); LIBER_AVERTIZARE = 60e9; T0 = time.monotonic()
DOSARE = (("ANM", "ANM_OpenData_2027"), ("PROGNOZE", "Prognoze_Operationale_2027"), ("RADAR", "Radar_Polarimetric_2027"))
la = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00")); cheie = lambda k: dt.datetime.strptime(k, "%Y%m%d%H%M").replace(tzinfo=UTC)


def ram_mb():
    """memoria de varf a acestui proces, MB; None daca nu se poate masura (nu se inventeaza)"""
    try:
        if os.name != "nt": import resource; return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
        class P(ctypes.Structure): _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "a", "b", "d", "e", "PagefileUsage", "PeakPagefileUsage")]
        p = P(); p.cb = ctypes.sizeof(p); k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; f = k.K32GetProcessMemoryInfo; f.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        return round(p.PeakWorkingSetSize / 1048576, 1) if f(k.GetCurrentProcess(), ctypes.byref(p), p.cb) else None
    except Exception: return None


def pornit_la():
    """cand a pornit sistemul, UTC, la minut: doua valori diferite = laptopul a fost repornit"""
    try:
        if os.name == "nt": f = ctypes.WinDLL("kernel32").GetTickCount64; f.restype = ctypes.c_ulonglong; s = f() / 1000
        else: s = float(open("/proc/uptime").read().split()[0])
        return iso(acum() - dt.timedelta(seconds=s))
    except Exception: return None


PROGRAME = ("colector_anm.py", "colector_radar.py", "masuri.py", "copie.py", "programeaza.py", "verifica_actualizarea.py", "surse.json")


def amprenta(d=None):
    """versiunea = SHA-256 peste fisierele programului, cu sfarsitul de rand uniformizat; aceeasi pe Windows si in git. Ce scrie aici este ce se afla pe disc, nu o eticheta"""
    h = hashlib.sha256()
    for n in PROGRAME:
        try: b = open(os.path.join(d or c.AICI, n), "rb").read().replace(b"\r\n", b"\n")
        except OSError: continue
        h.update(("%s %d\n" % (n, len(b))).encode() + b)
    return h.hexdigest()[:12]


def nume_versiune(a):
    try: return "%s = %s" % (a, json.load(open(os.path.join(c.AICI, "versiuni.json"), encoding="utf-8")).get(a, "NECUNOSCUTA: programul a fost modificat"))
    except (OSError, ValueError): return "%s (lipseste versiuni.json)" % a


def sarcina(n):
    """starea unei sarcini, cum o vede Windows acum; None daca nu exista. Coloanele se iau dupa pozitie, deci nu conteaza limba sistemului"""
    try: r = subprocess.run(["schtasks", "/Query", "/TN", n, "/FO", "CSV", "/V", "/NH"], capture_output=True, text=True, errors="replace", timeout=60, creationflags=0x08000000)
    except Exception as e: return "nu s-a putut citi: " + type(e).__name__
    X = [x for x in csv.reader(r.stdout.splitlines()) if len(x) > 8]
    return "%s; ultima pornire %s, rezultat %s; urmatoarea %s (ora locala); %s" % (X[0][3], X[0][5], X[0][6], X[0][2], X[0][8]) if r.returncode == 0 and X else None if r.returncode else "nu s-a putut citi"


def sarcini(): return ["  %s: %s" % (n, sarcina(n) or "NU EXISTA") for n in ("Colector ANM Open Data", "Colector radar si prognoze", "Copie zilnica colector")] if os.name == "nt" else []


def inceput(ar, program): ar.noteaza(fel="inceput", program=program, versiune=amprenta(), sistem_pornit=pornit_la())
def sfarsit(ar, program, cod): ar.noteaza(fel="masura", program=program, cod=cod, ram_varf_mb=ram_mb(), durata_s=round(time.monotonic() - T0))


def praguri(ar, nume):
    """textele avertizarilor NOI. Fiecare prag se anunta o data pentru o limita data; se noteaza in manifest"""
    N = []; p = 100 * ar.folosit / ar.buget; vechi = {m["prag"] for m in ar.M if m["fel"] == "prag" and m["buget"] == ar.buget}
    nou = [x for x in PRAGURI if p >= x and x not in vechi]
    for x in nou: ar.noteaza(fel="prag", prag=x, buget=ar.buget, folosit=ar.folosit)
    if nou: N.append("%s: %.1f %% din limita de %.0f GB este ocupata (pragul de %d %%). Nimic nu se sterge; la 100 %% colectarea se opreste." % (nume, p, ar.buget / 1e9, nou[-1]))
    f = shutil.disk_usage(ar.parinte()).free; zi = iso(acum())[:10]
    if f < max(LIBER_AVERTIZARE, ar.liber + 10e9) and not any(m["fel"] == "disc aproape plin" and m["la"][:10] == zi for m in ar.M): ar.noteaza(fel="disc aproape plin", liber=f); N.append("%s: pe disc mai sunt %.1f GB liberi; la %.0f GB colectarea se opreste." % (nume, f / 1e9, ar.liber / 1e9))
    s = [m for m in ar.M if m["fel"] == "arhivat" and m.get("verificat_cu") == "structura" and m["la"][:10] == zi]
    if s and not os.environ.get("COLECTOR_PROBA") and not any(m["fel"] == "validare degradata" and m["la"][:10] == zi for m in ar.M): ar.noteaza(fel="validare degradata", fisiere=len(s)); N.append("%s: VALIDARE DEGRADATA. Lipseste ecCodes sau h5py; %d fisiere de azi au numai structura verificata." % (nume, len(s)))
    return N


def anunta(ar, N):
    """fereastra pe ecran, cel mult 5 minute, si ALERTA.txt in dosarul rapoartelor. O alerta nereusita nu opreste colectarea"""
    if not N: return
    try:
        with open(ar.p("rapoarte", "ALERTA.txt"), "a", encoding="utf-8") as f: [f.write("%s %s\n" % (iso(acum()), x)) for x in N]
    except OSError as e: print("ALERTA.txt nu s-a scris:", e)
    for x in N: print("AVERTIZARE:", x)
    if os.name == "nt" and not os.environ.get("COLECTOR_FARA_PAUZA"):
        try: ctypes.WinDLL("user32").MessageBoxTimeoutW(None, "\n\n".join(N), "Colectorul NOWCAST 2027", 0x30 | 0x40000, 0, 300000)
        except Exception as e: print("fereastra nu s-a putut arata:", type(e).__name__)


def citeste(d):
    """manifestul, numai citit; ultima linie taiata nu se foloseste"""
    L = []
    try: X = open(os.path.join(d, "manifest.jsonl"), "rb").read().split(b"\n")
    except OSError: return L
    for x in X:
        try: x.strip() and L.append(json.loads(x))
        except ValueError: pass
    return L


def pe_zi(M, sursa, n=8):
    """(zilele primirii, {sursa: {zi: [fisiere, octeti]}})"""
    T = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for m in M:
        if m["fel"] == "arhivat": x = T[sursa(m)][m["la"][:10]]; x[0] += 1; x[1] += m["octeti"]
    return sorted({z for q in T.values() for z in q})[-n:], T


def intreruperi(M, program, pas, t=None):
    """perioadele fara nicio pornire mai lungi de un pas si jumatate: (de la, pana la, minute, sistemul a fost repornit?, codul primei porniri de dupa)"""
    A = [(la(m["la"]), m.get("sistem_pornit")) for m in M if m["fel"] == "inceput" and m["program"] == program]; S = [(la(m["la"]), m.get("cod")) for m in M if m["fel"] == "masura" and m["program"] == program]; L = []
    for (a, pa), (b, pb) in zip(A, A[1:]):
        if (b - a).total_seconds() > 90 * pas:
            f = [x for x in S if a <= x[0] <= b]; u = f[-1][0] if f else a
            if (b - u).total_seconds() > 90 * pas: L.append((u, b, round((b - u).total_seconds() / 60), None if not pa or not pb else abs((la(pb) - la(pa)).total_seconds()) > 180, next((k for x, k in S if x >= b), None)))
    t = t or acum()
    if A and (t - A[-1][0]).total_seconds() > 90 * pas and not any(x >= A[-1][0] for x, _ in S): L.append((A[-1][0], t, round((t - A[-1][0]).total_seconds() / 60), None, "in curs sau intrerupta"))
    return A, S, L


def modele_asteptate(M, S, t):
    """ALARO-4: o rulare pe zi, 00 UTC, de la prima arhivata; la celelalte modele programul ANM nu este cunoscut, deci se compara numai cu lista serverului"""
    L = []; q = S["modele"]["alaro4"]; n = q["pana_la"] + 1; H = collections.defaultdict(set)
    for m in M:
        if m["fel"] == "arhivat" and m["model"] == "alaro4" and m.get("rulare"): H[m["rulare"][:13]].add(m["termen_h"])
    P = [m for m in M if m["fel"] == "pornire"]; sv = next((m["pe_server_pana_la"].get("alaro4") for m in reversed(P) if m.get("pe_server_pana_la")), None)
    L.append("  alaro4: FILTRAT +0 ... +%d h, din +0 ... +%s h pe server; termenele de mai tarziu nu se arhiveaza si nu sunt 'lipsa'" % (n - 1, "%g" % sv if sv else "(necunoscut inca)"))
    if H:
        z = la(min(H) + ":00:00Z")
        while z <= t:
            k = len(H.get(iso(z)[:13], ())); L.append("  alaro4 %s: asteptate %d, arhivate %d, lipsa %d%s" % (iso(z)[:13], n, k, n - k, "" if k >= n else " (inca in termen: ANM o scrie la +12 ... +13 h)" if t < z + dt.timedelta(hours=15) else " INCOMPLETA")); z += dt.timedelta(days=1)
    if P:
        L.append("  lista serverului la ultima pornire, %s:" % P[-1]["la"])
        for k, v in sorted(P[-1]["modele"].items()):
            bun = sum(v.get(x, 0) for x in ("neschimbat", "nou", "duplicat", "revizie")); rau = {x: y for x, y in v.items() if x not in ("neschimbat", "nou", "duplicat", "revizie", "in afara selectiei", "fisiere pe server")}
            L.append("    %-14s selectate %d, pastrate %d, nepastrate %d%s; in afara selectiei %d" % (k, bun + sum(rau.values()), bun, sum(rau.values()), " (%s)" % ", ".join("%s %d" % x for x in rau.items()) if rau else "", v.get("in afara selectiei", 0)))
    return L


def emiteri_asteptate(M, t):
    A = sorted({m["cheie"] for m in M if m["fel"] == "emitere"})
    if not A: return ["  nicio emitere pastrata"]
    K = []; k = cheie(A[0])
    while k < t - dt.timedelta(minutes=45): K.append(k.strftime("%Y%m%d%H%M")); k += dt.timedelta(minutes=30)
    lip = [x for x in K if x not in set(A)]; Z = sorted({x[:8] for x in K})
    return ["  de la %s UTC: asteptate %d, pastrate %d, pierdute %d" % (cheie(A[0]).strftime("%d.%m %H:%M"), len(K), len(K) - len(lip), len(lip))] + ["    %s: %d din %d%s" % (z, sum(x[:8] == z for x in K) - sum(x[:8] == z for x in lip), sum(x[:8] == z for x in K), "; lipsesc " + ", ".join(x[8:] for x in lip if x[:8] == z) if any(x[:8] == z for x in lip) else "") for z in Z[-8:]]


CAT = ("arhivate", "omise intentionat", "cerute, nepastrate", "numai imagine la furnizor", "iesite de pe server", "inca de luat")


def scanarile(m):
    """fiecare dintre cele 12 scanari ale unei ore intra intr-o singura categorie"""
    im, ne, lip = set(m.get("fara_volum_la_sursa", ())), set(m["scanari_nemasurate"]), {x.rstrip("!") for x in m["lipsa"]}; K = collections.Counter()
    for q in ("%02d" % (5 * k) for k in range(12)): K[CAT[3] if q in im else CAT[0] if q in ne and m["mod"] != "nimic" and q + "dBZ" not in lip else (CAT[4] if m["stare"] == "incomplet definitiv" else CAT[5]) if q in ne else CAT[1] if m["mod"] == "nimic" else CAT[2] if q + "dBZ" in lip else CAT[0]] += 1
    return K


def radar_asteptat(M, t):
    O = {(m["radar"], m["ora"]): m for m in M if m["fel"] == "stare"}; V = {(m["radar"], m["ora"]) for m in M if m["fel"] == "ora"} - set(O); S = collections.Counter()
    L = ["  scanari = 12 pe ora si radar. asteptate = suma celorlalte sase. masurate = volum descarcat si citit = arhivate + omise + cerute, nepastrate", "  omise intentionat = masurate, dar triajul nu a cerut pastrarea lor. iesite de pe server = furnizorul nu le mai avea cand au fost cautate", "  zi        radar | asteptate | masurate | arhivate | omise intentionat | cerute, nepastrate | numai imagine la furnizor | iesite de pe server | inca de luat | fisiere: cerute, pastrate"]
    for z in sorted({h[:8] for _, h in O})[-8:]:
        for r in ("BAR", "MED", "BUC", "BOB"):
            x = {h: m for (q, h), m in O.items() if q == r and h[:8] == z}; prima = min((h for q, h in O if q == r), default=None); n = min(24, max(0, int((t - cheie(z + "0000")).total_seconds() / 3600 - 1 / 6))); K = collections.Counter()
            for h in {"%s%02d" % (z, k) for k in range(n)} | set(x): K.update(scanarile(x[h]) if h in x else {CAT[4] if prima and h < prima else CAT[5]: 12})
            a = sum(m["asteptate"] for m in x.values()); l = sum(len(m["lipsa"]) for m in x.values()); K["asteptate"] = sum(K.values()); K["masurate"] = sum(K[k] for k in CAT[:3]); K["f"] = a; K["p"] = a - l; S.update(K)
            L.append("  %s  %s   | %s | %d, %d" % (z, r, " | ".join(str(K[k]) for k in ("asteptate", "masurate") + CAT), a, a - l))
    if S: L.append("  TOTAL            | %s | %d, %d" % (" | ".join(str(S[k]) for k in ("asteptate", "masurate") + CAT), S["f"], S["p"]))
    if V: L.append("  ore examinate NUMAI de versiunea veche (doua scanari pe ora) si neverificate de cea noua: %d. Pentru ele nu se poate spune ca nu lipseste nimic" % len(V))
    return L


def jsonl(f):
    try: return [json.loads(x) for x in open(f, encoding="utf-8") if x.strip()]
    except (OSError, ValueError): return []


def actualizari(rad, X):
    """fiecare actualizare: arhiva recitita dupa ea si cat timp a trecut intre ultima pornire dinainte si prima de dupa"""
    L = []
    for m in jsonl(os.path.join(rad, "actualizari.jsonl"))[-3:]:
        L.append("  ACTUALIZARE %s: %s -> %s; arhiva recitita: %d fisiere, %.2f GB, probleme %d" % (m["la"], m["din"], m["in"], m["fisiere"], m["octeti"] / 1e9, len(m["probleme"])))
        for n, p, fel in (("ANM", "anm", ("pornire", "inceput", "masura")), ("PROGNOZE", "radar", ("emitere", "inceput", "masura"))):
            a = [x["la"] for x in X[n] if x["fel"] in fel and x["la"] <= m["inainte_la"]]; b = [x["la"] for x in X[n] if x["fel"] == "inceput" and x["la"] > m["inainte_la"] and x.get("versiune") == m["in"]]
            L.append("    %s: ultimul semn al colectarii dinainte %s; prima pornire a versiunii noi %s%s" % (p, a[-1] if a else "-", b[0] if b else "INCA NU", "; %d min intre ele" % round((la(b[0]) - la(a[-1])).total_seconds() / 60) if a and b else ""))
    return L


def dovezi(rad, t=None):
    t = t or acum(); X = {n: citeste(os.path.join(rad, d)) for n, d in DOSARE}; S = json.load(open(os.path.join(c.AICI, "surse.json"), encoding="utf-8")); L = ["DOVEZI PENTRU AUDIT, scrise la %s" % iso(t), "Dosar: " + rad]
    try: L.append("Liber pe disc: %.1f GB; rezerva obligatorie 50 GB" % (shutil.disk_usage(rad).free / 1e9))
    except OSError: pass
    L += ["", "0. PROGRAMUL", "  instalat in %s: %s" % (c.AICI, nume_versiune(amprenta()))]
    for n, p in (("ANM", "anm"), ("PROGNOZE", "radar")):
        P = [m for m in X[n] if m["fel"] == "inceput" and m["program"] == p]; K = collections.Counter(m.get("versiune", "dinainte de insemnarea versiunii") for m in P); L.append("  %s, versiunile care au pornit cu adevarat: %s; ultima pornire %s cu %s" % (p, ", ".join("%s de %d ori" % x for x in K.items()), P[-1]["la"], P[-1].get("versiune", "?")) if P else "  %s: versiunea noua nu a pornit inca" % p)
    L += sarcini() + actualizari(rad, X)
    L += ["", "1. VOLUMUL PRIMIT PE ZI (UTC), pe sursa: fisiere / GB"]
    for n, f in (("ANM", lambda m: m["model"]), ("PROGNOZE", lambda m: "prognoza 0-8 h"), ("RADAR", lambda m: "radar " + m["url"][:3])):
        Z, T = pe_zi(X[n], f)
        if Z: L.append("  %-16s %s" % (n, "  ".join(z[5:].rjust(11) for z in Z)))
        for k in sorted(T): L.append("  %-16s %s" % (k, "  ".join(("%d / %.3f" % (T[k][z][0], T[k][z][1] / 1e9) if z in T[k] else "-").rjust(11) for z in Z)))
        if Z: a, b = la(Z[0] + "T00:00:00Z"), t; L.append("  zile cu masuratori: %d; cerute 7: %s" % (len({m["la"][:10] for m in X[n] if m["fel"] == "arhivat"}), "DA" if len({m["la"][:10] for m in X[n] if m["fel"] == "arhivat"}) >= 7 else "INCA NU"))
    L += ["", "2. MEMORIA DE VARF SI PORNIRILE"]
    for n, p, pas in (("ANM", "anm", 30), ("PROGNOZE", "radar", 15)):
        A, D, I = intreruperi(X[n], p, pas, t); R = [m["ram_varf_mb"] for m in X[n] if m["fel"] == "masura" and m["program"] == p and m.get("ram_varf_mb")]; ore = (la(X[n][-1]["la"]) - A[0][0]).total_seconds() / 3600 if A else 0
        if not A: L.append("  %s: nicio masuratoare inca (versiunea noua nu a pornit)" % p); continue
        L.append("  %s: porniri %d, incheiate %d, in %.1f ore; RAM de varf: %s; monitorizarea de 24 h: %s" % (p, len(A), len(D), ore, "median %.0f MB, maxim %.0f MB" % (sorted(R)[len(R) // 2], max(R)) if R else "NEMASURATA", "INCHEIATA" if ore >= 24 and R else "INCA NU"))
        L += ["    intrerupere %s - %s, %d min; laptop repornit: %s; codul pornirii de dupa: %s" % (iso(a)[5:16], iso(b)[5:16], m, {True: "da", False: "nu", None: "necunoscut"}[r], k) for a, b, m, r, k in I[-12:]] or ["    nicio intrerupere mai lunga de %d minute" % (1.5 * pas)]
        e = sum(m.get("erori", 0) for m in X[n] if m["fel"] == "pornire"); e and L.append("    erori de retea, reluate: %d" % e)
    L += ["", "3. COMPLETITUDINEA FATA DE CE TREBUIA SA EXISTE", " Modele ANM"] + modele_asteptate(X["ANM"], S, t) + [" Prognoza operationala, la fiecare :00 si :30"] + emiteri_asteptate(X["PROGNOZE"], t) + [" Radar"] + radar_asteptat(X["RADAR"], t)
    L += ["", "4. PRAGURI ANUNTATE: " + ("; ".join("%s %d %% la %s" % (n, m["prag"], m["la"]) for n in X for m in X[n] if m["fel"] == "prag") or "niciunul"), "5. A DOUA COPIE"]
    C = jsonl(os.path.join(rad, "copie.jsonl")); K = [m for m in C if m["fel"] == "copie"]; R = [m for m in C if m["fel"] == "restaurare"]
    if K and "verificate" in K[-1]: k = K[-1]; L.append("  ultima copie %s: %d din %d fisiere au SHA-256 recitit de pe discul copiei; cea mai veche recitire: %s; probleme %d; liber pe discul copiei %.1f GB; pornita: %s" % (k["la"], k["verificate"], k["fisiere"], k["cea_mai_veche"], len(k["probleme"]), k["liber"] / 1e9, "automat" if k["automat"] else "de mana"))
    if R: r = R[-1]; L.append("  ultima restaurare %s: %s, %d fisiere, SHA-256 gresite %d, decodate %d: %s" % (r["la"], "INTREAGA" if r["intreaga"] else "ESANTION", r["fisiere"], len(r["sha_gresite"]), r["decodate"], r.get("rezultat") or ("BUNA" if r["bun"] else "GRESITA") + ", dupa regulile vechi"))
    for m in [m for m in C if m["fel"] == "verificare"][-1:]: L.append("  T2-7: %s; restaurare: %s" % (m["rezultat"], next((x["rezultat"] for x in reversed(R) if x.get("rezultat") == "PASS_RESTORE_FULL"), "fara PASS_RESTORE_FULL")))
    L += ["  %s: %s" % (m["la"], m["text"]) for m in C[-8:]] or ["  NU EXISTA. T2-7 ramane deschis."]
    return "\n".join(L) + "\n"


def main(a=None):
    q = argparse.ArgumentParser(); q.add_argument("--radacina", default=r"D:\Meteo_Arhiva"); a = q.parse_args(a); T = dovezi(a.radacina); print(T); f = os.path.join(a.radacina, "DOVEZI_AUDIT.txt"); open(f, "w", encoding="utf-8").write(T); z = os.path.join(a.radacina, "DOVEZI_AUDIT.zip")
    with zipfile.ZipFile(z + ".tmp", "w", zipfile.ZIP_DEFLATED) as Z:
        Z.write(f, "DOVEZI_AUDIT.txt")
        for _, d in DOSARE:
            for g in [os.path.join(a.radacina, d, "manifest.jsonl")] + ([os.path.join(a.radacina, d, "rapoarte", x) for x in sorted(os.listdir(os.path.join(a.radacina, d, "rapoarte")))[-12:]] if os.path.isdir(os.path.join(a.radacina, d, "rapoarte")) else []):
                if os.path.isfile(g): Z.writestr(os.path.relpath(g, a.radacina).replace("\\", "/"), open(g, "rb").read())
        [Z.write(os.path.join(a.radacina, g), g) for g in ("copie.jsonl", "actualizari.jsonl") if os.path.isfile(os.path.join(a.radacina, g))]
    os.replace(z + ".tmp", z); print("Trimite fisierul:", z, "(%.1f MB)" % (os.path.getsize(z) / 1e6)); return 0


if __name__ == "__main__": sys.exit(main())
