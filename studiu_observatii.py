"""Studiu care doar citește: ce comparații sunt expuse la oprirea EUMETNET din 24.12.2026 și ce surse le-ar putea completa."""
import collections, copy, json, os, re, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np
import evaluare as e
from schimb import apply_products

UTC = timezone.utc
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
S = json.load(open(e.STORE, encoding="utf-8")); ACUM = datetime.now(UTC)
print("Acum", ACUM.strftime("%Y-%m-%dT%H:%MZ"), "stații", len(S))


def get(u, t=90, n=None):
    r = urllib.request.Request(u, headers={"User-Agent": "HartiMeteo/1.0 (ionutbordeianu.github.io)"})
    with urllib.request.urlopen(r, timeout=t) as f:
        return f.read() if n is None else f.read(n)


def incearca(f):
    try:
        f()
    except Exception as x:
        print("NU A MERS:", type(x).__name__, str(x)[:300])


RP = {"1": 6, "2": 12, "3": 18, "4": 24, "5": 1, "6": 2, "7": 3, "8": 9, "9": 15}


def synop(m):
    g = m.replace("=", " ").split()
    if len(g) < 5 or g[0] != "AAXX" or "NIL" in g:
        return None
    iw, ir, r = g[1][4], g[3][0], {"P": {}, "G": {}}
    sec = 1
    f = g[4]
    if re.fullmatch(r"[\d/]\d{4}", f):
        r["W"] = int(f[3:]) * (1 if iw in "01" else .514444)
    for x in g[5:]:
        if x in ("222", "333", "444", "555") or x.startswith("222"):
            sec = int(x[0]); continue
        if sec == 1 and re.fullmatch(r"1[01]\d{3}", x) and "T" not in r:
            r["T"] = int(x[2:]) / 10 * (-1 if x[1] == "1" else 1)
        if sec in (1, 3) and re.fullmatch(r"6\d{3}[1-9]", x):
            v = int(x[1:4]); r["P"][RP[x[4]]] = 0 if v == 990 else (v - 990) / 10 if v > 990 else float(v)
        if sec == 3 and re.fullmatch(r"91[01]\d\d", x):
            r["G"][x[:3]] = int(x[3:])
    if ir == "3":
        r["P"][0] = 0.0
    return r


def dt(h):
    return datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=UTC)


