"""Arhiva permanentă a orelor-stație. python ore_arhiva.py construieste <dosar> | verifica <dosar>
Sursele: toate copiile din Actions (de evaluare și complete), starea vie și arhiva permanentă existentă. Se compară RÂNDUL ÎNTREG, valoare cu valoare,
nu numai existența. Dacă aceeași oră are valori diferite, se păstrează toate variantele, cu sursa lor; nu se alege și nu se corectează nimic.
Lipsa rămâne null; zero măsurat rămâne 0."""
import collections, glob, gzip, hashlib, itertools, json, os, shutil, subprocess as sp, sys
import stocare as st
COL = ["vant_mediu", "rafala_orei", "temperatura", "directia_vantului", "ploaia_pe_ora", "punct_de_roua", "rafala_maxima_a_perioadei", "rafala_3h", "rafala_6h", "sursa_randului"]      # a zecea există numai la rândurile completate din buletinul ANM / WIS2
S = lambda *a: print("OA|", *a, flush=True)
stare = lambda v: "lipsă" if v is None else "zero" if v == 0 else "pozitivă"
C = lambda r: json.dumps(r, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def citeste(p):
    """(măsurători {(stație, oră): rând}, însemnări de proveniență {(cheie, oră): rând})"""
    M, P = {}, {}
    for w, x in json.load(open(p, encoding="utf-8")).items():
        for t, r in x.items(): (M if w.startswith("0-") else P)[w, t] = r
    return M, P


def surse():
    """una câte una: (id, nume, digest, măsurători, proveniență)"""
    A = sorted((a for a in st.toate() if a["name"] in ("copie_evaluare", "copie_completa")), key=lambda a: a["created_at"])
    for a in A:
        assert st.adu(a, "c"), a["id"]
        if a["name"] == "copie_completa": sp.run("zstd -dcq c/stare.tar.zst | tar x -C c arhiva_orara.json", shell=True, check=True)
        yield (a["id"], a["name"], a["digest"]) + citeste("c/arhiva_orara.json"); shutil.rmtree("c")
    if os.path.exists("acum/arhiva_orara.json"): yield ("vie", "starea vie", "sha256:" + st.sha("acum/arhiva_orara.json")) + citeste("acum/arhiva_orara.json")


def arhiva(d):
    """{(stație, oră): [variante]}, la fel pentru proveniență; din fișierele scrise, cu sumele verificate"""
    if not os.path.exists(d + "/MANIFEST.json"): return {}, {}
    R = [{}, {}]; m = json.load(open(d + "/MANIFEST.json", encoding="utf-8")); pe = {os.path.relpath(x, d).replace(os.sep, "/") for x in glob.glob(d + "/ore/*") + glob.glob(d + "/provenienta/*")}
    assert pe == set(m["fisiere"]), "fișiere în plus sau în minus față de manifest"
    for f, q in m["fisiere"].items():
        b = open(d + "/" + f, "rb").read(); assert hashlib.sha256(b).hexdigest() == q["sha256"], f; x = json.loads(gzip.decompress(b))
        for w, y in x["statii"].items():
            for t, v in y.items(): R[f.startswith("prov")][w, t] = v["variante"] if isinstance(v, dict) else [v]
    return R


def scrie(d, k, X):
    Z = collections.defaultdict(dict); F = {}; shutil.rmtree(d + "/" + k, True)
    for (w, t), v in sorted(X.items()): Z[t[:10]].setdefault(w, {})[t] = v[0] if len(v) == 1 else {"variante": v}
    os.makedirs(d + "/" + k, exist_ok=True)
    for z, x in Z.items():
        f = "%s/%s.json.gz" % (k, z); b = gzip.compress(C({"ziua_utc": z, "coloane": COL, "statii": x}).encode(), 9, mtime=0); open(d + "/" + f, "wb").write(b)
        n = [r for y in x.values() for r in y.values()]; F[f] = {"sha256": hashlib.sha256(b).hexdigest(), "octeti": len(b), "ore_statie": len(n), "cu_variante": sum(isinstance(r, dict) for r in n)}
    return F


def construieste(d):
    T, Pv = arhiva(d)
    for k in [k for k in Pv if k[0].startswith("0-")]: T.setdefault(k, []).extend(x for x in Pv.pop(k) if C(x) not in map(C, T[k]))      # prima versiune le pusese la proveniență
    vechi = (len(T), len(Pv)); U, L, viu, info = {}, [], None, []; dif = collections.Counter(); ex = []
    def adauga(X, N):
        for k, r in N.items():
            v = X.setdefault(k, [])
            if C(r) not in map(C, v): v.append(r)
    for i, n, h, M, P in surse():
        L.append((i, n, M)); info.append({"id": i, "nume": n, "digest": h, "ore_statie": len(M), "prima": min(t for _, t in M), "ultima": max(t for _, t in M)}); adauga(T, M); adauga(Pv, P)
        if n == "copie_evaluare": adauga(U, M)
        if n == "starea vie": viu = M
    # B44-D1: fiecare copie completă față de toate copiile de evaluare, pe rândul întreg
    for i, n, M in L:
        if n != "copie_completa": continue
        eg = lip = 0; q = collections.Counter(); tr = collections.Counter()
        for k, r in M.items():
            if k not in U: lip += 1; continue
            if all(C(x) == C(r) for x in U[k]): eg += 1; tr[stare(r[4])] += 1; continue
            for x in U[k]:
                for c, a, b in itertools.zip_longest(COL, r, x):
                    if a != b or type(a) is not type(b): q["%s: %s → %s" % (c, stare(a), stare(b))] += 1
            if len(ex) < 12: ex.append((i, k, r, U[k]))
        S("COMPLET", i, "ore-stație", len(M), "egale pe rândul întreg", eg, "diferite", len(M) - eg - lip, "absente", lip, "ploaia la cele egale", dict(tr), "diferențe", dict(q))
    for e in ex: S("  exemplu", *e)
    # aceeași oră între oricare două surse
    var = {k: v for k, v in T.items() if len(v) > 1}; S("TOATE sursele:", len(L), "ore-stație", len(T), "din care noi față de arhiva permanentă", len(T) - vechi[0], "cu mai multe variante", len(var))
    q = collections.Counter()
    for k, v in var.items():
        for a in v[1:]:
            for c, x, y in itertools.zip_longest(COL, v[0], a): q["%s: %s → %s" % (c, stare(x), stare(y))] += x != y
    if var: S("  variante", dict(q), list(var.items())[:6])
    if viu is not None:
        lip = {k: v for k, v in T.items() if k not in viu}; S("ABSENTE din starea vie:", len(lip), "stații", len({w for w, _ in lip}), min(t for _, t in lip), max(t for _, t in lip), "ploaia", dict(collections.Counter(stare(v[-1][4]) for v in lip.values())))
        S("însemnări de proveniență, nu stații:", len(Pv), "în starea vie numai măsurători:", len(viu))
    F = {**scrie(d, "ore", T), **scrie(d, "provenienta", Pv)}
    vechi_s = json.load(open(d + "/MANIFEST.json", encoding="utf-8"))["surse"] if os.path.exists(d + "/MANIFEST.json") else []; st_ = {str(x["id"]) + x["digest"]: x for x in vechi_s + info}
    json.dump({"schema": 1, "coloane": COL, "unitati": ["m/s", "m/s", "°C", "grade", "mm", "°C", "m/s", "m/s", "m/s", None], "reguli": "null = lipsă; 0 = zero măsurat; variantele diferite se păstrează toate; ora este sfârșitul intervalului, UTC",
               "sursa_datelor": "stațiile ANM, prin EUMETNET E-SOH și completările descrise în obs_harti.py", "ore_statie": len(T), "cu_variante": len(var), "fisiere": F, "surse": sorted(st_.values(), key=lambda x: str(x["id"]))}, open(d + "/MANIFEST.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    zz = collections.Counter(t[:10] for _, t in T); S("PE ZILE:", dict(sorted(zz.items())), "rânduri pe lungime", dict(collections.Counter(len(r) for v in T.values() for r in v))); S("SCRIS:", len(F), "fișiere", sum(x["octeti"] for x in F.values()), "octeți"); assert arhiva(d) == [T, Pv]


def verifica(d):
    """din arhiva citită înapoi de pe ramură: fiecare rând al fiecărei surse există cu exact aceeași valoare"""
    T, Pv = arhiva(d); rau = tot = 0; A = {k: set(map(C, v)) for k, v in T.items()}; B = {k: set(map(C, v)) for k, v in Pv.items()}
    for i, n, h, M, P in surse():
        x = sum(C(r) not in A.get(k, ()) for k, r in M.items()) + sum(C(r) not in B.get(k, ()) for k, r in P.items()); tot += len(M) + len(P)
        if n == "starea vie": S("starea vie: absente sau diferite", x); continue
        rau += x
        if x: S("SURSA", i, "rânduri neregăsite", x)
    S("VERIFICAT de pe ramură: rânduri", tot, "neregăsite sau diferite", rau, "ore-stație", len(T)); sys.exit(rau > 0)
if __name__ == "__main__": {"construieste": construieste, "verifica": verifica}[sys.argv[1]](sys.argv[2])
