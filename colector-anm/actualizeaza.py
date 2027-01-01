"""Gaseste dosarul din care pornesc sarcinile programate si pune acolo programul nou. Nu atinge arhiva si nu schimba sarcinile. Il porneste ACTUALIZEAZA.cmd. Fara PowerShell: pe unele laptopuri este oprit fara niciun mesaj."""
import datetime as dt, html, os, re, shutil, subprocess, sys, tempfile, time
AICI = os.path.dirname(os.path.abspath(__file__)); SARCINI = ("Colector ANM Open Data", "Colector radar si prognoze"); OBISNUIT = r"D:\colector-anm"
FIS = ("colector_anm.py", "colector_radar.py", "masuri.py", "copie.py", "programeaza.py", "verifica_actualizarea.py", "surse.json", "versiuni.json", "masoara_compresia.py", "pregateste.cmd", "PORNESTE_COLECTOR.cmd", "PORNESTE_RADAR.cmd", "PROGRAMEAZA.cmd", "OPRESTE.cmd", "VEZI_RAPORT.cmd", "COPIE.cmd", "PROGRAMEAZA_COPIA.cmd", "CITESTE.txt")
octeti = lambda f: open(f, "rb").read()


def xml(n):
    """definitia sarcinii, sau None daca nu exista ori nu se poate citi"""
    try: r = subprocess.run(["schtasks", "/Query", "/TN", n, "/XML"], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e: print("  schtasks nu raspunde:", type(e).__name__); return None
    b = r.stdout; return (b.decode("utf-16", "replace") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.replace(b"\0", b"").decode("mbcs" if os.name == "nt" else "utf-8", "replace")) if r.returncode == 0 and b else None


def dosar(x):
    """dosarul programului din argumentele sarcinii"""
    m = x and re.search(r"<Arguments>(.*?)</Arguments>", x, re.S); a = html.unescape(m[1]).strip() if m else ""; q = re.match(r'"([^"]+)"', a) or re.match(r"(\S+)", a)
    return os.path.dirname(q[1]) if q and q[1].lower().endswith(".py") else None


def pana_la_pornire(x, t):
    """(secunde pana la urmatoarea pornire, secunde de la ultima) dupa ora de inceput si interval"""
    a, p = re.search(r"<StartBoundary>(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", x), re.search(r"<Interval>PT(?:(\d+)H)?(?:(\d+)M)?</Interval>", x)
    if not a or not p: return 1e9, 1e9
    s = 3600 * int(p[1] or 0) + 60 * int(p[2] or 0); d = (t - dt.datetime.fromisoformat(a[1])).total_seconds(); return (s - d % s, d % s) if s else (1e9, 1e9)


def muta(a, b):
    for k in range(8):
        try: return os.replace(a, b)
        except PermissionError:
            if k == 7: raise
            time.sleep(.5 * (k + 1))


def schimba(d, v):
    """copiaza alaturi, apoi muta; la eroare pune la loc programul vechi"""
    os.makedirs(v)
    for f in FIS:
        if os.path.isfile(os.path.join(d, f)): shutil.copy2(os.path.join(d, f), v)
    try:
        for f in FIS: shutil.copyfile(os.path.join(AICI, f), os.path.join(d, f + ".nou"))
        for f in FIS: muta(os.path.join(d, f + ".nou"), os.path.join(d, f))
        rau = [f for f in FIS if octeti(os.path.join(AICI, f)) != octeti(os.path.join(d, f))]
        if rau: raise OSError("nu s-au copiat corect: " + ", ".join(rau))
    except OSError:
        for f in os.listdir(v): shutil.copyfile(os.path.join(v, f), os.path.join(d, f))
        raise


def main():
    sys.stdout.reconfigure(line_buffering=True, errors="replace"); lip = [f for f in FIS if not os.path.isfile(os.path.join(AICI, f))]
    if lip: print("Lipsesc din dosarul nou: %s. Dezarhiveaza din nou. Nu s-a schimbat nimic." % ", ".join(lip)); return 9
    X = {n: xml(n) for n in SARCINI}; D = {os.path.normcase(os.path.normpath(d)): d for d in map(dosar, X.values()) if d}
    for n in SARCINI: print("  %s: %s" % (n, dosar(X[n]) or "nu se poate citi sau nu exista"))
    if not D and os.path.isfile(os.path.join(OBISNUIT, "colector_anm.py")): D = {OBISNUIT: OBISNUIT}; print("  Folosesc dosarul obisnuit,", OBISNUIT)
    d = next(iter(D.values())) if len(D) == 1 else None
    if not d or not os.path.isfile(os.path.join(d, "colector_anm.py")): print("Nu gasesc un singur dosar al colectorului (gasite: %s). Nu s-a schimbat nimic. Trimite o poza." % (", ".join(D.values()) or "niciunul")); return 2
    print("Colectorul este instalat in:", d); t = os.environ.get("COLECTOR_DOSAR_TXT")
    if t: open(t, "w", encoding="mbcs" if os.name == "nt" else "utf-8").write(d + "\n")
    if os.path.realpath(d) == os.path.realpath(AICI): print("Ai dezarhivat chiar peste colector: programul este deja la locul lui."); return 0
    py = os.path.join(d, "mediu", "Scripts", "python.exe"); stare = os.path.join(tempfile.gettempdir(), "colector_inainte.json"); are = os.path.isfile(py)
    if are:
        print("Notez starea arhivei dinainte...")
        if subprocess.run([py, os.path.join(AICI, "verifica_actualizarea.py"), "inainte", stare]).returncode: print("Arhiva nu s-a putut citi. Nu s-a schimbat nimic. Trimite o poza."); return 5
    for _ in range(12):                                      # fisierele se schimba numai cand nicio sarcina nu porneste chiar atunci; una care lucreaza deja are programul vechi in memorie
        if not any(x and (pana_la_pornire(x, dt.datetime.now())[0] < 20 or pana_la_pornire(x, dt.datetime.now())[1] < 10) for x in X.values()): break
        time.sleep(5)
    v = os.path.join(d, "varianta_veche_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S"))
    try: schimba(d, v)
    except OSError as e: print("Schimbarea nu a reusit: %s. Programul vechi este pus la loc. Trimite o poza." % e); return 5
    print("Varianta veche este pastrata in: %s (%d fisiere)" % (v, len(os.listdir(v)))); print("ACTUALIZAT: %d fisiere verificate. Datele si sarcinile programate au ramas neatinse." % len(FIS))
    if are:
        print("Recitesc toata arhiva; poate dura cateva minute. Colectarea merge mai departe.")
        if subprocess.run([py, os.path.join(d, "verifica_actualizarea.py"), "dupa", stare, "--veche", v]).returncode: print("Arhiva are fisiere cu probleme. Trimite o poza.")
    if not t: subprocess.run('""%s""' % os.path.join(d, "VEZI_RAPORT.cmd"), shell=True); print("\nGATA. Colectorul lucreaza singur mai departe, din acelasi dosar.")
    return 0


if __name__ == "__main__": sys.exit(main())
