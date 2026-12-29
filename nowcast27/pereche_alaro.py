"""Mandat 4.1, pasul 1, după auditul B47-3: perechea original ANM – produs publicat. Se păstrează amândouă: GRIB-ul nativ, octet cu octet (comprimat xz, fără pierderi), și produsul publicat. Fiecare
   GRIB este decodat cu ecCodes și verificat: rulare, termen, grilă, mesaje, unități, interval de cumul, lipsuri. „scris” este ora fișierului pe server (poate fi o republicare), „receptie” este prima oră la
   care noi l-am avut sigur; pentru simulări se folosește recepția. python pereche_alaro.py <gh-pages> <ieșire>"""
import collections, datetime as dt, email.utils as eu, hashlib, json, lzma, os, shutil, subprocess, sys, urllib.request as U
from concurrent.futures import ProcessPoolExecutor
import eccodes as ec
G, O = (sys.argv + ["", ""])[1:3]; B = "https://opendata.geo.meteoromania.ro/nwp/alaro4/alaro4_grib_%s_%02d"; acum = lambda: dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def decodeaza(b, r, h):
    """[(parametru, tip nivel, nivel, statistica, interval, unitate, min, max)]; ValueError la orice nepotrivire"""
    p, M = 0, []
    while p < len(b):
        if b[p:p + 4] != b"GRIB" or b[p + 7] != 1: raise ValueError("octeți străini sau altă ediție la %d" % p)
        n = int.from_bytes(b[p + 4:p + 7], "big"); i = ec.codes_new_from_message(b[p:p + n]); g = lambda k: ec.codes_get(i, k)
        try:
            x = ec.codes_get_values(i)
            if "%d%02d" % (g("dataDate"), g("dataTime") // 100) != r: raise ValueError("altă rulare")
            if int(g("endStep")) != h: raise ValueError("termenul +%s, nu +%d" % (g("endStep"), h))
            if (g("Ni"), g("Nj")) != (501, 373) or len(x) != 501 * 373 or g("numberOfMissing"): raise ValueError("altă grilă sau valori lipsă")
            if not (x == x).all(): raise ValueError("NaN")
            u = ec.codes_get(i, "units") if ec.codes_is_defined(i, "units") else "?"; M.append((int(g("indicatorOfParameter")), ec.codes_get(i, "indicatorOfTypeOfLevel", ktype=int), int(g("level")), g("stepType"), str(g("stepRange")), u, float(x.min()), float(x.max())))
        finally: ec.codes_release(i)
        p += n
    if (61, 1) not in {(m[0], m[1]) for m in M}: raise ValueError("lipsește ploaia")
    q = [m for m in M if m[0] == 61][0]
    if q[3] != "accum" or (h and q[4] != "0-%d" % h) or q[6] < 0: raise ValueError("ploaia nu este cumul 0–%d h: %s" % (h, q))
    return M


def unul(a):
    r, h = a
    for k in range(4):
        try:
            with U.urlopen(U.Request(B % (r, h), headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120) as x: b = x.read(); m = x.headers.get("Last-Modified")
            M = decodeaza(b, r, h); f = "%s/grib_nativ/%s/alaro4_grib_%s_%02d.xz" % (O, r, r, h); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "wb").write(lzma.compress(b, preset=2)); assert lzma.decompress(open(f, "rb").read()) == b
            return {"termen": h, "octeti": len(b), "comprimat": os.path.getsize(f), "sha256": hashlib.sha256(b).hexdigest(), "mesaje": len(M), "campuri": M, "etag": x.headers.get("ETag"), "scris": eu.parsedate_to_datetime(m).strftime("%Y-%m-%dT%H:%M:%SZ") if m else None, "receptie": acum()}
        except ValueError as e: return {"termen": h, "nevalid": str(e)}
        except Exception as e: er = "%s" % type(e).__name__
    return {"termen": h, "eroare": er}
if __name__ != "__main__": raise SystemExit
os.makedirs(O); R = json.loads(open(G + "/data/runs.js", encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";")); J = {"gh_pages": subprocess.run(["git", "-C", G, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "rulari": {}}; rau = 0
for q in R:
    r = q["run"]; shutil.copytree(G + "/data/" + r, O + "/publicat/" + r)
    with ProcessPoolExecutor(4) as ex: L = list(ex.map(unul, [(r, h) for h in range(79)]))
    P = {os.path.relpath(os.path.join(a, f), O + "/publicat/" + r): hashlib.sha256(open(os.path.join(a, f), "rb").read()).hexdigest() for a, _, F in os.walk(O + "/publicat/" + r) for f in F}; n = [x for x in L if x.get("octeti")]; rau += len(n) < 79; s = sorted(x["scris"] for x in n if x["scris"]); semn = collections.Counter(tuple(tuple(m[:4]) + (m[5],) for m in x["campuri"]) for x in n)
    J["rulari"][r] = {"publicat": q, "grib_scris_inaintea_publicarii": bool(s) and s[-1] <= q["updated"], "grib": L, "fisiere_publicate": P}
    print("AP|", r, "GRIB decodate și valide", len(n), "din 79 | altele:", [x for x in L if not x.get("octeti")][:2], "| alcătuiri distincte", len(semn), "| MB nativ %.0f, comprimat %.0f" % (sum(x["octeti"] for x in n) / 1e6, sum(x["comprimat"] for x in n) / 1e6), "| scrise", s[0], "…", s[-1], "| publicat", q["updated"], "| GRIB-ul este cel dinaintea publicării:", J["rulari"][r]["grib_scris_inaintea_publicarii"], "| fișiere publicate", len(P), flush=True)
    print("AP|   câmpuri:", sorted(semn)[0])
json.dump(J, open(O + "/pereche.json", "w"), indent=0); print("AP| gh-pages", J["gh_pages"], "MB", round(sum(os.path.getsize(os.path.join(a, f)) for a, _, F in os.walk(O) for f in F) / 1e6)); sys.exit(rau > 0)
