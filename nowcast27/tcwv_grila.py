"""CAPE Sharpening, etapa 1, corectată (B47-9): acoperirea vaporilor de apă Sentinel-3 pe o grilă fixă de 3 km, fără pixeli numărați de două ori. Citește numai decupajele păstrate de tcwv.py. python tcwv_grila.py DOSAR
   Vechea acoperire înmulțea numărul pixelilor cu aria mediană a unuia; pixelii OLCI se suprapun spre marginea fâșiei, de aceea ieșea până la 129 %. Aici o celulă se numără o dată:
     văzută       are cel puțin un pixel geolocalizat și valid ca măsurătoare (fără „invalid”, „cosmetic”)
     fără nor     cel puțin jumătate din pixelii ei trec toate măștile
     utilizabilă  fără nor, iar cel puțin jumătate din pixelii ei, și cel puțin 3, au convergență, iar MEDIANA incertitudinii lor este ≤ 6 kg/m² (B47-9a: până la 30.12.2026 seara se calcula media, deși textul spunea mediana). 6 este o ipoteză de calibrare, fixată
                  înaintea oricărui scor, nu un prag meteorologic validat. Este incertitudinea tipică a unui pixel, NU a mediei celulei: erorile vecinilor sunt corelate. qi nu este în decupajele vechi; unde există, se cere 2 (calitate mai bună)
   Geolocalizarea: câmpul de abateri locale al vaporilor se compară cu relieful, la deplasări de −9 … +9 km; dacă geolocalizarea este bună, anticorelația cea mai puternică este la 0 … 3 km.
   Disponibilitatea: ora REALĂ a publicării, ca moment UTC întreg, luată din catalog după produsul exact; niciodată refăcută din „ziua și ora”. Fără ea, sau dacă ar fi înaintea observării, trecerea iese din orice validare cauzală; la fiecare emitere intră numai ce era deja publicat. Percentila întârzierii nu se folosește la acceptare."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
from scipy.ndimage import uniform_filter
UTC = dt.timezone.utc; S = lambda *a: print("TG|", *a, flush=True); PAS = 3.; R0 = 402.; N = int(2 * R0 / PAS); LA0, LO0 = 45.4353, 28.0480; KY = 110.57; UNC = 6.
STEAG = {"invalid": 8, "cosmetic": 16, "total_clouds": 32, "cloud_ambiguous": 64, "cloud_border": 128, "snow_ice": 256, "straylight": 512, "saturated": 8192, "convergence": 16384}
def km(la, lo): return (la - LA0) * KY, (lo - LO0) * 111.32 * np.cos(np.radians(la))      # proiecție sinusoidală: celulele au aceeași arie


def mediana_celula(k, w, n):
    """mediana exactă a lui w pe fiecare celulă k (0 … n−1); NaN unde nu este niciun pixel"""
    o = np.lexsort((w, k)); k, w = k[o], w[o]; c = np.bincount(k, minlength=n); s = np.r_[0, np.cumsum(c)[:-1]]; r = np.full(n, np.nan); g = c > 0; r[g] = (w[s[g] + (c[g] - 1) // 2] + w[s[g] + c[g] // 2]) / 2; return r


def momente(info, catalog, col, obs):
    """(observat, publicat, produs) ca momente UTC întregi, și sfârșitul observării (None dacă nu se știe); None dacă nu se pot dovedi. info = ce a păstrat tcwv.py; catalog = [(început, sfârșit, publicat, id, MB)]"""
    if info.get("publicat_iso") and info.get("obs_iso"): r = dt.datetime.fromisoformat(info["obs_iso"]), dt.datetime.fromisoformat(info["publicat_iso"]), info.get("id"), None
    else:
        L = [x for x in catalog.get(col, ()) if x[0].replace(second=0, microsecond=0) == obs and x[2].strftime("%d %H:%M") == info.get("publicat")]
        if len(L) != 1: return None                          # lipsă sau ambiguu: nu se ghicește
        r = L[0][0], L[0][2], L[0][3], L[0][1]
    return r if r[1] > r[0] else None


def grila(la, lo, tcwv, unc, steag, qi=None, medie=False, minim=3):
    """(văzut, fără nor, utilizabil: bool N × N; tcwv mediu, incertitudinea mediană a pixelilor cu convergență, tcwv mediu al lor). medie=True: socoteala veche, numai pentru comparație. Un pixel fără coordonate nu există"""
    y, x = km(la, lo); g = np.isfinite(y) & np.isfinite(x); i, j = np.full(la.shape, -1), np.full(la.shape, -1); i[g] = np.floor((y[g] + R0) / PAS); j[g] = np.floor((x[g] + R0) / PAS); m = g & (i >= 0) & (i < N) & (j >= 0) & (j < N) & ((steag & (STEAG["invalid"] | STEAG["cosmetic"])) == 0); k = i * N + j
    f = lambda q, w=None: np.bincount(k[q], None if w is None else w[q], N * N).reshape(N, N); n = f(m); bun = m & np.isfinite(tcwv); nb = f(bun); c = bun & ((steag & STEAG["convergence"]) != 0) & np.isfinite(unc) & (True if qi is None else qi == 2); nc = f(c)
    with np.errstate(all="ignore"): T = f(bun, np.nan_to_num(tcwv).astype(float)) / nb; U = f(c, np.nan_to_num(unc).astype(float)) / nc if medie else mediana_celula(k[c], unc[c].astype(float), N * N).reshape(N, N); Tc = f(c, np.nan_to_num(tcwv).astype(float)) / nc
    v = n > 0; s = v & (nb * 2 >= n) & (nb > 0); u = s & (nc * 2 >= n) & (nc >= max(minim, 1)) & (np.nan_to_num(U, nan=99.) <= UNC); return v, s, u, T, U, Tc
Y, X = np.mgrid[:N, :N] * PAS + PAS / 2 - R0; D = np.hypot(Y, X); LA = LA0 + Y / KY; LO = LO0 + X / (111.32 * np.cos(np.radians(LA)))


def geolocalizare(T, u, H):
    """anticorelația abaterilor locale (față de media de 45 km) cu relieful, la fiecare deplasare; → (corelația la 0, deplasarea optimă în km, corelația acolo)"""
    def loc(a, m): n = uniform_filter(m.astype(float), 15); return np.where(m & (n > .6), a - uniform_filter(np.where(m, a, 0.), 15) / np.maximum(n, 1e-9), np.nan)
    t = loc(np.nan_to_num(T), u); h = loc(np.nan_to_num(H), np.isfinite(H)); r = {}
    for a in range(-3, 4):
        for b in range(-3, 4):
            q = np.roll(h, (a, b), (0, 1)); w = np.isfinite(t) & np.isfinite(q) & (D < 380); w &= np.abs(np.nan_to_num(q)) > 30
            if w.sum() < 800: return None
            r[a, b] = float(np.corrcoef(t[w], q[w])[0, 1])
    o = min(r, key=r.get); return round(r[0, 0], 3), (o[0] * PAS, o[1] * PAS), round(r[o], 3)


def main(dos):
    F = sorted(glob.glob(dos + "/**/tcwv_*.npz", recursive=True)); S("decupaje", len(F)); H = None
    try: import radar_galati as rg; H = rg.relief_at(LA, LO).astype(float)
    except Exception as e: S("relief indisponibil:", repr(e)[:150])
    Z = collections.defaultdict(list); P = []; vechi = []; CAT = {}; fara = []; dif = {}
    try: import tcwv as tw; CAT = {c: tw.treceri("EO:EUM:DAT:" + c, dt.datetime(2026, 7, 1, tzinfo=UTC), dt.datetime(2026, 10, 2, tzinfo=UTC)) for c in ("1121", "1122")}
    except Exception as e: S("catalogul necitit:", repr(e)[:150])
    for f in F:
        q = np.load(f); info = json.loads(str(q["info"])); X_ = [q[x].astype(float) for x in ("lat", "lon", "tcwv", "unc")] + [q["steaguri"].astype(np.uint32), q["qi"] if "qi" in q.files else None]; v, s, u, T, U, Tc = grila(*X_); V4 = {(a, b): grila(*X_, medie=a, minim=b)[2] for a in (True, False) for b in (1, 3)}; [dif.__setitem__(k, dif.get(k, 0) + int(x)) for k, x in {"medie, min 1": V4[True, 1].sum(), "medie, min 3": V4[True, 3].sum(), "mediană, min 1": V4[False, 1].sum(), "mediană, min 3": V4[False, 3].sum(), "medie → mediană (min 3), pierdute": (V4[True, 3] & ~V4[False, 3]).sum(), "medie → mediană (min 3), câștigate": (V4[False, 3] & ~V4[True, 3]).sum(), "min 1 → min 3 (mediană), pierdute": (V4[False, 1] & ~V4[False, 3]).sum(), "min 1 → min 3 (mediană), câștigate": (V4[False, 3] & ~V4[False, 1]).sum()}.items()]; obs = dt.datetime.strptime(os.path.basename(f)[10:22], "%Y%m%d%H%M").replace(tzinfo=UTC); mo = momente(info, CAT, os.path.basename(f)[5:9], obs); pub = mo[1] if mo else None; mo or fara.append(os.path.basename(f))
        A = {}
        for nume, R in (("60 km", 60), ("100 km", 100), ("400 km", 400)): m = D <= R; A[nume] = [round(100 * float((a & m).sum()) / m.sum(), 1) for a in (v, s, u)]
        assert max(max(a) for a in A.values()) <= 100
        g = geolocalizare(T, u, H) if H is not None else None; m = u & (D <= 400); vechi.append(info.get("400 km", {}).get("văzut %", 0)); fam = os.path.basename(f)[5:9]
        S(fam, obs.strftime("%Y-%m-%d %H:%M"), "publicat", "%s (%.1f h), %s" % (pub.isoformat()[:16], (pub - obs).total_seconds() / 3600, "%s, observare %s–%s" % (mo[2], mo[0].strftime("%H:%M:%S"), mo[3].strftime("%H:%M:%S") if mo[3] else "?")) if pub else "NEDOVEDIT: fără validare cauzală", "| văzut / fără nor / utilizabil %:", A, "| înainte, 400 km văzut %:", vechi[-1], "| incertitudine medie", round(float(np.nanmean(U[m])), 1) if m.any() else "–", "| geolocalizare", g); Z[str(obs.date())].append((fam, obs, pub, A, u)); g and P.append(g)
    S("acoperirea veche cea mai mare:", max(vechi), "% ; cea nouă nu trece de 100 % prin construcție"); r = collections.Counter(np.hypot(*p[1]) <= 3.01 for p in P); S("geolocalizare: treceri judecate", len(P), "| optimul la cel mult 3 km:", r[True], "| corelația la 0, mediana:", round(float(np.median([p[0] for p in P])), 3) if P else "–")
    TINTA = sorted({"2026-07-01", "2026-07-03", "2026-07-09", "2026-07-12", "2026-07-19", "2026-07-22", "2026-07-27", "2026-08-04", "2026-08-06", "2026-08-20", "2026-08-22", "2026-08-25", "2026-08-27"} | {str(dt.date(2026, 7, 1) + dt.timedelta(days=k)) for k in range(0, 92, 7)})
    ZI = {z: [x for x in Z.get(z, []) if x[0] == "1121" and x[2] is not None] for z in TINTA}; S("eșantion: zile țintă", len(TINTA), "| zile fără niciun decupaj utilizabil cauzal, numărate cu 0:", [z for z, v in ZI.items() if not v], "| treceri fără moment dovedit:", fara); S("CELULE UTILIZABILE, pe toate trecerile; pragul de 6 neschimbat; fiecare efect separat:", dif)
    for R, nume in ((60, "60 km"), (100, "100 km"), (400, "400 km")):
        m = D <= R; L = {}
        for ora in (9, 10, 11, 12, 13, 15, 18):
            a = []
            for z, v in ZI.items(): e = dt.datetime.fromisoformat(z).replace(tzinfo=UTC, hour=ora); g = [x[4] for x in v if x[2] <= e]; a.append(100 * float((np.logical_or.reduce(g) & m).sum()) / m.sum() if g else 0.)
            a = np.array(a); L["%02d UTC" % ora] = "≥ 50 %% utilizabil în %d zile din %d, median %.0f %%" % ((a >= 50).sum(), len(a), np.median(a))
        S("la emitere, numai ce era publicat,", nume, L)


if __name__ == "__main__": main(sys.argv[1])
