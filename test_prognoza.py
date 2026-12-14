"""Banca de test a prognozei radar 0–3 h (rulează separat, în GitHub Actions, fără să atingă pagina sau starea operativă).

   1. construire (--construieste I N): compozitele ANM refăcute din volumele radar încă disponibile pe
      opendata.meteoromania.ro (~3 zile), cu lanțul de procesare din radar_galati.py (process_radar → classify →
      composite), la fiecare 10 minute plus momentele t−5 ale orelor de emisie (:00 și :30). Partea I din N.
      Diferențe față de lanțul operativ: stratul de topire doar din model (nu din volumul complet al radarului) și
      fără profil vertical (VPR) — aceleași pentru toate metodele comparate.
   2. evaluare (--evalueaza): prognozele emise la :00 și :30, comparate cu compozitele de la +10 … +180 min:
        P   persistența euleriană (ploaia rămâne pe loc)
        L   extrapolarea lagrangiană (ploaia doar se deplasează; Germann & Zawadzki 2002)
        Lg2/Lg4/Lg8  extrapolarea netezită gaussian (σ = 2 / 4 / 8 km)
        S   S-PROG (Seed 2003), nucleul prognozei actuale (fără amestecul cu modelele)
      Scoruri: FSS (Roberts & Lean 2008) la 0,1 / 0,5 / 2 mm/h și 15 / 25 / 35 dBZ, pe ferestre de 9 și 31 km
      (numărătorul și numitorul însumate pe toate cazurile), raportul de arie prognoză/observație, iar pentru
      probabilitatea lagrangiană pe vecinătate (Germann & Zawadzki 2004) scorul Brier și fiabilitatea, pe raze 0–48 km.
"""
import argparse, glob, json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import lru_cache

import numpy as np
from scipy import ndimage

import radar_galati as R

BANK = os.path.join(R.HERE, "banca_test")
LEADS = list(range(10, 181, 10))
RTH = (0.1, 0.5, 2.0)
ZTH = (15.0, 25.0, 35.0)
WIN = (9, 31)
SIGMAS = ()                      # netezirea n-a ajutat la prima rulare (13–14.12.2026)
RADII = (0, 4, 8, 16, 24, 32, 48, 64, 96)
PBINS = np.linspace(0, 1, 11)


def mkey(t):
    return t.strftime("%Y%m%d%H%M")


def available():
    with ThreadPoolExecutor(len(R.RCODES)) as ex:
        lists = dict(zip(R.RCODES, ex.map(lambda c: R._safe(R.listing, c, default={}), R.RCODES)))
    av = {}
    for code, found in lists.items():
        for ts, prods in found.items():
            if all(p in prods for p in ("dBZ", "ZDR", "KDP", "RhoHV")):
                av.setdefault(ts[:12], {})[code] = ts
    return av


def wanted(m):
    mi = int(m[10:12])
    return mi % 10 == 0 or mi % 30 == 25


def build_one(m, am):
    t = R.ts_time(m + "0000")
    per = {}
    with ThreadPoolExecutor(len(am)) as ex:
        got = list(ex.map(lambda c: (c, R._safe(R.process_radar, c, am[c], False)), list(am)))
    for c, r in got:
        if r is not None:
            per[c] = r
    if len(per) < 4:
        return None
    try:
        FL = R.model_fl_grid(t)
    except Exception:
        FL = None
    for c, r in per.items():
        mlx, mlb, _ = R.ml_for_radar(c, r, None, FL)
        R.classify(r, mlx, None, mlb)
    C = R.composite(per)
    rr = np.where(C["qvalid"] | (C["valid"] & (C["cls"] != 1)), C["rate"], np.nan).astype(np.float16)
    zz = np.where(C["valid"] & (C["cls"] != 1), np.where((C["cls"] >= 3) & np.isfinite(C["Z"]), C["Z"], R.NC_ZZERO), np.nan).astype(np.float16)
    np.savez_compressed(os.path.join(BANK, "b_%s.npz" % m), r=rr, z=zz, radars=np.array(sorted(per)), fl=np.array(FL is not None))
    return len(per)


