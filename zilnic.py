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
    # Data D = 06 UTC D – 06 UTC D+1 (verificat și în obs_harti.py). Aici se compară, pe aceleași stații și zile, cu ziua 00–24 UTC și cu 06–06 UTC care se termină în D
    e = []
    for (s, d), v in R.items():
        z = datetime.strptime(d, "%Y-%m-%d"); x = [(S.get(s) or {}).get((z + timedelta(hours=k)).strftime("%Y-%m-%dT%H")) for k in range(-17, 31)]; x = np.array([r[4] if r and 5 <= len(r) <= 9 and r[4] is not None else np.nan for r in x], float)
        if np.isfinite(x).all(): e.append((v, x[24:].sum(), x[18:42].sum(), x[:24].sum()))
    e = np.array(e); u = e[(e > .05).any(1)] if len(e) else e
    if len(u): pr("cazuri cu ploaie în cel puțin o fereastră: %d; MAE față de totalul zilnic: 06–06 după dată %.2f, 00–24 %.2f, 06–06 înainte de dată %.2f mm; zilnic %.2f, orar %.2f / %.2f / %.2f" % (len(u), *[abs(u[:, 0] - u[:, k]).mean() for k in (1, 2, 3)], *u.mean(0)))
    b = 30
    return {(s, (datetime.strptime(d, "%Y-%m-%d") + timedelta(hours=b)).replace(tzinfo=timezone.utc)): v for (s, d), v in R.items()}
if __name__ == "__main__":
    zilnic(json.load(open("_stare/arhiva_orara.json")))
