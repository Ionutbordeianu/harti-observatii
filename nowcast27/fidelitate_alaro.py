"""Mandat 4.1: fidelitatea ALARO-4, din perechea păstrată (pereche_alaro.py). A = GRIB nativ, decodat cu ecCodes, numai remapat (biliniar) pe grila paginii; B = fișierul publicat; C = experiment: aceeași așezare după
   relief, dar cu apa păstrată pe 3 km. Nimic nu se schimbă în harti-meteo; codul lui se importă dintr-o copie fixată. A arată fidelitatea, nu adevărul meteorologic: nicio variantă nu este „mai bună” din aceste tabele.
   python fidelitate_alaro.py <harti-meteo fixat> <dosarul perechii> <rularea>"""
import json, lzma, os, sys
import numpy as np, eccodes as ec
H, D, RUN = sys.argv[1:4]; sys.path[:0] = [H, os.getcwd()]; import alaro_harti as al, obs_harti as ob, radar_galati as rg
S = lambda *a: print("AF|", RUN, *a, flush=True); rau = []; AP = D + "/publicat/" + RUN
def v(ce, ok, det=""): S("✅" if ok else "❌", ce, "—", det); ok or rau.append(ce)
oj = lambda p: json.loads((lambda t: t[t.index("]=") + 2:].strip().rstrip(";"))(open(p, encoding="utf-8").read())); J = json.load(open(D + "/pereche.json"))["rulari"][RUN]
import hashlib
v("fișierele publicate sunt cele din manifest", all(hashlib.sha256(open(AP + "/" + f, "rb").read()).hexdigest() == h for f, h in J["fisiere_publicate"].items()), len(J["fisiere_publicate"]))
SH = {x["termen"]: x["sha256"] for x in J["grib"]}; LO, LA = al._FLON, al._FLAT; zf = al.relief(); a_ = np.abs(ob.GLAT[:, 0][:, None] - LA[:, 0][None]).argmin(0); b_ = np.abs(ob.GLON[0][:, None] - LO[0][None]).argmin(0)
ro = ob.ro_mask()[np.ix_(a_, b_)] & (LO >= ob.GLON.min()) & (LO <= ob.GLON.max()) & (LA >= ob.GLAT.min()) & (LA <= ob.GLAT.max()); km = np.hypot((LO - 28.05) * 111.32 * np.cos(np.radians(LA)), (LA - 45.43) * 110.57)
g = np.radians(np.arange(360)); cerc = {r: np.mean([(LO.min() <= 28.05 + r * np.sin(q) / (111.32 * np.cos(np.radians(45.43 + r * np.cos(q) / 110.57))) <= LO.max()) and LA.min() <= 45.43 + r * np.cos(q) / 110.57 <= LA.max() for q in g]) for r in (100, 400)}
Z = {"România": ro, "Galați 100 km": km <= 100, "400 km": km <= 400, "munte > 800 m": ro & (zf > 800), "câmpie < 300 m": ro & (zf < 300)}; S("grila paginii", LO.shape, "| partea din cercuri aflată pe hartă:", {k: "%.0f %%" % (100 * x) for k, x in cerc.items()})
def ecc(b):
    o, r = 0, {}
    while o < len(b): n = int.from_bytes(b[o + 4:o + 7], "big"); i = ec.codes_new_from_message(b[o:o + n]); r[ec.codes_get(i, "indicatorOfParameter"), ec.codes_get(i, "indicatorOfTypeOfLevel", int), ec.codes_get(i, "level")] = ec.codes_get_values(i).reshape(373, 501); ec.codes_release(i); o += n
    return r
def bil(a):
    y = (LA[:, 0] - al.LAT1) / al.DLAT; x = (LO[0] - al.LON1) / al.DLON; j = np.floor(y).astype(int); i = np.floor(x).astype(int); fy = (y - j)[:, None]; fx = (x - i)[None]; J_, I = np.ix_(j, i); return a[J_, I] * (1 - fy) * (1 - fx) + a[J_, I + 1] * (1 - fy) * fx + a[J_ + 1, I] * fy * (1 - fx) + a[J_ + 1, I + 1] * fy * fx
