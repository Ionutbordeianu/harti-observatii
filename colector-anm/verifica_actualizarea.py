"""Dovada ca actualizarea programului nu atinge arhiva. Il porneste ACTUALIZEAZA.cmd. Citeste arhiva; scrie numai actualizari.jsonl.
   python verifica_actualizarea.py inainte STARE.json [--radacina D:\\Meteo_Arhiva]
   python verifica_actualizarea.py dupa STARE.json --veche DOSARUL_VARIANTEI_VECHI [--radacina ...]"""
import argparse, hashlib, json, os, sys
import copie, masuri
from colector_anm import acum, iso


def octeti_manifest(d):
    b = open(os.path.join(d, "manifest.jsonl"), "rb").read(); return b[:b.rfind(b"\n") + 1]


def inainte(rad):
    R = {}
    for _, d in masuri.DOSARE:
        q = os.path.join(rad, d)
        if not os.path.isfile(os.path.join(q, "manifest.jsonl")): continue
        b = octeti_manifest(q); F = {}
        for r, _, L in os.walk(q):
            for n in L:
                p = os.path.join(r, n); s = os.stat(p); F[os.path.relpath(p, q).replace("\\", "/")] = [s.st_size, s.st_mtime_ns]
        R[d] = {"octeti": len(b), "sha256": hashlib.sha256(b).hexdigest(), "fisiere": F}
    return {"la": iso(acum()), "dosare": R}


def dupa(rad, I):
    """(rezumat, probleme): manifestele de dinainte sunt inceputul celor de acum, iar fiecare fisier din manifest exista si are SHA-256 din manifest"""
    n = o = 0; rau = []
    for d, v in I["dosare"].items():
        q = os.path.join(rad, d); b = octeti_manifest(q)
        if hashlib.sha256(b[:v["octeti"]]).hexdigest() != v["sha256"]: rau.append(d + ": istoricul manifestului s-a schimbat")
        for k, (h, oc, _) in copie.manifest(q)[1].items():
            p = os.path.join(q, k); n += 1
            if not os.path.isfile(p): rau.append("%s/%s: %s" % (d, k, "disparut" if k in v["fisiere"] else "lipsea si inainte de actualizare")); continue
            o += os.path.getsize(p)
            if copie.sha(p) != h: s = os.stat(p); rau.append("%s/%s: alt SHA-256 decat in manifest%s" % (d, k, ", dar neatins de actualizare" if v["fisiere"].get(k) == [s.st_size, s.st_mtime_ns] else ""))
    return {"fisiere": n, "octeti": o}, rau


def main(a=None):
    q = argparse.ArgumentParser(); q.add_argument("ce", choices=("inainte", "dupa")); q.add_argument("stare"); q.add_argument("--veche"); q.add_argument("--radacina", default=r"D:\Meteo_Arhiva"); a = q.parse_args(a)
    if not os.path.isdir(a.radacina): print("Nu exista inca arhiva in", a.radacina); return 0
    if a.ce == "inainte": I = inainte(a.radacina); json.dump(I, open(a.stare, "w", encoding="utf-8")); print("Starea arhivei dinainte: %d fisiere." % sum(len(v["fisiere"]) for v in I["dosare"].values())); return 0
    I = json.load(open(a.stare, encoding="utf-8")); r, rau = dupa(a.radacina, I); m = {"la": iso(acum()), "inainte_la": I["la"], "din": masuri.amprenta(a.veche) if a.veche else None, "in": masuri.amprenta(), "manifeste": len(I["dosare"]), **r, "probleme": rau[:50], "bun": not rau}
    with open(os.path.join(a.radacina, "actualizari.jsonl"), "a", encoding="utf-8") as f: f.write(json.dumps(m, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
    print("Programul: %s -> %s" % (masuri.nume_versiune(m["din"]), masuri.nume_versiune(m["in"]))); print("ARHIVA DUPA ACTUALIZARE: %d fisiere, %.2f GB, recitite cu SHA-256; probleme: %d" % (r["fisiere"], r["octeti"] / 1e9, len(rau))); [print("  PROBLEMA:", x) for x in rau[:20]]; return 5 if rau else 0


if __name__ == "__main__": sys.exit(main())
