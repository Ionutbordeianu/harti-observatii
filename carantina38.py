"""Restaurarea între rulări distincte, pe copii ale stării reale. a: carantină și predare; b: preluare, apoi un set mai nou pornit din starea veche; c: restaurare. Numai citire din producție."""
import hashlib, json, os, shutil, sys, time
from pathlib import Path
import obs_harti as o, schimb
P = lambda ce, ok, d="": (print("CA|", "✅" if ok else "❌", ce, d, flush=True), ok or sys.exit(1))
sh = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(); pas, S = sys.argv[1], Path(sys.argv[2]).resolve(); R = S / "rezultate_precipitatii"; C = R / "carantina"
car = lambda: {x.name: sh(x) for x in C.iterdir()} if C.is_dir() else {}
if pas == "a":
    ore = sorted(x.name[4:14] for x in R.glob("ora_*.npz")); h = ore[-1]; o.RES_DIR = str(R); a0 = {x.name: sh(x) for x in R.glob("*.npz")}; s0 = a0["ora_%s.npz" % h]; vechi = S.with_name("stare_veche"); shutil.copytree(R, vechi / "rezultate_precipitatii")
    q = o.carantina(str(R / ("ora_%s.npz" % h)), h, {"motiv": "probă", "perechi": 11}); P("analiza reală %s este în carantină, restul de %d fișiere sunt neatinse" % (h, len(a0) - 1), sh(q) == s0 and {x.name: sh(x) for x in R.glob("*.npz")} == {k: v for k, v in a0.items() if k != "ora_%s.npz" % h})
    json.dump({"ora": h, "sha": s0, "car": car()}, open(S.with_name("fisa.json"), "w")); schimb.stage(S); schimb.stage(vechi); shutil.move(S / "_produse", S.with_name("set1")); shutil.move(vechi / "_produse", S.with_name("set2")); (S.with_name("set2") / "complet").write_text("%.0f" % (time.time() + 60)); print("CA| rularea", os.environ.get("GITHUB_JOB"), os.environ.get("RUNNER_TRACKING_ID", ""), "carantina:", car() or json.load(open(S.with_name("fisa.json")))["car"])
else:
    F = json.load(open(S.with_name("fisa.json")))
    if pas == "b":
        S.mkdir(exist_ok=True)
        for k in ("set1", "set2"):
            shutil.rmtree(S / "_produse", ignore_errors=True); shutil.move(S.with_name(k), S / "_produse"); P("%s: preluat" % k, schimb.apply_products(S)); P("%s: carantina este întreagă" % k, car() == F["car"], list(F["car"]))
        P("analiza este din nou activă în setul vechi (starea veche o avea), deci restaurarea trebuie refuzată", (R / ("ora_%s.npz" % F["ora"])).exists()); o.RES_DIR = str(R); b = sh(R / ("ora_%s.npz" % F["ora"]))
        try: o.restaureaza_analiza(F["ora"]); P("refuz", False)
        except FileExistsError as e: P("restaurarea nu suprascrie", sh(R / ("ora_%s.npz" % F["ora"])) == b, e)
        os.remove(R / ("ora_%s.npz" % F["ora"]))
    else:
        P("carantina a ajuns în a treia rulare", car() == F["car"]); o.RES_DIR = str(R); P("restaurată prin funcția comenzii, SHA-256 ca înainte", sh(o.restaureaza_analiza(F["ora"])) == F["sha"], F["sha"]); P("exemplarul rămâne în carantină", car() == F["car"])
