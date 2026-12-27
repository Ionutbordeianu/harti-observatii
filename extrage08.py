"""Doar citește: scoate la pozițiile stațiilor prognozele reținute (p_, n_), componentele îmbinării (sm_), pagina 0–8 h (mg_ultima),
estimarea radar orară și arhivele de observații, din una sau mai multe copii ale stării. Rezultatul: un .npz tipărit în jurnal (base64)."""
import base64, glob, gzip, io, json, os, re, struct, sys, time
import numpy as np
from datetime import datetime, timezone
D = sys.argv[1:]
def P(*a): print("X8|", *a, flush=True)
def js(p):
    t = open(p, encoding="utf-8").read(); return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))
def rgd(p):
    b = gzip.decompress(open(p, "rb").read()); n = struct.unpack("<I", b[4:8])[0]; H = json.loads(b[8:8 + n]); o = 8 + n; h, w = H["h"], H["w"]; R = {}
    for nm, sc in H["f"]:
        a = np.frombuffer(b, "<i2", h * w, o); o += 2 * h * w; R[nm] = np.where(a <= -32767, np.nan, a / sc).reshape(h, w)
    return R, H
st = None
for d in D:
    p = os.path.join(d, "data/stations.js")
    if os.path.exists(p): st = js(p)["st"]; break
