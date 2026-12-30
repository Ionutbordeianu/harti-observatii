"""CAPE Sharpening, etapa 1, corectată (B47-9): acoperirea vaporilor de apă Sentinel-3 pe o grilă fixă de 3 km, fără pixeli numărați de două ori. Citește numai decupajele păstrate de tcwv.py. python tcwv_grila.py DOSAR
   Vechea acoperire înmulțea numărul pixelilor cu aria mediană a unuia; pixelii OLCI se suprapun spre marginea fâșiei, de aceea ieșea până la 129 %. Aici o celulă se numără o dată:
     văzută       are cel puțin un pixel geolocalizat și valid ca măsurătoare (fără „invalid”, „cosmetic”)
     fără nor     cel puțin jumătate din pixelii ei trec toate măștile
     utilizabilă  fără nor, iar mediana pixelilor buni are convergență ȘI incertitudine ≤ 6 kg/m² (pragul: fixat aici, înaintea oricărui scor; fără convergență, incertitudinile sar la 12–21)
   Geolocalizarea: câmpul de abateri locale al vaporilor se compară cu relieful, la deplasări de −9 … +9 km; dacă geolocalizarea este bună, anticorelația cea mai puternică este la 0 … 3 km.
   Disponibilitatea: ora REALĂ a publicării din catalog, pentru fiecare trecere; la fiecare emitere intră numai ce era deja publicat. Percentila întârzierii nu se folosește la acceptare."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
from scipy.ndimage import uniform_filter
UTC = dt.timezone.utc; S = lambda *a: print("TG|", *a, flush=True); PAS = 3.; R0 = 402.; N = int(2 * R0 / PAS); LA0, LO0 = 45.4353, 28.0480; KY = 110.57; UNC = 6.
STEAG = {"invalid": 8, "cosmetic": 16, "total_clouds": 32, "cloud_ambiguous": 64, "cloud_border": 128, "snow_ice": 256, "straylight": 512, "saturated": 8192, "convergence": 16384}
def km(la, lo): return (la - LA0) * KY, (lo - LO0) * 111.32 * np.cos(np.radians(la))      # proiecție sinusoidală: celulele au aceeași arie


def grila(la, lo, tcwv, unc, steag):
    """(văzut, fără nor, utilizabil: bool N × N; tcwv mediu, incertitudinea mediană aproximată prin medie). Un pixel fără coordonate nu există"""
    y, x = km(la, lo); g = np.isfinite(y) & np.isfinite(x); i, j = np.full(la.shape, -1), np.full(la.shape, -1); i[g] = np.floor((y[g] + R0) / PAS); j[g] = np.floor((x[g] + R0) / PAS); m = g & (i >= 0) & (i < N) & (j >= 0) & (j < N) & ((steag & (STEAG["invalid"] | STEAG["cosmetic"])) == 0); k = i * N + j
    f = lambda q, w=None: np.bincount(k[q], None if w is None else w[q], N * N).reshape(N, N); n = f(m); bun = m & np.isfinite(tcwv); nb = f(bun); c = bun & ((steag & STEAG["convergence"]) != 0) & np.isfinite(unc); nc = f(c)
    with np.errstate(all="ignore"): T = f(bun, np.nan_to_num(tcwv).astype(float)) / nb; U = f(c, np.nan_to_num(unc).astype(float)) / nc; Tc = f(c, np.nan_to_num(tcwv).astype(float)) / nc
    v = n > 0; s = v & (nb * 2 >= n) & (nb > 0); u = s & (nc * 2 >= n) & (np.nan_to_num(U, nan=99.) <= UNC); return v, s, u, T, U, Tc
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
    Z = collections.defaultdict(list); P = []; vechi = []
    for f in F:
        q = np.load(f); info = json.loads(str(q["info"])); v, s, u, T, U, Tc = grila(q["lat"].astype(float), q["lon"].astype(float), q["tcwv"].astype(float), q["unc"].astype(float), q["steaguri"].astype(np.uint32)); obs = dt.datetime.strptime(os.path.basename(f)[10:22], "%Y%m%d%H%M").replace(tzinfo=UTC); d, h = info["publicat"].split(); pub = obs.replace(day=int(d), hour=int(h[:2]), minute=int(h[3:])); pub += dt.timedelta(days=0 if pub >= obs else 28)
        A = {}
        for nume, R in (("60 km", 60), ("100 km", 100), ("400 km", 400)): m = D <= R; A[nume] = [round(100 * float((a & m).sum()) / m.sum(), 1) for a in (v, s, u)]
        assert max(max(a) for a in A.values()) <= 100
        g = geolocalizare(T, u, H) if H is not None else None; m = u & (D <= 400); vechi.append(info.get("400 km", {}).get("văzut %", 0)); fam = os.path.basename(f)[5:9]
        S(fam, obs.strftime("%Y-%m-%d %H:%M"), "publicat", pub.strftime("%H:%M"), "(%.1f h)" % ((pub - obs).total_seconds() / 3600), "| văzut / fără nor / utilizabil %:", A, "| înainte, 400 km văzut %:", vechi[-1], "| incertitudine medie", round(float(np.nanmean(U[m])), 1) if m.any() else "–", "| geolocalizare", g); Z[str(obs.date())].append((fam, obs, pub, A, u)); g and P.append(g)
    S("acoperirea veche cea mai mare:", max(vechi), "% ; cea nouă nu trece de 100 % prin construcție"); r = collections.Counter(np.hypot(*p[1]) <= 3.01 for p in P); S("geolocalizare: treceri judecate", len(P), "| optimul la cel mult 3 km:", r[True], "| corelația la 0, mediana:", round(float(np.median([p[0] for p in P])), 3) if P else "–")
    ZI = {z: [x for x in v if x[0] == "1121"] for z, v in Z.items()}; ZI = {z: v for z, v in ZI.items() if v}; S("zile", len(ZI))
    for R, nume in ((60, "60 km"), (100, "100 km"), (400, "400 km")):
        m = D <= R; L = {}
        for ora in (9, 10, 11, 12, 13, 15, 18):
            a = []
            for z, v in ZI.items(): e = dt.datetime.fromisoformat(z).replace(tzinfo=UTC, hour=ora); g = [x[4] for x in v if x[2] <= e]; a.append(100 * float((np.logical_or.reduce(g) & m).sum()) / m.sum() if g else 0.)
            a = np.array(a); L["%02d UTC" % ora] = "≥ 50 %% utilizabil în %d zile din %d, median %.0f %%" % ((a >= 50).sum(), len(a), np.median(a))
        S("la emitere, numai ce era publicat,", nume, L)


if __name__ == "__main__": main(sys.argv[1])
