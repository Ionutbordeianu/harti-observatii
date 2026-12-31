"""CI-Guard, predictorii (PROTOCOL_CI, secțiunile 5 și 6): hărți pe celule de 10 km din satelit, fulgere și ECMWF 0,25°, pentru zilele din iulie–august 2026. Nu citește nicio naștere și nu calculează niciun scor.
   python ci_arhiva.py satelit ZIUA IESIRE. Modelul numeric: ci_ecmwf.py
   Ziua = emiterile de la ZIUA 05:30 la ZIUA + 1, 05:30, din 30 în 30 de minute. La fiecare emitere se ia numai ultimul produs deja PUBLICAT (ora din catalogul Data Store, respectiv LastModified pe oglinda AWS); orele se păstrează lângă date.
   Ce lipsește este NaN, nu senin și nu zero. Categoriile (starea norului, calitatea) se păstrează ca fracții pe fiecare valoare din fișier, neinterpretate; înțelesul lor se citește din atribute."""
import collections, datetime as dt, io, json, os, sys, time
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("CP|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); D30 = dt.timedelta(minutes=30)
LA = np.arange(42.5, 49.51, .09); LO = np.arange(19., 33.01, .13); FORMA = len(LA) - 1, len(LO) - 1; CUTIE = LA[0], LA[-1], LO[0], LO[-1]      # celule de circa 10 × 10 km, sud → nord, vest → est


def celula(la, lo):
    """indicele celulei, −1 în afara grilei sau fără coordonate"""
    i, j = np.floor((la - LA[0]) / .09), np.floor((lo - LO[0]) / .13); ok = np.isfinite(i) & np.isfinite(j) & (i >= 0) & (i < FORMA[0]) & (j >= 0) & (j < FORMA[1]); return np.where(ok, np.nan_to_num(i) * FORMA[1] + np.nan_to_num(j), -1).astype(int)
def numar(c, m): return np.bincount(c[(c >= 0) & m], minlength=FORMA[0] * FORMA[1]).reshape(FORMA)
def extrem(c, x, m):
    r = np.full(FORMA[0] * FORMA[1], np.inf); w = (c >= 0) & m & np.isfinite(x); np.minimum.at(r, c[w], x[w]); return np.where(np.isfinite(r), r, np.nan).reshape(FORMA)
def medie(c, x, m): w = (c >= 0) & m & np.isfinite(x); n = np.bincount(c[w], minlength=FORMA[0] * FORMA[1]); return np.divide(np.bincount(c[w], x[w], FORMA[0] * FORMA[1]), n, out=np.full(n.shape, np.nan), where=n > 0).reshape(FORMA)
def ultimul(L, e, vechi): p = [x for x in L if x[1] <= e and x[0] >= e - dt.timedelta(minutes=vechi)]; return p[-1] if p else None


def decupaj(f):
    """felia care acoperă cutia, pe grila de 2 km a produselor FCI, și coordonatele fără paralaxă"""
    from geneza import geos
    X, Y = (f[k][:] * f[k].attrs["scale_factor"][0] + f[k].attrs["add_offset"][0] for k in "xy"); la, lo = geos(X[::8][None], Y[::8][:, None]); i, j = np.where((la >= CUTIE[0] - 1) & (la <= CUTIE[1] + 1) & (lo >= CUTIE[2] - 1) & (lo <= CUTIE[3] + 1)); q = np.s_[i.min() * 8:i.max() * 8 + 8, j.min() * 8:j.max() * 8 + 8]; return q, *geos(X[q[1]][None], Y[q[0]][:, None])


def satelit(zi, ies):
    import h5py, mtg; from geneza import descarcari
    z = dt.datetime.fromisoformat(zi).replace(tzinfo=UTC); EM = [z + dt.timedelta(hours=5, minutes=30) + k * D30 for k in range(int(os.environ.get("EMITERI", "49")))]; a, b = EM[0] - dt.timedelta(minutes=60), EM[-1] + dt.timedelta(minutes=10); L = {}; nr = collections.Counter(); R = collections.defaultdict(list); ST = []; vaz = set()
    for c in ("0681", "0678", "0683", "0691"): L[c] = mtg.cauta("EO:EUM:DAT:" + c, a, b); q = sorted((x[1] - x[0]).total_seconds() / 60 for x in L[c]); S(zi, c, "produse", len(L[c]), "publicare după sfârșitul scanării, minute: median %.1f, max %.1f" % (q[len(q) // 2], q[-1]) if q else "")
    def deschide(c, p):
        if p is None: nr[c + " fără produs publicat"] += 1; return None
        try: B = mtg.adu("EO:EUM:DAT:" + c, p[2]); return h5py.File(io.BytesIO(next(iter(B.values()))), "r")
        except Exception as e: nr[c + " necitit: " + repr(e)[:70]] += 1; return None
    gol = lambda: np.full(FORMA, np.nan, np.float32); t0 = time.time()
    for e in EM:
        p = {c: ultimul(L[c], e, 30) for c in ("0681", "0678", "0683")}; ST.append({"e": K(e), **{c: [K(x[0]), x[1].isoformat()] if x else None for c, x in p.items()}}); u = {}; dl = None
        f = deschide("0681", p["0681"])
        if f is not None:
            q, la, lo = decupaj(f); v = f["cloud_top_temperature"][q].astype(float); v[v == 65535] = np.nan; T = v * .01; g = lambda n: np.where((w := f[n][q].astype(float)) == -127, 0, w) * .01; dl = p["0681"][0], g("delta_latitude"), g("delta_longitude"); c = celula(la + dl[1], lo + dl[2]); tot = np.ones(c.shape, bool)
            if "0681" not in vaz: vaz.add("0681"); S("0681 mărimi:", {n: (str(o.dtype), {a_: str(o.attrs[a_])[:200] for a_ in o.attrs if a_ in ("long_name", "units", "flag_meanings", "flag_values", "scale_factor", "_FillValue")}) for n, o in f.items() if getattr(o, "ndim", 0) == 2})
            u.update(ctt_min=extrem(c, T, tot), ctt_med=medie(c, T, tot), n_pix=numar(c, tot), n_nor=numar(c, np.isfinite(T)), **{"n_sub_%d" % k: numar(c, np.nan_to_num(T, nan=999) <= k) for k in (273, 253, 233)}); f.close()
        f = deschide("0678", p["0678"])
        if f is not None:
            q, la, lo = decupaj(f); x = f["cloud_state"][q]; y = f["quality_overall_processing"][q]
            if dl is not None and dl[0] == p["0678"][0] and dl[1].shape == la.shape: la, lo = la + dl[1], lo + dl[2]      # aceeași scanare, aceeași grilă: paralaxa vârfului; un pixel fără nor are deplasarea 0
            else: nr["masca fără paralaxă"] += 1
            if "0678" not in vaz: vaz.add("0678"); S("0678:", {n: {a_: str(f[n].attrs[a_])[:400] for a_ in f[n].attrs} for n in ("cloud_state", "quality_overall_processing", "quality_illumination")}, "| enumerare:", h5py.check_enum_dtype(f["cloud_state"].dtype), h5py.check_enum_dtype(f["quality_overall_processing"].dtype), "| valori în cutie:", dict(collections.Counter(x.ravel().tolist())), dict(collections.Counter(y.ravel().tolist())))
            c = celula(la, lo); u["m_pix"] = numar(c, np.ones(c.shape, bool)); u.update({"m_stare_%d" % k: numar(c, x == k) for k in range(8)}); u.update({"m_calit_%d" % k: numar(c, y == k) for k in range(4)}); f.close()
        f = deschide("0683", p["0683"])
        if f is not None:
            N = {}
            for n in ("latitude", "longitude", "percent_cloud_free", "k_index", "lifted_index", "prec_water_low", "prec_water_mid", "prec_water_high", "prec_water_total"):
                o = f[n]; v = o[:].astype(float); fv = o.attrs.get("_FillValue"); w = np.zeros(v.shape, bool) if fv is None else v == float(np.ravel(fv)[0]); v[w] = np.nan; N[n] = v * float(np.ravel(o.attrs.get("scale_factor", 1.))[0]) + float(np.ravel(o.attrs.get("add_offset", 0.))[0])
            if "0683" not in vaz: vaz.add("0683"); S("0683:", {n: {a_: str(f[n].attrs[a_])[:120] for a_ in f[n].attrs} for n in ("k_index", "latitude", "percent_cloud_free")}, {n: [round(float(q_), 2) for q_ in np.nanpercentile(v, [0, 50, 100])] for n, v in N.items()})
            c = celula(N.pop("latitude"), N.pop("longitude")); u.update({"g_" + n: medie(c, v, np.ones(c.shape, bool)) for n, v in N.items()}); f.close()
        [R[k].append((u[k] if k in u else gol()).astype(np.float32)) for k in set(u) | set(R)]
        for k in R:                                          # un câmp apărut mai târziu primește NaN la emiterile dinainte
            while len(R[k]) < len(ST): R[k].insert(0, gol())
        if e.minute == 0 and e.hour % 6 == 0: S(zi, K(e), "%.0f s" % (time.time() - t0), dict(nr))
    ep = dt.datetime(2000, 1, 1, tzinfo=UTC); F, TF = [], []
    for x in L["0691"]:
        try: d = descarcari(mtg.adu("EO:EUM:DAT:0691", x[2])); s = (x[0] - ep).total_seconds(); F.append(numar(celula(d[:, 0], d[:, 1]), np.ones(len(d), bool)).astype(np.uint16)); TF.append((K(x[0]), x[1].isoformat()))
        except Exception as er: nr["0691 necitit: " + repr(er)[:70]] += 1
    np.savez_compressed("%s/sat_%s.npz" % (ies, zi), la=LA, lo=LO, stari=np.array(json.dumps(ST)), fulgere=np.array(F), fulgere_ore=np.array(json.dumps(TF)), **{k: np.array(v) for k, v in R.items()}); S(zi, "GATA %.0f s" % (time.time() - t0), dict(nr), "| emiteri", len(ST), "| câmpuri", {k: round(float(np.isfinite(np.array(v)).any((1, 2)).mean()), 2) for k, v in sorted(R.items())}, "| fulgere", int(np.sum(F)) if F else None, "în", len(F), "produse")


if __name__ == "__main__": os.makedirs(sys.argv[3], exist_ok=True); {"satelit": satelit}[sys.argv[1]](sys.argv[2], sys.argv[3])      # ECMWF: ci_ecmwf.py (B47-12)
