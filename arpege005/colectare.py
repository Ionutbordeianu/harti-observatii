"""Pasul cu cheia. Aduce setul cerut al unei rulări, câmp cu câmp, cu manifest. python colectare.py <dosar> <rulare> … Cod: 0 numai dacă tot setul cerut este valid; 3 incomplet; 4 cheie respinsă.
   Reluarea cere numai ce lipsește. Un fișier apare cu numele lui abia după ce a trecut validarea (scriere atomică); la pornire se verifică din nou SHA-256 și conținutul."""
import datetime as dt, hashlib, json, os, sys, time
from client import Client, S005, S01
from cerut import cerute, cerere, cheie, valideaza
from grib import GribGresit
SERV = {"005": S005, "01": S01}


class CheieRespinsa(RuntimeError):
    pass


def acum(): return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scrie(cale, b):
    t = "%s.%d.tmp" % (cale, os.getpid())
    try:
        with open(t, "wb") as f: f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(t, cale)
    finally:
        if os.path.exists(t): os.remove(t)


def fisier(D, z, n, v, h): return os.path.join(D, "%s_%s_%s_%02d.grib2" % (z[:13].replace("-", ""), n, v, h))


def manifest(D, z):
    """manifestul rulării, verificat cu fișierele de pe disc: ce nu mai corespunde redevine lipsă"""
    p = os.path.join(D, "manifest_%s.json" % z[:13])
    try: M = json.load(open(p)); M = M if M["rulare"] == z else None
    except (OSError, ValueError, KeyError, TypeError): M = None
    M = M or {"rulare": z, "campuri": {}}
    for n, v, h in cerute():
        r = M["campuri"].setdefault(cheie(n, v, h), {"stare": "lipsă", "motiv": "necerut încă", "incercari": 0}); f = fisier(D, z, n, v, h)
        if r["stare"] != "valid": continue
        try:
            b = open(f, "rb").read()
            if hashlib.sha256(b).hexdigest() != r["sha256"]: raise GribGresit("alt conținut decât cel validat")
            valideaza(b, n, z, v, h)
        except (OSError, GribGresit) as e: r.update(stare="lipsă", motiv="pe disc: %s" % (e if isinstance(e, GribGresit) else "fișierul lipsește"))
    return M


def lipsuri(M): return [k for k, r in M["campuri"].items() if r["stare"] != "valid"]


def salveaza(D, M):
    M["lipsa"] = len(lipsuri(M)); M["complet"] = not M["lipsa"]; scrie(os.path.join(D, "manifest_%s.json" % M["rulare"][:13]), json.dumps(M, ensure_ascii=False, indent=0).encode())


def colecteaza(C, D, z, buget=600, ceas=time.monotonic):
    """o trecere prin lipsurile rulării. Întoarce manifestul. Un termen încă nepublicat (404) oprește, în trecerea aceasta, termenele următoare ale aceleiași variabile"""
    os.makedirs(D, exist_ok=True); M = manifest(D, z); T = ceas() + buget; oprite = set()
    try:
        for n, v, h in cerute():
            r = M["campuri"][cheie(n, v, h)]
            if r["stare"] == "valid": continue
            if ceas() >= T: r["motiv"] = r["motiv"] if r["incercari"] else "fără timp"; continue
            if (n, v) in oprite: r["motiv"] = "nepublicat încă"; continue
            c, b, _ = C.cere(SERV[n], "GetCoverage", cerere(n, z, v, h), incercari=2, termen=25); r["incercari"] += 1; r["cod"] = c
            if c in (401, 403): r["motiv"] = "cod %d" % c; raise CheieRespinsa("cod %d" % c)
            if c != 200: r["motiv"] = "cod %d%s" % (c, " " + C.curat(b)[:40] if c == 0 else ""); c == 404 and oprite.add((n, v)); continue
            try:
                if C._k and C._k.encode() in b: raise GribGresit("răspunsul conține cheia")
                q = valideaza(b, n, z, v, h)
            except GribGresit as e: r["motiv"] = "nevalid: %s" % C.curat(str(e)); continue
            scrie(fisier(D, z, n, v, h), b); r.update(stare="valid", motiv="", sha256=hashlib.sha256(b).hexdigest(), octeti=len(b), la=acum(), minim=q["min"], maxim=q["max"])
    finally: salveaza(D, M)
    return M


if __name__ == "__main__":
    C = Client(); rau = 0
    for z in sys.argv[2:]:
        try: M = colecteaza(C, sys.argv[1], z)
        except CheieRespinsa as e: print("AR| cheia este respinsă:", e); sys.exit(4)
        L = lipsuri(M); rau += bool(L); print("AR|", z, "valide", len(M["campuri"]) - len(L), "din", len(M["campuri"]), {k: M["campuri"][k]["motiv"] for k in L[:6]}, flush=True)
    print("AR| cereri", C.cereri, dict(C.coduri), dict(C.erori), "cel mult în 60 s:", C.ritm.maxim); sys.exit(3 if rau or len(sys.argv) < 3 else 0)
