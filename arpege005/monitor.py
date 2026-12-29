"""Pasul cu cheia: 72 h efective de urmărire. python monitor.py <dosar> <ore>. Starea este în dosar, deci jobul următor continuă.
   La 10 minute: lista serviciului (când apare rularea, când are toate cele 219 / 268 de acoperiri așteptate) și câmpurile lipsă din setul cerut, descărcate și validate. „Complet” înseamnă numai setul cerut valid."""
import collections, datetime as dt, json, os, re, sys, time
from client import Client, S005, S01
from colectare import CheieRespinsa, acum, colecteaza, lipsuri, scrie
PASUL, GOL, TINTA = 600, 900, 72 * 3600
ASTEPTAT = {n: set(x) for n, x in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "acoperiri.json"))).items()}
sec = lambda s: dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()


def lista(b):
    """{rulare: numele acoperirilor}; ValueError dacă răspunsul este trunchiat, chiar cu cod 200"""
    t = b.decode("utf-8")
    if not re.search(r"</(?:\w+:)?Capabilities>\s*$", t): raise ValueError("listă trunchiată")
    R = collections.defaultdict(set)
    for i in re.findall(r"<(?:\w+:)?CoverageId>([^<]+)<", t):
        if m := re.fullmatch(r"(.+?)___(\d{4}-\d\d-\d\dT\d\d\.\d\d\.\d\dZ)(_P\w+)?", i): R[m[2]].add(m[1] + (m[3] or ""))
    if not R: raise ValueError("listă goală")
    return dict(R)


def noteaza(S, n, R, t):
    """apariția și completarea listei, cu intervalul în care s-au produs: între citirea bună precedentă și cea de acum"""
    ant = S["ultima_buna"].get(n)
    for z, a in R.items():
        r = S["rulari"].setdefault(z, {}).setdefault(n, {"prima": None, "lista": None}); f = ASTEPTAT[n] - a
        if not r["prima"]: r["prima"] = [ant, t]     # ant None: rularea exista deja la prima citire, deci fără latență măsurată
        r["lipsa_lista"] = len(f); r["lipsa_ex"] = sorted(f)[:3]
        if not f and not r["lista"]: r["lista"] = [ant, t]
    S["ultima_buna"][n] = t


def efectiv(citiri):
    """secunde acoperite de citiri bune la ambele rezoluții, la cel mult 15 minute una de alta; și golurile"""
    B = sorted(sec(t) for t, ok in citiri if ok); G = [(a, b) for a, b in zip(B, B[1:]) if b - a > GOL]; return sum(b - a for a, b in zip(B, B[1:]) if b - a <= GOL), G


def raport(S, P):
    e, G = efectiv(S["citiri"]); P("timp efectiv %.2f h din 72; citiri %d, nereușite %d; goluri peste 15 min: %s" % (e / 3600, len(S["citiri"]), sum(not ok for _, ok in S["citiri"]), [(dt.datetime.fromtimestamp(a, dt.timezone.utc).strftime("%d.%m %H:%M"), "%d min" % ((b - a) // 60)) for a, b in G]))
    L = lambda z, x: "nemăsurat" if not x or not x[0] else "%.2f–%.2f h" % tuple((sec(q) - sec(z.replace(".", ":"))) / 3600 for q in x)
    for z, r in sorted(S["rulari"].items()):
        if r.get("set") is not None or any(r.get(n, {}).get("prima", [None])[0] for n in ("005", "01")): P(z, *["| %s: apărută %s, lista completă %s (lipsesc %s)" % (n, L(z, r.get(n, {}).get("prima")), L(z, r.get(n, {}).get("lista")), r.get(n, {}).get("lipsa_lista")) for n in ("005", "01")], "| setul cerut: %s" % ("valid la " + r["set"] if r.get("set") else "lipsesc %s" % r.get("lipsa_set")))
    P("consum:", S["consum"]); return e


def ruleaza(C, D, ore, somn=time.sleep, ceas=time.time, P=print):
    os.makedirs(D, exist_ok=True); f = os.path.join(D, "monitor.json"); S = {"citiri": [], "ultima_buna": {}, "rulari": {}, "consum": {"cereri": 0, "octeti": 0, "coduri": {}, "erori": {}, "maxim_60s": 0}}
    if os.path.exists(f): S = json.load(open(f))
    baza = json.loads(json.dumps(S["consum"])); T = ceas() + ore * 3600; cod = 0
    def salveaza():
        c = S["consum"]; c.update(cereri=baza["cereri"] + C.cereri, octeti=baza["octeti"] + C.octeti, maxim_60s=max(baza["maxim_60s"], C.ritm.maxim)); [c.__setitem__(k, dict(collections.Counter(baza[k]) + collections.Counter({str(a): b for a, b in x.items()}))) for k, x in (("coduri", C.coduri), ("erori", C.erori))]; scrie(f, json.dumps(S, ensure_ascii=False, indent=0).encode())
    try:
        while ceas() < T and efectiv(S["citiri"])[0] < TINTA:
            t0 = ceas(); bun = True; vazute = set()
            for n, s in (("005", S005), ("01", S01)):
                c, b, _ = C.cere(s, "GetCapabilities", [("language", "eng")], incercari=3, termen=60); t = acum()
                if c in (401, 403): raise CheieRespinsa("cod %d" % c)
                try: R = lista(b) if c == 200 else None
                except (ValueError, UnicodeDecodeError) as e: R = None; P(n, "listă respinsă:", e)
                if R is None: bun = False; continue
                noteaza(S, n, R, t); vazute |= set(R)
            S["citiri"].append([acum(), bun]); salveaza()
            for z in sorted(vazute)[-4:][::-1]:
                r = S["rulari"][z]
                if r.get("set") or ceas() >= T: continue
                M = colecteaza(C, D, z, buget=min(420, max(0, T - ceas()))); L = lipsuri(M); r["lipsa_set"] = len(L); r["set"] = None if L else acum(); P(z, "setul cerut:", "valid, complet" if not L else "lipsesc %d, de ex. %s" % (len(L), {k: M["campuri"][k]["motiv"] for k in L[:3]})); salveaza()
                if ceas() - t0 > PASUL: break
            somn(max(0, min(PASUL - (ceas() - t0), T - ceas())))
    except CheieRespinsa as e: P("cheia este respinsă:", e); cod = 4
    finally: salveaza()
    raport(S, P); return cod


if __name__ == "__main__":
    C = Client(); P = lambda *a: print("AM|", *[C.curat(str(x)) for x in a], flush=True)
    if C.fel == "oauth2": sys.exit("Secretul este un token OAuth2 temporar; trebuie o cheie de tip „API Key”.")
    if os.environ.get("ARPEGE_PAUZA"): time.sleep(60)   # mașină nouă: cererile jobului dinainte ies din fereastra de 60 s
    sys.exit(ruleaza(C, sys.argv[1], float(sys.argv[2]), P=P))
