"""Garda producției, versiunea 2 (reauditul 9907b5a): python garda.py garda [LIMITA] | monitor ORE [IESIRE.json]. Numai citește, prin API-ul GitHub.
   garda: primul pas al fiecărei lucrări de cercetare. Lucrările în lucru se așază după ora pornirii, apoi după număr; continuă numai primele LIMITA. La porniri simultane fiecare își află locul din aceeași listă, deci plafonul nu este depășit și nici nu se opresc toate. Locul se citește de două ori, la 20 s, fiindcă lista GitHub întârzie. NU ESTE UN PLAFON GARANTAT: dacă lista omite vecini, pot trece prea multe, iar garda rulează după ce mașina a fost deja dată. Plafonul adevărat este grupul de concurență al GitHub, „cercetare”: toate fluxurile noi stau în el, deci rulează unul singur, cu cel mult 2 lucrări. Garda este a doua barieră. Dacă radarul așteaptă o mașină, nu continuă niciuna. O lucrare oprită nu a calculat nimic și se reia de mână.
   monitor: TOATE ramurile în afară de main și gh-pages; vârful real, din începuturi și sfârșituri, nu din eșantioane; lucrările anulate înainte de pornire, separat; drumul imaginii radar până pe site."""
import collections, datetime as dt, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = "repos/Ionutbordeianu/harti-observatii"; PROD = "Radar, drumuri"; PUBLICE = ("main", "gh-pages"); UTC = dt.timezone.utc; S = lambda *a: print("GP|", *a, flush=True); LIMITA, PRAG = 12, 60; D0 = lambda **k: dt.timedelta(**k)
T = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
def api(c, brut=False):
    for i in range(4):
        p = subprocess.run(["gh", "api", c], capture_output=True)
        if not p.returncode: return p.stdout.decode("utf8", "replace") if brut else json.loads(p.stdout)
        time.sleep(3 * (i + 1))
    raise RuntimeError(p.stderr.decode()[:200])
def rulari(q):
    L = []
    for k in range(1, 11):
        x = api("%s/actions/runs?per_page=100&page=%d&%s" % (R, k, q))["workflow_runs"]; L += x
        if len(x) < 100: return L
    raise RuntimeError("peste 1000 de rulări la o cerere: lista ar fi tăiată")
def rulari_intre(a, b):
    """toate rulările, de pe toate ramurile, create în [a, b), pe bucăți de 6 ore, ca lista să nu fie tăiată"""
    L = {}; z = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    while a < b: c = min(a + D0(hours=6), b); [L.__setitem__(r["id"], r) for r in rulari("created=%s..%s" % (z(a), z(c)))]; a = c
    return list(L.values())
def lucrari(r):
    L = []
    for k in range(1, 6):
        x = api("%s/actions/runs/%d/jobs?per_page=100&page=%d&filter=all" % (R, r["id"], k))["jobs"]; L += x
        if len(x) < 100: break
    return L
pornita = lambda j: bool(j["steps"]) and j["status"] in ("in_progress", "completed")      # o lucrare anulată la rând nu are pași: nu a primit niciodată mașină
def asteptari(L, acum):
    """lucrările producției → (așteptările, suprapunerile). Producția nu rulează două cu același nume odată; rândul ei propriu nu este vina cercetării. Așteptarea unei mașini începe la cel mai târziu dintre crearea lucrării și sfârșitul TUTUROR celor cu același nume pornite înainte. Dacă lucrarea a pornit peste alta cu același nume, rândul propriu și lipsa mașinii nu se pot despărți: soarta „nesigură”. Al cincilea câmp este timpul brut, de la creare. soarta: „pornită”, „la rând”, „anulată înainte de pornire” (atunci timpul este o limită de jos)"""
    G = collections.defaultdict(list); O, SU = [], []
    for j in L: G[j["name"]].append(j)
    for n, L in G.items():
        I = sorted(((T(j["started_at"]), T(j["completed_at"]) or acum) for j in L if pornita(j)), key=lambda x: x[0]); SU += [(n, b[0], a[1]) for a, b in zip(I, I[1:]) if b[0] < a[1] - D0(seconds=2)]
        for j in L:
            c = T(j["created_at"]); f, s = (T(j["started_at"]), "pornită") if pornita(j) else (acum, "la rând") if j["status"] in ("queued", "pending", "waiting") else (T(j["completed_at"]) or c, "anulată înainte de pornire")
            ocupat = max((b for a, b in I if a < f), default=c); br = max((f - c).total_seconds(), 0.); O.append((c, n, max((f - max(c, ocupat)).total_seconds(), 0.), s, br) if ocupat <= f else (c, n, 0., s if s != "pornită" else "nesigură", br))
    return O, SU
