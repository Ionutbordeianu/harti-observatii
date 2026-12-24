"""Corecția pe verticală (VPR): variante comparate cu pluviometrele orare ANM și pe episodul fals din 24.12.2026 (nu publică nimic)."""
import json, time, urllib.request
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import radar_galati as rg
T0 = time.time(); U = timezone.utc
j = urllib.request.urlopen("https://raw.githubusercontent.com/Ionutbordeianu/harti-observatii/gh-pages/data/stations.js", timeout=60).read().decode()
ST = json.loads(j.split("=", 1)[1].strip().rstrip(";"))
L = {c: rg._safe(rg.listing, c, default={}) for c in rg.RCODES}
av = {}
for c, f in L.items():
    for ts, pr in f.items():
        if all(q in pr for q in ("dBZ", "ZDR", "KDP", "RhoHV")): av.setdefault(ts[:12], {})[c] = ts
print("volume la ANM:", len(av), min(av), max(av))
def wet(h): p = [x for x in ST["h"].get(h.strftime("%Y-%m-%dT%H"), {}).get("pr", []) if x is not None]; return len(p) > 100 and sum(x >= .2 for x in p)
hs = [datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=U) for k in ST["h"]]
hs = sorted([h for h in hs if wet(h) and (h - timedelta(minutes=50)).strftime("%Y%m%d%H%M") in av], key=wet, reverse=True)[:9]
EP = [datetime(2026, 12, 24, h, tzinfo=U) for h in (9, 10, 11)]
VAR = {"acum": (99., True), "plafon 40": (40., True), "plafon 40, R(Z)": (40., False), "plafon 35, R(Z)": (35., False), "R(Z)": (99., False), "fără VPR": None}
lat = np.array([s[3] for s in ST["st"]]); lon = np.array([s[2] for s in ST["st"]])
ii = np.rint((lat - rg.GLAT[0, 0]) / (rg.GLAT[1, 0] - rg.GLAT[0, 0])).astype(int); jj = np.rint((lon - rg.GLON[0, 0]) / (rg.GLON[0, 1] - rg.GLON[0, 0])).astype(int)
ALL = []
for he in sorted(hs) + EP:
    if time.time() - T0 > 2700: print("timp epuizat"); break
    prof = {}; ml = {}; acc = {k: 0 for k in VAR}; n = 0; mx = {k: 0. for k in VAR}; who = None
    for k5 in range(0, 6):
        m = (he - timedelta(minutes=50 - 10 * k5)).strftime("%Y%m%d%H%M")
        if m not in av: continue
        one = lambda c: rg._safe(rg.process_radar, c, av[m][c], k5 == 0, default=None)
        with ThreadPoolExecutor(4) as ex: per = {c: r for c, r in zip(av[m], ex.map(one, av[m])) if r is not None}
        try: FL = rg.model_fl_grid(rg.ts_time(m + "0000"))
        except Exception as e: FL = None
        for c, r in per.items():
            if r.get("vobs") is not None: prof[c] = rg.vpr_update(None, r["vobs"], he)
            if r.get("ml"): ml[c] = r["ml"]
        for c, r in per.items():
            mlx, mlb, note = rg.ml_for_radar(c, r, ml.get(c), FL)
            fl = float(np.nanmedian(mlx[2])) if mlx is not None else None
            r["ml_ok"] = note.startswith("radar")
            P = rg.vpr_profile(prof.get(c), fl if fl and fl > 0 else None, r["h0"]); rg.classify(r, mlx, P, mlb)
            if k5 == 0 and c == "BAR" and P and not P.get("conv"):
                q = 10 * np.log10(np.maximum(P["P"], 1e-3)); print("  profil Bârnova", he.strftime("%d %H"), "dBZ la 0,5/1/1,5/2/3/4/5 km:", [round(float(q[int(z * 5)]), 1) for z in (.5, 1, 1.5, 2, 3, 4, 5)], "ref %.1f; izoterma 0 °C %s" % (10 * np.log10(P["ref"]), fl))
        for v, o in VAR.items():
            if o: rg.VPR_ZMAX, rg.VPR_ZDR = o; C = rg.composite(per); R = C["rate"]; NV = C["rate_nv"]; who = C["who"]
            else: R = NV
            R = np.where(C["qvalid"], R, np.nan); acc[v] = acc[v] + R / 6; mx[v] = max(mx[v], float(np.nanmax(R)))
        n += 1
    if n < 5: print(he, "prea puține volume", n); continue
    print("ORA %s: maxim orar (mm) / intensitate maximă (mm/h): " % he.strftime("%d.%m %H UTC") + "; ".join("%s %.1f / %.0f" % (v, np.nanmax(acc[v]) * 6 / n, mx[v]) for v in VAR), flush=True)
    if he in EP:
        w = (abs(rg.GLAT - 45.95) < .12) & (abs(rg.GLON - 27.95) < .15); print("   zona Târgu Bujor, maxim:", {v: round(float(np.nanmax(np.where(w, acc[v], np.nan))), 1) for v in VAR})
    pr = ST["h"].get(he.strftime("%Y-%m-%dT%H"), {}).get("pr")
    if not pr: continue
    for s, p in enumerate(pr):
        if p is None: continue
        a = [float(np.nanmean(acc[v][ii[s] - 1:ii[s] + 2, jj[s] - 1:jj[s] + 2])) * 6 / n if np.isfinite(acc[v][ii[s], jj[s]]) else np.nan for v in VAR]
        if np.isfinite(a).all(): ALL.append((rg.RCODES[who[ii[s], jj[s]]], p, a))
P = np.array([x[1] for x in ALL]); A = np.array([x[2] for x in ALL]); W = np.array([x[0] for x in ALL])
for nm, sel in [("toate", P > -1)] + [(c, W == c) for c in rg.RCODES]:
    k = sel & ((P >= .1) | (A[:, 0] >= .1))
    if k.sum() < 5: continue
    print("PLUVIOMETRE %s: %d perechi cu ploaie, suma măsurată %.1f mm" % (nm, k.sum(), P[k].sum()))
    for i, v in enumerate(VAR):
        e = A[k, i] - P[k]; print("   %-18s suma %.1f  eroare medie abs %.2f  RMSE %.2f  max radar %.1f" % (v, A[k, i].sum(), abs(e).mean(), (e ** 2).mean() ** .5, A[k, i].max()))
