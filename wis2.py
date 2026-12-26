"""Observațiile orare ale stațiilor ANM din rețeaua OMM (WIS2), pentru valorile pe care EUMETNET nu le aduce.

25.12.2026: EUMETNET a rămas la 24.12, 02 UTC, dar ANM trimite mai departe fiecare oră, pentru toate cele 160 de stații, în WIS2 (politica de date „core”).
Cache-ul global de pe AWS (Met Office / NOAA, pentru OMM) ține fișierele 24–48 h.

Două arhive, care nu se amestecă:
  - arhiva_orara.json rămâne numai a EUMETNET și a buletinului, scrisă exact ca înainte. evaluare.py citește numai de aici, deci statisticile, ponderile și
    recuperarea separată nu văd WIS2;
  - ARHIVA (aici) ține, pentru fiecare stație și oră, un singur mesaj WIS2, întreg: ultima versiune publicată. La o corecție se înlocuiește tot, inclusiv cu
    lipsuri; valori din două versiuni nu se combină niciodată.
Produsele citesc `vedere(arhiva)`: o copie în care fiecare variabilă vine de la EUMETNET dacă el are o valoare (și 0 măsurat este o valoare), altfel din WIS2, altfel
din buletin. Rândul atins are a zecea coloană „wis2:” și literele variabilelor luate de aici (vezi din_wis2). Vederea nu se scrie nicăieri: EUMETNET revenit, parțial sau
total, repornirea și corecțiile nu pot pierde sau aduna nimic, fiindcă ea se reface de fiecare dată din cele două arhive.

Ce nu este raportat rămâne lipsă, niciodată zero. Valorile sunt la 0,1 (EUMETNET rotunjește vântul la 1 m/s, direcția la 10°, ploaia de la 1 mm în sus la mm întregi)."""
import gzip
import json
import logging
import os
import re
import time
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ARHIVA = os.path.join(HERE, "drumuri_date", "wis2", "arhiva.json")    # în memoria rulărilor, odată cu drumuri_date (lista de căi nu se schimbă)
# „oprit”: nicio cerere, vederea = arhiva; „arhiva”: numai adună mesajele; „produse”: le și folosesc hărțile
MOD = os.environ.get("WIS2_MOD", "oprit")
URL = "https://wis2globalcache.s3.amazonaws.com/"
PREFIX = "data/ro-meteoromania/data/core/weather/surface-based-observations/synop/WIGOS_"
MARK = "wis2:"
ZILE = 12                            # cât se păstrează (ca arhiva orară)
BUGET_S = 45                         # tot ce ține de WIS2 la o rulare; ce nu încape se ia la următoarea, întâi orele noi
NUME = re.compile(r"WIGOS_(0-20000-0-15\d{3}|0-642-20000-15\d{3})_(\d{8})T(\d\d)0000(?:[._-]|$)")
# variabilele care se iau împreună din aceeași sursă: litera, coloanele din rândul arhivei. Direcția nu se ia separat de viteză
UNITATI = (("V", (0, 3)), ("R", (1,)), ("T", (2,)), ("P", (4,)), ("U", (5,)), ("M", (6,)))      # vânt, rafala orei, temperatura, ploaia, punctul de rouă, rafala maximă
log = logging.getLogger("obs")

SABLON = (301150, 307096)
# șablonul desfășurat (tabelele OMM B și D, verificat cu ecCodes) și, pentru fiecare element, scara, referința și numărul de biți
DESF = [int(x) for x in """
    001125 001126 001127 001128 001001 001002 001015 002001 004001 004002 004003 004004 004005 005001 006001 007030 007031 001101 001102 008010 002180
    002181 002182 002183 002184 002179 002186 002187 002188 002189 010004 010051 010061 010063 010062 007004 010009 007032 007033 012101 012103 013003
    111000 031000 007061 012130 007061 012130 007061 012130 007061 012130 007061 012130 007061 104000 031000 007032 007033 033041 020001 007032 007033
    107000 031000 020031 020032 002038 022043 022001 022011 022021 104000 031000 002176 020062 002177 013013 012113 107000 031000 020010 008002 020011
    020013 020012 020012 020012 105000 031001 008002 020011 020012 033041 020013 105000 031001 008002 020011 020012 020014 020017 106000 031000 008002
    020054 008002 020054 008002 020054 008002 105000 031000 005021 007021 020012 005021 007021 107000 031000 020003 004024 020004 020005 004024 020004
    020005 105000 031000 008021 004025 013155 013058 008021 108000 031000 004025 020021 020022 026020 020023 020024 020025 020026 102000 031000 004025
    013059 007032 007033 008021 004025 011001 011002 008021 004025 011043 011041 004025 011043 011041 004025 011043 011041 004025 011016 011017 007032
    007033 004025 012111 012112 007032 004025 012112 007033 007032 004024 004024 012111 004024 004024 012112 113000 031000 007032 002175 002178 004024
    013011 004024 013011 004024 013011 004024 013011 004024 013011 007032 107000 031000 002185 004024 002004 013033 004024 002004 013033 104000 031000
    004024 014031 004024 014031 114000 031000 004024 014002 014004 014016 014028 014029 014030 004024 014002 014004 014016 014028 014029 014030 103000
    031000 004024 004024 012049 108000 031000 004025 008023 010004 011001 011002 012101 013003 008023 033005 033006
    """.split()]
