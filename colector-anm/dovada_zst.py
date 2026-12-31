"""T2-7 pentru date comprimate, pe fisiere reale: brut -> .zst -> copie -> restaurare. Colectorul NU comprima; aceasta este proba dinaintea unei eventuale decizii.
   python dovada_zst.py RADACINA_ARHIVEI DOSAR_COPIE   Se verifica SHA-256 pe brut si pe .zst, apoi continutul: unitati, timpi, grila, valori lipsa."""
import collections, hashlib, io, json, os, sys, zstandard as z
import colector_anm as c, masuri
S = lambda b: hashlib.sha256(b).hexdigest(); rad, cop = sys.argv[1:3]; os.makedirs(cop, exist_ok=True); rau = 0; MAN = []


def sens(b):
    """(rezumat citibil, amprenta tuturor valorilor si a descrierii lor)"""
    h = hashlib.sha256()
    if b[:4] == b"GRIB" or b"GRIB" in b[:200]:
        import eccodes as ec; p = n = lip = 0; U = collections.Counter(); T = set(); G = set()
        while (p := b.find(b"GRIB", p)) >= 0:
            L = int.from_bytes(b[p + 4:p + 7], "big") if b[p + 7] == 1 else int.from_bytes(b[p + 8:p + 16], "big"); i = ec.codes_new_from_message(b[p:p + L]); g = lambda k: ec.codes_get(i, k, ktype=str); x = ec.codes_get_values(i)
            d = [g(k) for k in ("shortName", "units", "typeOfLevel", "level", "stepType", "stepRange", "dataDate", "dataTime", "gridType", "numberOfPoints")]; h.update("|".join(d).encode()); h.update(x.tobytes()); U[d[0] + " [" + d[1] + "]"] += 1; T.add(d[6] + " " + d[7].zfill(4) + " +" + d[5]); G.add(d[8] + " " + "x".join(ec.codes_get(i, k, ktype=str) for k in ("Ni", "Nj") if ec.codes_is_defined(i, k)) + " = " + d[9]); lip += ec.codes_get(i, "numberOfMissing") + int((x != x).sum()); n += 1; ec.codes_release(i); p += L
        return "GRIB: %d campuri; timpi %s; grila %s; valori lipsa %d; unitati %s" % (n, sorted(T)[:2], sorted(G), lip, ", ".join(sorted(U))[:260]), h.hexdigest()
    import h5py, numpy as np; f = h5py.File(io.BytesIO(b)); D = []; A = []
    def v(n, o):
        for k in sorted(o.attrs): h.update((n + k + str(o.attrs[k])).encode())
        if isinstance(o, h5py.Dataset):
            x = o[()]; h.update(n.encode() + np.asarray(x).tobytes() if o.dtype.kind in "iufS" else repr(x).encode()); D.append((n, o.shape)); u = o.attrs.get("units"); A.append((n, (u.decode(errors="replace") if isinstance(u, bytes) else str(u)) if u is not None else None, int(np.isnan(x).sum()) if o.dtype.kind == "f" else 0))
    f.visititems(v); u = [a for a in A if a[1]]; t = [(n, str(f[n][()].ravel()[:1])) for n, s in D if n.split("/")[-1].lower() in ("times", "time", "xtime")][:2]; w = {k: str(f["what"].attrs[k]) for k in ("date", "time", "object") if "what" in f and k in f["what"].attrs}
    return "HDF5: %d campuri; timpi %s; cele mai mari grile %s; NaN %d; unitati %s" % (len(D), t or w, sorted({s for _, s in D}, key=lambda s: -(np.prod(s) if s else 0))[:2], sum(a[2] for a in A), ", ".join("%s [%s]" % a[:2] for a in u[:6]) or "gain/offset din atribute (ODIM)"), h.hexdigest()


for _, d in masuri.DOSARE:
    M = [m for m in masuri.citeste(os.path.join(rad, d)) if m["fel"] == "arhivat"]; K = collections.defaultdict(list); [K[m.get("model") or ("radar " + m["url"][:3] if d.startswith("Radar") else "prognoza ." + m["url"].split(".")[-1])].append(m) for m in M]
    for k, X in sorted(K.items()):
        for m in X[::max(1, len(X) // 3)][:3]:
            b = open(os.path.join(rad, d, *m["cale"].split("/")), "rb").read(); y = z.ZstdCompressor(level=10, write_checksum=True).compress(b); n = m["cale"].replace("/", "__") + ".zst"; e = {"cale": m["cale"], "sha_brut": S(b), "octeti_brut": len(b), "sha_zst": S(y), "octeti_zst": len(y)}; MAN.append(e); assert e["sha_brut"] == m["sha256"]
            with open(os.path.join(cop, n + ".part"), "wb") as f: f.write(y); f.flush(); os.fsync(f.fileno())
            os.replace(os.path.join(cop, n + ".part"), os.path.join(cop, n)); y2 = open(os.path.join(cop, n), "rb").read(); r = z.ZstdDecompressor().decompress(y2, max_output_size=len(b)); ok = S(y2) == e["sha_zst"] and S(r) == e["sha_brut"]; t = "text"
            if not k.startswith("prognoza"): (t, h1), (_, h2) = sens(b), sens(r); ok &= h1 == h2
            rau += not ok; print("DZ| %-13s %s | brut %d, zst %d (%.0f %%) | SHA brut %s | SHA zst %s | %s" % (k, "BUN" if ok else "GRESIT", len(b), len(y), 100 * len(y) / len(b), e["sha_brut"][:12], e["sha_zst"][:12], t))
        try: c.valideaza(y); q = "s-a citit"
        except Exception as x: q = "refuzat (%s)" % str(x)[:60]
        k.startswith(("prognoza", "radar")) or print("DZ| %-13s .zst citit direct, fara decomprimare: %s" % (k, q))
y = bytearray(open(os.path.join(cop, n), "rb").read()); y[len(y) // 2] ^= 1
try: z.ZstdDecompressor().decompress(bytes(y), max_output_size=1 << 28); q = "NEVAZUT de zstd, vazut de SHA-256: %s" % (S(bytes(y)) != MAN[-1]["sha_zst"])
except z.ZstdError as x: q = "vazut la decomprimare (%s)" % str(x)[:60]
print("DZ| un bit schimbat in .zst:", q); json.dump(MAN, open(os.path.join(cop, "manifest_zst.json"), "w")); print("DZ| fisiere %d, gresite %d" % (len(MAN), rau)); sys.exit(int(rau > 0))