def plus(h, k):
    return (dt(h) + timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def main():
    h0 = min(min(r) for r in S.values() if r); t = get("https://www.ogimet.com/cgi-bin/getsynop?begin=%s00&end=%s&state=Rom" % (re.sub(r"\D", "", h0), ACUM.strftime("%Y%m%d%H%M")), 240).decode("latin1")
    O, IR, brut = {}, collections.Counter(), {}
    for x in t.splitlines():
        x = x.split(",", 6)
        if len(x) == 7 and x[5] == "00":
            k = "0-20000-0-" + x[0], "%s-%s-%sT%s" % tuple(x[1:5]); r = synop(x[6])
            if r:
                O[k] = r; brut[k] = x[6]; IR[x[6].split()[3][0]] += 1
    st = sorted({k[0] for k in O}); print("Ogimet de la", h0, "| mesaje", len(O), "| stații", len(st), "| zile", len({k[1][:10] for k in O}), "| indicatorul iR:", dict(IR))
    nume = {str(a): b for a, b in zip(e.stations()[0], e.stations()[3])}

    def og(w, h, v):
        """(valoarea, felul): fără presupuneri; ce nu e raportat rămâne None"""
        r = O.get((w, h))
        if not r:
            return None, "fără mesaj"
        if v in "TW":
            return r.get(v), "direct"
        p = r["P"]
        if 1 in p:
            return p[1], "1h"
        if 3 in p:
            if p[3] == 0:
                return 0.0, "3h=0"
            z = [og(w, plus(h, -i), v)[0] for i in (1, 2)]
            if None in z:
                return None, "3h, lipsesc orele dinainte"
            d = round(p[3] - sum(z), 1)
            return (max(0.0, d), "3h−2h" if d >= 0 else "3h−2h negativ")
        return (0.0, "iR=3") if 0 in p else (None, "nu e raportată")

    def eu(w, h, v):
        return e.obs_value(S.get(w), dt(h), v)

    print("\n### A. Ploaia orei: Ogimet față de EUMETNET, toată arhiva")
    F, L, lipsa = collections.defaultdict(list), [], collections.Counter()
    for w in st:
        for h, r in S.get(w, {}).items():
            y = eu(w, h, "P"); x, f = og(w, h, "P")
            if y is not None and x is not None:
                F[f].append((x, y)); L.append((x, y, w, h, f))
            elif y is not None:
                lipsa[f, "ploaie" if y >= .1 else "zero"] += 1
    for f, z in sorted(F.items()):
        print("- %s: n %d, identice %d, cu ploaie la EUMETNET %d, zero fals %d, ploaie falsă %d" % (f, len(z), sum(abs(x - y) < .051 for x, y in z), sum(y >= .1 for x, y in z), sum(y >= .1 and x < .1 for x, y in z), sum(x >= .1 and y < .1 for x, y in z)))
    for a, b in ((0, .1), (.1, 1), (1, 5), (5, 1e9)):
        z = [(x, y) for x, y, *_ in L if a <= y < b]
        if z:
            print("- EUMETNET între %g și %g mm: n %d, identice %d, zerouri false %d, diferența maximă %.1f, suma EUMETNET %.1f, suma Ogimet %.1f" % (a, b, len(z), sum(abs(x - y) < .051 for x, y in z), sum(y >= .1 and x < .1 for x, y in z), max(abs(x - y) for x, y in z), sum(y for _, y in z), sum(x for x, _ in z)))
    print("- are EUMETNET, nu are Ogimet:", dict(lipsa))
    print("- nepotriviri:", [(nume.get(w), h, "Ogimet", x, "EUMETNET", y, f, brut[w, h][:150]) for x, y, w, h, f in L if abs(x - y) > .051][:15])
    q = collections.defaultdict(lambda: [0, 0, 0])
    for x, y, w, h, f in L:
        q[h[:10]][0] += 1; q[h[:10]][1] += y >= .1; q[h[:10]][2] += abs(x - y) > .051
    print("- pe zile (perechi, cu ploaie, diferite):", {k: v for k, v in sorted(q.items())})
    tr = [(k, eu(k[0], k[1], "P")) for k, m in brut.items() if re.search(r" 6990[57]", m.split(" 555 ")[0])]
    print("- urme de ploaie (990):", len(tr), "valorile EUMETNET la aceleași ore:", dict(collections.Counter(str(y) for _, y in tr)))

    print("\n### B. Control intern: totalurile de 6 și 12 ore din mesaj față de suma orelor")
    for nm, ok in (("înainte de oprire", lambda h: h <= "2026-12-24T02" and not "2026-12-22T11" <= h <= "2026-12-23T10"), ("oprirea din 22.12", lambda h: "2026-12-22T11" <= h <= "2026-12-23T10"), ("oprirea din 24.12", lambda h: h >= "2026-12-24T03")):
        n = bune = ud = 0; rau = []
        for (w, h), r in O.items():
            if ok(h):
                for d in (6, 12):
                    if d in r["P"]:
                        z = [og(w, plus(h, -i), "P")[0] for i in range(d)]
                        if None not in z:
                            n += 1; ud += r["P"][d] > 0; g = abs(sum(z) - r["P"][d]) <= (.051 if r["P"][d] < 1 else .51); bune += g
                            if not g:
                                rau.append((nume.get(w), h, d, r["P"][d], round(sum(z), 1)))
        print("- %s: %d totaluri, %d cu ploaie, %d se potrivesc; altfel: %s" % (nm, n, ud, bune, rau[:8]))

    print("\n### C. Ponderile: efectul adăugării orelor lipsă (24.12, 03–17 UTC), aceeași formulă")
    D = e.load_json(os.path.join(e.ED, "zile.json"), {}); gr = {}
    for nm in os.listdir(e.ED):
        if nm.startswith("p_") and nm.endswith(".npz"):
            gr.setdefault(e.rulare(nm), []).append(e.citeste(os.path.join(e.ED, nm)))
    gr = {k: e.uneste(v) for k, v in gr.items()}

    def cu(obs, h1, h2, deschise=True, baza=None):
        X = copy.deepcopy(D if baza is None else baza); nr = dict.fromkeys(e.VARS, 0)
        for rl, d in gr.items():
            src, name = rl.split("_")[:2]; ids = [str(x) for x in d["ids"]]; Q = e.cu_prognoza(d); Q &= ~d["gata"] if deschise else d["gata"]
            for k in range(len(d["vt"])):
                h = e.hkey(e.from_ep_h(d["vt"][k])); lab = e.bucket(src, int(d["lead"][k]))
                if not h1 <= h <= h2 or lab is None:
                    continue
                for iv, v in enumerate(e.VARS):
                    y = np.array([obs(w, h, v) for w in ids], float); m = Q[k, iv] & np.isfinite(y)
                    if m.any():
                        f = d[v][k].astype(float); nr[v] += int(m.sum())
                        e.add(X.setdefault(h[:10], {}).setdefault("%s|%s|%s|%s" % (src, name, v, lab), e.blank(v)), v, f[m] - y[m], f[m], y[m])
        return X, nr

    def bul(w, h, v):
        r = (S.get(w) or {}).get(h); return r[2] if v == "T" and r and len(r) > 9 else None
    ogm = lambda w, h, v: None if v == "G" else og(w, h, v)[0]
    ogm_kmh = lambda w, h, v: ogm(w, h, v) * 3.6 if v == "W" and ogm(w, h, v) is not None else ogm(w, h, v)
    amb = lambda w, h, v: ogm_kmh(w, h, v) if ogm_kmh(w, h, v) is not None else bul(w, h, v)
    zero = lambda w, h, v: 0.0 if v == "P" and ogm(w, h, v) is not None else None
    golzero = lambda w, h, v: (ogm(w, h, v) or 0.0) if v == "P" else None
    p0 = e.weights(D); print("- acum:", {v: p0["var"][v] for v in p0["var"]})
    for nm, f in (("Ogimet T, W, P + temperatura din buletin", amb), ("numai Ogimet", ogm_kmh), ("GREȘIT: toată ploaia Ogimet pusă 0", zero), ("GREȘIT: 0 la stațiile fără date", golzero)):
        X, nr = cu(f, "2026-12-24T03", "2026-12-24T17"); p1 = e.weights(X)
        dv = {v: max(((abs(p1["var"][v][m] - x), m, x, p1["var"][v][m]) for m, x in p0["var"][v].items())) for v in p0["var"]}
        dg = max((abs(p1["grupe"][v][l].get(m, 0) - x), v, l, m) for v in p0["grupe"] for l in p0["grupe"][v] for m, x in p0["grupe"][v][l].items())
        print("- %s: adăugate %s; schimbarea maximă pe variabilă: %s; pe grupe: %.4f (%s)" % (nm, nr, {v: "%.4f (%s %.4f→%.4f)" % x for v, x in dv.items()}, dg[0], ", ".join(dg[1:])))

    print("\n### D. Cele 23 de stații reprezintă rețeaua? Aceleași ore deja evaluate, EUMETNET la toate stațiile față de numai cele 23")
    H = sorted({h for r in S.values() for h in r}); h1, h2 = "2026-12-22T23", "2026-12-24T02"
    for nm, f in (("toate", eu), ("cele 23", lambda w, h, v: eu(w, h, v) if w in st else None)):
        X, nr = cu(f, h1, h2, deschise=False, baza={}); rez = {}
        for v in "TWP":
            tot = {}
            for z in X.values():
                for k, a in z.items():
                    s_, m, vv, _ = k.split("|")
                    if s_ == "modele" and vv == v and m in e.ALL_MODELS:
                        q = tot.setdefault(m, [0, 0.]); q[0] += a[0]; q[1] += a[2]
            inv = {m: n / se for m, (n, se) in tot.items() if n >= 200 and se > 0}; rez[v] = {m: (round(x / sum(inv.values()), 3), round(inv[m] ** -.5, 2)) for m, x in sorted(inv.items())}
        print("-", nm, nr, "(pondere, RMSE):", rez)
    print("ore în arhivă:", len(H), H[0], H[-1])


incearca(main)
