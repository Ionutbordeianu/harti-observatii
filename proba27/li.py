"""Produsele LI: ce spun chiar fișierele despre fiecare variabilă și ce se poate număra cu ele (cheia proprietarului; numai citire)."""
import os, shutil, tempfile, zipfile, glob, hashlib, numpy as np, h5py, hdf5plugin, eumdac
from datetime import datetime, timedelta, timezone
from eumdac.token import v1_urls
S = lambda *a: print("LI|", *a, flush=True); E = os.environ.get; SEC = [v for k, v in os.environ.items() if k.startswith(("EUMETSAT_", "EUMDAC_")) and v]
def cur(e):
    t = repr(e)[:300]
    for s in SEC: t = t.replace(s, "***")
    return t
sx = lambda v: v.decode("utf8", "replace") if isinstance(v, bytes) else str(np.ravel(v)[0].decode() if np.ravel(v).size and isinstance(np.ravel(v)[0], bytes) else v)
try:
    ds = eumdac.DataStore(eumdac.AccessToken((E("EUMETSAT_KEY"), E("EUMETSAT_SECRET")), urls=v1_urls())); now = datetime.now(timezone.utc).replace(tzinfo=None)
    for c in list(ds.collections):
        if "LI" in str(c.title).split() or "Lightning" in str(c.title): S("colecție", c, c.title)
    for cid in ("EO:EUM:DAT:0691", "EO:EUM:DAT:0686", "EO:EUM:DAT:0687", "EO:EUM:DAT:0688", "EO:EUM:DAT:0690", "EO:EUM:DAT:0782"):
        try:
            c = ds.get_collection(cid); L = sorted((p for p, _ in zip(c.search(dtstart=now - timedelta(hours=3), dtend=now), range(40))), key=lambda p: p.sensing_start); S("COL", cid, c.title, len(L), "|", " ".join(str(c.abstract).split())[:900])
            if not L: continue
            p = L[-1]; S("  ultimul", p, p.sensing_start, p.sensing_end, "întârziere min", round((now - p.sensing_end).total_seconds() / 60, 1))
            with tempfile.TemporaryDirectory() as T:
                f = os.path.join(T, "p")
                with p.open() as r, open(f, "wb") as w: shutil.copyfileobj(r, w)
                S("  sha256", hashlib.sha256(open(f, "rb").read()).hexdigest()[:16], os.path.getsize(f), "B"); zipfile.ZipFile(f).extractall(T) if zipfile.is_zipfile(f) else None
                for g in [g for g in sorted(glob.glob(T + "/**/*", recursive=True)) if os.path.isfile(g) and h5py.is_hdf5(g)][:3]:
                    with h5py.File(g) as z:
                        S("  FIȘIER", os.path.basename(g)[:150])
                        def v(n, o):
                            if isinstance(o, h5py.Dataset):
                                a = o[...]; x = {k: sx(o.attrs[k])[:200] for k in o.attrs if k in ("long_name", "units", "comment", "valid_range", "scale_factor", "add_offset", "flag_meanings")}; q = ""
                                if a.dtype.kind in "iuf" and a.size:
                                    fv = o.attrs.get("_FillValue"); ok = a[a != np.ravel(fv)[0]] if fv is not None else a.ravel(); q = (ok.min(), ok.max()) if ok.size else "gol"
                                S("    ", n, o.shape, x, q)
                        z.visititems(v)
        except Exception as e: S("EȘEC", cid, cur(e))
except Exception as e: S("EȘEC", cur(e))
