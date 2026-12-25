"""Doar citește: notificările WIS2 ale ANM de la un Global Broker (cont public documentat de OMM: everyone/everyone), față de fișierele din cache-ul AWS."""
import collections, json, re, ssl, time, urllib.parse, urllib.request
import paho.mqtt.client as mqtt
from datetime import datetime, timezone
M = []; ok = []
def conectat(c, u, f, rc, p=None): ok.append(str(rc)); c.subscribe([("origin/a/wis2/ro-meteoromania/#", 1), ("cache/a/wis2/ro-meteoromania/#", 1)])
def mesaj(c, u, m):
    try: M.append((time.time(), m.topic.split("/")[0], json.loads(m.payload)))
    except Exception as e: print("L| necitit", e)
C = []
for h in ("globalbroker.meteo.fr", "wis2globalbroker.nws.noaa.gov"):
    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5); c.username_pw_set("everyone", "everyone"); c.tls_set(cert_reqs=ssl.CERT_REQUIRED); c.on_connect = conectat; c.on_message = mesaj; c.connect(h, 8883, 60); c.loop_start(); C.append(c); print("L| conectat", h)
    except Exception as e: print("L| ", h, type(e).__name__, e)
t0 = time.time()
while C and time.time() - t0 < 62 * 60: time.sleep(5)
for c in C: c.loop_stop()
print("L| conexiuni", ok, "mesaje", len(M), collections.Counter(t for _, t, _ in M))
if M: print("L| exemplu", json.dumps(M[0][2])[:1800])
D = {}
for t, top, j in M:
    if top == "origin": D[j["id"]] = (j["properties"].get("pubtime"), j["properties"].get("data_id"), [(l.get("rel"), l["href"].rsplit("/", 1)[1]) for l in j.get("links", [])], j["properties"].get("integrity", {}).get("value"), j["properties"].get("datetime"))
G = collections.defaultdict(list)
for v in D.values(): G[v[1]].append(v)
print("L| origine:", len(D), "notificări,", len(G), "data_id; repetate", sum(len(v) > 1 for v in G.values()), "legături", collections.Counter(r for v in D.values() for r, _ in v[2]))
for k, v in [x for x in G.items() if len(x[1]) > 1][:12]: print("L| repetat", k.rsplit("/", 1)[-1], sorted((a[0], a[2], (a[3] or "")[:12]) for a in v))
H = "https://wis2globalcache.s3.amazonaws.com/"; K, t = [], ""
while True:
    s = urllib.request.urlopen(H + "?list-type=2&max-keys=1000&prefix=data/ro-meteoromania/" + ("&continuation-token=" + urllib.parse.quote(t, safe="") if t else ""), timeout=60).read().decode()
    K += re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified><ETag>([^<]*)</ETag>", s); m = re.search(r"<NextContinuationToken>([^<]+)", s)
    if not m: break
    t = m.group(1)
F = collections.defaultdict(list)
for k, lm, e in K:
    m = re.match(r"(WIGOS_[\d-]+?_\d{8}T\d{6})", k.rsplit("/", 1)[1])
    if m: F[m.group(1)].append((lm, k.rsplit("/", 1)[1], e[-12:-6]))
def ts(x): return datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp()
d, ordine, rau, lipsa = [], 0, [], 0
for did, V in G.items():
    m = re.search(r"(WIGOS_[\d-]+?_\d{8}T\d{6})", did); L = sorted(F.get(m.group(1), [])) if m else []; V.sort()
    if not L: lipsa += 1; continue
    d.append(ts(L[-1][0]) - ts(V[-1][0]))
    if len(V) > 1:
        ordine += 1
        if abs(d[-1]) > 120: rau.append((did.rsplit("/", 1)[-1], [v[0] for v in V], L))
d.sort()
if d: print("L| LastModified (ultima versiune) − pubtime ANM (ultima notificare), s: min %.0f, mediana %.0f, max %.0f; perechi %d; cu versiuni repetate %d; nepotrivite %s; fără fișier în cache %d" % (d[0], d[len(d) // 2], d[-1], len(d), ordine, rau[:5], lipsa))
