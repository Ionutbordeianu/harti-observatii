"""ECMWF 0,25° (date deschise, exclusiv cercetare; NU este IFS 9 km al portalului) pentru CI-Guard, versiunea 2, după B47-12. python ci_ecmwf.py ZIUA IESIRE
   Un fișier (rulare, termen) se ia ÎNTREG de la o singură oglindă: indexul și toate bucățile. Bucățile trebuie să aibă exact Content-Range-ul cerut, aceeași mărime totală și același ETag; altfel fișierul se reia de la capăt, la oglinda următoare. Nimic nu se combină între oglinzi.
   Fiecare mesaj GRIB se verifică înainte de a fi scris: parametru, nivel, rulare, termen, interval de cumul, grilă, unități. Ce nu se potrivește se respinge, nu se redenumește.
   Ora: maximul Last-Modified al indexului și al tuturor bucăților. Este un PROXY retrospectiv, nu un jurnal de recepție. Antet absent sau nevalid: ora este „nedovedită”, iar rularea se poate folosi numai ca diagnostic.
   Manifestul fiecărei rulări: oglinda, ETag, orele, câmpurile lipsă, „complet” (toate câmpurile, la toate termenele)."""
import collections, datetime as dt, email.utils, json, os, sys, time, urllib.request as U
import numpy as np
UTC = dt.timezone.utc; S = lambda *a: print("EC|", *a, flush=True); K = lambda t: t.strftime("%Y%m%d%H%M"); TERMENE = (6, 9, 12, 15, 18); NIV = (1000, 925, 850, 700, 600, 500, 400, 300)
OGLINZI = ("https://storage.googleapis.com/ecmwf-open-data/", "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com/")
SFC = {"mucape": "J kg**-1", "tcwv": "kg m**-2", "tp": "m", "2t": "K", "2d": "K", "10u": "m s**-1", "10v": "m s**-1", "msl": "Pa", "sp": "Pa", "tcc": "(0 - 1)"}
PL = {"t": ("K", NIV), "q": ("kg kg**-1", NIV), "u": ("m s**-1", NIV), "v": ("m s**-1", NIV), "r": ("%", (850, 700, 500)), "w": ("Pa s**-1", (925, 850, 700, 500)), "d": ("s**-1", (1000, 925, 850)), "gh": ("gpm", (1000, 850, 500))}
CERUTE = {"%s_sfc" % p for p in SFC} | {"%s_%d" % (p, n) for p, (_, N) in PL.items() for n in N}
class Nepotrivit(Exception): pass


def ora(h):
    """Last-Modified → momentul UTC sau None (absent, nevalid)"""
    try: t = email.utils.parsedate_to_datetime(h.get("Last-Modified")); return t.astimezone(UTC) if t.tzinfo else None
    except Exception: return None


def bucata(deschide, u, a, b, stiut):
    """octeții [a, b) ai obiectului; stiut = {"etag", "total"}, completat la prima bucată și cerut identic la următoarele"""
    with deschide(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)", "Range": "bytes=%d-%d" % (a, b - 1)}), timeout=60) as r: d = r.read(); h = r.headers; st = r.status
    if st != 206: raise Nepotrivit("răspuns %s în loc de 206" % st)
    cr = (h.get("Content-Range") or "").replace("bytes ", ""); iv, _, tot = cr.partition("/")
    if iv != "%d-%d" % (a, b - 1): raise Nepotrivit("Content-Range %r, cerut %d-%d" % (cr, a, b - 1))
    if len(d) != b - a: raise Nepotrivit("%d octeți în loc de %d" % (len(d), b - a))
    v = {"etag": h.get("ETag"), "total": tot}
    if not v["etag"] or not tot.isdigit(): raise Nepotrivit("obiect fără ETag sau fără mărime totală")
    if stiut and stiut != v: raise Nepotrivit("alt obiect între bucăți: %s → %s" % (stiut, v))
    stiut.update(v); return d, ora(h)


def verifica(g, ec, par, niv, R, s):
    """mesajul GRIB este chiar cel cerut; → valorile. Precipitația: cumul de la 0 la s, în metri → mm"""
    c = lambda k: ec.codes_get(g, k); um = SFC[par] if niv == "sfc" else PL[par][0]; er = []
    if c("shortName") != par: er.append("parametrul %s, nu %s" % (c("shortName"), par))
    if niv != "sfc" and (c("typeOfLevel") != "isobaricInhPa" or c("level") != int(niv)): er.append("nivelul %s %s, nu %s hPa" % (c("typeOfLevel"), c("level"), niv))
    if niv == "sfc" and c("typeOfLevel") == "isobaricInhPa": er.append("nivel izobaric la un câmp de suprafață")
    if "%08d%04d" % (c("dataDate"), c("dataTime")) != K(R): er.append("rularea %08d%04d" % (c("dataDate"), c("dataTime")))
    if c("endStep") != s: er.append("termenul %s, nu %s" % (c("endStep"), s))
    if par == "tp" and c("startStep") != 0: er.append("cumulul începe la %s" % c("startStep"))
    if c("units") != um: er.append("unitatea %s, nu %s" % (c("units"), um))
    G = [c(k) for k in ("gridType", "Ni", "Nj", "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees", "latitudeOfFirstGridPointInDegrees", "iScansNegatively", "jScansPositively")]
    if G != ["regular_ll", 1440, 721, .25, .25, 90., 0, 0]: er.append("grila %s" % G)
    if er: raise Nepotrivit("; ".join(er))
    v = ec.codes_get_values(g).reshape(721, 1440)
    if c("bitmapPresent"): v = np.where(v == c("missingValue"), np.nan, v)
    return v * (1000 if par == "tp" else 1), c("longitudeOfFirstGridPointInDegrees")


