"""REFERINȚĂ APROXIMATIVĂ, vara 2026: compozite de 5 min din volumele ANM arhivate (openradar-archive), numai DBZH (C) sau DBZH + VRADH (B). NUMAI calibrare și dezvoltare (decizia 8200259908); nu este producția și nu se compară cu ea.
   python vara_referinta.py YYYY-MM-DD IESIRE   (ziua pluviometrică: z 06 … z+1 06 UTC, cu o oră de încălzire)
   Motorul radar_galati.py este importat neschimbat; adaptările, toate aici: (1) cititorul arhivei; (2) ZDR, KDP, RhoHV lipsesc, NU se înlocuiesc; (3) izoterma 0 °C din arhiva ICON-EU, la cele 7 radare, fiindcă motorul are numai rulările de azi;
   (4) fără stațiile de azi la tipul precipitației; (5) hărțile de ecouri fixe pornesc goale, nu din iarnă. Un cadru sau un radar lipsă rămâne lipsă."""
import csv, datetime as dt, io, json, os, re, sys, time, urllib.parse as P, urllib.request as U, xml.etree.ElementTree as X
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import ablatie_radar as ab
UTC = dt.timezone.utc; S = lambda *a: print("VR|", *a, flush=True); H1, D5, K = ab.H1, ab.D5, ab.K; OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"; COD = {"robar": "BAR", "romed": "MED", "robuc": "BUC", "robob": "BOB", "rocra": "CRA", "roora": "ORA", "rotim": "TIM"}; MAR = {"DBZH": "dBZ", "VRADH": "V"}; B_ = "https://opendata.geo.meteoromania.ro/data/stations/"


def ia(u, n=5):
    for k in range(n):
        try:
            with U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=120) as r: return r.read()
        except Exception:
            if k == n - 1: raise
            time.sleep(3 * (k + 1))


def lista(z, r):
    K_, tok = [], None
    while True:
        b = X.fromstring(ia(OP + "?list-type=2&max-keys=1000&prefix=" + P.quote("%s/RO/%s/PVOL/" % (z.strftime("%Y/%m/%d"), r)) + ("&continuation-token=" + P.quote(tok, safe="") if tok else ""))); n = b.tag[:b.tag.index("}") + 1]; K_ += [P.unquote(c.find(n + "Key").text) for c in b.iter(n + "Contents")]; t = b.find(n + "NextContinuationToken"); tok = t.text if t is not None else None
        if not tok: return K_


def descarca(z, d):
    t0 = dt.datetime(z.year, z.month, z.day, 5, tzinfo=UTC); C = [t0 + k * D5 for k in range(25 * 12 + 1)]; V = set(map(K, C)); F = []
    for r, c in COD.items():
        for q in (z, z + dt.timedelta(days=1)):
            for k in lista(q, r):
                m = re.search(r"@(\d{8})T(\d{4})@.*@(\w+)\.h5$", k)
                if m and m[3] in MAR and m[1] + m[2] in V: F.append((k, "%s_%s0000%s.hdf" % (c, m[1] + m[2], MAR[m[3]])))
    os.makedirs(d, exist_ok=True)
    def adu(x): b = ia(OP + P.quote(x[0])); open(d + "/" + x[1], "wb").write(b); return len(b)
    with ThreadPoolExecutor(12) as ex: N = list(ex.map(adu, F))
    S(z, "fișiere", len(N), "GB %.2f" % (sum(N) / 1e9), "| cadre", len(C)); return C


def izoterma(z, rg):
    """{oră: câmp pe grila de 1 km}: media ponderată cu distanța a înălțimii izotermei 0 °C la cele 7 radare; None dacă arhiva nu răspunde"""
    p = [rg.RADAR_POS[c] for c in rg.RCODES]; j = json.loads(ia("https://historical-forecast-api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&start_date=%s&end_date=%s&hourly=freezing_level_height&models=icon_eu&timezone=GMT" % (",".join("%.3f" % x[0] for x in p), ",".join("%.3f" % x[1] for x in p), z, z + dt.timedelta(days=1)))); w = np.stack([1 / np.maximum(np.hypot((rg.GLAT - a) * 110.57, (rg.GLON - o) * 78.), 20.) ** 2 for a, o, _ in p]); w /= w.sum(0); O = {}
    for n, t in enumerate(j[0]["hourly"]["time"]):
        v = [q["hourly"]["freezing_level_height"][n] for q in j]
        if all(x is not None for x in v): O[t.replace("-", "").replace("T", "")[:10]] = np.tensordot(np.array(v, np.float32), w, 1).astype(np.float32)
    S("izoterma 0 °C, ore", len(O), "| la radare, 12 UTC:", dict(zip(rg.RCODES, [round(q["hourly"]["freezing_level_height"][12]) for q in j]))); return O