def build(part, nparts):
    os.makedirs(BANK, exist_ok=True)
    av = available()
    ms = [m for m in sorted(av) if wanted(m) and len(av[m]) >= 4]
    mine = ms[part::nparts]
    print("momente disponibile %d (%s … %s), partea %d/%d: %d" % (len(ms), ms[0] if ms else "-", ms[-1] if ms else "-", part + 1, nparts, len(mine)), flush=True)
    t0 = time.time(); ok = 0
    for i, m in enumerate(mine):
        try:
            n = build_one(m, av[m])
            ok += n is not None
            print("%s: %s radare (%.0f s de la start)" % (m, n, time.time() - t0), flush=True)
        except Exception as e:
            print("%s: eșuat (%s)" % (m, e), flush=True)
    print("gata: %d/%d momente" % (ok, len(mine)), flush=True)


# ------------------------------------------------------------------ evaluare
@lru_cache(maxsize=48)
def load(m):
    p = os.path.join(BANK, "b_%s.npz" % m)
    if not os.path.exists(p):
        return None
    with np.load(p) as d:
        return d["r"].astype(np.float32), d["z"].astype(np.float32)


def frac(B, M, n):
    num = ndimage.uniform_filter(B.astype(np.float32), n, mode="constant")
    den = ndimage.uniform_filter(M.astype(np.float32), n, mode="constant")
    return np.where(den > 1e-6, num / np.maximum(den, 1e-6), 0.0)


def gsmooth(F, s):
    """netezire gaussiană normalizată (NaN = nevăzut, rămâne NaN)"""
    M = np.isfinite(F)
    a = ndimage.gaussian_filter(np.where(M, F, 0.0), s, mode="constant")
    b = ndimage.gaussian_filter(M.astype(np.float64), s, mode="constant")
    return np.where(M, a / np.maximum(b, 1e-6), np.nan).astype(np.float32)


class Acc:
    def __init__(self):
        self.d = {}

    def add(self, k, v):
        a = self.d.get(k)
        self.d[k] = np.asarray(v, np.float64) if a is None else a + np.asarray(v, np.float64)


def score_det(acc, name, var, F, O, L):
    M = np.isfinite(F) & np.isfinite(O)
    if M.sum() < 1000:
        return
    for th in (RTH if var == "R" else ZTH):
        bf = (F >= th) & M; bo = (O >= th) & M
        acc.add((name, var, th, "arie", L), [bf.sum(), bo.sum()])
        for n in WIN:
            pf = frac(bf, M, n); po = frac(bo, M, n)
            acc.add((name, var, th, n, L), [float((((pf - po) ** 2)[M]).sum()), float(((pf ** 2 + po ** 2)[M]).sum())])


