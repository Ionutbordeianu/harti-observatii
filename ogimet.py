"""Mesajele SYNOP ale României de pe ogimet.com, numai pentru orele pe care EUMETNET nu le-a mai adus.

24.12.2026: EUMETNET păstrează 24 h; orele unei opriri nu mai vin. Ogimet are 23 de stații ANM, oră de oră (T, vânt, ploaie). Regulile:
  - ce nu este raportat rămâne lipsă, niciodată zero (iR = 4 sau grupă absentă); iR = 3 („fără ploaie, grupă omisă”) la fel, fiindcă nu a
    apărut în niciun mesaj verificat;
  - iR spune în ce secțiuni este ploaia (0: 1 și 3; 1: 1; 2: 3; 3 și 4: niciuna). Dacă grupa 6RRRtR apare unde iR spune că nu este, mesajul se
    contrazice și ploaia lui nu se folosește deloc; la fel două valori diferite pentru aceeași perioadă sau un iR necunoscut;
  - 990 = urme (sub 0,1 mm): cantitatea se ține 0, dar este marcată separat („urme”), ca să nu fie confundată cu „fără ploaie”;
  - la orele sinoptice (00, 03, …) mesajul are ploaia pe 3 h: ora = 3 h minus cele două ore dinainte. O diferență negativă, sau un total 0
    după ore cu ploaie, e o neconcordanță: ora rămâne lipsă și este marcată;
  - de la 1 mm în sus codul SYNOP dă mm întregi; dacă diferența nu depășește rotunjirea posibilă, ora rămâne lipsă;
  - rafala nu se ia: grupa 911 nu are aceeași definiție cu rafala orară (diferențe până la 18 km/h)."""
import os
import re
import urllib.request
from datetime import datetime, timedelta

URL = "https://www.ogimet.com/cgi-bin/getsynop?begin=%s&end=%s&state=Rom"
ACTIV = os.environ.get("OGIMET_ACTIV") == "1"           # oprit până se lămuresc condițiile de folosire ale sitului; fără el nu se face nicio cerere
STATII = tuple("0-20000-0-15" + x for x in "015 020 090 108 120 150 170 200 230 260 280 292 310 335 346 350 360 410 420 450 460 470 480".split())
PERIOADA = {"1": 6, "2": 12, "3": 18, "4": 24, "5": 1, "6": 2, "7": 3, "8": 9, "9": 15}      # tR: orele la care se referă 6RRRtR
FORMAT = "%Y-%m-%dT%H"


def decodeaza(m):
    """un mesaj FM 12 (AAXX) → {"T": °C, "W": km/h, "P": {ore: mm}, "urme": {ore}, "iR": cifra}; ce lipsește nu apare; „contradictoriu” dacă
       iR și grupele de ploaie nu se potrivesc. None = mesaj de neînțeles sau NIL"""
    g = m.replace("=", " ").split()
    if len(g) < 5 or g[0] != "AAXX" or "NIL" in g or not re.fullmatch(r"\d{4}[0134]", g[1]) or not re.fullmatch(r"\d{5}", g[2]):
        return None
    r, sec, sectiuni = {"P": {}, "urme": set(), "iR": g[3][0]}, 1, set(); dublu = False
    if re.fullmatch(r"[\d/]\d{4}", g[4]) and g[4][3:] != "99":
        v = int(g[4][3:]) * (1.0 if g[1][4] in "01" else 0.514444)
        if v <= 75:
            r["W"] = v * 3.6
    for x in g[5:]:
        if x in ("333", "444", "555") or re.fullmatch(r"222\d\d", x):
            sec = int(x[0]); continue
        if sec == 1 and re.fullmatch(r"1[01]\d{3}", x) and "T" not in r:
            t = int(x[2:]) / 10 * (-1 if x[1] == "1" else 1)
            if -45 <= t <= 48:
                r["T"] = t
        if sec in (1, 3) and re.fullmatch(r"6\d{3}[1-9]", x):
            v, k = int(x[1:4]), PERIOADA[x[4]]; mm = 0.0 if v == 990 else (v - 990) / 10 if v > 990 else float(v); sectiuni.add(sec)
            dublu |= k in r["P"] and (r["P"][k] != mm or (k in r["urme"]) != (v == 990)); r["P"][k] = mm
            if v == 990:
                r["urme"].add(k)
    if dublu or not sectiuni <= {"0": {1, 3}, "1": {1}, "2": {3}}.get(r["iR"], set()):
        r["P"], r["urme"], r["contradictoriu"] = {}, set(), True
    return r


