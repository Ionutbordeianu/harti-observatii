"""Pasul 1b față de codul din producție, pe o succesiune în care apar comparații oficiale noi. Nu face nicio cerere în rețea.
     python comparatie_productie.py              → stare sintetică (se poate rula oriunde)
     python comparatie_productie.py --stare DIR  → DIR = drumuri_date/evaluare, cu arhiva_orara.json în dosarul curent
   evaluare.py = producția (main 0052794); p1b_evaluare.py = pasul 1b (ramura pas1b)."""
import collections, copy, json, os, shutil, sys, tempfile
from datetime import datetime, timedelta, timezone
from unittest import mock
import numpy as np
import evaluare as v
import p1b_evaluare as b
import p1b_ogimet as og

UTC = timezone.utc; PICAT = []; T = tempfile.mkdtemp(); q = np.random.default_rng(7)
T0 = datetime(2026, 12, 24, 3, tzinfo=UTC)                                     # prima oră a opririi


def verifica(n, ok, d=""):
    print("-", "✅" if ok else "❌", n, d); PICAT.extend([] if ok else [n])


def ceas(m, t):
    class C(datetime):
        @classmethod
        def now(cls, tz=None):
            return t
    return mock.patch.object(m, "datetime", C)


def ruleaza(m, ed, t, S):
    with mock.patch.object(m, "ED", ed), ceas(m, t):
        m.aplica_tranzactia(); m.evid_porneste(); D, H = m.load_json(ed + "/zile.json", {}), m.load_json(ed + "/ore.json", {}); return m.verify(S, D, H)


def oficial(ed):
    x = {n: open(os.path.join(ed, n), "rb").read() for n in ("zile.json", "ore.json", "evidenta.json")}
    for n in sorted(os.listdir(ed)):
        if n.startswith("p_"):
            with np.load(os.path.join(ed, n)) as z:
                x[n] = {k: z[k].tobytes() for k in z.files}
    return x


def pe_var(ed):
    c = collections.Counter()
    for z in json.load(open(ed + "/zile.json")).values():
        for k, a in z.items():
            s = k.split("|")
            if s[1] != "galati" and s[3] not in ("2–4 h", "4–6 h"):
                c[s[2]] += a[0]
    return c


def rec(ed):
    c = collections.Counter()
    with mock.patch.object(b, "ED", ed):
        for z in b.rec_citeste().values():
            for s, x in z.items():
                for k, a in x.items():
                    c["%s %s" % (s, k.split("|")[2])] += a[0]
    return dict(sorted(c.items()))


if "--stare" in sys.argv:
    if os.path.exists("_produse/complet"):
        from schimb import apply_products
        apply_products(v.HERE)
    ED0 = sys.argv[sys.argv.index("--stare") + 1]; S0 = json.load(open(v.STORE, encoding="utf-8")); fel = "stare reală"
else:
    ED0 = T + "/sintetic"; fel = "stare sintetică"; ids = [str(x) for x in v.stations()[0]]; S0 = {i: {} for i in ids}
    with mock.patch.object(v, "ED", ED0), ceas(v, T0):
        os.makedirs(ED0); v.evid_porneste()
        for run in range(-24, 13, 6):
            for m in ("ICON", "GFS", "UKMO"):
                r = v.ep_h(T0) + run; L = list(range(1, 49)); v.save_pending("modele", m, str(r), ids, [r + x for x in L], L, {x: q.uniform(-1, 8, (48, len(ids))) for x in v.VARS}, [1] * 48)
        v.save_json(ED0 + "/zile.json", {}); v.save_json(ED0 + "/ore.json", {})
IDS = sorted(S0)


