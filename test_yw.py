"""Verificarea corecției intensității cu pluviometrele (ca RADOLAN YW) pe banca de test: factorul doar al ultimei ore
   (ca acum) față de media ultimelor 2–3 ore. Rulează separat, în GitHub Actions; nu publică nimic.

   Date: compozitele de 10 minute din banca de test (test_prognoza.py, intensitatea radar fără corecție) → cumulul
   radar orar (media celor 6 imagini ale orei × 1 h, cel puțin 5 imagini); pluviometrele orare din arhiva_orara.json.
   Factorul unei ore: ca yw_factor() din radar_galati.py (log((G+0,1)/(R+0,1)) la stațiile cu precipitații, IDW pe
   80 km pe grila de 8 km, limitat la 0,1…1, factorul mediu în rest).
   Variante aplicate orei T (verificată la stațiile ei, cu perechile cu precipitații, G > 0,1 sau R > 0,1 mm):
     fără   fără corecție
     L1     factorul orei T−1              (pe pagină după ce sosesc pluviometrele orei, ~:15–:40)
     L2     factorul orei T−2              (pe pagină înainte să sosească pluviometrele orei T−1)
     M2     media geometrică T−1, T−2
     M3     media geometrică T−1, T−2, T−3
   Scoruri: eroarea medie absolută (mm/h), raportul sumelor radar/pluviometre, și „saltul” factorului folosit de la o
   oră la alta (media |log F(T) − log F(T−1)| pe punctele cu precipitații; 0,69 = dublare).
"""
import glob, json, math, os, sys
from datetime import datetime, timedelta, timezone

import numpy as np

import radar_galati as R

BANK = os.path.join(R.HERE, "banca_test")


def hour_acc():
    """{oră (AAAALLZZHH, încheiată la HH): cumulul radar orar (mm)} din imaginile de 10 minute ale băncii"""
    files = sorted(glob.glob(os.path.join(BANK, "b_*.npz")))
    by = {}
    for f in files:
        m = os.path.basename(f)[2:14]
        if int(m[10:12]) % 10:
            continue
        t = datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        he = t if t.minute == 0 else (t.replace(minute=0) + timedelta(hours=1))
        by.setdefault(he.strftime("%Y%m%d%H"), []).append(f)
    out = {}
    for k, fs in by.items():
        if len(fs) < 5:
            continue
        S = None; N = None
        for f in fs:
            with np.load(f) as d:
                r = d["r"].astype(np.float32)
            ok = np.isfinite(r)
            S = np.where(ok, r, 0.0) if S is None else S + np.where(ok, r, 0.0)
            N = ok.astype(np.int16) if N is None else N + ok
        out[k] = np.where(N >= 5, S / np.maximum(N, 1), np.nan).astype(np.float32)
    return out


def stations():
    st = json.loads(open(os.path.join(R.HERE, "data", "stations.js"), encoding="utf-8").read().split("=", 1)[1].rstrip().rstrip(";"))["st"]
    lon = np.array([s[2] for s in st], float); lat = np.array([s[3] for s in st], float)
    rr = np.array([int(np.argmin(np.abs(R.GLAT[:, 0] - la))) for la in lat]); cc = np.array([int(np.argmin(np.abs(R.GLON[0, :] - lo))) for lo in lon])
    return st, lon, lat, rr, cc, R.in_zone(lat, lon)


def gauges(store, st, k):
    k2 = "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:10])
    return np.array([(store.get(s[0], {}).get(k2) or [None] * 6)[4] if len(store.get(s[0], {}).get(k2) or []) > 4 else None for s in st], dtype=float)


def factor_log(A, G, lon, lat, rr, cc, ins):
    """log F pe grila completă, ca yw_factor(); None dacă ora nu are destule stații"""
    Rv = A[rr, cc].astype(np.float64)
    ok = ins & np.isfinite(G) & np.isfinite(Rv)
    wet = ok & ((Rv > 0.1) | (G > 0.1))
    if ok.sum() < 12 or wet.sum() < 3:
        return None
    mfb = min(max((G[wet].sum() + 0.1) / (Rv[wet].sum() + 0.1), 0.1), R.YW_MAX)
    fl = np.log((G[wet] + 0.1) / (Rv[wet] + 0.1)); lo_, la_ = lon[wet], lat[wet]
    S = 8
    gy = np.arange(0, R.GH, S); gx = np.arange(0, R.GW, S)
    Lo = R.GLON[np.ix_(gy, gx)]; La = R.GLAT[np.ix_(gy, gx)]
    d = np.hypot((Lo[..., None] - lo_) * R.KX, (La[..., None] - la_) * R.KY)
    w = np.where(d < 80.0, 1.0 / np.maximum(d, 3.0) ** 2, 0.0)
    sw = w.sum(-1)
    f = np.where(sw > 0, (w * fl).sum(-1) / np.maximum(sw, 1e-12), math.log(mfb))
    f = np.clip(f, math.log(0.1), math.log(R.YW_MAX))
    ry = np.arange(R.GH) / S; rx = np.arange(R.GW) / S
    return R.bilinear(f, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True).astype(np.float32), int(wet.sum())


