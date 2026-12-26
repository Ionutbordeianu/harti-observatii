"""Doar citește: WIS2 activ în producție. Valorile publicate, comparate cu mesajele BUFR originale ale ANM, decodate aici cu ecCodes (nu cu wis2.py).
python verifica_activare.py <paginile gh-pages> (în starea producției)"""
import collections, glob, json, math, os, re, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import eccodes as ec, numpy as np
from schimb import apply_products
if os.path.exists("_produse/complet"): apply_products(os.getcwd())
P = sys.argv[1]; rau = []; U = timezone.utc; acum = datetime.now(U)
def v(ce, ok, det=""): print("ACT| %s %s%s" % ("✅" if ok else "❌", ce, " — %s" % (det,) if det != "" else "")); ok or rau.append(ce)
def js(p): t = open(p, encoding="utf-8").read(); return json.loads(t[t.index("=", t.index("window.")) + 1:].strip().rstrip(";"))
H = "https://wis2globalcache.s3.amazonaws.com/"; PF = "data/ro-meteoromania/data/core/weather/surface-based-observations/synop/WIGOS_"
def ia(u):
    for k in range(5):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=60).read()
        except Exception as e: er = e
    raise er
G, tok = collections.defaultdict(list), ""
while True:
    s = ia(H + "?list-type=2&max-keys=1000&prefix=" + PF + ("&continuation-token=" + urllib.parse.quote(tok, safe="") if tok else "")).decode()
    for k, lm in re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>", s):
        m = re.search(r"WIGOS_(?:0-20000-0|0-642-20000)-(15\d{3})_(\d{4})(\d\d)(\d\d)T(\d\d)0000", k); q = re.search(r"-(\d{10}\.\d+)\.bufr4$", k)
        if m: G[m[1], "%s-%s-%sT%s" % m.groups()[1:]].append((lm, float(q[1]) if q else 0., k))
    m = re.search(r"<NextContinuationToken>([^<]+)", s)
    if not m: break
    tok = m[1]
def dec(b):
    h = ec.codes_new_from_message(b); ec.codes_set(h, "unpack", 1); it = ec.codes_bufr_keys_iterator_new(h); r = {}; tp = None; dt = {}
    while ec.codes_bufr_keys_iterator_next(it):
        k = ec.codes_bufr_keys_iterator_get_name(it); n = re.sub(r"^#\d+#", "", k)
        if n not in ("timePeriod", "maximumWindGustSpeed", "totalPrecipitationOrTotalWaterEquivalent", "airTemperature", "windSpeed", "year", "month", "day", "hour", "minute", "stationNumber", "blockNumber"): continue
        x = ec.codes_get(h, k); x = None if x in (ec.CODES_MISSING_DOUBLE, ec.CODES_MISSING_LONG) else x
        if n == "timePeriod": tp = x
        elif n in ("year", "month", "day", "hour", "minute", "stationNumber", "blockNumber"): dt.setdefault(n, x)
        elif x is None: pass
        elif n == "maximumWindGustSpeed" and tp == -60: r.setdefault("g", x)
        elif n == "windSpeed" and tp == -10: r.setdefault("w", x)
        elif n == "airTemperature": r.setdefault("t", x - 273.15)
        elif n.startswith("totalPrec") and tp == -1: r.setdefault("pr", 0. if -.11 < x < 0 else x)
    ec.codes_release(h); return "%02d%03d" % (dt["blockNumber"], dt["stationNumber"]), "%04d-%02d-%02dT%02d" % (dt["year"], dt["month"], dt["day"], dt["hour"]), dt["minute"], r
K = {g: sorted(x)[-1] for g, x in G.items()}
with ThreadPoolExecutor(24) as ex: B = list(ex.map(lambda x: ia(H + urllib.parse.quote(x[2])), K.values()))
O, gresit = {}, []
for g, b in zip(K, B):
    s, t, mi, r = dec(b); O[g] = r; (s, t, mi) == (*g, 0) or gresit.append((g, s, t, mi))
