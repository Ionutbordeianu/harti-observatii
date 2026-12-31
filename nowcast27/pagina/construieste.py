"""Pagina „Nowcasting comparat”, numai din fișierele publicate de rulare: python construieste.py date_vara.json date_iarna.json IESIRE [SHA_COD] [RULAREA]
   Scrie IESIRE/index.html, app.js, data.json (varianta găzduită) și IESIRE/nowcasting-comparat.html (un singur fișier, se deschide fără internet)."""
import hashlib, json, os, sys
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.dirname(os.path.dirname(A))]
def main(fv, fi, ies, sha="?", rul="?"):
    from romania_contur import INELE; import texte
    bv, bi = (open(f, "rb").read() for f in (fv, fi)); V, W = json.loads(bv), json.loads(bi); h = lambda b: hashlib.sha256(b).hexdigest(); caz = []
    for c in V["cazuri"]: s, t, z = texte.caz(c); caz.append({"m": c["m"], "scurt": s, "titlu": t, "zona": z, "scoruri": c["scoruri"], "nasteri": c["nasteri"]})
    D = {"text": texte.text(V, W, "Cod %s, rularea %s. SHA-256 al datelor: vara %s, iarna %s. Câmpul candidatului este identic cu cel judecat în runda 5: %s din %s tabele." % (sha[:12], rul, h(bv), h(bi), (V["identitate"] or {}).get("egale"), (V["identitate"] or {}).get("total"))), "cazuri": caz, **{k: V[k] for k in ("car", "car1", "celule", "celule_global", "evolutie", "evolutie_apropiat", "nasteri", "cutii", "zile", "amprente", "identitate")}, "iarna": W["iarna"], "iarnaCaz": W["caz"], "harti": {**V["harti"], **W["harti"]}, "geo": {"la0": 48.50123, "la1": 43.17429, "lo0": 19.99416, "lo1": 31.20842, "contur": [[[round(p[0], 3), round(p[1], 3)] for p in I] for I in INELE]}}
    os.makedirs(ies, exist_ok=True); d = json.dumps(D, ensure_ascii=False, separators=(",", ":")); H, J = (open(os.path.join(A, f), encoding="utf-8").read() for f in ("index.html", "app.js"))
    for f, x in (("data.json", d), ("index.html", H.replace("<!--DATE-->", "")), ("app.js", J), ("nowcasting-comparat.html", H.replace('<!--DATE--><script src="app.js"></script>', "<script>window.DATE=" + d.replace("</", "<\\/") + "</script><script>" + J.replace("</script", "<\\/script") + "</script>"))): open(os.path.join(ies, f), "w", encoding="utf-8").write(x); print("PG|", f, len(x), h(x.encode()))
if __name__ == "__main__": main(*sys.argv[1:])
