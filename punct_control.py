"""Punctul de control al stării dintre rulări (actions/cache): se salvează numai o stare întreagă și se folosește numai una verificată.
   python punct_control.py scrie       după o rulare reușită: amprenta fiecărui fișier, scrisă atomic; cod 2 = nu se salvează
   python punct_control.py verifica    după restaurare: 0 = bună sau din versiunea fără manifest; 3 = stricată, se ia cea dinainte
   Manifestul stă în radar_cache/: lista de căi a memoriei nu se schimbă, altfel starea veche nu ar mai fi găsită."""
import concurrent.futures as cf
import hashlib
import json
import os
import sys
import time

CAI = ("radar_cache", "qpe", "radar", "radar_ore2", "data", "rezultate_precipitatii", "arhiva_orara.json", "github_publicat.txt",
       "_ultima_obs.txt", "_ultima_drum.txt", "_obs_cerere.txt", "_stare_ok.txt", "drumuri_date", "drumuri", "inundatii",
       "_ultima_inund.txt")
MAN = "radar_cache/_manifest_stare.json"


def fisiere(rad):
    F = []
    for c in CAI:
        p = os.path.join(rad, c)
        if os.path.isfile(p):
            F.append(c)
        for d, _, n in os.walk(p):
            F += [os.path.relpath(os.path.join(d, x), rad).replace(os.sep, "/") for x in n]
    return sorted(f for f in set(F) if not f.startswith(MAN))


def amprenta(rad, f):
    with open(os.path.join(rad, f), "rb") as h:
        return [os.path.getsize(os.path.join(rad, f)), hashlib.file_digest(h, "sha256").hexdigest()]


def toate(rad, F):
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:           # hashlib eliberează lacătul Python la blocuri mari
        return dict(zip(F, ex.map(lambda f: amprenta(rad, f), F)))


def scrie(rad="."):
    F = fisiere(rad)
    if "_stare_ok.txt" not in F or not any(f.startswith("radar_cache/") for f in F):
        print("Punct de control refuzat: starea nu este întreagă")
        return 2
    try:
        if "arhiva_orara.json" in F:
            with open(os.path.join(rad, "arhiva_orara.json"), encoding="utf-8") as h:
                json.load(h)
    except ValueError as e:
        print("Punct de control refuzat: arhiva_orara.json nu se citește (%s)" % e)
        return 2
    m = os.path.join(rad, MAN)
    with open(m + ".tmp", "w", encoding="utf-8") as h:
        json.dump({"la": time.time(), "rulare": os.environ.get("GITHUB_RUN_ID"), "fisiere": toate(rad, F)}, h)
        h.flush()
        os.fsync(h.fileno())
    os.replace(m + ".tmp", m)
    return 0


def verifica(rad="."):
    try:
        with open(os.path.join(rad, MAN), encoding="utf-8") as h:
            M = json.load(h)["fisiere"]
    except FileNotFoundError:
        print("Punct de control: stare fără manifest (versiunea veche), folosită ca înainte")
        return 0
    except (ValueError, KeyError) as e:
        print("Punct de control STRICAT: manifestul nu se citește (%s)" % type(e).__name__)
        return 3
    F = fisiere(rad)
    lip, noi = sorted(set(M) - set(F)), sorted(set(F) - set(M))
    A = toate(rad, [f for f in F if f in M])
    dif = [f for f in A if A[f] != M[f]]
    if lip or noi or dif:
        print("Punct de control STRICAT: lipsesc %d, în plus %d, schimbate %d; de exemplu %s" % (len(lip), len(noi), len(dif), (lip + noi + dif)[:3]))
        return 3
    print("Punct de control bun: %d fișiere, %.0f MB" % (len(M), sum(x[0] for x in M.values()) / 1e6))
    return 0


def goleste(rad="."):
    """scoate starea stricată din mașina rulării, ca să se restaureze cea dinainte într-un loc curat; codul se readuce din git"""
    import shutil
    import subprocess
    for c in CAI:
        q = os.path.join(rad, c)
        shutil.rmtree(q) if os.path.isdir(q) else os.path.exists(q) and os.remove(q)
    return subprocess.call(["git", "-C", rad, "checkout", "-q", "HEAD", "--", "."])


if __name__ == "__main__":
    t = time.time()
    r = {"scrie": scrie, "verifica": verifica, "goleste": goleste}[sys.argv[1]]()
    print("punct_control %s: cod %d, %.1f s" % (sys.argv[1], r, time.time() - t), flush=True)
    sys.exit(r)
