"""Verificarea corecției (a doua versiune, 14.12.2026: același set de perechi pentru toate variantele; metode noi)
    intensității cu pluviometrele (ca RADOLAN YW) pe banca de test: factorul doar al ultimei ore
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


def gauges(store, st, k, idx=4):
    """valorile orei k la stații: idx 4 = precipitațiile (mm), idx 2 = temperatura (°C)"""
    k2 = "%s-%s-%sT%s" % (k[:4], k[4:6], k[6:8], k[8:10])
    return np.array([(store.get(s[0], {}).get(k2) or [None] * 6)[idx] if len(store.get(s[0], {}).get(k2) or []) > idx else None for s in st], dtype=float)


def _grid_idw(vals_list, lo_, la_):
    """mediile ponderate IDW (80 km, 1/d², grila de 8 km) ale mai multor serii de valori la stații → grila completă"""
    S = 8
    gy = np.arange(0, R.GH, S); gx = np.arange(0, R.GW, S)
    Lo = R.GLON[np.ix_(gy, gx)]; La = R.GLAT[np.ix_(gy, gx)]
    d = np.hypot((Lo[..., None] - lo_) * R.KX, (La[..., None] - la_) * R.KY)
    w = np.where(d < 80.0, 1.0 / np.maximum(d, 3.0) ** 2, 0.0)
    sw = w.sum(-1)
    ry = np.arange(R.GH) / S; rx = np.arange(R.GW) / S
    up = lambda f: R.bilinear(f, ry[:, None] + 0 * rx[None, :], rx[None, :] + 0 * ry[:, None], edge=True)
    return [up(np.where(sw > 0, (w * v).sum(-1) / np.maximum(sw, 1e-12), np.nan)) for v in vals_list], up(sw)


def factors(A, G, lon, lat, rr, cc, ins, T=None, only=None):
    """log F pe grila completă pentru fiecare metodă de estimare a factorului unei ore (None dacă ora nu are stații):
       log   media IDW a log((G+0,1)/(R+0,1)) la stațiile cu precipitații (metoda de acum, yw_factor)
       sume  raportul sumelor IDW: log((Σw·G + 0,1)/(Σw·R + 0,1)) (factor local ca raport de cantități)
       glob  raportul sumelor pe toate stațiile cu precipitații (un singur factor, MFB)"""
    Rv = A[rr, cc].astype(np.float64)
    ok = ins & np.isfinite(G) & np.isfinite(Rv)
    if only is not None:
        ok = ok & only
    wet = ok & ((Rv > 0.1) | (G > 0.1))
    if ok.sum() < (12 if only is None else 6) or wet.sum() < 3:
        return None
    lo_, la_ = lon[wet], lat[wet]
    (fl, gs, rs), sw = _grid_idw([np.log((G[wet] + 0.1) / (Rv[wet] + 0.1)), G[wet], Rv[wet]], lo_, la_)
    mfb = math.log((G[wet].sum() + 0.1) / (Rv[wet].sum() + 0.1))
    fl = np.where(np.isfinite(fl), fl, mfb)
    fs = np.where(np.isfinite(gs) & np.isfinite(rs), np.log((gs + 0.1) / (rs + 0.1)), mfb)
    out = {"log": fl.astype(np.float32), "sume": fs.astype(np.float32), "glob": np.full(fl.shape, mfb, np.float32)}
    # doar perechile cu precipitații la ambele (≥ 0,1 mm): eroarea de cantitate, fără ecourile pe care pluviometrul nu
    # le prinde (ninsoare, virga); și varianta doar cu ploaie la stație (T ≥ 2 °C). Sub 3 perechi: fără corecție.
    for key, extra in (("ambele", np.ones(G.shape, bool)), ("ploaie", np.isfinite(T) & (T >= 2.0) if T is not None else np.zeros(G.shape, bool))):
        both = ok & (Rv >= 0.1) & (G >= 0.1) & extra
        if both.sum() >= 3:
            (g2, r2), _ = _grid_idw([G[both], Rv[both]], lon[both], lat[both])
            mb = math.log(G[both].sum() / Rv[both].sum())
            out[key] = np.where(np.isfinite(g2) & np.isfinite(r2) & (r2 > 0), np.log(np.maximum(g2, 1e-6) / np.maximum(r2, 1e-6)), mb).astype(np.float32)
        else:
            out[key] = np.zeros(fl.shape, np.float32)
    return out


def main():
    store = json.load(open(os.path.join(R.HERE, "arhiva_orara.json"), encoding="utf-8"))
    st, lon, lat, rr, cc, ins = stations()
    A = hour_acc()
    hours = sorted(A)
    print("ore radar în bancă: %d (%s … %s)" % (len(hours), hours[0] if hours else "-", hours[-1] if hours else "-"), flush=True)
    G = {k: gauges(store, st, k) for k in hours}
    TT = {k: gauges(store, st, k, 2) for k in hours}
    LF = {}
    for k in hours:
        r = factors(A[k], G[k], lon, lat, rr, cc, ins, TT[k])
        if r is not None:
            LF[k] = r
            # faza: factorul doar din stațiile fără ninsoare (T ≥ 0 °C); fără astfel de stații: fără corecție
            rf = factors(A[k], G[k], lon, lat, rr, cc, ins, TT[k], np.isfinite(TT[k]) & (TT[k] >= 0.0))
            for m_ in ("log", "sume"):
                LF[k]["faza_" + m_] = rf[m_] if rf is not None else np.zeros_like(r["log"])
    print("ore cu factor: %d" % len(LF), flush=True)
    prev = lambda k, n: (datetime.strptime(k, "%Y%m%d%H") - timedelta(hours=n)).strftime("%Y%m%d%H")
    LMIN, L1MAX, L3MAX = math.log(0.1), 0.0, math.log(3.0)
    # variantele: (metoda, orele mediate, limita de sus a factorului)
    V = {"fără": None,
         "acum: log, 1 oră, ≤1": ("log", 1, L1MAX), "log, 3 ore, ≤1 (pe site)": ("log", 3, L1MAX),
         "log, 3 ore, ≤3": ("log", 3, L3MAX),
         "sume, 1 oră, ≤3": ("sume", 1, L3MAX), "sume, 3 ore, ≤1": ("sume", 3, L1MAX), "sume, 3 ore, ≤3": ("sume", 3, L3MAX),
         "glob, 3 ore, ≤3": ("glob", 3, L3MAX),
         "ambele, 3 ore, 0,3–3": ("ambele", 3, L3MAX), "ploaie (T ≥ 2 °C), 3 ore, 0,3–3": ("ploaie", 3, L3MAX),
         "fază: log, 3 ore, ≤1, nu pe ninsoare": ("faza_log", 3, L1MAX), "fază: sume, 3 ore, ≤1, nu pe ninsoare": ("faza_sume", 3, L1MAX)}
    LMIN3 = math.log(0.3)
    TCL = [(2.0, 99.0, "ploaie (T ≥ 2 °C)"), (0.0, 2.0, "lapoviță (0–2 °C)"), (-99.0, 0.0, "ninsoare (T < 0 °C)")]
    BINS = [(0.0, 0.1, "pluviometru < 0,1"), (0.1, 1.0, "0,1–1"), (1.0, 3.0, "1–3"), (3.0, 1e9, "≥ 3 mm/h")]
    acc = {v: {"ae": 0.0, "se": 0.0, "n": 0, "r": 0.0, "g": 0.0, "b": [[0.0, 0.0, 0] for _ in BINS],
               "t": [[0.0, 0.0, 0.0, 0] for _ in TCL]} for v in V}
    jump = {v: [0.0, 0] for v in V}
    used_prev = {}
    nh = 0
    for k in hours:
        need = [prev(k, n) for n in (1, 2, 3)]
        if not all(x in LF for x in need):
            continue
        Gk = G[k]
        Rraw = A[k][rr, cc].astype(np.float64)
        # setul de perechi e același pentru toate variantele: pluviometrul sau radarul NECORECTAT au precipitații
        ok = ins & np.isfinite(Gk) & np.isfinite(Rraw) & ((Rraw > 0.1) | (Gk > 0.1))
        if ok.sum() < 5:
            continue
        rain = np.nan_to_num(A[k]) > 0.1
        for v, cfg in V.items():
            if cfg is None:
                lf = None; Rv = Rraw
            else:
                meth, nhr, hi = cfg
                lf = np.mean([LF[need[i]][meth] for i in range(nhr)], 0)
                lf = np.clip(lf, LMIN3 if meth in ("ambele", "ploaie") else LMIN, hi)
                Rv = Rraw * np.exp(lf[rr, cc])
                if meth.startswith("faza_"):              # pe ninsoare (T < 0 °C la stație, în ora verificată): fără corecție
                    Tk_ = TT[k]
                    Rv = np.where(np.isfinite(Tk_) & (Tk_ < 0.0), Rraw, Rv)
            a = acc[v]
            e = Rv[ok] - Gk[ok]
            a["ae"] += float(np.abs(e).sum()); a["se"] += float((e ** 2).sum()); a["n"] += int(ok.sum())
            a["r"] += float(Rv[ok].sum()); a["g"] += float(Gk[ok].sum())
            Tk = TT[k]
            for ti, (lo_, hi_, _) in enumerate(TCL):
                m = ok & np.isfinite(Tk) & (Tk >= lo_) & (Tk < hi_)
                a["t"][ti][0] += float(np.abs(Rv[m] - Gk[m]).sum()); a["t"][ti][1] += float(Rv[m].sum()); a["t"][ti][2] += float(Gk[m].sum()); a["t"][ti][3] += int(m.sum())
            for bi, (lo_, hi_, _) in enumerate(BINS):
                m = ok & (Gk >= lo_) & (Gk < hi_)
                a["b"][bi][0] += float(Rv[m].sum()); a["b"][bi][1] += float(Gk[m].sum()); a["b"][bi][2] += int(m.sum())
            if lf is not None and v in used_prev and used_prev[v][0] == prev(k, 1) and rain.any():
                jump[v][0] += float(np.abs(lf - used_prev[v][1])[rain].mean()); jump[v][1] += 1
            if lf is not None:
                used_prev[v] = (k, lf)
        nh += 1
    n0 = acc["fără"]["n"]
    md = ["# Corecția cu pluviometrele: variante, pe același set de perechi", "",
          "Ore verificate: **%d**; perechi stație–oră: **%d** (pluviometrul sau radarul necorectat ≥ 0,1 mm), aceleași pentru toate variantele." % (nh, n0), "",
          "| varianta | eroare medie absolută (mm/h) | RMSE (mm/h) | radar / pluviometre (sume) | saltul factorului |", "|---|---|---|---|---|"]
    out = {}
    for v in V:
        a = acc[v]; j = jump[v]
        mae = a["ae"] / a["n"]; rmse = math.sqrt(a["se"] / a["n"]); bias = a["r"] / a["g"] if a["g"] else float("nan")
        jm = j[0] / j[1] if j[1] else None
        out[v] = {"mae": mae, "rmse": rmse, "bias": bias, "salt": jm, "n": a["n"],
                  "pe_clase": [[b[0], b[1], b[2]] for b in a["b"]]}
        md.append("| %s | %.3f | %.3f | %.2f | %s |" % (v, mae, rmse, bias, "–" if jm is None else "×%.2f" % math.exp(jm)))
    md += ["", "## Pe clase de intensitate la pluviometru: suma radarului / suma pluviometrelor (în clasa < 0,1: radarul mediu, mm/h)", "",
           "| varianta | " + " | ".join("%s (%d perechi)" % (b[2], acc["fără"]["b"][i][2]) for i, b in enumerate(BINS)) + " |", "|" + "---|" * (len(BINS) + 1)]
    for v in V:
        cells = []
        for i, b in enumerate(acc[v]["b"]):
            if i == 0:
                cells.append("%.3f" % (b[0] / b[2]) if b[2] else "–")
            else:
                cells.append("%.2f" % (b[0] / b[1]) if b[1] else "–")
        md.append("| %s | " % v + " | ".join(cells) + " |")
    md += ["", "## După temperatura la stație: eroarea medie absolută (mm/h) · suma radarului / suma pluviometrelor", "",
           "| varianta | " + " | ".join("%s (%d perechi)" % (c[2], acc["fără"]["t"][i][3]) for i, c in enumerate(TCL)) + " |", "|" + "---|" * (len(TCL) + 1)]
    for v in V:
        md.append("| %s | " % v + " | ".join(("%.3f · %.2f" % (t[0] / t[3], t[1] / t[2]) if t[3] and t[2] else "–") for t in acc[v]["t"]) + " |")
    txt = "\n".join(md)
    print(txt)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        open(p, "a", encoding="utf-8").write(txt + "\n")
    json.dump(out, open("rezultat_yw.json", "w"), ensure_ascii=False)


if __name__ == "__main__":
    main()
