"""Doar citește. Bilanțul pasului 1b în producție, pereche cu pereche (rulare, oră, termen, variabilă, stație), față de o copie de dinainte.
   Fiecare pereche care aștepta trebuie să fie într-un singur loc: încă în așteptare, numărată oficial, recuperată separat, păstrată sau
   abandonată după regulă. Sumele se refac aici din prognoze și măsurători, fără funcțiile de numărare din evaluare.py."""
import collections, glob, json, math, os, sys
import numpy as np
import evaluare as e
from schimb import apply_products

BAZA = sys.argv[1]; PICAT = []; N0 = lambda D: sum(a[0] for z in D.values() for a in z.values())
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)


def verifica(ce, ok, det=""):
    print("- %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else ""))
    if not ok:
        PICAT.append(ce)


def js(p):
    t = open(p, encoding="utf-8").read(); return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))


def fisiere(D, pref):
    """{(rulare): {(vt, lead, v, stație): (prognoza, încheiată)}}"""
    out = {}
    for p in sorted(glob.glob(os.path.join(D, pref + "*.npz"))):
        with np.load(p) as z:
            d = {k: z[k] for k in z.files}
        g = d.get("gata"); g = np.zeros((len(d["vt"]), 4, len(d["ids"])), bool) if g is None else g.copy(); g[np.asarray(d["done"], bool)] = True
        fara = d.get("fara"); x = out.setdefault(e.rulare("p_" + os.path.basename(p)[2:]), {}); ids = [str(i) for i in d["ids"]]
        for v, nm in enumerate(e.VARS):
            for k, i in zip(*(q.tolist() for q in np.nonzero(np.isfinite(d[nm])))):
                q = (int(d["vt"][k]), int(d["lead"][k]), v, ids[i]); inch = bool(g[k, v, i])
                x[q] = (float(d[nm][k, i]), (inch or x.get(q, (0, False, False))[1]), fara is not None and bool(fara[k, v, i]))
    return out


def evidenta(D):
    e.ED, ed = D, e.ED
    try:
        E = e.evid_citeste(); out = {}
        for rl in E["rulari"]:
            ids, ter, G = e.evid_scoate(E, rl); out[rl] = {(*ter[k], v, ids[i]) for k, v, i in zip(*(x.tolist() for x in np.nonzero(G)))}
        return out
    finally:
        e.ED = ed


def aduna(D, z, k, var, f, o):
    a = D.setdefault(z, {}).setdefault(k, e.blank(var)); a[0] += 1; a[1] += f - o; a[2] += (f - o) ** 2; a[3] += abs(f - o)
    if var == "P":
        for j, thr in enumerate(e.THR):
            a[4 + 4 * j + (0 if f >= thr and o >= thr else 1 if f >= thr else 2 if o >= thr else 3)] += 1


def dif(A, B, C):
    """grupele în care A − B (producția, acum minus înainte) nu este C (refăcut)"""
    out = []
    for z in set(A) | set(B) | set(C):
        for k in set(A.get(z, {})) | set(B.get(z, {})) | set(C.get(z, {})):
            v = k.split("|")[2]; a, b, c = (X.get(z, {}).get(k, e.blank(v)) for X in (A, B, C))
            if a[0] - b[0] != c[0] or [p - q for p, q in zip(a[4:], b[4:])] != list(c[4:]) or any(not math.isclose(a[i] - b[i], c[i], rel_tol=1e-6, abs_tol=2e-2) for i in (1, 2, 3)):
                out.append((z, k, a[0] - b[0], c[0]))
    return out


J = lambda D, nm: e.load_json(os.path.join(D, nm), {}); ED0 = os.path.join(BAZA, "drumuri_date", "evaluare"); ED1 = e.ED
u0, u1 = (js(os.path.join(p, "index.js"))["updated"] for p in (os.path.join(BAZA, "drumuri_date", "evaluare_pagina"), e.OUTE))
print("## Bilanțul recuperării\n\n- Evaluarea din copie: %s; cea de acum: %s" % (u0, u1))
S = json.load(open(e.STORE, encoding="utf-8")); B = J(ED1, "buletin_ore.json"); ACUM = e.datetime.strptime(u1, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=e.timezone.utc)
h = collections.defaultdict(lambda: [0, 0, 0])
for w, r in S.items():
    if not w.startswith("_"):
        for t, x in r.items():
            h[t][0] += len(x) <= 9 and x[2] is not None; h[t][1] += len(x) <= 9 and x[4] is not None; h[t][2] += len(x) > 9 and x[2] is not None
