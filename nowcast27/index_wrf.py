"""WRF ANM: variabile, domeniu, timp; colțurile reale COSMO; acoperirea discurilor de 100 și 400 km din jurul Galațiului. Numai citire."""
import io, urllib.request as U
import h5py, numpy as np, eccodes as ec
S = lambda *a: print("IW|", *a, flush=True); B = "https://opendata.geo.meteoromania.ro/nwp/"; ia = lambda u: U.urlopen(U.Request(B + u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120).read()
az = np.radians(np.arange(0, 360, 5)); disc = {r: (45.43 + r / 111.2 * np.cos(az), 28.05 + r / (111.2 * np.cos(np.radians(45.43))) * np.sin(az)) for r in (100, 400)}
def acop(la, lo):
    """partea din cercul de rază r care are un punct de grilă la mai puțin de 1,5 pași"""
    pas = np.median(np.hypot(np.diff(la, axis=1) * 111.2, np.diff(lo, axis=1) * 111.2 * np.cos(np.radians(la[:, 1:])))); S("   lat %.2f…%.2f lon %.2f…%.2f, pas median %.2f km" % (la.min(), la.max(), lo.min(), lo.max(), pas))
    for r, (a, o) in disc.items(): d = [np.hypot((la - x) * 111.2, (lo - y) * 111.2 * np.cos(np.radians(x))).min() for x, y in zip(a, o)]; S("   cercul de %d km: %.0f %% acoperit" % (r, 100 * np.mean(np.array(d) < 1.5 * pas)))
at = lambda v: v.decode("utf8", "replace") if isinstance(v, bytes) else v.tolist() if hasattr(v, "tolist") else v
for f in ("wrf1km/wrf_1km_00_00.nc", "wrf1km/wrf_1km_01_00.nc", "wrf3km/wrf_3km_01_15.nc", "wrf7km/wrf_7km_01_15.nc"):
    b = ia(f); S("=====", f, len(b))
    with h5py.File(io.BytesIO(b), "r") as h:
        S("  atribute", {k: str(at(v))[:90] for k, v in h.attrs.items() if k not in ("_NCProperties",)} if len(h.attrs) < 40 else {k: str(at(v))[:60] for k, v in h.attrs.items() if k in ("TITLE", "START_DATE", "SIMULATION_START_DATE", "DX", "DY", "MAP_PROJ", "CU_PHYSICS", "MP_PHYSICS")}); la = lo = None
        for n, v in h.items():
            if not isinstance(v, h5py.Dataset): continue
            u = at(v.attrs.get("units", "")); d = at(v.attrs.get("description", v.attrs.get("long_name", ""))); x = v[()] if v.size < 5e7 else None; r = ("%.4g…%.4g" % (np.nanmin(x), np.nanmax(x)) if x is not None and x.dtype.kind in "fiu" and x.size else str(x)[:60]); S("   ", n, v.shape, u, d, r)
            if n.lower() in ("xlat", "lat", "latitude"): la = np.squeeze(x)
            if n.lower() in ("xlong", "lon", "longitude"): lo = np.squeeze(x)
        if la is not None and lo is not None:
            if la.ndim == 1: lo, la = np.meshgrid(lo, la)
            acop(la, lo)
for f in ("cosmo2.8km/18/cosmo_2.8km_0003_18", "cosmo7km/12/cosmo_7km_0003_12", "icon2.8km/12/icon_0003_12"):
    b = ia(f); p = b.find(b"GRIB"); i = ec.codes_new_from_message(b[p:]); S("=====", f)
    try: la, lo = ec.codes_get_array(i, "latitudes"), ec.codes_get_array(i, "longitudes"); n = (ec.codes_get(i, "Nj"), ec.codes_get(i, "Ni")); lo = np.where(lo > 180, lo - 360, lo); acop(la.reshape(n), lo.reshape(n))
    except Exception as e: S("  ", repr(e)[:200])
