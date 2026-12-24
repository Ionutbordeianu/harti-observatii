"""mesajele de pe telefon pentru municipiu (fără trimitere reală)"""
import os, json, tempfile, urllib.request, io
import drumuri as d, oras_galati as o
os.environ["NTFY_TOPIC"] = "test-local"; d.ALERT_FL = os.path.join(tempfile.mkdtemp(), "a.json"); M = []
class R(io.BytesIO):
    pass
urllib.request.urlopen = lambda q, timeout=0: (M.append(json.loads(q.data)), R(b"ok"))[1]
P = [[12.8, 18.6, 26.2], [16.4, 23.7, 33.3], [19.9, 28.6, 39.9], [23.4, 33.2, 46.1], [25.5, 35.9, 49.6]]
def g(niv, mm=(5, 9, 21, 22, 22), ct=0, ff=0):
    row = lambda L, n: {"L": L, "t": "2027-06-01T1%d:00Z" % (L // 60), "niv": n, "mm": list(mm)}
    return {"inundatii": [{"L": 0, "t": "2027-06-01T10:00Z", "ff_max": ff, "pl_max": 0, "plp_max": 0}],
            "oras": {"rows": [row(0, 0), row(120, niv)], "niv": o.NIV, "durate": list(o.D), "praguri": P, "continua": {"niv": ct, "peste_min": 30}}}
T = [1e6]; d.time.time = lambda: T[0]
def go(x): n = len(M); d.alert_flood(x, None); return M[-1] if len(M) > n else None
assert go(g(0)) is None
a = go(g(1)); print(a["title"], "|", a["message"]); assert "atenție" in a["title"] and a["priority"] == 3
assert go(g(1)) is None and go(g(0)) is None                      # nu repetă, nu anunță imediat că a trecut
T[0] += 600; assert go(g(1)) is None                                # revine în mai puțin de o oră: tăcere
b = go(g(2, (10, 24, 30, 30, 30))); print(b["title"], "|", b["message"]); assert b["priority"] == 4
assert go(g(0)) is None; T[0] += 3700; c = go(g(0)); print(c["title"]); assert "a trecut" in c["title"]; assert go(g(0)) is None
e = go(g(0, ct=2)); print(e["title"], "|", e["message"]); assert "Dacă ploaia continuă" in e["message"]
f = go(g(0, ff=2, ct=2)); assert "Viituri rapide" in f["message"]
print("OK 1")
# fără pluviometre: un singur calcul nu trimite nimic; al doilea trimite, marcat neconfirmat, cu treapta cea mai mică din cele două
import json as _j
_j.dump({"lvl": 0}, open(d.ALERT_FL, "w"))
def np_(ff, pluv=0):
    x = g(0, ff=ff); x["inund_max"] = {"lat": 45.716, "lon": 27.88, "mm": 42.7, "h": 4, "t": "2027-06-01T10:00Z", "ore_obs": 4, "ore_pluv": pluv}; return x
T[0] += 1e5; assert go(np_(5)) is None; T[0] += 60; assert go(np_(5)) is None
T[0] += 900; h = go(np_(1)); print(h["title"], "|", h["message"]); assert h["title"].startswith("Neconfirmat") and "5 ani" in h["title"] and h["priority"] == 3
T[0] += 900; assert go(np_(1)) is None
_j.dump({"lvl": 0}, open(d.ALERT_FL, "w")); k = go(np_(2, 2)); print(k["title"]); assert not k["title"].startswith("Neconf") and k["priority"] == 4 and "42,7 mm în 4 h" in k["message"]
_j.dump({"lvl": 0}, open(d.ALERT_FL, "w")); T[0] += 1e5; assert go(np_(5)) is None; T[0] += 900; assert go(np_(0)) is None; T[0] += 5000; assert go(np_(0)) is None
print("OK 2")
