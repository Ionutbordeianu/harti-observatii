"""Inventarul copiilor din Actions: doar citește. python stocare.py mici|complete|complete-final
Se compară conținutul, nu numele: întâi SHA-256 pe fișier, apoi, pentru arhiva orară, zile.json și prognoze, valoare cu valoare."""
import glob, hashlib, io, json, os, shutil, subprocess as sp, sys, zipfile, collections
import numpy as np
R = os.environ.get("GITHUB_REPOSITORY", "")
S = lambda *a: print("IS|", *a, flush=True)
def api(p): return json.loads(sp.run(["gh", "api", p], check=True, capture_output=True).stdout)
def toate():
    L, k = [], 1
    while True:
        x = api("repos/%s/actions/artifacts?per_page=100&page=%d" % (R, k))["artifacts"]; L += x; k += 1
        if len(x) < 100: return [a for a in L if not a["expired"]]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()
def adu(a, d):
    z = "_z.zip"
    with open(z, "wb") as f: sp.run(["gh", "api", "repos/%s/actions/artifacts/%d/zip" % (R, a["id"])], check=True, stdout=f)
    ok = "sha256:" + sha(z) == a["digest"]; shutil.rmtree(d, True); os.makedirs(d)
    with zipfile.ZipFile(z) as q: q.extractall(d)
    os.remove(z); return ok
def frunze(o, p=()):
    if isinstance(o, dict):
        for k, v in o.items(): yield from frunze(v, p + (k,))
    elif isinstance(o, list) and o and isinstance(o[0], (dict, list)):
        for i, v in enumerate(o): yield from frunze(v, p + (i,))
    else: yield p, json.dumps(o)
def valori(cale):
    """cheie -> valoare, pentru fișierele care trebuie protejate; None pentru altele"""
    if cale.endswith(".json"):
        with open(cale, encoding="utf-8") as f: return dict(frunze(json.load(f)))
    if cale.endswith(".npz"):
        r = {}
        with np.load(cale, allow_pickle=False) as z:
            ids, vt = [str(x) for x in z["ids"]], [str(x) for x in z["vt"]]
            for k in z.files:
                A = z[k]
                if A.shape == (len(vt), len(ids)) and A.dtype.kind == "f":
                    for i, j in zip(*np.nonzero(np.isfinite(A))): r[vt[i], k, ids[j]] = float(A[i, j])
        return r
def compara(a, b):
    """(valori în a, lipsă în b, diferite în b)"""
    return len(a), sum(k not in b for k in a), sum(k in b and b[k] != v for k, v in a.items())
def fis(d): return {os.path.relpath(os.path.join(r, f), d): os.path.join(r, f) for r, _, F in os.walk(d) for f in F}

def mici():
    L = sorted((a for a in toate() if a["name"] not in ("github-pages", "copie_completa")), key=lambda a: a["created_at"]); C = {}
    for a in L:
        d = "m/%d" % a["id"]; ok = adu(a, d); F = fis(d); C[a["id"]] = {p: sha(q) for p, q in F.items()}
        s = os.path.join(d, "SHA256SUMS.txt"); int_ = "-" if not os.path.exists(s) else sp.run("sha256sum --quiet -c SHA256SUMS.txt", shell=True, cwd=d, capture_output=True).returncode == 0
        a["ok"], a["int"] = ok, int_
    N = {}
    for a in L:
        i, c = a["id"], C[a["id"]]; date = {p: h for p, h in c.items() if p != "SHA256SUMS.txt"}
        ident = [b["id"] for b in L if b["id"] != i and {p: h for p, h in C[b["id"]].items() if p != "SHA256SUMS.txt"} == date]
        alt = collections.Counter(h for b in L if b["id"] != i for h in set(C[b["id"]].values())); unice = [p for p, h in date.items() if not alt[h]]
        S("MIC", i, a["name"], a["size_in_bytes"], "zip=" + str(a["ok"]), "intern=" + str(a["int"]), "fișiere", len(date), "unice", len(unice), "identic cu", ident); S("   ex.", sorted(date)[:4])
    E = [a for a in L if a["name"] == "copie_evaluare"]; u = E[-1]; U = fis("m/%d" % u["id"]); V = {}
    for a in E[:-1]:
        F = fis("m/%d" % a["id"]); lip = [p for p in F if p not in U]; tot = [0, 0, 0]; det = []
        for p in F:
            if p in U and C[a["id"]][p] != C[u["id"]][p] and p.endswith((".json", ".npz")):
                try:
                    if p not in V: V[p] = valori(U[p])
                    r = compara(valori(F[p]), V[p]); tot = [x + y for x, y in zip(tot, r)]
                    if r[1] or r[2]: det.append((p.split("/")[-1],) + r)
                except Exception as e: det.append((p, repr(e)[:80]))
        S("EV", a["id"], "față de", u["id"], "fișiere absente din ultima:", len(lip), [x.split("/")[-1] for x in lip[:3]], "valori/lipsă/diferite", tot, det[:4])

