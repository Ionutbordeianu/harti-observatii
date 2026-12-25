"""Doar citește producția: salvează mesajele BUFR orare ale ANM din cache-ul global WIS2 (OMM) și le compară cu orele EUMETNET din arhivă."""
import collections, json, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import eccodes as ec
H = "https://wis2globalcache.s3.amazonaws.com/"; PF = "data/ro-meteoromania/"; UA = {"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}
def ia(u):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception as e: er = e
    raise er
K, t = [], ""
while True:
    s = ia(H + "?list-type=2&max-keys=1000&prefix=" + PF + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else "")).decode()
    K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
    if not m: break
    t = m.group(1)
K = [x for x in K if "/synop/WIGOS_" in x[0]]
print("fișiere:", len(K), collections.Counter(re.sub(r"[^/]*$", "", k) for k, _ in K)); os.makedirs("wis2", exist_ok=True)
def salv(x):
    p = "wis2/" + x[0].rsplit("/", 1)[1]; b = ia(H + urllib.parse.quote(x[0])); open(p, "wb").write(b); return p
with ThreadPoolExecutor(16) as ex: F = list(ex.map(salv, K))
json.dump(K, open("wis2/_lista.json", "w"))
ore = collections.defaultdict(set); intarz = []
for (k, lm), p in zip(K, F):
    m = re.search(r"WIGOS_([\d-]+)_(\d{8}T\d{4})", p)
    if m:
        ore[m.group(2)].add(m.group(1))
        a = __import__("datetime").datetime; intarz.append((a.strptime(lm[:19], "%Y-%m-%dT%H:%M:%S") - a.strptime(m.group(2), "%Y%m%dT%H%M")).total_seconds() / 60)
print("ore:", {h: len(s) for h, s in sorted(ore.items())}); intarz.sort(); print("întârzierea publicării, minute: mediana %.0f, 90%% %.0f, maxim %.0f" % (intarz[len(intarz) // 2], intarz[int(.9 * len(intarz))], intarz[-1]))
def dec(p, tot=False):
    with open(p, "rb") as f: h = ec.codes_bufr_new_from_file(f)
    ec.codes_set(h, "unpack", 1); L = []; it = ec.codes_bufr_keys_iterator_new(h)
    while ec.codes_bufr_keys_iterator_next(it):
        k = ec.codes_bufr_keys_iterator_get_name(it)
        try: v = ec.codes_get(h, k)
        except Exception:
            try: v = list(ec.codes_get_array(h, k))[:6]
            except Exception: continue
        L.append((k, v))
    ec.codes_release(h); return L
gal = sorted(p for p in F if "0-20000-0-15310_" in p)
for p in gal[:1] + gal[-1:]:
    print("\nexemplu", p); print("; ".join("%s=%s" % (k, v) for k, v in dec(p) if v not in (ec.CODES_MISSING_LONG, ec.CODES_MISSING_DOUBLE) and not k.startswith(("bufr", "section", "masterT", "localT", "update"))))
D = {}; er = collections.Counter()
for p in F:
    m = re.search(r"WIGOS_([\d-]+)_(\d{8}T\d{4})", p)
    try: D["%s %s" % m.groups()] = [(k, v) for k, v in dec(p) if v not in (ec.CODES_MISSING_LONG, ec.CODES_MISSING_DOUBLE)]
    except Exception as e: er[str(e)[:80]] += 1
print("\ndecodate:", len(D), "erori:", dict(er)); json.dump(D, open("wis2/_decodat.json", "w"), default=str)
C = collections.Counter(re.sub(r"#\d+#", "", k) for L in D.values() for k, _ in {(re.sub(r"#\d+#", "", k), 0) for k, _ in L}); print({k: n for k, n in C.items() if n > 5})