def rand(h, i, plin):
    """rândul unei ore: temperatura și vântul reale din buletin, unde există; restul inventat, fiindcă EUMETNET nu a trimis orele acestea"""
    r = (S0.get(i) or {}).get(h) or []; t = r[2] if len(r) > 2 and r[2] is not None else round(float(q.uniform(-5, 12)), 1); w = r[0] if r and r[0] is not None else float(q.integers(0, 9))
    return [w, w + 3 if q.random() < .6 else None, t, 90.0, round(max(0.0, float(q.normal(-.3, .6))), 1), t - 1, None, None, None] if plin else [w, None, t, 90.0, None, t - 1, None, None, None, "buletin"]


for scenariu in ("EUMETNET revine după 20 h și aduce orele de la 09 UTC încolo, unele numai la o parte din stații", "EUMETNET revine cu goluri: ore întregi lipsă, ploaia sosește cu 6 h după temperatură"):
    print("\n###", fel, "|", scenariu); A, B = tempfile.mkdtemp(dir=T) + "/a", tempfile.mkdtemp(dir=T) + "/b"; shutil.copytree(ED0, A); shutil.copytree(ED0, B); primul = scenariu.startswith("EUMETNET revine după")
    ore = [T0 + timedelta(hours=k) for k in range(40)]; plan = {}
    for k, t in enumerate(ore):
        h = v.hkey(t); full = {i: rand(h, i, True) for i in IDS}; bul = {i: rand(h, i, False) for i in IDS}
        if primul:
            vine = None if k < 6 else max(t + timedelta(hours=1), T0 + timedelta(hours=20)); parte = .4 if k in (8, 9) else 1.0
        else:
            vine = None if k % 5 == 0 else t + timedelta(hours=2 + (k % 4) * 5); parte = .97
        plan[h] = (t, full, bul, vine, {i for i in IDS if q.random() < parte})
    tot = 0; r0 = {}; w_ok = True
    for pas in range(2, 72, 5 if primul else 4):
        t = T0 + timedelta(hours=pas, minutes=38); S = copy.deepcopy(S0)
        for h, (th, full, bul, vine, are) in plan.items():
            if th > t:
                continue
            for i in IDS:
                if vine and vine <= t and i in are:
                    x = list(full[i])
                    if not primul and t < vine + timedelta(hours=6):
                        x[4] = None
                    S.setdefault(i, {})[h] = x
                elif th > T0:
                    S.setdefault(i, {})[h] = list(bul[i])                       # ora 03 lipsește și din buletin, ca în realitate
                else:
                    S.setdefault(i, {}).pop(h, None)
        p0 = pe_var(A); nv, nb = ruleaza(v, A, t, S), ruleaza(b, B, t, S); tot += nb; dif = {x: n - p0[x] for x, n in pe_var(B).items() if n - p0[x]}; r1 = rec(B)
        verifica(t.strftime("%d.%m %H:%M"), nv == nb and oficial(A) == oficial(B), "| oficiale noi: %d %s | recuperate separat până acum: %s" % (nb, dif, r1)); w_ok &= all(r1.get(k, 0) >= x for k, x in r0.items()); r0 = r1
    verifica("Au apărut comparații oficiale noi", tot > 0, tot); verifica("S-au recuperat și perechi pierdute oficial", sum(r0.values()) > 0, r0); verifica("Ce s-a recuperat nu scade", w_ok)
    x, y = (json.load(open(d + "/" + n)) for d, n in ((A, "zile.json"), (B, "zile.json")))
    with ceas(b, t), ceas(v, t):
        verifica("Ponderile și clasamentul identice", v.weights(x) == b.weights(y) and v.ranking(x, {}) == b.ranking(y, {}))
    n = ruleaza(b, B, t, S); verifica("Reluarea aceleiași evaluări nu numără nimic", n == 0 and rec(B) == r0)
verifica("Ogimet a rămas oprit", not og.ACTIV and not os.path.exists(B + "/ogimet.json"))
print("REZULTAT", "PICAT " + str(PICAT) if PICAT else "TOTUL TRECE"); shutil.rmtree(T); sys.exit(1 if PICAT else 0)
