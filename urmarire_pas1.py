"""Urmărirea pasului 1 după integrare. Doar citește starea producției și o compară cu copia de siguranță de dinainte de integrare.
   Sumele adăugate de producție se refac aici separat, din perechi prognoză–măsurătoare puse într-o mulțime (deci fără dubluri)."""
import glob
import hashlib
import json
import math
import os
import sys

import numpy as np

import evaluare as e
from proba_pas1 import PICAT, scrie, sume, verifica
from schimb import apply_products

BAZA = sys.argv[1] if len(sys.argv) > 1 else "_baza"
ED0, OUT0 = (os.path.join(BAZA, "drumuri_date", x) for x in ("evaluare", "evaluare_pagina"))


def js(p):
    t = open(p, encoding="utf-8").read(); return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))


def fisiere(D):
    g = {}
    for p in sorted(glob.glob(os.path.join(D, "p_*.npz"))):
        g.setdefault(e.rulare(os.path.basename(p)), []).append(e.citeste(p))
    return g


def inchise(d):
    """{(ora, termen, variabilă, stație): prognoza} pentru perechile încheiate, și toate prognozele fișierului"""
    G, F = e.stare(d), e.cu_prognoza(d); ids = [str(x) for x in d["ids"]]; vt, ld = d["vt"].tolist(), d["lead"].tolist()
    f = {}
    for k, v, i in zip(*(x.tolist() for x in np.nonzero(F))):
        f[vt[k], ld[k], v, ids[i]] = float(d[e.VARS[v]][k, i])
    return {(vt[k], ld[k], v, ids[i]) for k, v, i in zip(*(x.tolist() for x in np.nonzero(G)))}, f


