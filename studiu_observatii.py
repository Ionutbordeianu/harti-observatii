"""Studiu care doar citește: ce comparații sunt expuse la oprirea EUMETNET din 24.12.2026 și ce surse le-ar putea completa."""
import collections, importlib.util, json, os, re, shutil, sys, tempfile, time, urllib.request
from datetime import datetime, timedelta, timezone
import numpy as np
import evaluare as e
import obs_harti as o
from schimb import apply_products

UTC = timezone.utc
if os.path.exists("_produse/complet"):
    apply_products(e.HERE)
S = json.load(open(e.STORE, encoding="utf-8")); ACUM = datetime.now(UTC)
print("Acum", ACUM.strftime("%Y-%m-%dT%H:%MZ"), "stații", len(S))


def get(u, t=90, n=None):
    r = urllib.request.Request(u, headers={"User-Agent": "HartiMeteo/1.0 (ionutbordeianu.github.io)"})
    with urllib.request.urlopen(r, timeout=t) as f:
        return f.read() if n is None else f.read(n)


def incearca(f):
    try:
        f()
    except Exception as x:
        print("NU A MERS:", type(x).__name__, str(x)[:300])


# 1. numărul exact, din prognozele aflate acum în așteptare
def expuse():
    print("\n### 1. Perechi prognoză–stație în așteptare, fără măsurătoare folosibilă")
    X = collections.defaultdict(lambda: [0] * 9); gr = {}
    for nm in os.listdir(e.ED):
        if nm.startswith("p_") and nm.endswith(".npz"):
            gr.setdefault(e.rulare(nm), []).append(e.citeste(os.path.join(e.ED, nm)))
    lim = e.copie_lim()
    # stații care au dat rafală / ploaie în cele 24 h dinaintea opririi
    ore = ["2026-12-23T%02d" % h for h in range(3, 24)] + ["2026-12-24T%02d" % h for h in range(3)]
    cov = {(s, v): any(e.obs_value(r, datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=UTC), v) is not None for h in ore) for s, r in S.items() for v in e.VARS}
    for rl, L in gr.items():
        d = e.uneste(L); P = e.cu_prognoza(d) & ~d["gata"]; src = rl.split("_")[0]; ids = [str(x) for x in d["ids"]]
        for k in range(len(d["vt"])):
            t = e.from_ep_h(d["vt"][k])
            if d["vt"][k] <= lim or t > ACUM or e.bucket(src, int(d["lead"][k])) is None:
                continue
            for iv, v in enumerate(e.VARS):
                for n in np.nonzero(P[k, iv])[0]:
                    r = S.get(ids[n], {})
                    if e.obs_value(r, t, v) is None:
                        a = X[e.hkey(t)]; a[iv] += 1; a[4 + iv] += cov.get((ids[n], v), False); a[8] += v == "T" and e.hkey(t) in r
    print("| Ora UTC | T | W | G | P | | T | W | G | P | T din buletin |\n|---|---|---|---|---|---|---|---|---|---|---|")
    tot = [0] * 9
    for h in sorted(X):
        print("| %s | %s | | %s | %d |" % (h, " | ".join(map(str, X[h][:4])), " | ".join(map(str, X[h][4:8])), X[h][8]))
        if h >= "2026-12-24T03":
            tot = [a + b for a, b in zip(tot, X[h])]
    print("| TOTAL de la 24T03 | %s | | %s | %d |" % (" | ".join(map(str, tot[:4])), " | ".join(map(str, tot[4:8])), tot[8]))
    print("(prima parte: toate stațiile; a doua: doar stațiile care au dat variabila în cele 24 h dinaintea opririi)")


