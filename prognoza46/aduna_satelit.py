"""H40B (P-IN-FCI, EUMETView WCS, fără cont): intensitatea estimată din satelit la −30 și −60 min față de emitere (întârzierea reală: 24–44 min).
   Numai predictor experimental. Lipsa (−99) → NaN."""
import datetime as dt, io, json, os, sys, time, urllib.parse as P
import numpy as np, tifffile
from comun import UTC, ZI0, ZI1, ia, zile
K, N, D = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; os.makedirs(D, exist_ok=True)
W = "https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE"
for z in [z for i, z in enumerate(zile(ZI0, ZI1)) if i % N == K]:
    A = None; L = []; geo = None
    for i in range(8):
        for j, m in enumerate((30, 60)):
            t = dt.datetime(z.year, z.month, z.day, 3 * i, tzinfo=UTC) - dt.timedelta(minutes=m)
            s, b = ia(W + "".join("&subset=" + P.quote(q, safe="(),") for q in ("Lat(43.0,49.0)", "Long(18.0,31.5)", 'time("%s")' % t.strftime("%Y-%m-%dT%H:%M:%S.000Z"))), 120, 2)
            time.sleep(0.8)
            if s != 200 or b[:2] not in (b"II", b"MM"): L.append([t.strftime("%Y%m%d%H%M"), s]); continue
            with tifffile.TiffFile(io.BytesIO(b)) as tf:
                a = tf.asarray(); g = {x.name: x.value for x in tf.pages[0].tags.values()}
            a = np.moveaxis(a, -1, 0) if a.shape[-1] < 8 else a; r = np.where(a[0] <= -90, np.nan, a[0]).astype(np.float16); q = np.where(a[1] <= -90, np.nan, a[1]).astype(np.float16)
            m = g.get("ModelTransformationTag") or g.get("ModelTransformation"); geo = [m[3], m[7], m[0], -m[5]] if m is not None else [g["ModelTiepointTag"][3], g["ModelTiepointTag"][4], g["ModelPixelScaleTag"][0], g["ModelPixelScaleTag"][1]]
            if A is None: A = np.full((8, 2, 2) + r.shape, np.nan, np.float16)
            A[i, j] = r, q
    np.savez_compressed(f"{D}/sat_{z:%Y%m%d}.npz", a=A if A is not None else np.zeros(0), geo=np.array(geo or [0] * 4), lipsa=json.dumps(L))
    print("SAT|", z, "lipsă", L, None if A is None else (A.shape, "≥0,5: %.4f" % float((A[:, 0, 0] >= .5).mean()), "NaN %.3f" % float(np.isnan(A[:, 0, 0]).mean())), flush=True)
