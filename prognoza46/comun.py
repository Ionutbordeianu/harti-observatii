"""Funcții comune: descărcare cu reîncercare, fereastra OPERA, calendarul experimentului. Fără scriere în producție."""
import datetime as dt, os, time, urllib.request, urllib.error
import numpy as np
UTC = dt.timezone.utc
ZI0, ZI1 = (dt.date.fromisoformat(os.environ.get(k, z)) for k, z in (("P46_ZI0", "2026-09-26"), ("P46_ZI1", "2026-11-11")))      # prima / ultima zi de emitere (arhiva OPERA se oprește pe 11.11)
PAS_EMITERE = 3                                             # ore între emiteri: 00, 03, … 21 UTC
OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"
PROJ = "+proj=laea +lat_0=55.0 +lon_0=10.0 +x_0=1950000.0 +y_0=-2100000.0 +units=m +ellps=WGS84"
CUT = (1230, 1770, 1230, 1860)                              # rânduri, coloane pe grila OPERA de 2 km (2200 × 1900): 43–49° N, 17,5–31,5° E; verificat în teste


def ia(u, t=90, n=4):
    """(cod, conținut); 404 se întoarce imediat, restul se reîncearcă"""
    er = None
    for k in range(n):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii prognoza46 (experiment)"}), timeout=t) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            er = (e.code, e.read()[:300])
            if e.code in (400, 404):
                return er
        except Exception as e:
            er = (0, repr(e).encode()[:300])
        time.sleep(3 * (k + 1))
    return er


def zile(a, b):
    while a <= b:
        yield a
        a += dt.timedelta(days=1)


def opera_ij(lat, lon):
    """rândul și coloana (fracționare) pe grila OPERA de 2 km; centrul pixelului (0,0) la jumătate de pas de colțul NV"""
    import pyproj
    x, y = pyproj.Transformer.from_crs("EPSG:4326", PROJ, always_xy=True).transform(np.asarray(lon, float), np.asarray(lat, float))
    return -np.asarray(y) / 2000.0 - 0.5, np.asarray(x) / 2000.0 - 0.5


def opera_citeste(b):
    """câmpul decupat (NaN = fără date, 0 = radarul vede și nu detectează) și calitatea; lipsa nu devine niciodată 0"""
    import h5py, io
    with h5py.File(io.BytesIO(b), "r") as f:
        g = f["dataset1/data1"]; w = g["what"].attrs; r0, r1, c0, c1 = CUT
        a = g["data"][r0:r1, c0:c1].astype(np.float64); q = g["quality1/data"][r0:r1, c0:c1].astype(np.float32)
        nd, un = float(np.asarray(w["nodata"]).ravel()[0]), float(np.asarray(w["undetect"]).ravel()[0])
        o = np.where(a == nd, np.nan, np.where(a == un, 0.0, a * float(np.asarray(w["gain"]).ravel()[0]) + float(np.asarray(w["offset"]).ravel()[0])))
        o[~np.isfinite(a) | (o < 0)] = np.nan
        return o.astype(np.float32), q