# 2. prototipul pe o copie, cu ceasul la 25.12, 08:30 și apoi 18:00 UTC
def prototip():
    print("\n### 2. Prototipul pe o copie a stării reale")
    s = importlib.util.spec_from_file_location("studiu_evaluare", "studiu_evaluare.py"); p = importlib.util.module_from_spec(s); s.loader.exec_module(p)
    T = tempfile.mkdtemp(); p.ED = os.path.join(T, "ev"); shutil.copytree(e.ED, p.ED)
    D = p.load_json(os.path.join(p.ED, "zile.json"), {}); H = p.load_json(os.path.join(p.ED, "ore.json"), {})
    def sume():
        q = dict.fromkeys(p.VARS, 0)
        for z in D.values():
            for k, a in z.items():
                c = k.split("|")
                if c[1] != "galati" and c[3] not in ("2–4 h", "4–6 h"):
                    q[c[2]] += a[0]
        return q
    s0 = sume(); p.evid_porneste()
    for tt in (datetime(2026, 12, 25, 8, 30, tzinfo=UTC), datetime(2026, 12, 25, 8, 31, tzinfo=UTC), datetime(2026, 12, 26, 12, tzinfo=UTC)):
        class C(datetime):
            @classmethod
            def now(cls, tz=None):
                return tt
        p.datetime = C; n = p.verify(S, D, H); p.datetime = datetime; s1 = sume(); A = os.path.join(p.ED, "neevaluate")
        L = os.listdir(A) if os.path.isdir(A) else []
        print("- ceasul la %s: %d comparații noi; adăugate în total %s; termene păstrate separat: %d (%.1f MB)" % (tt.strftime("%d.%m %H:%M"), n, {v: s1[v] - s0[v] for v in s1}, len(L), sum(os.path.getsize(os.path.join(A, x)) for x in L) / 1e6))
    q = [0] * 4
    for x in os.listdir(os.path.join(p.ED, "neevaluate")):
        q = [a + int(np.isfinite(b).sum()) for a, b in zip(q, np.load(os.path.join(p.ED, "neevaluate", x))["X"])]
    print("- perechi păstrate separat T/W/G/P:", q)


# 3. EUMETNET: ce are acum, cu și fără interval cerut explicit
def eumetnet():
    print("\n### 3. EUMETNET, București-Băneasa și Galați")
    for b in (o.EDR, o.EDR2):
        for w in ("0-20000-0-15420", "0-20000-0-15310"):
            for q in ("", "?datetime=2026-12-22T11:00:00Z/2026-12-22T20:00:00Z", "?datetime=2026-12-24T02:30:00Z/2026-12-24T18:00:00Z"):
                try:
                    j = json.loads(get(b + "/locations/" + w + q, 40)); r = o.edr_parse(j); print(b[8:22], w[-5:], q or "(tot)", "ore:", len(r), min(r, default="-"), max(r, default="-"))
                except Exception as x:
                    c = getattr(x, "read", lambda: b"")()[:160]; print(b[8:22], w[-5:], q or "(tot)", type(x).__name__, str(x)[:80], c)
                time.sleep(1)
    for f in ("main/datastore/README.md", "main/README.md", "main/docker-compose.yml"):
        try:
            t = get("https://raw.githubusercontent.com/EUMETNET/e-soh/" + f).decode()
            print("  " + f, [x.strip()[:200] for x in t.splitlines() if re.search(r"LOTIME|CLEANUP|24h|86400|retention", x)][:8])
        except Exception as x:
            print("  " + f, x)


# 4. Ogimet: o singură cerere pentru România, 23.12 00 UTC – acum
RP = {"1": 6, "2": 12, "3": 18, "4": 24, "5": 1, "6": 2, "7": 3, "8": 9, "9": 15}


def synop(m):
    g = m.replace("=", " ").split()
    if len(g) < 5 or g[0] != "AAXX" or "NIL" in g:
        return None
    iw, ir, r = g[1][4], g[3][0], {"P": {}, "G": {}}
    sec = 1
    f = g[4]
    if re.fullmatch(r"[\d/]\d{4}", f):
        r["W"] = int(f[3:]) * (1 if iw in "01" else .514444)
    for x in g[5:]:
        if x in ("222", "333", "444", "555") or x.startswith("222"):
            sec = int(x[0]); continue
        if sec == 1 and re.fullmatch(r"1[01]\d{3}", x) and "T" not in r:
            r["T"] = int(x[2:]) / 10 * (-1 if x[1] == "1" else 1)
        if sec in (1, 3) and re.fullmatch(r"6\d{3}[1-9]", x):
            v = int(x[1:4]); r["P"][RP[x[4]]] = 0 if v == 990 else (v - 990) / 10 if v > 990 else float(v)
        if sec == 3 and re.fullmatch(r"91[01]\d\d", x):
            r["G"][x[:3]] = int(x[3:])
    if ir == "3":
        r["P"][0] = 0.0
    return r


