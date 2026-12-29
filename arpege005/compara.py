"""Pas fără cheie. ARPEGE 0,05° față de 0,1°: aceleași rulări, aceleași termene, aceleași observații. python compara.py <dosar GRIB>  (starea producției, numai citită, în _stare)
   1. sunt valori noi? (puncte comune; puncte noi față de interpolarea grilei de 0,1°)  2. scoruri la +4, +5, +6 h: pluviometre și radarul orar ANM"""
import collections, datetime as dt, glob, io, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from cerut import valideaza; from grib import GribGresit
P = lambda *a: print("AC|", *a, flush=True); F, rele = {}, []
for p in glob.glob(sys.argv[1] + "/**/*.grib2", recursive=True):
    r, n, v, h = os.path.basename(p)[:-6].split("_"); z = "%s-%s-%sT%s.00.00Z" % (r[:4], r[4:6], r[6:8], r[9:])
    try: q = valideaza(open(p, "rb").read(), n, z, v, int(h), valori=True)
    except GribGresit as x_: rele.append((os.path.basename(p), str(x_))); continue      # nevalid = lipsă; nimic nu se taie la zero
    F[v, r.replace("T", ""), int(h), n] = np.array(q["valori"]).reshape(q["nj"], q["ni"])
P("EXPLORATORIU: scorurile de aici sunt pe termenul de la începutul rulării, nu pe ora emiterii, și nu se folosesc la decizie (PROTOCOL.md). Fișiere nevalide:", len(rele), rele[:3])
R = sorted({k[1] for k in F if k[0] == "tp"}); P("rulări", len(R), R[0], R[-1], "| câmpuri de ploaie 0,05:", sum(k[0] == "tp" and k[3] == "005" for k in F), "0,1:", sum(k[0] == "tp" and k[3] == "01" for k in F))
la5, lo5 = 49 - .05 * np.arange(121), 19 + .05 * np.arange(241); LO5, LA5 = np.meshgrid(lo5, la5); gal = np.hypot((LO5 - 28.05) * 78.1, (LA5 - 45.43) * 110.6) <= 100
def bil(b):
    o = np.empty((121, 241)); o[::2, ::2] = b; o[1::2, ::2] = (b[:-1] + b[1:]) / 2; o[:, 1::2] = (o[:, :-1:2] + o[:, 2::2]) / 2; return o
nou = np.ones((121, 241), bool); nou[::2, ::2] = False; B = collections.defaultdict(list)
for (v, r, h, n), a in F.items():
    b = F.get((v, r, h, "01"))
    if n != "005" or b is None or v in ("tip", "cape"): continue
    d = a[::2, ::2] - b; e = (a - bil(b))[nou]; B[v].append((abs(d).max(), np.median(abs(d)), np.sqrt((d ** 2).mean()), np.sqrt((e ** 2).mean()), a[nou].std(), abs(e).max(), a.mean() - b.mean(), abs(d).size))
for v, x in B.items(): x = np.array(x); P("valori", v, "câmpuri", len(x), "| puncte comune: diferența maximă %.4f, RMS %.4f | puncte noi față de interpolarea 0,1: RMS %.4f (abaterea câmpului %.4f), maxim %.3f | media hărții 0,05−0,1: %+.4f" % (x[:, 0].max(), np.sqrt((x[:, 2] ** 2).mean()), np.sqrt((x[:, 3] ** 2).mean()), np.sqrt((x[:, 4] ** 2).mean()), x[:, 5].max(), x[:, 6].mean()))
# ---- observații
sys.path.insert(0, os.getcwd()); import obs_harti as ob, evaluare as e
S = json.load(open("_stare/arhiva_orara.json")); e.STATIONS = "_stare/data/stations.js"; ID, LO, LA, NU = e.stations(); ID = [str(x) for x in ID]
ob.RCACHE = "_stare/radar_ore2"; M = ob.ro_mask(); GX, GY = ob.GLON[M], ob.GLAT[M]; gr = np.hypot((GX - 28.05) * 78.1, (GY - 45.43) * 110.6) <= 100; P("ore radar păstrate:", len(glob.glob("_stare/radar_ore2/*.npz")), sorted(map(os.path.basename, glob.glob("_stare/radar_ore2/*")))[:3])
ix = lambda la, lo, d: (np.rint((49 - la) / d).astype(int), np.rint((lo - 19) / d).astype(int))
i5, i1, s5, s1 = ix(GY, GX, .05), ix(GY, GX, .1), ix(LA, LO, .05), ix(LA, LO, .1); C = {}; ore = collections.Counter(); PRAG = (.1, .5, 1., 2.5)
def radar(T):
    try: x = ob.radar_pair(T)
    except Exception as x_: return None
    for y in x:
        if y is not None: y = np.asarray(y, float)[M]; return y if np.isfinite(y).mean() > .5 else None
