"""Pagina „Nowcasting cu AI”: python pagina.py date_ai.json IESIRE SHA RULAREA [texte.json]. Un singur fișier HTML; toate numerele vin din date"""
import hashlib, json, os, sys
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.environ.get("CONTUR", os.path.dirname(os.path.dirname(A)))]
def main(f, ies, sha, rul):
    from romania_contur import INELE
    b = open(f, "rb").read(); V = json.loads(b); caz = sorted({k.split("_")[0] for k in V["harti"]}); cs = V.get("caz_scor") or {}
    if not cs:                                                # o singură emitere: tabelul zilei este tabelul cazului
        assert len(caz) == 1 and V["nr"]["emiteri"] == 1
        for k, r in V["tabele"]["toate"].items(): d, L, n, p = k.split("|"); cs.setdefault("%s|%s|%s|%s" % (caz[0], L, n, d), [None] * 3)[{"0.5": 0, "2": 1, "5": 2}[p]] = [r["H"], r["M"], r["F"]]
    D = {"harti": V["harti"], "caz": caz, "cs": cs, "zile": V["zile"], "geo": {"la0": 48.50123, "la1": 43.17429, "lo0": 19.99416, "lo1": 31.20842, "contur": [[[round(p[0], 3), round(p[1], 3)] for p in I] for I in INELE]}, "sursa": "Cod %s, rularea %s. SHA-256 al datelor: %s." % (sha[:12], rul, hashlib.sha256(b).hexdigest())}
    os.makedirs(ies, exist_ok=True); H = open(os.path.join(A, "pagina.html"), encoding="utf-8").read(); open(os.path.join(ies, "index.html"), "w", encoding="utf-8").write(H.replace("/*DATE*/", "const D=" + json.dumps(D, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";")); print(caz, len(H))
if __name__ == "__main__": main(*sys.argv[1:])