def main():
    store = json.load(open(os.path.join(R.HERE, "arhiva_orara.json"), encoding="utf-8"))
    st, lon, lat, rr, cc, ins = stations()
    A = hour_acc()
    hours = sorted(A)
    print("ore radar în bancă: %d (%s … %s)" % (len(hours), hours[0] if hours else "-", hours[-1] if hours else "-"), flush=True)
    G = {k: gauges(store, st, k) for k in hours}
    LF = {}
    for k in hours:
        r = factor_log(A[k], G[k], lon, lat, rr, cc, ins)
        if r is not None:
            LF[k] = r[0]
    print("ore cu factor: %d" % len(LF), flush=True)
    prev = lambda k, n: (datetime.strptime(k, "%Y%m%d%H") - timedelta(hours=n)).strftime("%Y%m%d%H")
    V = ("fără", "L1", "L2", "M2", "M3")
    acc = {v: [0.0, 0, 0.0, 0.0] for v in V}             # Σ|R−G|, n, ΣR, ΣG
    jump = {v: [0.0, 0] for v in V}
    used_prev = {}
    nh = 0
    for k in hours:
        need = [prev(k, n) for n in (1, 2, 3)]
        if not all(x in LF for x in need):
            continue
        Gk = G[k]
        if (np.isfinite(Gk) & ins).sum() < 12:
            continue
        lf = {"fără": None, "L1": LF[need[0]], "L2": LF[need[1]], "M2": (LF[need[0]] + LF[need[1]]) / 2,
              "M3": (LF[need[0]] + LF[need[1]] + LF[need[2]]) / 3}
        rain = np.nan_to_num(A[k]) > 0.1
        for v in V:
            Ak = A[k] if lf[v] is None else A[k] * np.exp(lf[v])
            Rv = Ak[rr, cc].astype(np.float64)
            ok = ins & np.isfinite(Gk) & np.isfinite(Rv) & ((Rv > 0.1) | (Gk > 0.1))
            acc[v][0] += float(np.abs(Rv[ok] - Gk[ok]).sum()); acc[v][1] += int(ok.sum())
            acc[v][2] += float(Rv[ok].sum()); acc[v][3] += float(Gk[ok].sum())
            if lf[v] is not None and v in used_prev and used_prev[v][0] == prev(k, 1) and rain.any():
                jump[v][0] += float(np.abs(lf[v] - used_prev[v][1])[rain].mean()); jump[v][1] += 1
            if lf[v] is not None:
                used_prev[v] = (k, lf[v])
        nh += 1
    md = ["# Corecția cu pluviometrele: ultima oră față de media pe 2–3 ore", "",
          "Ore verificate: **%d** (cumulul radar din banca de test, pluviometrele ANM din arhiva orară)." % nh, "",
          "| varianta | eroare medie absolută (mm/h) | perechi | radar / pluviometre | saltul factorului de la o oră la alta |", "|---|---|---|---|---|"]
    out = {}
    for v in V:
        a = acc[v]; j = jump[v]
        mae = a[0] / a[1] if a[1] else None; bias = a[2] / a[3] if a[3] else None; jm = j[0] / j[1] if j[1] else None
        out[v] = {"mae": mae, "n": a[1], "bias": bias, "salt": jm, "ore_salt": j[1]}
        md.append("| %s | %s | %d | %s | %s |" % (v, "–" if mae is None else "%.3f" % mae, a[1], "–" if bias is None else "%.2f" % bias,
                                                  "–" if jm is None else "%.3f (×%.2f, %d ore)" % (jm, math.exp(jm), j[1])))
    txt = "\n".join(md)
    print(txt)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        open(p, "a", encoding="utf-8").write(txt + "\n")
    json.dump(out, open("rezultat_yw.json", "w"), ensure_ascii=False)


if __name__ == "__main__":
    main()
