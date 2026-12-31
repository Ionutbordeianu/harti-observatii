"""Migrarea de la API 1 la API 2: aceleași cereri pe amândouă, aceiași octeți? python migrare_eumetsat.py (cere amândouă perechile de secrete)"""
import datetime as dt, hashlib, os, time
import mtg
S = lambda *a: print("MI|", *a, flush=True); UTC = mtg.UTC; COL = ("0678", "0680", "0681", "0683", "0691", "0662", "0665", "0684", "1121", "1122"); rau = 0
def cu(v, f, *a):
    os.environ["MTG_API"] = v; t = time.time()
    try: return f(*a), time.time() - t
    except (Exception, SystemExit) as e: return "EROARE " + str(e)[:120], time.time() - t
for nume, z in (("vara 2026", dt.datetime(2026, 7, 13, 12, tzinfo=UTC)), ("acum", dt.datetime.now(UTC) - dt.timedelta(hours=6))):
    for c in COL:
        k = "EO:EUM:DAT:" + c; w = dt.timedelta(minutes=300 if c[0] == "1" else 25); (a, _), (b, _) = (cu(v, mtg.cauta, k, z, z + w) for v in "12"); ok = a == b and isinstance(a, list) and len(a) > 0; rau += not ok; m = ""
        if ok and c in ("0678", "0681", "0683", "0691"): (x, tx), (y, ty) = (cu(v, mtg.adu, k, a[0][2]) for v in "12"); h = lambda q: sorted((n, hashlib.sha256(d).hexdigest()[:16]) for n, d in q.items()) if isinstance(q, dict) else q; e = h(x) == h(y) and isinstance(x, dict); rau += not e; m = "| descărcare: %s, %.0f s și %.0f s %s" % ("aceiași octeți" if e else "DIFERIT", tx, ty, "" if e else (h(x), h(y)))
        S(nume, c, "catalog identic, %d produse" % len(a) if ok else "CATALOG DIFERIT: %s | %s" % (str(a)[:160], str(b)[:160]), m)
S("diferențe", rau); raise SystemExit(1 if rau else 0)
