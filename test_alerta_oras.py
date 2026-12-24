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
print("OK")
