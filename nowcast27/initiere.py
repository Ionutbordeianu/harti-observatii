"""CI-Guard: definiția obiectivă a unei celule convective noi, pe compozitele de 5 minute (1 km), și clasa ei la fiecare termen. PROTOCOL_CI.md, secțiunea 3; scris înaintea oricărui scor.
   python initiere.py ruleaza FISIER_r_B.npz IESIRE | aduna DOSAR
   NAȘTERE la momentul t0: (1) o arie de cel puțin 10 km² cu ≥ 35 dBZ; (2) niciun pixel ≥ 35 dBZ la cel mult 15 km în cele 10 minute dinainte și la cel mult 5 km în cele 30 de minute dinainte; (3) persistă: în fiecare din următoarele două cadre
   există ≥ 35 dBZ, cel puțin 10 km², la cel mult 10 km. Pragul și (2) urmează Colbert și colab. (2019), folosiți și de Fan și colab.; aria și (3) sunt alegerea noastră, contra ecourilor false.
   Dacă în vecinătatea de 15 km sub 90 % din pixeli erau măsurați în oricare din cadrele dinainte, momentul nu se poate stabili: „naștere nesigură”, numărată separat.
   CLASA la termenul L, din datele emiterii e, în jurul locului de unde vine aerul (raza 10 km + 18 km/h × L, ca în regim.py):
     adusa        exista deja ≥ 35 dBZ         intensificare   exista ecou ≥ 0,1 mm/h, dar sub 35 dBZ         noua   niciun ecou ≥ 0,1 mm/h         necunoscut   sub 90 % măsurat"""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
