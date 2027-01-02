"""B47-7: ce lipsește din volumele de la 23:55, refuzate la toate radarele, față de cele de la 23:50. Doar citește."""
import io, re, sys
import h5py
sys.path.insert(0, "colector-anm"); import colector_anm as c, colector_radar as r
S = lambda *a: print("TC|", *a, flush=True); R = c.Retea(pauza=0); s = lambda v: v.decode() if isinstance(v, bytes) else str(v)
for cod in ("BAR", "BUC"):
    L = [n for n, _ in R.lista(r.RADAR + cod + "/")]; z = sorted(n[4:12] for n in L if n.endswith("2355" + n[16:]) )[-1]
    for hm in ("2350", "2355"):
        for x in [n for n in L if n.startswith(cod + "_" + z + hm)]:
            b, _ = r.ia(R, r.RADAR + cod + "/" + x)
            with h5py.File(io.BytesIO(b), "r") as f:
                a = {}; f.visititems(lambda n, o: a.__setitem__(n, sorted(o.attrs))); d = [k for k in f if k.startswith("dataset")]; S(x, len(b), "rădăcina", sorted(f), "| elevații", len(d), "| what", {k: s(v) for k, v in f["what"].attrs.items()} if "what" in f else None, "| where", dict(f["where"].attrs) if "where" in f else None, "| dataset1:", {k: v for k, v in a.items() if k.startswith("dataset1/") or k == "dataset1"} if "KDP" in x or "dBZ" in x else "", "| forma", f["dataset1/data1/data"].shape if "dataset1/data1/data" in f else None, "| quantity", [s(f[k + "/data1/what"].attrs.get("quantity", "-")) for k in d if k + "/data1/what" in f][:2])
