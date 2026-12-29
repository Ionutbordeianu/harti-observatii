"""Doar citește. Ploaia zilnică oficială ANM (coloana r, numai qc = 0) și verificarea ferestrei ei față de sumele orare EUMETNET."""
import json, urllib.request as U
from datetime import datetime, timedelta, timezone
import numpy as np
def zilnic(S, pr=lambda *a: print("ZI|", *a)):
    """{(stație, sfârșitul ferestrei, datetime UTC): mm}; fereastra se alege din date, nu se presupune"""
    for k in range(4):
        try: t = U.urlopen(U.Request("https://opendata.meteoromania.ro/data/stations/by_year/2026.csv", headers={"User-Agent": "harti-observatii"}), timeout=180).read().decode("utf-8", "replace"); break
        except Exception as x: er = x; t = None
    if t is None:
        import obs_harti as ob; t = ob.http(ob.ODP + "/data/stations/by_year/2026.csv", timeout=180).decode("utf-8", "replace")
    L = t.splitlines(); h = L[0].split(","); R = {}
    for l in L[1:]:
        a = l.split(",")
        if len(a) < len(h) or a[h.index("date")] < "2026-12-17" or ("qc" in h and a[h.index("qc")].strip() not in ("0", "")): continue
        try: v = float(a[h.index("r")])
        except ValueError: continue
        if np.isfinite(v) and v >= 0: R[a[h.index("wsi")], a[h.index("date")][:10]] = v
    pr("zile:", {d: sum(k[1] == d for k in R) for d in sorted({k[1] for k in R})})
    F = {}
    for dec in (-18, -12, 0, 6, 18, 24, 30):
        e = []
        for (s, d), v in R.items():
            z = datetime.strptime(d, "%Y-%m-%d") + timedelta(hours=dec); x = [(S.get(s) or {}).get((z - timedelta(hours=k)).strftime("%Y-%m-%dT%H")) for k in range(24)]
            if all(r and 5 <= len(r) <= 9 and r[4] is not None for r in x): e.append((sum(r[4] for r in x), v))
        e = np.array(e)
        if len(e) > 50 and (e[:, 1] > 1).sum() > 10: F[dec] = abs(e[:, 0] - e[:, 1]).mean(); pr("fereastra de 24 h care se termină la ora %+d față de 00 UTC a datei: cazuri %d, medie orară %.2f, zilnică %.2f, MAE %.3f mm, identice la 0,1 mm: %.0f%%" % (dec, len(e), e[:, 0].mean(), e[:, 1].mean(), F[dec], 100 * (abs(e[:, 0] - e[:, 1]) < .11).mean()))
    b = min(F, key=F.get); pr("fereastra aleasă:", b, "MAE %.3f" % F[b])
    return {(s, (datetime.strptime(d, "%Y-%m-%d") + timedelta(hours=b)).replace(tzinfo=timezone.utc)): v for (s, d), v in R.items()}
if __name__ == "__main__":
    zilnic(json.load(open("_stare/arhiva_orara.json")))
