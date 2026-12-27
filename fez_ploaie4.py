"""Un decupaj mic, real, din H40B, pentru testarea interfeței. Numai citire."""
import io, json, urllib.request as U, urllib.parse as P, tifffile, numpy as np
W = "https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE"
t = "2026-12-24T12:50:00.000Z"; f = lambda bb: tifffile.TiffFile(io.BytesIO(U.urlopen(W + "".join("&subset=" + P.quote(q, safe="(),") for q in ("Lat(%s,%s)" % bb[:2], "Long(%s,%s)" % bb[2:], 'time("%s")' % t)), timeout=90).read()))
a = np.moveaxis(f((43.4, 48.6, 20, 30)).asarray(), -1, 0) if False else f((43.4, 48.6, 20, 30)).asarray(); a = np.moveaxis(a, -1, 0) if a.shape[-1] < 8 else a
j, i = np.unravel_index(np.argmax(a[0]), a[0].shape); j = min(max(j, 6), 327); i = min(max(i, 8), 634); x0, y0, s = 20.00444444444443, 48.595555555555556, 0.015555555555555555
c = a[:, j - 6:j + 6, i - 8:i + 8]; print("EX|" + json.dumps({"exemplu": True, "produs": "H40B", "nume": "P-IN-FCI", "tip": "estimat din satelit", "observat": t[:16] + "Z", "unitate": "mm/h", "crs": "EPSG:4326", "lon0": round(x0 + (i - 8) * s, 6), "lat0": round(y0 - (j - 6) * s, 6), "origine": "colțul de nord-vest", "pas": s, "w": 16, "h": 12, "lipsa": -99, "intensitate": np.round(c[0], 1).ravel().tolist(), "calitate": c[1].astype(int).ravel().tolist()}, ensure_ascii=False))