from scipy.ndimage import distance_transform_edt, label, uniform_filter
UTC = dt.timezone.utc; S = lambda *a: print("CI|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D5 = dt.timedelta(minutes=5); TER = (30, 60, 90, 120, 150, 180); CLASE = ("noua", "intensificare", "adusa", "necunoscut"); PRAG, ARIE = 35., 10; raza = lambda L: 10. + 18. * L / 60
def disc(r): y, x = np.ogrid[-r:r + 1, -r:r + 1]; return y * y + x * x <= r * r
def arii(m): L, n = label(m, np.ones((3, 3))); s = np.bincount(L.ravel()); s[0] = 0; return L, [k for k in range(1, n + 1) if s[k] >= ARIE]
def departe(m): return distance_transform_edt(~m) if m.any() else np.full(m.shape, 1e9)


def nasteri(cadre, k):
    """cadre(j) = (z în dBZ cu NaN unde nu este ecou, măsurat: bool) sau None; k = indicele cadrului judecat. Întoarce [(rând, coloană, km², sigur)]"""
    C = {j: cadre(k + j) for j in range(-6, 3)}
    if C[0] is None: return []
    tare = lambda j: np.nan_to_num(C[j][0], nan=-99.) >= PRAG; L, B = arii(tare(0)); O = []
    if not B: return O
    ist = [j for j in range(-6, 0) if C[j] is not None]; d10 = [departe(tare(j)) for j in ist if j >= -2]; d30 = [departe(tare(j)) for j in ist]; ac = [uniform_filter(C[j][1].astype(np.float32), 27, mode="constant") for j in ist]; dupa = []
    for j in (1, 2):
        if C[j] is None: dupa.append(None); continue
        l, b = arii(tare(j)); dupa.append(departe(np.isin(l, b)) if b else np.full(L.shape, 1e9))
    for b in B:
        m = L == b
        if any(d[m].min() <= 15 for d in d10) or any(d[m].min() <= 5 for d in d30): continue
        if any(d is not None and d[m].min() > 10 for d in dupa): continue
        y, x = np.where(m); c = int(round(y.mean())), int(round(x.mean())); O.append(c + (int(m.sum()), len(ist) == 6 and not any(d is None for d in dupa) and all(a[c] >= .9 for a in ac)))
    return O


def clasa(rate, z, L, oy, ox):
    """clasa la termenul L; rate, z = câmpurile emiterii; (oy, ox) = originea aerului, în indicii grilei"""
    H, W = rate.shape
    if not (np.isfinite(oy) and np.isfinite(ox)): return "necunoscut"
    R = raza(L); y, x = np.ogrid[:H, :W]; d = (y - oy) ** 2 + (x - ox) ** 2 <= R * R; plin = np.pi * R * R
    if (d & np.isfinite(rate)).sum() < .9 * plin: return "necunoscut"          # și ce iese din domeniu scade acoperirea
    if (np.nan_to_num(z[d], nan=-99.) >= PRAG).any(): return "adusa"
    return "intensificare" if (np.nan_to_num(rate[d]) >= .1).any() else "noua"


def tara(la, lo, inele):
    m = np.zeros(la.shape, bool)
    for I in inele:
        P = np.asarray(I, float)[:, :2]; q = np.zeros(la.shape, bool)
        for (x1, y1), (x2, y2) in zip(P, np.roll(P, -1, 0)):
            if y1 != y2: q ^= ((y1 > la) != (y2 > la)) & (lo < (x2 - x1) * (la - y1) / (y2 - y1) + x1)
        m |= q
    return m


def ruleaza(f, ies):
    import warnings; warnings.simplefilter("ignore"); import radar_galati as rg; from romania_contur import INELE
    q = np.load(f); KM = {str(k): n for n, k in enumerate(q["cadre"])}; R, C, Z, Q = (q[k] for k in ("rate", "cls", "z", "qv")); sh = R.shape[1:]; cal = lambda n: np.unpackbits(Q[n])[:sh[0] * sh[1]].reshape(sh).astype(bool); P = rg.PSL; la, lo = rg.GLAT[P], rg.GLON[P]; y0, x0 = P[0].start or 0, P[1].start or 0; de = lambda n: np.where(R[n] == 65535, np.nan, R[n] / 100.).astype(np.float32); zv = lambda n: np.where(Z[n] > 0, (Z[n].astype(np.float32) - 40) / 2, np.nan)
    gl = np.hypot((la - 45.4353) * 110.57, (lo - 28.0480) * 78.2); ro = tara(la, lo, INELE); DOM = {"400 km": rg.INSIDE, "Galați 100 km": gl <= 100, "Galați 60 km": gl <= 60, "România": ro & rg.INSIDE}
    def load_comp(m, kind=""):
        if m not in KM: return None
        n = KM[m]; r = de(n); x = np.full((rg.GH, rg.GW), np.nan, np.float32); x[P] = r if not kind else np.where(np.isfinite(r), np.where((C[n] >= 3) & np.isfinite(zv(n)), zv(n), rg.NC_ZZERO), np.nan); return x
    rg.NC_STEPS = 36; rg.load_comp = load_comp; z0 = dt.datetime.strptime(min(KM), "%Y%m%d%H%M").replace(tzinfo=UTC); zi = (z0 + dt.timedelta(hours=1)).date(); t_ = lambda k: K(z0 + k * D5); memo = {}
    def cadre(k):
        if k not in memo: m = t_(k); memo[k] = (np.where(cal(KM[m]), zv(KM[m]), np.nan), np.isfinite(de(KM[m])) & cal(KM[m])) if m in KM else None; [memo.pop(j) for j in list(memo) if j < k - 12]
        return memo[k]
    EV = [(k,) + e for k in range(12, 25 * 12 - 1) for e in nasteri(cadre, k)]; O = []; cer = collections.defaultdict(list)
    for k, i, j, km2, sigur in EV:
        t0 = z0 + k * D5; D = [d for d, m in DOM.items() if m[i, j]]
        if not D: continue
        o = {"t": K(t0), "lat": round(float(la[i, j]), 3), "lon": round(float(lo[i, j]), 3), "km2": km2, "sigur": bool(sigur), "dom": D, "clasa": {}}; O.append(o)
        for L in TER:                                         # emiterea :00/:30 pentru care nașterea cade în ultimele 30 de minute ale termenului
            e = t0 - dt.timedelta(minutes=L - 30); e -= dt.timedelta(minutes=e.minute % 30 or 30); cer[K(e)].append((o, L, int((t0 - e).total_seconds() // 60), i, j))
    for m, X in sorted(cer.items()):                          # pe rând: pașii deplasării unei emiteri au sute de MB
        try: nc = rg.nowcast(m) if m in KM else None
        except Exception: nc = None
        s = None if nc is None or not nc.get("mot") else (nc.get("steps") or rg.sl_steps(nc["mot"], 36))
        if s is None: [o["clasa"].__setitem__(L, "fara deplasare") for o, L, *_ in X]; continue
        n = KM[m]; r, z = np.where(cal(n), de(n), np.nan), np.where(cal(n), zv(n), np.nan)
        for o, L, l, i, j in X: q = s[max(l // 5, 1) - 1]; o["clasa"][L] = clasa(r, z, l, float(q[0][P][i, j]) - y0, float(q[1][P][i, j]) - x0)
        del nc, s
    json.dump(O, open("%s/ci_%s.json" % (ies, zi), "w")); S(zi, "nașteri în cercul de 400 km:", len(O), "sigure", sum(o["sigur"] for o in O), "| pe domenii:", {d: sum(d in o["dom"] and o["sigur"] for o in O) for d in DOM})


def aduna(dos):
    P = {os.path.basename(p)[3:-5]: json.load(open(p)) for p in sorted(glob.glob(dos + "/**/ci_*.json", recursive=True))}; S("zile", len(P)); D = ("400 km", "România", "Galați 100 km", "Galați 60 km")
    for d in D:
        X = {z: [o for o in v if d in o["dom"]] for z, v in P.items()}; S("=====", d, "nașteri sigure", sum(o["sigur"] for v in X.values() for o in v), "nesigure", sum(not o["sigur"] for v in X.values() for o in v), "| zile cu cel puțin una:", sum(any(o["sigur"] for o in v) for v in X.values()))
        S("   pe zile:", {z: sum(o["sigur"] for o in v) for z, v in X.items()}); S("   pe ora UTC:", dict(sorted(collections.Counter(o["t"][8:10] for v in X.values() for o in v if o["sigur"]).items())))
        for L in TER: c = collections.Counter(o["clasa"][str(L)] for v in X.values() for o in v if o["sigur"]); n = sum(c.values()); S("   +%d:" % L, {k: "%d (%.0f %%)" % (x, 100 * x / n) for k, x in c.most_common()}, "| zile cu celule noi:", sum(any(o["sigur"] and o["clasa"][str(L)] == "noua" for o in v) for v in X.values()))


if __name__ == "__main__": {"ruleaza": ruleaza, "aduna": aduna}[sys.argv[1]](*sys.argv[2:])