def main():
    scrie("## Pasul 1 în producție\n")
    if os.path.exists("_produse/complet"):
        apply_products(e.HERE)
    m0, m1 = js(os.path.join(OUT0, "index.js")), js(os.path.join(e.OUTE, "index.js"))
    scrie("- Evaluarea de dinainte: %s; evaluarea de acum: %s" % (m0["updated"], m1["updated"]))
    if m1["updated"] == m0["updated"]:
        scrie("- NU E ÎNCĂ O EVALUARE NOUĂ"); return
    D0, D1 = e.load_json(os.path.join(ED0, "zile.json"), {}), e.load_json(os.path.join(e.ED, "zile.json"), {})
    verifica("Arhiva trece validarea", e.arhiva_gresita(D1) is None, e.arhiva_gresita(D1) or "%d zile" % len(D1))
    verifica("Nicio zi și nicio sumă pierdută sau micșorată", all(z in D1 and k in D1[z] and D1[z][k][0] >= a[0] for z in D0 for k, a in D0[z].items()), "%d → %d zile" % (len(D0), len(D1)))
    verifica("Arhiva publicată este cea din memorie", e.load_json(os.path.join(e.OUTE, "zile.json"), {}) == D1)
    semn = e.evid_semn(); h = [hashlib.sha256(open(os.path.join(e.ED, n), "rb").read()).hexdigest() if os.path.exists(os.path.join(e.ED, n)) else None for n in e.EVID]
    verifica("Evidența, copia și semnul corespund", bool(semn) and h[0] == h[1] == semn.get("sha256"))
    verifica("Nicio tranzacție neterminată, nicio pierdere de evidență", not [x for x in os.listdir(e.ED) if "tranzac" in x or x == "refacut.json"])
    E = e.evid_citeste(); P0, P1 = fisiere(ED0), fisiere(e.ED)
    verifica("Un singur fișier pentru fiecare rulare", all(len(x) == 1 for x in P1.values()), "%d rulări, %d fișiere" % (len(P1), sum(map(len, P1.values()))))
    pierdute = [r for r in P0 if r not in P1 and r not in E["rulari"]]
    verifica("Fiecare prognoză care aștepta e încă în așteptare sau în evidență", not pierdute, pierdute[:5] or "%d în așteptare înainte; acum %d în așteptare, %d încheiate" % (len(P0), len(P1), len(E["rulari"])))

    S = json.load(open(e.STORE, encoding="utf-8")); lim = e.copie_lim(); add, orfane, schimbate, nenum, acum = {}, 0, 0, 0, e.ep_h(e.datetime.strptime(m1["updated"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=e.timezone.utc))
    for rl in set(P0) | set(P1) | set(E["rulari"]):
        g0, g1, f0, f1 = set(), set(), {}, {}
        for d in P0.get(rl, []):
            g, f = inchise(d); g0 |= g; f0.update(f)
        for d in P1.get(rl, []):
            g, f = inchise(d); g1 |= g; f1.update(f)
        for q in f0:                                     # prognoza reținută nu are voie să se piardă sau să se schimbe cât așteaptă
            if rl in P1 and q not in f1:
                schimbate += 1
        ev = e.evid_scoate(E, rl)
        if ev:
            ids, ter, G = ev; g1 |= {(*ter[k], v, ids[i]) for k, v, i in zip(*(x.tolist() for x in np.nonzero(G)))}
        verif = {**f0, **f1}; orfane += rl not in P0 and rl not in P1
        src, name = rl.split("_")[:2]
        for q in verif:
            vt, ld, v, st = q; lab = e.bucket(src, ld)
            if lab is None or q in g0 or vt <= lim or vt > acum - e.OBS_DELAY_H:
                continue
            t = e.from_ep_h(vt); o = e.obs_value(S.get(st), t, e.VARS[v])
            if q not in g1:
                nenum += o is not None and vt > acum - e.GIVE_UP_H; continue
            if o is None:
                continue
            f = verif[q]; k = "%s|%s|%s|%s" % (src, name, e.VARS[v], lab)
            a = add.setdefault(t.strftime("%Y-%m-%d"), {}).setdefault(k, e.blank(e.VARS[v]))
            a[0] += 1; a[1] += f - o; a[2] += (f - o) ** 2; a[3] += abs(f - o)
            if e.VARS[v] == "P":
                for j, thr in enumerate(e.THR):
                    a[4 + 4 * j + (0 if f >= thr and o >= thr else 1 if f >= thr else 2 if o >= thr else 3)] += 1
    et = {(s, l) for s, L in e.BUCKETS.items() for _, _, l in L}
    rele, reale, tot = [], 0, 0
    for z in D1:
        for k, x in D1[z].items():
            c = k.split("|")
            if c[1] == "galati" or (c[0], c[3]) not in et:
                continue
            b = D0.get(z, {}).get(k, e.blank(c[2])); a = add.get(z, {}).get(k, e.blank(c[2])); tot += 1
            if x[0] != b[0] + a[0] or x[4:] != [p + q for p, q in zip(b[4:], a[4:])]:
                rele.append((z, k, x[0] - b[0], a[0]))
            elif any(not math.isclose(x[i], b[i] + a[i], rel_tol=1e-6, abs_tol=1e-3) for i in (1, 2, 3)):
                reale += 1
    s0, s1, sa = sume(D0), sume(D1), sume(add)
    scrie("\n| | Înainte | Acum | Adăugat de producție | Refăcut separat, fiecare pereche o dată |\n|---|---|---|---|---|")
    for v in e.VARS:
        scrie("| %s | %d | %d | %d | %d |" % (v, s0[v], s1[v], s1[v] - s0[v], sa[v]))
    verifica("Numărul comparațiilor adăugate e exact cel refăcut separat (nimic dublat, nimic pierdut)", not rele, rele[:6] or "%d grupe" % tot)
    verifica("Sumele erorilor corespund", reale == 0, "%d grupe diferite" % reale)
    verifica("Nicio pereche cu măsurătoare sosită nu a rămas nenumărată", nenum == 0, nenum)
    verifica("Prognozele în așteptare nu au pierdut termene", schimbate == 0, schimbate)
    scrie("- Rulări încheiate văzute doar în evidență: %d" % orfane)
    h = {}
    for r in S.values():
        for hh, a in r.items():
            x = h.setdefault(hh, [0, 0]); x[0 if len(a) <= 9 else 1] += 1
    scrie("- Ultimele ore în arhiva de observații (EUMETNET, buletin): " + ", ".join("%s %d/%d" % (k[5:], *h[k]) for k in sorted(h)[-16:]))
    if not os.path.exists(os.path.join(OUT0, "ponderi.js")):
        return
    w0, w1 = js(os.path.join(OUT0, "ponderi.js")), js(os.path.join(e.OUTE, "ponderi.js"))
    dif = [(v, m, w0["var"].get(v, {}).get(m), x) for v, w in w1["var"].items() for m, x in w.items() if w0["var"].get(v, {}).get(m) != x]
    scrie("- Ponderi: %d valori, diferite față de înainte: %d %s" % (sum(map(len, w1["var"].values())), len(dif), dif[:12]))


main()
scrie("\nREZULTAT: %s" % ("PICAT " + str(PICAT) if PICAT else "TOTUL TRECE"))
sys.exit(1 if PICAT else 0)
