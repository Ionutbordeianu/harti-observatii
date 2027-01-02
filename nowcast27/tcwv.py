"""CAPE Sharpening, etapa 1: vaporii de apă Sentinel-3 OLCI (EO:EUM:DAT:1121, 1122), dovada că se pot folosi. Doar citește. python tcwv.py IESIRE
   Pentru fiecare trecere: ora observării, a procesării (din nume) și a publicării; unitățile; măștile; geolocalizarea; ce parte din Galați 100 km și din cercul de 400 km are valoare fără nor. Un pixel înnorat sau respins rămâne NaN.
   Zilele: cele 13 de calibrare și, ca să nu fie numai furtuni, fiecare a 7-a zi din 01.07–30.09.2026. Se păstrează numai decupajul de 400 km (tcwv, incertitudine, a priori, steaguri)."""
import collections, datetime as dt, io, json, os, re, sys, time
import numpy as np
import mtg
UTC = dt.timezone.utc; S = lambda *a: print("TW|", *a, flush=True); CAL = ("2026-07-01", "2026-07-03", "2026-07-09", "2026-07-12", "2026-07-19", "2026-07-22", "2026-07-27", "2026-08-04", "2026-08-06", "2026-08-20", "2026-08-22", "2026-08-25", "2026-08-27")
RAU = ("invalid", "cosmetic", "cloud", "snow", "stray", "saturat", "dubious", "duplic", "bright")          # orice steag al cărui nume conține unul dintre acestea scoate pixelul


def treceri(col, a, b, cutie="POLYGON((22.9 41.8,33.2 41.8,33.2 49.1,22.9 49.1,22.9 41.8))"):
    import urllib.parse as P, urllib.request as U
    r, si = [], 0; o = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
    while True:
        u = mtg.API + "data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": col, "dtstart": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "dtend": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "geo": cutie, "si": si, "c": 100})
        F = json.loads(U.urlopen(U.Request(u, headers={"User-Agent": mtg.UA}), timeout=90).read()).get("features", [])
        for f in F: p = f["properties"]; d = p["date"].split("/"); r.append((o(d[0]), o(d[1]), o(p.get("published") or p["updated"]), p["identifier"], float((p.get("productInformation") or {}).get("size") or 0) / 1024))
        si += len(F)
        if len(F) < 100: return sorted(r)


def citeste(b, arata=False):
    """decupajul de 400 km: dict cu lat, lon, tcwv, unc, prior, steaguri, bun; None dacă trecerea nu atinge cutia"""
    import h5py
    with h5py.File(io.BytesIO(b), "r") as f:
        g = {k.lower(): f[k] for k in f}; at = lambda d, n, z: float(np.ravel(d.attrs[n])[0]) if n in d.attrs else z
        def v(k, w=()):
            d = g[k]; x = d[w]; y = x.astype(float) * at(d, "scale_factor", 1.) + at(d, "add_offset", 0.)
            if "_FillValue" in d.attrs: y[x == np.ravel(d.attrs["_FillValue"])[0]] = np.nan
            return y
        if arata:
            for k in ("tcwv", "unc", "tcwv_prior", "qi", "quality_flags"): S("   atribute", k, g[k].shape, {a: (x.decode() if isinstance(x, bytes) else np.array2string(np.asarray(x), max_line_width=400) if not isinstance(x, str) else x)[:900] for a, x in g[k].attrs.items() if a not in ("DIMENSION_LIST", "REFERENCE_LIST")})
        n = 8; la, lo = v("lat", np.s_[::n, ::n]), v("lon", np.s_[::n, ::n]); m = np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 420
        if not m.any(): return None
        i, j = np.where(m); w = np.s_[max(i.min() * n - n, 0):i.max() * n + n, max(j.min() * n - n, 0):j.max() * n + n]; d = g["quality_flags"]; q = d[w].astype(np.uint32); M = d.attrs["flag_meanings"]; M = re.split(r"[ ,]+", (M.decode() if isinstance(M, bytes) else str(M)).strip()); K = [int(x) for x in np.ravel(d.attrs["flag_masks"])] if "flag_masks" in d.attrs else [1 << k for k in range(len(M))]
        rau = np.zeros(q.shape, bool); st = {}
        for a, k in zip(M, K):
            h = (q & k) != 0; st[a] = round(100 * float(h.mean()), 1)
            if any(x in a.lower() for x in RAU): rau |= h
        O = {"lat": v("lat", w), "lon": v("lon", w), "tcwv": v("tcwv", w), "unc": v("unc", w), "prior": v("tcwv_prior", w), "steaguri": q, "qi": g["qi"][w] if "qi" in g else None}; O["bun"] = np.isfinite(O["tcwv"]) & ~rau; O["st"] = st; return O


def gii(t):
    """apa precipitabilă totală MTG GII (0683) cea mai apropiată, ca verificare independentă; (lat, lon, mm, % senin)"""
    import h5py
    L = mtg.cauta("EO:EUM:DAT:0683", t - dt.timedelta(minutes=10), t + dt.timedelta(minutes=15))
    if not L: return None
    b = next(iter(mtg.adu("EO:EUM:DAT:0683", L[0][2]).values()))
    with h5py.File(io.BytesIO(b), "r") as f:
        def v(k): d = f[k]; x = d[()]; y = x.astype(float) * float(np.ravel(d.attrs.get("scale_factor", 1))[0]); y[x == (np.ravel(d.attrs["_FillValue"])[0] if "_FillValue" in d.attrs else (np.iinfo(x.dtype).max if x.dtype.kind == "u" else np.iinfo(x.dtype).min))] = np.nan; return y
        return v("latitude"), v("longitude"), v("prec_water_total"), v("percent_cloud_free")


