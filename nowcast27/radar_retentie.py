"""Doar citește: cât timp ține ANM volumele polarimetrice native pe server, ce produse și ce mărimi. Pentru proba de ablație și pentru colectorul de pe D:."""
import collections, re, urllib.request as U, datetime as dt
from concurrent.futures import ThreadPoolExecutor
S = lambda *a: print("RR|", *a, flush=True); B = "https://opendata.meteoromania.ro/radar/"; H = {"User-Agent": "harti-observatii nowcast27 (cercetare)"}; tot = collections.Counter()
S("rădăcina:", re.findall(r'href="([^"?]+)"', U.urlopen(U.Request(B, headers=H), timeout=60).read().decode("latin-1"))); S("acum", dt.datetime.now(dt.timezone.utc))
for c in ("BAR", "MED", "BUC", "BOB", "CRA", "ORA", "TIM"):
    t = U.urlopen(U.Request(B + c + "/", headers=H), timeout=60).read().decode("latin-1"); L = re.findall(r'href="(%s_(\d{16})([A-Za-z]+)\.(\w+))"' % c, t); P = collections.defaultdict(list); [P[p + "." + e].append((ts, f)) for f, ts, p, e in L]; S(c, "fișiere", len(L), "| nume altfel:", [x for x in re.findall(r'href="([^"?]+)"', t) if not re.match(c + r"_\d{16}[A-Za-z]+\.\w+$", x)][:5], "| exemplu:", t[t.find(c + "_"):][:160].replace("\n", " ") if c == "BAR" else "")
    for p, x in sorted(P.items()):
        x.sort(); m = sorted({ts[:12] for ts, _ in x}); z = x[:: max(len(x) // 8, 1)][:8]
        def cap(f):
            with U.urlopen(U.Request(B + c + "/" + f, headers=H, method="HEAD"), timeout=60) as r: return int(r.headers["Content-Length"]), r.headers["Last-Modified"]
        with ThreadPoolExecutor(8) as ex: Q = list(ex.map(lambda q: cap(q[1]), z))
        md = sum(q[0] for q in Q) / len(Q); tot[p] += md; S("  ", p, "momente", len(m), m[0], "…", m[-1], "| MB mediu %.2f" % (md / 1e6), "| 288/zi: %.2f GB" % (md * 288 / 1e9), "| scris:", Q[-1][1])
S("7 radare, GB/zi:", {p: round(v * 288 / 1e9, 2) for p, v in tot.items()}, "total %.1f" % (sum(tot.values()) * 288 / 1e9))
