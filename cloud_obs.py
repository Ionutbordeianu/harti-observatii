"""Rularea în cloud (GitHub Actions), în două fluxuri independente:
   radar:   preia ultimul set complet de produse, calculează radarul și publică toate paginile, în afară de observații;
   drumuri: stațiile și drumurile, predate imediat ca set (schimb.py), ca să nu aștepte etapele de mai jos;
   produse: inundațiile, evaluarea, observațiile ANM și instabilitatea. Observațiile se publică
            imediat (doar data/, index.html și portal.html); restul se predă ca set complet (schimb.py), publicat de
            următoarea rulare a radarului.
   Astfel o etapă lentă nu mai ține radarul pe loc."""
import io, os, re, subprocess, sys, tarfile, time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
from publicare import verifica_sursa
verifica_sursa()                                                 # înainte de a scrie tokenul sau de a calcula ceva
repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
with open("github.txt", "w", encoding="utf-8") as fh:            # doar în mașina rulării, nu se publică
    fh.write("repo=%s\ntoken=%s\n" % (repo, token))
os.environ["HARTI_CLOUD"] = "1"


def log(msg):
    print(datetime.now(timezone.utc).strftime("%H:%M:%S"), msg, flush=True)


if not os.path.exists("_stare_ok.txt"):
    url = "https://x-access-token:%s@github.com/%s.git" % (token, repo)
    if subprocess.call(["git", "clone", "-q", "--depth", "1", "-b", "stare-initiala", url, "_stare"]) != 0:
        log("ramura stare-initiala lipsește: nu rulez și nu public nimic până nu e urcată")
        sys.exit(1)
    parts = sorted(f for f in os.listdir("_stare") if f.startswith("stare.tar.gz"))
    buf = b"".join(open(os.path.join("_stare", f), "rb").read() for f in parts)
    with tarfile.open(fileobj=io.BytesIO(buf), mode="r:gz") as tf:
        tf.extractall(HERE, filter="data")
    open("_stare_ok.txt", "w").write(datetime.now(timezone.utc).isoformat())
    log("starea inițială refăcută din ramura stare-initiala (%d părți)" % len(parts))

# memoria rulărilor (actions/cache) restaurează tot dosarul radar/ PESTE codul descărcat: fișierele din radar/ care fac parte
# din cod (ex. harta_ro.js, localitățile și județele) se readuc la versiunea din git; cele generate (neurmărite) rămân
if subprocess.call(["git", "checkout", "HEAD", "--", "radar"]) != 0:
    log("radar/: fișierele din cod nu au putut fi readuse la versiunea din git")

# memoria rulărilor trebuie să rămână mică: câmpurile de model descărcate (se pot lua din nou) mai vechi de 36 h se șterg
_lim = time.time() - 36 * 3600
for _n in os.listdir("radar_cache") if os.path.isdir("radar_cache") else []:
    if _n.startswith(("nwpd_", "nwp_")):
        _p = os.path.join("radar_cache", _n)
        try:
            if os.path.getmtime(_p) < _lim:
                os.remove(_p)
        except OSError:
            pass

# cu 15 s înainte de limită, etapa scrie în jurnal unde a rămas fiecare fir (faulthandler); altfel blocajul din
# 31.12.2026 (drumuri.py, 480 s, rularea 52932685710) nu se poate explica. Nu schimbă calculul și nici limita.
RUN = ("import faulthandler, sys, runpy; faulthandler.dump_traceback_later(%d); import cloud_patch; "
       "sys.argv = %r; runpy.run_path(sys.argv[0], run_name='__main__')")


