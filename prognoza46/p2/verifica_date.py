"""Citește artefactele protocolului 2 și numără din manifeste, nu din jurnale: ce este valid pe mărime și perioadă; ce rulare ar fi fost aleasă la fiecare emitere. python verifica_date.py DOSAR. Fără scoruri."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import reguli as p
D = sys.argv[1]; P = lambda *a: print("VD|", *a, flush=True); M = {}; rul = {}
for f in sorted(glob.glob(D + "/**/icon2_*.npz", recursive=True)):
    r = dt.datetime.strptime(f[-14:-4], "%Y%m%d%H").replace(tzinfo=p.UTC)
    with np.load(f) as z:
        for m in json.loads(str(z["manifest"])):
            a = z["st_" + m["var"]]; k = r, m["var"], m["pas"]; ok = m["stare"] == "valid"
            if ok or k not in M: M[k] = (ok, m.get("motiv", ""), m.get("nedefinite", 0)); rul.setdefault(r, set())
        if "ploaie_ora" in z.files:
            q = z["ploaie_ora"]; assert q.shape == (42, 97, 177) and np.nanmin(q) >= 0; rul[r].add("ploaie" if np.isfinite(q).all() else "ploaie parțială")
c = collections.defaultdict(collections.Counter)
for (r, v, h), (ok, mo, nd) in M.items(): c[v][("valid" if ok else mo[:40])] += 1
P("ICON-EU, rulări", len(rul), min(rul), max(rul), "cu ploaia întreagă", sum("ploaie" in x for x in rul.values()));
for v, x in c.items(): P("  ", v, dict(x))
Z = sorted(glob.glob(D + "/**/radar2_*.npz", recursive=True)); n = collections.Counter(); adv = set()
for f in Z:
    with np.load(f) as z:
        for m in json.loads(str(z["manifest"])):
            n[m["camp"], m["stare"]] += 1
            if m["camp"] == "acrr" and m["stare"] == "valid": adv.add(dt.datetime.strptime(m["termen"], "%Y%m%d%H%M").replace(tzinfo=p.UTC))
        q = z["qi_rate"]; assert ((q <= 100) | (q == 255)).all() and (~np.isfinite(z["rate"]) | (z["rate"] >= 0)).all()
P("radar, zile", len(Z), dict(n))
E = [dt.datetime(2026, 7, 1, tzinfo=p.UTC) + 3 * k * p.H for k in range(92 * 8)]
for plus in (0, 1, 3):
    x = collections.Counter()
    for t in E:
        a, _ = p.alege("icon_eu", t, [r for r, s in rul.items() if "ploaie" in s], plus=plus); x["%d rulări" % len(a)] += 1
        for r in a: assert p.disponibila_de("icon_eu", r, plus) <= t
    P("emiteri", len(E), "întârziere +%d h, ICON-EU disponibil:" % plus, dict(x))
for n_, (a, b) in p.PERIOADE.items():
    e = [t for t in E if a <= t.date() <= b]
    if e: P("perioada", n_, a, b, "emiteri", len(e), "cu adevăr la +4, +5 și +6:", sum(all(t + L * p.H in adv for L in p.TERMENE) for t in e))