def ogimet():
    print("\n### 4. Ogimet (SYNOP), România")
    t = get("https://www.ogimet.com/cgi-bin/getsynop?begin=202612230000&end=%s&state=Rom" % ACUM.strftime("%Y%m%d%H%M"), 120).decode("latin1")
    L = [x.split(",", 6) for x in t.splitlines()]; L = [x for x in L if len(x) == 7]; print("mesaje", len(L), "| început:", t[:120].replace("\n", " / "))
    for x in L[:3] + L[-3:]:
        print("   ", ",".join(x)[:230])
    C = collections.defaultdict(lambda: collections.Counter()); dif = collections.defaultdict(list)
    for w, y, mo, da, h, mi, m in L:
        r = synop(m)
        if not r or mi != "00":
            continue
        k = "%s-%s-%sT%s" % (y, mo, da, h); c = C[k]; c["st"] += 1; c["T"] += "T" in r; c["W"] += "W" in r; c["G"] += bool(r["G"])
        for z in r["P"]:
            c["P%d" % z] += 1
        a = S.get("0-20000-0-" + w, {}).get(k)
        if a:
            q = "bul" if len(a) > 9 else "eum"
            if "T" in r and a[2] is not None:
                dif[q, "T"].append(r["T"] - a[2])
            if "W" in r and a[0] is not None:
                dif[q, "W"].append((r["W"] - a[0]) * 3.6)
            if q == "eum" and 1 in r["P"] and a[4] is not None:
                dif[q, "P1"].append(r["P"][1] - a[4])
            if q == "eum" and 6 in r["P"]:
                hh = [e.obs_value(S["0-20000-0-" + w], datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=UTC) - timedelta(hours=i), "P") for i in range(6)]
                if None not in hh:
                    dif[q, "P6"].append(r["P"][6] - sum(hh))
    for k in sorted(C):
        print(k, dict(C[k]))
    for k, v in sorted(dif.items()):
        v = np.array(v); print("diferență Ogimet −", k, "n", len(v), "identice", int((abs(v) < .051).sum()), "medie %.3f MAE %.3f max %.2f" % (v.mean(), abs(v).mean(), abs(v).max()))


# 5. NOAA GHCNh: cât de recent e pentru România
def noaa():
    print("\n### 5. NOAA GHCNh")
    B = "https://noaa-ghcnh-pds.s3.amazonaws.com/"
    for q in ("hourly/access/by-year/2026/psv/GHCNh_RO", "hourly/access/by-year/2026/parquet/GHCNh_RO"):
        x = get(B + "?list-type=2&max-keys=1000&prefix=" + q).decode(); K = re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)", x); print(q, len(K), K[:2], K[-1:])
        if K and "psv" in q:
            for kk, _ in [k for k in K if "15420" in k[0] or "15310" in k[0]][:2] or K[:2]:
                a = get(B + kk).decode("utf-8", "replace").splitlines(); h = a[0].split("|"); z = [x.split("|") for x in a[1:]]
                ix = [n for n, c in enumerate(h) if c in ("DATE", "Year", "Month", "Day", "Hour", "temperature", "wind_speed", "wind_gust", "precipitation", "precipitation_3_hour", "precipitation_6_hour")]
                print("  ", kk[-40:], len(z), [h[i] for i in ix], [[r[i] for i in ix] for r in z[-3:]])