STARE = "radar_cache qpe radar radar_ore2 data rezultate_precipitatii arhiva_orara.json drumuri_date drumuri inundatii _produse".split()
def complete():
    L = sorted((a for a in toate() if a["name"] == "copie_completa"), key=lambda a: a["created_at"]); M = {}; ORA = {}
    tine = "tine"; os.makedirs(tine, exist_ok=True)
    for a in L:
        i = a["id"]; ok = adu(a, "c"); r = sp.run("sha256sum --quiet -c SHA256SUMS.txt", shell=True, cwd="c", capture_output=True, text=True).returncode == 0
        S("COMPLET", i, "rulare", a["workflow_run"]["id"], a["size_in_bytes"], "zip=%s intern=%s" % (ok, r), {f: os.path.getsize("c/" + f) for f in sorted(os.listdir("c"))})
        shutil.rmtree("s", True); os.makedirs("s"); sp.run("zstd -dcq c/stare.tar.zst | tar x -C s", shell=True, check=True)
        n = 0; m = {}
        for l in open("c/stare.sha256", encoding="utf-8"):
            h, p = l.rstrip("\n").split("  ", 1); q = "s/" + p; ok2 = sha(q) == h; n += not ok2; m[p] = (h, os.path.getsize(q))
        g = {}
        for rep in ("harti-observatii", "harti-meteo"):
            shutil.rmtree("k", True); x = sp.run(["git", "clone", "-q", "c/%s-main.bundle" % rep, "-b", "main", "k"], capture_output=True); v = sp.run(["git", "-C", "k", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            shutil.rmtree("pg_" + rep, True); os.makedirs("pg_" + rep); sp.run("zstd -dcq c/%s-pages.tar.zst | tar x -C pg_%s" % (rep, rep), shell=True, check=True)
            t = sp.run("rm -rf /tmp/gx; GIT_DIR=/tmp/gx git init -q; export GIT_DIR=/tmp/gx GIT_WORK_TREE=$PWD/pg_%s; git add -A -f . ; git write-tree" % rep, shell=True, capture_output=True, text=True, cwd=".").stdout.strip()
            g[rep] = (v[:9], x.returncode == 0 and v == open("c/%s-main.sha" % rep).read().strip(), open("c/%s-pages.sha" % rep).read().strip()[:9], t == open("c/%s-pages.tree" % rep).read().strip())
            if rep == "harti-observatii": shutil.rmtree("cod", True); shutil.copytree("k", "cod")
        shutil.copy("_p/verifica_copia.py", "cod/"); W = os.getcwd()
        x = sp.run([sys.executable, "verifica_copia.py", W + "/s", W + "/pg_harti-observatii", W + "/pg_harti-meteo"], cwd="cod", capture_output=True, text=True)
        S("   restaurare: fișiere", len(m), "nepotrivite", n, "cod/pagini", g, "verifica_copia", x.returncode, [z for z in x.stdout.splitlines() if "❌" in z][:3], x.stderr[-200:])
        d = collections.defaultdict(lambda: [0, 0])
        for p, (h, b) in m.items(): d[p.split("/")[0]][0] += 1; d[p.split("/")[0]][1] += b
        S("   conținut", {k: v for k, v in sorted(d.items(), key=lambda x: -x[1][1])}); M[i] = m
        for p in ["arhiva_orara.json", "drumuri_date/evaluare/zile.json"]:
            if os.path.exists("s/" + p): ORA[i, p] = valori("s/" + p)
        for p in m:
            if p.startswith("drumuri_date/evaluare/") and p.endswith(".npz"): os.makedirs("%s/%d" % (tine, i), exist_ok=True); shutil.copy("s/" + p, "%s/%d/" % (tine, i))
        shutil.rmtree("c", True)
    ids = [a["id"] for a in L]; u = ids[-1]
    for k in ("total", "unic"):
        pass
    H = {}
    for m in M.values():
        for h, b in m.values(): H[h] = b
    S("CONȚINUT necomprimat: suma celor cinci", sum(b for m in M.values() for _, b in m.values()), "fără repetări", sum(H.values()))
    for i in ids:
        alt = {h for j in ids if j != i for h, _ in M[j].values()}; un = collections.defaultdict(lambda: [0, 0, None])
        for p, (h, b) in M[i].items():
            if h not in alt: x = un["/".join(p.split("/")[:2]) if p.count("/") > 1 else p.split("/")[0]]; x[0] += 1; x[1] += b; x[2] = p
        S("UNIC în", i, "fișiere", sum(x[0] for x in un.values()), "octeți", sum(x[1] for x in un.values())); [S("     ", k, *v) for k, v in sorted(un.items(), key=lambda x: -x[1][1])[:14]]
        if i != u:
            for p in ("arhiva_orara.json", "drumuri_date/evaluare/zile.json"):
                if (i, p) in ORA: S("   VALORI", p, "(în copie, lipsă în ultima, diferite)", compara(ORA[i, p], ORA[u, p]))
            t = [0, 0, 0]; ab = []
            for f in glob.glob("%s/%d/*.npz" % (tine, i)):
                g = "%s/%d/%s" % (tine, u, os.path.basename(f))
                if not os.path.exists(g): ab.append(os.path.basename(f)); continue
                try: t = [x + y for x, y in zip(t, compara(valori(f), valori(g)))]
                except KeyError: pass
            S("   PROGNOZE (în copie, lipsă, diferite)", t, "fișiere absente din ultima", len(ab), ab[:3])
    # starea curentă, dacă a fost adusă (doar citire)
    if os.path.isdir("acum"):
        A = fis("acum"); X = {sha(q) for q in A.values()}; o = valori("acum/arhiva_orara.json")
        for i in ids: S("FAȚĂ DE STAREA DE ACUM", i, "octeți absenți", sum(b for h, b in M[i].values() if h not in X), "arhiva orară", compara(ORA[i, "arhiva_orara.json"], o))
def ore():
    """orele-stație originale: ce există numai în copii, fiindcă arhiva vie păstrează o fereastră mobilă"""
    A = [a for a in toate() if a["name"] in ("copie_evaluare", "copie_completa")]; V = {}
    for a in sorted(A, key=lambda a: (a["name"], a["created_at"])):
        if a["id"] in (17835077627, 17917533330, 17918866233, 17919248985): continue
        adu(a, "c"); 
        if a["name"] == "copie_completa": sp.run("zstd -dcq c/stare.tar.zst | tar x -C c arhiva_orara.json", shell=True, check=True)
        V[a["id"]] = (a["name"], valori("c/arhiva_orara.json")); shutil.rmtree("c")
    v = valori("acum/arhiva_orara.json"); U = {}; dif = 0
    for n, x in V.values():
        if n == "copie_evaluare":
            for k, y in x.items(): dif += k in U and U[k] != y; U[k] = y
    T = {k: y for _, x in V.values() for k, y in x.items()}
    S("ORE vie", len(v), min(k[1] for k in v), max(k[1] for k in v)); S("ORE în copiile de evaluare", len(U), min(k[1] for k in U), max(k[1] for k in U), "contradicții", dif)
    S("ORE în toate copiile", len(T), "absente din starea vie", sum(k not in v for k in T), "dintre ele cu ploaie orară cunoscută", sum(k not in v and json.loads(y)[4] is not None for k, y in T.items() if len(json.loads(y)) > 4))
    for i, (n, x) in V.items():
        if n == "copie_completa": S("ORE", i, len(x), "absente din copiile de evaluare", sum(k not in U for k in x), "absente din copii și din starea vie", sum(k not in U and k not in v for k in x))
if __name__ == "__main__": {"mici": mici, "complete": complete, "ore": ore}[sys.argv[1]]()
