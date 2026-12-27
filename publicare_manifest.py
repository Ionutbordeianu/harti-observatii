"""Publicarea produselor cu manifest versionat (EXPERIMENTAL: niciun flux operațional nu importă acest modul).

  produse/index.json            indicatorul, singurul fișier care se schimbă: versiunea și manifestul ei (nume, octeți, SHA-256)
  produse/index.anterior.json   indicatorul versiunii dinainte, la adresă fixă: rezerva cititorului când index.json lipsește sau e stricat
  produse/versiuni/<n>-<sha>.json   manifestele, imuabile
  produse/date/<id>-<sha>.<ext>     datele, imuabile, cu nume după conținut

Ordinea scrierii: date → manifest → rezervă → indicator. Atomicitatea demonstrată aici este a fișierelor locale. La distanță (HTTP, CDN)
nu există schimbare atomică a mai multor fișiere; acolo contează că fișierele sunt imuabile, urcate și verificate ÎNAINTEA indicatorului,
rămân RETENTIE după înlocuire, iar cititorul verifică SHA-256 (manifest_client.js).

Un singur scriitor: blocaj local plus `baza`, versiunea de la care a pornit scriitorul; dacă între timp s-a publicat alta, se refuză.
Publicarea unei surse schimbă numai produsele ei; celelalte rămân exact cum erau. Retragerea este explicită și lasă produsul în listă."""
import hashlib, json, math, os, re, sys
from datetime import datetime, timedelta, timezone
from blocaj import scriitor, scrie_atomic
from cumule import GRILA, Refuz, grid_id

SCHEMA = 2
RETENTIE = timedelta(hours=2)       # mult peste TTL-ul GitHub Pages (10 min) și peste o descărcare lentă
MAX_OCTETI = 25 * 1024 * 1024
HEX40, HEX64 = r"[0-9a-f]{40}", r"[0-9a-f]{64}"
ID = r"[a-z0-9][a-z0-9_-]{0,63}"
ORA = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
# câmpurile unui produs: tip JSON, obligatoriu, valori permise sau tipar. Aceeași descriere produce manifest_schema.json.
T_, N_, I_, B_ = "string", "number", "integer", "boolean"
CAMPURI = {
    "id": (T_, True, ID), "flux": (T_, True, ID), "nume": (T_, True, None), "categorie": (T_, True, ("model", "satelit", "radar", "statii", "probabilitati", "combinat")),
    "stare": (T_, True, ("oficial", "validat", "experimental")), "tip": (T_, True, ("observat", "estimat", "analizat", "prognozat")),
    "sursa": (T_, True, None), "licenta": (T_, True, None), "mentiune": (T_, True, None), "unitate": (T_, True, None), "activ": (B_, True, None), "motiv": (T_, False, None),
    "scara": (N_, False, None), "lipsa": (I_, False, None), "paleta": (T_, False, None), "limite": (T_, False, None), "grid_id": (T_, False, HEX64),
    "emis": (T_, False, ORA), "valabil": (T_, False, ORA), "vechi_dupa_min": (I_, False, None), "interval_h": (I_, False, None),
    "ore_cerute": (I_, False, None), "ore_corectate": (I_, False, None), "ore_lipsa": (I_, False, None), "acoperire": (T_, False, ("complet", "incomplet", "lipsă")),
    "provizoriu": (B_, False, None), "versiune_continut": (T_, False, HEX64),
    # completate de publicator, nu de flux:
    "fisier": (T_, False, r"date/%s-%s\.[a-z0-9]{1,8}" % (ID, HEX64)), "octeti": (I_, False, None), "sha256": (T_, False, HEX64), "publicat": (T_, True, ORA)}
ALE_PUBLICATORULUI = {"fisier", "octeti", "sha256", "publicat", "proveniente"}
_PY = {T_: str, N_: (int, float), I_: int, B_: bool}


class Invalid(ValueError):
    """produs, proveniență sau manifest neconform"""


class VersiuneSchimbata(RuntimeError):
    """altcineva a publicat între timp: se reia de la versiunea curentă"""