v("ora și stația din mesaj = cele din nume, minutul 00", not gresit, "%d mesaje originale, %s … %s; %s" % (len(O), min(t for _, t in O), max(t for _, t in O), gresit[:3]))
S = js(P + "/data/stations.js"); M = js(P + "/data/meta.js"); ids = [x[0] for x in S["st"]]; nume = {x[0]: x[1] for x in S["st"]}; A = json.load(open("arhiva_orara.json", encoding="utf-8")); pub = datetime.strptime(M["updated"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=U)
print("ACT| observațiile publicate: actualizate %s, marcate WIS2 %s, ore %s … %s" % (M["updated"], M.get("wis2"), min(S["h"]), max(S["h"])))
def rot(x, n): return None if x is None else math.floor(x * 10 ** n + .5) / 10 ** n
SCH = {"pr": (4, "pr", 1, 1, "precipitații"), "g": (1, "g", 3.6, 0, "rafale"), "w": (0, "w", 3.6, 0, "vânt"), "t": (2, "t", 1, 1, "temperatură")}
for f, (i, c, fa, nz, nm) in SCH.items():
    C = collections.Counter(); dif, eud, lip, inv = [], [], [], []; sp = so = 0.
    for t, z in S["h"].items():
        for j, s in enumerate(ids):
            y = z[f][j]; x = (A.get(s) or {}).get(t) or []; eu = x[i] if len(x) > i and len(x) <= 9 else None; g = (s[-5:], t); w = O.get(g, {}).get(c)
            if eu is not None:
                C["EUMETNET"] += 1; (y is None or abs(y - eu * fa) > .5 * 10 ** -nz + 1e-6) and eud.append((s, t, y, eu)); continue
            if g not in O: C["fără mesaj original disponibil, cu valoare" if y is not None else "fără mesaj și fără valoare"] += 1; continue
            if w is None: C["lipsă și în original"] += y is None; y is not None and (C.update(["din buletin"]) if len(x) > 9 and x[i] is not None else inv.append((s, t, y))); continue
            if y is None: (C.update(["mesaj sosit după publicare"]) if datetime.strptime(K[g][0][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=U) > pub - timedelta(minutes=6) else lip.append((s, t, round(w * fa, 1)))); continue
            C["comparate cu originalul"] += 1; sp += y; so += w * fa
            if abs(y - w * fa) > .5 * 10 ** -nz + 1e-3: dif.append((nume[s], t, y, round(w * fa, 2), "buletin" if len(x) > 9 and x[i] is not None and abs(y - x[i] * fa) < .51 else ""))
    v("%s: fiecare valoare publicată = mesajul original" % nm, not dif and not inv, "%s; suma publicată %.1f, originală %.1f; diferite %d %s; fără corespondent %d %s" % (dict(C), sp, so, len(dif), dif[:4], len(inv), inv[:3])); v("%s: EUMETNET are prioritate" % nm, not eud, "%d valori EUMETNET, diferite %d %s" % (C["EUMETNET"], len(eud), eud[:3]))
    lo = collections.Counter(t for _, t, _ in lip); print("ACT|      %s existente în original și încă nepublicate: %d, pe ore %s" % (nm, len(lip), dict(sorted(lo.items())[-6:])))
v("nicio oră din viitor; ora stațiilor e cea reală", max(S["h"]) <= acum.strftime("%Y-%m-%dT%H"), max(S["h"]))
g = next(s for s in ids if nume[s].startswith("Gala")); ore = sorted(S["h"])[-4:]; print("ACT| Galați, ultimele ore (UTC), publicat | original:", [(t[8:], S["h"][t]["pr"][ids.index(g)], S["h"][t]["g"][ids.index(g)], "|", O.get((g[-5:], t), {}).get("pr"), rot(O.get((g[-5:], t), {}).get("g", float("nan")) * 3.6, 1) if "g" in O.get((g[-5:], t), {}) else None) for t in ore])
t = open("arhiva_orara.json", encoding="utf-8").read(); v("arhiva orară oficială nu conține WIS2", "wis2:" not in t)
W = json.load(open("drumuri_date/wis2/arhiva.json")) if os.path.exists("drumuri_date/wis2/arhiva.json") else {}; print("ACT| arhiva WIS2 din producție: %d ore, %d mesaje, %s … %s" % (len(W), sum(map(len, W.values())), min(W, default="–"), max(W, default="–")))
x = [f for f in glob.glob("drumuri_date/evaluare*/**", recursive=True) if "wis2" in f.lower()]; v("evaluarea oficială nu are fișiere WIS2", not x, x[:3])
f, m = js(P + "/radar/frames.js"), js(P + "/radar/mg_index.js"); vr = lambda q: (acum - datetime.strptime(q.replace("Z", "") if len(q) < 18 else q[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=U)).total_seconds() / 60
print("ACT| radar: %d cadre, ultimul %s (%.0f min), marcate WIS2 %d; 0–8 h emisă %s, marcată %s" % (len(f["frames"]), f["frames"][-1]["t"], vr(f["frames"][-1]["t"]), sum(bool(q.get("wis2")) for q in f["frames"]), m.get("issue"), m.get("wis2"))); v("radarul e actual", vr(f["frames"][-1]["t"]) < 30)
v("ultimele cadre WIS2 au valorile de bază pentru evaluare (se păstrează 6, se folosește ultimul)", all(os.path.exists("radar_cache/wis2_baza_%s.dat" % q["key"]) for q in f["frames"][-5:-1] if q.get("wis2")), sorted(x[-16:-4] for x in glob.glob("radar_cache/wis2_baza_2*.dat")))
for q in ():
    if q.get("wis2") and not os.path.exists("radar_cache/wis2_baza_%s.dat" % q.get("key", q["t"].replace("-", "").replace("T", "").replace(":", "").rstrip("Z"))): rau.append("lipsește baza cadrului"); print("ACT| ❌ cadru WIS2 fără valorile de bază", q["t"]); break
for d in ("drumuri", "drumuri_tara"): q = js(P + "/%s/index.js" % d); print("ACT| %s: actualizat %s, analiza %s, sursa %s" % (d, q["updated"], q["an"], q.get("an_src"))); v("%s: pagina e actuală" % d, vr(q["updated"]) < 75)
q = js(P + "/inundatii/tara/index.js"); print("ACT| viituri: actualizat %s, ploaia %s, WIS2 %s, sol %s, văi pe clase acum %s, semnal %s" % (q["updated"], q["frame"], q.get("wis2"), q["semnale"].get("sol"), q["rezumat"][0]["vai"], q["rezumat"][0]["semnal"].get("so"))); v("viituri: pagina e actuală", vr(q["updated"]) < 90)
# Oltenița: ploaia din 5 zile la stație și semnalul din jur
s = next(s for s in ids if nume[s].startswith("Olten")); st = S["st"][ids.index(s)]; t0 = datetime.strptime(q["semnale"]["sol"].get("pana", q["frame"])[:13], "%Y-%m-%dT%H"); KO = [(t0 - timedelta(hours=h)).strftime("%Y-%m-%dT%H") for h in range(120)]
eu = {k: r[4] for k in KO for r in [(A[s].get(k) or [None] * 5)] if len(r) > 4 and r[4] is not None}; wi = {k: W[k][s[-5:]]["r"][4] for k in KO if k not in eu and s[-5:] in W.get(k, {}) and W[k][s[-5:]]["r"] and W[k][s[-5:]]["r"][4] is not None}; co = {k: O[s[-5:], k].get("pr") for k in KO if (s[-5:], k) in O}
print("ACT| Oltenița %s: 5 zile până la %s UTC: EUMETNET %.1f mm în %d ore, WIS2 %.1f mm în %d ore, fără măsurătoare %d ore; originale disponibile %.1f mm; diferențe %s" % (s, t0, sum(eu.values()), len(eu), sum(wi.values()), len(wi), 120 - len(eu) - len(wi), sum(x or 0 for x in co.values()), [(k, wi[k], co[k]) for k in wi if k in co and abs(wi[k] - (co[k] or 0)) > .051])); print("ACT|      ore cu ploaie:", {k[5:]: z for k, z in sorted({**eu, **wi}.items()) if z})
import radar_galati as rg
import gzip
b = gzip.decompress(open(P + "/inundatii/tara/f_000.dat", "rb").read()); n = int.from_bytes(b[4:8], "little"); hd = json.loads(b[8:8 + n]); print("ACT|      antet hartă viituri:", str(hd)[:300])
if os.path.isdir("_w24"):                                  # orele care nu mai sunt în cache-ul OMM, din mesajele salvate pe 25.12
    L = collections.defaultdict(list); V = {}
    for p in glob.glob("_w24/WIGOS_*"):
        a = re.search(r"-(15\d{3})_(\d{4})(\d\d)(\d\d)T(\d\d)0000", p); z = re.search(r"-(\d{10}\.\d+)\.bufr4$", p)
        if a: L[a[1], "%s-%s-%sT%s" % a.groups()[1:]].append((float(z[1]) if z else 0., p))
    for g_, x in L.items():
        if "2026-12-24T03" <= g_[1] < "2026-12-25T12": V[g_] = dec(open(sorted(x)[-1][1], "rb").read())[3]
    o_ = [(k, V[s[-5:], k]["pr"]) for k in KO if (s[-5:], k) in V and k not in eu and k not in wi and "pr" in V[s[-5:], k]]
    print("ACT| Oltenița, ore lipsă din producție, dar salvate pe 25.12: %d ore, %.1f mm: %s; total cu ele %.1f mm" % (len(o_), sum(x for _, x in o_), {k[5:]: x for k, x in sorted(o_) if x}, sum(eu.values()) + sum(wi.values()) + sum(x for _, x in o_)))
    ap = collections.Counter(); pu = collections.Counter()
    for (s_, k), x in V.items():
        if k in S["h"]:
            for j, q_ in enumerate(ids):
                if q_[-5:] == s_:
                    for c in ("pr", "g"): ap[k, c] += c in x; pu[k, c] += S["h"][k][c][j] is not None
    print("ACT| 24.12 – 25.12, valori în mesajele salvate / publicate acum (ploaie; rafale):", {k[5:]: "%d/%d; %d/%d" % (ap[k, "pr"], pu[k, "pr"], ap[k, "g"], pu[k, "g"]) for k in sorted({k for k, _ in ap}) if ap[k, "pr"] - pu[k, "pr"] > 5})
print("ACT| REZULTAT:", "PICĂ " + "; ".join(rau) if rau else "TOTUL TRECE"); sys.exit(bool(rau))
