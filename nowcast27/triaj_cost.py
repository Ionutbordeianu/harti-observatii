"""B47-7: volumele de reflectivitate pe care validarea le refuză, pe ultimele zile de pe server: ce au, dacă se repară la recitire, și cât ține o scanare (rețea, decodare). Doar citește."""
import collections, re, sys, time
sys.path.insert(0, "colector-anm"); import colector_anm as c, colector_radar as r
S = lambda *a: print("TC|", *a, flush=True); R = c.Retea(pauza=0); A = collections.defaultdict(list)
for cod in r.PRIM + r.SEC:
    L = [n for n, _ in R.lista(r.RADAR + cod + "/") if n.endswith("dBZ.hdf")]; rau = []; tr = td = 0; n = 0
    for x in L[::1] if cod == "BAR" else L[:60]:
        k = re.fullmatch(cod + r"_(\d{12})\d{4}dBZ\.hdf", x)[1]; t = time.time()
        try: b, lm = r.ia(R, r.RADAR + cod + "/" + x)
        except Exception as e: rau.append((x, "neadus " + repr(e)[:80])); continue
        u = time.time(); tr += u - t; n += 1
        try: r.volum(b, "dBZ", k)
        except c.Nevalid as e: rau.append((x, len(b), str(e), lm, b[:8]))
        td += time.time() - u
    S(cod, "citite", n, "| pe scanare: rețea %.2f s, decodare %.2f s" % (tr / n, td / n), "| refuzate", len(rau), rau[:8])