def schema():
    P = {}
    for k, (t, _, v) in CAMPURI.items():
        P[k] = {"type": t, **({"enum": list(v)} if isinstance(v, tuple) else {"pattern": "^%s$" % v} if v else {})}
    P["proveniente"] = {"type": "object", "required": ["commit", "rulare", "sursa_date"], "additionalProperties": False,
                        "properties": {"commit": {"type": T_, "pattern": "^%s$" % HEX40}, "rulare": {"type": T_, "pattern": r"^\d{1,20}$"}, "sursa_date": {"type": T_}}}
    P["grila"] = {"type": "object", "required": list(GRILA), "additionalProperties": False, "properties": {k: {"type": T_ if k == "nume" else I_ if k in ("h", "w") else N_} for k in GRILA}}
    P["domeniu"] = {"type": "array", "items": {"type": N_}, "minItems": 4, "maxItems": 4, "description": "[vest, sud, est, nord], în grade; conturul exact, dacă diferă, stă în `limite`"}
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "Manifestul produselor NOWCAST PRO", "type": "object", "additionalProperties": False,
            "required": ["schema", "versiune", "publicat", "produse"],
            "properties": {"schema": {"const": SCHEMA}, "versiune": {"type": I_, "minimum": 1}, "publicat": {"type": T_, "pattern": "^%s$" % ORA},
                           "produse": {"type": "array", "items": {"type": "object", "additionalProperties": False, "properties": P,
                                                                  "required": [k for k, c in CAMPURI.items() if c[1]] + ["proveniente"]}}}}


def _ora(t):
    if t.tzinfo is None:
        raise Invalid("oră fără fus")
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _citeste_ora(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise Invalid("oră imposibilă: %s" % s) from None


def _tip(k, v):
    t, _, c = CAMPURI[k]
    if not isinstance(v, _PY[t]) or (t != B_ and isinstance(v, bool)) or (isinstance(v, float) and not math.isfinite(v)):
        raise Invalid("%s: tip greșit" % k)
    if t == T_ and not v:
        raise Invalid("%s: gol" % k)
    if isinstance(c, tuple) and v not in c or isinstance(c, str) and not re.fullmatch(c, v):
        raise Invalid("%s: valoare nepermisă %r" % (k, v))
    if c == ORA:
        _citeste_ora(v)


def verifica_proveniente(p):
    if not isinstance(p, dict) or set(p) != {"commit", "rulare", "sursa_date"} or not all(isinstance(v, str) for v in p.values()) \
            or not re.fullmatch(HEX40, p["commit"]) or not re.fullmatch(r"\d{1,20}", p["rulare"]) or not p["sursa_date"]:
        raise Invalid("proveniența cere commit (40 de caractere), rulare și sursa_date")


def verifica_produs(x):
    """un produs complet, așa cum apare în manifest"""
    if not isinstance(x, dict):
        raise Invalid("produsul nu este obiect")
    straine = set(x) - set(CAMPURI) - {"proveniente", "grila", "domeniu"}
    if straine:
        raise Invalid("câmpuri necunoscute: %s" % sorted(straine))
    for k, (_, ob, _) in CAMPURI.items():
        if k in x:
            _tip(k, x[k])
        elif ob:
            raise Invalid("lipsește %s" % k)
    verifica_proveniente(x.get("proveniente"))
    if ("grila" in x) != ("grid_id" in x):
        raise Invalid("grila și grid_id se dau împreună")
    if "grila" in x:                                             # identificatorul trebuie să fie al geometriei publicate, nu doar un text
        try:
            if not isinstance(x["grila"], dict) or grid_id(x["grila"]) != x["grid_id"]:
                raise Invalid("grid_id nu este al grilei descrise")
        except Refuz as e:
            raise Invalid(str(e)) from None
    if "domeniu" in x:
        q = x["domeniu"]
        if not isinstance(q, list) or len(q) != 4 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in q) \
                or not (-180 <= q[0] < q[2] <= 180 and -90 <= q[1] < q[3] <= 90):
            raise Invalid("domeniu: [vest, sud, est, nord]")
    d = [k in x for k in ("fisier", "octeti", "sha256")]
    if any(d) and not all(d):
        raise Invalid("fișier descris incomplet")
    if all(d) and (x["octeti"] <= 0 or x["octeti"] > MAX_OCTETI or not x["fisier"].startswith("date/%s-%s." % (x["id"], x["sha256"]))):
        raise Invalid("numele fișierului nu corespunde conținutului")
    if x["activ"] and not all(d):
        raise Invalid("produs activ fără fișier")
    if x["activ"] and "valabil" not in x:
        raise Invalid("produs activ fără ora valabilității")
    if not x["activ"] and "motiv" not in x:
        raise Invalid("produs oprit fără motiv")
    if "scara" in x and x["scara"] <= 0:
        raise Invalid("scară nepozitivă")
    if "interval_h" in x and x["activ"] and "acoperire" not in x:
        raise Invalid("cumul fără acoperire")


