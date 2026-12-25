"""Doar citește: versiunile corectate ale mesajelor ANM, regula „ultima publicată”, diferențele rămase față de EUMETNET și mesaje de probă."""
import base64, collections, json, re, sys
import numpy as np, eccodes as ec
import salveaza_wis2 as s, compara_wis2 as c                                    # rulează întâi salvarea și comparația
L = json.load(open("wis2/_lista.json")); G = collections.defaultdict(list)
for k, lm in L:
    n = k.rsplit("/", 1)[1]; m = re.match(r"WIGOS_(0-20000-0-15\d{3}|0-642-20000-15\d{3})_(\d{8}T\d{4})", n)
    if m: G[m.groups()].append((lm, n))
def citeste(n):
    L = [(k, v) for k, v in s.dec("wis2/" + n) if v not in (ec.CODES_MISSING_LONG, ec.CODES_MISSING_DOUBLE)]; return c.rand(L), {re.sub(r"^#\d+#", "", k): v for k, v in L}
print("V| stații", len({a for a, _ in G}), sorted({a for a, _ in G if not a.startswith("0-20000")}), "| ore-stație", len(G), "cu mai multe versiuni", sum(len(v) > 1 for v in G.values()))
dif, U, B = collections.Counter(), {}, []
for g, V in sorted(G.items()):
    V.sort(); R = [citeste(n) for _, n in V]; U[g] = R[-1][0]
    if len(V) > 1:
        a, b = R[0][0], R[-1][0]; ch = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]; dif["identice" if not ch else "diferă"] += 1
        for k in ch: dif[k + (": apare" if a.get(k) in (None, {}) else ": dispare" if b.get(k) in (None, {}) else ": se schimbă")] += 1
        if ch and len(B) < 6: B.append(V); print("V| exemplu", g, V, {k: (a.get(k), b.get(k)) for k in ch})
        us = [r[1].get("updateSequenceNumber") for r in R]; dif["updateSequence crește" if us == sorted(us) and us[0] != us[-1] else "updateSequence egal" if us[0] == us[-1] else "updateSequence altfel"] += 1
print("V| diferențe între prima și ultima versiune:", dict(dif)); print("V| tabele master:", collections.Counter(citeste(V[-1][1])[1].get("masterTablesVersionNumber") for V in list(G.values())[::40]))
A = c.A
def cmp(nume, i, cheia, tol):
    P = [(g[0], c.H(g[1]), A[g[0]][c.H(g[1])], r) for g, r in U.items() if len(A.get(g[0], {}).get(c.H(g[1])) or [0] * 10) <= 9 and A[g[0]][c.H(g[1])][i] is not None and cheia in r]
    D = [p for p in P if abs(p[3][cheia] - p[2][i]) > tol]; print("V| %s: %d perechi, %d diferite" % (nume, len(P), len(D))); return P, D
P, D = cmp("ploaia 1 h", 4, "ploaie 1 h", .051)
for w, t, x, r in D: print("V|   ", w, t, "arhivă", x[4], "WIS2", r["pr"], "| orele dinainte, arhivă", [(A[w].get(t[:11] + "%02d" % (int(t[11:]) - i)) or [None] * 5)[4] if int(t[11:]) >= i else (A[w].get("2026-12-23T%02d" % (24 + int(t[11:]) - i)) or [None] * 5)[4] for i in (1, 2)], "WIS2", [U.get((w, t.replace("-", "")[:9] + "%02d00" % (int(t[11:]) - i)), {}).get("ploaie 1 h") for i in (1, 2) if int(t[11:]) >= i])
P, D = cmp("rafala 1 h", 1, "rafală 1 h", .51)
for w, t, x, r in D[:12]: print("V|   ", w, t, "arhivă", x[1], "maxima perioadei", x[6:9], "WIS2", r["rafală 1 h"])
P, D = cmp("vânt", 0, "vânt", .51)
P, D = cmp("direcția la vânt ≥ 2 m/s", 3, "direcție", 0); P = [p for p in P if p[2][0] >= 2]; d = [abs((p[3]["direcție"] - p[2][3] + 180) % 360 - 180) for p in P]; print("V|   vânt ≥ 2 m/s: %d perechi, dif. maximă %.0f°, 95%% sub %.0f°; restul (vânt slab) %d" % (len(d), max(d), np.percentile(d, 95), 484 - len(d)))
pr = [r["pr"] for r in U.values() if r["pr"]]; print("V| urme sau valori mici:", collections.Counter(round(v, 2) for p in pr for k, v in p.items() if k == 1 and v < .35).most_common(8)); print("V| zăpadă:", sorted(collections.Counter(round(r["zăpadă cm"]) for r in U.values() if "zăpadă cm" in r).items())[:12])
al = [("0-20000-0-15310", "20261224T1200")] + sorted((g for g, r in U.items() if r["pr"].get(1, 0) > 1.5), key=lambda g: g[1])[:2] + sorted((g for g, r in U.items() if r.get("zăpadă cm", 0) > 5 and r.get("T", 0) < -5))[:2] + sorted(g for g, r in U.items() if "T" not in r)[:1] + sorted(g for g in U if g[0].startswith("0-642"))[:1]
for g in al:
    n = G[g][-1][1]; print("P|%s|%s|%s" % (n, base64.b64encode(open("wis2/" + n, "rb").read()).decode(), json.dumps(U[g], ensure_ascii=False)))
for V in B[:2]:
    for lm, n in V: print("P|%s|%s|%s" % (n, base64.b64encode(open("wis2/" + n, "rb").read()).decode(), json.dumps(citeste(n)[0], ensure_ascii=False)))
