"""Doar citește. Răspunsurile reale EUMETNET din ultimele 24 h, luate o dată de la ambele adrese, se redau oră cu oră prin update_store din producție
   (obs_harti.py, main) și din ramura auditată (_p1b/obs_harti.py), pornind de la arhiva reală fără ultimele ore. Rezultatele stau în dosare temporare."""
import collections, importlib.util, json, logging, os, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest import mock
import buletin
R = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, R)
if os.path.exists("_produse/complet"):
    from schimb import apply_products
    apply_products(R)


def modul(nume, p):
    s = importlib.util.spec_from_file_location(nume, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


v, b = modul("obs_main", os.path.join(R, "obs_harti.py")), modul("obs_p1b", os.path.join(R, "_p1b", "obs_harti.py"))
S0 = json.load(open(v.STORE, encoding="utf-8")); ACUM = datetime.now(timezone.utc); H = lambda t: t.strftime("%Y-%m-%dT%H"); LIM = H(ACUM - timedelta(hours=27))
poz = {}
for base in (v.EDR, v.EDR2):
    try:
        poz = poz or v.edr_ids(base)
    except Exception as e:
        print("lista", base.split("/")[2], type(e).__name__)
RASP = {}


def ia(x):
    w, base = x
    try:
        return x, json.loads(v.http(base + "/locations/" + w, tries=2, timeout=30))
    except Exception:
        return x, None


with ThreadPoolExecutor(8) as ex:
    RASP = dict(ex.map(ia, [(w, z) for z in (v.EDR, v.EDR2) for w in sorted(poz)]))
ultim = lambda j: max([t[:13] for c in (j or {}).get("coverages") or [] for t in c.get("domain", {}).get("axes", {}).get("t", {}).get("values", [])], default="")
for z in (v.EDR, v.EDR2):
    u = [ultim(j) for (w, q), j in RASP.items() if q == z and j]; print("adresa %s: %d stații citite; cea mai nouă oră %s, la %d stații" % (z.split("/")[2], len(u), max(u, default="–"), u.count(max(u, default=""))))


def pana_la(j, t):
    """răspunsul așa cum arăta la ora t: numai orele până la t"""
    out = []
    for c in (j or {}).get("coverages") or []:
        T = c["domain"]["axes"]["t"]["values"]; k = [i for i, x in enumerate(T) if x[:13] <= t]
        out.append({"domain": {"axes": {"t": {"values": [T[i] for i in k]}}}, "ranges": {n: {"values": [r["values"][i] for i in k if i < len(r["values"])]} for n, r in c["ranges"].items()}})
    return {"coverages": out}


def reda(m, ore):
    d = tempfile.mkdtemp(); p = os.path.join(d, "a.json"); json.dump({w: {t: r for t, r in x.items() if t < LIM} for w, x in S0.items() if not w.startswith("_")}, open(p, "w")); n = collections.Counter()
    for t in ore:
        class C(datetime):
            @classmethod
            def now(cls, tz=None):
                return t

        def citeste(ids, base, limita):
            n[base] += len(ids); g = {w: m.edr_parse(pana_la(RASP.get((w, base)), H(t))) for w in ids if RASP.get((w, base))}; return {w: x for w, x in g.items() if x}, []
        with mock.patch.object(m, "STORE", p), mock.patch.object(m, "HERE", d), mock.patch.object(m, "DATA", d), mock.patch.object(m, "reparare", dict), mock.patch.object(m, "datetime", C), \
                mock.patch.object(m, "edr_ids", lambda *a: poz), mock.patch.object(m, "edr_read", citeste), mock.patch.object(buletin, "complete", lambda *a, **k: 0):
            m.update_store()
    return {w: x for w, x in json.load(open(p)).items() if not w.startswith("_")}, n                     # fără proveniența ploii


logging.disable(50); ORE = [ACUM - timedelta(hours=k) for k in range(24, -1, -1)]
A, na = reda(v, ORE); B, nb = reda(b, ORE); U, _ = reda(b, ORE[-1:]); N = collections.Counter(); ex = []; rau = 0
print("citiri la adresa principală / a doua: main %d / %d; ramura %d / %d" % (na[v.EDR], na[v.EDR2], nb[v.EDR], nb[v.EDR2]))
for w in sorted(set(A) | set(B)):
    for t in sorted(set(A.get(w, {})) | set(B.get(w, {}))):
        if t < LIM:
            rau += A[w].get(t) != B[w].get(t); continue
        x, y = A[w].get(t, [None] * 9), B[w].get(t, [None] * 9); rau += x[:4] + x[5:] != y[:4] + y[5:]; f = lambda p: "lipsă" if p is None else "0" if p == 0 else ">0"
        N["egale, lipsă în ambele" if x[4] is None and y[4] is None else "egale, cu valoare" if x[4] == y[4] else "main %s → ramura %s" % (f(x[4]), f(y[4]))] += 1; N["ploaie >0"] += bool(y[4])
        if x[4] != y[4] and len(ex) < 15:
            ex.append((w[-5:], t, x[4], y[4]))
print("ore-stație din ultimele ore, ploaia:", dict(N)); print("exemple (stație, oră, main, ramura):", ex)
print("alte coloane sau ore mai vechi diferite:", rau)
D = [(w[-5:], t, B[w][t][4], U.get(w, {}).get(t, [None] * 5)[4]) for w in B for t in B[w] if t >= LIM and B[w][t][4] != U.get(w, {}).get(t, [None] * 5)[4]]
print("ramura, 25 de citiri succesive față de o singură citire la sfârșit: %d diferențe %s" % (len(D), D[:10]))
NEEX = sum(k for x, k in N.items() if x.startswith("main ") and x != "main 0 → ramura lipsă")
print("REZULTAT", "diferențe neexplicate la ploaie: %d; alte coloane: %d; citiri succesive față de una singură: %d" % (NEEX, rau, len(D)), "| 0 din main devenit lipsă (contradicție, așteptat):", N["main 0 → ramura lipsă"])
sys.exit(1 if rau or NEEX or D or not N["egale, cu valoare"] else 0)
