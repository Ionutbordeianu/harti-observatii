"""Doar citește. Ploaia ALARO, etapă cu etapă: GRIB-ul ANM (ecCodes) -> decodorul portalului -> interpolare -> ploaia pe oră -> refine_fields -> rotunjire -> fișierul publicat.
python alaro_etape.py <pagini harti-meteo> <rularea AAAALLZZHH>   (codul de producție vine din ./_meteo)"""
import json, os, sys, urllib.request as u
from datetime import datetime, timedelta, timezone
import numpy as np, eccodes as ec
sys.path[:0] = [os.path.abspath("_meteo"), os.getcwd()]; import alaro_harti as al, evaluare as e, obs_harti as ob, radar_galati as rg
N, RUN = sys.argv[1:3]; rau = []; P_ = lambda *a: print("ET|", *a, flush=True)
def v(ce, ok, det=""): P_("%s %s — %s" % ("✅" if ok else "❌", ce, det)); ok or rau.append(ce)
js = lambda p: json.loads((lambda t: t[t.index("=") + 1:].strip().rstrip(";"))(open(p, encoding="utf-8").read())); oj = lambda p: json.loads((lambda t: t[t.index("]=") + 2:].strip().rstrip(";"))(open(p, encoding="utf-8").read()))
CH, CW = al.CH, al.CW; LON, LAT = al._FLON, al._FLAT; zf = al.relief(); gi, gj = int(round((28.05 - al.FLON0) / al.FDLON)), int(round((45.43 - al.FLAT0) / al.FDLAT))
M = ob.ro_mask(); ro = np.zeros((CH, CW), bool); a_ = np.abs(ob.GLAT[:, 0][:, None] - LAT[:, 0][None]).argmin(0); b_ = np.abs(ob.GLON[0][:, None] - LON[0][None]).argmin(0); ro = M[np.ix_(a_, b_)]
in_ = (LON >= ob.GLON.min()) & (LON <= ob.GLON.max()) & (LAT >= ob.GLAT.min()) & (LAT <= ob.GLAT.max()); ro &= in_
km = np.hypot((LON - 28.05) * 111.32 * np.cos(np.radians(45.43)), (LAT - 45.43) * 110.57)
Z = {"toată harta": np.ones_like(ro), "România": ro, "România < 300 m": ro & (zf < 300), "România 300–800 m": ro & (zf >= 300) & (zf < 800), "România > 800 m": ro & (zf >= 800), "Galați, 40 km": km <= 40}
def brut(h):
    for k in range(5):
        try: return u.urlopen(al.BASE + "alaro4_grib_%s_%02d" % (RUN, h), timeout=120).read()
        except Exception as x: er = x
    raise er