def fisier(R, s, deschide=U.urlopen, somn=time.sleep, ec=None):
    """un (rulare, termen), de la o singură oglindă → ({câmp: valori decupate}, manifestul)"""
    if ec is None: import eccodes as ec
    cale = "%s/%02dz/ifs/0p25/oper/%s0000-%dh-oper-fc." % (R.strftime("%Y%m%d"), R.hour, R.strftime("%Y%m%d%H"), s); jur = []
    for n in range(8):
        B = OGLINZI[n % len(OGLINZI)]
        try:
            with deschide(U.Request(B + cale + "index", headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=60) as r: ix = r.read().decode(); T = [ora(r.headers)]
            M = [json.loads(x) for x in ix.splitlines()]; C = sorted((m["_offset"], m["_length"], m["param"], str(m.get("levelist", "sfc"))) for m in M if m["levtype"] in ("sfc", "pl") and "%s_%s" % (m["param"], m.get("levelist", "sfc")) in CERUTE); G = []
            if any(m["date"] != R.strftime("%Y%m%d") or int(m["time"]) != R.hour * 100 or str(m["step"]) != str(s) for m in M): raise Nepotrivit("indexul este al altei rulări sau al altui termen")
            for o, l, p, q in C:
                if G and o - G[-1][1] < 1_500_000: G[-1][1] = max(G[-1][1], o + l); G[-1][2].append((o, l, p, q))
                else: G.append([o, o + l, [(o, l, p, q)]])
            O, resp, ob = {}, [], {}
            for a, b, X in G:
                d, t = bucata(deschide, B + cale + "grib2", a, b, ob); T.append(t)
                for o, l, p, q in X:
                    x = d[o - a:o - a + l]
                    if x[:4] != b"GRIB" or x[-4:] != b"7777": raise Nepotrivit("indexul nu se potrivește cu fișierul GRIB, la %s %s" % (p, q))
                    g = ec.codes_new_from_message(x)
                    try: v, lo0 = verifica(g, ec, p, q, R, s)
                    except Nepotrivit as e: resp.append("%s_%s: %s" % (p, q, e)); continue
                    finally: ec.codes_release(g)
                    la, lo = 90 - .25 * np.arange(721), (lo0 + .25 * np.arange(1440) + 180) % 360 - 180; i, j = np.where((la >= 41.75) & (la <= 50.25))[0], np.where((lo >= 18.25) & (lo <= 33.75))[0]; j = j[np.argsort(lo[j])]; O["%s_%s" % (p, q)] = v[np.ix_(i, j)].astype(np.float32); LL = la[i], lo[j]
            if not O: raise Nepotrivit("niciun câmp acceptat")
            return O, LL, {"oglinda": B[8:40], "etag": ob.get("etag"), "octeti": ob.get("total"), "publicat": None if None in T else max(T).isoformat(), "bucati": len(G), "lipsa": sorted(CERUTE - set(O)), "respinse": resp, "incercari": jur}
        except Exception as e: jur.append("%s %s" % (B[8:30], repr(e)[:110])); somn(1 + 3 * (n // 2))
    return {}, None, {"oglinda": None, "publicat": None, "lipsa": sorted(CERUTE), "respinse": [], "incercari": jur}


def main(zi, ies):
    os.makedirs(ies, exist_ok=True); z = dt.datetime.fromisoformat(zi).replace(tzinfo=UTC); O, MF = {}, {}; t0 = time.time()
    for R in (z - dt.timedelta(hours=6), *(z + dt.timedelta(hours=h) for h in (0, 6, 12, 18))):
        X = {}
        for s in TERMENE:
            c, LL, m = fisier(R, s); X[s] = m; O.update({"%s_%d_%s" % (K(R), s, k): v for k, v in c.items()})
            if LL: O["la"], O["lo"] = LL
        P = [m["publicat"] for m in X.values()]; MF[K(R)] = {"termene": X, "complet": all(not m["lipsa"] for m in X.values()), "publicat": None if None in P else max(P)}; S(zi, K(R), "complet" if MF[K(R)]["complet"] else "INCOMPLET", "| publicat (proxy):", MF[K(R)]["publicat"], "| oglinzi:", dict(collections.Counter(m["oglinda"] for m in X.values())), "| respinse:", sum((m["respinse"] for m in X.values()), [])[:4], "| lipsă:", {s: m["lipsa"][:4] for s, m in X.items() if m["lipsa"]}, "| reluări:", sum(len(m["incercari"]) for m in X.values()))
    np.savez_compressed("%s/nwp_%s.npz" % (ies, zi), manifest=np.array(json.dumps(MF)), **O); S(zi, "GATA %.0f s" % (time.time() - t0), "câmpuri", len(O) - 2, "din", len(CERUTE) * 25, "| rulări complete și datate:", sum(m["complet"] and bool(m["publicat"]) for m in MF.values()), "din 5")
if __name__ == "__main__": main(*sys.argv[1:])
