"""Regulile arhivei de pe E:, NUMAI simulare: spune ce ar păstra și ce ar propune; nu are nicio funcție care șterge.

Un fișier: {"cale", "octeti", "sha256", "clasa", "creat" (ISO, UTC)} și, după caz, "sursa" (sha256 al originalului din care se reface),
"refacere_verificata" (True numai dacă refacerea a dat același sha256), "acoperita" (True numai dacă toate datele unice ale copiei complete
există verificat în altă parte a arhivei), "a_doua_copie" (True dacă există și pe alt suport).

  protejate mereu   ora_ploaie, episod, evaluare, validare, manifest, original, restaurare, necunoscut
  copie_completa    ultimele 2 mereu; celelalte numai cu "acoperita"
  derivat           se propune numai dacă originalul este în arhivă și refacerea a fost verificată identică
  temporar          după 7 zile;  .part după 48 h
  dublură           același sha256, aceeași mărime și aceeași clasă: rămâne cea mai veche; clasele protejate rămân protejate și aici, dublura lor
                    se arată separat, pentru acordul proprietarului
La 80 GB se avertizează, la 90 GB se propune până sub 80 GB, la 100 GB sau sub 20 GB liberi nu se mai scrie. Un fișier fără dată, mărime, sumă sau
clasă cunoscută se păstrează."""
from datetime import datetime, timedelta, timezone

import retentie as R

PROTEJATE = {"ora_ploaie", "episod", "evaluare", "validare", "manifest", "original", "restaurare"}
CUNOSCUTE = PROTEJATE | {"copie_completa", "derivat", "temporar", "part"}
COPII_PASTRATE = 2


def _data(f):
    try:
        t = datetime.fromisoformat(f["creat"].replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def _bun(f):
    s = f.get("sha256")
    return isinstance(s, str) and len(s) == 64 and type(f.get("octeti")) is int and f["octeti"] >= 0 and _data(f) is not None and f.get("clasa") in CUNOSCUTE


def simuleaza(fisiere, liber, acum=None):
    acum = acum or datetime.now(timezone.utc); tot = sum(f["octeti"] for f in fisiere if type(f.get("octeti")) is int and f["octeti"] > 0)
    neclare = [f for f in fisiere if not _bun(f)]; bune = sorted((f for f in fisiere if _bun(f)), key=lambda f: (_data(f), f["cale"]))
    copii = [f for f in bune if f["clasa"] == "copie_completa"]; ultimele = {id(f) for f in copii[-COPII_PASTRATE:]}
    pastrate, propuse, acord, vazute = [], [], [], {}
    origini = {f["sha256"] for f in bune if f["clasa"] in PROTEJATE}
    for f in bune:
        c, v = f["clasa"], acum - _data(f); m = None; k = (f["sha256"], f["octeti"], c)
        if c != "part" and k in vazute:
            (acord if c in PROTEJATE or id(f) in ultimele else propuse).append((f, "dublură a " + vazute[k]))
            continue
        vazute.setdefault(k, f["cale"])
        if c == "part" and v > timedelta(hours=48): m = "descărcare întreruptă"
        elif c == "temporar" and v > timedelta(days=7): m = "temporar, peste 7 zile"
        elif c == "derivat" and f.get("refacere_verificata") is True and f.get("sursa") in origini: m = "se reface identic din original"
        elif c == "copie_completa" and id(f) not in ultimele and f.get("acoperita") is True: m = "datele ei unice sunt verificate în altă parte"
        (pastrate if m is None else propuse).append((f, m or "păstrat"))
    nivel = R.nivel_local(tot, liber); ales, dupa = [], tot
    ordine = {"descărcare": 0, "temporar,": 1, "dublură": 2, "se": 3, "datele": 4}
    for f, m in sorted(propuse, key=lambda x: (ordine[x[1].split()[0]], _data(x[0]))):
        gunoi = m.split()[0] in ("descărcare", "temporar,", "dublură")
        if gunoi or (nivel in ("curățare", "blocare") and dupa > R.LOCAL_AVERTIZARE): ales.append((f, m)); dupa -= f["octeti"]
    fara_a_doua = [f for f, _ in pastrate if f["clasa"] in PROTEJATE | {"copie_completa"} and f.get("a_doua_copie") is not True]
    return {"nivel": nivel, "ocupat": tot, "mai_pot_scrie": R.loc_local(tot, liber), "propuse": ales, "ocupat_dupa": dupa, "cu_acord": acord, "neclare_pastrate": neclare,
            "alerta": nivel in ("curățare", "blocare") and dupa > R.LOCAL_AVERTIZARE, "singura_copie": fara_a_doua}
