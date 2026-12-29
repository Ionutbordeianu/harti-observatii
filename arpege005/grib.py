"""Cititor GRIB2 strict, numai cu biblioteca standard: secțiuni, unitatea dată de tabelul WMO (disciplină, categorie, număr), rulare, termen, interval, nivel, geometrie, bitmap și valori.
   Acceptă numai ce trimite serviciul Météo-France: un mesaj, grilă regulată (3.0), împachetare simplă (5.0). Orice altceva ridică GribGresit; nimic nu se corectează."""
import datetime as dt, struct


class GribGresit(ValueError):
    pass


def _s(b, i, n):                                     # întreg cu semn GRIB: bitul 1 este semnul
    x = int.from_bytes(b[i:i + n], "big"); m = 1 << (8 * n - 1); return -(x & (m - 1)) if x & m else x


def _u(b, i, n):
    return int.from_bytes(b[i:i + n], "big")


def citeste(b, valori=True):
    if len(b) < 20 or b[:4] != b"GRIB" or b[7] != 2: raise GribGresit("nu este GRIB2")
    if _u(b, 8, 8) != len(b): raise GribGresit("lungime %d, anunțată %d" % (len(b), _u(b, 8, 8)))
    if b[-4:] != b"7777": raise GribGresit("fără sfârșit 7777")
    S, o = {}, 16
    while o < len(b) - 4:
        L, n = _u(b, o, 4), b[o + 4]
        if L < 5 or o + L > len(b) - 4 or n in S: raise GribGresit("secțiune greșită la octetul %d" % o)
        S[n] = b[o:o + L]; o += L
    if o != len(b) - 4 or not {1, 3, 4, 5, 6, 7} <= set(S): raise GribGresit("lipsesc secțiuni")
    a, g, p, r, m, d = (S[k] for k in (1, 3, 4, 5, 6, 7))
    try: rulare = dt.datetime(_u(a, 12, 2), *a[14:19], tzinfo=dt.timezone.utc)
    except ValueError: raise GribGresit("data rulării")
    if _u(g, 12, 2) != 0: raise GribGresit("grila nu este regulată")
    if g[38 + 0] and _u(g, 38, 4) not in (0, 0xffffffff): raise GribGresit("unitate de unghi neobișnuită")
    q = {"rulare": rulare, "parametru": (b[6], p[9], p[10]), "sablon": _u(p, 7, 2), "ni": _u(g, 30, 4), "nj": _u(g, 34, 4), "la1": _s(g, 46, 4) / 1e6, "lo1": _s(g, 50, 4) / 1e6, "la2": _s(g, 55, 4) / 1e6, "lo2": _s(g, 59, 4) / 1e6, "di": _u(g, 63, 4) / 1e6, "dj": _u(g, 67, 4) / 1e6, "scan": g[71]}
    f = {0: 60, 1: 3600, 13: 1}.get(p[17])
    if f is None or q["sablon"] not in (0, 8): raise GribGresit("șablon de produs %d sau unitate de timp %d" % (q["sablon"], p[17]))
    t = _s(p, 18, 4) * f; q["nivel"] = (p[22], _s(p, 24, 4) / 10 ** _s(p, 23, 1) if p[22] not in (1, 101) else None)
    if q["sablon"] == 8:
        try: sf = dt.datetime(_u(p, 34, 2), *p[36:41], tzinfo=dt.timezone.utc)
        except ValueError: raise GribGresit("sfârșitul intervalului")
        q["interval"] = (t, int((sf - rulare).total_seconds())); q["statistica"] = p[46]
    else: q["interval"] = (t, t); q["statistica"] = None
    n = q["ni"] * q["nj"]
    if _u(g, 6, 4) != n: raise GribGresit("numărul de puncte")
    if _u(r, 9, 2) != 0: raise GribGresit("împachetare neprevăzută: 5.%d" % _u(r, 9, 2))
    nv, R, E, D, nb = _u(r, 5, 4), struct.unpack(">f", r[11:15])[0], _s(r, 15, 2), _s(r, 17, 2), r[19]
    if m[5] == 255: prez = None
    elif m[5] == 0:
        bit = m[6:]
        if len(bit) * 8 < n: raise GribGresit("bitmap scurt")
        x = int.from_bytes(bit, "big"); T = len(bit) * 8; prez = [x >> (T - 1 - k) & 1 for k in range(n)]
    else: raise GribGresit("bitmap neprevăzut")
    q["lipsa"] = 0 if prez is None else n - sum(prez)
    if nv != n - q["lipsa"]: raise GribGresit("valori %d, așteptate %d" % (nv, n - q["lipsa"]))
    if nb and len(d) - 5 < (nv * nb + 7) // 8: raise GribGresit("date trunchiate")
    if valori:
        s = 10.0 ** -D; k2 = 2.0 ** E
        if nb == 0: v = [R * s] * nv
        else:
            w = d[5:]; v = []; M = (1 << nb) - 1
            for i in range(0, nv, 1024):                         # pe bucăți: întregii foarte lungi sunt lenți
                c = min(1024, nv - i); b0, b1 = i * nb // 8, ((i + c) * nb + 7) // 8; y = int.from_bytes(w[b0:b1], "big"); T = (b1 - b0) * 8 - (i * nb - b0 * 8); v += [(R + (y >> (T - (j + 1) * nb) & M) * k2) * s for j in range(c)]
        if prez is not None: it = iter(v); v = [next(it) if z else None for z in prez]
        q["valori"] = v; z = [x for x in v if x is not None]; q["min"], q["max"] = (min(z), max(z)) if z else (None, None)
    return q