print("- Observațiile din arhivă, pe ore UTC (T EUMETNET / ploaie EUMETNET / T din buletin): " + "; ".join("%s %d/%d/%d" % (t[5:], *h[t]) for t in sorted(h)[-40:]))
P0, P1, NN0, NN1, E0, E1 = fisiere(ED0, "p_"), fisiere(ED1, "p_"), fisiere(ED0, "n_"), fisiere(ED1, "n_"), evidenta(ED0), evidenta(ED1)
print("- Fișiere: p_ %d → %d rulări; n_ %d → %d rulări" % (len(P0), len(P1), len(NN0), len(NN1)))
lim_c = max(e.copie_lim(), J(ED1, "refacut.json").get("lim", 0)); C, ORE, RELE = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter(); of, rc = {}, {}; ex = collections.defaultdict(list)
opr = {}
for rl, X in list(P0.items()) + [(r, x) for r, x in NN0.items() if r not in P0]:
    src, name = rl.split("_")[:2]; Y = {**NN0.get(rl, {}), **X}
    for q, (f, inch, fara) in Y.items():
        vt, ld, v, st = q; lab = e.bucket(src, ld); var = e.VARS[v]; veche_n = q in NN0.get(rl, {})
        if lab is None or vt <= lim_c or (inch or q in E0.get(rl, ())) and not (veche_n and not NN0[rl][q][1]):
            continue                                  # încheiată deja înainte de copie
        C["pereche urmărită"] += 1; t = e.from_ep_h(vt); hh = e.hkey(t); r = S.get(st, {}).get(hh); var_o = e.obs_value(S.get(st), t, var)
        bul = (r[2] if r and len(r) > 9 else (B.get(hh) or {}).get(st)) if var == "T" else None
        p1, n1 = P1.get(rl, {}).get(q), NN1.get(rl, {}).get(q); inchisa = p1[1] if p1 else q in E1.get(rl, ())
        if not veche_n and not inchisa:
            stare = "încă în așteptare" if p1 else "PIERDUTĂ"
            if p1 and p1[0] != f:
                stare = "PROGNOZĂ SCHIMBATĂ"
            if p1 and ACUM > t + e.timedelta(hours=e.GIVE_UP_H):
                stare = "TREBUIA ÎNCHISĂ"
            if n1:
                RELE["și în așteptare, și păstrată"] += 1
        elif n1 and not n1[1]:
            stare = "păstrată (n_), așteaptă măsurătoarea"
            if n1[0] != f:
                stare = "PROGNOZĂ SCHIMBATĂ"
            if bul is not None or var_o is not None:
                RELE["păstrată deși măsurătoarea există"] += 1
        elif p1 and p1[2]:
            stare = "arhivare amânată (fara)"
        else:                                         # închisă și nu mai așteaptă: numărată oficial, recuperată sau abandonată după regulă
            if hh not in opr:
                opr[hh] = e.ora_oprita(S, hh)
            k = "%s|%s|%s|%s" % (src, name, var, lab); z = t.strftime("%Y-%m-%d")
            if var_o is not None and not (n1 or veche_n):
                stare = "numărată oficial"; aduna(of, z, k, var, f, var_o)
            elif var_o is not None:
                stare = "recuperată din EUMETNET târziu"; aduna(rc.setdefault("eumetnet_tarziu", {}), z, k, var, f, var_o)
            elif bul is not None and opr[hh]:
                stare = "recuperată din buletin"; aduna(rc.setdefault("buletin", {}), z, k, var, f, bul)
            else:
                stare = "abandonată, oră fără oprire" if not opr[hh] else "PIERDUTĂ la o oră de oprire"
        C[stare] += 1; ORE[hh][stare + " " + var] += 1
        if stare.isupper() or stare.split()[0].isupper():
            ex[stare].append((rl, hh, ld, var, st))
print("\n| Unde e perechea acum | Câte |\n|---|---|"); [print("| %s | %d |" % x) for x in C.most_common()]
print("\n- Pe ore (numai ce s-a închis): " + "; ".join("%s: %s" % (t, ", ".join("%s %d" % x for x in sorted(c.items()))) for t, c in sorted(ORE.items()) if any(not s.startswith("încă") for s in c)))
D0, D1 = J(ED0, "zile.json"), J(ED1, "zile.json"); et = lambda D: {z: {k: a for k, a in x.items() if k.split("|")[1] != "galati" and any(l == k.split("|")[3] for _, _, l in e.BUCKETS[k.split("|")[0]])} for z, x in D.items() if z in D1}
verifica("Nicio pereche pierdută sau schimbată", not ex, {k: (len(v), v[:3]) for k, v in ex.items()} or "%d perechi urmărite" % C["pereche urmărită"])
verifica("Nicio pereche în două locuri", not RELE, dict(RELE) or "")
x = dif(et(D1), et(D0), et(of)); verifica("Statisticile oficiale: exact perechile numărate oficial, o dată", not x, x[:5] or "%d adăugate" % N0(of))
R0, R1 = J(ED0, "recuperat.json"), J(ED1, "recuperat.json"); verifica("recuperat.json și copia sunt la fel", R1 == J(ED1, "recuperat_copie.json"))
for s in sorted({q for R in (R0, R1) for z in R.values() for q in z} | set(rc)):
    A, B_ = ({z: y[s] for z, y in R.items() if s in y} for R in (R1, R0)); c = rc.get(s, {})
    x = dif(A, B_, c); verifica("Recuperat separat, sursa „%s”: exact perechile refăcute, o dată" % s, not x, x[:5] or "%d adăugate" % N0(c))
verifica("Nicio tranzacție neterminată", not [q for q in os.listdir(ED1) if "tranzac" in q])
semn = e.evid_semn(); verifica("Evidența și copia ei corespund", bool(semn) and all(e.hashlib.sha256(open(os.path.join(ED1, n), "rb").read()).hexdigest() == semn["sha256"] for n in e.EVID))
w0, w1 = (js(os.path.join(p, "ponderi.js"))["var"] for p in (os.path.join(BAZA, "drumuri_date", "evaluare_pagina"), e.OUTE)); x = [(v, m) for v in w1 for m in w1[v] if w0.get(v, {}).get(m) != w1[v][m]]
print("- Ponderi diferite față de copie: %d %s" % (len(x), x[:8]))
print("\nREZULTAT: %s" % ("PICAT " + str(PICAT) if PICAT else "NU E ÎNCĂ O EVALUARE NOUĂ" if u0 == u1 else "TOTUL TRECE")); sys.exit(1 if PICAT else 0)
