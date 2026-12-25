"""Evaluarea oficială din main și din ramura ALARO, cap la cap (main() întreg), pe aceleași date sintetice și cu ceas simulat; fără rețea, fără stare reală.
   python izolare_proba.py <main> <ramura>      Compară fișierele oficiale, ponderile, prognozele reținute și cererile făcute."""
import base64, gzip, json, os, re, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone

PINT = [[0, h] for h in range(1, 13)]; PLOI = [.2, 0, 1, 0, .6, .4, 0, 0, 2, 0, .2, .2]
CAZ = {   # buget (s), zile vechi, pagina ALARO, secunde pe cerere
    "buget întreg, 8 zile": (300, 8, "f6", 1), "a cincea zi: numai 4 zile vechi": (300, 4, "f6", 1), "pagina ALARO în formatul 7": (300, 8, "f7", 1),
    "aproape de termen: 40 s, 6 s pe cerere": (40, 8, "f6", 6), "aproape de termen: 10 s": (10, 8, "f6", 6), "rulare cu ploaia deja pe ore (5,6], (6,7] …": (300, 8, "orar", 1), "ALARO indisponibil": (300, 8, "lipsa", 1)}

REF = {"pagina ALARO în formatul 7": "buget întreg, 8 zile"}      # referința: main pe pagina de azi (main pe formatul 7 ar număra toate orele, de aceea #32 se integrează primul)


def copil(cod, caz, T, iesire):
    os.chdir(cod); sys.path.insert(0, cod)
    import numpy as np, evaluare as e
    BUG, NZ, FEL, SEC = CAZ[caz]; t0 = datetime.strptime(T, "%Y%m%d%H").replace(tzinfo=timezone.utc); run = (t0 - timedelta(hours=14)).strftime("%Y%m%d%H"); cer = []; ceas = [1e9]; gata = []
    camp = lambda v: {"d": base64.b64encode(gzip.compress(bytes(24))).decode(), "k0": int(round(v / .02)), "st": .02}
    G = {"w": 4, "h": 3, "lon0": 20.0, "lat0": 43.0, "dlon": 1.0, "dlat": 1.0}; cum = [round(sum(PLOI[:h]), 2) for h in range(1, 13)]; pe = [[h - 1, h] for h in range(1, 13)]

    def http(u, *a, **k):
        if gata: cer.append("DUPĂ " + u.split("?")[0]); return raspuns(u)
        ceas[0] += SEC; cer.append(u.split("?")[0]); return raspuns(u)

    def raspuns(u):
        m = re.search(r"/(harti-[a-z0-9-]+)/data/(.*?)(\?|$)", u)
        if not m or m.group(1) not in ("harti-meteo", dict(e.MODELS)["ICON"]): raise OSError("fără rețea")
        al, n = m.group(1) == "harti-meteo", m.group(2)
        if al and FEL == "lipsa": raise OSError("lipsă")
        f7 = al and FEL == "f7"; pint, P = (PINT, cum) if al and FEL == "f6" else (pe, PLOI)
        if al and FEL == "orar": pint, P = pe[5:], PLOI[5:]
        hh = [b for _, b in pint]
        if n == "runs.js": return ("x=" + json.dumps([{"run": run, "updated": "2026-12-25T00:00:00Z", "h0": hh[0], "h1": hh[-1]}])).encode()
        if n.endswith("meta.js"): return ("x=" + json.dumps({"format": 7 if f7 else 6, "hours": hh, "pint": pint, "grid": G, "updated": "2026-12-25T00:00:00Z", **({"pint_raw": PINT, "rev": "7-x"} if f7 else {})})).encode()
        h = int(n[-5:-3]); a, b = pint[hh.index(h)]
        return ("w=window.M||{};window.M[1]=" + json.dumps({**({"rev": "7-x"} if f7 else {}), "f": {"t2m": camp(280), "u10": camp(2), "v10": camp(0), "prectot": dict(camp(P[hh.index(h)]), p1=a, p2=b)}}) + ";").encode()

    class Ceas:
        def __getattr__(s, n): return getattr(__import__("time"), n)
        time = staticmethod(lambda: ceas[0]); sleep = staticmethod(lambda s: None)
    d = tempfile.mkdtemp(); ids = ["a", "b"]; e.ED, e.OUTE, e.STORE = (os.path.join(d, x) for x in ("evaluare", "pagina", "arhiva.json")); os.makedirs(e.ED)
    e.http = http; e.time = Ceas(); e.BUDGET_S = BUG; e.field = lambda f, h, w: np.full((h, w), f["k0"] * f["st"]); e.stations = lambda: (ids, np.array([21., 22.]), np.array([44., 44.]), ids); e.repara = lambda a, b: (a, b); e.copie_lim = lambda: 0
    e.obs_value = lambda s, t, v: {"P": .2, "T": 7.0, "W": 2.0}.get(v)
    zile = {(t0 - timedelta(days=k)).strftime("%Y-%m-%d"): {"modele|%s|P|1–6 h" % m: [1000, 10., s, 50., 0, 0, 0, 1000, 0, 0, 0, 1000] for m, s in (("ALARO", 40.), ("ICON", 20.))} for k in range(1, NZ + 1)}
    e.save_json(os.path.join(e.ED, "zile.json"), zile); e.save_json(e.STORE, {i: {"x": 1} for i in ids})
    pond = e.weights
    def w(days): gata.append(1); return pond(days)                              # de aici înainte evaluarea oficială numai își scrie rezultatele
    e.weights = w; e.main(); R = {"cereri": [c for c in cer if not c.startswith("DUPĂ")], "dupa": len([c for c in cer if c.startswith("DUPĂ")]), "f": {}}
    curat = lambda s: re.sub(r'"(updated|salvat)":\s*"[^"]*"', r'"\1":""', s)      # orele scrierii
    for x in (e.ED, e.OUTE):
        for n in sorted(os.listdir(x)):
            q = os.path.join(x, n)
            if n.endswith(".npz"):
                z = np.load(q); R["f"][n] = {k: [str(v) for v in np.ravel(z[k])] for k in z.files}
            elif os.path.isfile(q): R["f"][os.path.basename(x) + "/" + n] = curat(open(q, encoding="utf-8").read())
    p = e.ED + "_proba/zile.json"; R["proba"] = json.load(open(p)) if os.path.exists(p) else {}; json.dump(R, open(iesire, "w"))


