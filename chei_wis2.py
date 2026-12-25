import collections, json, re, urllib.parse, urllib.request
H = "https://wis2globalcache.s3.amazonaws.com/"; K, t = [], ""
while True:
    s = urllib.request.urlopen(H + "?list-type=2&max-keys=1000&prefix=data/ro-meteoromania/" + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""), timeout=60).read().decode()
    K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified><ETag>([^<]*)</ETag>.*?<Size>(\d+)", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
    if not m: break
    t = m.group(1)
print("FORME", collections.Counter(re.sub(r"\d+(?=[T_.])|15\d{3}|\d{6,}", "#", k.rsplit("/", 1)[1]) for k, *_ in K).most_common(10))
G = collections.defaultdict(list)
for k, *x in K:
    m = re.search(r"WIGOS_([\d-]+)_(\d{8}T\d{4})", k)
    if m: G[m.groups()].append((k.rsplit("/", 1)[1], *x))
D = [v for v in G.values() if len(v) > 1]; print("DUBLE", len(D), D[:4]); print("ORE", sorted({t for _, t in G})[0], sorted({t for _, t in G})[-1])
print("TARZII", [(k, v[0][1]) for k, v in sorted(G.items()) if v[0][1][:13].replace("-", "") != k[1][:11]][:6])
