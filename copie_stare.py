"""Doar citește: copia stării evaluării și a arhivei orare, cu amprente (artefact), și ce răspunde EUMETNET acum."""
import hashlib, json, os, re, shutil, urllib.error, urllib.request
import evaluare as e, obs_harti as o
from schimb import apply_products
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
T = "_copie_siguranta"; L = []
for s, n in ((e.ED, "drumuri_date/evaluare"), (e.OUTE, "drumuri_date/evaluare_pagina")):
    shutil.copytree(s, os.path.join(T, n))
shutil.copy2(o.STORE, T)
if os.path.isdir(e.ED + "_proba"):
    shutil.copytree(e.ED + "_proba", os.path.join(T, "drumuri_date/evaluare_proba"))
for r, _, F in os.walk(T):
    for f in F:
        p = os.path.join(r, f); L.append((os.path.relpath(p, T), hashlib.sha256(open(p, "rb").read()).hexdigest()))
open(os.path.join(T, "SHA256SUMS.txt"), "w").write("".join("%s  %s\n" % (h, p) for p, h in sorted(L)))
F = os.listdir(e.ED); print("COPIE: %d fișiere; p_ %d, n_ %d; evaluarea %s" % (len(L), sum(x.startswith("p_") for x in F), sum(x.startswith("n_") for x in F), open(os.path.join(e.OUTE, "index.js")).read()[:0] or re.search(r'"updated": ?"([^"]+)', open(os.path.join(e.OUTE, "index.js"), encoding="utf-8").read()).group(1)))


def cere(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as x:
        return x.code, x.read()
    except Exception as x:
        return type(x).__name__, b""


for b in (o.EDR, o.EDR2):
    print("\n" + b.split("/")[2])
    for nume, u in (("colecția", b), ("stații România", b + "/locations?bbox=20.2,43.6,29.9,48.4"), ("stații Olanda", b + "/locations?bbox=4.0,51.8,5.5,52.8"), ("stații Ungaria", b + "/locations?bbox=18.0,46.5,20.0,48.0"), ("stații Bulgaria", b + "/locations?bbox=23.0,42.0,27.0,43.4"), ("Galați", b + "/locations/0-20000-0-15310")):
        c, x = cere(u); j = {}
        try:
            j = json.loads(x)
        except Exception:
            pass
        t = sorted(set(re.findall(r"20\d\d-\d\d-\d\dT\d\d:\d\d", x.decode("utf-8", "replace")))); print("- %s: %s; stații %s; ore %s; %s" % (nume, c, len(j["features"]) if "features" in j else "–", (t[0] + " … " + t[-1]) if t else "–", x[:160] if c != 200 else ""))
        if nume.startswith("stații") and j.get("features"):
            i = j["features"][0]["id"]; c, x = cere(b + "/locations/" + i); t = sorted(set(re.findall(r"20\d\d-\d\d-\d\dT\d\d:\d\d", x.decode("utf-8", "replace")))); print("    exemplu %s: %s; %s" % (i, c, (t[0] + " … " + t[-1]) if t else "–"))

# când EUMETNET revine: ce perioade de ploaie raportează stațiile la orele sinoptice, după ore cu ploaie și fără (lipsurile din arhivă, 13–23.12)
c, x = cere(o.EDR + "/locations?bbox=20.2,43.6,29.9,48.4")
if c == 200:
    import collections
    N, ex = collections.Counter(), []
    for f in json.loads(x)["features"]:
        c, y = cere(o.EDR + "/locations/" + f["id"])
        if c != 200:
            N["necitite"] += 1; continue
        P = collections.defaultdict(dict)
        for cov in json.loads(y).get("coverages", []):
            T_ = cov["domain"]["axes"]["t"]["values"]
            for k, q in cov["ranges"].items():
                if k.startswith("precipitation_amount:"):
                    for t, v in zip(T_, q["values"]):
                        if v is not None:
                            P[t[:13]][k.rsplit(":", 1)[1]] = v
        for t in sorted(P):
            h = int(t[11:]); z = [P.get("%s%02d" % (t[:11], h - i), {}).get("PT1H") for i in (1, 2)] if h % 3 == 0 and h else None
            if z and None not in z:
                N["sinoptic, %s: %s" % ("după ploaie" if any(a > 0 for a in z) else "după uscat", "+".join(sorted(P[t])) or "nimic")] += 1
                if any(a > 0 for a in z) and len(ex) < 25:
                    ex.append((f["id"][-5:], t[5:], z, P[t]))
    print("\nPLOAIA SINOPTICĂ BRUTĂ", dict(N)); [print("  ", *a) for a in ex]
