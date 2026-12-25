"""Doar citește producția. Produsele întregi, din aceeași stare reală: cu WIS2 oprit și cu WIS2 în produse. python produse_wis2.py <dosar oprit> <dosar produse>"""
import collections, glob, json, os, re, subprocess, sys, time
import numpy as np
D = dict(zip(("oprit", "produse"), map(os.path.abspath, sys.argv[1:3]))); ENV = {k: v for k, v in os.environ.items() if not re.search("TOKEN|KEY|NTFY", k)}
js = lambda p: json.loads((lambda t: t[t.index("=", t.index("window.")) + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
rau = []
def v(ce, ok, det=""): print("PRO| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
P = (("obs_harti.py", {}), ("drumuri.py", {}), ("drumuri.py", {"DRUM_ZONA": "tara"}), ("inundatii.py", {}), ("inundatii_tara.py", {}), ("instabilitate.py", {}), ("radar_galati.py", {"RADAR_SEPARAT": "1"}))
for nume, extra in P:
    if len(sys.argv) > 3 and nume not in sys.argv[3]: continue
    for mod, d in D.items():
        t = time.time(); x = subprocess.run([sys.executable, nume], cwd=d, env={**ENV, **extra, "WIS2_MOD": mod, "HARTI_CLOUD": "1"}, capture_output=True, text=True, timeout=900); s = x.stdout + x.stderr
        lg = os.path.join(d, "drumuri_tara.log" if extra.get("DRUM_ZONA") else nume.replace(".py", ".log")); s += open(lg, encoding="utf-8").read()[-60000:] if os.path.exists(lg) and nume in ("drumuri.py",) else ""
        er = re.findall(r"^.*(?:Traceback|ERROR).*$", s, re.M); print("PRO| == %s %s, WIS2 %s: cod %d, %.0f s, erori %d %s" % (nume, extra or "", mod, x.returncode, time.time() - t, len(er), er[:2])); x.returncode and rau.append(nume + " " + mod)
        for l in re.findall(r"^.*(?:WIS2|p24 2026-12-2[45]|corecția intensității cu pluv|semnalul de sol|stații cu toate).*$", s, re.M)[-9:]: print("PRO|      ", l[:230])
sys.path.insert(0, D["produse"]); os.environ["WIS2_MOD"] = "produse"; os.chdir(D["produse"]); import wis2
S = {m: json.load(open(d + "/arhiva_orara.json")) for m, d in D.items()}; V = wis2.vedere(S["produse"]); O = {m: js(d + "/data/stations.js") for m, d in D.items()}; ids = [x[0] for x in O["produse"]["st"]]
# 1. valorile afișate pe pagina observațiilor = vederea, stație cu stație și oră cu oră
C = collections.Counter(); r1 = lambda x, n=1: None if x is None else round(float(x), n)
for h, x in O["produse"]["h"].items():
    for i, s in enumerate(ids):
        q = V.get(s, {}).get(h) or [None] * 9
        for k, a, b in (("ploaia", x["pr"][i], r1(q[4])), ("temperatura", x["t"][i], r1(q[2])), ("vântul", x["w"][i], r1(None if q[0] is None else q[0] * 3.6, 0)), ("rafala", x["g"][i], r1(None if q[1] is None else q[1] * 3.6, 0))):
            C[k, "egal" if a == b or a is not None and b is not None and abs(a - b) < 1e-6 else "diferit"] += 1; C[k, "cu valoare"] += a is not None
v("pagina observațiilor arată exact vederea", not any(k[1] == "diferit" for k in C), {"%s %s" % k: n for k, n in sorted(C.items())})
n = lambda m, k: sum(z is not None for h, x in O[m]["h"].items() for z in x[k]); print("PRO| valori orare afișate, WIS2 oprit → produse: ploaie %d → %d, rafală %d → %d, temperatură %d → %d" % tuple(n(m, k) for k in ("pr", "g", "t") for m in ("oprit", "produse")))
# 2. ploaia zilei = suma celor 24 de ore ale vederii, o singură dată; lipsa unei ore nu devine 0
from datetime import datetime, timedelta
cate = {}; NEP = {"oprit": set(), "produse": set()}; bun = 0
for m in D:
  VV = V if m == "produse" else S["oprit"]
  for zi, x in O[m]["d"].items():
    if not x.get("r"): continue
    t0 = datetime.strptime(zi, "%Y-%m-%d") - timedelta(hours=2); K = [(t0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(1, 25)]
    for i, s in enumerate(ids):
        q = [(VV.get(s, {}).get(k) or [None] * 9)[4] for k in K]; a = None if None in q else round(sum(q), 1); b = x["r"][i]; ok = a == b or a is not None and b is not None and abs(a - b) < .051; bun += ok; ok or NEP[m].add((zi, i))
    o = O["oprit"]["d"].get(zi, {}).get("r") or []; cate[zi] = "%d → %d" % (sum(z is not None for z in o), sum(z is not None for z in x["r"]))
NW = NEP["produse"] - NEP["oprit"]; zw = {h[:10] for y in [wis2.citeste()] for h in y}
print("PRO| zile vechi, afișate din copia publicată (nu din arhiva de acum), la fel cu WIS2 oprit:", collections.Counter(z for z, _ in NEP["oprit"]), collections.Counter(z for z, _ in NEP["produse"]), sorted(NEP["produse"])[:2])
v("ploaia zilnică la stații = suma celor 24 de ore ale vederii, fără dublări; o oră lipsă rămâne lipsă; nicio abatere nouă față de WIS2 oprit și niciuna în zilele cu WIS2", not NW and not any(z in zw for z, _ in NEP["produse"]), "%d stații-zile corecte în cele două rulări" % bun); print("PRO| stații cu ziua completă, WIS2 oprit → produse:", cate)
# 3. harta zilei și ora îmbinată cu radarul, la celulele stațiilor
import obs_harti as o
def camp(d, h, f):
    p = d + "/data/h%02d.js" % h
    if not os.path.exists(p): return None
    j = json.loads(open(p).read().split("]=", 1)[1].rstrip().rstrip(";")); return j
import radar_galati as rg
la, lo = np.array([x[3] for x in O["produse"]["st"]], float), np.array([x[2] for x in O["produse"]["st"]], float); G = None
def grila(j, f, g):
    q = j["f"].get(f)
    if q is None: return None
    A = (rg._unpack_med(q["d"], g["h"], g["w"]) + q["k0"]) * q["st"]; return np.where(A <= o.MISSING + .5, np.nan, A)       # −99 = celulă fără valoare, nu ploaie
for m, d in D.items():
    mt = js(d + "/data/meta.js"); g = mt["grid"]; jj = np.round((la - g["lat0"]) / g["dlat"]).astype(int); ii = np.round((lo - g["lon0"]) / g["dlon"]).astype(int); run0 = datetime.strptime(mt["run"], "%Y%m%d%H"); T = {}; H = collections.Counter()
    for h in mt["hours"]:
        j = camp(d, h, 0)
        if not j: continue
        if j.get("day") in O[m]["d"] and "p24" in j["f"] and j["day"] not in T:
            A = grila(j, "p24", g); r = O[m]["d"][j["day"]].get("r") or [None] * len(la); a = np.array([np.nan if z is None else z for z in r], float); ok = np.isfinite(a); e = np.abs(A[jj, ii][ok] - a[ok]); e = e[np.isfinite(e)]; T[j["day"]] = "%d st., dif. max %s, total stații %.1f, grilă în aceleași puncte %.1f" % (len(e), round(float(e.max()), 2) if len(e) else "–", np.nansum(a[ok]), A[jj, ii][ok][np.isfinite(A[jj, ii][ok])].sum())
        k = (run0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H"); f = "pr" if "pr" in j["f"] else "p1"
        if f in j["f"] and "2026-12-24T03" <= k and k in O["produse"]["h"]:
            A = grila(j, f, g)[jj, ii]; a = np.array([np.nan if z is None else z for z in O["produse"]["h"][k]["pr"]], float); ok = np.isfinite(a) & np.isfinite(A); H["ore"] += 1; H["stații, mm"] += float(a[ok].sum()); H["harta în aceleași puncte, mm"] += float(A[ok].sum()); H["eroare absolută, mm"] += float(np.abs(A[ok] - a[ok]).sum()); H["valori"] += int(ok.sum())
    print("PRO| harta zilei față de stații, WIS2 %s:" % m, {z: t for z, t in sorted(T.items()) if z >= "2026-12-21"}); print("PRO| hărțile orare din 24.12 03 UTC față de pluviometrele WIS2, WIS2 %s:" % m, {k: round(z, 1) for k, z in H.items()})
print("PRO| sursele hărților:", {m: collections.Counter("%s:%s" % kv for h in js(d + "/data/meta.js")["hours"] for kv in ((camp(d, h, 0) or {}).get("src") or {}).items() if kv[0] in ("p24", "pr", "p1", "t")).most_common(12) for m, d in D.items()})
# 4. Drumuri, Inundații, Instabilitate, radar: starea scrisă
for f in ("drumuri/drumuri.js", "drumuri/index.js", "drumuri_date/tara/pagina/index.js", "inundatii/tara/index.js", "inundatii/tara/stare.js", "radar_cache/inst_pagina/index.js", "inundatii/index.js"):
    for m, d in D.items():
        if os.path.exists(d + "/" + f):
            try: j = js(d + "/" + f); print("PRO| %s, %s:" % (f, m), json.dumps({k: j[k] for k in j if k in ("updated", "an", "an_src", "frame", "ok", "msg", "t", "semnale", "sem", "n")}, ensure_ascii=False)[:700])
            except Exception as e: print("PRO|", f, m, type(e).__name__, e)
h0 = {m: json.dumps(json.load(open(d + "/drumuri_date/verif_modele.json")), sort_keys=True) for m, d in D.items() if os.path.exists(d + "/drumuri_date/verif_modele.json")}
if len(h0) == 2: v("ponderile modelelor din Drumuri: aceleași cu WIS2 oprit și pornit", h0["oprit"] == h0["produse"])
v("arhiva orară de pe disc nu conține WIS2", not any(isinstance(r[-1], str) and r[-1].startswith("wis2") for s in S["produse"].values() for r in s.values() if r))
print("PRO| REZULTAT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
