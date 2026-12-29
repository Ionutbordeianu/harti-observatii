"""Mandat rev. 3, 4.1, pasul 1: perechea original ANM – produs publicat, înainte ca portalul să scoată rulările vechi. Produsul se păstrează întreg; din GRIB, SHA-256, mărimea și ora scrierii pentru
   toate termenele. GRIB-ul rămâne pe serverul ANM: SHA-256 arată dacă este republicat. python pereche_alaro.py <gh-pages> <ieșire>"""
import datetime as dt, email.utils as eu, hashlib, json, os, shutil, subprocess, sys, urllib.request as U
from concurrent.futures import ThreadPoolExecutor
G, O = sys.argv[1:3]; os.makedirs(O); B = "https://opendata.geo.meteoromania.ro/nwp/alaro4/alaro4_grib_%s_%02d"; t = open(G + "/data/runs.js", encoding="utf-8").read(); R = json.loads(t.split("=", 1)[1].strip().rstrip(";")); acum = lambda: dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def unul(a):
    r, h = a
    for k in range(4):
        try:
            with U.urlopen(U.Request(B % (r, h), headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120) as x: b = x.read(); m = x.headers.get("Last-Modified")
            return {"termen": h, "octeti": len(b), "sha256": hashlib.sha256(b).hexdigest(), "mesaje": b.count(b"GRIB"), "scris": eu.parsedate_to_datetime(m).strftime("%Y-%m-%dT%H:%M:%SZ") if m else None, "citit": acum()}
        except Exception as e: er = "%s" % type(e).__name__
    return {"termen": h, "eroare": er}
J = {"gh_pages": subprocess.run(["git", "-C", G, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "rulari": {}}; rau = 0
for q in R:
    r = q["run"]; shutil.copytree(G + "/data/" + r, O + "/" + r)
    with ThreadPoolExecutor(4) as ex: L = list(ex.map(unul, [(r, h) for h in range(79)]))
    P = {os.path.relpath(os.path.join(a, f), O + "/" + r): hashlib.sha256(open(os.path.join(a, f), "rb").read()).hexdigest() for a, _, F in os.walk(O + "/" + r) for f in F}; J["rulari"][r] = {"publicat": q, "grib": L, "fisiere_publicate": P}; n = [x for x in L if x.get("octeti")]; rau += len(n) < 79; s = sorted(x["scris"] for x in n)
    print("AP|", r, "GRIB întregi", len(n), "din 79 | scrise", s[0], "…", s[-1], "| publicat", q["updated"], "| fișiere publicate", len(P), flush=True)
json.dump(J, open(O + "/pereche.json", "w"), indent=0); print("AP| gh-pages", J["gh_pages"], "MB", round(sum(os.path.getsize(os.path.join(a, f)) for a, _, F in os.walk(O) for f in F) / 1e6)); sys.exit(rau > 0)
