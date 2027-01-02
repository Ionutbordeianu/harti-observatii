"""Dosarele de modele de sub nwp/: ce fișiere au deja, ce este în primul fișier; termenele ALARO-4 pe rulare. Numai citire."""
import collections, re, urllib.request as U
import eccodes as ec
S = lambda *a: print("IM|", *a, flush=True); B = "https://opendata.geo.meteoromania.ro/nwp/"
def ia(u, **h):
    try:
        with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)", **h}), timeout=120) as r: return r.status, dict(r.headers), r.read()
    except Exception as e: return getattr(e, "code", 0), {}, repr(e).encode()
def lista(u): t = ia(u)[2].decode("utf8", "replace"); return [(a, c.split()) for a, c in re.findall(r'<a href="([^"]+)">[^<]*</a>([^\n]*)', t) if a != "../"]
def arata(b, cate=400):
    p = 0; M = collections.OrderedDict(); n = 0
    while (p := b.find(b"GRIB", p)) >= 0 and n < cate:
        ed = b[p + 7]; k = int.from_bytes(b[p + 4:p + 7], "big") if ed == 1 else int.from_bytes(b[p + 8:p + 16], "big")
        try: i = ec.codes_new_from_message(b[p:p + k])
        except Exception as e: S("   mesaj ilizibil", repr(e)[:80]); break
        g = lambda q: ec.codes_get(i, q, ktype=str) if ec.codes_is_defined(i, q) else "–"
        if not n: S("   GRIB", ed, "centru", g("centre"), "model", g("generatingProcessIdentifier"), "rulare", g("dataDate"), g("dataTime"), "grila", g("gridType"), g("Ni"), "x", g("Nj"), "lat", g("latitudeOfFirstGridPointInDegrees"), g("latitudeOfLastGridPointInDegrees"), "lon", g("longitudeOfFirstGridPointInDegrees"), g("longitudeOfLastGridPointInDegrees"), "pas", g("iDirectionIncrementInDegrees"), g("jDirectionIncrementInDegrees"), "| pol", g("latitudeOfSouthernPoleInDegrees"), g("longitudeOfSouthernPoleInDegrees"))
        c = (g("shortName"), g("indicatorOfParameter") if ed == 1 else g("paramId"), g("typeOfLevel"), g("stepType"), g("stepRange")); M.setdefault(c, []).append(g("level")); ec.codes_release(i); n += 1; p += k
    S("   mesaje", n); [S("    ", c, "niveluri", v[:40] if len(v) > 1 else v) for c, v in M.items()]
for d, x in lista(B):
    S("=====", d, x)
    if not d.endswith("/"): continue
    F = lista(B + d); S("  intrări", len(F), "primele", F[:4], "ultimele", F[-3:])
    if d == "alaro4/":
        R = collections.defaultdict(list); [R[m[1]].append(int(m[2])) for a, _ in F if (m := re.fullmatch(r"alaro4_grib_(\d{10})_(\d+)", a))]
        for r in ("2026111700", "2026120900", "2026121000", "2026122200", "2026122900"): S("  termene", r, R[r])
        continue
    fis = [(a, c) for a, c in F if not a.endswith("/")]; sub = [a for a, _ in F if a.endswith("/")]
    for q in sub[-2:]: G = lista(B + d + q); S("   sub", q, len(G), G[:3], G[-2:]); fis += [(q + a, c) for a, c in G if not a.endswith("/")]
    mari = [(a, c) for a, c in fis if c and c[-1] not in ("0", "-")]; S("  fișiere", len(fis), "nevide", len(mari))
    for a, c in mari[len(mari) // 2:][:1]:
        s, h, b = ia(B + d + a); S("  probă", a, s, len(b), b[:8], h.get("Last-Modified")); b"GRIB" in b[:100] and arata(b)