TAB = {int(k): tuple(map(int, v.split(","))) for k, v in (x.split(":") for x in """
    001001:0,0,7 001002:0,0,10 001015:0,0,160 001101:0,0,10 001102:0,0,30 001125:0,0,4 001126:0,0,16 001127:0,0,16 001128:0,0,128 002001:0,0,2
    002004:0,0,4 002038:0,0,4 002175:0,0,4 002176:0,0,4 002177:0,0,4 002178:0,0,4 002179:0,0,4 002180:0,0,4 002181:0,0,21 002182:0,0,4 002183:0,0,4
    002184:0,0,4 002185:0,0,4 002186:0,0,30 002187:0,0,18 002188:0,0,21 002189:0,0,12 004001:0,0,12 004002:0,0,4 004003:0,0,6 004004:0,0,5
    004005:0,0,6 004024:0,-2048,12 004025:0,-2048,12 005001:5,-9000000,25 005021:2,0,16 006001:5,-18000000,26 007004:-1,0,14 007021:2,-9000,15
    007030:1,-4000,17 007031:1,-4000,17 007032:2,0,16 007033:1,0,12 007061:2,0,14 008002:0,0,6 008010:0,0,5 008021:0,0,5 008023:0,0,6 010004:-1,0,14
    010009:0,-1000,17 010051:-1,0,14 010061:-1,-500,10 010062:-1,-1000,11 010063:0,0,4 011001:0,0,9 011002:1,0,12 011016:0,0,9 011017:0,0,9
    011041:1,0,12 011043:0,0,9 012049:0,-30,6 012101:2,0,16 012103:2,0,16 012111:2,0,16 012112:2,0,16 012113:2,0,16 012130:2,0,16 013003:0,0,7
    013011:1,-1,14 013013:2,-2,16 013033:1,0,10 013058:4,0,7 013059:0,0,7 013155:5,-1,16 014002:-3,-65536,17 014004:-3,-65536,17 014016:-4,-16384,15
    014028:-2,0,20 014029:-2,0,20 014030:-2,0,20 014031:0,0,11 020001:-1,0,13 020003:0,0,9 020004:0,0,5 020005:0,0,5 020010:0,0,7 020011:0,0,4
    020012:0,0,6 020013:-1,-40,11 020014:-1,-40,11 020017:0,0,4 020021:0,0,30 020022:0,0,4 020023:0,0,18 020024:0,0,3 020025:0,0,21 020026:0,0,4
    020031:2,0,7 020032:0,0,3 020054:0,0,9 020062:0,0,5 022001:0,0,9 022011:0,0,6 022021:1,0,10 022043:2,0,15 026020:0,0,11 031000:0,0,1 031001:0,0,8
    033005:0,0,30 033006:0,0,3 033041:0,0,2
    """.split())}


