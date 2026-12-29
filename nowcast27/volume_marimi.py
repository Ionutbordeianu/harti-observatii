"""Doar citește: ce mărimi au volumele ANM din arhiva openradar-archive, pe zile și pe radare, 14.04–11.11.2026; apar vreodată ZDR, KDP, RHOHV, cerute de motorul operațional? Fișierele cu nume fără mărime se deschid."""
import collections, concurrent.futures as cf, datetime as dt, io, time, urllib.parse as P, urllib.request as U, xml.etree.ElementTree as X, re, h5py
OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"; S = lambda *a: print("VM|", *a, flush=True)
def ia(u):
    for k in range(5):
        try: return U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120).read()
        except Exception:
            if k == 4: raise
            time.sleep(3 * (k + 1))
def una(a):
    z, r = a; b = X.fromstring(ia(OP + "?list-type=2&max-keys=1000&prefix=" + P.quote("%s/RO/%s/PVOL/" % (z.strftime("%Y/%m/%d"), r)))); n = b.tag[:b.tag.index("}") + 1]; K = [P.unquote(c.find(n + "Key").text) for c in b.iter(n + "Contents")]; q = collections.Counter(k.split("@")[-1][:-3] for k in K); q["_trunchiat"] = int(b.find(n + "IsTruncated").text == "true"); return z, r, q, K
RD = ("robar", "robob", "robuc", "rocra", "romed", "roora", "rotim"); Z = [dt.date(2026, 4, 14) + dt.timedelta(days=k) for k in range(212)]; T = collections.defaultdict(set); ex = {}
with cf.ThreadPoolExecutor(12) as p:
    for z, r, q, K in p.map(una, [(z, r) for z in Z for r in RD]):
        s = tuple(sorted(re.sub(r"^[\d._]+$", "elevații", k) for k in q if k != "_trunchiat")); T[s].add((z, r)); ex.setdefault(s, K[len(K) // 2] if K else None)
for s, L in sorted(T.items(), key=lambda x: -len(x[1])):
    d = sorted({z for z, _ in L}); S(s or "fără fișiere", "| radar × zile", len(L), "| zile", len(d), d[0], "…", d[-1], "| iulie–august:", sum(z.month in (7, 8) for z in d))
    if ex[s]:
        with h5py.File(io.BytesIO(ia(OP + P.quote(ex[s]))), "r") as f: S("    exemplu:", ex[s].split("/")[-1], "| mărimile din fișier:", sorted({(lambda v: v.decode() if isinstance(v, bytes) else str(v))((f[a][b]["what"] if "what" in f[a][b] else f[a]["what"]).attrs["quantity"]) for a in f if a.startswith("dataset") for b in f[a] if b.startswith("data")}))
