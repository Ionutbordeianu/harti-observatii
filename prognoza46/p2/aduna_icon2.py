"""ICON-EU, arhiva GRIB publică: 00, 06, 12, 18 UTC, +0…+42 h; ploaia la fiecare oră, mărimile de stare la 3 ore. Fiecare câmp se validează (rulare, parametru, unitate, statistică, interval,
   geometrie, goluri, limite) și se trece în manifest; ce nu trece este lipsă. aduna_icon2.py PRIMA_ZI ZILE K N DIR"""
import bz2, concurrent.futures as cf, datetime as dt, hashlib, json, os, sys, time
import numpy as np, eccodes as ec
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(A)]
import reguli as p; from comun import ia
B = "https://data.source.coop/dynamical/dwd-icon-grib/icon-eu/regular-lat-lon/"; LA, LO = (43.0, 49.0), (19.5, 30.5)
# (disciplină, categorie, număr), unitate, statistică, minim, maxim, marcajul „nedefinit” al modelului (nu este o valoare)
V = {"tot_prec": ((0, 1, 52), "kg m**-2", "accum", 0, 900, None), "rain_con": ((0, 1, 76), None, "accum", 0, 900, None), "cape_ml": ((0, 7, 6), "J kg-1", "instant", 0, 12000, None), "cin_ml": ((0, 7, 7), "J kg-1", "instant", -.1, 5000, -999.9), "htop_con": ((0, 6, 27), "m", "instant", 0, 25000, -500.0),
     "tqv": ((0, 1, 64), "kg m-2", "instant", 0, 100, None), "clcl": ((0, 6, 22), "%", "instant", 0, 100.01, None), "clcm": ((0, 6, 22), "%", "instant", 0, 100.01, None), "relhum_2m": ((0, 1, 1), "%", "instant", 0, 110, None), "u_10m": ((0, 2, 2), "m s**-1", "instant", -70, 70, None), "v_10m": ((0, 2, 3), "m s**-1", "instant", -70, 70, None)}
# CIN: împachetarea pe 16 biți a intervalului −999,9 … 1 300 are pasul 0,035, deci 0 se decodează uneori −0,03; se păstrează cum este
# unitatea lui rain_con în ecCodes este „kg m-2 s-1”, deși statistica este acumulare de la 0: valoarea este cumul (mm), verificat prin rain_con ≤ tot_prec mai jos
V = {v: x for v, x in V.items() if v in os.environ.get('P46_VAR', ' '.join(V)).split()}
PASI = {v: list(range(43)) if v == "tot_prec" else list(range(0, 43, 3)) for v in V}


def capete(x):
    """„0-7” → (0, 7); „7” → (7, 7); „0m” → (0, 0)"""
    f = lambda s: int(s[:-1]) / 60 if s.endswith("m") else int(s.rstrip("h")); y = [f(s) for s in str(x).split("-")]; return y[0], y[-1]


