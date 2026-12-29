"""Pasul cu cheia, o singură dată: codurile GRIB2 reale ale câmpurilor cerute, la ambele rezoluții și la termene diferite, pentru tabelul din cerut.py."""
import datetime as dt, re
from client import Client, S005, S01
import grib
C = Client(); P = lambda *a: print("AK|", *[C.curat(x) for x in a], flush=True); SOL, SUS = "__GROUND_OR_WATER_SURFACE", "__SPECIFIC_HEIGHT_LEVEL_ABOVE_GROUND"; ID = {}
for s, n in ((S005, "005"), (S01, "01")): ID[n] = set(re.findall(r"<(?:\w+:)?CoverageId>([^<]+)<", C.cere(s, "GetCapabilities", [("language", "eng")])[1].decode()))
R = sorted({m[1] for i in ID["005"] if (m := re.search(r"___(\d{4}-[^_]+Z)", i))}); z = R[-3]; t0 = dt.datetime.strptime(z, "%Y-%m-%dT%H.%M.%SZ"); P("rularea", z, "| acoperiri pe rulare:", {n: {r[8:13]: sum(r in i for i in ID[n]) for r in R[-6:]} for n in ID})
for n, s in (("005", S005), ("01", S01)):
    for v, per, nv in (("TOTAL_PRECIPITATION" + SOL, "_PT1H", 0), ("TOTAL_SNOW_PRECIPITATION" + SOL, "_PT1H", 0), ("TEMPERATURE" + SUS, "", 2), ("RELATIVE_HUMIDITY" + SUS, "", 2), ("U_COMPONENT_OF_WIND" + SUS, "", 10), ("V_COMPONENT_OF_WIND" + SUS, "", 10), ("WIND_SPEED_GUST" + SUS, "", 10), ("PRESSURE__MEAN_SEA_LEVEL", "", 0), ("TOTAL_CLOUD_COVER" + SOL, "", 0), ("CONVECTIVE_AVAILABLE_POTENTIAL_ENERGY" + ("_MAX" if n == "005" else "") + SOL, "", 0), ("CONVECTIVE_INHIBITION" + SOL, "", 0), ("PRECIPITATION_TYPE_60_MIN" + SOL, "", 0)):
        for h in (6, 18) + ((48,) if v.startswith("TOTAL_PREC") else ()):
            q = [("coverageid", v + "___" + z + per), ("subset", "time(%s)" % (t0 + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")), ("subset", "lat(43,49)"), ("subset", "long(19,31)"), ("format", "application/wmo-grib")] + ([("subset", "height(%d)" % nv)] if nv else []); c, b, t = C.cere(s, "GetCoverage", q, termen=25)
            try: g = grib.citeste(b); w = [x for x in g.pop("valori") if x is not None]; P(n, v.split("__")[0], "+%d" % h, "cod", c, {k: str(g[k]) for k in ("parametru", "sablon", "nivel", "interval", "statistica", "ni", "nj", "scan", "lipsa")}, "min %.4g max %.4g" % (g["min"], g["max"]), "colț", g["la1"], g["lo1"], g["la2"], g["lo2"], g["di"], "valori distincte", len(set(w)) if len(set(w)) < 15 else ">15")
            except Exception as e: P(n, v.split("__")[0], "+%d" % h, "cod", c, type(e).__name__, e, C.curat(b[:160]) if c != 200 else "")
P("în afara orizontului:", [(h, C.cere(S005, "GetCoverage", [("coverageid", "TOTAL_PRECIPITATION" + SOL + "___" + z + "_PT1H"), ("subset", "time(%s)" % (t0 + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")), ("subset", "lat(43,49)"), ("subset", "long(19,31)"), ("format", "application/wmo-grib")])[0::2][:1]) for h in (49, 51)]); P("consum", C.cereri, dict(C.coduri))