def elemente(b):
    """[(descriptorul, valoarea sau None)] dintr-un mesaj BUFR 4 cu un singur set, necomprimat, cu șablonul ANM; ValueError la orice altceva"""
    if b[:4] != b"BUFR" or b[7] != 4 or int.from_bytes(b[4:7], "big") != len(b) or b[-4:] != b"7777":
        raise ValueError("nu e un mesaj BUFR 4 întreg")
    p = 8; n = int.from_bytes(b[p:p + 3], "big"); optional = b[p + 9] & 0x80; p += n
    if optional:
        p += int.from_bytes(b[p:p + 3], "big")
    n = int.from_bytes(b[p:p + 3], "big"); sab = tuple((x >> 14) * 100000 + (x >> 8 & 63) * 1000 + (x & 255) for x in (int.from_bytes(b[i:i + 2], "big") for i in range(p + 7, p + n - 1, 2)))
    if sab != SABLON or b[p + 4:p + 6] != b"\0\1" or b[p + 6] & 0x40:
        raise ValueError("alt șablon: %s" % (sab,))
    p += n; n = int.from_bytes(b[p:p + 3], "big"); biti = int.from_bytes(b[p + 4:p + n], "big"); rest = 8 * (n - 4); out = []

    def citeste(w):
        nonlocal rest
        rest -= w
        if rest < 0:
            raise ValueError("mesaj trunchiat")
        return biti >> rest & (1 << w) - 1

    def parcurge(D):
        i = 0
        while i < len(D):
            d = D[i]; i += 1
            if d >= 100000:                            # 1XX000 + 0310YY: următoarele XX elemente, de câte ori spune mesajul
                k = d // 1000 % 100; ori = citeste(TAB[D[i]][2]); out.append((D[i], ori)); i += 1
                for _ in range(ori):
                    parcurge(D[i:i + k])
                i += k; continue
            s, r, w = TAB[d]; x = citeste(w); out.append((d, None if x == (1 << w) - 1 else x if w > 32 else (x + r) / 10 ** s if s >= 0 else (x + r) * 10 ** -s))
    parcurge(DESF)
    if rest >= 16:
        raise ValueError("au rămas %d biți necitiți" % rest)
    return out


def rand(b):
    """(stația „15xxx”, „AAAA-LL-ZZTHH”, [valorile, ca primele 7 coloane din arhivă] sau None dacă mesajul nu are nicio măsurătoare, urme de ploaie)"""
    E = elemente(b); una = lambda d: next((v for x, v in E if x == d), None); per = None; R = {}
    for d, v in E:
        if d in (4024, 4025):
            per = v
        elif d in (11001, 11002, 11041, 13011) and v is not None and (d, per) not in R:
            R[d, per] = v
    if una(4005) != 0 or una(1001) != 15:
        raise ValueError("nu e o oră fixă a unei stații din România")
    ora = "%04d-%02d-%02dT%02d" % tuple(int(una(d)) for d in (4001, 4002, 4003, 4004)); st = "%02d%03d" % (una(1001), una(1002)); intre = lambda v, a, z: round(v, 1) if v is not None and a <= v <= z else None
    t, td = ((None if x is None else x - 273.15) for x in (una(12101), una(12103))); w, wd, g = intre(R.get((11002, -10)), 0, 75), intre(R.get((11001, -10)), 0, 360), intre(R.get((11041, -60)), 0, 100)
    pr = R.get((13011, -1)); urme = pr is not None and -.11 < pr < 0                 # −0,1 = urme, sub 0,1 mm: cantitatea 0, marcată
    r = [w, g, intre(t, -45, 48), wd if w is not None else None, 0.0 if urme else intre(pr, 0, 150), intre(td, -60, 40), g]
    return st, ora, None if all(x is None for x in r) else r, urme