def valideaza(b, r, v, h):
    if b[:4] != b"GRIB" or b[-4:] != b"7777" or int.from_bytes(b[8:16], "big") != len(b): raise ValueError("mesaj incomplet")
    i = ec.codes_new_from_message(b); q = lambda k: ec.codes_get(i, k)
    try:
        par, un, st, mi, ma, nedef = V[v]
        if "%d%02d%02d" % (q("dataDate"), q("dataTime") // 100, q("dataTime") % 100) != r.strftime("%Y%m%d%H%M"): raise ValueError("altă rulare")
        if (q("discipline"), q("parameterCategory"), q("parameterNumber")) != par: raise ValueError("alt parametru")
        if un and q("units") != un: raise ValueError("altă unitate: " + q("units"))
        if q("stepType") != st or capete(q("stepRange")) != ((0, h) if st == "accum" else (h, h)): raise ValueError("alt interval: %s %s" % (q("stepType"), q("stepRange")))
        if (q("Ni"), q("Nj"), q("jScansPositively"), round(q("latitudeOfFirstGridPointInDegrees"), 4), round((q("longitudeOfFirstGridPointInDegrees") + 180) % 360 - 180, 4), round(q("iDirectionIncrementInDegrees"), 5)) != (1377, 657, 1, 29.5, -23.5, .0625): raise ValueError("altă geometrie")
        if q("numberOfMissing"): raise ValueError("%d valori lipsă" % q("numberOfMissing"))
        x = ec.codes_get_values(i).reshape(657, 1377)
    finally: ec.codes_release(i)
    j0, i0 = round((LA[0] - 29.5) / .0625), round((LO[0] + 23.5) / .0625); x = x[j0:j0 + 97, i0:i0 + 177]; nd = np.zeros(x.shape, bool) if nedef is None else np.abs(x - nedef) < .2; y = np.where(nd, np.nan, x)
    if np.isfinite(y).any() and (np.nanmin(y) < mi - .01 or np.nanmax(y) > ma): raise ValueError("în afara limitelor: %.2f … %.2f" % (np.nanmin(y), np.nanmax(y)))
    return y.astype(np.float32), int(nd.sum())


def main():
    Z0, N, K, M, D = dt.date.fromisoformat(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; os.makedirs(D, exist_ok=True); oct_ = 0; ok = 0
    R = [dt.datetime(Z0.year, Z0.month, Z0.day, tzinfo=p.UTC) + 6 * k * p.H for k in range(4 * N)][K::M]
    for r in R:
        t0 = time.time(); O = {v: np.full((len(PASI[v]), 97, 177), np.nan, np.float32) for v in V}; man = []

        def unul(a):
            v, h = a; s, z = ia("%s%s/%s/icon-eu_europe_regular-lat-lon_single-level_%s_%03d_%s.grib2.bz2" % (B, r.strftime("%Y-%m-%dT%H"), v, r.strftime("%Y%m%d%H"), h, v.upper()), 60); m = {"var": v, "pas": h, "run_time": r.isoformat(), "valid_start": (r + (0 if V[v][2] == "accum" else h) * p.H).isoformat(), "valid_end": (r + h * p.H).isoformat(), "first_available_at": p.disponibila_de("icon_eu", r).isoformat()}
            if s != 200: return {**m, "stare": "lipsă", "motiv": "cod %s" % s}, None
            try: x, nd = valideaza(bz2.decompress(z), r, v, h)
            except Exception as e: return {**m, "stare": "nevalid", "motiv": "%s: %s" % (type(e).__name__, str(e)[:80])}, None
            return {**m, "stare": "valid", "sha256": hashlib.sha256(z).hexdigest(), "octeti": len(z), "nedefinite": nd}, x
        with cf.ThreadPoolExecutor(10) as ex:
            for m, x in ex.map(unul, [(v, h) for v in V for h in PASI[v]]):
                man.append(m); oct_ += m.get("octeti", 0)
                if x is not None: O[m["var"]][PASI[m["var"]].index(m["pas"])] = x
        if "tot_prec" not in V or "rain_con" not in V:       # completarea unei singure mărimi
            rele = [(m["var"], m["pas"], m["motiv"]) for m in man if m["stare"] != "valid"]; ok += not rele; np.savez_compressed("%s/icon2_%s_%s.npz" % (D, "_".join(V), r.strftime("%Y%m%d%H")), manifest=json.dumps(man), **{"st_" + v: O[v].astype(np.float16) for v in V})
            if rele: print("I2|", r.strftime("%Y%m%d%H"), "valide", len(man) - len(rele), "din", len(man), rele[:3], flush=True)
            continue
        P_, c = p.orar(O["tot_prec"], PASI["tot_prec"]); kc = [PASI["tot_prec"].index(h) for h in PASI["rain_con"]]; dep = O["rain_con"] - O["tot_prec"][kc]; rele = [(m["var"], m["pas"], m["motiv"]) for m in man if m["stare"] != "valid"]; complet = not rele and c["reluare"] == 0; ok += complet
        np.savez_compressed("%s/icon2_%s.npz" % (D, r.strftime("%Y%m%d%H")), lat=LA[0] + .0625 * np.arange(97), lon=LO[0] + .0625 * np.arange(177), ploaie_ora=P_, manifest=json.dumps(man), numarat=json.dumps(c), **{"st_" + v: O[v].astype(np.float16 if v not in ("tot_prec", "rain_con") else np.float32) for v in V})
        print("I2|", r.strftime("%Y%m%d%H"), "valide", len(man) - len(rele), "din", len(man), rele[:3], "| ora:", c, "| convectivă peste total, maxim %.3f mm" % float(np.nanmax(dep)), "| max pe oră %.1f" % float(np.nanmax(P_)), "%.0f s" % (time.time() - t0), flush=True)
    print("I2T| rulări complete", ok, "din", len(R), "| transfer GB %.2f" % (oct_ / 1e9), "| păstrat MB %.0f" % (sum(os.path.getsize(D + "/" + f) for f in os.listdir(D)) / 1e6))


if __name__ == "__main__": main()
