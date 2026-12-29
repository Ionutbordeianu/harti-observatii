"""Pas fără cheie: fișierele primite, decodate și cu ecCodes, bibliotecă independentă de cititorul din grib.py; manifestele și SHA-256; punctele comune ale celor două grile."""
import glob, hashlib, json, os, sys
import numpy as np, eccodes as ec
from cerut import cerute, cheie, valideaza
from colectare import fisier
D = sys.argv[1]; P = lambda *a: print("AD|", *a, flush=True); rau = []; tot = 0; dif = 0.; com = []
for p in sorted(glob.glob(D + "/**/manifest_*.json", recursive=True)):
    M = json.load(open(p)); z = M["rulare"]; d = os.path.dirname(p); val = 0; X = {}
    for n, v, h in cerute():
        r = M["campuri"][cheie(n, v, h)]
        if r["stare"] != "valid": continue
        b = open(fisier(d, z, n, v, h), "rb").read(); q = valideaza(b, n, z, v, h, valori=True); i = ec.codes_new_from_message(b); g = lambda k: ec.codes_get(i, k); x = ec.codes_get_values(i); e = float(abs(x - np.array(q["valori"])).max()); dif = max(dif, e)
        ok = hashlib.sha256(b).hexdigest() == r["sha256"] and e < 1e-3 * max(1, abs(x).max()) * 1e-3 and (g("Ni"), g("Nj")) == (q["ni"], q["nj"]) and "%d%02d" % (g("dataDate"), g("dataTime") // 100) == z[:13].replace("-", "").replace("T", "") and (g("discipline"), g("parameterCategory"), g("parameterNumber")) == q["parametru"] and g("numberOfMissing") == 0
        ok or rau.append("%s %s" % (z, cheie(n, v, h))); val += 1; X[n, v, h] = x.reshape(q["nj"], q["ni"]); ec.codes_release(i)
    for (n, v, h), a in X.items():
        if n == "005" and v == "tp" and ("01", v, h) in X: com.append(float(abs(a[::2, ::2] - X["01", v, h]).max()))
    tot += val; P(z, "valide", val, "din", len(cerute()), "| manifest complet:", M["complet"], "| lipsuri:", {k: r["motiv"] for k, r in M["campuri"].items() if r["stare"] != "valid"} or "niciuna")
P("câmpuri", tot, "| diferența maximă ecCodes – cititorul propriu: %.3g" % dif, "| ploaia, puncte comune 0,05/0,1: diferență maximă %.4f mm în %d câmpuri" % (max(com, default=-1), len(com)), "|", "PICĂ " + str(rau[:5]) if rau or not tot else "toate concordă"); sys.exit(bool(rau) or not tot)
