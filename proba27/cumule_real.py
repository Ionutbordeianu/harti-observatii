"""Arhiva de cumule pe o copie a stării reale a producției. Rulează în copia stării, cu codul din main alături; nu publică nimic."""
import glob, gzip, json, os, shutil, struct, sys, time, resource, hashlib, subprocess
from datetime import datetime, timedelta, timezone
import numpy as np
sys.path.insert(0, os.getcwd()); sys.path.append(os.environ["CUMULE"])
import radar_galati as R, wis2, cumule as C
S = lambda *a: print("CR|", *a, flush=True); U = timezone.utc
S("cod main", os.environ["SHA_MAIN"], "cod cumule", os.environ["SHA_CUM"], "blob", subprocess.check_output(["git", "-C", os.environ["CUMULE"], "rev-parse", "HEAD:cumule.py"], text=True).strip(), "stare restaurată, rulare", os.environ["GITHUB_RUN_ID"])
K = sorted(os.path.basename(p)[3:13] for p in glob.glob("qpe/k1_*.npz")); S("ore 1 km în stare", len(K), K[0], K[-1], "grila", R.GH, R.GW, "varianta cu evaporare aleasă:", R.evap_use(), "| analize orare", len(glob.glob("rezultate_precipitatii/*ora_*.npz")))
now = R.ts_time(K[-1] + "300000") + timedelta(minutes=0); V, ME = {}, {}; INT = hashlib.sha256()
for k in K:
    p = R.k1_path(k); INT.update(open(p, "rb").read())
    with np.load(p) as d: b = d["mm"].astype(np.float32)
    a, m = R.adjust_hour_1km(b, k); q = wis2.cale_ora(R.RES, k); V[k] = (b, a, m); ME[k] = m
    if os.path.exists(q): INT.update(open(q, "rb").read())
S("date folosite: sha256 al orelor și analizelor", INT.hexdigest(), "| ore corectate", sum(m is not None for m in ME.values()), "din", len(K), "metode", {m: list(ME.values()).count(m) for m in set(ME.values())})
shutil.rmtree("/tmp/a", ignore_errors=True); GR = {"nume": "Galați 1 km, lat/lon", "h": R.GH, "w": R.GW, "lat0": float(R.GLAT[0, 0]), "lon0": float(R.GLON[0, 0]), "dlat": float(R.GLAT[1, 0] - R.GLAT[0, 0]), "dlon": float(R.GLON[0, 1] - R.GLON[0, 0])}; A = C.Arhiva("/tmp/a", "anm", GR, lambda: datetime.now(U) + timedelta(hours=1)); PV = lambda m: {"commit": os.environ["SHA_MAIN"], "rulare": os.environ["GITHUB_RUN_ID"], "metoda": m or "radar necorectat"}; S("grid_id", A.grid_id, GR); t = time.time()
for k in K: A.pune(k, V[k][0], "necorectat", C.ora_utc(k) + timedelta(minutes=20), "anm", A.grid_id, PV(None))
S("scriere", len(K), "ore: %.1f s," % (time.time() - t), "MB pe oră %.2f" % (sum(os.path.getsize("/tmp/a/" + f) for f in os.listdir("/tmp/a")) / 1e6 / len(K)))
u = {n: A.cumul(K[-1], n) for n in (1, 3, 6, 12, 24)}
for k in reversed(K):                                        # corecțiile sosesc de la nou la vechi, apoi se repetă și se amestecă cu necorectate târzii
    if ME[k]: A.pune(k, V[k][1], "corectat", C.ora_utc(k) + timedelta(minutes=30), "anm", A.grid_id, PV(ME[k]))
r = {}
for k in K:
    if ME[k]:
        for m_, e in ((30, "același moment"), (50, "analiză mai nouă, date identice"), (40, "analiză intermediară întârziată, alte valori")):
            y = "corectat, " + e + ": " + A.pune(k, V[k][1] + (np.float32(1) if m_ == 40 else np.float32(0)), "corectat", C.ora_utc(k) + timedelta(minutes=m_), "anm", A.grid_id, PV(ME[k])); r[y] = r.get(y, 0) + 1
    x = A.pune(k, V[k][0], "necorectat", C.ora_utc(k) + timedelta(minutes=55), "anm", A.grid_id, PV(None)); r["necorectat târziu: " + x] = r.get("necorectat târziu: " + x, 0) + 1
S("repetare", r); c = {n: A.cumul(K[-1], n) for n in (1, 3, 6, 12, 24)}
P = json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open("radar/frames.js", encoding="utf-8").read()))
for n in (1, 24):
    o, he, got = R.accum_1km(n, now); x = c[n]["mm"]
    if o is None: S("producția nu are", n, "h", got); continue
    d = np.abs(x - o); S(n, "h față de accum_1km din producție: sfârșit", he.strftime("%Y%m%d%H"), c[n]["sfarsit"], "| valabil la fel:", bool((np.isfinite(x) == np.isfinite(o)).all()), "| puncte", int(np.isfinite(d).sum()), "| diferența maximă", float(np.nanmax(d)), "| ore corectate", R.ACC_ADJ[n])
