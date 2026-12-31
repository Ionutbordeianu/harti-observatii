"""MTG-S1 IRS nivel 2 (IRS-2-SVP), pregătire. python irs.py catalog | latenta COLECȚIA | citeste FISIER.nc [HARTA.json]
   La 31.12.2026 nu avem niciun fișier SVP adevărat, iar specificația EUMETSAT nu s-a putut deschide de aici. De aceea cititorul NU presupune numele variabilelor: le găsește după long_name / standard_name și unități, iar dacă un rol are mai mulți candidați sau niciunul, se oprește și cere o hartă confirmată de om pe specificație.
   Testele folosesc un fișier făcut de noi: dovedesc numai decodarea (umplere, scală, unități, decupaj), nimic meteorologic.
   Regula timpului: un produs există pentru o emitere numai dacă ora publicării din catalog este ≤ emitere."""
import collections, io, json, sys
import numpy as np
S = lambda *a: print("IR|", *a, flush=True); GAL = (45.4353, 28.0480); RAZA = 400.
ROL = {"lat": (("latitude",), ("degrees_north", "degrees", "degree_north", "deg"), 2), "lon": (("longitude",), ("degrees_east", "degrees", "degree_east", "deg"), 2), "p": (("pressure",), ("Pa", "hPa"), None), "T": (("temperature", "profile"), ("K",), 3), "q": (("water", "vapo"), ("kg/kg", "kg kg-1", "g/kg", "g kg-1", "1"), 3), "mucape": (("most", "unstable", "available"), ("J/kg", "J kg-1"), 2), "mlcape": (("mixed", "available"), ("J/kg", "J kg-1"), 2), "cin": (("inhibition",), ("J/kg", "J kg-1"), 2)}
OBLIGATORII = ("lat", "lon", "p", "T", "q")
class Neclar(Exception): pass


def text(a, k): v = a.get(k); v = v[0] if isinstance(v, np.ndarray) and v.size == 1 else v; return v.decode() if isinstance(v, bytes) else "" if v is None else str(v)
def inventar(f):
    import h5py; L = []
    def ia(n, o):                                            # trebuie să întoarcă None: altceva oprește parcurgerea
        if isinstance(o, h5py.Dataset): L.append((n, o.shape, str(o.dtype), text(o.attrs, "long_name") or text(o.attrs, "standard_name"), text(o.attrs, "units")))
    f.visititems(ia); return L
def descopera(f, harta=None):
    """{rol: numele variabilei}. O hartă dată de om are prioritate, dar variabila trebuie să existe"""
    L = inventar(f); r, neclar = dict(harta or {}), {}
    for k, v in r.items():
        if v not in f: raise Neclar("harta cere %s = %s, care nu există" % (k, v))
    for rol, (cuv, um, dim) in ROL.items():
        if rol in r: continue
        C = [n for n, sh, _, ln, u in L if all(c in ln.lower() for c in cuv) and not any(x in (ln + n).lower() for x in ("error", "uncert", "quality", "covariance", "kernel", "prior", "first guess")) and u in um and (dim is None or len(sh) == dim)]
        if len(C) == 1: r[rol] = C[0]
        else: neclar[rol] = C
    lip = {k: neclar[k] for k in OBLIGATORII if k in neclar}
    if lip: raise Neclar("roluri fără o singură potrivire, se cere harta confirmată pe specificație: %s" % lip)
    return r, neclar


def camp(f, n, sel=None):
    """valorile fizice: umplerea și ce iese din valid_range devin NaN (pe valorile împachetate), apoi scala; temperatura rămâne în K, presiunea în hPa, umezeala în kg/kg"""
    o = f[n]; v = o[()] if sel is None else o[sel]; a = o.attrs; g = lambda k: None if a.get(k) is None else np.ravel(a[k]); rau = np.zeros(v.shape, bool)
    for k in ("_FillValue", "missing_value"):
        if g(k) is not None: rau |= v == g(k)[0]
    if g("valid_range") is not None: rau |= (v < g("valid_range")[0]) | (v > g("valid_range")[1])
    x = v.astype(np.float64); x[rau] = np.nan; x = x * (1. if g("scale_factor") is None else float(g("scale_factor")[0])) + (0. if g("add_offset") is None else float(g("add_offset")[0])); u = text(a, "units"); return x / 100 if u == "Pa" else x / 1000 if u in ("g/kg", "g kg-1") else x