def pune(k, r, T, f5, f1, o):
    ok = np.isfinite(o); zi = T.strftime("%m%d") + "ABCD"[T.hour // 6]
    for t in PRAG:
        y = o[ok] >= t
        for n, f in (("005", f5), ("01", f1)):
            p = f[ok] >= t; C.setdefault((k, t, n), {}).setdefault(zi, np.zeros(4)); C[k, t, n][zi] += [(p & y).sum(), (p & ~y).sum(), (~p & y).sum(), (~p & ~y).sum()]
RC = {}
for r in R:
    t0 = dt.datetime.strptime(r, "%Y%m%d%H").replace(tzinfo=dt.timezone.utc)
    for h in range(1, 13):
        a, b = F.get(("tp", r, h, "005")), F.get(("tp", r, h, "01"))
        if a is None or b is None: continue
        T = t0 + dt.timedelta(hours=h); g = np.array([np.nan if (q := e.obs_value(S.get(s), T, "P")) is None else q for s in ID], float)
        if T not in RC: RC[T] = radar(T)
        o = RC[T]
        for k in ["+%d" % h] * (h in (4, 5, 6)) + ["+1…12"]:
            if np.isfinite(g).sum() >= 50: pune("pluviometre " + k, r, T, a[s5], b[s1], g); ore["pluviometre " + k] += 1
            if o is not None: pune("radar " + k, r, T, a[i5], b[i1], o); pune("radar Galați " + k, r, T, a[i5][gr], b[i1][gr], o[gr]); ore["radar " + k] += 1; ore["radar Galați " + k] += 1
def sc(x):
    a, b, c, d = x; n = x.sum(); E = (a + b) * (a + c) / n if n else 0; D = lambda u, w: u / w if w else float("nan"); return D(a, a + c), D(b, a + b), D(a, a + b + c), D(a - E, a + b + c - E)
rng = np.random.default_rng(1); P("ore evaluate:", dict(ore))
for k in sorted({q[0] for q in C}):
    for t in PRAG:
        A, Z = C[k, t, "005"], C[k, t, "01"]; b = sorted(A); sa, sz = sum(A.values()), sum(Z.values()); g = []
        if len(b) >= 3:
            for _ in range(1000): j = rng.choice(len(b), len(b)); g.append(sc(sum(A[b[q]] for q in j))[0] - sc(sum(Z[b[q]] for q in j))[0])
        P("%s ≥ %.1f mm | 0,05: lovituri %d ratări %d alarme false %d POD %.3f FAR %.3f CSI %.3f ETS %.3f | 0,1: %d %d %d POD %.3f FAR %.3f CSI %.3f ETS %.3f | ΔPOD %+.4f%s Δalarme %+d" % ((k, t, sa[0], sa[2], sa[1]) + sc(sa) + (sz[0], sz[2], sz[1]) + sc(sz) + (sc(sa)[0] - sc(sz)[0], " [%.4f, %.4f]" % tuple(np.nanpercentile(g, [2.5, 97.5])) if g else "", sa[1] - sz[1])))
