"""Doar citește: din mesajele BUFR salvate pe 25 și 26.12.2026 scoate orele care lipsesc din producție (24.12 03 – 25.12 02 UTC), în forma arhivei WIS2.
Fiecare valoare e decodată de două ori: cu wis2.py (producția) și cu ecCodes. python extrage_completare.py <dosar> <dosar>"""
import base64, collections, gzip, hashlib, json, math, os, re, sys
import wis2, eccodes as ec
M = {}; fis = 0
for d in sys.argv[1:]:
    LM = {k.rsplit("/", 1)[1]: (k, lm) for k, lm in json.load(open(d + "/_lista.json"))}
    for n, (k, lm) in LM.items():
        m = wis2.NUME.match(n)
        if not m or not os.path.exists(d + "/" + n): continue
        t = "%s-%s-%sT%s" % (m[2][:4], m[2][4:6], m[2][6:], m[3])
        if "2026-12-24T03" <= t < "2026-12-25T03":
            fis += 1; b = open(d + "/" + n, "rb").read(); v = wis2.versiune(k, lm); g = (t, m[1][-5:]); M.setdefault(g, {})[v] = (b, d)
def dec(b):
    h = ec.codes_new_from_message(b); ec.codes_set(h, "unpack", 1); it = ec.codes_bufr_keys_iterator_new(h); r = {}; tp = None
    while ec.codes_bufr_keys_iterator_next(it):
        k = ec.codes_bufr_keys_iterator_get_name(it); n = re.sub(r"^#\d+#", "", k)
        if n not in ("timePeriod", "maximumWindGustSpeed", "totalPrecipitationOrTotalWaterEquivalent", "airTemperature", "dewpointTemperature", "windSpeed", "windDirection"): continue
        x = ec.codes_get(h, k); x = None if x in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG) else x
        if n == "timePeriod": tp = x
        elif x is None: pass
        elif n == "maximumWindGustSpeed" and tp == -60: r.setdefault(1, x)
        elif n == "windSpeed" and tp == -10: r.setdefault(0, x)
        elif n == "windDirection" and tp == -10: r.setdefault(3, x)
        elif n == "airTemperature": r.setdefault(2, x - 273.15)
        elif n == "dewpointTemperature": r.setdefault(5, x - 273.15)
        elif n.startswith("totalPrec") and tp == -1: r.setdefault(4, 0. if -.11 < x < 0 else x)
    ec.codes_release(h); return r
A, C, dif = {}, collections.Counter(), []
for (t, s), V in sorted(M.items()):
    v = max(V); b, d = V[v]; st, ora, r, u = wis2.rand(b); assert (st, ora) == (s, t), (s, t, st, ora)
    e = dec(b); q = r or [None] * 7
    for i in range(6):
        if i == 3 and q[0] is None: continue
        a, z = q[i], e.get(i); C["comparate"] += 1
        if (a is None) != (z is None) or a is not None and abs(a - z) > .0501: dif.append((s, t, i, a, z))
    alt = len({hashlib.md5(x[0]).hexdigest() for x in V.values()}) > 1
    A.setdefault(t, {})[s] = {"v": list(v), "e": hashlib.md5(b).hexdigest(), "r": r, **({"u": 1} if u else {}), **({"c": 1} if alt or v[1] > 0 else {})}; C["mesaje"] += 1; C["ploaie"] += q[4] is not None; C["rafale"] += q[1] is not None; C["corecții"] += alt
print("CMP|", fis, "fișiere", dict(C), "ore", len(A), min(A), max(A), "diferențe wis2.py – ecCodes:", len(dif), dif[:4]); print("CMP| stații pe oră:", {t[5:]: len(y) for t, y in A.items()})
j = json.dumps(A, separators=(",", ":"), sort_keys=True).encode(); z = gzip.compress(j, 9, mtime=0); print("CMP| json", len(j), "gz", len(z), "sha256", hashlib.sha256(z).hexdigest()); b = base64.b64encode(z).decode()
for i in range(0, len(b), 4000): print("B64|%s" % b[i:i + 4000])
sys.exit(bool(dif))
