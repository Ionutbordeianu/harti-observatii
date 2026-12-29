"""Doar citește. Compară rularea ALARO publicată cu fișierele GRIB ale ANM, decodate independent cu ecCodes (nu cu decodorul portalului)."""
import glob, json, os, sys, urllib.request as u
import numpy as np, eccodes as ec
sys.path.insert(0, os.getcwd()); import radar_galati as rg
N = sys.argv[1]; rau = []
def v(ce, ok, det=""): print("AS| %s %s — %s" % ("✅" if ok else "❌", ce, det)); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
ob = lambda p: json.loads((lambda t: t[t.index("]=") + 2:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
R = js(N + "/data/runs.js"); r = R[0]["run"]; d = N + "/data/" + r; m = js(d + "/meta.js"); g = m["grid"]; hh = m["hours"]; print("AS| rularea", r, "ore", hh[0], hh[-1], "lipsă:", m["missing"], "calculate:", m["derived"], "niveluri", m["levels"])
lon = g["lon0"] + g["dlon"] * np.arange(g["w"]); lat = g["lat0"] + g["dlat"] * np.arange(g["h"])
def pub(f, w=None, h=None): return (rg._unpack_med(f["d"], h or g["h"], w or g["w"]) + f["k0"]) * f["st"]
def grib(h):
    p = "/tmp/a_%02d" % h
    for k in range(4):
        try: open(p, "wb").write(u.urlopen("https://opendata.geo.meteoromania.ro/nwp/alaro4/alaro4_grib_%s_%02d" % (r, h), timeout=120).read()); break
        except Exception as e: print("AS|   reîncercare", h, repr(e)[:80])
    o = {}
    with open(p, "rb") as f:
        while (i := ec.codes_grib_new_from_file(f)) is not None:
            q = lambda k: ec.codes_get(i, k); K = (q("indicatorOfParameter"), ec.codes_get(i, "indicatorOfTypeOfLevel", int), q("level"))
            assert "%d%02d" % (q("dataDate"), q("dataTime") // 100) == r, "altă rulare în fișier"
            if h == hh[0] and K[0] in (11, 61): print("AS|   mesaj", K, "P1", q("P1"), "P2", q("P2"), "grila", q("Ni"), q("Nj"), q("latitudeOfFirstGridPointInDegrees"), q("longitudeOfFirstGridPointInDegrees"), "j+", q("jScansPositively"))
            if K[0] == 61 or h in S: 
                a = ec.codes_get_values(i).reshape(q("Nj"), q("Ni")); y0, x0, dy, dx = q("latitudeOfFirstGridPointInDegrees"), q("longitudeOfFirstGridPointInDegrees"), q("jDirectionIncrementInDegrees"), q("iDirectionIncrementInDegrees")
                a = a if q("jScansPositively") else a[::-1]; y0 = y0 if q("jScansPositively") else q("latitudeOfLastGridPointInDegrees"); o[K] = (a, y0, x0, dy, dx, q("P2"))
            ec.codes_release(i)
    os.remove(p); return o
def bil(q):
    a, y0, x0, dy, dx, _ = q; y = (lat - y0) / dy; x = (lon - x0) / dx; j = np.floor(y).astype(int); i = np.floor(x).astype(int); fy = (y - j)[:, None]; fx = (x - i)[None]; J, I = np.ix_(j, i)
    return a[J, I] * (1 - fy) * (1 - fx) + a[J, I + 1] * (1 - fy) * fx + a[J + 1, I] * fy * (1 - fx) + a[J + 1, I + 1] * fy * fx
S = set(hh[::13]); ant = 0; tot = np.zeros((g["h"], g["w"])); totp = tot.copy(); D = {}; er = []; Q = []
gi, gj = int(round((28.05 - g["lon0"]) / g["dlon"])), int(round((45.43 - g["lat0"]) / g["dlat"]))
for h in hh:
    B = grib(h); P = np.clip(bil(next(B[k] for k in B if k[0] == 61)), 0, None); X = ob(d + "/h%02d.js" % h)["f"]; s = np.maximum(P, ant); o = s - ant; ant = s; p = pub(X["prectot"]); tot += o; totp += p; Q.append((o.mean(), (np.round(o / .02) * .02).mean(), p.mean(), o[o >= .1].sum() / o.size, p[o >= .1].sum() / o.size, o[o < .01].sum() / o.size, p[o < .01].sum() / o.size, o[(o >= .01) & (o < .1)].sum() / o.size, p[(o >= .01) & (o < .1)].sum() / o.size)); er.append((o.mean(), p.mean(), np.corrcoef(o.ravel(), p.ravel())[0, 1] if o.max() > .3 else np.nan, abs(p - o).max()))
    if h in S:
        for n, K in (("tcc", 71), ("t2m", 11), ("rh2m", 52), ("u10", 33), ("v10", 34)):
            q = [B[k] for k in B if k[0] == K and k[1] == {"tcc": k[1], "t2m": 105, "rh2m": 105, "u10": 105, "v10": 105}[n] and k[2] in (0, 2, 10)]
            if len(q) == 1 and n in X:
                a = bil(q[0]); b = pub(X[n]); D.setdefault(n, []).append((float(np.mean(b - a)), float(np.median(np.abs(b - a))), float(np.corrcoef(a.ravel(), b.ravel())[0, 1]) if a.std() else np.nan, float(a[gj, gi]), float(b[gj, gi])))
            else: print("AS|   +%d h: %s găsit de %d ori în GRIB, publicat: %s" % (h, n, len(q), n in X))
for n, z in D.items(): print("AS| %-5s publicat − ANM: medie, abatere mediană, corelație, Galați ANM, Galați publicat, pe orele %s" % (n, sorted(S))); [print("AS|      ", ["%.3f" % x for x in y]) for y in z]
e = np.array(er); print("AS| ploaia: ora cu cea mai mare diferență de medie pe hartă %+.4f mm; corelația minimă %.3f; diferența maximă într-un punct %.2f mm" % (max((b - a for a, b, _, _ in er), key=abs), np.nanmin(e[:, 2]), e[:, 3].max()))
print("AS| ploaia pe %d h, media hărții: ANM %.3f mm, publicat %.3f mm; maxim %.1f / %.1f; Galați %.2f / %.2f" % (hh[-1], tot.mean(), totp.mean(), tot.max(), totp.max(), tot[gj, gi], totp[gj, gi]))
v("ploaia totală, media hărții, ±3%", abs(totp.mean() - tot.mean()) <= .03 * tot.mean() + .01, "%.3f / %.3f" % (tot.mean(), totp.mean())); v("ploaia: harta totalului are aceeași formă (corelație ≥ 0,97)", (c := np.corrcoef(tot.ravel(), totp.ravel())[0, 1]) >= .97, "%.4f" % c)
for n, lim in (("t2m", .3), ("rh2m", 3), ("tcc", 3), ("u10", .5), ("v10", .5)):
    if n in D: v("%s: diferența medie pe hartă sub %s" % (n, lim), max(abs(z[0]) for z in D[n]) < lim, "%.3f" % max((z[0] for z in D[n]), key=abs))
z = np.array(Q).sum(0); print("AS| cauza, mm în 78 h: ANM %.3f; ANM rotunjit la 0,02 mm pe oră %.3f; publicat %.3f | ore cu ≥ 0,1 mm: ANM %.3f, publicat %.3f | 0,01–0,1: %.3f, %.3f | sub 0,01: %.3f, %.3f" % (z[0], z[1], z[2], z[3], z[4], z[7], z[8], z[5], z[6]))
print("AS| REZULTAT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE")
sys.exit(1 if rau else 0)                 # criteriu neîndeplinit = rulare eșuată
