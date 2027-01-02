"""Poarta de admitere pentru 0–3 h, pe regulile din poarta.json. Funcții pure; nu citește arhive, nu scrie, nu publică. Nu se aplică retroactiv loturilor vechi.
   Trei răspunsuri: ADMIS, RESPINS (măsurat și neîndeplinit), NECONCLUDENT (dovadă insuficientă sau configurație neînghețată). ADMIS este o recomandare; hotărăște proprietarul."""
import collections, hashlib, json, math, os, re, statistics
import numpy as np
from scipy.ndimage import binary_dilation, center_of_mass, label, uniform_filter
ADMIS, RESPINS, NECONCLUDENT = "ADMIS", "RESPINS", "NECONCLUDENT"; AICI = os.path.dirname(os.path.abspath(__file__)); OPT = np.ones((3, 3), int)


class Scurgere(ValueError): """date care nu existau încă la ora emiterii"""
class Ambiguu(ValueError): """cumul care nu se poate scădea sigur"""


CAMPURI = {"versiune", "stare", "aprobat", "unitati", "adevar", "celule", "castig_pod_pp", "acoperire", "episoade", "statistica", "efect_alternativ", "alarme", "pod_csi_pierdere_pp", "abatere_episod_calibrare_pp", "obiecte", "fss_km", "sla_produse", "lot", "calibrare_referinta"}
# regulile aprobate de proprietar (PR 47, 8279840335). O configurație cu alte valori nu poate sta la baza unui verdict, oricât de corectă i-ar fi amprenta
APROBATE = {"celule": {"primara": ["galati_60", 120, 5.0], "confirmare": [["galati_60", 180, 5.0], ["galati_100", 120, 5.0], ["galati_100", 180, 5.0]], "neregresie_praguri": [0.5, 2.0], "experimental": [10.0]}, "castig_pod_pp": 10.0, "acoperire": {"toti": 0.95, "ploaie": 0.95, "halou": 0.95, "halou_km": 20.0, "pixeli_umezi_pe_episod": 20},
            "episoade": {"prag": 0.5, "ore_uscate": 12.0, "acoperire": 0.95, "minim": 30}, "statistica": {"repetari": 10000, "samanta": 2027, "alfa": 0.05, "putere": 0.8, "efect_putere_pp": 10.0, "simulari_putere": 400}, "pod_csi_pierdere_pp": 1.0, "obiecte": {"arie_min": 0.5, "iou_min": 0.2, "distanta_km": [2.0, 10.0], "arie_minima_km2": 4.0}, "fss_km": [5, 10, 20, 40, 80]}
MARJE = {"marja_pp": 0.25, "marja_parte_din_referinta": 0.05}


def json_strict(b):
    """JSON fără NaN sau Infinity și fără chei repetate"""
    def d(L):
        if len({k for k, _ in L}) != len(L): raise ValueError("cheie repetată în JSON")
        return dict(L)
    def c(x): raise ValueError("valoare nefinită în JSON: " + x)
    return json.loads(b, object_pairs_hook=d, parse_constant=c)


class Config(dict):
    """configurația și amprenta octeților din care a fost citită. Orice modificare făcută după citire se vede: `intacta` recitește octeții"""
    def __init__(s, b): super().__init__(json_strict(b)); s.octeti = bytes(b); s.sha256 = hashlib.sha256(b).hexdigest()
    def intacta(s): return dict(s) == json.loads(s.octeti) and hashlib.sha256(s.octeti).hexdigest() == s.sha256


def config(f=None):
    C = Config(open(f or os.path.join(AICI, "poarta.json"), "rb").read())
    if set(C) != CAMPURI: raise ValueError("câmpuri în plus sau lipsă: %s" % sorted(set(C) ^ CAMPURI))
    return C


def nehotarate(C, baza=""):
    """câmpurile rămase null, în afară de SLA, care nu intră în verdictul prognozei"""
    return [x for k, v in C.items() if k != "sla_produse" for x in ([baza + k] if v is None else nehotarate(v, baza + k + ".") if isinstance(v, dict) else [])]


