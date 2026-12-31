"""CI-Guard Next, pasul N2 (PROTOCOL_CI_NEXT, secțiunea 3): norii la rezoluția nativă a produselor FCI de nivel 2 (2 km la nadir), din 10 în 10 minute, decupați pe zona de 400 km. python ci_nori.py arhiva ZIUA IESIRE
   Se păstrează valorile din fișier, ca numere întregi, cu umplerea lor: temperatura, înălțimea și presiunea vârfului, nebulozitatea efectivă, deplasarea de paralaxă (CTTH, 0681); tipul și faza (0680); starea și calitatea măștii (0678). Nicio mediere. Ora publicării stă lângă fiecare scanare. Nu citește nicio naștere."""
import collections, datetime as dt, io, json, os, sys, time
import numpy as np
from ci_arhiva import K, decupaj
UTC = dt.timezone.utc; S = lambda *a: print("NR|", *a, flush=True); C = {"0681": ("cloud_top_temperature", "cloud_top_height", "cloud_top_pressure", "effective_cloudiness", "delta_latitude", "delta_longitude", "quality_overall_processing"), "0680": ("cloud_type", "cloud_phase"), "0678": ("cloud_state", "quality_overall_processing")}


def arhiva(zi, ies):
    import h5py, mtg
    z = dt.datetime.fromisoformat(zi).replace(tzinfo=UTC); a, b = z + dt.timedelta(hours=4), z + dt.timedelta(hours=30); L = {c: {x[0].replace(second=0, microsecond=0): x for x in mtg.cauta("EO:EUM:DAT:" + c, a, b)} for c in C}; R = collections.defaultdict(list); T, nr = [], collections.Counter(); sel = None; t0 = time.time(); M = {}; oct_ = 0
    for t in sorted(L["0681"])[:int(os.environ.get("SCANARI", "999"))]:
        O = {}; P = {}
        for c, V in C.items():
            x = L[c].get(t)
            if x is None: nr[c + " lipsă din catalog"] += 1; continue
            try: B = next(iter(mtg.adu("EO:EUM:DAT:" + c, x[2]).values()))
            except Exception as e: nr[c + " necitit: " + repr(e)[:60]] += 1; continue
            oct_ += len(B)
            with h5py.File(io.BytesIO(B), "r") as f:
                q, la, lo = decupaj(f)
                if sel is None: sel = q; R["_la"], R["_lo"] = la.astype(np.float32), lo.astype(np.float32)
                if q != sel: raise SystemExit("altă grilă la %s %s" % (c, t))
                for v in V:
                    O["%s_%s" % (c, v)] = f[v][q]
                    if (c, v) not in M: M[c, v] = {k: np.ravel(f[v].attrs[k]).tolist() for k in ("_FillValue", "scale_factor", "add_offset") if k in f[v].attrs}, {str(n): int(m) for n, m in (h5py.check_enum_dtype(f[v].dtype) or {}).items()}
            P[c] = x[1].isoformat()
        if "0681" not in P: continue
        T.append({"t": K(t), "publicat": P})
        for c, V in C.items():
            for v in V: n = "%s_%s" % (c, v); R[n].append(O.get(n))
        if len(T) % 36 == 0: S(zi, K(t), "%.0f s" % (time.time() - t0), "%.1f GB aduși" % (oct_ / 1e9), dict(nr))
    F = {}
    for n, v in R.items():
        if n[0] == "_": F[n[1:]] = v; continue
        m = next((x for x in v if x is not None), None)
        if m is None: continue
        F[n] = np.stack([np.zeros_like(m) if x is None else x for x in v]); F["are_" + n] = np.array([x is not None for x in v])      # o scanare lipsă se vede în are_…, nu în valori
    np.savez_compressed("%s/nori_%s.npz" % (ies, zi), scanari=np.array(json.dumps(T)), atribute=np.array(json.dumps({"%s_%s" % k: v for k, v in M.items()})), **F); S(zi, "GATA %.0f s, %.1f GB aduși, %.0f MB păstrați" % (time.time() - t0, oct_ / 1e9, os.path.getsize("%s/nori_%s.npz" % (ies, zi)) / 1e6), "| scanări", len(T), "| grila", F["la"].shape, dict(nr)); S({k: v[1] for k, v in M.items() if v[1]}) if zi == "2026-07-22" else None
if __name__ == "__main__": os.makedirs(sys.argv[3], exist_ok=True); arhiva(*sys.argv[2:4])