def ia(rel, timp=15):
    with urllib.request.urlopen(urllib.request.Request(URL + rel, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=timp) as r:
        return r.read()


def versiune(k, lm):
    """ordinea versiunilor: ora la care cache-ul a primit mesajul (LastModified), apoi secunda din numele retransmisiei. Mesajul BUFR nu are alt număr de
       versiune: ANM lasă updateSequenceNumber 0 și la corecții"""
    m = re.search(r"-(\d{10}\.\d+)\.bufr4$", k)
    return lm, float(m[1]) if m else 0.0, k


def lista(limita, get=ia):
    """{(„15xxx”, „AAAA-LL-ZZTHH”): [(versiunea, etag), …], cea mai nouă ultima}. Lista neterminată e o eroare: din ea nu se poate ști care e ultima versiune"""
    out, tok = {}, ""
    while True:
        if time.time() > limita:
            raise TimeoutError("lista WIS2 nu s-a terminat la timp")
        x = get("?list-type=2&max-keys=1000&prefix=" + PREFIX + ("&continuation-token=" + urllib.parse.quote(tok, safe="") if tok else "")).decode("utf-8")
        for k, lm, et in re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified><ETag>([^<]+)</ETag>", x):
            m = NUME.match(k.rsplit("/", 1)[1])
            if m:
                out.setdefault((m[1][-5:], "%s-%s-%sT%s" % (m[2][:4], m[2][4:6], m[2][6:], m[3])), []).append((versiune(k, lm), et.replace("&quot;", "").strip('"')))
        m = re.search(r"<NextContinuationToken>([^<]+)<", x)
        if not m:
            return {q: sorted(v) for q, v in out.items()}
        tok = m[1]


def citeste(cale=None):
    """{ora: {„15xxx”: {"v": versiunea, "e": etag, "r": valorile sau None, "u": urme, "c": ora a avut și alt conținut înainte}}}"""
    cale = cale or ARHIVA
    try:
        with open(cale, encoding="utf-8") as fh:
            A = json.load(fh)
        if not isinstance(A, dict) or not all(isinstance(x, dict) and (x["r"] is None or len(x["r"]) == 7) for y in A.values() for x in y.values()):
            raise ValueError("alt format")
        return A
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        log.warning("arhiva WIS2 nu poate fi citită (%s: %s); se reface din cache", type(e).__name__, e); return {}


# mesajele ANM originale pentru 24.12 03 – 25.12 02 UTC, salvate pe 25 și 26.12.2026: la activarea WIS2 cache-ul OMM nu le mai avea
COMPLETARE = os.path.join(HERE, "wis2_completare.json.gz")


def completeaza(A, lim):
    """adaugă în arhiva WIS2 numai stațiile și orele care lipsesc cu totul; ce există, inclusiv o corecție mai nouă, rămâne. Întoarce câte a adăugat"""
    if not os.path.exists(COMPLETARE):
        return 0
    try:
        with gzip.open(COMPLETARE, "rt", encoding="utf-8") as fh:
            C = json.load(fh)
        noi = [(t, s, x) for t, y in C.items() for s, x in y.items() if t >= lim and s not in A.get(t, {})]
        if not all(len(x["v"]) == 3 and isinstance(x["e"], str) and (x["r"] is None or len(x["r"]) == 7) for _, _, x in noi):
            raise ValueError("alt format")
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError) as e:
        log.warning("completarea WIS2 nu poate fi citită (%s: %s)", type(e).__name__, e); return 0
    for t, s, x in noi:
        A.setdefault(t, {})[s] = x
    if noi:
        log.info("WIS2: %d mesaje din %s … %s adăugate din copia salvată", len(noi), min(x[0] for x in noi), max(x[0] for x in noi))
    return len(noi)


