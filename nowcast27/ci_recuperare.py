"""CI-Guard Next, punctul 4: se mai pot recupera datele EUMETSAT din vara 2026? python ci_recuperare.py
   (1) pe zile, 01.06–31.08: câte produse sunt în catalog; (2) un produs cerut chiar acum: se descarcă, se deschide, câți MB; (3) pentru L1c: fișierele separate ale unei scanări, ca să se poată lua numai fâșia României. Catalogul spune ce există, nu că vor rămâne: v1 se oprește la sfârșitul lui ianuarie 2027."""
import collections, datetime as dt, io, json, os, statistics as st, time, urllib.error, urllib.parse as P, urllib.request as U
import h5py, mtg
UTC = dt.timezone.utc; S = lambda *a: print("RE|", *a, flush=True); COL = {"0662": "FCI L1c, rezoluție normală", "0665": "FCI L1c, rezoluție mare", "0678": "masca norilor", "0680": "tipul norilor", "0681": "CTTH", "0683": "indici de instabilitate", "0684": "OCA", "0691": "LI, fulgere", "1121": "OLCI TCWV FR", "1122": "OLCI TCWV RR"}
def cere(u, cap=None, h={}, lung=None):
    for n in range(5):
        try:
            with U.urlopen(U.Request(u, headers={"User-Agent": mtg.UA, **h, **({"Authorization": "Bearer " + mtg.token()} if cap else {})}), timeout=180) as r: return (r.read(lung) if lung else r.read()), r.headers
        except urllib.error.HTTPError as e:
            if n == 4 or e.code in (400, 401, 403, 404): raise
        except Exception:
            if n == 4: raise
        time.sleep(4 * (n + 1))
def cate(c, a, b): j = json.loads(cere(mtg.API + "data/search-products/1.0.0/os?" + P.urlencode({"format": "json", "pi": "EO:EUM:DAT:" + c, "dtstart": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "dtend": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "si": 0, "c": 1}))[0]); return j.get("totalResults", (j.get("properties") or {}).get("totalResults"))
def main():
    Z = [dt.datetime(2026, 6, 1, tzinfo=UTC) + dt.timedelta(days=k) for k in range(92)]
    for c, nume in COL.items():
        try:
            N = {}
            for z in Z:
                try: N[str(z.date())] = cate(c, z + dt.timedelta(minutes=5), z + dt.timedelta(hours=23, minutes=55))
                except Exception as e: N[str(z.date())] = None; er = repr(e)[:80]
            v = [x for x in N.values() if x is not None]; m = st.median(v); S("=====", c, nume, "| zile citite %d din 92 | produse pe zi: min %s, median %s, max %s | zile fără nimic: %s | zile sub 95 %% din mediană:" % (len(v), min(v), m, max(v), [z for z, x in N.items() if x == 0]), {z: x for z, x in N.items() if x and x < .95 * m}, "| necitite:", [z for z, x in N.items() if x is None][:5])
            a = dt.datetime(2026, 7, 13, 8 if c[:2] == "11" else 12, tzinfo=UTC); X = mtg.cauta("EO:EUM:DAT:" + c, a, a + dt.timedelta(minutes=5 if c[0] == "0" else 60)); p = X[0]; S("   produs", p[2], "| publicat la %.1f min după observare | catalog %.1f MB" % ((p[1] - p[0]).total_seconds() / 60, float(p[3] or 0) / 1024))
            b, _ = cere(mtg.API + "data/browse/collections/%s/products/%s?format=json" % (P.quote("EO:EUM:DAT:" + c, safe=""), P.quote(p[2], safe=""))); j = json.loads(b); L = ((j.get("properties") or {}).get("links") or {}).get("sip-entries") or []; S("   fișiere în produs:", len(L), [x.get("title") for x in L][:3], "…")
            if c in ("0662", "0665"):
                q = [x for x in L if "BODY" in x.get("title", "") and x["title"].endswith(".nc")]; t0 = time.time(); r = []
                for x in q[-7:-3]:
                    try: d, h = cere(x["href"], 1); f = h5py.File(io.BytesIO(d), "r"); g = [k for k in f["data"]]; y = f["data/%s/measured" % g[0]] if g else {}; r.append((x["title"][-28:], round(len(d) / 1e6, 1), g[:16], y["start_position_row"][()] if "start_position_row" in y else None))
                    except Exception as e: r.append((x["title"][-28:], repr(e)[:120]))
                S("   fâșii descărcate separat, %.0f s:" % (time.time() - t0), r)
            else:
                t0 = time.time(); D = mtg.adu("EO:EUM:DAT:" + c, p[2]); k, d = max(D.items(), key=lambda x: len(x[1])); f = h5py.File(io.BytesIO(d), "r"); S("   descărcat %.1f MB în %.0f s;" % (sum(map(len, D.values())) / 1e6, time.time() - t0), "mărimi:", list(f)[:30])
        except Exception as e: S("=====", c, nume, "EROARE", repr(e)[:200])
    for u in ("data/browse/collections?format=json",):
        j = json.loads(cere(mtg.API + u)[0]); T = [(x.get("title", ""), P.unquote(x.get("href", "").split("/")[-1].split("?")[0])) for x in j.get("links", [])]; S("colecții", len(T), "| MTG-S1 / IRS:", [x for x in T if any(k in (x[0] + x[1]).upper() for k in ("IRS", "MTG-S", "MTS1", "SOUND"))])
if __name__ == "__main__": main()
