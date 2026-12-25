"""Doar citește producția. Revenirea EUMETNET pe copia arhivei reale: main față de ramura WIS2, pas cu pas, fiecare pas în proces nou (repornire).
   python revenire_wis2.py <main> <ramura>   (ambele au deja starea reală copiată în ele, iar ramura are arhiva WIS2)"""
import json, os, re, subprocess, sys, collections
from datetime import datetime, timedelta, timezone

PASI = ("oprit", "partial: fără ploaie și rafală, cu totalul pe 3 h la orele sinoptice", "partial: numai ploaia, un sfert din stații", "contradictoriu: 0 pe 3 h după ore cu ploaie", "total", "oprit din nou", "total târziu, 48 h: și orele la care evaluarea renunțase")


def eumetnet(pas, W, o):
    """răspunsul EUMETNET al pasului, din valorile reale WIS2 rotunjite ca la EUMETNET; ultimele 24 h"""
    if pas in (0, 5): return {}
    now = datetime.now(timezone.utc); lim = (now - timedelta(hours=48 if pas == 6 else 24)).strftime("%Y-%m-%dT%H"); G = {}
    rot = lambda p: None if p is None else p if p < 1 else float(int(p + .5))
    for t in sorted(W):
        if t < lim: continue
        for s, x in W[t].items():
            r = x["r"]
            if not r: continue
            sid = "0-20000-0-" + s; T3 = [(W.get((datetime.strptime(t, "%Y-%m-%dT%H") - timedelta(hours=k)).strftime("%Y-%m-%dT%H"), {}).get(s) or {"r": None})["r"] for k in range(3)]; s3 = None if any(z is None or z[4] is None for z in T3) else round(sum(z[4] for z in T3), 1); sin = int(t[-2:]) % 3 == 0
            w = None if r[0] is None else float(int(r[0] + .5)); d = None if r[3] is None else round(r[3], -1); q = [w, None, r[2], d, None, r[5], None, None, None]
            if pas == 1 and sin and s3 is not None: q[4] = (o.TREI_ORE, s3)
            if pas == 2:
                if int(s) % 4: continue
                q = [None, None, None, None, rot(r[4]), None, None, None, None]
            if pas == 3: q[4] = (o.TREI_ORE, 0.0) if sin else rot(r[4])
            if pas in (4, 6): q[4] = rot(r[4]); q[1] = q[6] = None if r[1] is None else float(int(r[1] + .5))
            G.setdefault(sid, {})[t] = q
    return G


