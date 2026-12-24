"""Pasul 1b pe o copie a stării reale, față de codul din producție. Doar citește; nimic nu se salvează."""
import collections, json, os, shutil, tempfile, time
from datetime import datetime, timezone
import numpy as np
import evaluare as v
import p1b_evaluare as b
from schimb import apply_products

UTC = timezone.utc
if os.path.exists("_produse/complet"):
    apply_products(v.HERE)
S = json.load(open(v.STORE, encoding="utf-8")); T = tempfile.mkdtemp(); PICAT = []
print("Acum", datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"))


def verifica(n, ok, d=""):
    print("-", "✅" if ok else "❌", n, d); PICAT.extend([] if ok else [n])


def ruleaza(m, ed, t, store=S):
    class C(datetime):
        @classmethod
        def now(cls, tz=None):
            return t
    m.ED = ed; m.aplica_tranzactia(); m.evid_porneste(); D, H = m.load_json(ed + "/zile.json", {}), m.load_json(ed + "/ore.json", {}); m.datetime = C; t0 = time.time()
    try:
        n = m.verify(store, D, H)
    finally:
        m.datetime = datetime
    return n, D, H, time.time() - t0


def rec(ed):
    b.ED = ed; c = collections.Counter()
    for z in b.rec_citeste().values():
        for s, x in z.items():
            for k, a in x.items():
                c[s, k.split("|")[2]] += a[0]
    return dict(sorted(c.items()))


def oficial(ed):
    return {x: open(os.path.join(ed, x), "rb").read() for x in ("zile.json", "ore.json", "evidenta.json")}, sorted(x for x in os.listdir(ed) if x.startswith("p_"))


print("\n### 1. Pasul 1b pe starea reală, cu ceasul mutat")
A, B = T + "/a", T + "/b"; shutil.copytree(v.ED, A); shutil.copytree(v.ED, B)
for t in (datetime(2026, 12, 24, 20, tzinfo=UTC), datetime(2026, 12, 25, 10, 30, tzinfo=UTC), datetime(2026, 12, 25, 10, 31, tzinfo=UTC), datetime(2026, 12, 26, 0, 30, tzinfo=UTC), datetime(2026, 12, 26, 1, 30, tzinfo=UTC)):
    nv, _, _, tv = ruleaza(v, A, t); nb, _, _, tb = ruleaza(b, B, t); L = [x for x in os.listdir(B) if x.startswith("n_")]
    verifica("%s: oficialul identic octet cu octet cu producția" % t.strftime("%d.%m %H:%M"), nv == nb and oficial(A) == oficial(B), "comparații oficiale noi %d; durata %.1f s față de %.1f s" % (nb, tb, tv))
    print("   recuperate separat:", rec(B), "| fișiere păstrate:", len(L), "%.1f MB" % (sum(os.path.getsize(B + "/" + x) for x in L) / 1e6))
b.ED = B; O = b.load_json(B + "/ogimet.json", {}); print("- Ogimet: ore", len(O), "citite", sum(x.get("citita", 0) for x in O.values()), "stații pe oră", sorted({len(x["st"]) for x in O.values()}), "ore-stație cu ploaie:", sum(y.get("P") is not None for x in O.values() for y in x["st"].values()))
b.ED = A; w0 = (b.weights(b.load_json(A + "/zile.json", {})), b.ranking(b.load_json(A + "/zile.json", {}), b.load_json(A + "/ore.json", {}))); w1 = (b.weights(b.load_json(B + "/zile.json", {})), b.ranking(b.load_json(B + "/zile.json", {}), b.load_json(B + "/ore.json", {})))
verifica("Ponderile și clasamentul identice", w0 == w1)
C = T + "/c"; shutil.copytree(B, C); r0 = rec(C); ruleaza(v, C, datetime(2026, 12, 26, 2, tzinfo=UTC)); ruleaza(v, A, datetime(2026, 12, 26, 2, tzinfo=UTC)); verifica("Revenire: codul din producție merge pe starea lăsată de 1b, cu același oficial", oficial(A) == oficial(C) and rec(C) == r0)
ruleaza(b, C, datetime(2026, 12, 26, 3, tzinfo=UTC)); verifica("Pornit din nou după revenire: nimic numărat de două ori", rec(C) == r0, rec(C))

print("\n### 2. Ce prognoze avem pentru auditul ponderilor")
g = collections.defaultdict(list)
for nm in os.listdir(v.ED):
    if nm.startswith("p_modele"):
        d = v.citeste(os.path.join(v.ED, nm)); g[nm.split("_")[2]].append((nm.split("_")[3][:10], v.hkey(v.from_ep_h(d["vt"].min())), v.hkey(v.from_ep_h(d["vt"].max())), int(np.isfinite(d["P"]).any(1).sum()), int(np.isfinite(d["T"]).any(1).sum()), sorted(set(d["pdur"].tolist()))))
for m, L in sorted(g.items()):
    print(m, len(L), sorted(L)[:14])
for name, repo in v.MODELS:
    try:
        base = v.SITE + repo + "/data/"; R = v.js_obj(v.http(base + "runs.js?t=%d" % time.time()).decode()); r = R[0]["run"]; M = v.js_obj(v.http(base + r + "/meta.js").decode())
        print(name, "rulări pe pagină:", [x["run"] for x in R], "| ore", M["hours"][:8], "… ploaia pe", sorted({b_ - a_ for a_, b_ in M["pint"]}))
    except Exception as x:
        print(name, type(x).__name__, x)
print("\nREZULTAT", "PICAT " + str(PICAT) if PICAT else "TOTUL TRECE")
