"""Data Store EUMETSAT, numai citire. Cheia vine din mediu și merge numai în antetul cererii de token; nu se scrie nicăieri."""
import base64, datetime as dt, io, json, os, time, urllib.error, urllib.parse as P, urllib.request as U, zipfile
UTC = dt.timezone.utc; API = "https://api.eumetsat.int/"; UA = "harti-observatii nowcast27 (cercetare)"; _T = [None, 0.]


def token():
    if time.time() > _T[1] - 120:
        a = base64.b64encode(("%s:%s" % (os.environ["EUMETSAT_KEY"], os.environ["EUMETSAT_SECRET"])).encode()).decode()
        try: j = json.loads(U.urlopen(U.Request(API + "token", data=b"grant_type=client_credentials", headers={"Authorization": "Basic " + a, "User-Agent": UA}), timeout=60).read())
        except urllib.error.HTTPError as e: raise SystemExit("token refuzat, cod %d" % e.code) from None
        _T[:] = [j["access_token"], time.time() + int(j.get("expires_in", 600))]
    return _T[0]


def cauta(col, a, b):
    """[(sfârșitul intervalului, ora publicării, identificatorul, KB)], în ordine"""
    r, si = [], 0
    while True:
        u = API + "data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": col, "dtstart": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "dtend": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "si": si, "c": 100})
        for n in range(5):
            try: j = json.loads(U.urlopen(U.Request(u, headers={"User-Agent": UA}), timeout=60).read()); break
            except Exception:
                if n == 4: raise
                time.sleep(5 * (n + 1))
        F = j.get("features", [])
        for f in F: p = f["properties"]; o = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00")); r.append((o(p["date"].split("/")[-1]), o(p.get("published") or p["updated"]), p["identifier"], (p.get("productInformation") or {}).get("size")))
        si += len(F)
        if len(F) < 100: return sorted(set(r))


def adu(col, ident):
    """{nume: octeți} pentru fișierele .nc ale produsului"""
    u = API + "data/download/1.0.0/collections/%s/products/%s" % (P.quote(col, safe=""), P.quote(ident, safe=""))
    for n in range(5):
        try:
            with U.urlopen(U.Request(u, headers={"Authorization": "Bearer " + token(), "User-Agent": UA}), timeout=180) as r: b = r.read()
            if b[:2] != b"PK": return {ident: b}
            with zipfile.ZipFile(io.BytesIO(b)) as z: return {x: z.read(x) for x in z.namelist() if x.endswith(".nc")}
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404) and n: raise RuntimeError("descărcare refuzată, cod %d" % e.code) from None
        except Exception:
            if n == 4: raise
        time.sleep(5 * (n + 1))
    raise RuntimeError("descărcare eșuată")


if __name__ == "__main__":
    import h5py
    S = lambda *a: print("MG|", *a, flush=True)
    for col in ("EO:EUM:DAT:0687", "EO:EUM:DAT:0681", "EO:EUM:DAT:0691"):
        t = dt.datetime(2026, 7, 22, 14, tzinfo=UTC)
        try:
            L = cauta(col, t, t + dt.timedelta(minutes=25)); S(col, len(L), L[:3])
            if not L: continue
            t0 = time.time(); D = adu(col, L[0][2]); S("secunde %.1f" % (time.time() - t0), {k: len(v) for k, v in D.items()})
            for k, b in list(D.items())[:1]:
                with h5py.File(io.BytesIO(b), "r") as f:
                    f.visititems(lambda n, o: S(n, o.shape, o.dtype, {a: (v.tolist() if hasattr(v, "tolist") else v) for a, v in o.attrs.items() if a in ("scale_factor", "add_offset", "_FillValue", "long_name", "units", "perspective_point_height", "longitude_of_projection_origin", "semi_major_axis", "sweep_angle_axis", "flag_meanings")}) if isinstance(o, h5py.Dataset) else None)
        except Exception as e: S(col, "eroare", repr(e)[:200])