def varf(I, a, b):
    """cele mai multe intervale deodată în [a, b], exact, și clipa"""
    E = sorted([(max(x, a), 1) for x, y in I if y > a and x < b] + [(y, -1) for x, y in I if a < y < b], key=lambda e: (e[0], e[1])); n = m = 0; t = None
    for c, d in E:
        n += d
        if n > m: m, t = n, c
    return m, t
def locul(L, eu, limita):
    """locul lucrării mele între cele în lucru și dacă poate continua. L = [(ora pornirii, număr)]"""
    o = sorted(L); return (o.index(eu) + 1, len(o), o.index(eu) < limita) if eu in o else (0, len(o), False)      # nu mă găsesc: lista nu este sigură, deci nu continui
def garda(limita=LIMITA):
    def citeste():
        A = {r["id"]: r for s in ("in_progress", "queued", "pending") for r in rulari("status=" + s) if r["head_branch"] not in PUBLICE}
        mea = os.environ.get("GITHUB_RUN_ID"); A.setdefault(mea and int(mea), {"id": mea and int(mea)}); A.pop(None, None)      # rularea mea se citește direct: lista generală o arată cu întârziere
        with ThreadPoolExecutor(6) as ex: J = [j for L in ex.map(lucrari, A.values()) for j in L if j["status"] == "in_progress"]
        ale = [j for j in J if str(j["run_id"]) == mea]; eu = next((j for j in ale if j.get("runner_name") == os.environ.get("RUNNER_NAME")), ale[0] if len(ale) == 1 else None); return locul({(T(j["started_at"]), j["id"]) for j in J}, eu and (T(eu["started_at"]), eu["id"]), int(limita))
    ok = True
    for k in range(2):
        if k: time.sleep(20)
        for _ in range(7):
            l, n, da = citeste()
            if l: break
            time.sleep(12)                                  # încă nu mă văd în listă; după 7 încercări rămâne „nu”
        acum = dt.datetime.now(UTC); P = [r for r in rulari_intre(acum - D0(minutes=40), acum) if r["head_branch"] == "main" and r["name"].startswith(PROD)]; A, _ = asteptari([j for r in P for j in lucrari(r)], acum); m = max((x[2] for x in A if acum - x[0] < D0(minutes=20)), default=0.); S("locul %d din %d în lucru, plafon %d | radarul: cea mai lungă așteptare a unei mașini în ultimele 20 de minute %.0f s, prag %d s" % (l, n, limita, m, PRAG)); ok = ok and da and m <= PRAG
        if not ok: S("AMÂNAT: producția are prioritate. Nimic nu s-a calculat."); return False
    return True
q_ = lambda v, p: sorted(v)[min(int(p * len(v)), len(v) - 1)] if v else None
rez = lambda v: {"nr": len(v), "mediana": q_(v, .5), "p95": q_(v, .95), "maxim": max(v, default=None)}
def imagine(j):
    """(ora imaginii, ora trimiterii) din jurnalul unei lucrări radar care a publicat; altfel None"""
    try: x = api("%s/actions/jobs/%d/logs" % (R, j["id"]), True)
    except RuntimeError: return None
    a = re.search(r"Observație radar.{0,60}?(\d\d)\.(\d\d)\.(\d{4}) (\d\d):(\d\d) UTC", x); b = re.search(r"(?m)^(\S+Z) .*publicat radar", x); return (dt.datetime(int(a[3]), int(a[2]), int(a[1]), int(a[4]), int(a[5]), tzinfo=UTC), T(b[1][:19] + "Z")) if a and b else None
