"""Observațiile orare ale stațiilor ANM din rețeaua OMM (WIS2), rezervă pentru orele pe care EUMETNET nu le aduce.

25.12.2026: EUMETNET a rămas la 24.12, 02 UTC, dar ANM trimite mai departe fiecare oră, pentru toate cele 160 de stații, în WIS2 (date „core”, fără
restricții de folosire). Cache-ul global de pe AWS (Met Office / NOAA) păstrează fișierele cel puțin o zi. Regulile:
  - se completează numai o stație și o oră fără rând EUMETNET (lipsă sau rând din buletin, care nu are rafală și ploaie); un rând EUMETNET nu se atinge;
  - rândul are 10 coloane, ultima „wis2”: când EUMETNET revine, îl înlocuiește. evaluare.py nu numără oficial asemenea rânduri, deci ponderile nu se schimbă;
  - ANM retrimite uneori ora, corectată, sub alt nume: se folosește ultima versiune publicată, întreagă. Un mesaj fără temperatură nu se folosește;
  - ce nu este raportat rămâne lipsă, niciodată zero; stația și ora din mesaj trebuie să fie cele din numele fișierului;
  - mesajele sunt BUFR 4 cu șablonul 301150 + 307096; orice alt șablon se refuză, nu se ghicește.
Valorile sunt la 0,1 (EUMETNET rotunjește vântul la 1 m/s, direcția la 10°, ploaia de la 1 mm în sus la mm întregi)."""
import logging
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

URL = "https://wis2globalcache.s3.amazonaws.com/"
PREFIX = "data/ro-meteoromania/data/core/weather/surface-based-observations/synop/WIGOS_"
MARK = "wis2"
ORE = 36                             # cât în urmă se caută orele lipsă
INTARZIERE_H = 2                     # o oră mai nouă se cere numai dacă EUMETNET e oprit (ca în buletin.py)
BUGET_S = 90                         # tot ce ține de WIS2; ce nu încape se reia la rularea următoare
NUME = re.compile(r"WIGOS_(?:0-20000-0-(15\d{3})|0-642-20000-(15\d{3}))_(\d{8})T(\d\d)0000")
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
    """(stația „15xxx”, „AAAA-LL-ZZTHH”, rândul din arhivă sau None dacă mesajul nu are temperatură)"""
    E = elemente(b); una = lambda d: next((v for x, v in E if x == d), None); per = None; R = {}
    for d, v in E:
        if d in (4024, 4025):
            per = v
        elif d in (11001, 11002, 11041, 13011) and v is not None and (d, per) not in R:
            R[d, per] = v
    if una(4005) != 0:
        raise ValueError("nu e o oră fixă")
    ora = "%04d-%02d-%02dT%02d" % tuple(int(una(d)) for d in (4001, 4002, 4003, 4004)); st = "%02d%03d" % (una(1001), una(1002)); intre = lambda v, a, z, n=1: round(v, n) if v is not None and a <= v <= z else None
    t = una(12101); td = una(12103); t = None if t is None else intre(t - 273.15, -45, 48); td = None if td is None else intre(td - 273.15, -60, 40)
    w, wd, g, pr = intre(R.get((11002, -10)), 0, 75), intre(R.get((11001, -10)), 0, 360), intre(R.get((11041, -60)), 0, 100), R.get((13011, -1))
    pr = 0.0 if pr is not None and -.11 < pr < 0 else intre(pr, 0, 150)              # −0,1 = urme, sub 0,1 mm
    return st, ora, None if t is None else [w, g, t, wd, pr, td, g, None, None, MARK]


def ia(rel, timp=20):
    with urllib.request.urlopen(urllib.request.Request(URL + rel, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=timp) as r:
        return r.read()


def lista(limita, get=ia):
    """{(„15xxx”, „AAAA-LL-ZZTHH”): cheia ultimei versiuni publicate}"""
    out, tok = {}, ""
    while True:
        if time.time() > limita:
            raise TimeoutError("lista WIS2 nu s-a terminat la timp")
        x = get("?list-type=2&max-keys=1000&prefix=" + PREFIX + ("&continuation-token=" + urllib.parse.quote(tok, safe="") if tok else "")).decode("utf-8")
        for k, lm in re.findall(r"<Key>([^<]+)</Key><LastModified>([^<]+)</LastModified>", x):
            m = NUME.match(k.rsplit("/", 1)[1])
            if m:
                q = (m[1] or m[2], "%s-%s-%sT%s" % (m[3][:4], m[3][4:6], m[3][6:], m[4])); out[q] = max(out.get(q, ("", "")), (lm, k))
        m = re.search(r"<NextContinuationToken>([^<]+)<", x)
        if not m:
            return {q: k for q, (_, k) in out.items()}
        tok = m[1]


def lipsa(store, statii, now):
    """(stația, ora) fără rând EUMETNET și încă neluate din WIS2; orele mai noi de INTARZIERE_H numai dacă EUMETNET e oprit"""
    from buletin import last_full
    h = now.replace(minute=0, second=0, microsecond=0); f = "%Y-%m-%dT%H"; oprit = last_full(store) <= (now - timedelta(hours=INTARZIERE_H)).strftime(f)
    ore = [(h - timedelta(hours=i)).strftime(f) for i in range(0 if oprit else INTARZIERE_H + 1, ORE + 1)]
    return [(s, t) for t in ore for s in statii if not (store.get(s) or {}).get(t) or len(store[s][t]) > 9 and store[s][t][9] != MARK]


def completeaza(store, statii, now=None, get=ia):
    """Pune în store orele lipsă. statii: ID-urile din arhivă (0-20000-0-15xxx). Întoarce câte rânduri a pus"""
    now = now or datetime.now(timezone.utc); limita = time.time() + BUGET_S; cer = lipsa(store, statii, now)
    if not cer:
        return 0
    L = lista(limita, get); cer = [(s, t, L[s[-5:], t]) for s, t in cer if (s[-5:], t) in L]; rele = []

    def una(q):
        s, t, k = q
        if time.time() > limita:
            return None
        try:
            st, ora, r = rand(get(urllib.parse.quote(k)))
            if (st, ora) != (s[-5:], t):
                raise ValueError("mesajul este al stației %s, ora %s" % (st, ora))
            return r
        except Exception as e:
            rele.append("%s %s: %s" % (s, t, e)); return None
    with ThreadPoolExecutor(16) as ex:
        R = list(ex.map(una, cer))
    n = 0
    for (s, t, _), r in zip(cer, R):
        if r:
            store.setdefault(s, {})[t] = r; n += 1
    if n or rele:
        log.warning("WIS2 (OMM): %d ore-stație completate din %d disponibile (%s … %s); ploaia la %d, rafala la %d%s", n, len(cer), min((t for _, t, _ in cer), default="–"), max((t for _, t, _ in cer), default="–"),
                    sum(1 for r in R if r and r[4] is not None), sum(1 for r in R if r and r[1] is not None), "; necitite %d, de ex. %s" % (len(rele), rele[0]) if rele else "")
    return n
