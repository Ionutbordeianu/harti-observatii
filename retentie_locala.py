"""Regulile arhivei de pe E:, NUMAI simulare: spune ce ar păstra și ce ar propune; nu are nicio funcție care șterge, iar rezultatul nu este o
listă autorizată.

    simuleaza({"complet": True, "disc": "disc:…", "fisiere": [...]}, liber, acum)

"disc" este identitatea discului FIZIC pe care stă arhiva (din Get-Disk), nu litera partiției. Fără ea, niciun alt exemplar nu este socotit independent.

Un fișier: "cale" (relativă la rădăcina arhivei), "octeti", "sha256", "clasa", "creat" (ISO, cu fus) și, după caz:
  "copii"      [{"disc", "sha256", "octeti", "verificat_la"}]: alte exemplare; contează numai cele de pe alt disc fizic, citite înapoi în ultimele 24 h
  "refacere"   la derivate, dovada că refacerea dă același rezultat (_refacere)
  "acoperire"  la copii complete, dovada că tot ce este unic în ele există în altă parte (_acoperire)
  "activ", "modificat"   la .part

  protejate mereu   ora_ploaie, episod, evaluare, validare, manifest, original, restaurare, necunoscut
  copie_completa    INVARIANT: ultimele 2 fișiere și ultimele 2 conținuturi distincte nu apar niciodată în vreo propunere, nici cu acord;
                    celelalte numai la 90 GB, cu "acoperire" și cu alt exemplar întreg pe alt disc; o dublură a lor se arată numai „cu acord”
  derivat           numai la 90 GB, cu "refacere"
  temporar          după 7 zile;  .part după 48 h de la ultima modificare și numai dacă este declarat inactiv; altfel nu apare în
                    nicio listă
  dublură           același sha256 și aceeași mărime: rămâne un exemplar care se află în mulțimea FINALĂ păstrată. Dacă printre exemplare este unul
                    protejat, celelalte se arată separat, „cu acord”

Un singur rând nevalid, metadate cu altă formă decât cea de mai sus sau un inventar incomplet: niciun plan și niciun octet liber declarat, fiindcă ocuparea reală nu se cunoaște.
La 80 GB se avertizează, la 90 GB se propune până sub 80 GB, la 100 GB sau sub 20 GB liberi nu se mai scrie."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

import retentie as R

PROTEJATE = {"ora_ploaie", "episod", "evaluare", "validare", "manifest", "original", "restaurare", "necunoscut"}
CLASE = PROTEJATE | {"copie_completa", "derivat", "temporar", "part"}
COPII_PASTRATE = 2
VECHIME_DOVADA = timedelta(hours=24)
_HEX = re.compile(r"[0-9a-f]{64}")
_DISC = re.compile(r"disc:[A-Za-z0-9][A-Za-z0-9._&{}#-]{7,199}")
_REZERVATE = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?", re.I)


class InventarNevalid(ValueError):
    pass


class PlanNesigur(RuntimeError):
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


def _disc(x):
    """identitatea unui disc fizic, sau None; o literă de partiție, o cale sau un nume liber nu sunt identitate"""
    return x.casefold() if isinstance(x, str) and _DISC.fullmatch(x) else None


def _suporturi(f, L, acum):
    """discurile fizice, altele decât al arhivei, pe care exemplarul f a fost citit și găsit bun în ultimele 24 h"""
    r = set()
    for c in L or ():
        t, d = data(c["verificat_la"], acum), _disc(c["disc"])
        if d and f["_disc"] and d != f["_disc"] and sha(c["sha256"]) == f["sha256"] and c["octeti"] == f["octeti"] and acum - t <= VECHIME_DOVADA: r.add(d)
    return r


def _forma(f, acum):
    """metadatele opționale au forma cerută; ValueError altfel. O dovadă scrisă greșit nu se ignoră: arată un inventar în care nu se poate avea încredere"""
    def cere(c, ce):
        if not c: raise ValueError("metadate nevalide: " + ce)
    ob, tx = lambda x: isinstance(x, dict), lambda x: isinstance(x, str) and bool(x.strip())
    def copii(L, unde):
        cere(isinstance(L, list), unde)
        for c in L: cere(ob(c) and _disc(c.get("disc")) and sha(c.get("sha256")) and _numar(c.get("octeti")) and data(c.get("verificat_la"), acum), unde)
    if "copii" in f: copii(f["copii"], "copii")
    if "activ" in f: cere(type(f["activ"]) is bool, "activ")
    if "modificat" in f: cere(data(f["modificat"], acum), "modificat")
    if "refacere" in f:
        d = f["refacere"]; cere(ob(d) and sha(d.get("rezultat_sha256")) and data(d.get("verificat_la"), acum) and ob(d.get("algoritm")) and isinstance(d.get("dependente"), list), "refacere")
        cere(all(ob(x) and sha(x.get("sha256")) and _numar(x.get("octeti")) for x in d["dependente"]), "refacere.dependente")
    if "acoperire" in f:
        d = f["acoperire"]; cere(ob(d) and sha(d.get("arhiva_sha256")) and sha(d.get("inventar_sha256")) and _numar(d.get("numar_fisiere"), 1) and _numar(d.get("numar_unice")) and isinstance(d.get("fisiere_unice"), list), "acoperire")
        r = d.get("restaurare"); cere(ob(r) and tx(r.get("stare")) and sha(r.get("arhiva_sha256")) and data(r.get("la"), acum), "acoperire.restaurare"); cere(d["numar_unice"] == len(d["fisiere_unice"]), "acoperire.numar_unice")
        for x in d["fisiere_unice"]: cere(ob(x) and sha(x.get("sha256")) and _numar(x.get("octeti")), "acoperire.fisiere_unice"); copii(x.get("copii"), "acoperire.fisiere_unice.copii")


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
    if not d or sha(d["arhiva_sha256"]) != f["sha256"] or not _suporturi(f, f.get("copii"), acum):
        return False
    r = d["restaurare"]
    if r["stare"] != "restaurata" or sha(r["arhiva_sha256"]) != f["sha256"] or acum - data(r["la"], acum) > VECHIME_DOVADA:
        return False
    for x in d["fisiere_unice"]:
        if not any(g["clasa"] in PROTEJATE and g["octeti"] == x["octeti"] and _suporturi(g, x["copii"], acum) for g in dupa_sha.get(sha(x["sha256"]), ())):
            return False
    return True


def valideaza(inventar, acum):
    """fișierele, normalizate; InventarNevalid la primul semn că ocuparea sau identitatea nu sunt sigure"""
    if not isinstance(inventar, dict) or inventar.get("complet") is not True or not isinstance(inventar.get("fisiere"), list):
        raise InventarNevalid("inventarul nu este declarat complet")
    if "disc" in inventar and not _disc(inventar["disc"]):
        raise InventarNevalid("identitatea discului arhivei nu este valabilă")
    B, vazute, disc = [], set(), _disc(inventar.get("disc"))
    for i, f in enumerate(inventar["fisiere"]):
        try:
            if not isinstance(f, dict): raise ValueError("nu este un obiect")
            c, s, t = cale(f.get("cale")), sha(f.get("sha256")), data(f.get("creat"), acum)
            if c.casefold() in vazute: raise ValueError("cale repetată: " + c)
            if not s: raise ValueError("SHA-256 nevalid")
            if not _numar(f.get("octeti")): raise ValueError("mărime lipsă sau nevalidă")
            if not t: raise ValueError("dată lipsă, fără fus sau din viitor")
            if not isinstance(f.get("clasa"), str) or f["clasa"] not in CLASE: raise ValueError("clasă necunoscută: %r" % (f.get("clasa"),))
            if (f["clasa"] == "part") != c.lower().endswith(".part"): raise ValueError("clasa part și extensia .part nu se potrivesc")
            _forma(f, acum)
        except ValueError as e:
            raise InventarNevalid("rândul %d: %s" % (i, e)) from None
        vazute.add(c.casefold()); B.append(dict(f, cale=c, sha256=s, _t=t, _disc=disc))
    m = {}
    for f in B:
        if m.setdefault(f["sha256"], f["octeti"]) != f["octeti"]: raise InventarNevalid("aceeași sumă cu mărimi diferite: " + f["cale"])
    return sorted(B, key=lambda f: (f["_t"], f["cale"]))


def simuleaza(inventar, liber, acum=None):
    acum = acum or datetime.now(timezone.utc)
    try:
        if not _numar(liber): raise InventarNevalid("spațiul liber nu este cunoscut")
        return _plan(valideaza(inventar, acum), liber, acum)
    except (InventarNevalid, PlanNesigur, TypeError, ValueError, KeyError, AttributeError, OverflowError, RecursionError) as e:      # orice nepotrivire oprește planul
        return {"stare": "nevalid", "motiv": "%s: %s" % (type(e).__name__, e), "autorizata": False, "nivel": "blocare", "ocupat": None, "mai_pot_scrie": 0, "propuse": [], "ocupat_dupa": None,
                "cu_acord": [], "alerta": True, "singura_copie": []}


def _plan(B, liber, acum):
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
            for f in liberi:
                if f["clasa"] == "part" and not expirat(f): continue
                acord[f["cale"]] = (f, "același conținut ca " + next(x["cale"] for x in g if protejat(x)))
            p = [f for f in g if f["clasa"] in PROTEJATE and f["cale"] not in fixe]
            for f in p[1:]: acord[f["cale"]] = (f, "dublură protejată a " + p[0]["cale"])
            continue
        for f in liberi:
            if expirat(f): motiv[f["cale"]] = (f, expirat(f), None)
        ramase = [f for f in liberi if f["cale"] not in motiv and f["clasa"] != "part"]
        ramase.sort(key=lambda f: (f["clasa"] == "temporar", f["_t"], f["cale"]))      # exemplarul păstrat nu este unul care expiră, dacă se poate
        for f in ramase[1:]:
            if f["clasa"] == "copie_completa": acord[f["cale"]] = (f, "dublură a " + ramase[0]["cale"] + "; cere acord, verificare pe alt disc și restaurare")
            else: motiv[f["cale"]] = (f, "dublură", ramase[0]["cale"])
    dupa = ocupat - sum(f["octeti"] for f, _, _ in motiv.values())
    if nivel in ("curățare", "blocare"):
        for f in sorted((f for f in B if f["cale"] not in motiv and (f["cale"] not in acord or f["clasa"] == "copie_completa") and not protejat(f)), key=lambda f: (f["clasa"] == "copie_completa", f["_t"], f["cale"])):
            if dupa <= R.LOCAL_AVERTIZARE: break
            m = refacut(f); gemeni = [x for x, _, r in motiv.values() if r == f["cale"]]
            if m and all(refacut(x) for x in gemeni):  # dacă pleacă și exemplarul păstrat, fiecare geamăn are nevoie de motivul lui
                motiv[f["cale"]] = (f, m, None); acord.pop(f["cale"], None); dupa -= f["octeti"]
                for x in gemeni: motiv[x["cale"]] = (x, refacut(x), None)
    final = {f["cale"]: f for f in B if f["cale"] not in motiv}
    for c in [c for c, (f, _) in acord.items() if f["clasa"] == "copie_completa" and not any(x["cale"] in final and x is not f for x in G[f["sha256"]])]: del acord[c]      # geamănul a plecat: este singurul exemplar
    for f, m, r in motiv.values():                     # invariantele, verificate pe rezultat, nu presupuse
        if protejat(f) or f["cale"] in acord or (f["clasa"] == "part" and not expirat(f)) or (r is not None and (r not in final or final[r]["sha256"] != f["sha256"])): raise PlanNesigur("plan nesigur: " + f["cale"])
    return {"stare": "simulare", "motiv": "", "autorizata": False, "nivel": nivel, "ocupat": ocupat, "mai_pot_scrie": R.loc_local(ocupat, liber),
            "propuse": [(f, m if r is None else "dublură a " + r) for f, m, r in motiv.values()], "ocupat_dupa": dupa, "cu_acord": list(acord.values()),
            "alerta": nivel in ("curățare", "blocare") and dupa > R.LOCAL_AVERTIZARE,
            "singura_copie": [f for f in final.values() if (protejat(f) or f["clasa"] == "copie_completa") and not _suporturi(f, f.get("copii"), acum)]}
