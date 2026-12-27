"""Publicarea produselor cu manifest versionat (EXPERIMENTAL: niciun flux operațional nu importă acest modul).

Ordinea: fișierele noi (nume după conținut) → recitire și verificare → manifestul versiunii → `manifest.json` schimbat dintr-o mișcare
(os.replace). O întrerupere în orice punct lasă `manifest.json` pe versiunea veche, întreagă. Fișierele versiunilor păstrate nu se ating.
La citire se verifică mărimea și SHA-256; dacă ultima versiune e stricată se întoarce cea mai nouă versiune întreagă, marcată `rezerva`."""
import hashlib, json, os, re
from datetime import timezone

SCHEMA = 1
PASTRATE = 3


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _scrie(p, b):
    os.makedirs(os.path.dirname(p), exist_ok=True); t = p + ".tmp"
    with open(t, "wb") as f:
        f.write(b); f.flush(); os.fsync(f.fileno())
    os.replace(t, p)


def _corp(m):
    return json.dumps({k: v for k, v in m.items() if k != "sha256"}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _versiuni(d):
    v = os.path.join(d, "versiuni")
    return sorted((int(m.group(1)) for m in (re.fullmatch(r"(\d+)\.json", f) for f in (os.listdir(v) if os.path.isdir(v) else [])) if m), reverse=True)


def _citeste(d, p):
    """manifestul întreg și verificat, împreună cu toate fișierele lui, sau None"""
    try:
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        if m["schema"] != SCHEMA or _sha(_corp(m)) != m["sha256"]:
            return None
        for x in m["produse"].values():
            with open(os.path.join(d, x["fisier"]), "rb") as f:
                b = f.read()
            if len(b) != x["octeti"] or _sha(b) != x["sha256"]:
                return None
        return m
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def ultima_valida(d):
    """(manifest, rezerva) sau (None, False); `rezerva` = manifest.json e stricat și s-a întors o versiune anterioară"""
    m = _citeste(d, os.path.join(d, "manifest.json"))
    if m:
        return m, False
    for v in _versiuni(d):
        m = _citeste(d, os.path.join(d, "versiuni", "%d.json" % v))
        if m:
            return m, True
    return None, False


def publica(d, produse, acum, proveniente):
    """produse = {id: (octeți, extensie, metadate)}; proveniente = {"commit": SHA, "rulare": id, ...}. Întoarce manifestul publicat."""
    if not produse:
        raise ValueError("nimic de publicat: rămâne ultima versiune")
    if not re.fullmatch(r"[0-9a-f]{40}", proveniente.get("commit", "")):
        raise ValueError("proveniența cere SHA-ul complet al codului rulat")
    P = {}
    for i, (b, ext, meta) in sorted(produse.items()):
        if not re.fullmatch(r"[a-z0-9_.-]+", i) or not re.fullmatch(r"[a-z0-9]+", ext) or not b:
            raise ValueError("produs greșit: %r" % i)
        h = _sha(b); f = "date/%s-%s.%s" % (i, h[:16], ext); p = os.path.join(d, f)
        if not os.path.exists(p) or _sha(open(p, "rb").read()) != h:
            _scrie(p, b)
        P[i] = {"fisier": f, "octeti": len(b), "sha256": h, "meta": meta}
    m = {"schema": SCHEMA, "versiune": max(_versiuni(d), default=0) + 1, "publicat": acum.astimezone(timezone.utc).isoformat(),
         "proveniente": proveniente, "produse": P}
    m["sha256"] = _sha(_corp(m)); b = json.dumps(m, ensure_ascii=False, indent=1).encode()
    pv = os.path.join(d, "versiuni", "%d.json" % m["versiune"]); _scrie(pv, b)
    if _citeste(d, pv) is None:
        os.remove(pv); raise OSError("versiunea nouă nu se verifică; rămâne cea veche")
    _scrie(os.path.join(d, "manifest.json"), b)
    _curata(d)
    return m


def _curata(d):
    """păstrează ultimele PASTRATE versiuni ÎNTREGI și fișierele lor"""
    tin, fis = [], set()
    for v in _versiuni(d):
        m = _citeste(d, os.path.join(d, "versiuni", "%d.json" % v)) if len(tin) < PASTRATE else None
        if m:
            tin.append(v); fis |= {x["fisier"] for x in m["produse"].values()}
        else:
            os.remove(os.path.join(d, "versiuni", "%d.json" % v))
    for f in os.listdir(os.path.join(d, "date")):
        if "date/" + f not in fis:
            os.remove(os.path.join(d, "date", f))
