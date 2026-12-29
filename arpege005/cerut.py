"""Setul cerut, scris explicit: pentru fiecare rulare, rezoluție, variabilă și termen, ce trebuie să conțină fișierul. Codurile sunt cele trimise de serviciu, citite la 29.12.2026 (rularea 52508094544)."""
import datetime as dt
import grib
SOL, SUS = "__GROUND_OR_WATER_SURFACE", "__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND"
SCURT, RAR = tuple(range(1, 19)) + (24, 36, 48), (6, 12, 18)         # ploaia: tot ce cere o emitere la +4…+6 h, plus orizontul; restul: trei termene
#        acoperirea                                 perioada înălțime (disc., cat., nr.) unitatea       statistica  minim    maxim   termene
CAMPURI = {
    "tp": ("TOTAL_PRECIPITATION" + SOL, "_PT1H", None, (0, 1, 52), "kg m-2", 1, -1e-6, 200, SCURT),
    "zapada": ("TOTAL_SNOW_PRECIPITATION" + SOL, "_PT1H", None, (0, 1, 66), "kg m-2", 1, -1e-6, 200, RAR),
    "t2m": ("TEMPERATURE" + SUS, "", 2, (0, 0, 0), "K", None, 200, 330, RAR),
    "rh2m": ("RELATIVE_HUMIDITY" + SUS, "", 2, (0, 1, 1), "%", None, 0, 110, RAR),
    "u10": ("U_COMPONENT_OF_WIND" + SUS, "", 10, (0, 2, 2), "m s-1", None, -80, 80, RAR),
    "v10": ("V_COMPONENT_OF_WIND" + SUS, "", 10, (0, 2, 3), "m s-1", None, -80, 80, RAR),
    "rafala": ("WIND_SPEED_GUST" + SUS, "", 10, (0, 2, 22), "m s-1", 2, 0, 110, RAR),
    "presiune": ("PRESSURE__MEAN_SEA_LEVEL", "", None, (0, 3, 1), "Pa", None, 85000, 110000, RAR),
    "nori": ("TOTAL_CLOUD_COVER" + SOL, "", None, (0, 6, 1), "%", None, 0, 100.5, RAR),
    "cape": ({"005": "CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY_MAX" + SOL, "01": "CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY" + SOL}, "", None, (0, 7, 6), "J kg-1", None, 0, 10000, RAR),
    "tip": ("PRECIPITATION_TYPE_60_MIN" + SOL, "", None, (0, 1, 19), "cod", 0, 0, 255, RAR)}
PAS = {"005": .05, "01": .1}
LISTA = {"005": 219, "01": 268}                      # acoperirile unei rulări complete; numele, în acoperiri.json


def cheie(n, v, h): return "%s %s +%d" % (n, v, h)


def cerute(): return [(n, v, h) for v, c in CAMPURI.items() for h in c[8] for n in ("005", "01")]


def ora(z): return dt.datetime.strptime(z, "%Y-%m-%dT%H.%M.%SZ").replace(tzinfo=dt.timezone.utc)


def cerere(n, z, v, h):
    c = CAMPURI[v]; a = c[0][n] if isinstance(c[0], dict) else c[0]
    return [("coverageid", a + "___" + z + c[1]), ("subset", "time(%s)" % (ora(z) + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")), ("subset", "lat(43,49)"), ("subset", "long(19,31)"), ("format", "application/wmo-grib")] + ([("subset", "height(%d)" % c[2])] if c[2] else [])


def valideaza(b, n, z, v, h, valori=False):
    """conținutul este exact câmpul cerut; altfel GribGresit, cu motivul. Unitatea este cea din tabelul WMO pentru codul verificat"""
    c = CAMPURI[v]; q = grib.citeste(b); p = PAS[n]; E = lambda ok, m: None if ok else (_ for _ in ()).throw(grib.GribGresit(m))
    E(q["parametru"] == c[3], "parametru %s, așteptat %s (%s)" % (q["parametru"], c[3], c[4])); E(q["rulare"] == ora(z), "altă rulare: %s" % q["rulare"])
    E(q["interval"] == ((3600 * (h - 1) if c[5] is not None else 3600 * h), 3600 * h), "interval %s s, așteptat +%d h" % (q["interval"], h)); E(q["statistica"] == c[5], "statistica %s" % q["statistica"])
    E(q["nivel"] == ((103, float(c[2])) if c[2] else (101, None) if v == "presiune" else (1, None)), "nivel %s" % (q["nivel"],))
    E((q["ni"], q["nj"], q["scan"]) == (round(12 / p) + 1, round(6 / p) + 1, 0), "grila %d x %d, scan %d" % (q["ni"], q["nj"], q["scan"]))
    E(all(abs(q[k] - x) < 1e-6 for k, x in (("la1", 49), ("lo1", 19), ("la2", 43), ("lo2", 31), ("di", p), ("dj", p))), "colțuri sau pas")
    E(q["lipsa"] == 0, "%d valori lipsă" % q["lipsa"]); E(c[6] <= q["min"] and q["max"] <= c[7], "valori %.4g … %.4g în afara limitelor" % (q["min"], q["max"]))
    E(v != "tip" or all(abs(x - round(x)) < 1e-6 for x in q["valori"]), "tipul precipitațiilor nu este întreg")
    if not valori: del q["valori"]
    return q
