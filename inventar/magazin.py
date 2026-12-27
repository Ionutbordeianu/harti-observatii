"""EUMETSAT Data Store cu cheia proprietarului (secret GitHub): ce colecții se pot citi și ce conțin. Numai citire; nu scrie chei în jurnal."""
import os, shutil, tempfile, zipfile, glob, time, numpy as np, h5py, hdf5plugin, eumdac
from datetime import datetime, timedelta, timezone
from eumdac.token import v1_urls, OAuth2Token
from eumdac.auth import Creds
S = lambda *a: print("DM|", *a, flush=True); E = os.environ.get; SEC = [v for k, v in os.environ.items() if k.startswith(("EUMETSAT_", "EUMDAC_")) and v]
def cur(e):
    t = repr(e)[:300]
    for s in SEC: t = t.replace(s, "***")
    return t
S("secrete prezente", {k: bool(E(k)) for k in ("EUMETSAT_KEY", "EUMETSAT_SECRET", "EUMDAC_USER", "EUMDAC_PW", "EUMETSAT_USER", "EUMETSAT_PASSWORD")})
ds = None
for n, mk in (("v1", lambda: eumdac.AccessToken((E("EUMETSAT_KEY"), E("EUMETSAT_SECRET")), urls=v1_urls())), ("v2", lambda: OAuth2Token().set_credentials(Creds(E("EUMETSAT_USER") or E("EUMDAC_USER"), E("EUMETSAT_PASSWORD") or E("EUMDAC_PW"))))):
    try:
        d = eumdac.DataStore(mk()); c = d.get_collection("EO:EUM:DAT:0681"); ok_ = False
        for x, _ in zip(c.search(dtstart=datetime.now() - timedelta(hours=3), dtend=datetime.now()), range(6)):
            try:
                with x.open() as h_: h_.read(1024)
                ok_ = True; break
            except Exception as e: S("  produs refuzat", cur(e)[-140:])
        S("autentificare", n, "merge și descarcă" if ok_ else "căutarea merge, descărcarea nu")
        if ok_: ds = d; break
    except Exception as e: S("autentificare", n, cur(e))
if ds:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for cid, ore in (("EO:EUM:DAT:0681", 3), ("EO:EUM:DAT:0684", 3), ("EO:EUM:DAT:0683", 3), ("EO:EUM:DAT:0691", 3), ("EO:EUM:DAT:0686", 3), ("EO:EUM:DAT:0678", 3), ("EO:EUM:DAT:0662", 2), ("EO:EUM:DAT:METOP:SOMO12", 14)):
        try:
            c = ds.get_collection(cid); q = c.search(dtstart=now - timedelta(hours=ore), dtend=now, sort="start,time,0") if False else c.search(dtstart=now - timedelta(hours=ore), dtend=now); L = [p for p, _ in zip(q, range(60))]; L.sort(key=lambda p: p.sensing_start); p = L[-1]; S("COL", cid, c.title, "| produse în", ore, "h:", q.total_results, "| ultimul", p.sensing_start, p.sensing_end, "| întârziere min", round((now - p.sensing_end).total_seconds() / 60), "| kB", p.size)
            if cid.endswith("0662"): continue
            with tempfile.TemporaryDirectory() as T:
                t = time.time(); f = os.path.join(T, "p")
                with p.open() as r, open(f, "wb") as w: shutil.copyfileobj(r, w)
                S("  descărcat", os.path.getsize(f), "B, %.1f s" % (time.time() - t))
                if zipfile.is_zipfile(f): zipfile.ZipFile(f).extractall(T)
                for g in sorted(glob.glob(T + "/**/*", recursive=True)):
                    if not os.path.isfile(g) or not h5py.is_hdf5(g): continue
                    with h5py.File(g) as z:
                        N = []
                        def v(n, o):
                            if isinstance(o, h5py.Dataset) and o.ndim >= 1 and o.size > 50: N.append(n)
                        z.visititems(v); S("  FIȘIER", os.path.basename(g)[-90:], "variabile", len(N))
                        for n in N[:26]:
                            o = z[n]; a = o[...]; u = o.attrs.get("units", b""); fv = o.attrs.get("_FillValue"); ok = a != (np.ravel(fv)[0] if fv is not None else None) if a.dtype.kind in "iuf" else np.ones(a.shape, bool); sf, ao = (float(np.ravel(o.attrs.get(k, d))[0]) for k, d in (("scale_factor", 1), ("add_offset", 0)))
                            if a.dtype.kind in "iuf" and ok.any(): S("    ", n, o.shape, u.decode() if isinstance(u, bytes) else u, "valide %.0f %%" % (100 * ok.mean()), "min/max", round(float(a[ok].min()) * sf + ao, 3), round(float(a[ok].max()) * sf + ao, 3))
        except Exception as e: S("EȘEC", cid, cur(e))
