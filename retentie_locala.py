"""Regulile arhivei de pe E:, NUMAI simulare: spune ce ar păstra și ce ar propune; nu are nicio funcție care șterge, iar rezultatul nu este o
listă autorizată.

    simuleaza({"complet": True, "fisiere": [...]}, liber, acum)

Un fișier: "cale" (relativă la rădăcina arhivei), "octeti", "sha256", "clasa", "creat" (ISO, cu fus) și, după caz:
  "copii"      [{"suport", "sha256", "verificat_la"}]: alte exemplare, pe alte suporturi decât E:, citite înapoi și cu aceeași sumă
  "refacere"   la derivate, dovada că refacerea dă același rezultat (_refacere)
  "acoperire"  la copii complete, dovada că tot ce este unic în ele există în altă parte (_acoperire)
  "activ", "modificat"   la .part

  protejate mereu   ora_ploaie, episod, evaluare, validare, manifest, original, restaurare, necunoscut
  copie_completa    INVARIANT: ultimele 2 fișiere și ultimele 2 conținuturi distincte nu apar niciodată în vreo propunere, nici cu acord;
                    celelalte numai la 90 GB, cu "acoperire" și cu alt exemplar întreg pe alt suport
  derivat           numai la 90 GB, cu "refacere"
  temporar          după 7 zile;  .part după 48 h de la ultima modificare și numai dacă este declarat inactiv
  dublură           același sha256 și aceeași mărime: rămâne un exemplar care se află în mulțimea FINALĂ păstrată. Dacă printre exemplare este unul
                    protejat, celelalte se arată separat, „cu acord”

Un singur rând nevalid sau un inventar incomplet: niciun plan și niciun octet liber declarat, fiindcă ocuparea reală nu se cunoaște.
La 80 GB se avertizează, la 90 GB se propune până sub 80 GB, la 100 GB sau sub 20 GB liberi nu se mai scrie."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

import retentie as R

PROTEJATE = {"ora_ploaie", "episod", "evaluare", "validare", "manifest", "original", "restaurare", "necunoscut"}
CLASE = PROTEJATE | {"copie_completa", "derivat", "temporar", "part"}
COPII_PASTRATE = 2
VECHIME_DOVADA = timedelta(days=180)
_HEX = re.compile(r"[0-9a-f]{64}")
_REZERVATE = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.I)


class InventarNevalid(ValueError):
    pass


def sha(x):
    x = x.lower() if isinstance(x, str) else ""
    return x if _HEX.fullmatch(x) else None


def cale(x):
    """calea relativă canonică; ValueError dacă iese din rădăcină sau nu poate fi un nume Windows"""
    if not isinstance(x, str) or not x or x[0] in "/\\":
        raise ValueError("cale absolută sau lipsă")
    p = unicodedata.normalize("NFC", x).replace("\\", "/").split("/")
    for s in p:
        if s in ("", ".", "..") or s[-1] in ". " or re.search(r'[<>:"|?*\x00-\x1f]', s) or _REZERVATE.fullmatch(s):
            raise ValueError("cale nepermisă: %r" % x)
    return "/".join(p)


def data(x, acum):
    try:
        t = datetime.fromisoformat(x.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return t if t.tzinfo and t <= acum + timedelta(hours=1) else None


def _numar(x, minim=0):
    return type(x) is int and x >= minim


def _suporturi(L, s, acum):
    """suporturile distincte, altele decât E:, pe care exemplarul cu suma s a fost citit și găsit bun de curând"""
    r = set()
    for c in L if isinstance(L, list) else ():
        if isinstance(c, dict) and isinstance(c.get("suport"), str) and c["suport"].strip() and sha(c.get("sha256")) == s:
            t = data(c.get("verificat_la"), acum); n = c["suport"].strip().casefold().rstrip(":\\/")
            if t and acum - t <= VECHIME_DOVADA and n != "e": r.add(n)
    return r


def _refacere(f, dupa_sha, acum):
    """derivatul se poate reface identic: rezultatul probei are suma fișierului, algoritmul și mediul sunt fixate, iar toate dependențele sunt în
    arhivă, într-o clasă protejată"""
    d = f.get("refacere")
    if not isinstance(d, dict) or sha(d.get("rezultat_sha256")) != f["sha256"] or not data(d.get("verificat_la"), acum) or not d.get("rulare"):
        return False
    a, dep = d.get("algoritm"), d.get("dependente")
    if not isinstance(a, dict) or not a.get("depozit") or not re.fullmatch(r"[0-9a-f]{40}", str(a.get("commit"))) or not sha(a.get("mediu_sha256")):
        return False
    return isinstance(dep, list) and bool(dep) and all(isinstance(x, dict) and any(g["clasa"] in PROTEJATE and g["octeti"] == x.get("octeti") for g in dupa_sha.get(sha(x.get("sha256")), ())) for x in dep)


def _acoperire(f, dupa_sha, acum):
    """copia completă se poate retrage: restaurată cu succes chiar arhiva aceasta, alt exemplar întreg pe alt suport, iar fiecare fișier unic din ea
    se găsește în arhivă, protejat, și pe încă un suport"""
    d = f.get("acoperire")
    if not isinstance(d, dict) or sha(d.get("arhiva_sha256")) != f["sha256"] or not sha(d.get("inventar_sha256")) or not _suporturi(f.get("copii"), f["sha256"], acum):
        return False
    r, u = d.get("restaurare"), d.get("fisiere_unice")
    if not isinstance(r, dict) or r.get("stare") != "restaurata" or sha(r.get("arhiva_sha256")) != f["sha256"] or not data(r.get("la"), acum):
        return False
    if not _numar(d.get("numar_fisiere"), 1) or not isinstance(u, list) or d.get("numar_unice") != len(u):
        return False
    for x in u:
        s = sha(x.get("sha256")) if isinstance(x, dict) else None
        if not s or not any(g["clasa"] in PROTEJATE and g["octeti"] == x.get("octeti") for g in dupa_sha.get(s, ())) or not _suporturi(x.get("copii"), s, acum):
            return False
    return True


def valideaza(inventar, acum):
    """fișierele, normalizate; InventarNevalid la primul semn că ocuparea sau identitatea nu sunt sigure"""
    if not isinstance(inventar, dict) or inventar.get("complet") is not True or not isinstance(inventar.get("fisiere"), list):
        raise InventarNevalid("inventarul nu este declarat complet")
    B, vazute = [], set()
    for i, f in enumerate(inventar["fisiere"]):
        try:
            if not isinstance(f, dict): raise ValueError("nu este un obiect")
            c, s, t = cale(f.get("cale")), sha(f.get("sha256")), data(f.get("creat"), acum)
            if c.casefold() in vazute: raise ValueError("cale repetată: " + c)
            if not s: raise ValueError("SHA-256 nevalid")
            if not _numar(f.get("octeti")): raise ValueError("mărime lipsă sau nevalidă")
            if not t: raise ValueError("dată lipsă, fără fus sau din viitor")
            if f.get("clasa") not in CLASE: raise ValueError("clasă necunoscută: %r" % (f.get("clasa"),))
            if (f["clasa"] == "part") != c.lower().endswith(".part"): raise ValueError("clasa part și extensia .part nu se potrivesc")
        except ValueError as e:
            raise InventarNevalid("rândul %d: %s" % (i, e)) from None
        vazute.add(c.casefold()); B.append(dict(f, cale=c, sha256=s, _t=t))
    m = {}
    for f in B:
        if m.setdefault(f["sha256"], f["octeti"]) != f["octeti"]: raise InventarNevalid("aceeași sumă cu mărimi diferite: " + f["cale"])
    return sorted(B, key=lambda f: (f["_t"], f["cale"]))


def simuleaza(inventar, liber, acum=None):
    acum = acum or datetime.now(timezone.utc)
    try:
        B = valideaza(inventar, acum)
        if not _numar(liber): raise InventarNevalid("spațiul liber nu este cunoscut")
    except InventarNevalid as e:
        return {"stare": "nevalid", "motiv": str(e), "autorizata": False, "nivel": "blocare", "ocupat": None, "mai_pot_scrie": 0, "propuse": [], "ocupat_dupa": None,
                "cu_acord": [], "alerta": True, "singura_copie": []}
    G = {}
    for f in B: G.setdefault(f["sha256"], []).append(f)
    copii = [f for f in B if f["clasa"] == "copie_completa"]; fixe = {f["cale"] for f in copii[-COPII_PASTRATE:]}; distincte = []
    for f in reversed(copii):
        if f["sha256"] not in distincte: distincte.append(f["sha256"])
        if f["sha256"] in distincte[:COPII_PASTRATE]: fixe.add(f["cale"])      # toate exemplarele ultimelor 2 conținuturi
    protejat = lambda f: f["clasa"] in PROTEJATE or f["cale"] in fixe
    ocupat = sum(f["octeti"] for f in B); nivel = R.nivel_local(ocupat, liber); motiv, acord = {}, {}

    def expirat(f):
        if f["clasa"] == "temporar" and acum - f["_t"] > timedelta(days=7): return "temporar, peste 7 zile"
        if f["clasa"] == "part":
            m = data(f.get("modificat"), acum)
            if f.get("activ") is False and m and acum - m > timedelta(hours=48): return "descărcare întreruptă, inactivă de peste 48 h"

    def refacut(f):
        """motivul propriu, la presiune de spațiu"""
        if f["clasa"] == "derivat" and _refacere(f, G, acum): return "se reface identic din originale"
        if f["clasa"] == "copie_completa" and f["cale"] not in fixe and _acoperire(f, G, acum): return "restaurată, cu alt exemplar; tot ce are unic este păstrat dublu"

    for g in G.values():
        liberi = [f for f in g if not protejat(f)]
        if len(liberi) < len(g):                       # un exemplar protejat rămâne sigur, dar decizia nu se ia automat
            for f in liberi: acord[f["cale"]] = (f, "același conținut ca " + next(x["cale"] for x in g if protejat(x)))
            p = [f for f in g if f["clasa"] in PROTEJATE and f["cale"] not in fixe]
            for f in p[1:]: acord[f["cale"]] = (f, "dublură protejată a " + p[0]["cale"])
            continue
        for f in liberi:
            if expirat(f): motiv[f["cale"]] = (f, expirat(f), None)
        ramase = [f for f in liberi if f["cale"] not in motiv and f["clasa"] != "part"]
        ramase.sort(key=lambda f: (f["clasa"] == "temporar", f["_t"], f["cale"]))      # exemplarul păstrat nu este unul care expiră, dacă se poate
        for f in ramase[1:]: motiv[f["cale"]] = (f, "dublură", ramase[0]["cale"])
    dupa = ocupat - sum(f["octeti"] for f, _, _ in motiv.values())
    if nivel in ("curățare", "blocare"):
        for f in sorted((f for f in B if f["cale"] not in motiv and f["cale"] not in acord and not protejat(f)), key=lambda f: (f["clasa"] == "copie_completa", f["_t"], f["cale"])):
            if dupa <= R.LOCAL_AVERTIZARE: break
            m = refacut(f); gemeni = [x for x, _, r in motiv.values() if r == f["cale"]]
            if m and all(refacut(x) for x in gemeni):  # dacă pleacă și exemplarul păstrat, fiecare geamăn are nevoie de motivul lui
                motiv[f["cale"]] = (f, m, None); dupa -= f["octeti"]
                for x in gemeni: motiv[x["cale"]] = (x, refacut(x), None)
    final = {f["cale"]: f for f in B if f["cale"] not in motiv}
    for f, m, r in motiv.values():                     # invariantele, verificate pe rezultat, nu presupuse
        if protejat(f) or f["cale"] in acord or (r is not None and (r not in final or final[r]["sha256"] != f["sha256"])): raise AssertionError("plan nesigur: " + f["cale"])
    return {"stare": "simulare", "motiv": "", "autorizata": False, "nivel": nivel, "ocupat": ocupat, "mai_pot_scrie": R.loc_local(ocupat, liber),
            "propuse": [(f, m if r is None else "dublură a " + r) for f, m, r in motiv.values()], "ocupat_dupa": dupa, "cu_acord": list(acord.values()),
            "alerta": nivel in ("curățare", "blocare") and dupa > R.LOCAL_AVERTIZARE,
            "singura_copie": [f for f in final.values() if (protejat(f) or f["clasa"] == "copie_completa") and not _suporturi(f.get("copii"), f["sha256"], acum)]}
