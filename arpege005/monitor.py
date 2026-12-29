"""Pasul cu cheia: urmărește apariția rulărilor. python monitor.py <dosar> <stare anterioară.json sau -> <ore>. La fiecare 10 minute citește lista serviciului la ambele rezoluții;
   notează prima apariție și ora la care rularea are toate acoperirile celei dinainte; atunci descarcă selecția și îi verifică integritatea."""
import collections, datetime as dt, json, os, re, subprocess, sys, time
from client import Client, S005, S01
UTC = dt.timezone.utc


def pas(st, ids, acum):
    """actualizează starea cu identificatorii văzuți acum; întoarce rulările devenite complete. Rulările văzute la prima citire nu au latență măsurată"""
    n = collections.Counter(m[1] for i in ids if (m := re.search(r"___(\d{4}-[^_]+Z)", i))); gata = []; prima = not st
    for z in sorted(n):
        r = st.setdefault(z, {"vazut": None if prima else acum, "maxim": 0, "complet": None, "masurat": not prima}); r["maxim"] = max(r["maxim"], n[z])
        v = [x["maxim"] for q, x in st.items() if q < z and q[11:13] == z[11:13]] or [x["maxim"] for q, x in st.items() if q < z]
        if not r["complet"] and v and n[z] >= v[-1]: r["complet"] = acum; gata.append(z)
    return gata


if __name__ == "__main__":
    D, ANT, ORE = sys.argv[1], sys.argv[2], float(sys.argv[3]); os.makedirs(D, exist_ok=True); C = Client(); P = lambda *a: print("AM|", *[C.curat(x) for x in a], flush=True)
    if C.fel == "oauth2": sys.exit("Secretul este un token OAuth2 de circa o oră. Pentru monitorizare trebuie o cheie de tip „API Key”, cu valabilitate de cel puțin 7 zile.")
    S = json.load(open(ANT)) if os.path.exists(ANT) else {"005": {}, "01": {}, "citiri": [], "descarcari": {}}; T = time.time() + ORE * 3600
    while time.time() < T:
        for s, n in ((S005, "005"), (S01, "01")):
            c, b, t = C.cere(s, "GetCapabilities", [("language", "eng")]); acum = dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"); ids = set(re.findall(r"<(?:\w+:)?CoverageId>([^<]+)<", b.decode("utf8", "replace"))) if c == 200 else set(); S["citiri"].append([acum, n, c, round(t, 1), len(ids)])
            if c in (401, 403): json.dump(S, open(D + "/monitor.json", "w")); sys.exit("autentificare respinsă: cod %d" % c)
            if len(ids) < 1000: P(n, "citire respinsă: cod", c, "identificatori", len(ids)); continue
            for z in pas(S[n], ids, acum):
                r = S[n][z]; P(n, "rularea", z, "completă la", acum, "văzută la", r["vazut"], "măsurată" if r["masurat"] else "exista deja")
        for z in [z for z, r in S["005"].items() if r["complet"] and r["masurat"] and S["01"].get(z, {}).get("complet") and z not in S["descarcari"]]:
            q = subprocess.run([sys.executable, "-u", os.path.join(os.path.dirname(os.path.abspath(__file__)), "aduna.py"), D + "/" + z[:13], "una:" + z], capture_output=True, text=True); S["descarcari"][z] = {"cod": q.returncode, "la": dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}; P("descărcat", z, "cod", q.returncode, q.stdout[-400:])
        json.dump(S, open(D + "/monitor.json", "w"), indent=0); time.sleep(max(0, min(600, T - time.time())))
    P("consum: cereri", C.cereri, "coduri", dict(C.coduri), "MB %.1f" % (C.octeti / 1e6))