def pub(h):
    r = {}
    for s in ("", "_p"):
        f = oj("%s/h%02d%s.js" % (AP, h, s))
        for k, x in f.get("f", {}).items():
            if k in PAS and k not in r: r[k] = (rg._unpack_med(x["d"], *LO.shape) + x["k0"]) * x["st"]
    return r
PAS = {k: al.STEP.get(k) for k in ("t2m", "rh2m", "u10", "v10", "mslp", "tcc", "prectot")}; al.MISSING.clear(); al.DERIVED.clear(); st = None; ant = prec = 0.; SC = []; A, B, C = [], [], []; M = {k: 0. for k in PAS}; EC = 0.; X = {}; mm = dict.fromkeys(PAS, 0.)
for h in range(0, 79):
    b = lzma.decompress(open("%s/grib_nativ/%s/alaro4_grib_%s_%02d.xz" % (D, RUN, RUN, h), "rb").read()); assert hashlib.sha256(b).hexdigest() == SH[h]
    if not h: continue
    N = ecc(b); F = {}; al.parse_messages(b, F); al.fill_missing(F, set(al.WANT.values()) - set(F)); F = al.crop(al.derive(F)); c = np.clip(N[61, 1, 0], 0, None); d = c - prec; SC.append([int((d < -.001).sum()), int((d < -.01).sum()), int((d < -.1).sum()), float(d.min()), float(-d[d < 0].sum()), float(d[d > 0].sum())]); prec = c; a = np.maximum(c, ant); A.append(bil(a - ant).astype(np.float32)); ant = a          # pe grila nativă: maximul de până acum, apoi remaparea
    st = al.pe_interval(st, F); P = np.clip(al.to_fine(F["prectot"]["v"]), 0, None).astype(float); EC = max(EC, float(abs(P - A[-1]).max())); I = {k: al.to_fine(F[k]["v"]).astype(float) for k in PAS}; R = al.refine_fields(F); Q = R["prectot"]["v"].astype(float)
    w = Q / np.maximum(P, 1e-9) * (P > 1e-6); zm = al.to_fine(F["zsfc"]["v"]) / al.G0; low = al.to_fine(F["z850"]["v"]) / al.G0 - zm < 600; us, vs = (np.where(low, al.to_fine(F[k + "700"]["v"]), al.to_fine(F[k + "850"]["v"])) for k in "uv"); s = al.gblur(us * al.relief.dzdx + vs * al.relief.dzdy, 3000.) / .08
    w = np.clip((1 + .45 * np.clip(s, 0, 4)) * np.exp(-.3 * np.clip(-s, 0, 4)) * (1 + .2 * np.clip((zf - zm) / 500., -1, 2)), .25, 3.5); C.append((w * al.gblur((P / np.maximum(al.gblur(w.astype(np.float32), al.SIGMA_M), 1e-3)).astype(np.float32), al.SIGMA_M)).astype(np.float32)); p = pub(h)
    for k in PAS:
        if k not in p: continue
        M[k] = max(M[k], float(np.abs(p[k] - R[k]["v"]).max()))
        if h in (1, 3, 6, 8) or h % 12 == 0:
            for n, z in Z.items(): X.setdefault((k, n), []).append([float((p[k] - I[k])[z].mean()), float(np.abs(p[k] - I[k])[z].mean()), float(np.abs(p[k] - I[k])[z].max())])
    B.append(p["prectot"].astype(np.float32))