def ecc(b, par, lev, tip):
    o = 0
    while (o := b.find(b"GRIB", o)) >= 0:
        L = int.from_bytes(b[o + 4:o + 7], "big"); i = ec.codes_new_from_message(b[o:o + L]); q = lambda k: ec.codes_get(i, k)
        if (q("indicatorOfParameter"), q("level"), ec.codes_get(i, "indicatorOfTypeOfLevel", int)) == (par, lev, tip):
            assert "%d%02d" % (q("dataDate"), q("dataTime") // 100) == RUN and q("jScansPositively"); a = ec.codes_get_values(i).reshape(q("Nj"), q("Ni")); ec.codes_release(i); return a
        ec.codes_release(i); o += L
def factori(F):
    """w din refine_fields (alaro_harti.py), scris separat; egalitatea cu codul de producție se verifică la fiecare oră"""
    t = lambda k: al.to_fine(F[k]["v"]); zm = t("zsfc") / al.G0; dz = zf - zm; low = t("z850") / al.G0 - zm < 600; us = np.where(low, t("u700"), t("u850")); vs = np.where(low, t("v700"), t("v850"))
    s = al.gblur(us * al.relief.dzdx + vs * al.relief.dzdy, 3000.0) / 0.08; vant = (1 + .45 * np.clip(s, 0, 4)) * np.exp(-.3 * np.clip(-s, 0, 4)); alt = 1 + .2 * np.clip(dz / 500., -1, 2)
    return [np.clip(x, .25, 3.5).astype(np.float32) for x in (vant * alt, vant, alt)] + [np.hypot(us, vs)]
rap = lambda w: w / np.maximum(al.gblur(w, al.SIGMA_M), 1e-3); cu = lambda p: np.round(p / .02) * .02; lat5 = lambda x: al.gblur(x, 9000.0)
HH = [h for h in range(1, 79)]; al.MISSING.clear(); al.DERIVED.clear(); E = ("1 ecCodes, interpolat, apoi pe oră", "2 ecCodes, interpolarea portalului", "3 portal: pe oră, apoi interpolat", "4 refine_fields", "5 rotunjit la 0,02", "6 publicat", "C conservativ (experiment)", "C rotunjit", "D echilibrat local (experiment)")
T = {k: np.zeros((CH, CW)) for k in E}; ORE = {k: [] for k in ("3", "5", "C", "D")}; DE = dict.fromkeys(("dec", "w", "pub"), 0.); X = {k: np.zeros((CH, CW)) for k in ("local", "rest", "vant", "alt")}; SIT = {}; m1 = m2 = 0; st = None; nat = natp = 0.
pd = N + "/data/" + RUN; arep = os.path.exists(pd + "/meta.js") and js(pd + "/meta.js")["hours"] == HH; UN = []
lo, la = LON[0], LAT[:, 0]
def bil(a):
    y = (la - al.LAT1) / al.DLAT; x = (lo - al.LON1) / al.DLON; j = np.floor(y).astype(int); i = np.floor(x).astype(int); fy = (y - j)[:, None]; fx = (x - i)[None]; J, I = np.ix_(j, i); return a[J, I] * (1 - fy) * (1 - fx) + a[J, I + 1] * (1 - fy) * fx + a[J + 1, I] * fy * (1 - fx) + a[J + 1, I + 1] * fy * fx
for h in HH:
    b = brut(h); A = ecc(b, 61, 0, 1); F = {}; al.parse_messages(b, F); DE["dec"] = max(DE["dec"], float(abs(F["prectot"]["v"] - A).max())); al.fill_missing(F, set(al.WANT.values()) - set(F)); F = al.crop(al.derive(F))
    c = np.clip(bil(A), 0, None); s = np.maximum(c, m1); T[E[0]] += s - m1; m1 = s; c = np.clip(al.to_fine(A[al.J0:al.J1 + 1, al.I0:al.I1 + 1]), 0, None).astype(float); s = np.maximum(c, m2); T[E[1]] += s - m2; m2 = s
    st = al.pe_interval(st, F); P = np.clip(al.to_fine(F["prectot"]["v"]), 0, None).astype(float); w, wv, wa, U = factori(F); r = rap(w); T2 = al.to_fine(F["t2m"]["v"]) - 273.15; R = al.refine_fields(F); Q = R["prectot"]["v"].astype(float); DE["w"] = max(DE["w"], float(abs(P * r - Q).max()))
    B = w * al.gblur(P / np.maximum(al.gblur(w, al.SIGMA_M), 1e-3), al.SIGMA_M).astype(float); T[E[2]] += P; T[E[3]] += Q; T[E[4]] += cu(Q); T[E[6]] += B; T[E[7]] += cu(B); Y = Q * (lat5(P) + 1e-6) / (lat5(Q) + 1e-6); T[E[8]] += Y; [ORE[k].append(x.astype(np.float32)) for k, x in (("3", P), ("5", cu(Q)), ("C", cu(B)), ("D", cu(Y)))]
    if arep:
        f = oj(pd + "/h%02d.js" % h)["f"]["prectot"]; p = (rg._unpack_med(f["d"], CH, CW) + f["k0"]) * f["st"]; T[E[5]] += p; DE["pub"] = max(DE["pub"], float(abs(p - cu(Q)).max()))
    l = lat5(r); X["local"] += P * (l - 1); X["rest"] += P * (r - l); X["vant"] += P * (rap(wv) - 1); X["alt"] += P * (rap(wa) - 1); UN.append([r[z].mean() for z in Z.values()])
    if P[ro].sum() > 0:
        g = ro & (P >= .05); q = float(U[g].mean()) if g.any() else 0
        for k in ("vânt 850 " + ("< 8" if q < 8 else "8–15" if q < 15 else "> 15") + " m/s", "la sol " + ("sub" if g.any() and T2[g].mean() < 0 else "peste") + " 0 °C"):
            x = SIT.setdefault(k, [0, 0., 0., 0.]); x[0] += 1; x[1] += P[ro].sum(); x[2] += Q[ro].sum(); x[3] += B[ro].sum()
P_("RULAREA", RUN, "publicată pe site:", bool(arep), "| cea mai mare diferență: decodor–ecCodes %.2e mm; reconstituirea factorului–refine_fields %.2e mm; publicat–refăcut acum %.2e mm" % (DE["dec"], DE["w"], DE["pub"]))
for n, z in Z.items():
    P_("%-18s" % n, "; ".join("%s: %.3f" % (k[:1] + (" exp" if "conserv" in k else " exp rot" if k == "C rotunjit" else ""), T[k][z].mean()) for k in E if arep or k[0] != "6"), "| 4 față de 3: %+.2f%%; 5 față de 4: %+.2f%%; C față de 3: %+.2f%%; D față de 3: %+.2f%%" % tuple(100 * (T[a][z].sum() / max(T[b][z].sum(), 1e-9) - 1) for a, b in ((E[3], E[2]), (E[4], E[3]), (E[6], E[2]), (E[8], E[2]))))
P_("Galați, punctul:", "; ".join("%s %.3f" % (k[:1], T[k][gj, gi]) for k in E if arep or k[0] != "6"))
for n in ("toată harta", "România"):
    z = Z[n]; P_("pierderea din refine_fields, %s, mm: total %+.4f = media locală a factorului sub 1: %+.4f + restul (așezarea ploii față de factor): %+.4f | numai vântul pe pantă %+.4f; numai altitudinea %+.4f" % (n, (T[E[3]] - T[E[2]])[z].mean(), X["local"][z].mean(), X["rest"][z].mean(), X["vant"][z].mean(), X["alt"][z].mean()))
P_("ploaie uniformă de 1 mm: factorul mediu pe zone:", dict(zip(Z, ["%.4f" % x for x in np.mean(UN, 0)])))
for k, x in sorted(SIT.items()): P_("România,", k, "ore", x[0], "| 4 față de 3: %+.2f%% | C față de 3: %+.2f%% | parte din ploaie %.0f%%" % (100 * (x[2] / x[1] - 1), 100 * (x[3] / x[1] - 1), 100 * x[1] / T[E[2]][ro].sum()))
for n in ("toată harta", "România"):
    for k in (E[2], E[4], E[7], E[8]):
        a = np.where(Z[n], T[k], -1); j, i = np.unravel_index(a.argmax(), a.shape); d = np.hypot((LON - LON[j, i]) * 111.32 * np.cos(np.radians(LAT[j, i])), (LAT - LAT[j, i]) * 110.57) <= 15
        P_("maximul, %s, etapa %s: %.1f mm la %.2fN %.2fE, relief %d m (văzut de ALARO %d m) | acolo etapa 3: %.1f, 5: %.1f, C: %.1f | media pe 15 km: 3: %.1f, 5: %.1f, C: %.1f" % (n, k[:1], a[j, i], LAT[j, i], LON[j, i], zf[j, i], al.gblur(zf, 3000.)[j, i], T[E[2]][j, i], T[E[4]][j, i], T[E[7]][j, i], T[E[2]][d].mean(), T[E[4]][d].mean(), T[E[7]][d].mean()))
S = json.load(open("_stare/arhiva_orara.json")); e.STATIONS = "_stare/data/stations.js"; ID, LO, LA, NU = e.stations(); al_ = e.station_alt(); t0 = datetime.strptime(RUN, "%Y%m%d%H").replace(tzinfo=timezone.utc); O = {k: np.array(x) for k, x in ORE.items()}; W = []; ACOP = np.zeros((3, 7), int)
for d in range(3):
    for n, s in enumerate(ID):
        y = np.array([np.nan if (q := e.obs_value(S.get(str(s)), t0 + timedelta(hours=24 * d + k + 1), "P")) is None else q for k in range(24)]); ok = np.isfinite(y); j, i = int(round((LA[n] - al.FLAT0) / al.FDLAT)), int(round((LO[n] - al.FLON0) / al.FDLON)); ACOP[d, min(int(ok.sum()) // 4, 6)] += 1
        if ok.sum() >= 20 and 0 <= j < CH and 0 <= i < CW: W.append([d, int(s), al_[n], float(zf[j, i]), y[ok].sum()] + [float(O[k][24 * d:24 * d + 24, j, i][ok].sum()) for k in ("3", "5", "C", "D")])   # aceleași ore la model și la pluviometru
P_("stații după numărul de ore cu ploaie măsurată (0–3, 4–7, …, 20–23, 24), pe zile:", ACOP.tolist())
W = np.array(W)
if len(W): P_("PLUV", json.dumps([[round(float(q), 2) for q in x] for x in W], separators=(",", ":")))
v("decodorul portalului = ecCodes", DE["dec"] < .001, "%.2e mm" % DE["dec"]); v("factorul reconstituit = refine_fields", DE["w"] < 1e-3, "%.2e mm" % DE["w"])
if arep: v("fișierele publicate = etapa 5 refăcută", DE["pub"] < 1e-3, "%.2e mm" % DE["pub"])
P_("REZULTAT", "PICĂ " + "; ".join(rau) if rau else "verificările de identitate trec"); sys.exit(1 if rau else 0)
