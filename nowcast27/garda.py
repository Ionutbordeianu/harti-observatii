"""Garda producției: python garda.py garda [LIMITA] | monitor ORE [IESIRE.json]. Numai citește, prin API-ul GitHub.
   garda: primul pas al fiecărei lucrări de cercetare. Se oprește în câteva secunde, înainte de orice calcul, dacă rulează deja prea multe lucrări de cercetare în TOATE fluxurile la un loc sau dacă radarul de producție așteaptă o mașină. O lucrare oprită rămâne „amânată” și se reia de mână; nu stă la rând pe o mașină ocupată degeaba.
   Așteptarea unei mașini = pornirea minus cel mai târziu dintre: crearea lucrării și sfârșitul lucrării cu același nume din rularea dinainte (producția nu rulează două odată, deci acea așteptare nu este vina nimănui)."""
import collections, datetime as dt, json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = "repos/Ionutbordeianu/harti-observatii"; PROD = "Radar, drumuri"; UTC = dt.timezone.utc; S = lambda *a: print("GP|", *a, flush=True); LIMITA, PRAG = 12, 60
T = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None
def api(c):
    for i in range(4):
        p = subprocess.run(["gh", "api", c], capture_output=True, text=True)
        if not p.returncode: return json.loads(p.stdout)
        time.sleep(3 * (i + 1))
    raise RuntimeError(p.stderr[:200])
def rulari(q, pana=None):
    L = []
    for k in range(1, 11):
        x = api("%s/actions/runs?per_page=100&page=%d&%s" % (R, k, q))["workflow_runs"]; L += x
        if len(x) < 100 or (pana and T(x[-1]["created_at"]) < pana): break
    return L
def lucrari(r):
    L = []
    for k in range(1, 6):
        x = api("%s/actions/runs/%d/jobs?per_page=100&page=%d" % (R, r["id"], k))["jobs"]; L += x
        if len(x) < 100: break
    return L
def asteptari(P, acum):
    """P = [(rularea, lucrările)] ale producției, în orice ordine → [(ora creării, numele, secundele de așteptare a unei mașini, a pornit?)]"""
    G = collections.defaultdict(list); O = []
    for r, L in P:
        for j in L: G[j["name"]].append(j)
    for n, L in G.items():
        L = sorted(L, key=lambda j: j["created_at"]); ocupat = None
        for j in L:
            a = max(x for x in (T(j["created_at"]), ocupat) if x); pornit = j["status"] in ("in_progress", "completed") and j["steps"]      # o lucrare anulată la rând nu are pași: nu a primit niciodată mașină
            if pornit: O.append((T(j["created_at"]), n, max((T(j["started_at"]) - a).total_seconds(), 0.), True)); ocupat = T(j["completed_at"]) or acum
            elif j["status"] == "queued": O.append((T(j["created_at"]), n, max((acum - a).total_seconds(), 0.), False))
    return O
def garda(limita=LIMITA):
    acum = dt.datetime.now(UTC); C = [j for s in ("in_progress", "queued", "pending") for r in rulari("status=" + s) if r["head_branch"] != "main" and acum - T(r["created_at"]) < dt.timedelta(days=5) for j in lucrari(r) if j["status"] == "in_progress"]; C = list({j["id"]: j for j in C}.values()); P = [r for r in rulari("branch=main", acum - dt.timedelta(minutes=30)) if r["name"].startswith(PROD) and acum - T(r["created_at"]) < dt.timedelta(minutes=30)]; A = [x for x in asteptari([(r, lucrari(r)) for r in P], acum) if acum - x[0] < dt.timedelta(minutes=16)]; m = max((x[2] for x in A), default=0.)
    S("cercetare în lucru, cu aceasta:", len(C), "din cel mult", limita, "| producția: așteptarea cea mai lungă în ultimele 16 minute %.0f s, prag %d s" % (m, PRAG)); ok = len(C) <= int(limita) and m <= PRAG
    if not ok: S("AMÂNAT: producția are prioritate. Nimic nu s-a calculat.")
    return ok
def monitor(ore, ies=None):
    acum = dt.datetime.now(UTC); de = acum - dt.timedelta(hours=float(ore)); P = [r for r in rulari("branch=main", de - dt.timedelta(minutes=30)) if r["name"].startswith(PROD) and T(r["created_at"]) >= de - dt.timedelta(minutes=30)]; C = [r for r in rulari("branch=nowcast-2027-research", de - dt.timedelta(days=2))]; C += [r for r in rulari("status=in_progress") if r["head_branch"] not in ("main", "nowcast-2027-research")]; C = [r for r in {r["id"]: r for r in C}.values() if r["status"] != "completed" or T(r["updated_at"]) >= de]
    with ThreadPoolExecutor(8) as ex: LP, LC = list(ex.map(lucrari, P)), list(ex.map(lucrari, C))
    I = [(T(j["started_at"]), T(j["completed_at"]) or acum) for L in LC for j in L if j["steps"]]; cate = lambda t: sum(a <= t < b for a, b in I); A = [x for x in asteptari(list(zip(P, LP)), acum) if x[0] >= de]; q = lambda v, p: sorted(v)[min(int(p * len(v)), len(v) - 1)] if v else None; ok = sorted(T(r["updated_at"]) for r in P if r["conclusion"] == "success"); g = [(b - a).total_seconds() / 60 for a, b in zip(ok, ok[1:]) if b >= de]; st = collections.Counter(r["conclusion"] or r["status"] for r in P if T(r["created_at"]) >= de); cl = collections.defaultdict(list); [cl["0–8" if (n := cate(x[0])) <= 8 else "9–12" if n <= 12 else "peste 12"].append(x[2]) for x in A]
    D = {"de": de.isoformat(), "pana": acum.isoformat(), "rulari": dict(st), "asteptare_s": {"lucrari": len(A), "mediana": q([x[2] for x in A], .5), "p95": q([x[2] for x in A], .95), "maxim": max((x[2] for x in A), default=None), "peste_60s": sum(x[2] > 60 for x in A)}, "dupa_cercetare": {k: {"lucrari": len(v), "mediana": q(v, .5), "p95": q(v, .95), "maxim": max(v), "peste_60s": sum(x > 60 for x in v)} for k, v in sorted(cl.items())}, "intre_reusite_min": {"mediana": q(g, .5), "p95": q(g, .95), "maxim": max(g, default=None), "peste_10": sum(x > 10 for x in g)}, "cercetare_maxim_simultan": max((cate(de + dt.timedelta(minutes=k)) for k in range(int(float(ore) * 60))), default=0), "cele_mai_lungi": [[x[0].isoformat()[11:19], x[1], round(x[2]), cate(x[0])] for x in sorted(A, key=lambda x: -x[2])[:8]]}
    for k, v in D.items(): S(k, v)
    if ies: json.dump(D, open(ies, "w"), ensure_ascii=False, indent=1)
if __name__ == "__main__":
    if sys.argv[1] == "garda": sys.exit(0 if garda(*map(int, sys.argv[2:3])) else 78)
    monitor(*sys.argv[2:4])
