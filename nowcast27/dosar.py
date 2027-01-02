"""Dosarul unui lot și singura cale spre un verdict. Nimic nu se ia pe cuvânt: acoperirea, episoadele, tabelele pe episod, referințele și puterea se recalculează din fișiere ale căror octeți au amprenta SHA-256 verificată.
   Un dosar nevalid dă NECONCLUDENT, niciodată excepție. O amprentă dovedește că fișierul nu s-a schimbat, nu că datele din el sunt adevărate; de aceea ora preînregistrării vine de la un martor din afara dosarului, iar cel real încă nu există."""
import collections, datetime as dt, functools, hashlib, json, math, os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import poarta as p
from poarta import ADMIS, NECONCLUDENT, RESPINS
ADMIS_CONSTRUIT = "ADMIS_PE_DATE_CONSTRUITE"                 # proba pozitivă a programului; nu este dovadă pentru nicio prognoză
ROLURI = ("configuratie", "preinregistrare", "calibrare", "adevar", "intrari", "emiteri", "ore", "candidat", "referinta")


class Nevalid(ValueError): """dosar care nu se poate judeca"""
class MartorReal: """de scris: citește momentul preînregistrării de pe serverul GitHub. Până atunci niciun lot real nu poate fi ADMIS"""


# ---------------- forma: chei exacte, tipuri, valori finite, domenii
def nr(jos=-math.inf, sus=math.inf, deschis=False):
    def f(x, u):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not jos <= x <= sus or deschis and x == jos: raise Nevalid("%s: număr în afara %s…%s: %r" % (u, jos, sus, x))
    return f
def intreg(jos=0, sus=10 ** 9):
    def f(x, u):
        if type(x) is not int or not jos <= x <= sus: raise Nevalid("%s: întreg în afara %s…%s: %r" % (u, jos, sus, x))
    return f
def text(tipar, n=300):
    def f(x, u):
        if not isinstance(x, str) or len(x) > n or not re.fullmatch(tipar, x): raise Nevalid("%s: text nevalid: %.60r" % (u, x))
    return f
def logic(x, u):
    if type(x) is not bool: raise Nevalid("%s: se cere true sau false: %r" % (u, x))
def sau_nimic(S): return lambda x, u: None if x is None else forma(x, S, u)
def lista(S, n=None, minim=0):
    def f(x, u):
        if not isinstance(x, list) or n is not None and len(x) != n or len(x) < minim: raise Nevalid("%s: listă nevalidă" % u)
        for i, y in enumerate(x): forma(y, S, "%s[%d]" % (u, i))
    return f
def harta(K, S, minim=0):
    def f(x, u):
        if not isinstance(x, dict) or len(x) < minim: raise Nevalid("%s: se cere un obiect cu cel puțin %d chei" % (u, minim))
        for k, y in x.items(): K(k, u); forma(y, S, u + "." + k)
    return f