SC = np.array(SC); S("cumulul ANM scade de la o oră la alta (grila nativă): celule × ore sub −0,001: %d, sub −0,01: %d, sub −0,1: %d, din %d; cea mai mare scădere %.3f mm; apa din scăderi %.3f %% din cea din creșteri" % (*SC[:, :3].sum(0), 78 * 373 * 501, SC[:, 3].min(), 100 * SC[:, 4].sum() / SC[:, 5].sum()))
A, B, C = map(np.stack, (A, B, C)); v("ploaia A (ecCodes, pe oră) = decodorul paginii înainte de ajustare", EC < 2e-3, "%.1e mm" % EC)
for k in PAS: v("publicat = ajustarea refăcută, %s" % k, M[k] <= PAS[k] * .51 + 1e-6 or k == "mslp" and M[k] <= PAS[k] * .51 + .02, "max %.3g, pasul de rotunjire %s" % (M[k], PAS[k]))
for n, z in Z.items():
    t = []
    for L in (1, 3, 6, 8, 78):
        a, b, c = (float(x[:L, z].sum(0).mean()) for x in (A, B, C)); r = "" if a < .1 else " (B %+.1f %%, C %+.1f %%%s)" % (100 * (b / a - 1), 100 * (c / a - 1), "; DE INVESTIGAT" if abs(b / a - 1) > .03 else ""); t.append("0–%d h: A %.3f B %.3f C %.3f%s" % (L, a, b, c, r))
    S("ploaia medie, mm,", n, "|", " | ".join(t))
for n in ("România", "Galați 100 km", "400 km", "munte > 800 m"):
    z = Z[n]; t = []
    for q in (.1, .5, 1, 2.5, 5, 10): a, b, c = (x[:, z] >= q for x in (A, B, C)); t.append("≥%g: A %d, B %d (apar %d, dispar %d), C %d" % (q, a.sum(), b.sum(), (b & ~a).sum(), (a & ~b).sum(), c.sum()))
    S("celule × ore,", n, "|", " | ".join(t))
for n in ("România", "munte > 800 m", "400 km"): S("maximul orar / în 78 h,", n, "| A %.1f / %.1f | B %.1f / %.1f | C %.1f / %.1f" % tuple(y for x in (A, B, C) for y in (x[:, Z[n]].max(), x.sum(0)[Z[n]].max())))
for k in ("t2m", "rh2m", "u10", "v10", "mslp", "tcc"): S("B − A,", k, "| medie / medie absolută / maxim:", "; ".join("%s %+.2f / %.2f / %.1f" % (n, np.mean([q[0] for q in X[k, n]]), np.mean([q[1] for q in X[k, n]]), max(q[2] for q in X[k, n])) for n in Z if (k, n) in X) or "nu este în fișierele hărții")
# meteogramele: aceleași valori ca harta, la fiecare al 3-lea punct, în limita rotunjirii ei
import base64, glob, gzip
MG = {k: np.full((78,) + tuple(-(-n // al.MG_STEP) for n in LO.shape), np.nan) for k in ("t2m", "rh2m", "u10", "v10", "mslp", "prectot")}; nt = 0
for f in glob.glob(AP + "/mg/m_*.js"):
    o = oj(f); tx, ty = (int(x) for x in os.path.basename(f)[2:-3].split("_")); w, h = o["tw"], o["th"]; nt += 1
    for k in MG:
        x = o["v"][k]; b = np.frombuffer(gzip.decompress(base64.b64decode(x["d"])), np.uint8); m = b.size // 2 // (w * h); b = b.reshape(2, m, -1)      # toate orele, întâi octeții mici, apoi cei mari
        for n in range(78): MG[k][n, ty * al.MG_TILE:ty * al.MG_TILE + h, tx * al.MG_TILE:tx * al.MG_TILE + w] = (rg._unpack_med(base64.b64encode(gzip.compress(b[:, n + m - 78].tobytes(), 1)), h, w) + x["k0"]) * x["st"]
v("meteogramele acoperă toată harta", nt and all(np.isfinite(x).all() for x in MG.values()), "%d zone" % nt)
for k in MG:
    d = max(float(np.abs(MG[k][h - 1] - (B[h - 1] if k == "prectot" else pub(h)[k])[::al.MG_STEP, ::al.MG_STEP]).max()) for h in (range(1, 79) if k == "prectot" else (1, 6, 24, 78))); v("meteograma = harta, %s" % k, d <= PAS[k] * 1.01 + 1e-5, "max %.3g" % d)
S("REZULTAT", "PICĂ " + "; ".join(rau) if rau else "verificările de identitate trec"); sys.exit(bool(rau))
