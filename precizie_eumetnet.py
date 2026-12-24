"""Precizia ploii brute EUMETNET și efectul noii reguli pe datele aflate acum în serviciu. Doar citește."""
import collections, json
from concurrent.futures import ThreadPoolExecutor
import obs_harti as v
import p1b_obs_harti as n

ids = sorted(v.edr_ids()); print("Acum", len(ids), "stații")


def ia(w):
    try:
        return w, json.loads(v.http(v.EDR + "/locations/" + w, tries=2, timeout=40))
    except Exception as x:
        return w, None
with ThreadPoolExecutor(6) as ex:
    J = {w: j for w, j in ex.map(ia, ids) if j}
z, dec, mare = collections.Counter(), collections.Counter(), collections.Counter(); ore = set()
for j in J.values():
    for c in j.get("coverages") or [j]:
        for k, r in c.get("ranges", {}).items():
            if k.startswith("precipitation_amount:"):
                p = k.rsplit(":", 1)[1]
                for x in r.get("values", []):
                    if isinstance(x, (int, float)):
                        z[p] += 1; e = abs(x * 10 - round(x * 10)); dec["multiplu de 0,1" if e < 1e-6 else "abatere %.0e mm" % (e / 10)] += 1
                        if x >= 1:
                            mare["≥1 mm, întreg" if abs(x - round(x)) < 1e-6 else "≥1 mm, cu zecimale"] += 1
print("stații citite", len(J), "| valori pe perioadă", dict(z)); print("precizia:", dict(dec)); print("valori de cel puțin 1 mm:", dict(mare))
s = collections.Counter(); ex_ = []
for w, j in J.items():
    a, b = v.edr_parse(j), n.edr_parse(j)
    for t in a:
        x, y = a[t][4], b[t][4]; ore.add(t); q = "invalid" if y == n.INVALID else "lipsă" if y is None else "la fel" if x == y else "altă valoare"; s[q if q != "la fel" else ("la fel, oră sinoptică" if int(t[11:]) % 3 == 0 else "la fel")] += 1
        if q in ("invalid", "altă valoare"):
            ex_.append((w[-5:], t, x, y))
        assert a[t][:4] + a[t][5:] == b[t][:4] + b[t][5:]
print("orele", min(ore), "…", max(ore), "| regula nouă față de producție:", dict(s), "| diferite:", ex_[:20])