def acoperire():
    """ce stații are Ogimet și câte perechi expuse ar completa (24.12, 03–17 UTC); plus orele 11–20 UTC din 22.12"""
    t = get("https://www.ogimet.com/cgi-bin/getsynop?begin=202612221100&end=%s&state=Rom" % ACUM.strftime("%Y%m%d%H%M"), 120).decode("latin1"); O = {}
    for x in t.splitlines():
        x = x.split(",", 6)
        if len(x) == 7 and x[5] == "00" and synop(x[6]):
            O["0-20000-0-" + x[0], "%s-%s-%sT%s" % tuple(x[1:5])] = synop(x[6])
    nume = {str(a): b for a, b in zip(e.stations()[0], e.stations()[3])}
    st = sorted({k[0] for k in O}); print("\n### Stațiile Ogimet:", len(st), [(k[-5:], nume.get(k, "?")) for k in st])

    def val(w, h, v):
        r = O.get((w, h))
        if not r:
            return None
        if v in "TW":
            return r.get(v)
        if v == "G":
            return r["G"].get("911")
        if 0 in r["P"]:
            return 0.0
        if 1 in r["P"]:
            return r["P"][1]
        if 3 in r["P"]:                                  # ora sinoptică: 3 h minus cele două ore dinainte, ca în edr_parse
            if r["P"][3] == 0:
                return 0.0
            z = [val(w, (datetime.strptime(h, "%Y-%m-%dT%H") - timedelta(hours=i)).strftime("%Y-%m-%dT%H"), v) for i in (1, 2)]
            return None if None in z else max(0.0, round(r["P"][3] - sum(z), 1))
    n = dict.fromkeys(e.VARS, 0); n3 = dict.fromkeys(e.VARS, 0); gr = {}; ploi = 0
    for nm in os.listdir(e.ED):
        if nm.startswith("p_") and nm.endswith(".npz"):
            gr.setdefault(e.rulare(nm), []).append(e.citeste(os.path.join(e.ED, nm)))
    for rl, L in gr.items():
        d = e.uneste(L); P = e.cu_prognoza(d) & ~d["gata"]; ids = [str(x) for x in d["ids"]]
        for k in range(len(d["vt"])):
            h = e.hkey(e.from_ep_h(d["vt"][k]))
            if not "2026-12-24T03" <= h <= "2026-12-24T17" or e.bucket(rl.split("_")[0], int(d["lead"][k])) is None:
                continue
            for iv, v in enumerate(e.VARS):
                for q in np.nonzero(P[k, iv])[0]:
                    if val(ids[q], h, v) is not None:
                        n[v] += 1; n3[v] += h.endswith("T03")
    H = ["2026-12-24T%02d" % h for h in range(3, 18)]; ploi = sum((val(w, h, "P") or 0) >= .1 for w in st for h in H)
    print("perechi expuse pe care le-ar completa:", n, "| din care ora 03:", n3, "| ore-stație cu ploaie ≥ 0,1 mm:", ploi, "din", sum(val(w, h, "P") is not None for w in st for h in H))
    H = ["2026-12-22T%02d" % h for h in range(11, 21)]; print("22.12, orele 11–20: ore-stație", {v: sum(val(w, h, v) is not None for w in st for h in H) for v in e.VARS}, "din", len(st) * 10)
    a = [(val(w, h, "G") * 3.6, e.obs_value(S.get(w), datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=UTC), "G")) for w, h in O if "2026-12-23T00" <= h <= "2026-12-24T02" and val(w, h, "G") is not None]
    b = np.array([x - y for x, y in a if y is not None]); print("rafala 911 − EUMETNET (km/h): n", len(b), "identice", int((abs(b) < .1).sum()), "MAE %.2f max %.1f" % (abs(b).mean(), abs(b).max()) if len(b) else "", "| fără pereche EUMETNET:", sum(y is None for _, y in a))
    p = [(val(w, h, "P"), e.obs_value(S.get(w), datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=UTC), "P")) for w, h in O if "2026-12-23T00" <= h <= "2026-12-24T02"]
    p = [(x, y) for x, y in p if None not in (x, y)]; print("ploaia orei, cu orele sinoptice: n", len(p), "identice", sum(abs(x - y) < .051 for x, y in p), "max", max(abs(x - y) for x, y in p), "| cu ploaie", sum(y >= .1 for _, y in p))


incearca(acoperire)