def actualizeaza(cale=None, now=None, get=ia):
    """Aduce în arhiva WIS2 mesajele noi și corecțiile celor salvate. O versiune mai veche nu înlocuiește niciodată una mai nouă; un mesaj care nu poate fi citit
       lasă ce era și se cere din nou. Întoarce (mesaje noi, corecții)"""
    if MOD == "oprit":
        return 0, 0
    cale = cale or ARHIVA; now = now or datetime.now(timezone.utc); limita = time.time() + BUGET_S; A = citeste(cale); cer = []
    prea = (now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H"); lim = (now - timedelta(days=ZILE)).strftime("%Y-%m-%dT%H"); schimbat = completeaza(A, lim) > 0
    for (s, t), V in lista(limita, get).items():
        x = A.get(t, {}).get(s); (v, et) = V[-1]; alt = len({e for _, e in V}) > 1
        if not lim <= t <= prea or x and (v < tuple(x["v"]) or v == tuple(x["v"]) and et == x["e"]):
            continue
        if x and x["e"] == et:                         # aceeași versiune, retrimisă: conținut identic
            x["v"] = list(v); schimbat = True; continue
        cer.append((t, s, v, et, alt or bool(x) or v[1] > 0))     # v[1]: retransmisie, deci corecție, chiar dacă prima versiune a expirat
    cer.sort(reverse=True); rele = []

    def una(q):
        t, s, v, et, alt = q
        if time.time() > limita:
            return None
        try:
            st, ora, r, urme = rand(get(urllib.parse.quote(v[2])))
            if (st, ora) != (s, t):
                raise ValueError("mesajul este al stației %s, ora %s" % (st, ora))
            return {"v": list(v), "e": et, "r": r, **({"u": 1} if urme else {}), **({"c": 1} if alt else {})}
        except Exception as e:
            rele.append("%s %s: %s" % (s, t, e)); return None
    with ThreadPoolExecutor(16) as ex:
        R = list(ex.map(una, cer))
    noi = cor = 0
    for (t, s, *_), x in zip(cer, R):
        if x:
            y = A.setdefault(t, {}); cor += s in y; noi += s not in y; y[s] = x
    vechi = [t for t in A if t < lim]
    for t in vechi:
        del A[t]
    if noi or cor or vechi or schimbat:
        os.makedirs(os.path.dirname(cale), exist_ok=True)
        with open(cale + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(A, fh, separators=(",", ":"))
        os.replace(cale + ".tmp", cale)
    if noi or cor or rele:
        log.info("WIS2 (OMM): %d mesaje noi, %d corecții; ultima oră %s; amânate %d%s", noi, cor, max(A, default="–"), len(cer) - noi - cor - len(rele), "; necitite %d, de ex. %s" % (len(rele), rele[0]) if rele else "")
    return noi, cor


def din_wis2(r, litera):
    """True dacă variabila (V vânt, R rafala, T temperatura, P ploaia, U punctul de rouă, M rafala maximă) din rândul vederii vine din WIS2"""
    return bool(r) and len(r) > 9 and isinstance(r[9], str) and r[9].startswith(MARK) and litera in r[9][len(MARK):]


def rand_unit(x, w):
    """rândul vederii pentru o stație și o oră: x = rândul din arhivă (sau None), w = mesajul WIS2"""
    buletin = bool(x) and len(x) > 9; r = (list(x[:9]) if x else []) + [None] * (9 - min(9, len(x or []))); v = w["r"] or [None] * 7; lit = ""
    for q, col in UNITATI:
        if r[col[0]] is not None and not buletin:
            continue                                   # EUMETNET are o valoare: rămâne a lui, și direcția ei
        if v[col[0]] is not None:
            for c in col:
                r[c] = v[c]
            lit += q
        elif buletin and w.get("c") and r[col[0]] is not None:
            for c in col:                              # ultima versiune ANM nu mai are valoarea: nu se folosește nici cea din buletin
                r[c] = None
            lit += "-"
    return r + [MARK + lit] if lit else x


def vedere(store, cale=None):
    """arhiva orară pentru produse, completată din WIS2. store nu se modifică. Nu se dă funcțiilor care numără oficial sau scriu arhiva"""
    if MOD != "produse":
        return store
    W = citeste(cale); out = dict(store)
    for t, y in W.items():
        for s, w in y.items():
            for sid in ("0-20000-0-" + s, "0-642-20000-" + s):
                if sid not in store:
                    continue
                x = store[sid].get(t); r = rand_unit(x, w)
                if r is not x:
                    if out[sid] is store[sid]:
                        out[sid] = dict(store[sid])
                    out[sid][t] = r
    return out


def prefix():
    """prefixul fișierelor păstrate care depind de WIS2: au numele lor, deci la oprire produsele se întorc la fișierele de bază, nu la valori rămase"""
    return "wis2_" if MOD == "produse" else ""


def cale_stare(p, citire=False):
    """fișierul de stare al produselor: cu WIS2, alături de cel de bază. La citire, cel de bază cât timp al WIS2 nu există (la prima pornire)"""
    d, n = os.path.split(p); q = os.path.join(d, prefix() + n)
    return p if citire and not os.path.exists(q) else q


def sterge_starile(*cai):
    """la rularea fără WIS2, stările proprii lui se șterg: la o repornire se pleacă din starea de bază, nu din una veche"""
    for p in cai:
        d, n = os.path.split(p)
        try:
            os.remove(os.path.join(d, "wis2_" + n))
        except FileNotFoundError:
            pass


def cale_baza(dosar, cadru):
    """intensitățile unui cadru radar fără WIS2 (radar_galati.scrie_baza), când cele afișate îl folosesc"""
    return os.path.join(dosar, "wis2_baza_%s.dat" % cadru)


CAPTURA_DRUMURI = os.path.join(HERE, "drumuri_date", "wis2_captura")   # prognoza drumurilor calculată fără WIS2, pentru evaluarea oficială


def incearca():
    """actualizarea care nu poate opri produsul: fără WIS2 rămân arhiva de bază și mesajele deja salvate"""
    try:
        return actualizeaza()
    except Exception as e:
        log.warning("WIS2 nu a putut fi actualizat (%s: %s)", type(e).__name__, e)


def cale_ora(dosar, ora):
    """analiza orară radar + pluviometre (AAAALLZZHH) pentru produse"""
    p = os.path.join(dosar, "ora_%s.npz" % ora); q = cale_stare(p)
    return q if os.path.exists(q) else p


def arhiva_produse(cale):
    """vederea peste arhiva orară de pe disc"""
    with open(cale, encoding="utf-8") as fh:
        return vedere(json.load(fh))


def majoritar(rows, litera="T"):
    """True dacă la mai mult de jumătate din rândurile cu măsurătoare variabila vine din WIS2"""
    c = dict((q, k[0]) for q, k in UNITATI)[litera]; ok = [r for r in rows if r and len(r) > c and r[c] is not None]
    return bool(ok) and 2 * sum(din_wis2(r, litera) for r in ok) > len(ok)
