"""Doar citește: RDT recent, toate avertizările nowcasting, rafale mari și grindină în ultimele ~48 h din WIS2."""
import collections, json, re, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import importlib.util, sys
src = open("surse_obs.py", encoding="utf-8").read(); exec(src[:src.index('sec("DWD", dwd)')]); P0 = P
def P(*a): print("S3|", *a, flush=True)
def rdt():
    G = "https://view.eumetsat.int/geoserver/wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=msg_fes:rdt&outputFormat=application/json"
    j = json.loads(ia(G + "&count=1&sortBy=time+D")[0]); P("cel mai recent RDT:", j["features"][0]["properties"] if j["features"] else None, "acum", acum.strftime("%F %H:%M"))
    s = ia("https://view.eumetsat.int/geoserver/msg_fes/rdt/ows?service=WMS&version=1.3.0&request=GetCapabilities")[0].decode(); m = re.search(r'<Dimension name="time"[^>]*default="([^"]+)"', s); P("WMS RDT ultim timp", m and m[1])
    for a, b in (("2026-07-01", "2026-07-08"),):
        q = urllib.parse.quote("time DURING %sT00:00:00Z/%sT00:00:00Z AND BBOX(the_geom,20.2,43.6,29.9,48.4)" % (a, b)); r = json.loads(ia(G + "&count=5&CQL_FILTER=" + q)[0]); P("RDT peste România", a, b, "număr", r.get("numberMatched", r.get("totalFeatures")), r["features"] and r["features"][0]["properties"])
def eveniment():
    H = "https://wis2globalcache.s3.amazonaws.com/"; PF = "data/ro-meteoromania/data/"; K, t = [], ""
    while True:
        s = ia(H + "?list-type=2&max-keys=1000&prefix=" + PF + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""))[0].decode(); K += re.findall(r"<Key>([^<]+)</Key><LastModified>[^<]+</LastModified><ETag>[^<]*</ETag>.*?<Size>(\d+)", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
        if not m: break
        t = m[1]
    P("fișiere", len(K), "octeți pe mesaj, medie", sum(int(z) for _, z in K) / max(1, len(K))); K = [k for k, _ in K]
    with ThreadPoolExecutor(24) as ex: B = list(ex.map(lambda k: ia(H + urllib.parse.quote(k))[0], K))
    R = {}
    for b in B:
        for r in dec(b):
            if "stationNumber" in r: R[r["stationNumber"], r["day"], r["hour"]] = r
    g = [r.get("rafală 60 min") for r in R.values() if r.get("rafală 60 min") is not None]; P("stație-ore", len(R), "rafală 1 h ≥15 m/s:", sum(x >= 15 for x in g), "≥20:", sum(x >= 20 for x in g), "≥25:", sum(x >= 25 for x in g), "stații cu ≥25:", sorted({s for (s, d, h), r in R.items() if (r.get("rafală 60 min") or 0) >= 25})); w = collections.Counter(r.get("fenomen prezent") for r in R.values()); hail = {k: v for k, v in w.items() if k in (27, 87, 88, 89, 90, 96, 99, 127, 174, 175, 176, 189, 193, 194, 196)}; P("coduri de grindină/măzăriche:", hail); P("oraje:", {k: v for k, v in w.items() if k and (91 <= k <= 99 or 190 <= k <= 196 or k in (17, 29, 126))}); P("ploaie/lapoviță/ninsoare/înghețată (raport de stație):", {n: sum(v for k, v in w.items() if k in c) for n, c in {"ploaie": {60,61,62,63,64,65,80,81,82,160,161,162,163,181,182,183,184}, "burniță": {50,51,52,53,54,55,150,151,152,153}, "înghețată": {56,57,66,67,154,155,156,164,165,166}, "lapoviță": {68,69,83,84,167,168}, "ninsoare": set(range(70,79)) | {85,86,170,171,172,173,185,186,187}}.items()}); P("ceață:", sum(v for k, v in w.items() if k and (42 <= k <= 49 or 130 <= k <= 135)))
sec("RDT", rdt); sec("Evenimente WIS2", eveniment)