def moment(x, u="moment"):
    """timp UTC real din calendar, scris 2027-04-01T00:00:00Z"""
    text(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")(x, u)
    try: return dt.datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError: raise Nevalid("%s: dată inexistentă: %s" % (u, x)) from None
def forma(x, S, u=""):
    if callable(S): S(x, u); return x
    if not isinstance(x, dict): raise Nevalid("%s: se cere un obiect" % u)
    if set(x) != set(S): raise Nevalid("%s: câmpuri în plus sau lipsă: %s" % (u, sorted(set(x) ^ set(S), key=str)))
    for k, s in S.items(): forma(x[k], s, u + "." + k)
    return x


SHA = text("[0-9a-f]{64}"); NUME = text(r"[\w.-]{1,200}"); PER = lista(moment, 2); FISIER = {"cale": text(r"[\w.-]+(/[\w.-]+)*"), "sha256": SHA}; TAB = lista(intreg(), 4); FRACTIE = lista(intreg(), 2); SURSA = text(r"(?s).*\S.*")
F_DOSAR = {"schema": intreg(1, 1), "date": text("construite|reale"), "fisiere": {k: FISIER for k in ROLURI}, "dovezi": harta(NUME, FISIER)}
F_PRE = {"config_sha256": SHA, "candidat_sha256": SHA, "referinta_sha256": SHA, "calibrare_sha256": SHA, "adevar_sha256": SHA, "lot_inceput": moment, "commit": text("[0-9a-f]{40}")}
SOCOTEALA = "orele uscate intră la episodul dinainte"          # calibrarea și lotul trebuie să numere la fel, altfel POFD de referință și marja lui nu se potrivesc
F_CAL = {"socoteala": text(re.escape(SOCOTEALA)), "sursa": SURSA, "perioada": PER, "episoade": lista({"id": NUME, "inceput": moment, "sfarsit": moment}, minim=2), "tabele": harta(text(r"[\w]+\|\d+\|[\d.]+"), {"referinta": lista(TAB), "comparator": lista(TAB)})}
F_ADEVAR = {"sursa": SURSA, "perioada": PER, "perechi": intreg(1)}
F_INTRARI = {"fisiere": harta(NUME, {"sha256": SHA, "vazut": moment, "prelucrat": moment, "reprocesat": logic}, 1)}
F_CAZ = {"referinta": TAB, "candidat": TAB, "acoperire": {"toti": FRACTIE, "ploaie": FRACTIE, "halou": FRACTIE}}
F_ORE = {"inceput": moment, "umed": lista(sau_nimic(logic), minim=1), "acoperire": lista(sau_nimic(FRACTIE), minim=1), "sinoptic": harta(moment, NUME)}
def f_emiteri(C): b = p.straturi(C)[1]; L = sorted({(d, t) for d, t, _ in b}); return {"lot": {"inceput": moment, "sfarsit": moment}, "emiteri": lista({"T0": moment, "intrari": lista(NUME, minim=1), "cazuri": {"%s|%d" % x: {"valabil": moment, "praguri": {repr(q): F_CAZ for d, t, q in b if (d, t) == x}} for x in L}}, minim=1)}
def cheie(k): return "%s|%d|%r" % k
def f_config(C):
    """tipurile și domeniile câmpurilor care se completează la înghețare; regulile aprobate se compară separat, valoare cu valoare"""
    per = sau_nimic(PER); return {"versiune": SURSA, "stare": text("propunere|inghetat"), "aprobat": SURSA, "unitati": {"prag": SURSA}, "adevar": {"sursa": sau_nimic(SURSA), "calibrare_sha256": sau_nimic(SHA), "calibrare_perioada": per}, "calibrare_referinta": {"sha256": sau_nimic(SHA), "perioada": per}, "lot": {"pas_emitere_min": sau_nimic(intreg(5, 60)), "episoade_planificate": sau_nimic(intreg(30, 10000))},
        "efect_alternativ": {"castig_pod_pp": sau_nimic(nr(10, 100)), "neregresie_pp": nr(0, 100), "reducere_fa": sau_nimic(nr(0, 1))}, "abatere_episod_calibrare_pp": sau_nimic(nr(0, 100, True)), "alarme": {"marja_pp": nr(0), "marja_parte_din_referinta": nr(0), "pofd_referinta_calibrare": sau_nimic({cheie(k): nr(0, 100) for k in p.straturi({"celule": p.APROBATE["celule"]})[1]})},
        "sla_produse": {"anulari": nr(0, 1), "depasiri_nediagnosticate": intreg(0, 0), "p95_s": sau_nimic(nr(0)), "memorie": sau_nimic(nr(0))}, **{k: (lambda x, u: None) for k in p.APROBATE}}
def config_valida(C):
    """o excepție dacă fișierul are altă formă sau alte reguli decât cele aprobate"""
    if not isinstance(C, p.Config) or not C.intacta(): raise Nevalid("configurația folosită nu este cea citită din fișier")
    forma(dict(C), f_config(C), "configurația"); dif = [k for k, v in p.APROBATE.items() if json.dumps(C[k], sort_keys=True) != json.dumps(v, sort_keys=True)] + [k for k, v in p.MARJE.items() if C["alarme"][k] != v]
    if dif: raise Nevalid("reguli diferite de cele aprobate: " + ", ".join(dif))


# ---------------- citirea și legăturile dintre fișiere
def citeste(rad, F):
    """{rol: octeți}: se citesc o singură dată, iar amprenta se calculează pe exact octeții folosiți"""
    R = {}; baza = os.path.realpath(rad)
    for k, v in F.items():
        f = os.path.join(baza, v["cale"])
        if ".." in v["cale"].split("/") or os.path.realpath(f) != f or not os.path.isfile(f): raise Nevalid("%s: fișier lipsă sau în afara dosarului: %s" % (k, v["cale"]))
        b = open(f, "rb").read()
        if hashlib.sha256(b).hexdigest() != v["sha256"]: raise Nevalid("%s: conținutul nu are amprenta declarată" % k)
        R[k] = b
    return R
def obiect(b, S, u):
    try: x = p.json_strict(b)
    except (ValueError, RecursionError) as e: raise Nevalid("%s: %s" % (u, e)) from None
    return forma(x, S, u)
def unice(L, u):
    if len(set(L)) != len(L): raise Nevalid("%s: repetate: %s" % (u, [k for k, n in collections.Counter(L).items() if n > 1][:3]))
def perioada(x, u):
    a, b = moment(x[0]), moment(x[1])
    if not a < b: raise Nevalid("%s: perioadă goală sau inversată" % u)
    return a, b


def calibrarea(D, C):
    """tabelele de calibrare pe episoade, verificate față de configurație: {strat: (referință, comparator)}, (început, sfârșit)"""
    a, b = perioada(D["perioada"], "calibrare"); E = D["episoade"]; unice([e["id"] for e in E], "calibrare, episoade"); cer = p.straturi(C)[1]; T = [(moment(e["inceput"]), moment(e["sfarsit"])) for e in E]
    if any(not a <= x < y <= b for x, y in T) or any(y > z for (_, y), (z, _) in zip(T, T[1:])): raise Nevalid("calibrare: episoade suprapuse, neordonate sau în afara perioadei")
    if set(D["tabele"]) != {cheie(k) for k in cer}: raise Nevalid("calibrare: straturi lipsă sau în plus")
    K = {}
    for k in cer:
        A, B = (np.asarray(D["tabele"][cheie(k)][q], float).reshape(-1, 4) for q in ("referinta", "comparator"))
        if not len(A) == len(B) == len(E) or not (A[:, 0] + A[:, 1] == B[:, 0] + B[:, 1]).all() or not (A.sum(1) == B.sum(1)).all() or not (A.sum(1) > 0).all(): raise Nevalid("calibrare, %s: tabele incomplete sau cu alte cazuri" % cheie(k))
        K[k] = A, B
    return K, (a, b)


def lotul(D, INT, ORE, dov, C):
    """din inventarul pe emiteri: ({strat: (A, B) pe episoade}, {strat: acoperirea}, lipsuri, (început, sfârșit))"""
    lips = []; a, b = moment(D["lot"]["inceput"]), moment(D["lot"]["sfarsit"]); pas = C["lot"]["pas_emitere_min"]; cer = p.straturi(C)[1]
    if pas is None: raise Nevalid("pasul emiterilor nu este hotărât")
    if not a < b or (b - a) % dt.timedelta(minutes=pas) or (b - a) / dt.timedelta(minutes=pas) > 300000: raise Nevalid("lot gol, inversat sau care nu se împarte la pasul emiterilor")
    E = D["emiteri"]; T0 = [moment(e["T0"]) for e in E]; unice([e["T0"] for e in E], "emiteri")
    if x := [str(t) for t in T0 if not a <= t <= b or (t - a) % dt.timedelta(minutes=pas)]: raise Nevalid("emiteri în afara grilei lotului: %s" % x[:3])
    astept = int((b - a) / dt.timedelta(minutes=pas)) + 1
    if len(E) < C["acoperire"]["toti"] * astept: lips.append("emiteri evaluate %d din %d așteptate" % (len(E), astept))
    # orele și episoadele
    o0 = moment(ORE["inceput"]); n = len(ORE["umed"]); px = C["acoperire"]["pixeli_umezi_pe_episod"]; ora = lambda t: int((t - o0).total_seconds() // 3600)
    if o0.minute or o0.second or len(ORE["acoperire"]) != n: raise Nevalid("ore: grila nu începe la oră fixă sau are lungimi diferite")
    if any(x is not None and not 0 <= x[0] <= x[1] or x is not None and not x[1] for x in ORE["acoperire"]): raise Nevalid("ore: acoperire nevalidă")
    if x := [d for d in ORE["sinoptic"].values() if d not in dov]: raise Nevalid("ore: dovadă sinoptică lipsă: %s" % x[:3])
    unice(list(ORE["sinoptic"].values()), "ore, dovezi sinoptice")
    ep = p.episoade(list(range(n)), ORE["umed"], [None if x is None else x[0] / x[1] for x in ORE["acoperire"]], C, {ora(moment(k)): dov[d] for k, d in ORE["sinoptic"].items() if not (moment(k) - o0) % dt.timedelta(hours=1)}); m = max(ep) + 1
    if not m: raise Nevalid("niciun episod umed confirmat")
    la = []; k = 0
    for x in ep: k = max(k, x); la.append(k)                # orele uscate țin de episodul dinainte, cele de la început de primul: nicio alarmă falsă nu se pierde
    S = {k: (np.zeros((m, 4)), np.zeros((m, 4))) for k in cer}; Q = {k: {q: [0, 0] for q in ("toti", "ploaie", "halou")} for k in cer}; fis = INT["fisiere"]; folos = {}
    for nume, f in fis.items():
        if not moment(f["vazut"]) <= moment(f["prelucrat"]): raise Nevalid("intrarea %s: prelucrată înainte de a fi văzută" % nume)
        folos[nume] = moment(f["prelucrat"])
    for e, t in zip(E, T0):
        unice(e["intrari"], "intrările emiterii " + e["T0"])
        for x in e["intrari"]:
            if x not in fis: raise Nevalid("emiterea %s: intrare fără fișier în inventar: %s" % (e["T0"], x))
            try: p.disponibil(t, folos[x], dt.timedelta(0), fis[x]["reprocesat"])
            except p.Scurgere as q: raise Nevalid("emiterea %s, %s: %s" % (e["T0"], x, q)) from None
        for dl, c in e["cazuri"].items():
            d, l = dl.split("|"); v = moment(c["valabil"]); u = "%s, %s" % (e["T0"], dl); h = ora(v); dinainte = None
            if v != t + dt.timedelta(minutes=int(l)): raise Nevalid(u + ": timpul valabil nu este T0 + termenul")
            if not 0 <= h < n: raise Nevalid(u + ": ora valabilă nu este în grila episoadelor")
            for q in sorted(c["praguri"], key=float):
                y = c["praguri"][q]; A, B, W = y["referinta"], y["candidat"], y["acoperire"]; um = A[0] + A[1]; tot = sum(A); z = W["halou"][1]; w = "%s, prag %s" % (u, q)
                if um != B[0] + B[1] or tot != sum(B): raise Nevalid(w + ": referința și candidatul nu au aceleași cazuri")
                if not tot or W["toti"][1] != tot or W["ploaie"][1] != um or any(not 0 <= i <= j for i, j in W.values()): raise Nevalid(w + ": numitorii acoperirii nu sunt cei din tabel")
                if W["ploaie"][0] + W["halou"][0] > W["toti"][0] or um + z > tot: raise Nevalid(w + ": acoperirea părților depășește totalul")
                if not z and 0 < um + B[2] < tot: raise Nevalid(w + ": halou zero, deși există ploaie și loc în jurul ei")
                if dinainte and (um > dinainte[0] or tot != dinainte[1]): raise Nevalid(w + ": mai multă ploaie la prag mai mare sau alt număr de pixeli")
                if d == C["celule"]["primara"][0] and float(q) == C["episoade"]["prag"] and um >= px and ORE["umed"][h] is False: raise Nevalid(w + ": ora este declarată uscată, dar tabelul are %d pixeli umezi" % um)
                dinainte = um, tot; k = d, int(l), float(q); S[k][0][la[h]] += A; S[k][1][la[h]] += B
                for j in W: Q[k][j][0] += W[j][0]; Q[k][j][1] += W[j][1]
    for k in cer:
        for j, (x, y) in Q[k].items():
            if not y: lips.append("%s: niciun pixel pentru „%s”" % (k, j))
            elif x < C["acoperire"][j] * y: lips.append("%s: acoperire „%s” %.3f; scorul nu se poate atribui candidatului" % (k, j, x / y))
    return S, Q, lips, (a, b)


@functools.lru_cache(8)
def _putere(octeti, cal, M):
    C = p.Config(octeti); K, _ = calibrarea(obiect(cal, F_CAL, "calibrare"), C); e = C["efect_alternativ"]; return p.putere_poarta(K, M, C, e["castig_pod_pp"], e["neregresie_pp"], e["reducere_fa"])


def _judeca(rad, martor):
    b = open(os.path.join(rad, "dosar.json"), "rb").read(); D = obiect(b, F_DOSAR, "dosar"); O = citeste(rad, D["fisiere"]); dov = {k: v["sha256"] for k, v in D["dovezi"].items()}; citeste(rad, D["dovezi"]); unice(list(dov.values()), "dovezi"); am = {k: v["sha256"] for k, v in D["fisiere"].items()}
    try: C = p.Config(O["configuratie"])
    except (ValueError, TypeError) as e: raise Nevalid("configurația: %s" % e) from None
    config_valida(C); lips = []; A = {k: obiect(O[k], S, k) for k, S in (("preinregistrare", F_PRE), ("calibrare", F_CAL), ("adevar", F_ADEVAR), ("intrari", F_INTRARI), ("emiteri", f_emiteri(C)), ("ore", F_ORE))}
    if C["stare"] != "inghetat": lips.append("configurația este în starea „%s”, nu „inghetat”" % C["stare"])
    if x := p.nehotarate(C): lips.append("câmpuri nehotărâte: " + ", ".join(x))
    K, (ca, cb) = calibrarea(A["calibrare"], C); aa, ab = perioada(A["adevar"]["perioada"], "adevar"); S, Q, l, (la, lb) = lotul(A["emiteri"], A["intrari"], A["ore"], dov, C); lips += l
    if am["candidat"] == am["referinta"]: lips.append("candidatul și referința sunt același fișier")
    # configurația față de calibrări
    if C["calibrare_referinta"] != {"sha256": am["calibrare"], "perioada": A["calibrare"]["perioada"]}: lips.append("calibrarea nu este cea din configurație")
    if C["adevar"] != {"sursa": A["adevar"]["sursa"], "calibrare_sha256": am["adevar"], "calibrare_perioada": A["adevar"]["perioada"]}: lips.append("adevărul nu este cel calibrat din configurație")
    R = C["alarme"]["pofd_referinta_calibrare"] or {}; lips += ["%s: POFD de referință nu este cel din tabelele de calibrare" % (k,) for k, (x, _) in K.items() if not math.isclose(R.get(cheie(k), math.nan), float(p.masuri(x.sum(0))["POFD"]), rel_tol=1e-6, abs_tol=1e-9)]
    if not math.isclose(C["abatere_episod_calibrare_pp"] or math.nan, p.abatere_pod(*K[tuple(C["celule"]["primara"])], C), rel_tol=1e-6): lips.append("abaterea între episoade nu este cea din tabelele de calibrare")
    lips += ["%s: calibrare pe %d episoade umede, cerut %d" % (k, n, C["episoade"]["minim"]) for k, v in K.items() if (n := int(p.abateri(*v, C)[2].sum())) < C["episoade"]["minim"]]
    # preînregistrarea, cu ora spusă de altcineva
    P = A["preinregistrare"]
    if x := [k for k, r in (("config_sha256", "configuratie"), ("candidat_sha256", "candidat"), ("referinta_sha256", "referinta"), ("calibrare_sha256", "calibrare"), ("adevar_sha256", "adevar")) if P[k] != am[r]] + (["lot_inceput"] if moment(P["lot_inceput"]) != la else []): lips.append("altceva decât s-a preînregistrat: " + ", ".join(x))
    if max(cb, ab) >= la: lips.append("calibrarea nu este anterioară lotului")
    if martor is None: lips.append("lipsește martorul din afara dosarului pentru ora preînregistrării")
    else:
        m = forma(martor(P["commit"]), {"momentul": moment, "preinregistrare_sha256": SHA}, "martor"); t = moment(m["momentul"])
        if m["preinregistrare_sha256"] != am["preinregistrare"]: lips.append("martorul a văzut altă preînregistrare")
        if not max(cb, ab) < t < la: lips.append("preînregistrarea nu este după calibrare și înaintea lotului")
    if D["date"] == "reale" and not isinstance(martor, MartorReal): lips.append("pentru date reale se cere martorul real, care nu este încă scris")
    # regulile și puterea, recalculate
    rau, l2, dif, H = p.reguli(S, C); lips += l2; pw = None; e = C["efect_alternativ"]; plan = C["lot"]["episoade_planificate"]
    if None not in (e["castig_pod_pp"], e["reducere_fa"], plan) and R:
        pw = _putere(O["configuratie"], O["calibrare"], min(plan, len(next(iter(S.values()))[0])))
        if pw["jos"] < C["statistica"]["putere"]: lips.append("puterea porții întregi %.3f, cel puțin %.3f după eroarea Monte Carlo; cerut %.2f" % (pw["putere"], pw["jos"], C["statistica"]["putere"]))
    else: lips.append("puterea porții întregi nu se poate calcula")
    return (RESPINS if rau else NECONCLUDENT if lips else ADMIS if D["date"] == "reale" else ADMIS_CONSTRUIT), rau + lips, {"diferente": dif, "holm": H, "putere": pw, "acoperire": Q, "pofd_referinta": {cheie(k): {"calibrare": float(p.masuri(K[k][0].sum(0))["POFD"]), "lot": float(p.masuri(S[k][0].sum(0))["POFD"])} for k in S}, "config_sha256": C.sha256, "episoade": len(next(iter(S.values()))[0])}


def judeca(rad, martor=None):
    """(verdict, motive, amănunte) pentru dosarul din directorul `rad`. martor(commit) → {momentul, preinregistrare_sha256}, din altă sursă decât dosarul"""
    try: return _judeca(rad, martor)
    except Nevalid as e: return NECONCLUDENT, ["dosar nevalid: %s" % e], {}
    except Exception as e: return NECONCLUDENT, ["dosar nevalid, eroare neprevăzută: %s: %.200s" % (type(e).__name__, e)], {}
