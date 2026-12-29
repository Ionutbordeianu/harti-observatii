"""Pas fără cheie. Decodează independent fișierele GRIB2: eccodes și, separat, antetele citite direct din octeți; arată grila, acoperirea și valorile la Galați."""
import glob, os, struct, sys
import numpy as np, eccodes as ec
P = lambda *a: print("AD|", *a, flush=True); rau = []; V = {}
def antet(b):
    """secțiunea 3 din GRIB2 (șablon 3.0), citită din octeți, fără nicio bibliotecă de decodare"""
    o = 16
    while b[o:o + 4] != b"7777":
        L, s = struct.unpack(">IB", b[o:o + 5])
        if s == 3:
            q = b[o:o + L]; g = lambda i: (lambda x: -(x & 0x7fffffff) if x >> 31 else x)(struct.unpack(">I", q[i:i + 4])[0]); return dict(sablon=struct.unpack(">H", q[12:14])[0], Ni=g(30), Nj=g(34), la1=g(46) / 1e6, lo1=g(50) / 1e6, la2=g(55) / 1e6, lo2=g(59) / 1e6, di=g(63) / 1e6, dj=g(67) / 1e6, scan=q[71])
        o += L
for p in sorted(glob.glob(sys.argv[1] + "/*.grib2")):
    n = os.path.basename(p)[:-6]; b = open(p, "rb").read(); a = antet(b); i = ec.codes_new_from_message(b); q = lambda k: ec.codes_get(i, k); x = ec.codes_get_values(i); la, lo = ec.codes_get_array(i, "latitudes"), ec.codes_get_array(i, "longitudes"); lo = (lo + 180) % 360 - 180; lipsa = int(q("numberOfMissing"))
    ua, uo = np.unique(np.round(la, 4)), np.unique(np.round(lo, 4)); pas = (np.round(np.diff(uo).mean(), 4), np.round(np.diff(ua).mean(), 4)); d = np.hypot((lo - 28.05) * 78.1, (la - 45.43) * 110.6); k = int(d.argmin()); r, v, h = n.split("_")[0], "_".join(n.split("_")[1:-2]), n[-2:]; V[r, v, h] = (x, la, lo)
    if h in ("01", "06"): P(n, "| octeți:", {k: a[k] for k in ("sablon", "Ni", "Nj", "di", "dj")}, "| eccodes: pas", pas, "lat %.2f…%.2f long %.2f…%.2f" % (la.min(), la.max(), lo.min(), lo.max()), "puncte", x.size, "în 100 km de Galați", int((d <= 100).sum()), "| intervalul", q("stepRange"), "unitate", q("units"), q("shortName"), "| rularea", q("dataDate"), q("dataTime"), "| lipsă", lipsa, "min %.2f max %.2f Galați %.2f" % (x.min(), x.max(), x[k]))
    asteptat = .05 if r == "005" else .1
    if abs(a["di"] - asteptat) > 1e-6 or abs(pas[0] - asteptat) > 1e-4 or abs(pas[1] - asteptat) > 1e-4: rau.append(n + ": pas " + str(pas))
    if not (la.min() <= 43.6 and la.max() >= 48.3 and lo.min() <= 20.2 and lo.max() >= 29.75): rau.append(n + ": nu acoperă România")
    ec.codes_release(i)
for (r, v, h), (x, la, lo) in sorted(V.items()):                     # punctele comune: 0,1° este o eșantionare a grilei de 0,05°?
    if r == "005" and ("01", v, h) in V:
        y, la1, lo1 = V["01", v, h]; D = dict(zip(zip(np.round(la, 3), np.round(lo, 3)), x)); z = np.array([(D[k], u) for k, u in zip(zip(np.round(la1, 3), np.round(lo1, 3)), y) if k in D])
        if len(z): e = z[:, 0] - z[:, 1]; P("puncte comune", v, "+" + h, len(z), "| diferență: medie %+.4f, mediană abs. %.4f, maxim abs. %.3f, identice la precizia împachetării (1e-2): %.1f%%" % (e.mean(), np.median(abs(e)), abs(e).max(), 100 * (abs(e) < 1e-2).mean()), "| medii 0,05: %.3f, 0,1: %.3f" % (x.mean(), y.mean()))
P("fișiere", len(V), "| REZULTAT", "PICĂ " + "; ".join(rau[:8]) if rau or not V else "grila și acoperirea sunt confirmate"); sys.exit(bool(rau) or not V)