def varf_mb(pid):
    """memoria de vârf a procesului, MB, din /proc (numai Linux); None dacă nu se poate citi"""
    try:
        with open("/proc/%d/status" % pid) as fh:
            return next(int(x.split()[1]) // 1024 for x in fh if x.startswith("VmHWM:"))
    except (OSError, StopIteration, ValueError):
        return None


erori = []
def run(name, limit_s, *args):
    t0 = time.time()
    p = subprocess.Popen([sys.executable, "-c", RUN % (max(limit_s - 15, 1), [name, *args])])
    varf = None
    try:
        while True:
            varf = varf_mb(p.pid) or varf
            try:
                r = p.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                if time.time() - t0 >= limit_s:
                    p.kill()
                    p.wait()
                    r = -9
                    log("%s: oprit după %d s" % (name, limit_s))
                    break
    except BaseException:                            # rularea anulată nu lasă procesul în urmă (ca subprocess.call)
        p.kill()
        raise
    log("%s: gata în %.0f s (cod %d), memorie de vârf %s" % (name, time.time() - t0, r, "%d MB" % varf if varf else "nemăsurată"))
    if r != 0:
        erori.append(name)
    return r


def due(mark, minutes):
    try:
        return time.time() - float(open(mark).read()) >= minutes * 60
    except Exception:
        return True


from schimb import apply_products, stage

mode = sys.argv[1]
if mode not in ("radar", "drumuri", "produse"):
    raise SystemExit("Mod necunoscut")
if apply_products(HERE):
    log("Am preluat ultimul set complet de produse.")
if mode == "radar":
    os.environ["RADAR_SEPARAT"] = "1"
    if os.path.exists("_obs_cerere.txt"):
        os.remove("_obs_cerere.txt")  # cererile noi se gestionează în procesul de produse
    vechi = os.path.join("radar", "galati.js")         # rămas din 18.12.2026; nicio pagină nu îl mai citește
    if os.path.exists(vechi):
        os.remove(vechi)
    # avertizările (CAP) se citesc în paralel, ca radarul să nu le aștepte
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as pool:
        alert = pool.submit(run, "avertizari.py", 90) if os.path.exists("avertizari.py") else None
        radar_rc = run("radar_galati.py", 9 * 60, "--publica")
        if alert:
            alert.result()
    if erori:
        log("Etape nereușite: " + ", ".join(erori))
    raise SystemExit(int(bool(radar_rc)))

if mode == "drumuri":
    # Copie privată a ultimelor observații radar finalizate.
    import cloud_patch
    from radar_galati import refresh_stations
    refresh_stations(datetime.now(timezone.utc))
    if os.path.exists("wis2.py"):                    # numai aici și la observații: radarul nu așteaptă WIS2
        import wis2
        wis2.incearca()
    # 1. drumurile
    if os.path.exists("drumuri.py") and due("_ultima_drum.txt", 14):
        if run("drumuri.py", 8 * 60) == 0:
            open("_ultima_drum.txt", "w").write(str(time.time()))
    # 1a. drumurile pe toată țara (celule de 2 km, la 30 de minute; prima dată se descarcă și se citește rețeaua de drumuri
    #     a României din OpenStreetMap, iar harta apare la rularea următoare; starea stă în drumuri_date/tara)
    _mt = os.path.join("drumuri_date", "tara", "_ultima.txt")
    # 22.12.2026: și imediat ce harta Galațiului are o oră nouă de la stații; altfel cele două hărți arătau analize diferite
    # și zona Galați se vedea ca un cerc pe harta țării
    def _ora_analizei(p):
        try:
            return re.search(r'"an": *"([^"]+)"', open(p, encoding="utf-8").read()).group(1)
        except (OSError, AttributeError):
            return ""
    _ag = _ora_analizei(os.path.join("drumuri", "index.js"))
    _at = _ora_analizei(os.path.join("drumuri_date", "tara", "pagina", "index.js"))
    if os.path.exists("drumuri.py") and (due(_mt, 30) or _ag > _at):
        os.environ["DRUM_ZONA"] = "tara"
        try:
            r_t = run("drumuri.py", 9 * 60)
        finally:
            os.environ.pop("DRUM_ZONA", None)
        if r_t == 0:
            os.makedirs(os.path.dirname(_mt), exist_ok=True)
            open(_mt, "w").write(str(time.time()))
else:
    # 3. observațiile ANM: imediat ce stațiile au o oră nouă; altfel o dată pe oră
    minute = datetime.now(timezone.utc).minute
    if os.path.exists("_obs_cerere.txt") or (minute >= 50 and due("_ultima_obs.txt", 45)) or due("_ultima_obs.txt", 70):
        try:
            os.remove("_obs_cerere.txt")
        except OSError:
            pass
        r = run("obs_harti.py", 12 * 60)
        if r == 0:
            open("_ultima_obs.txt", "w").write(str(time.time()))
    # 1a'. inundațiile din ploaie pe toată țara (văi și orașe, 1 km): după fiecare ploaie nouă salvată de harta drumurilor pe
    #      țară (aceeași ploaie măsurată și prognozată); prima dată se descarcă relieful și gradul de urbanizare (o singură
    #      dată, păstrate în inundatii/). Reîncercăm dacă nu s-a putut salva rezultatul.
    _fl = os.path.join("drumuri_date", "tara", "ploaie_flux_tara.npz")
    _mi = os.path.join("inundatii", "_ultima_tara.txt")
    if os.path.exists("inundatii_tara.py") and os.path.exists(_fl) and \
            (not os.path.exists(_mi) or os.path.getmtime(_fl) > os.path.getmtime(_mi)):
        if run("inundatii_tara.py", 9 * 60) == 0:
            os.makedirs("inundatii", exist_ok=True)
            open(_mi, "w").write(str(time.time()))
    # 1b. inundațiile (o dată pe oră; publicarea o face radarul)
    if os.path.exists("inundatii.py") and due("_ultima_inund.txt", 60):
        if run("inundatii.py", 7 * 60) == 0:
            open("_ultima_inund.txt", "w").write(str(time.time()))
    # 1c. evaluarea prognozelor (o dată pe oră; publicarea o face radarul)
    # (starea evaluării stă în drumuri_date/, care e deja în cache: lista de căi a cache-ului nu se schimbă, altfel
    #  cache-ul vechi nu mai e găsit și starea se reface din copia inițială)
    if os.path.exists("evaluare.py") and (due("drumuri_date/_ultima_eval.txt", 60) or not os.path.exists("drumuri_date/evaluare_pagina/index.js")):
        if run("evaluare.py", 10 * 60) == 0:
            open("drumuri_date/_ultima_eval.txt", "w").write(str(time.time()))
    # 4. instabilitatea și furtunile 0–12 h din profilele modelelor (la cel mult 10 minute; parametrii fiecărei rulări de
    #    model se calculează o singură dată și se păstrează în radar_cache; publicarea o face următoarea rulare radar)
    if os.path.exists("instabilitate.py") and due(os.path.join("radar_cache", "_ultima_inst.txt"), 10):
        if run("instabilitate.py", 5 * 60) == 0:
            open(os.path.join("radar_cache", "_ultima_inst.txt"), "w").write(str(time.time()))
# O etapă nereușită nu blochează celelalte produse (drumurile, alertele): setul se predă, iar rularea apare cu eroare.
stage(HERE)
if erori:
    log("Etape nereușite: " + ", ".join(erori))
    sys.exit(1)