def compozite(var, z, ies, C, FLH):
    import logging; logging.basicConfig(level=logging.ERROR); os.environ["RADAR_LOCAL"] = os.path.abspath(ies + "/nativ"); import radar_galati as rg; c0 = rg.read_volume; rg.met_points = lambda *a: None
    def read_volume(code, ts, prod, names):
        if prod not in ab.VAR[var]: raise FileNotFoundError("mărime absentă: " + prod)
        return c0(code, ts, prod, names)
    rg.read_volume = read_volume; L = {c: {ts[:12]: ts for ts, p in rg.listing(c).items() if "dBZ" in p} for c in rg.RCODES}; R, CL, QV, Z, KM, NR = [], [], [], [], [], []; t9 = time.time(); er = 0
    for n, t in enumerate(C):
        m = K(t); per = {}
        def unu(c):
            try: return c, rg.process_radar(c, L[c][m], False)
            except Exception as e: return c, e
        with ThreadPoolExecutor(4) as ex: got = list(ex.map(unu, [c for c in rg.RCODES if m in L[c]]))
        for c, r in got:
            if isinstance(r, Exception): er += 1; er <= 3 and S(var, m, c, "necitit:", repr(r)[:140])
            else: per[c] = r
        if not per: S(var, m, "fără niciun radar: cadru lipsă"); continue
        FL = FLH.get(m[:10])
        for c, r in per.items(): mlx, mlb, _ = rg.ml_for_radar(c, r, None, FL); rg.classify(r, mlx, None, mlb)
        X_ = rg.composite(per); rg.save_comp(m, X_); q = rg.load_comp(m)[rg.PSL]; z_ = X_["Z"][rg.PSL]; KM.append(m); NR.append(len(per)); R.append(np.where(np.isfinite(q), np.round(np.clip(q, 0, 600) * 100), 65535).astype(np.uint16)); CL.append(X_["cls"][rg.PSL]); QV.append(np.packbits(X_["qvalid"][rg.PSL])); Z.append(np.where(np.isfinite(z_), np.clip(np.round(z_ * 2) + 40, 1, 254), 0).astype(np.uint8))
    np.savez_compressed("%s/r_%s_%s.npz" % (ies, var, z), cadre=np.array(KM), radare=np.array(NR), rate=np.array(R), cls=np.array(CL), qv=np.array(QV), z=np.array(Z)); S(var, z, "cadre", len(KM), "din", len(C), "| radare pe cadru, medie %.2f" % np.mean(NR), "| volume necitite", er, "| %.0f s" % (time.time() - t9))


