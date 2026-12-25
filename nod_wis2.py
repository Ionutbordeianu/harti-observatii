"""Doar citește: registrul public OMM al nodurilor WIS2 operaționale (tabelul din pagina oficială)."""
import json, re, urllib.parse, urllib.request
def ia(u):
    try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read().decode("utf-8", "replace")
    except Exception as e: return "EROARE %s" % e
seen = set()
def item(i, ad=0):
    if i in seen or ad > 3: return
    seen.add(i); m = ia("https://www.arcgis.com/sharing/rest/content/items/%s?f=json" % i)
    try: j = json.loads(m); print("N| item", i, j.get("title"), j.get("type"), j.get("owner"), j.get("url"), __import__("time").strftime("%F", __import__("time").gmtime((j.get("modified") or 0) / 1000)))
    except Exception: print("N| item", i, m[:120]); return
    if j.get("url") and "Server" in j["url"]: strat(j["url"])
    d = ia("https://www.arcgis.com/sharing/rest/content/items/%s/data?f=json" % i)
    for u in sorted(set(re.findall(r'https://[^"\\ ]+/(?:Feature|Map)Server(?:/\d+)?', d))): strat(u)
    for k in sorted(set(re.findall(r'"itemId"\s*:\s*"([0-9a-f]{32})"', d))): item(k, ad + 1)
def strat(u):
    if u in seen: return
    seen.add(u); L = [u] if re.search(r"/\d+$", u) else ["%s/%d" % (u, x["id"]) for x in (json.loads(ia(u + "?f=json")) if ia(u + "?f=json")[:1] == "{" else {}).get("layers", []) + (json.loads(ia(u + "?f=json")) if ia(u + "?f=json")[:1] == "{" else {}).get("tables", [])]
    for l in L:
        s = ia(l + "/query?where=1%3D1&outFields=*&returnGeometry=false&f=json&resultRecordCount=2000")
        try: F = json.loads(s).get("features", [])
        except Exception: continue
        R = [f["attributes"] for f in F if re.search(r"romania|meteoromania", json.dumps(f), re.I)]; print("N| strat", l, len(F), "rânduri; România:", json.dumps(R, ensure_ascii=False)[:1500])
for i in ("b91b4898242c483bb9eb1a7af3be0718", "df84adefceb142a2a41f4216aa3785f6"): item(i)
