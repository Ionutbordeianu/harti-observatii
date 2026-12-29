"""Doar citește: ce mărimi au volumele ANM din arhiva openradar-archive, pe zile și pe radare, 14.04–11.11.2026; apar vreodată ZDR, KDP, RHOHV, cerute de motorul operațional? Fișierele cu nume fără mărime se deschid."""
import collections, random, concurrent.futures as cf, datetime as dt, io, time, urllib.parse as P, urllib.request as U, xml.etree.ElementTree as X, re, h5py
OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"; S = lambda *a: print("VM|", *a, flush=True)
def ia(u):
    for k in range(5):
        try: return U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120).read()
        except Exception:
            if k == 4: raise
            time.sleep(3 * (k + 1))
def una(a):
    """TOATE paginile listei; o pagină lipsă ar opri rularea, nu ar trece drept „nu există”"""
    z, r = a; K, tok, pag = [], None, 0
    while True:
        b = X.fromstring(ia(OP + "?list-type=2&max-keys=1000&prefix=" + P.quote("%s/RO/%s/" % (z.strftime("%Y/%m/%d"), r)) + ("&continuation-token=" + P.quote(tok, safe="") if tok else ""))); n = b.tag[:b.tag.index("}") + 1]; K += [P.unquote(c.find(n + "Key").text) for c in b.iter(n + "Contents")]; pag += 1; t = b.find(n + "NextContinuationToken"); cont = b.find(n + "IsTruncated").text == "true"; assert cont == (t is not None); tok = t.text if cont else None
        if not cont: return z, r, K, pag
def marimi(k):
    with h5py.File(io.BytesIO(ia(OP + P.quote(k))), "r") as f: s = lambda v: v.decode() if isinstance(v, bytes) else str(v); return sorted({s((f[a][b]["what"] if "what" in f[a][b] else f[a]["what"]).attrs["quantity"]) for a in f if a.startswith("dataset") for b in f[a] if b.startswith("data")})
RD = ("robar", "robob", "robuc", "rocra", "romed", "roora", "rotim"); Z = [dt.date(2026, 4, 14) + dt.timedelta(days=k) for k in range(212)]; RX = re.compile(r"^\d{4}/\d\d/\d\d/RO/(ro\w{3})/PVOL/\1@\d{8}T\d{4}@[\d._]+@([A-Z]+)\.h5$"); T = collections.defaultdict(list); NP = collections.Counter(); C = collections.Counter(); at = []; ZR = {}
with cf.ThreadPoolExecutor(12) as p:
    for z, r, K, pag in p.map(una, [(z, r) for z in Z for r in RD]):
        NP[pag] += 1; q = collections.Counter()
        for k in K:
            m = RX.match(k); q[m[2] if m else "ATIPIC"] += 1; m or at.append(k)
        C.update(q); T[tuple(sorted(q))].append((z, r, K)); ZR[z, r] = q
S("radar × zile", len(ZR), "| chei citite", sum(C.values()), "| pagini pe radar și zi:", dict(NP), "| chei pe mărime:", dict(C)); S("chei atipice", len(at), at[:8])
S("alte directoare RO decât cele 7 radare, în 5 zile:", {str(z): sorted({c.text for c in X.fromstring(ia(OP + "?list-type=2&delimiter=/&prefix=" + P.quote(z.strftime("%Y/%m/%d/RO/")))).iter() if c.tag.endswith("}Prefix") and c.text} - {z.strftime("%Y/%m/%d/RO/") + r + "/" for r in RD}) for z in (Z[0], Z[60], Z[99], Z[150], Z[-1])})
g = random.Random(27)
for s, L in sorted(T.items(), key=lambda x: -len(x[1])):
    d = sorted({z for z, _, _ in L}); S(s or "fără fișiere", "| radar × zile", len(L), "| date distincte", len(d), d[0], "…", d[-1], "| iulie–august, date distincte:", len({z for z in d if z.month in (7, 8)}))
    E = [k for z, r, K in g.sample(L, min(len(L), 40)) for k in g.sample(K, min(len(K), 3))]
    with cf.ThreadPoolExecutor(8) as p: M = list(p.map(marimi, E))
    if E: S("   ", len(E), "fișiere deschise la întâmplare; mărimea din fișier = cea din nume:", sum(m == [RX.match(k)[2]] if RX.match(k) else False for m, k in zip(M, E)), "| mărimi găsite:", sorted({x for m in M for x in m}))
numai = collections.Counter(z for z, _, _ in T.get(("DBZH",), [])); S("numai DBZH: date în care toate cele 7 radare au numai DBZH", sum(n == 7 for n in numai.values()), "din", len(numai))