def verifica(z, ies):
    """totalul 06–06 UTC față de pluviometrele oficiale ANM (qc = 0). Perechile cu toate cele 24 de ore se dau separat de estimările din 20–23 de ore. Raportul NU este eroarea absolută a radarului fără polarimetrie: intră și poziția, fasciculul, pluviometrul. Descriere a datelor, nu scor de prognoză"""
    import radar_galati as rg; la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; ST = {str(f.get("id") or f["properties"].get("id")): (f["properties"]["lat"], f["properties"]["lon"]) for f in json.loads(ia(B_ + "stations.geojson"))["features"]}; R = list(csv.DictReader(io.StringIO(ia(B_ + "by_year/2026.csv").decode("utf8", "replace")))); idc = next(k for k in R[0] if k in ("wsi", "id", "station_id", "station", "wigos_id", "code")); G = {r[idc]: float(r["r"]) for r in R if r["date"][:10] == str(z) and r["qc"].strip() == "0" and r["r"] not in ("", "-999", "-999.0") and r[idc] in ST}
    for var in "B":
        q = np.load("%s/r_%s_%s.npz" % (ies, var, z)); KM = [str(x) for x in q["cadre"]]; t0 = dt.datetime(z.year, z.month, z.day, 6, tzinfo=UTC); N = {k: n for n, k in enumerate(KM)}; T = np.zeros(la.shape, np.float32); O = np.zeros(la.shape, np.uint8); mx = 0
        for h in range(24):
            k = [N[K(t0 + h * H1 + i * D5)] for i in range(12) if K(t0 + h * H1 + i * D5) in N]
            if len(k) < 10: continue
            a = q["rate"][k]; v = a != 65535; nv = v.sum(0); s = np.where(nv >= 10, np.where(v, a, 0).sum(0) / np.maximum(nv, 1) / 100., np.nan); T += np.nan_to_num(s); O += np.isfinite(s); mx = max(mx, float(np.nanmax(s)))
        X_ = []
        for s, g in G.items():
            a, o = ST[s]; i, j = int(round((a - la[0, 0]) / (la[1, 0] - la[0, 0]))), int(round((o - lo[0, 0]) / (lo[0, 1] - lo[0, 0])))
            if 0 <= i < la.shape[0] and 0 <= j < la.shape[1]: X_.append((g, T[i, j] * 24. / max(O[i, j], 1) if O[i, j] >= 20 else np.nan, O[i, j], np.hypot((a - 45.43) * 110.57, (o - 28.05) * 78.2) <= 100))
        X_ = np.array(X_, float)
        for d, f in (("România", X_[:, 3] >= 0), ("Galați 100 km", X_[:, 3] == 1)):
          for fel, cond in (("24 din 24 de ore", X_[:, 2] == 24), ("20–23 de ore, scalat la 24 (estimare)", (X_[:, 2] >= 20) & (X_[:, 2] < 24))):
            Y = X_[f]; ok = cond[f] & np.isfinite(Y[:, 1])
            if ok.sum() < 3: S("ZI", z, var, d, fel, "stații", len(ok), "în această grupă", int(ok.sum())); continue
            Y = Y[ok]; r = lambda p: "%d/%d/%d" % (((Y[:, 0] >= p) & (Y[:, 1] >= p)).sum(), ((Y[:, 0] >= p) & (Y[:, 1] < p)).sum(), ((Y[:, 0] < p) & (Y[:, 1] >= p)).sum()); S("ZI", z, var, d, fel, "stații", len(ok), "în această grupă", int(ok.sum()), "| pluviometre %.2f mm, radar %.2f mm%s" % (Y[:, 0].mean(), Y[:, 1].mean(), ", raport %.2f" % (Y[:, 1].sum() / Y[:, 0].sum()) if Y[:, 0].sum() > 5 else ""), "| MAE %.2f" % np.abs(Y[:, 1] - Y[:, 0]).mean(), "| corelație", "%.2f" % np.corrcoef(Y[:, 0], Y[:, 1])[0, 1] if Y[:, 0].std() and Y[:, 1].std() else "–", "| lovite/ratate/false la 1, 10, 20 mm:", r(1), r(10), r(20), "| maximul orar pe hartă %.0f mm" % mx)


if __name__ == "__main__" and sys.argv[1] == "verifica":
    import glob
    for x in sorted(glob.glob(sys.argv[2] + "/r_B_*.npz")): verifica(dt.date.fromisoformat(x[-14:-4]), sys.argv[2])
elif __name__ == "__main__":
    z = dt.date.fromisoformat(sys.argv[1]); ies = os.path.abspath(sys.argv[2]); os.makedirs(ies, exist_ok=True); C = descarca(z, ies + "/nativ")
    import subprocess, pickle, glob, radar_galati as rg
    FLH = izoterma(z, rg); pickle.dump((C, FLH), open(ies + "/i.pkl", "wb")); [os.remove(f) for f in glob.glob("radar_cache/clutter_*") + glob.glob("radar_cache/comp*")]; PR = []
    import shutil
    for v in "B":                                          # pe 22.07 C (numai DBZH) a dat exact aceleași totaluri: viteza nu intră în intensitate
        d = os.path.abspath("../V_" + v); shutil.copytree(".", d); PR.append(subprocess.Popen([sys.executable, "-u", "-W", "ignore", "-c", "import pickle,datetime as d,vara_referinta as v;C,F=pickle.load(open(%r,'rb'));v.compozite(%r,d.date.fromisoformat(%r),%r,C,F)" % (ies + "/i.pkl", v, str(z), ies)], cwd=d))
    cod = [p.wait() for p in PR]; os.remove(ies + "/i.pkl"); verifica(z, ies); sys.exit(any(cod))
