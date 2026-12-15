"""Comparație prospectivă la stații. Niciun câmp public nu este modificat."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import os

import numpy as np
from scipy.ndimage import uniform_filter


def vecinatati(rate):
    """Grilă de 1 km. Media în spațiul rădăcinii limitează influența vârfurilor."""
    ok = np.isfinite(rate) & (rate >= 0)
    root = np.sqrt(np.where(ok, rate, 0).astype(float))
    def field(size):
        coverage = uniform_filter(ok.astype(float), size)
        return np.maximum(0, uniform_filter(root, size) / np.maximum(.05, coverage)) ** 2
    return field(13), field(31)


def ajustare(lead, base, small, large):
    """Două calibrări experimentale în mm/h. Masca vine de la advecția de bază."""
    if not 0 < lead <= 120:
        raise ValueError("termen în afara experimentului")
    estimate = .1 * base + .9 * (small if lead <= 10 else large)
    core = np.minimum(small, .35 * base + .65 * small)
    estimate = np.maximum(estimate, core * np.clip((small - .25) / .8, 0, 1) * .86)
    a = np.interp(estimate, [0, .06, .85, 4], [0, .1, 1, 4])
    a = np.where(estimate >= 4, estimate, a)
    # B modifică numai precipitațiile slabe, cu pragul de 0,1 la 0,05.
    b = np.where(a >= 1, a, np.interp(a, [0, .1 * .05 / .06, 1], [0, .1, 1]))
    return a, b


def total_ora(rates):
    """7 intensități la 10 minute, inclusiv ambele capete. NaN invalidează ora."""
    if len(rates) != 7:
        raise ValueError("oră incompletă")
    return ((rates[:-1] + rates[1:]) / 2).sum(axis=0) / 6


def scoruri(obs, forecasts):
    obs, forecasts = np.asarray(obs, float), np.asarray(forecasts, float)
    keep = np.isfinite(obs) & (obs >= 0) & np.isfinite(forecasts).all(axis=0)
    obs = obs[keep]
    def ratio(a, b):
        return round(a / b, 5) if b else None
    results = {}
    for name, f in zip(("actual", "A", "B"), forecasts[:, keep]):
        row = {"n": len(obs), "MAE": round(float(np.abs(obs-f).mean()), 6) if len(obs) else None}
        for threshold in (.1, 1):
            wet, pred = obs >= threshold, f >= threshold
            h, fa, miss = [int(x.sum()) for x in (wet & pred, ~wet & pred, wet & ~pred)]
            row[str(threshold)] = dict(hit=h, false=fa, miss=miss, POD=ratio(h, h+miss),
                                       FAR=ratio(fa, h+fa), CSI=ratio(h, h+fa+miss))
        results[name] = row
    return results


GALATI = "0-20000-0-15310"


def verifica(records, stations, now, station_id=None):
    groups = {}
    for key, rec in records.items():
        end = datetime.fromisoformat(rec["end"])
        if end + timedelta(hours=3) > now:
            continue
        pr = stations["h"].get(end.strftime("%Y-%m-%dT%H"), {}).get("pr")
        if not pr:
            continue
        by_id = dict(zip((s[0] for s in stations["st"]), pr))
        obs = [by_id.get(i) for i in rec["ids"]]
        values = np.array([obs] + rec["mm"], float)
        if station_id:
            if station_id not in rec["ids"]:
                continue
            values = values[:, [rec["ids"].index(station_id)]]
        groups.setdefault(rec["lead"], []).append(values)
    return {lead: scoruri(data[0], data[1:]) for lead, rows in groups.items()
            for data in [np.hstack(rows)]}


def compara(t, rate, nl, radar, now=None):
    """Reține prima prognoză disponibilă înaintea orei întregi următoare."""
    if t.minute not in (0, 30):
        return
    path = Path(radar.CACHE) / "ploaie_ab_v1.json"
    raw = (Path(radar.HERE) / "data/stations.js").read_text(encoding="utf-8")
    stations = json.loads(raw.split("=", 1)[1].strip().rstrip(";"))
    records = json.loads(path.read_text()) if path.exists() else {}
    key = t.isoformat()
    end = t.replace(minute=0) + timedelta(hours=2)
    lead = 120 - t.minute
    current = now or datetime.now(timezone.utc)
    if key not in records and t <= current < end - timedelta(hours=1):
        ids, y, x = [], [], []
        for sid, _, lon, lat, *_ in stations["st"]:
            r = radar.YN - round((lat - radar.CENTER[0]) * radar.KY)
            c = round((lon - radar.CENTER[1]) * radar.KX) - radar.XW
            if 0 <= r < rate.shape[0] and 0 <= c < rate.shape[1]:
                ids.append(sid)
                y.append(r)
                x.append(c)
        fields = vecinatati(rate)
        rates = []
        for L in range(lead-60, lead+1, 10):
            i = L // radar.NC_DT - 1
            base = nl["fc"][i][y, x]
            oy, ox = (v[y, x] for v in nl["steps"][i])
            a, b = ajustare(L, base, *(radar.bilinear(f, oy, ox) for f in fields))
            rates.append([base, a, b])
        mm = total_ora(np.asarray(rates))
        current = now or datetime.now(timezone.utc)
        if current < end - timedelta(hours=1):
            records[key] = dict(end=end.isoformat(), lead=lead, ids=ids, issued=current.isoformat(),
                                mm=np.where(np.isfinite(mm), mm, None).tolist())
    records = {k: v for k, v in records.items() if datetime.fromisoformat(k) >= current-timedelta(hours=72)}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, allow_nan=False))
    tmp.replace(path)
    scores = verifica(records, stations, current)
    print("Ploaie A/B, stații, ultimele 72 h, termene în minute", json.dumps(scores), flush=True)
    local = verifica(records, stations, current, GALATI)
    if local:
        print("Ploaie A/B, Galați", json.dumps(local), flush=True)
    if scores and os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write("### Ploaie experimentală la stații · ultimele 72 h\n\n")
            out.write("|Zonă|Min|Model|mm/oră|Perechi|Detectate|False|Ratate|POD|FAR|CSI|\n|---|---|---|---|---|---|---|---|---|---|---|\n")
            rows = [(zone, L, models) for zone, data in (("RO", scores), ("Galați", local))
                    for L, models in sorted(data.items())]
            for zone, L, models in rows:
                for model, row in models.items():
                    for th in ("0.1", "1"):
                        vals = [zone, L, model, th, row["n"], *row[th].values()]
                        out.write("|" + "|".join(str(v) if v is not None else "—" for v in vals) + "|\n")
    return scores