def verifica_manifest(m):
    if not isinstance(m, dict) or set(m) != {"schema", "versiune", "publicat", "produse"} or type(m["schema"]) is not int or m["schema"] != SCHEMA \
            or type(m["versiune"]) is not int or m["versiune"] < 1 or not isinstance(m["publicat"], str) or not re.fullmatch(ORA, m["publicat"]) or not isinstance(m["produse"], list):
        raise Invalid("manifest neconform")
    _citeste_ora(m["publicat"])
    for x in m["produse"]:
        verifica_produs(x)
    if len({x["id"] for x in m["produse"]}) != len(m["produse"]):
        raise Invalid("același produs de două ori")


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _json(x):
    return json.dumps(x, ensure_ascii=False, indent=1, allow_nan=False).encode()


def _fisier(d, f, n, h):
    with open(os.path.join(d, f), "rb") as fh:
        b = fh.read()
    if len(b) != n or _sha(b) != h:
        raise Invalid("%s nu corespunde" % f)
    return b


def _indicator(d, nume):
    """manifestul arătat de indicator, verificat împreună cu toate fișierele lui; None la orice abatere"""
    try:
        with open(os.path.join(d, nume), "rb") as f:
            p = json.loads(f.read())
        q = p["manifest"]
        if p["schema"] != SCHEMA or set(p) != {"schema", "versiune", "manifest"} or q["fisier"] != "versiuni/%d-%s.json" % (p["versiune"], q["sha256"]):
            return None
        m = json.loads(_fisier(d, q["fisier"], q["octeti"], q["sha256"])); verifica_manifest(m)
        if m["versiune"] != p["versiune"]:
            return None
        for x in m["produse"]:
            if "fisier" in x:
                _fisier(d, x["fisier"], x["octeti"], x["sha256"])
        return m
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def ultima_valida(d):
    """(manifest, rezerva); rezerva = True când index.json nu a trecut verificarea și s-a folosit index.anterior.json"""
    m = _indicator(d, "index.json")
    if m:
        return m, False
    m = _indicator(d, "index.anterior.json")
    return m, bool(m)


def _numere(d):
    v = os.path.join(d, "versiuni")
    return {int(x[1]): x[0] for x in (re.fullmatch(r"(\d+)-%s\.json" % HEX64, f) for f in (os.listdir(v) if os.path.isdir(v) else [])) if x}


def publica(d, flux, produse, acum, proveniente, baza, retrase=None):
    """Publică produsele fluxului `flux`. produse = {id: (octeți, extensie, metadate)}; retrase = {id: motiv}; `baza` = versiunea citită la
    pornire (0 = nicio versiune). Întoarce manifestul nou. Orice eroare lasă publicată versiunea veche."""
    retrase = retrase or {}; verifica_proveniente(proveniente)
    if not produse and not retrase:
        raise Invalid("nimic de publicat: rămâne ultima versiune")
    if set(produse) & set(retrase):
        raise Invalid("același produs publicat și retras")
    with scriitor(d):
        vechi, _ = ultima_valida(d); nr = _numere(d)
        if vechi is None and nr:
            raise Invalid("există versiuni, dar niciuna nu se verifică: cere intervenție, altfel s-ar pierde celelalte produse")
        curent = vechi["versiune"] if vechi else 0
        if curent != baza:
            raise VersiuneSchimbata("baza %s, curentă %s" % (baza, curent))
        ora = _ora(acum)
        if vechi and ora < vechi["publicat"]:
            raise Invalid("ceasul scriitorului este în urma ultimei publicări")
        L = {x["id"]: x for x in (vechi["produse"] if vechi else [])}; scrie = {}
        for i in [*produse, *retrase]:
            if i in L and L[i]["flux"] != flux:
                raise Invalid("%s aparține fluxului %s" % (i, L[i]["flux"]))
        for i, (b, ext, meta) in produse.items():
            if set(meta) & (ALE_PUBLICATORULUI | {"id", "flux"}):
                raise Invalid("%s: câmpuri rezervate publicatorului" % i)
            x = {"id": i, "flux": flux, **meta, "publicat": ora, "proveniente": dict(proveniente)}
            if b is not None:
                h = _sha(b); x.update(fisier="date/%s-%s.%s" % (i, h, ext), octeti=len(b), sha256=h); scrie[x["fisier"]] = b
            verifica_produs(x); L[i] = x
        for i, motiv in retrase.items():
            if i not in L:
                raise Invalid("produs inexistent: %s" % i)
            L[i] = {**{k: v for k, v in L[i].items() if k not in ("fisier", "octeti", "sha256")}, "activ": False, "motiv": motiv, "publicat": ora, "proveniente": dict(proveniente)}
        m = {"schema": SCHEMA, "versiune": max([curent, *nr]) + 1, "publicat": ora, "produse": [L[i] for i in sorted(L)]}
        verifica_manifest(m)
        for f, b in scrie.items():
            p = os.path.join(d, f)
            if not os.path.exists(p) or open_citit(p) != b:
                scrie_atomic(p, b)
            else:
                os.utime(p)                                      # refolosit: curățarea îl socotește de acum
        bm = _json(m); h = _sha(bm); fm = "versiuni/%d-%s.json" % (m["versiune"], h); scrie_atomic(os.path.join(d, fm), bm)
        ind = _json({"schema": SCHEMA, "versiune": m["versiune"], "manifest": {"fisier": fm, "octeti": len(bm), "sha256": h}})
        proba = os.path.join(d, ".index.proba"); scrie_atomic(proba, ind)
        try:
            if _indicator(d, ".index.proba") is None:
                raise OSError("versiunea nouă nu se verifică pe disc; rămâne cea veche")
        finally:
            os.remove(proba)
        if vechi:                                                # rezerva = ultima versiune VALIDĂ, chiar dacă index.json era stricat
            fv = nr[vechi["versiune"]]; bv = open_citit(os.path.join(d, "versiuni", fv))
            scrie_atomic(os.path.join(d, "index.anterior.json"), _json({"schema": SCHEMA, "versiune": vechi["versiune"],
                         "manifest": {"fisier": "versiuni/" + fv, "octeti": len(bv), "sha256": _sha(bv)}}))
        scrie_atomic(os.path.join(d, "index.json"), ind)
        _curata(d, acum)
        return m