def main(ies):
    from scipy.spatial import cKDTree
    os.makedirs(ies, exist_ok=True); D = lambda z: dt.datetime.fromisoformat(z).replace(tzinfo=UTC); T0 = time.time(); oct_ = 0; Z = sorted(set(CAL) | {str(dt.date(2026, 7, 1) + dt.timedelta(days=k)) for k in range(0, 92, 7)})
    for col in ("EO:EUM:DAT:1122", "EO:EUM:DAT:1121"):
        L = treceri(col, D("2026-07-01"), D("2026-10-01")); zi = collections.Counter(str(x[0].date()) for x in L); la = np.array([(x[2] - x[1]).total_seconds() / 3600 for x in L]); S("=====", col, "treceri peste cutia de 400 km, 01.07–30.09:", len(L), "în", len(zi), "zile din 92 | MB median %.0f, total %.1f GB" % (np.median([x[4] for x in L]), sum(x[4] for x in L) / 1024), "| publicare după observare, ore: median %.2f, p95 %.2f, max %.2f; peste 3 h: %d" % (np.median(la), np.percentile(la, 95), la.max(), (la > 3).sum())); S("   zile fără trecere:", [str(dt.date(2026, 7, 1) + dt.timedelta(days=k)) for k in range(92) if str(dt.date(2026, 7, 1) + dt.timedelta(days=k)) not in zi])
        if col.endswith("1122"): L = [x for x in L if "20260712T080516" in x[3]] or [x for x in L if str(x[0].date()) == "2026-07-12"][:1]
        else: L = [x for x in L if str(x[0].date()) in Z]
        for n, (a, b, p, i, mb) in enumerate(L):
            t = time.time()
            try: F = mtg.adu(col, i); k, B = next((k, v) for k, v in F.items() if k.lower().endswith("tcwv.nc")); oct_ += len(B); O = citeste(B, n == 0)
            except Exception as e: S(i, "eroare", repr(e)[:160]); continue
            if O is None: S(i, "nu atinge cercul de 400 km"); continue
            r = np.hypot((O["lat"] - 45.43) * 110.57, (O["lon"] - 28.05) * 78.2); pas = np.nanmedian(np.hypot(np.diff(O["lat"], axis=0) * 110.57, np.diff(O["lon"], axis=0) * 78.2)) * np.nanmedian(np.hypot(np.diff(O["lat"], axis=1) * 110.57, np.diff(O["lon"], axis=1) * 78.2)); x = {"zi": str(a.date()), "calibrare": str(a.date()) in CAL, "obs": a.strftime("%H:%M"), "procesat": re.findall(r"T(\d{4})\d\d", i)[2], "publicat": p.strftime("%d %H:%M"), "id": i, "obs_iso": a.isoformat(), "publicat_iso": p.isoformat(), "MB": round(len(B) / 1e6), "s": round(time.time() - t)}
            for nume, R in (("100 km", 100), ("400 km", 400)):
                m = r <= R; v = m & O["bun"]; x[nume] = {"văzut %": round(100 * m.sum() * pas / (np.pi * R * R)), "fără nor %": round(100 * v.sum() * pas / (np.pi * R * R)), **({"tcwv p10/50/90": [round(float(q), 1) for q in np.percentile(O["tcwv"][v], (10, 50, 90))], "incert.": round(float(np.median(O["unc"][v])), 2), "minus a priori": round(float(np.median((O["tcwv"] - O["prior"])[v])), 2)} if v.sum() > 50 else {})}
            try:
                G = gii(a) if (O["bun"] & (r <= 400)).sum() > 5000 else None
                if G is not None:
                    m = np.isfinite(G[2]) & (G[3] >= 80) & (np.hypot((G[0] - 45.43) * 110.57, (G[1] - 28.05) * 78.2) <= 400); w = O["bun"] & (r <= 400); T = cKDTree(np.stack([G[0][m] * 1.42, G[1][m]], 1)); q = np.where(w); s = slice(None, None, max(len(q[0]) // 40000, 1)); e, j = T.query(np.stack([O["lat"][q][s] * 1.42, O["lon"][q][s]], 1), distance_upper_bound=.08); h = np.isfinite(e); dd = O["tcwv"][q][s][h] - G[2][m][j[h]]; x["minus GII"] = {"n": int(h.sum()), "median": round(float(np.median(dd)), 2), "abatere": round(float(dd.std()), 2), "corelație": round(float(np.corrcoef(O["tcwv"][q][s][h], G[2][m][j[h]])[0, 1]), 3)} if h.sum() > 100 else {"n": int(h.sum())}
            except Exception as e: x["minus GII"] = "eroare " + repr(e)[:80]
            if n == 0: S("   steaguri, % din decupaj:", O["st"], "| latura pixelului %.2f km" % np.sqrt(pas))
            S(i[:4] + col[-4:], x); f = "%s/tcwv_%s_%s.npz" % (ies, col[-4:], a.strftime("%Y%m%d%H%M")); np.savez_compressed(f, lat=O["lat"].astype(np.float32), lon=O["lon"].astype(np.float32), tcwv=np.where(O["bun"], O["tcwv"], np.nan).astype(np.float16), unc=O["unc"].astype(np.float16), prior=O["prior"].astype(np.float16), steaguri=O["steaguri"].astype(np.uint16), **({} if O["qi"] is None else {"qi": O["qi"].astype(np.uint8)}), info=np.array(json.dumps(x, ensure_ascii=False)))
    m = sum(os.path.getsize(ies + "/" + f) for f in os.listdir(ies)); S("descărcat %.1f GB, păstrat %.0f MB în %d fișiere, %.0f min" % (oct_ / 1e9, m / 1e6, len(os.listdir(ies)), (time.time() - T0) / 60))


if __name__ == "__main__": main(sys.argv[1])