ids = [s[0] for s in st]; pos = {s: i for i, s in enumerate(ids)}; lon = np.array([s[2] for s in st], float); lat = np.array([s[3] for s in st], float); NS = len(ids)
import evaluare as ev
F = {}; SM = {}; MG = {}; Q = {}; O = {}; W = {}; RB = {}; NAN = []; V = {}
fr = None
for d in D:
    n0 = len(F)
    for p in glob.glob(d + "/**/evaluare/[pn]_*.npz", recursive=True):
        m = re.match(r"[pn]_(modele|radar|drumuri)_(.+?)_(\d{10,14})(?:_\d{3})?\.npz$", os.path.basename(p))
        if not m or "_proba" in p: continue
        try: z = np.load(p); x = {k: z[k] for k in z.files}
        except Exception as e: P("stricat", p, e); continue
        jj = np.array([pos.get(str(i), -1) for i in x["ids"]]); mt = os.stat(p).st_mtime_ns
        for k in range(len(x["vt"])):
            L = int(x["lead"][k]); lm = L * 60 if m[1] == "modele" else L
            if lm > 48 * 60 or int(x["pdur"][k]) != 1: continue
            v = np.asarray(x["P"][k], float)
            if not np.isfinite(v).any(): continue
            a = np.full(NS, np.nan); a[jj[jj >= 0]] = v[jj >= 0]; c = int(x["cand"][k, 3].min()) if "cand" in x else mt
            q = (m[2], m[3], int(x["vt"][k]), lm)
            if q in F: b, c0 = F[q]; u = np.where(np.isfinite(b), b, a) if c0 <= c else np.where(np.isfinite(a), a, b); F[q] = (u, min(c, c0))
            else: F[q] = (a, c)
    P(d, "prognoze", len(F) - n0, "total", len(F))
    rc = os.path.join(d, "radar_cache"); fj = os.path.join(d, "radar/frames.js")
    if os.path.exists(fj):
        fr = js(fj); r, c = ev.cells_radar(lon, lat, fr); ok = r >= 0
        for p in glob.glob(rc + "/sm_*.npz"):
            m = re.match(r"sm_(\d{12})_(\d{3})", os.path.basename(p)); 
            with np.load(p) as z:
                for k in z.files:
                    A = z[k].astype(np.float32); y, x_ = np.clip(r // 2, 0, A.shape[0] - 1), np.clip(c // 2, 0, A.shape[1] - 1); SM[m[1], int(m[2]), k] = np.where(ok, A[y, x_], np.nan)
        try:
            I = js(os.path.join(d, "radar/mg_index.js")); R, H = rgd(os.path.join(d, "radar/mg_ultima.dat")); y, x_ = np.clip(r, 0, H["h"] - 1), np.clip(c, 0, H["w"] - 1)
            for k, A in R.items():
                if k[0] != "q": MG[I["key"] if "key" in I else I["issue"], k] = np.where(ok, A[y, x_], np.nan)
            P(d, "mg", I["issue"], sorted(R)[:40], "wis2", I.get("wis2"), "ponderi", {k: v["m"] for k, v in I["w"].items()})
        except Exception as e: P(d, "mg", e)
        for p in glob.glob(d + "/radar/*_N.dat") + glob.glob(rc + "/wis2_baza_*.dat"):
            try: R, H = rgd(p)
            except Exception as e: continue
            for k, A in R.items():
                if re.fullmatch(r"f\d+", k): v = A[np.clip(r, 0, H["h"] - 1), np.clip(c, 0, H["w"] - 1)][ok]; NAN.append((os.path.basename(p), int(k[1:]), int(np.isnan(v).sum()), int(ok.sum())))
        try: V[d] = json.load(open(rc + "/verif_sm.json")); P(d, "factor radar/model", V[d]["bias"], V[d]["bias"][0] / V[d]["bias"][1], "n", V[d].get("n"), "din", V[d].get("since"))
        except Exception as e: P(e)
    for p in glob.glob(d + "/qpe/ro_*.npz"):
        z = np.load(p); A = z["mm"]; j = np.round((lon - 19.0) / .03).astype(int); i = np.round((lat - 42.5) / .021).astype(int); g = (i >= 0) & (i < A.shape[0]) & (j >= 0) & (j < A.shape[1]); Q[os.path.basename(p)[3:13], "ro"] = np.where(g, A[np.clip(i, 0, A.shape[0] - 1), np.clip(j, 0, A.shape[1] - 1)], np.nan)
    p = d + "/arhiva_orara.json"
    if os.path.exists(p):
        for s, y in json.load(open(p)).items():
            for t, r_ in y.items():
                if s in pos and r_ and len(r_) > 4 and r_[4] is not None and len(r_) <= 9: O.setdefault(t, {})[s] = r_[4]
    p = d + "/drumuri_date/wis2/arhiva.json"
    if os.path.exists(p):
        for t, y in json.load(open(p)).items():
            for s, w in y.items():
                q = W.setdefault(t, {}).get(s)
                if q is None or tuple(w["v"]) > tuple(q[1]): W[t][s] = (w["r"][4] if w["r"] else None, w["v"], w["r"][2] if w["r"] else None, w["r"][5] if w["r"] else None)
import lzma as _l
for p in sorted(glob.glob(os.environ.get("ARH", "-") + "/**/prognoza/statii_*.json.xz", recursive=True)):
    x = json.loads(_l.open(p).read()); jj = [pos.get(i, -1) for i in x["ids"]]; e = re.sub(r"\D", "", str(x["emisa"]))[:12]
    for k, v in x["f"].items():
        u = np.full(NS, np.nan)
        for j, q in zip(jj, v):
            if j >= 0 and q is not None: u[j] = q
        MG[e, k] = u
E_ = sorted({k[0] for k in MG}); P("emiteri ale paginii 0–8 h:", len(E_), E_[:2], E_[-2:], "câmpuri", sorted({k[1] for k in MG})[:30])
P("NaN la stații în prognoza radar (fișier, termen, lipsă, stații):", sorted({(b, sum(x[2] for x in NAN if x[1] == b), sum(x[3] for x in NAN if x[1] == b)) for b in {x[1] for x in NAN}}, key=lambda q: q[0]))
def pune(D_): K = sorted(D_, key=str); return np.array(["|".join(map(str, k)) for k in K]), np.array([np.where(np.isfinite(D_[k]), np.clip(np.round(D_[k] * 100), 0, 65000), 65535) for k in K], np.uint16).reshape(len(K), NS)
fk = sorted(F, key=str); A = {"ids": np.array(ids), "nume": np.array([s[1] for s in st]), "lon": lon, "lat": lat, "alt": np.array([s[4] if len(s) > 4 and s[4] is not None else np.nan for s in st], float), "inraza": ok, "fk": np.array(["|".join(map(str, k)) for k in fk]), "fc": np.array([F[k][1] // 10 ** 9 for k in fk]), "fv": np.array([np.where(np.isfinite(F[k][0]), np.clip(np.round(F[k][0] * 100), 0, 65000), 65535) for k in fk], np.uint16)}
A["smk"], A["smv"] = pune(SM); A["mgk"], A["mgv"] = pune(MG); A["qk"], A["qv"] = pune(Q); A["o"] = np.array(json.dumps(O)); A["w"] = np.array(json.dumps({t: {s: (w[0], w[2], w[3], w[1][0]) for s, w in y.items()} for t, y in W.items()})); A["nan"] = np.array(NAN, dtype=str)
import lzma
B = io.BytesIO(); np.savez(B, **A); z = lzma.compress(B.getvalue(), preset=6); b = base64.b64encode(z).decode(); P("mărime", len(z), {k: v.shape for k, v in A.items()})
open(os.environ["IESIRE"], "wb").write(z) if os.environ.get("IESIRE") else None
for i in range(0, 0 if os.environ.get("IESIRE") else len(b), 3000): print("X8B|" + b[i:i + 3000])
