"""Intrările judecății, verificate înaintea scorurilor (reauditul 9907b5a, punctul 3): python valideaza.py DOSAR_AI MODEL=MEMBRI,PAȘI[,PAS]:produse … Iese cu eroare dacă lipsește ceva. Nu calculează niciun scor.
   Toate cele 13 zile; aceleași ponderi, membri și pași în fiecare zi; fiecare emitere are toate produsele; forma și tipul; nicio valoare care să semene cu 65535; probabilitatea este un număr întreg de membri între 0 și MEMBRI și nu crește cu pragul."""
import collections, datetime as dt, glob, json, os, sys
import numpy as np
S = lambda *a: print("VA|", *a, flush=True); ZILE = ("2026-07-01", "2026-07-03", "2026-07-09", "2026-07-12", "2026-07-19", "2026-07-22", "2026-07-27", "2026-08-04", "2026-08-06", "2026-08-20", "2026-08-22", "2026-08-25", "2026-08-27")
def emiteri(zi): z = dt.datetime.fromisoformat(zi) + dt.timedelta(hours=6); return [(z + dt.timedelta(minutes=30 * k)).strftime("%Y%m%d%H%M") for k in range(48)]
def verifica(q, zi, membri, pasi, pas, prod, forma=(590, 877)):
    """→ (greșelile, câte emiteri au prognoză, ponderile)"""
    G = []; m = json.loads(str(q["meta"])); F = set(q.files); are = {k.split("_")[0] for k in F - {"meta"}}; lip = [e for e in emiteri(zi) if e not in are]; g = lambda *a: G.append(" ".join(map(str, a)))
    if m.get("membri") != membri: g("membri", m.get("membri"), "în loc de", membri)
    if m.get("pasi") != pasi or m.get("pas", 5) != pas: g("pași", m.get("pasi"), m.get("pas", 5))
    if sorted(lip) != sorted(m.get("fara_intrari", []) + m.get("fara_model", [])): g("emiteri lipsă nedeclarate:", sorted(set(lip) ^ set(m.get("fara_intrari", []) + m.get("fara_model", [])))[:5])
    if are - set(emiteri(zi)): g("emiteri în plus:", sorted(are - set(emiteri(zi)))[:5])
    for e in sorted(are & set(emiteri(zi))):
        for p in prod:
            k = e + "_" + p
            if k not in F: g("lipsește", k); continue
            a = q[k]
            if p == "prob":
                if a.shape != (pasi * pas // 15 if pas == 5 else -1, 3, forma[0] // 2, forma[1] // 2) or a.dtype.kind not in "iu": g(k, "formă", a.shape, a.dtype); continue
                if a.size and (int(a.max()) > membri): g(k, "peste numărul membrilor:", int(a.max()))
                if (a[:, 1:] > a[:, :-1]).any(): g(k, "probabilitatea crește cu pragul")
            elif a.shape != (pasi * 5 // pas,) + tuple(forma) or a.dtype != np.uint16: g(k, "formă", a.shape, a.dtype)
            elif int(a.max()) > 60000: g(k, "valoare peste 600 mm/h sau marcaj de lipsă:", int(a.max()))
    return G, len(are), m.get("sha256")
def main(dos, *cer):
    rau = 0
    for c in cer:
        n, r = c.split("="); a, prod = r.split(":"); a = [int(x) for x in a.split(",")]; a += [5] * (3 - len(a)); prod = prod.split(","); H = collections.Counter(); T = 0
        for z in ZILE:
            f = glob.glob("%s/**/%s_%s.npz" % (dos, n, z), recursive=True)
            if len(f) != 1: S(n, z, "FIȘIERE:", len(f)); rau += 1; continue
            G, k, h = verifica(np.load(f[0]), z, a[0], a[1], a[2], prod); H[h] += 1; T += k; rau += len(G); S(n, z, "emiteri", k, "din 48", "| BINE" if not G else "| GREȘELI %d: %s" % (len(G), G[:4]))
        if len(H) != 1: S(n, "PONDERI DIFERITE ÎNTRE ZILE", dict(H)); rau += 1
        S(n, "total emiteri", T, "din", 48 * len(ZILE), "| produse", prod, "| ponderi", [str(h)[:12] for h in H])
    S("VERDICT:", "INTRĂRI VALIDE" if not rau else "NEVALID, %d probleme" % rau); return rau
if __name__ == "__main__": sys.exit(1 if main(*sys.argv[1:]) else 0)