def eval_case(m):
    """un caz de emisie: întoarce (acumulatorii, descrierea) sau None"""
    have = HAVE
    acc = Acc()
    t = R.ts_time(m + "0000")
    ks = [mkey(t - timedelta(minutes=k)) for k in (10, 5, 0)]
    if not all(k in have for k in ks):
        return None
    obs_keys = {L: mkey(t + timedelta(minutes=L)) for L in LEADS}
    if sum(k in have for k in obs_keys.values()) < 6:
        return None
    D = [load(k) for k in ks]
    Rs = [d[0] for d in D]; Zs = [d[1] for d in D]
    if (np.nan_to_num(Rs[2]) >= 0.1).sum() < 200:
        return None
    mot = R.motion_field([Rs[0], Rs[2]], 10)
    if mot is None:
        return None
    steps = R.sl_steps(mot, R.NC_STEPS)
    valid = np.isfinite(Rs[0]) & np.isfinite(Rs[1]) & np.isfinite(Rs[2])
    try:
        S, _ = R.sprog(Rs, mot, valid, steps)
    except Exception as e:
        print("%s: S-PROG eșuat (%s)" % (m, e)); S = None
    vz = valid & np.isfinite(Zs[0]) & np.isfinite(Zs[1]) & np.isfinite(Zs[2])
    Dz = [np.where(np.isfinite(z), np.where(z >= R.NC_ZTHR, z, R.NC_ZZERO), R.NC_ZZERO).astype(np.float64) for z in Zs]
    try:
        SZ, _ = R.sprog_log(Dz, mot, vz, R.NC_ZZERO, steps)
    except Exception as e:
        print("%s: S-PROG dBZ eșuat (%s)" % (m, e)); SZ = None
    R0, Z0 = Rs[2], Zs[2]
    Mv = np.isfinite(R0)
    nb = {(th, r): (frac((np.nan_to_num(R0) >= th) & Mv, Mv, 2 * r + 1) if r else ((np.nan_to_num(R0) >= th) & Mv).astype(np.float32))
          for th in RTH for r in RADII}
    n_ok = 0
    for L in LEADS:
        ok_ = obs_keys[L]
        if ok_ not in have:
            continue
        Ro, Zo = load(ok_)
        oy, ox = steps[L // R.NC_DT - 1]
        vis = R.bilinear(Mv.astype(np.float64), oy, ox) >= 0.5
        Lr = np.where(vis, R.bilinear(np.nan_to_num(R0), oy, ox), np.nan).astype(np.float32)
        Lz = np.where(vis, R.bilinear(np.where(np.isfinite(Z0), Z0, R.NC_ZZERO), oy, ox), np.nan).astype(np.float32)
        score_det(acc, "P", "R", R0, Ro, L); score_det(acc, "P", "Z", Z0, Zo, L)
        score_det(acc, "L", "R", Lr, Ro, L); score_det(acc, "L", "Z", Lz, Zo, L)
        for s in SIGMAS:
            score_det(acc, "Lg%d" % s, "R", gsmooth(Lr, s), Ro, L)
            score_det(acc, "Lg%d" % s, "Z", gsmooth(Lz, s), Zo, L)
        k = L // R.NC_DT - 1
        if S is not None:
            score_det(acc, "S", "R", S[k], Ro, L)
        if SZ is not None:
            score_det(acc, "S", "Z", SZ[k], Zo, L)
        # probabilitatea lagrangiană pe vecinătate (fracția din pătratul de latură 2r+1 în jurul originii)
        Mo = np.isfinite(Ro) & vis
        for th in RTH:
            Ob = (np.nan_to_num(Ro) >= th)[Mo].astype(np.float64)
            acc.add(("clim", th, L), [Ob.sum(), Ob.size])
            for r in RADII:
                P = np.nan_to_num(R.bilinear(nb[(th, r)], oy, ox)[Mo])
                acc.add(("brier", th, r, L), [float(((P - Ob) ** 2).sum()), Ob.size])
                idx = np.clip(np.digitize(P, PBINS[1:-1]), 0, 9)
                acc.add(("rel", th, r, L), np.stack([np.bincount(idx, minlength=10), np.bincount(idx, P, minlength=10),
                                                     np.bincount(idx, Ob, minlength=10)]))
        n_ok += 1
    case = {"m": m, "leads": n_ok, "rain_px": int((np.nan_to_num(R0) >= 0.1).sum()), "kmh": round(float(math.hypot(mot["um"], mot["vm"])), 1)}
    print("%s: %d termene verificate, %d px ≥ 0,1 mm/h, deplasare %.0f km/h" % (m, n_ok, case["rain_px"], case["kmh"]), flush=True)
    return acc.d, case


HAVE = set()


def _init(have):
    global HAVE
    HAVE = have
    R.NC_STEPS = max(LEADS) // R.NC_DT


def evaluate():
    files = sorted(glob.glob(os.path.join(BANK, "b_*.npz")))
    have = {os.path.basename(f)[2:14] for f in files}
    print("compozite în bancă: %d" % len(have), flush=True)
    issues = [m for m in sorted(have) if int(m[10:12]) % 30 == 0]
    acc = Acc(); cases = []
    import multiprocessing as mp
    with mp.get_context("fork").Pool(max(1, os.cpu_count() or 1), initializer=_init, initargs=(have,)) as pool:
        for res in pool.imap(eval_case, issues):
            if res is None:
                continue
            d, case = res
            for k, v in d.items():
                acc.add(k, v)
            cases.append(case)
    cases.sort(key=lambda c: c["m"])
    return acc, cases


def report(acc, cases):
    D = acc.d
    meths = ["P", "L"] + ["Lg%d" % s for s in SIGMAS] + ["S"]
    out = {"cazuri": cases, "metode": meths, "fss": {}, "arie": {}, "brier": {}, "fiabilitate": {}}
    md = ["# Banca de test: prognoza radar 0–3 h", "",
          "Cazuri (emisii la :00 și :30 cu precipitații): **%d**, de la %s la %s UTC." % (len(cases), cases[0]["m"] if cases else "-", cases[-1]["m"] if cases else "-"), ""]
    f2 = lambda x: "–" if x is None else ("%.3f" % x)
    for var, ths in (("R", RTH), ("Z", ZTH)):
        for th in ths:
            for n in WIN:
                lab = ("%g mm/h" % th) if var == "R" else ("%g dBZ" % th)
                md += ["## FSS %s ≥ %s, fereastra %d km" % ("intensitate" if var == "R" else "reflectivitate", lab, n), "",
                       "| termen | " + " | ".join(meths) + " | cea mai bună |", "|" + "---|" * (len(meths) + 2)]
                for L in LEADS:
                    vals = {}
                    for me in meths:
                        a = D.get((me, var, th, n, L))
                        vals[me] = None if a is None or a[1] <= 0 else float(1 - a[0] / a[1])
                        out["fss"]["%s|%s|%g|%d|%d" % (me, var, th, n, L)] = vals[me]
                    best = max((v, k) for k, v in vals.items() if v is not None)[1] if any(v is not None for v in vals.values()) else "–"
                    md.append("| +%d | " % L + " | ".join(f2(vals[me]) for me in meths) + " | %s |" % best)
                md.append("")
            md += ["### Aria prognozată / observată, %s" % (("%g mm/h" % th) if var == "R" else ("%g dBZ" % th)), "",
                   "| termen | " + " | ".join(meths) + " |", "|" + "---|" * (len(meths) + 1)]
            for L in LEADS:
                row = []
                for me in meths:
                    a = D.get((me, var, th, "arie", L))
                    v = None if a is None or a[1] <= 0 else float(a[0] / a[1])
                    out["arie"]["%s|%s|%g|%d" % (me, var, th, L)] = v
                    row.append("–" if v is None else "%.2f" % v)
                md.append("| +%d | " % L + " | ".join(row) + " |")
            md.append("")
    for th in RTH:
        md += ["## Probabilitatea ≥ %g mm/h: scorul Brier (mai mic = mai bun) pe raza vecinătății" % th, "",
               "| termen | climatologie | " + " | ".join("r=%d km" % r for r in RADII) + " | raza cea mai bună |", "|" + "---|" * (len(RADII) + 3)]
        for L in LEADS:
            c = D.get(("clim", th, L))
            if c is None or c[1] <= 0:
                continue
            o = c[0] / c[1]; bsc = o * (1 - o)
            bs = {}
            for r in RADII:
                a = D.get(("brier", th, r, L))
                bs[r] = None if a is None or a[1] <= 0 else float(a[0] / a[1])
                out["brier"]["%g|%d|%d" % (th, r, L)] = bs[r]
            out["brier"]["%g|clim|%d" % (th, L)] = bsc
            best = min((v, r) for r, v in bs.items() if v is not None)[1]
            md.append("| +%d | %.4f | " % (L, bsc) + " | ".join("–" if bs[r] is None else "%.4f" % bs[r] for r in RADII) + " | %d km |" % best)
            for r in {best, getattr(R, "NL_RADIUS", {}).get(L, best)}:
                rl = D.get(("rel", th, r, L))
                if rl is not None:
                    out["fiabilitate"]["%g|%d|%d" % (th, r, L)] = rl.tolist()
        md.append("")
        # fiabilitatea cu raza folosită pe pagină: probabilitatea prognozată medie vs frecvența observată, pe clase
        md += ["### Fiabilitatea probabilității ≥ %g mm/h (raza de pe pagină)" % th, "",
               "| termen | raza | " + " | ".join("%d–%d %%" % (10 * k, 10 * k + 10) for k in range(10)) + " |", "|" + "---|" * 12]
        for L in (10, 30, 60, 120, 180):
            r = getattr(R, "NL_RADIUS", {}).get(L)
            rl = D.get(("rel", th, r, L)) if r is not None else None
            if rl is None:
                continue
            cells = []
            for k in range(10):
                n_, sp, so = rl[0][k], rl[1][k], rl[2][k]
                cells.append("–" if n_ < 200 else "%.0f→%.0f%% (%d)" % (100 * sp / n_, 100 * so / n_, n_))
            md.append("| +%d | %d km | " % (L, r) + " | ".join(cells) + " |")
        md.append("")
    return out, md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--construieste", nargs=2, type=int)
    ap.add_argument("--evalueaza", action="store_true")
    a = ap.parse_args()
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    if a.construieste:
        build(*a.construieste)
    if a.evalueaza:
        acc, cases = evaluate()
        out, md = report(acc, cases)
        json.dump(out, open(os.path.join(BANK, "rezultat.json"), "w"), ensure_ascii=False)
        txt = "\n".join(md)
        p = os.environ.get("GITHUB_STEP_SUMMARY")
        if p:
            open(p, "a", encoding="utf-8").write(txt + "\n")
        print(txt)


if __name__ == "__main__":
    main()
