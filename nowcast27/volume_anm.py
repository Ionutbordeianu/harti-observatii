"""Pregătirea referinței operaționale pe vara 2026. Doar citește; niciun scor, nicio prognoză. python volume_anm.py IESIRE
   1. Alegerea episoadelor, 01.07–31.08.2026 (calibrare), NUMAI din pluviometrele zilnice ANM (qc = 0, 06–06 UTC), cu regulile fixate aici înaintea citirii radarului.
   2. Ce volume ANM are arhiva openradar-archive în acele zile: radare, momente, mărimi, elevații; și dacă motorul operațional le-ar putea citi."""
import collections, concurrent.futures as cf, csv, datetime as dt, io, json, os, re, sys, time, urllib.parse as P, urllib.request as U
import xml.etree.ElementTree as X
import numpy as np
OP = "https://s3.waw3-1.cloudferro.com/openradar-archive/"; B = "https://opendata.geo.meteoromania.ro/data/stations/"; S = lambda *a: print("VA|", *a, flush=True); IES = sys.argv[1]; os.makedirs(IES, exist_ok=True)
Z0, Z1 = (dt.date.fromisoformat(x) for x in os.environ.get("PERIOADA", "2026-07-01 2026-08-31").split()); SAM = 2027
def ia(u):
    for k in range(5):
        try: return U.urlopen(U.Request(u, headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=180).read()
        except Exception:
            if k == 4: raise
            time.sleep(3 * (k + 1))
def lista(pref):
    K, tok = [], None
    while True:
        r = X.fromstring(ia(OP + "?list-type=2&max-keys=1000&prefix=" + P.quote(pref) + ("&continuation-token=" + P.quote(tok, safe="") if tok else ""))); n = r.tag[:r.tag.index("}") + 1]; K += [(c.find(n + "Key").text, int(c.find(n + "Size").text)) for c in r.iter(n + "Contents")]; t = r.find(n + "NextContinuationToken"); tok = t.text if t is not None else None
        if not tok: return K
# --- 1. episoadele
ST = {str(f.get("id") or f["properties"].get("id")): (f["properties"]["lat"], f["properties"]["lon"]) for f in json.loads(ia(B + "stations.geojson"))["features"]}; R = list(csv.DictReader(io.StringIO(ia(B + "by_year/2026.csv").decode("utf8", "replace")))); idc = next(k for k in R[0] if k in ("wsi", "id", "station_id", "station", "wigos_id", "code")); Z = collections.defaultdict(dict)
for r in R:
    if str(Z0) <= r["date"][:10] <= str(Z1) and r["qc"].strip() == "0" and r["r"] not in ("", "-999", "-999.0") and r[idc] in ST: Z[dt.date.fromisoformat(r["date"][:10])][r[idc]] = float(r["r"])
gl = {i for i, (a, o) in ST.items() if np.hypot((a - 45.43) * 110.57, (o - 28.05) * 111.32 * np.cos(np.radians(45.43))) <= 100}; zile = sorted(Z); C = {z: {"n": len(Z[z]), "ro20": sum(x >= 20 for x in Z[z].values()), "ro1": sum(x >= 1 for x in Z[z].values()) / len(Z[z]), "gl10": sum(x >= 10 for i, x in Z[z].items() if i in gl), "gl_max": max([x for i, x in Z[z].items() if i in gl] or [0])} for z in zile}
A = {}; liber = lambda z: all(abs((z - q).days) >= 2 for q in A)
def alege(fel, L, n):
    for z in L:
        if sum(f == fel for f in A.values()) == n: break
        if liber(z): A[z] = fel
alege("intens în țară", sorted((z for z in zile if C[z]["ro20"]), key=lambda z: (-C[z]["ro20"], z)), 6); alege("Galați", sorted((z for z in zile if C[z]["gl10"]), key=lambda z: (-C[z]["gl10"], -C[z]["gl_max"], z)), 4)
g = np.random.default_rng(SAM); alege("moderat, la întâmplare", [zile[i] for i in g.permutation(len(zile)) if .1 <= C[zile[i]]["ro1"] < .4 and C[zile[i]]["ro20"] <= 5], 3); alege("uscat, la întâmplare", [zile[i] for i in g.permutation(len(zile)) if C[zile[i]]["ro1"] < .03], 3)
S("zile cu date", len(zile), "din", (Z1 - Z0).days + 1, "| stații în 100 km de Galați", len(gl)); S("episoade alese:", dict(collections.Counter(A.values())))
for z in sorted(A): S("  ", z, A[z], "| stații", C[z]["n"], "| ≥ 1 mm %.0f %%" % (100 * C[z]["ro1"]), "| ≥ 20 mm:", C[z]["ro20"], "| Galați ≥ 10 mm:", C[z]["gl10"], "max %.1f mm" % C[z]["gl_max"])
json.dump({str(z): dict(C[z], fel=A.get(z)) for z in zile}, open(IES + "/episoade.json", "w"), indent=0, ensure_ascii=False)
if os.environ.get("NUMAI_ZILE"):                      # perioada de verificare a candidatului înghețat: aceleași reguli, numai lista zilelor
    with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write("zile=%s\nlocal=%s\n" % (json.dumps([str(z) for z in sorted(A)]), ",".join(str(z) for z in sorted(A) if C[z]["gl10"])))
    raise SystemExit
# --- 2. volumele: ziua pluviometrică z acoperă z 06 … z+1 06 UTC
def zi(z):
    K = [k for k in lista(z.strftime("%Y/%m/%d/RO/")) if "/PVOL/" in P.unquote(k[0])]; M = collections.defaultdict(lambda: collections.defaultdict(set)); G = 0
    for k, s in K:
        q = P.unquote(k).split("/"); f = q[-1].split("@"); t = re.search(r"20\d{6}T?\d{4}", q[-1]); G += s; M[q[4]][t[0].replace("T", "") if t else "?"].add(f[-1] if len(f) > 1 else "?")
    return z, K, {r: {t: sorted(x) for t, x in m.items()} for r, m in M.items()}, G
D = sorted({z + dt.timedelta(days=k) for z in A for k in (0, 1)}); I = {}; ex = None
with cf.ThreadPoolExecutor(5) as pool:
    for z, K, M, G in pool.map(zi, D):
        I[str(z)] = {r: {"momente": len(m), "marimi": dict(collections.Counter(x for y in m.values() for x in y))} for r, m in M.items()}; S(z, "%.1f GB," % (G / 1e9), len(K), "fișiere |", {r: len(m) for r, m in sorted(M.items())}); I[str(z)]["octeti"] = G
        if ex is None and K: ex = (z, K, M); S("   nume de fișier:", [P.unquote(k[0]) for k in K[:3]]); S("   mărimi pe radar:", {r: I[str(z)][r]["marimi"] for r in sorted(M)})
json.dump(I, open(IES + "/volume.json", "w"), indent=0, ensure_ascii=False); S("total pentru episoade: %.0f GB" % (sum(i["octeti"] for i in I.values()) / 1e9))
# --- 3. ce conține un volum: mărimile, elevațiile, atributele de care are nevoie motorul
import h5py
z, K, M = ex
for r in sorted(M):
    L = [k for k in K if P.unquote(k[0]).split("/")[4] == r and "1200" in P.unquote(k[0]).split("/")[-1]] or [k for k in K if P.unquote(k[0]).split("/")[4] == r][:4]
    for k, s in L[:8]:
        with h5py.File(io.BytesIO(ia(OP + P.quote(P.unquote(k)))), "r") as f:
            q = collections.defaultdict(list)
            for d in sorted((x for x in f if x.startswith("dataset")), key=lambda x: int(x[7:])):
                w = f[d]["where"].attrs
                for e in f[d]:
                    if e.startswith("data"): a = f[d][e]; b = a["what"].attrs if "what" in a else f[d]["what"].attrs; q[(lambda v: v.decode() if isinstance(v, bytes) else str(v))(b["quantity"])].append((round(float(w["elangle"]), 1),) + a["data"].shape + (round(float(w["rscale"])),))
            S("volum", r, P.unquote(k).split("/")[-1], s, "octeți |", {m: (len(v), v[:4]) for m, v in q.items()}, "| how:", sorted(f["how"].attrs)[:12] if "how" in f else "-", "| poziția", [round(float(f["where"].attrs[c]), 4) for c in ("lat", "lon", "height")])