# ---------------- acoperirea
def disc(km, px): n = int(km // px); y, x = np.ogrid[-n:n + 1, -n:n + 1]; return (x * x + y * y) * px * px <= km * km
def acoperire(obs, cand, domeniu, prag, px, C):
    """partea din pixelii cu adevăr pe care candidatul îi emite el însuși: toți, cei ploioși, haloul ploii observate sau prognozate. Restul vine din rezervă (ADV-03)"""
    a = C["acoperire"]; N = domeniu & np.isfinite(obs); e = np.isfinite(cand); u = N & (np.nan_to_num(obs, nan=-1) >= prag); p = domeniu & (np.nan_to_num(cand, nan=-1) >= prag); h = binary_dilation(u | p, disc(a["halou_km"], px)) & N & ~u
    f = lambda E: float(e[E].mean()) if E.any() else None; r = {"toti": f(N), "ploaie": f(u), "halou": f(h)}; slab = [k for k, v in r.items() if v is not None and v < a[k]]
    if r["toti"] is None: return {**r, "rezerva_pe_ploaie": None, "eticheta": "FARA_ADEVAR", "sub_prag": ["toti"], "pixeli_umezi": 0}
    return {**r, "rezerva_pe_ploaie": None if r["ploaie"] is None else 1 - r["ploaie"], "eticheta": "FALLBACK_DOMINATED" if slab else "propriu", "sub_prag": slab, "pixeli_umezi": int(u.sum())}


# ---------------- celulele
def celule(F, O, M, prag, px, C):
    """potrivire unu la unu: arii în raport de cel puțin arie_min, IoU ≥ iou_min, centre la cel mult min(10 km, max(2 km, media razelor)). Un obiect apropiat, dar nepotrivit prin suprapunere, este „aproape”, nu lovit"""
    c = C["obiecte"]; A_ = px * px
    def ob(X):
        L, n = label((np.nan_to_num(X, nan=-1) >= prag) & M, OPT); k = [i for i in range(1, n + 1) if (L == i).sum() * A_ >= c["arie_minima_km2"] - 1e-9]; return [L == i for i in k], center_of_mass(L > 0, L, k) if k else []
    (A, ca), (B, cb) = ob(O), ob(F); sa, sb = [int(a.sum()) for a in A], [int(b.sum()) for b in B]; P = []; apr = []; sup = []
    for i, a in enumerate(A):
        for j, b in enumerate(B):
            u = int((a & b).sum()); iou = u / (sa[i] + sb[j] - u); d = math.hypot(ca[i][0] - cb[j][0], ca[i][1] - cb[j][1]) * px; r = (math.sqrt(sa[i] * A_ / math.pi) + math.sqrt(sb[j] * A_ / math.pi)) / 2; lim = min(c["distanta_km"][1], max(c["distanta_km"][0], r)); u and sup.append((i, j))
            if min(sa[i], sb[j]) < c["arie_min"] * max(sa[i], sb[j]) or d > lim + 1e-9: continue
            (P if iou >= c["iou_min"] - 1e-12 else apr).append((-iou, d, i, j))
    la, lb, iou = {}, {}, []
    for q, d, i, j in sorted(P):
        if i not in la and j not in lb: la[i] = j; lb[j] = i; iou.append(-q)
    return {"lovite": len(la), "ratate": len(A) - len(la), "false": len(B) - len(lb), "aproape": len({i for _, _, i, j in apr if i not in la and j not in lb}), "divizate": sum(v > 1 for v in collections.Counter(i for i, _ in sup).values()), "unite": sum(v > 1 for v in collections.Counter(j for _, j in sup).values()), "iou": iou, "arie_obs": sum(sa) * A_, "arie_prog": sum(sb) * A_}


def initiere(F, O, M, ecou, prag, px, C, prag_ecou=.1, raza_km=10.):
    """nașterile: numai unde, în toate cadrele dinaintea emiterii, nu a fost ecou la cel mult raza_km. Celulele deja existente nu intră (ADV-10)"""
    v = np.any([np.nan_to_num(e, nan=np.inf) >= prag_ecou for e in ecou], 0); Z = M & ~binary_dilation(v, disc(raza_km, px)); k = celule(F, O, Z, prag, px, C); d = lambda a, b: a / b if b else None
    return {**k, "POD": d(k["lovite"], k["lovite"] + k["ratate"]), "FAR": d(k["false"], k["lovite"] + k["false"]), "CSI": d(k["lovite"], k["lovite"] + k["ratate"] + k["false"]), "bias_arie": d(k["arie_prog"], k["arie_obs"]), "pixeli": int(Z.sum())}


# ---------------- pe scări
def fss(F, O, M, prag, px, scari):
    """{km: (numărător, numitor)}: se adună pe episod. Amândouă uscate: 0/0, deci neaplicabil; una singură uscată: FSS 0"""
    m = M & np.isfinite(F) & np.isfinite(O); R = {}
    for km in scari:
        n = max(1, int(round(km / px))); n += 1 - n % 2; w = uniform_filter(m.astype(float), n, mode="constant"); g = lambda X: np.where(w > 1e-9, uniform_filter(((np.nan_to_num(X, nan=-1) >= prag) & m).astype(float), n, mode="constant") / np.maximum(w, 1e-9), 0); f, o = g(F), g(O); R[km] = float(((f - o) ** 2)[m].sum()), float((f ** 2 + o ** 2)[m].sum())
    return R
def scari_efective(px, scari): return {km: (lambda n: (n + 1 - n % 2) * px)(max(1, int(round(km / px)))) for km in scari}      # fereastra are număr impar de pixeli: la 1 km, 5, 11, 21, 41, 81 km
def fss_val(x): return 1 - x[0] / x[1] if x[1] > 0 else None
def fss_uniform(O, M, prag): return .5 + float((O[M & np.isfinite(O)] >= prag).mean()) / 2


def sal(F, O, M, prag, px, C):
    """Wernli et al. 2008, cu prag fix. Componentele fără masă sunt None; A rămâne ±2 când numai un câmp este uscat"""
    m = M & np.isfinite(F) & np.isfinite(O)
    if not m.any(): return {"S": None, "A": None, "L": None}
    f, o = np.where(m, F, 0.), np.where(m, O, 0.); df, do = f[m].mean(), o[m].mean(); ii = np.argwhere(m); dmax = float(np.hypot(*(ii.max(0) - ii.min(0)))) or 1.
    if df + do == 0: return {"S": None, "A": None, "L": None}
    A = float((df - do) / (.5 * (df + do)))
    def parti(X):
        L, n = label(X >= prag, OPT); k = [i for i in range(1, n + 1) if (L == i).sum() * px * px >= C["obiecte"]["arie_minima_km2"] - 1e-9]
        if not k: return None
        q = np.array([X[L == i].sum() for i in k]); v = np.array([X[L == i].sum() / X[L == i].max() for i in k]); g = np.array(center_of_mass(X)); r = np.hypot(*(np.array(center_of_mass(X, L, k)) - g).T); return float((q * v).sum() / q.sum()), g, float((q * r).sum() / q.sum())
    a, b = parti(f), parti(o)
    if a is None or b is None: return {"S": None, "A": A, "L": None}
    return {"S": (a[0] - b[0]) / (.5 * (a[0] + b[0])), "A": A, "L": float(np.hypot(*(a[1] - b[1]))) / dmax + 2 * abs(a[2] - b[2]) / dmax}


# ---------------- episoadele și statistica
def _lipsa(x): return x is None or isinstance(x, (float, np.floating)) and math.isnan(x)
def episoade(ore, umed, acop, C, sinoptic_distinct=None):
    """[numărul episodului sau −1 la ceas uscat ori nemăsurat]. ore: grilă orară completă, întregi, pas de o oră; umed: True, False sau None; acop: 0…1 sau None. Se desparte numai dacă între două ore umede sunt cel puțin 12 ore MĂSURATE uscate, toate cu acoperire bună, ora umedă nouă este ea însăși bine acoperită ȘI are o dovadă în
       `sinoptic_distinct` {ora: SHA-256 al documentului}. O oră umedă slab acoperită continuă episodul, dar nu deschide unul. Lipsa datelor sau a dovezii unește. O grilă cu goluri sau un tip greșit este eroare, nu pauză"""
    e = C["episoade"]; n = len(ore); doc = sinoptic_distinct if isinstance(sinoptic_distinct, dict) else {}
    if not n == len(umed) == len(acop): raise ValueError("lungimi diferite")
    if any(isinstance(x, bool) or not isinstance(x, (int, np.integer)) for x in ore): raise ValueError("orele trebuie să fie numere întregi")
    if any(b - a != 1 for a, b in zip(ore, ore[1:])): raise ValueError("grila orară nu este completă și crescătoare")
    for u, a in zip(umed, acop):
        if not (_lipsa(u) or isinstance(u, (bool, np.bool_))): raise ValueError("umed trebuie să fie True, False sau None, nu %r" % (u,))
        if not _lipsa(a) and (isinstance(a, (bool, np.bool_)) or not isinstance(a, (int, float, np.integer, np.floating)) or not 0 <= a <= 1): raise ValueError("acoperire în afara 0…1: %r" % (a,))
    R = []; k = -1; uscat = 0; curat = True
    for t, u, a in zip(ore, umed, acop):
        if _lipsa(u) or _lipsa(a): curat = False; R.append(-1); continue      # oră nemăsurată: nici uscată, nici umedă
        bun = a >= e["acoperire"]
        if not u: curat &= bun; uscat += bun; R.append(-1); continue
        if bun and (k < 0 or (uscat >= e["ore_uscate"] and curat and re.fullmatch("[0-9a-f]{64}", str(doc.get(t, ""))))): k += 1
        R.append(k); uscat = 0; curat = True
    return R


def masuri(T):
    h, m, f, c = np.moveaxis(np.asarray(T, float), -1, 0)
    with np.errstate(all="ignore"): return {"POD": 100 * h / (h + m), "CSI": 100 * h / (h + m + f), "POFD": 100 * f / (f + c), "FA": f}


def diferente(A, B, C):
    """{măsură: (diferența B − A, limita de jos 95 %, limita de sus 95 %, p unilateral pentru „fără câștig”)}; puncte procentuale, FA în pixeli. Episoade întregi, pereche, aceleași extrageri la toate straturile.
       Un episod cu prea puțini pixeli umezi nu intră la POD și CSI, dar intră la alarme"""
    s = C["statistica"]; A, B = np.asarray(A, float), np.asarray(B, float); n = len(A); i = np.random.default_rng(s["samanta"]).integers(0, n, (s["repetari"], n)); u = (A[:, 0] + A[:, 1] >= C["acoperire"]["pixeli_umezi_pe_episod"])[:, None]; R = {}
    if A.ndim != 2 or A.shape != B.shape or A.shape[1] != 4 or not n or not np.isfinite(A).all() or not np.isfinite(B).all() or (A < 0).any() or (B < 0).any(): raise ValueError("tabele goale, negative sau de altă formă")
    if not np.allclose(A[:, 0] + A[:, 1], B[:, 0] + B[:, 1]) or not np.allclose(A.sum(1), B.sum(1)): raise ValueError("cele două variante nu au aceleași cazuri")
    for k in ("POD", "CSI", "POFD", "FA"):
        X, Y = (A * u, B * u) if k in ("POD", "CSI") else (A, B); d0 = float(masuri(Y.sum(0))[k] - masuri(X.sum(0))[k]); d = masuri(Y[i].sum(1))[k] - masuri(X[i].sum(1))[k]; d = d[np.isfinite(d)]
        R[k] = (d0, *(float(x) for x in np.percentile(d, [100 * s["alfa"], 100 * (1 - s["alfa"])])), float((1 + (d <= 0).sum()) / (1 + len(d)))) if len(d) >= .95 * s["repetari"] else (d0, math.nan, math.nan, 1.)
    return R


def holm(p, alfa):
    """{cheie: respinsă ipoteza „fără câștig”} cu corecția Holm"""
    R = {}; merge = True
    for k, (c, x) in enumerate(sorted(p.items(), key=lambda q: q[1])): merge &= x <= alfa / (len(p) - k); R[c] = merge
    return R


def putere(abatere, n, C):
    """puterea aproximativă (normală) a testului unilateral simplu „câștig peste zero”. Este o margine de sus: poarta întreagă cere mai mult, vezi putere_poarta"""
    s = C["statistica"]; N = statistics.NormalDist(); return N.cdf(s["efect_putere_pp"] * math.sqrt(n) / abatere - N.inv_cdf(1 - s["alfa"]))


def abateri(A, B, C):
    """pe episoade: (diferența POD a fiecăruia față de media lor, pp; aceeași diferență la POFD; episoadele cu destui pixeli umezi)"""
    A, B = np.asarray(A, float), np.asarray(B, float); u = A[:, 0] + A[:, 1] >= C["acoperire"]["pixeli_umezi_pe_episod"]; x, y = (np.nan_to_num(masuri(B)[k] - masuri(A)[k]) for k in ("POD", "POFD")); m = x[u].mean() if u.any() else 0.; return np.where(u, x - m, 0), y - y.mean(), u
def abatere_pod(A, B, C): x, _, u = abateri(A, B, C); return float(x[u].std(ddof=1)) if u.sum() > 1 else math.nan


def putere_poarta(K, M, C, castig_pp, neregresie_pp, reducere_fa, sam=None, factor=1., marja=.95):
    """Puterea porții întregi, prin simulare pe EPISOADE: {putere, jos (limita de jos pentru eroarea Monte Carlo), simulari}. K = {strat: (referință, comparator)}, tabele [episod, 4] din calibrare, aceleași episoade la toate straturile.
       Se extrag M episoade întregi, cu toate straturile lor deodată: legăturile dintre praguri, termene și domenii sunt cele măsurate, nu presupuse. Varianta construită = referința + efectul dat + abaterea măsurată a acelui episod (comparator − referință, fără medie). Apoi se aplică exact `reguli`.
       Nu se extrag pixeli independenți: abaterea pe episod cuprinde deja și eroarea de eșantionare. Fără rotunjire la pixeli întregi: ea ar muta efectul. `factor` înmulțește abaterile, pentru sensibilitate"""
    s = C["statistica"]; r = np.random.default_rng(s["samanta"] if sam is None else sam); n = len(next(iter(K.values()))[0]); C2 = Config(C.octeti); C2.update(C); C2["statistica"] = {**s, "repetari": min(500, s["repetari"])}; S0 = s["simulari_putere"]; da = 0; G = {}
    for k, (A, B) in K.items():
        A = np.asarray(A, float); x, y, _ = abateri(A, B, C); um, us = A[:, 0] + A[:, 1], A[:, 2] + A[:, 3]; e = castig_pp if k[2] >= 5 else neregresie_pp
        h = np.clip(A[:, 0] + um * (e + factor * x) / 100, 0, um); f = np.clip(A[:, 2] * (1 - reducere_fa) + us * factor * y / 100, 0, us); G[k] = A, np.c_[h, um - h, f, us - f]
    for _ in range(S0): i = r.integers(0, n, M); rau, lips, _, _ = reguli({k: (a[i], b[i]) for k, (a, b) in G.items()}, C2); da += not rau and not lips
    q = da / S0; z = statistics.NormalDist().inv_cdf(marja); return {"putere": q, "jos": max(0., (q + z * z / 2 / S0 - z * math.sqrt(q * (1 - q) / S0 + z * z / 4 / S0 ** 2)) / (1 + z * z / S0)), "simulari": S0}


def fara_un_episod(A, B, masura="POD"):
    """diferența fără fiecare episod, pe rând: (minim, maxim). Arată dacă un singur episod duce rezultatul"""
    A, B = np.asarray(A, float), np.asarray(B, float); d = [float(masuri(B.sum(0) - B[k])[masura] - masuri(A.sum(0) - A[k])[masura]) for k in range(len(A))]; return min(d), max(d)


def straturi(C): c = C["celule"]; b = [tuple(c["primara"])] + [tuple(x) for x in c["confirmare"]]; return b, b + [(d, t, p) for d, t in sorted({(x[0], x[1]) for x in b}) for p in c["neregresie_praguri"]]


def reguli(S, C):
    """numai socoteala pragurilor pe S = {strat: (A, B)}: (motive de respingere, lipsuri, diferențe, Holm). Nu este un verdict: verdictul îl dă numai dosar.judeca, după verificarea fișierelor"""
    (prim, *conf), cer = straturi(C); rau, lips = [], []; ner = [k for k in cer if k not in [prim] + conf]; D = {k: diferente(*S[k], C) for k in cer if k in S}; ref = C["alarme"]["pofd_referinta_calibrare"] or {}
    for k, d in D.items():
        if d["FA"][0] > 0 or d["POFD"][0] > 1e-12: rau.append("%s: mai multe alarme false (%+d pixeli, %+.3f pp)" % (k, d["FA"][0], d["POFD"][0]))
        r = ref.get("|".join(map(str, k))); m = None if r is None else min(C["alarme"]["marja_pp"], C["alarme"]["marja_parte_din_referinta"] * r)
        if m is None: lips.append("%s: lipsește POFD de referință din calibrare" % (k,))
        elif not d["POFD"][2] <= m + 1e-12: lips.append("%s: limita de sus a POFD %.3f pp trece de marja %.3f" % (k, d["POFD"][2], m))
        n = int((np.asarray(S[k][0])[:, :2].sum(1) >= C["acoperire"]["pixeli_umezi_pe_episod"]).sum())
        if n < C["episoade"]["minim"]: lips.append("%s: %d episoade umede din %d" % (k, n, C["episoade"]["minim"]))
        if k in ner:
            for q in ("POD", "CSI"):
                if not d[q][0] >= 0: rau.append("%s: %s scade cu %.2f pp" % (k, q, -d[q][0]))
                elif not d[q][1] >= -C["pod_csi_pierdere_pp"]: lips.append("%s: limita de jos la %s este %.2f pp" % (k, q, d[q][1]))
    if prim in D:
        d = D[prim]["POD"]
        if not d[0] >= C["castig_pod_pp"]: rau.append("celula primară: POD %+.2f pp, cerut +%g" % (d[0], C["castig_pod_pp"]))
        elif d[3] > C["statistica"]["alfa"]: lips.append("celula primară: câștigul nu este semnificativ (p = %.3f)" % d[3])
    H = holm({k: D[k]["POD"][3] for k in conf if k in D}, C["statistica"]["alfa"]); [lips.append("%s: neconfirmat după Holm" % (k,)) for k, v in H.items() if not v]; return rau, lips, D, H


# ---------------- datele: ce exista la emitere, cumulele, OPERA
def disponibil(T0, vazut, prelucrare, reprocesat=False, scris_pe_server=None, valabil=None):
    """True numai dacă fișierul fusese văzut de noi și prelucrat până la T0. Ora scrierii pe server sau a rulării nu este dovadă (ADV-14, ADV-15)"""
    if vazut is None: raise Scurgere("fără ora primei observări; scrierea pe server (%s) nu este dovadă" % scris_pe_server)
    if vazut + prelucrare > T0: raise Scurgere("disponibil la %s, după emiterea de la %s" % (vazut + prelucrare, T0))
    if reprocesat: raise Scurgere("NON_NRT_WARNING: produs reprocesat, în afara comparației operaționale")
    return True


UNITATI = {"kg m-2": 1., "kg m**-2": 1., "mm": 1., "m": 1000.}
def cumul_intre(a, b):
    """mm între sfârșitul lui a și sfârșitul lui b. a, b: {rulare, de, pana, unitate, val}. Refuză ce nu se poate scădea sigur: altă rulare, alt început, unitate necunoscută sau intensitate, cumul care scade"""
    for x in (a, b):
        if x["unitate"] not in UNITATI: raise Ambiguu("unitate neacceptată pentru un cumul: " + x["unitate"])
        v = np.asarray(x["val"], float)
        if not x["pana"] > x["de"]: raise Ambiguu("interval gol sau inversat: %s–%s" % (x["de"], x["pana"]))
        if not v.size or not np.isfinite(v).all() or v.min() * UNITATI[x["unitate"]] < -.01: raise Ambiguu("cumul negativ, lipsă sau nevalid")
    if a["rulare"] != b["rulare"]: raise Ambiguu("rulări diferite")
    if np.shape(a["val"]) != np.shape(b["val"]): raise Ambiguu("grile diferite")
    y = np.maximum(np.asarray(b["val"], float) * UNITATI[b["unitate"]], 0)
    if b["de"] == a["pana"]: return y                        # contorul a fost resetat: b este deja intervalul
    if b["de"] != a["de"] or b["pana"] <= a["pana"]: raise Ambiguu("intervale %s–%s și %s–%s" % (a["de"], a["pana"], b["de"], b["pana"]))
    d = y - np.asarray(a["val"], float) * UNITATI[a["unitate"]]
    if np.nanmin(d) < -.01: raise Ambiguu("cumulul scade cu %.2f mm" % -np.nanmin(d))
    return np.maximum(d, 0)


def interval_medie(x, ep, C, pe_episoade=True):
    """intervalul de 95 % al mediei; cu pe_episoade se extrag episoade întregi, altfel valori separate (subestimează)"""
    x, ep = np.asarray(x, float), np.asarray(ep); r = np.random.default_rng(C["statistica"]["samanta"]); n = C["statistica"]["repetari"]
    if pe_episoade: k = np.unique(ep); s = np.array([x[ep == q].sum() for q in k]); m = np.array([(ep == q).sum() for q in k]); i = r.integers(0, len(k), (n, len(k))); d = s[i].sum(1) / m[i].sum(1)
    else: d = np.array([x[r.integers(0, len(x), len(x))].mean() for _ in range(n)])
    return tuple(float(q) for q in np.percentile(d, [2.5, 97.5]))


def limite_lipsa(depasiri, n, lipsa):
    """frecvența depășirilor la stații–zile, cu marginile ei dacă toate perechile lipsă ar fi fost fără, respectiv cu depășire. Nu este o suprafață"""
    return {"ce": "frecvența depășirilor la stații–zile", "masurat": depasiri / n, "jos": depasiri / (n + lipsa), "sus": (depasiri + lipsa) / (n + lipsa), "acoperire": n / (n + lipsa)}


def deplasare(A, B):
    """(rânduri, coloane) între două câmpuri, din corelația de fază a formelor normalizate: un factor de cantitate nu schimbă rezultatul (ADV-13)"""
    f = lambda X: (lambda Y: (Y - Y.mean()) / (Y.std() or 1))(np.sqrt(np.maximum(np.nan_to_num(X), 0))); G = np.fft.fft2(f(B)) * np.conj(np.fft.fft2(f(A))); c = np.fft.ifft2(G / np.maximum(np.abs(G), 1e-12)).real; i = np.unravel_index(c.argmax(), c.shape); return tuple(int(k - n if k > n // 2 else k) for k, n in zip(i, c.shape))