if len(sys.argv) == 6:
    copil(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]); sys.exit()
T = datetime.now(timezone.utc).strftime("%Y%m%d%H"); rau = 0
for caz in CAZ:
    r = []
    for n, cod in enumerate(sys.argv[1:3]):
        f = tempfile.mktemp(); x = subprocess.run([sys.executable, os.path.abspath(__file__), "copil", os.path.abspath(cod), REF.get(caz, caz) if n == 0 else caz, T, f], capture_output=True, text=True)
        if x.returncode: sys.exit(x.stderr[-3000:])
        r.append(json.load(open(f)))
    a, b = r; dif = sorted(n for n in set(a["f"]) | set(b["f"]) if a["f"].get(n) != b["f"].get(n)); cc = a["cereri"] == b["cereri"]; rau += bool(dif) or not cc
    w = json.loads(b["f"]["pagina/ponderi.js"].split("=", 1)[1].rstrip(";\n"))["var"].get("P"); z = sum(v[0] for d in b["proba"].values() for v in d.values())
    print("%-46s %s | fișiere oficiale %d, diferite: %s | cereri oficiale %d / %d, %s | ponderi P %s | proba: %d cereri după oficial, %d comparații în dosarul ei" % (caz, "OK " if cc and not dif else "NU", len(b["f"]), dif or "niciunul", len(a["cereri"]), len(b["cereri"]), "aceeași ordine" if cc else "ALTELE", w, b["dupa"], z))
    assert "ALARO orar" not in json.dumps(b["f"], ensure_ascii=False)
sys.exit(1 if rau else 0)
