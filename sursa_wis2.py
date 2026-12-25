import collections, json, re, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
UA = {"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}
def ia(u, m="GET", t=40):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA, method=m), timeout=t) as r: return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as x: return x.code, dict(x.headers), x.read()[:300]
    except Exception as x: return type(x).__name__ + " " + str(x)[:150], {}, b""
H = "https://wis2globalcache.s3.amazonaws.com/"; K, t = [], ""
while True:
    s = ia(H + "?list-type=2&max-keys=1000&prefix=data/ro-meteoromania/" + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""))[2].decode()
    K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified><ETag>([^<]*)</ETag>", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
    if not m: break
    t = m.group(1)
G = collections.defaultdict(list)
for k, lm, e in K:
    n = k.rsplit("/", 1)[1]; m = re.match(r"WIGOS_([\d-]+?)_(\d{8}T\d{4})\d\d", n)
    if m:
        z = re.search(r"-(\d{10})\.\d", n); G[m.groups()].append((lm, n, e, int(z.group(1)) if z else None, k))
C = collections.Counter(); ex = []
for g, V in G.items():
    V.sort()
    if len(V) < 2: continue
    C["ore cu mai multe fișiere"] += 1; S = [v for v in V if v[3]]; F = [v for v in V if not v[3]]
    for v in S:
        d = datetime.strptime(v[0][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp() - v[3]; C["sufix: LM − ora din nume, s: %s" % ("0–5" if 0 <= d <= 5 else "6–60" if 5 < d <= 60 else "altfel")] += 1
        if not 0 <= d <= 60 and len(ex) < 4: ex.append((g, v[:4], d))
    if [v[3] for v in S] != sorted(v[3] for v in S): C["ordinea LM ≠ ordinea din nume"] += 1
    if S and F and min(v[0] for v in S) < max(v[0] for v in F if ".bufr4" in v[1] and v[1].count(".") == 1 or 1): C["fișier fără sufix mai nou decât unul cu sufix"] += 1; ex.append((g, [v[:4] for v in V])) if len(ex) < 8 else 0
    if len({v[2] for v in V}) == 1: C["conținut identic"] += 1
    u = [v for v in V if v[0] == V[-1][0]]
    if len(u) > 1: C["egalitate la ultimul LM: " + ("conținut identic" if len({v[2] for v in u}) == 1 else "CONȚINUT DIFERIT")] += 1
print("S|", dict(C)); [print("S| ex", x) for x in ex]
v = [V for V in G.values() if len(V) > 1][0][-1]; c, h, _ = ia(H + urllib.parse.quote(v[4]), "HEAD"); print("S| HEAD", c, {k: x for k, x in h.items() if k.lower() not in ("date", "server", "x-amz-id-2", "x-amz-request-id")})
print("S| metadate în bucket:", [(k, lm) for k, lm, _ in K if "metadata" in k])
for k, lm, _ in K:
    if "metadata" in k: print("S| META", ia(H + urllib.parse.quote(k))[2].decode("utf-8", "replace")[:7000].replace("\n", " ")); break
O = "https://wis2.meteoromania.ro"
for u in ("/", "/oapi", "/oapi/collections?f=json", "/oapi/collections/discovery-metadata/items?f=json", "/oapi/collections/messages/items?f=json&limit=3&sortby=-datetime", "/data/metadata/urn:wmo:md:ro-meteoromania:synop-dataset-wis2-test.json"):
    c, h, b = ia(O + u); print("S| ORIGINE", u, c, h.get("Content-Type"), len(b), b[:2500].decode("utf-8", "replace").replace("\n", " "))
for u in ("https://gdc.wis.cma.cn/api/collections/wis2-discovery-metadata/items/urn:wmo:md:ro-meteoromania:synop-dataset-wis2-test?f=json", "https://wis2.dwd.de/gdc/collections/wis2-discovery-metadata/items/urn:wmo:md:ro-meteoromania:synop-dataset-wis2-test?f=json", "https://wis2-gdc.weather.gc.ca/collections/wis2-discovery-metadata/items/urn:wmo:md:ro-meteoromania:synop-dataset-wis2-test?f=json"):
    c, h, b = ia(u); print("S| GDC", u.split("/")[2], c, len(b), b[:6000].decode("utf-8", "replace").replace("\n", " "))