def copil(cod, pas, W):
    os.chdir(cod); sys.path.insert(0, cod); from unittest import mock
    import numpy as np, buletin, obs_harti as o, evaluare as e
    W = json.load(open(W)); G = eumetnet(pas, W, o)
    with mock.patch.object(o, "edr_all", lambda *a: (G, 160)), mock.patch.object(buletin, "fetch", lambda: (_ for _ in ()).throw(OSError("fără rețea"))):
        if os.path.exists("wis2.py"):
            import wis2; wis2.actualizeaza = lambda *a, **k: (0, 0)
        o.update_store()

    def fara(*a, **k): raise OSError("fără rețea")
    e.http = fara; gol = lambda *a: None; pr = {}
    for f in ("capture_radar", "capture_drumuri", "capture_openmeteo", "capture_models", "capture_raw", "capture_imgw", "proba_alaro"): pr[f] = gol
    nr = []; v0 = e.rec_numara; e.rec_numara = lambda *a: (lambda r: (nr.append({z: {s: sum(x[0] for x in y.values()) for s, y in d.items()} for z, d in (r[2].get("recuperat.json") or {}).items()}), r)[1])(v0(*a))
    with mock.patch.multiple(e, **pr): e.main()
    F = {"arhiva_orara.json": open("arhiva_orara.json").read()}
    for D in ("drumuri_date/evaluare", "drumuri_date/evaluare_pagina"):
        for n in sorted(os.listdir(D)):
            p = os.path.join(D, n)
            if n.endswith(".npz"):
                with np.load(p) as z: F[p] = "|".join("%s:%s:%s" % (k, z[k].shape, __import__("hashlib").sha256(z[k].tobytes()).hexdigest()) for k in sorted(z.files) if k != "cand")
            elif os.path.isfile(p): F[p] = re.sub(r'"(updated|salvat)":\s*"[^"]*"', "", open(p, encoding="utf-8").read())
    N = lambda f, k: sum(k(x) for x in json.load(open("drumuri_date/evaluare/" + f)).values()) if os.path.exists("drumuri_date/evaluare/" + f) else 0
    sr = collections.Counter()
    if os.path.exists("drumuri_date/evaluare/recuperat.json"):
        for z in json.load(open("drumuri_date/evaluare/recuperat.json")).values():
            for q, y in z.items(): sr[q] += sum(x[0] for x in y.values())
    R = {"f": F, "rec": nr, "n": N("zile.json", lambda d: sum(x[0] for x in d.values())), "sr": dict(sr)}
    if os.path.exists("wis2.py"):
        S = json.load(open("arhiva_orara.json")); V = wis2.vedere(S); C = collections.Counter(); T = collections.Counter()
        def ew(x, c): return x[c] if x and len(x) <= 9 and len(x) > c else None
        for t in W:
            for s, m in W[t].items():
                sid = next((i for i in ("0-20000-0-" + s, "0-642-20000-" + s) if i in S), None)
                if not sid: continue
                x, v = S[sid].get(t), V[sid].get(t); r = m["r"] or [None] * 7
                for q, c in (("ploaia", 4), ("rafala", 1), ("temperatura", 2), ("vântul", 0)):
                    eu = ew(x, c); y = v[c] if v and len(v) > c else None
                    if eu is not None: C[q + ": EUMETNET"] += 1; C["GREȘIT"] += y != eu or wis2.din_wis2(v, "VRTPUM"["VRTPUM".index({"ploaia": "P", "rafala": "R", "temperatura": "T", "vântul": "V"}[q])])
                    elif r[c] is not None: C[q + ": WIS2"] += 1; C["GREȘIT"] += y != r[c] or not wis2.din_wis2(v, {"ploaia": "P", "rafala": "R", "temperatura": "T", "vântul": "V"}[q])
                    else: C[q + ": lipsă în ambele"] += 1; C["GREȘIT"] += y is not None and not (x and len(x) > 9 and not m.get("c"))
                if v and v[4] is not None: T["vedere"] += v[4]
                a = ew(x, 4); T["asteptat"] += a if a is not None else r[4] or 0; T["ore cu ploaie în EUMETNET"] += a is not None
        R["ved"] = dict(C); R["mm"] = {k: round(z, 1) for k, z in T.items()}
    json.dump(R, open("/tmp/rez.json", "w"))


if sys.argv[1] == "copil":
    copil(sys.argv[2], int(sys.argv[3]), sys.argv[4]); sys.exit()
M, B = map(os.path.abspath, sys.argv[1:3]); rau = 0
for k, nume in enumerate(PASI):
    while datetime.now(timezone.utc).minute >= 56: __import__("time").sleep(20)      # main și ramura, în aceeași oră
    r = []
    for cod in (M, B):
        x = subprocess.run([sys.executable, os.path.abspath(__file__), "copil", cod, str(k), os.path.join(B, "drumuri_date/wis2/arhiva.json")], capture_output=True, text=True, env={**os.environ, "WIS2_MOD": "produse"})
        if x.returncode: sys.exit("%s\n%s" % (cod, x.stderr[-3000:]))
        r.append(json.load(open("/tmp/rez.json")))
    a, b = r; dif = sorted(n for n in set(a["f"]) | set(b["f"]) if a["f"].get(n) != b["f"].get(n)); ok = not dif and a["rec"] == b["rec"] and b["ved"].get("GREȘIT", 0) == 0 and b["mm"]["vedere"] == b["mm"]["asteptat"] and a["n"] == b["n"] and a["sr"] == b["sr"]; rau += not ok
    print("REV| %d. %s: %s | fișiere oficiale comparate cu main %d, diferite %s | comparații oficiale main %d, ramură %d | recuperate separat main %s, ramură %s" % (k, nume, "OK" if ok else "PICĂ", len(b["f"]), dif or 0, a["n"], b["n"], a["sr"], b["sr"])); print("REV|    vederea:", b["ved"]); print("REV|    ploaia, mm:", b["mm"])
print("REV| REZULTAT:", "PICĂ" if rau else "TOTUL TRECE"); sys.exit(bool(rau))