def open_citit(p):
    with open(p, "rb") as f:
        return f.read()


def _curata(d, acum):
    """O versiune se șterge numai dacă a fost ÎNLOCUITĂ de mai mult de RETENTIE și nu este curenta sau rezerva. Un fișier de date se șterge
    numai dacă nicio versiune păstrată nu îl folosește și este mai vechi de RETENTIE (poate fi al unei publicări întrerupte)."""
    nr = _numere(d); V = sorted(nr, reverse=True); tin, inloc = set(), None; fis = set()
    for i, v in enumerate(V):
        try:
            m = json.loads(open_citit(os.path.join(d, "versiuni", nr[v]))); verifica_manifest(m)
        except (OSError, ValueError, TypeError, KeyError):
            m = None
        if i < 2 or inloc is None or acum - inloc <= RETENTIE:
            tin.add(v)
            if m:
                fis |= {x["fisier"] for x in m["produse"] if "fisier" in x}
        if m:
            inloc = _citeste_ora(m["publicat"])
    for nume in ("index.json", "index.anterior.json"):           # rezerva poate fi mai veche decât penultimul număr, după o versiune stricată
        m = _indicator(d, nume)
        if m:
            tin.add(m["versiune"]); fis |= {x["fisier"] for x in m["produse"] if "fisier" in x}
    for v in V:
        if v not in tin:
            os.remove(os.path.join(d, "versiuni", nr[v]))
    dd = os.path.join(d, "date")
    for f in os.listdir(dd) if os.path.isdir(dd) else []:
        p = os.path.join(dd, f)
        if "date/" + f not in fis and acum.timestamp() - os.path.getmtime(p) > RETENTIE.total_seconds():
            os.remove(p)


def meta_cumul(c, scara=10):
    """metadatele de manifest ale unui cumul din cumule.Arhiva.cumul(): aceleași nume și aceleași stări peste tot"""
    f = c["sfarsit"]; anm = c["sursa"] == "anm"
    return {"nume": "Precipitații %d h" % c["interval_h"] + ("" if anm else " · OPERA (control)"), "categorie": "radar", "stare": "experimental", "tip": "estimat",
            "sursa": "radar ANM, corectat cu pluviometre" if anm else "EUMETNET OPERA, compozit ACRR", "licenta": "CC BY 4.0", "mentiune": "Date: ANM, prelucrate" if anm else "© EUMETNET OPERA, prelucrat",
            "unitate": "mm", "activ": True, "scara": scara, "lipsa": -32768, "paleta": "OM.pr" if c["interval_h"] == 1 else "OM.ps", "grid_id": c["grid_id"], "grila": dict(c["grila"]),
            "valabil": "%s-%s-%sT%s:00:00Z" % (f[:4], f[4:6], f[6:8], f[8:]), "interval_h": c["interval_h"], "vechi_dupa_min": 120, "ore_cerute": c["ore_cerute"],
            "ore_corectate": c["ore_corectate"], "ore_lipsa": len(c["ore_lipsa"]), "acoperire": c["acoperire"], "provizoriu": c["provizoriu"], "versiune_continut": c["versiune"],
            "limite": "Estimat din radar; 0 nu este măsurat."}


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as f_:
        f_.write(_json(schema()) + b"\n")