def rgd(p):
    b = gzip.decompress(open(p, "rb").read()); n = struct.unpack("<I", b[4:8])[0]; j = json.loads(b[8:8 + n]); a = np.frombuffer(b, "<i2", offset=8 + n).reshape(-1, j["h"], j["w"]); return j, a
F = P["frames"]; j, a = rgd("radar/%s_C.dat" % F[-1]["key"]); S("antet cadru", {k: (v if len(str(v)) < 260 else str(v)[:260]) for k, v in j.items()}, a.shape)
NM = [f["name"] if isinstance(f, dict) else f[0] for f in j.get("fields", j.get("f", []))]; S("câmpuri", NM)
def camp(p, nm):
    j, a = rgd(p); L = j.get("fields", j.get("f", [])); i = [f["name"] if isinstance(f, dict) else f[0] for f in L].index(nm); v = a[i].astype(float); v[v <= -32767] = np.nan; return j, v / 10
try:
    vz = {}
    for f in F:
        if not f.get("a1"): continue
        j, v = camp("radar/%s_C.dat" % f["key"], "a1"); h = hashlib.sha256(np.nan_to_num(v, nan=-1).tobytes()).hexdigest()[:10]; vz.setdefault(str(f["a1"]), {}).setdefault((f.get("q", {}).get("1"), h), []).append((f["key"], round(float(np.nansum(v)), 1), v))
    for e, q in vz.items():
        S("a1 publicat pentru ora", e, "versiuni:", [(k[0], k[1], w[0][0], "…", w[-1][0], "suma mm", w[0][1]) for k, w in q.items()])
        L = sorted(q.items(), key=lambda z: z[1][0][0])
        if len(L) > 1: x, y = L[0][1][0][2], L[-1][1][0][2]; dd = np.abs(x - y); S("   prima față de ultima: puncte schimbate", int((dd > 0).sum()), "din", int(np.isfinite(dd).sum()), "| cel mult %.1f mm" % np.nanmax(dd))
except Exception as e: S("versiuni a1:", repr(e))
# pierderea prin rotunjirea fiecărei ore la 0,1 mm (dacă orele s-ar lua din a1 publicat)
ro = sum(np.round(V[k][1], 1).astype(np.float64) for k in K[-24:]); x = c[24]["mm"]; f = np.isfinite(x) & np.isfinite(ro); d = ro[f] - x[f]; S("24 h din ore rotunjite la 0,1 mm: abatere medie %.3f, cea mai mare %.2f mm; puncte cu ≥ 0,1 mm diferență %.1f %%; puncte ude (≥0,1) exact %d, din rotunjite %d" % (d.mean(), abs(d).max(), 100 * (abs(d) >= .1).mean(), (x[f] >= .1).sum(), (ro[f] >= .0999).sum()))
S("monotonie, aceeași oră de sfârșit", K[-1], C.verifica_monotonia([c[n] for n in (1, 3, 6, 12, 24)]), {n: (c[n]["acoperire"], int(np.isfinite(c[n]["mm"]).sum()), len(c[n]["ore_necorectate"])) for n in c})
S("versiunea cumulului se schimbă la corecție:", all(u[n]["versiune"] != c[n]["versiune"] for n in (3, 6, 12, 24)), "| provizoriu", {n: (u[n]["provizoriu"], c[n]["provizoriu"]) for n in c}); S("necorectat → corectat, 24 h: puncte schimbate %d, medie %.2f → %.2f mm" % ((np.abs(u[24]["mm"] - x) > .05).sum(), np.nanmean(u[24]["mm"]), np.nanmean(x)))
g = K[-5]; os.remove(A._cale(g)); w = A.cumul(K[-1], 24); S("ora", g, "scoasă: 24 h", w["acoperire"], w["ore_lipsa"], "| 3 h", A.cumul(K[-1], 3)["acoperire"], "| minimul cunoscut ≤ cumulul:", bool((w["minim"][f] <= x[f] + 1e-6).all()))
shutil.rmtree("/tmp/a"); T0 = C.ora_utc(K[-1]); A = C.Arhiva("/tmp/a", "anm", GR)
for i in range(72): A.pune(T0 - timedelta(hours=i), V[K[-1 - i % 24]][1], "corectat", T0 + timedelta(minutes=20), "anm", A.grid_id, PV("numai cronometrare"))   # doar resurse: orele reale repetate până la 72
t = time.time(); [A.cumul(K[-1], n) for n in C.INTERVALE]; S("resurse (72 ore, umplute prin repetare, numai pentru cronometrare): toate cele 7 cumule %.1f s, arhiva %.0f MB, memorie maximă %.0f MB" % (time.time() - t, sum(os.path.getsize("/tmp/a/" + f) for f in os.listdir("/tmp/a")) / 1e6, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3))