def ploaia_orei(M, sid, h):
    """(mm, felul); mm = None dacă ora nu e raportată sau reconstrucția nu este sigură. M: {(stația, ora): mesaj decodat}"""
    r = M.get((sid, h))
    if r is None:
        return None, "fără mesaj"
    p, urme = r["P"], r["urme"]
    if r.get("contradictoriu"):
        return None, "contradictoriu"
    if 1 in p:
        return p[1], "urme" if 1 in urme else "1h"
    if 3 not in p:
        return None, {"3": "iR=3", "4": "iR=4"}.get(r["iR"], "neraportată")
    t = datetime.strptime(h, FORMAT); Z = [M.get((sid, (t - timedelta(hours=i)).strftime(FORMAT)), {"P": {}, "urme": ()}) for i in (1, 2)]; z = [x["P"].get(1) for x in Z]
    if p[3] == 0:
        if any(x for x in z) or (3 not in urme and any(1 in x["urme"] for x in Z)):
            return None, "neconcordanță"
        return 0.0, "urme" if 3 in urme else "3h=0"
    if None in z:
        return None, "lipsesc orele dinainte"
    d = p[3] - sum(z)                                 # se judecă înainte de rotunjire; 1e-6 = numai eroarea de reprezentare
    if d < -1e-6:
        return None, "neconcordanță"
    d = round(max(d, 0.0), 1)
    rotunjite = sum(x >= 1 for x in [p[3]] + z)       # fiecare valoare de cel puțin 1 mm e rotunjită la mm întreg
    if rotunjite and d <= 0.5 * rotunjite:
        return None, "sub rotunjire"
    return d, "3h−2h"


def citeste(txt):
    """CSV-ul getsynop → {(stația WIGOS, ora): mesaj decodat}, numai mesajele de la oră fixă"""
    M = {}
    for ln in txt.splitlines():
        a = ln.split(",", 6)
        if len(a) == 7 and re.fullmatch(r"15\d{3}", a[0]) and a[5] == "00":
            r = decodeaza(a[6])
            if r and a[6].split()[2] == a[0] and a[6].split()[1][:4] == a[3] + a[4]:
                M["0-20000-0-" + a[0], "%s-%s-%sT%s" % tuple(a[1:5])] = r
    return M


def descarca(h1, h2, timeout=60):
    """mesajele dintre orele h1 și h2 („2026-12-24T03”), printr-o singură cerere"""
    f = lambda h: re.sub(r"\D", "", h)
    q = urllib.request.Request(URL % (f(h1) + "00", f(h2) + "30"), headers={"User-Agent": "HartiMeteo/1.0 (ionutbordeianu.github.io)"})
    with urllib.request.urlopen(q, timeout=timeout) as r:
        t = r.read().decode("latin1")
    M = citeste(t)
    if not M:
        raise ValueError("niciun mesaj SYNOP în răspuns: %.80r" % t)
    return M


def ore(M, cerute):
    """({ora: {stația: {"T", "W", "P", "fel"}}}, {felul ploii: câte}) pentru orele cerute; fel = cum s-a obținut ploaia sau de ce lipsește"""
    out, fel = {}, {}
    for (sid, h), r in M.items():
        if h in cerute:
            v = {k: round(r[k], 3) for k in "TW" if k in r}; p, f = ploaia_orei(M, sid, h); fel[f] = fel.get(f, 0) + 1
            if p is not None:
                v["P"] = p
            v["fel"] = f; out.setdefault(h, {})[sid] = v
    return out, fel