def citeste(b, harta=None, raza=RAZA):
    """numai câmpurile de vedere de la cel mult `raza` km de Galați → {rol: vector sau (niveluri, n)}, cu numărul celor valide; incertitudinile și steagurile se adaugă când se știe numele lor"""
    import h5py
    with h5py.File(io.BytesIO(b) if isinstance(b, bytes) else b, "r") as f:
        r, neclar = descopera(f, harta); la, lo = camp(f, r["lat"]), camp(f, r["lon"]); d = np.hypot((la - GAL[0]) * 110.57, (lo - GAL[1]) * 111.32 * np.cos(np.radians(la))); m = np.isfinite(d) & (d <= raza)
        if not m.any(): return {"n": 0, "harta": r, "neclare": neclar}
        i, j = np.where(m); q = np.s_[i.min():i.max() + 1, j.min():j.max() + 1]; w = m[q]; O = {"n": int(m.sum()), "harta": r, "neclare": neclar, "lat": la[q][w], "lon": lo[q][w]}
        for k in ("T", "q"):
            sh = f[r[k]].shape; niv = [x for x in range(3) if tuple(np.delete(sh, x)) == la.shape]
            if len(niv) != 1: raise Neclar("%s: axa nivelurilor nu se poate recunoaște, forma %s față de %s" % (k, sh, la.shape))
            s = [slice(None)] * 3; rest = [x for x in range(3) if x != niv[0]]; s[rest[0]], s[rest[1]] = q; O[k] = np.moveaxis(camp(f, r[k], tuple(s)), niv[0], 0)[:, w].astype(np.float32)
        P = camp(f, r["p"]); O["p"] = P.astype(np.float32) if P.ndim == 1 else None
        if P.ndim == 1 and len(P) != O["T"].shape[0]: raise Neclar("presiunea are %d niveluri, temperatura %d" % (len(P), O["T"].shape[0]))
        for k in ("mucape", "mlcape", "cin"):
            if k in r: O[k] = camp(f, r[k], q)[w].astype(np.float32)
        O["valide"] = {k: int(np.isfinite(O[k]).all(0).sum() if O[k].ndim == 2 else np.isfinite(O[k]).sum()) for k in ("T", "q", "mucape", "mlcape", "cin") if k in O}; return O


def este_irs(titlu, rezumat=""):
    """(este IRS de pe MTG-S, este de nivel 2). Titlul hotărăște; HIRS și IASI nu sunt IRS"""
    import re; x = titlu + " " + rezumat[:600]; irs = bool(re.search(r"\bIRS\b|infra-?\s?red sounder", titlu, re.I)) and not re.search(r"\bHIRS|\bIASI", titlu) and bool(re.search(r"\bMTG|Third Generation|Meteosat|\bIRS\b", x)); return irs, irs and bool(re.search(r"level[ -]?2|state vector|\bSVP\b|profile", titlu, re.I))


def catalog():
    """a apărut IRS nivel 2? Numai citire. Lista colecțiilor dă numai codurile, deci titlul se cere pentru fiecare. Codul de ieșire: 0 = încă nu, 10 = există o colecție de nivel 2, 3 = catalogul nu s-a citit întreg, deci nu se poate spune"""
    import mtg, urllib.parse as P, urllib.request as U; from concurrent.futures import ThreadPoolExecutor as Ex; h = {"User-Agent": mtg.UA}; h.update({"Authorization": "Bearer " + mtg.token()} if mtg.versiune() == "2" else {}); ia = lambda u: json.loads(U.urlopen(U.Request(u + "?format=json", headers=h), timeout=60).read()); C = [P.unquote(x.get("href", "").split("/")[-1].split("?")[0]) for x in ia(mtg.adresa("colectii")).get("links", [])]
    def unul(c):
        for n in range(3):
            try: p = (ia(mtg.adresa("colectie", c)).get("collection") or {}).get("properties") or {}; return c, p.get("title") or "", p.get("abstract") or ""
            except Exception as e: er = repr(e)[:60]
        return c, None, er
    with Ex(6) as x: T = list(x.map(unul, C))
    rau = [c for c, t, _ in T if t is None]; gol = [c for c, t, _ in T if t == ""]; I = [(c, t) for c, t, a in T if t and este_irs(t, a)[0]]; L2 = [(c, t) for c, t, a in T if t and este_irs(t, a)[1]]; S("API", mtg.versiune(), "| colecții", len(C), "| fără titlu citit:", len(rau), "titlu gol:", len(gol), "| exemplu:", T[0][:2], "| IRS:", I, "| nivel 2:", L2 or "încă nu"); return 10 if L2 else 3 if rau or gol else 0


def latenta(col, ore=24):
    """întârzierea reală (sfârșitul observării → publicarea) și golurile, din catalog"""
    import datetime as dt, mtg; t = dt.datetime.now(mtg.UTC); A = mtg.cauta(col, t - dt.timedelta(hours=ore), t); l = sorted((x[1] - x[0]).total_seconds() / 60 for x in A); g = [(b[0] - a[0]).total_seconds() / 60 for a, b in zip(A, A[1:])]; S(col, "produse în %d h:" % ore, len(A), "| întârziere, minute: median %.1f, p95 %.1f, max %.1f | cel mai mare gol %.0f min | MB pe produs, median %.0f" % (l[len(l) // 2], l[int(.95 * (len(l) - 1))], l[-1], max(g, default=0), sorted(float(x[3] or 0) / 1024 for x in A)[len(A) // 2]) if l else "")
if __name__ == "__main__":
    if sys.argv[1] == "catalog": sys.exit(catalog())
    elif sys.argv[1] == "latenta": latenta(sys.argv[2])
    else: O = citeste(sys.argv[2], json.load(open(sys.argv[3])) if len(sys.argv) > 3 else None); S({k: v if not isinstance(v, np.ndarray) else (v.shape, float(np.nanmin(v)), float(np.nanmax(v))) for k, v in O.items()})