def monitor(ore, ies=None):
    acum = dt.datetime.now(UTC); de = acum - D0(hours=float(ore)); TT = rulari_intre(de - D0(days=6), acum); P = [r for r in TT if r["head_branch"] == "main" and r["name"].startswith(PROD) and T(r["created_at"]) >= de - D0(minutes=40)]; C = [r for r in TT if r["head_branch"] not in PUBLICE and (r["status"] != "completed" or T(r["updated_at"]) >= de)]; W = [r for r in TT if r["head_branch"] == "gh-pages" and r["conclusion"] == "success" and T(r["created_at"]) >= de - D0(minutes=40)]
    with ThreadPoolExecutor(8) as ex: LP = [j for L in ex.map(lucrari, P) for j in L]; LC = [(r, j) for r, L in zip(C, ex.map(lucrari, C)) for j in L]; IM = [x for x in ex.map(imagine, [j for j in LP if j["name"] == "radar" and j["conclusion"] == "success"]) if x]
    I = [(T(j["started_at"]), T(j["completed_at"]) or acum) for r, j in LC if pornita(j)]; cate = lambda t: sum(a <= t < b for a, b in I); A, SU = asteptari(LP, acum); A = [x for x in A if x[0] >= de]; m, tm = varf(I, de, acum); cl = lambda n: "0–8" if n <= 8 else "9–12" if n <= 12 else "peste 12"; G = collections.defaultdict(list); [G[cl(cate(x[0]))].append(x) for x in A]
    durata = sum(((min(b, acum) - max(a, de)).total_seconds() for a, b in peste(I, de, acum)), 0.) / 60; sit = sorted((T((w.get("head_commit") or {}).get("timestamp") or w["created_at"]), T(w["updated_at"]), w["head_sha"][:8]) for w in W); viu = []
    for im, tr in sorted(IM, key=lambda x: x[1]):
        s = next((b for a, b, _ in sit if a >= tr - D0(seconds=15)), None)      # prima punere REUȘITĂ al cărei commit (head_sha) este cel trimis sau unul de după el; ramura are un singur commit, cu tot conținutul. ESTIMARE din API, nu o cerere HTTP la frames.js
        if s and tr >= de: viu.append((im, tr, s))
    noi = []; [noi.append(x) for x in viu if not noi or x[0] > noi[-1][0]]; dif = lambda k: [round((x[k] - x[0]).total_seconds() / 60, 1) for x in noi]; gol = [(round((b[2] - a[2]).total_seconds() / 60, 1), a[2].isoformat()[5:16], b[2].isoformat()[11:16]) for a, b in zip(noi, noi[1:])]
    D = {"de": de.isoformat(), "pana": acum.isoformat(), "rulari_productie": dict(collections.Counter(r["conclusion"] or r["status"] for r in P if T(r["created_at"]) >= de)), "ramuri_cercetare": dict(collections.Counter(r["head_branch"] for r, j in LC if pornita(j) and (T(j["completed_at"]) or acum) > de)), "cercetare_varf_exact": [m, tm and tm.isoformat()], "minute_peste_12": round(durata, 1), "asteptare_masina_s": {s: {**rez([x[2] for x in A if x[3] == s]), "peste_60": sum(x[2] > 60 for x in A if x[3] == s)} for s in ("pornită", "nesigură", "anulată înainte de pornire", "la rând")}, "timp_brut_de_la_creare_s": rez([x[4] for x in A if x[3] in ("pornită", "nesigură")]), "numitorul": "toate lucrările fluxului „Radar, drumuri și observații ANM”: " + str(dict(collections.Counter(x[1] for x in A))), "asteptare_pe_lucrare": {n: {**rez([x[2] for x in A if x[1] == n]), "peste_60": sum(x[2] > 60 for x in A if x[1] == n)} for n in sorted({x[1] for x in A})}, "dupa_cercetare": {k: {**rez([x[2] for x in v]), "peste_60": sum(x[2] > 60 for x in v), "anulate înainte de pornire": sum(x[3].startswith("anulată") for x in v)} for k, v in sorted(G.items())}, "suprapuneri_productie": [[n, str(a)[11:19], str(b)[11:19]] for n, a, b in SU][:10], "imagini, estimat din punerile Pages": {"publicate_noi": len(noi), "de la ora imaginii la trimitere, min": rez(dif(1)), "de la ora imaginii la site, min": rez(dif(2)), "intre_doua_imagini_noi_pe_site_min": rez([g[0] for g in gol]), "goluri_peste_10_min": sum(g[0] > 10 for g in gol), "cele_mai_lungi_goluri": sorted(gol, reverse=True)[:6]}, "cele_mai_lungi_asteptari": [[str(x[0])[5:19], x[1], round(x[2]), x[3], cate(x[0])] for x in sorted(A, key=lambda x: -x[2])[:8]]}
    for k, v in D.items(): S(k, v)
    if ies: json.dump(D, open(ies, "w"), ensure_ascii=False, indent=1)
def peste(I, a, b, lim=LIMITA):
    """intervalele în care rulau mai mult de lim lucrări"""
    E = sorted([(x, 1) for x, y in I] + [(y, -1) for x, y in I], key=lambda e: (e[0], e[1])); n = 0; s = None; O = []
    for t, d in E:
        n += d
        if n > lim and s is None: s = t
        elif n <= lim and s is not None: O.append((s, t)); s = None
    return [(max(x, a), min(y, b)) for x, y in O if y > a and x < b]
if __name__ == "__main__":
    if sys.argv[1] == "garda": sys.exit(0 if garda(*map(int, sys.argv[2:3])) else 78)
    monitor(*sys.argv[2:4])
