"""Când este o comparație o dovadă. Același fișier în PR #45, #46 și #47, după B45-6, B46-6 și B47-1. Funcții pure.
   Un set = o combinație (domeniu, strat, termen, prag): tabelele pe zile ale referinței și ale variantei, pe aceleași cazuri, plus serviciul complet. Trei răspunsuri:
   ADMIS; RESPINS (măsurat și neîndeplinit); NECONCLUDENT (nu este destulă dovadă). Numai primul permite un pas mai departe, iar acela rămâne al proprietarului."""
import dataclasses, datetime as dt
import numpy as np
ADMIS, RESPINS, NECONCLUDENT = "ADMIS", "RESPINS", "NECONCLUDENT"


@dataclasses.dataclass(frozen=True)
class Cerinte:
    """fixate înaintea scorurilor; se pot numai înăspri"""
    zile: int = 30; episoade_umede: int = 10; episoade_uscate: int = 5; evenimente: int = 200       # evenimente: cazuri observate peste prag, pe strat și termen
    acoperire: float = .95; rezerva: float = .05                                                      # partea din cazurile nominale evaluate pereche; partea servită prin rezervă
    umed: float = .01; maxim: int = 120                                                               # o zi este umedă dacă cel puțin atâta parte din cazurile ei trec pragul; perioada cea mai lungă, în zile


@dataclasses.dataclass
class Set:
    zile: list                 # zilele calendaristice, în ordine, fără repetare
    A: np.ndarray              # [zi, 4]: lovituri, ratări, alarme false, corecte uscate; referința
    B: np.ndarray              # la fel, varianta, pe exact aceleași cazuri
    nominale: np.ndarray       # [zi]: cazurile cu adevăr valid, fie că au sau nu prognoză
    serviciu: np.ndarray       # [zi, 4]: varianta servită complet: unde lipsește, referința (rezerva); pe toate cazurile cu adevăr și referință
    referinta: np.ndarray      # [zi, 4]: referința pe aceleași cazuri ca `serviciu`
    din_rezerva: np.ndarray    # [zi]: câte cazuri din `serviciu` vin din rezervă


def scor(x):
    h, m, f, c = np.moveaxis(np.asarray(x, float), -1, 0); n = h + m + f + c
    with np.errstate(all="ignore"): r = (h + m) * (h + f) / n; return {"POD": h / (h + m), "FAR": f / (h + f), "CSI": h / (h + m + f), "ETS": (h - r) / (h + m + f - r), "FA": f}


def episoade(zile, umed):
    """blocul fiecărei zile: zile consecutive de același fel (umed / uscat) sunt un singur episod; un gol în calendar rupe episodul"""
    o, b = [], -1
    for i, z in enumerate(zile):
        if i == 0 or (z - zile[i - 1]).days != 1 or bool(umed[i]) != bool(umed[i - 1]): b += 1
        o.append(b)
    return np.array(o, int)


def zi_umeda(T, c): T = np.asarray(T, float); n = T.sum(1); return (T[:, 0] + T[:, 1]) >= np.maximum(c.umed * n, 1e-9)


def numara(zile, T, c):
    """(episoade umede, episoade uscate, evenimente), numai din observații"""
    if not len(zile): return 0, 0, 0
    T = np.asarray(T, float); u = zi_umeda(T, c); e = episoade(zile, u); return len(set(e[u])), len(set(e[~u])), int((T[:, 0] + T[:, 1]).sum())


def sfarsit(zile, straturi, c):
    """Ultima zi a perioadei de decizie: prima la care TOATE straturile au zilele, episoadele și evenimentele cerute; None dacă nu se ajunge acolo în c.maxim zile.
       straturi: {nume: ([zi, 2] observate peste / sub prag)}. Se uită numai la observații, niciodată la prognoze, deci perioada nu se poate opri când scorul arată bine"""
    for n in range(c.zile, min(len(zile), c.maxim) + 1):
        if all((lambda w, d, e: w >= k.episoade_umede and d >= k.episoade_uscate and e >= k.evenimente)(*numara(zile[:n], np.c_[O[:n, 0], 0 * O[:n, 0], 0 * O[:n, 0], O[:n, 1]], k)) for O, k in straturi.values()): return zile[n - 1]
    return None


def intervale(A, B, ep, rep=2000, sam=2027):
    """{măsură: (diferența B − A, 2,5 %, 97,5 %)}, reeșantionând episoade întregi, pereche"""
    n = int(ep.max()) + 1; S = lambda T: np.stack([T[ep == e].sum(0) for e in range(n)]); a, b = S(A), S(B); i = np.random.default_rng(sam).integers(0, n, (rep, n)); x, y, x0, y0 = scor(a[i].sum(1)), scor(b[i].sum(1)), scor(a.sum(0)), scor(b.sum(0)); r = {}
    for k in x0:
        d = y[k] - x[k]; d = d[np.isfinite(d)]; r[k] = (float(y0[k] - x0[k]),) + (tuple(np.percentile(d, [2.5, 97.5])) if len(d) >= .95 * rep else (np.nan, np.nan))
    return r


def lipsuri(s, calendar, c):
    """de ce setul nu este încă o dovadă; gol dacă este"""
    n = []; Z = list(s.zile); T = [np.asarray(x) for x in (s.A, s.B, s.serviciu, s.referinta)]; nom, rez = np.asarray(s.nominale), np.asarray(s.din_rezerva)
    if any(not isinstance(z, dt.date) or isinstance(z, dt.datetime) for z in Z) or Z != sorted(set(Z)): return ["zile repetate sau în dezordine"]
    if any(x.shape != (len(Z), 4) for x in T) or nom.shape != (len(Z),) or rez.shape != (len(Z),): return ["tabele de altă mărime decât zilele"]
    if any(not np.isfinite(x).all() or (x < 0).any() or (x != np.round(x)).any() for x in T + [nom, rez]): return ["numărători nevalide"]
    if not set(Z) <= set(calendar): n.append("zile din afara perioadei fixate: %s" % sorted(set(Z) - set(calendar))[:3])
    lz = sorted(set(calendar) - set(Z)); A, B, S, R = T
    if len(lz) > (1 - c.acoperire) * len(calendar): n.append("lipsesc %d zile din %d" % (len(lz), len(calendar)))
    if len(Z) < c.zile: n.append("%d zile, minimum %d" % (len(Z), c.zile))
    if not np.array_equal(A[:, 0] + A[:, 1], B[:, 0] + B[:, 1]) or not np.array_equal(A.sum(1), B.sum(1)): n.append("alte cazuri la cele două părți")
    if not np.array_equal(R[:, 0] + R[:, 1], S[:, 0] + S[:, 1]) or not np.array_equal(R.sum(1), S.sum(1)): n.append("alte cazuri la serviciul complet")
    if (A.sum(1) > nom).any() or (S.sum(1) > nom).any() or (rez > S.sum(1)).any(): n.append("mai multe cazuri decât cele nominale")
    N = nom.sum()
    if not N or A.sum() < c.acoperire * N: n.append("evaluate pereche %.1f %% din cazurile cu adevăr, minimum %.0f %%" % (100 * A.sum() / max(N, 1), 100 * c.acoperire))
    if not N or S.sum() < c.acoperire * N: n.append("serviciul complet acoperă %.1f %%" % (100 * S.sum() / max(N, 1)))
    if S.sum() and rez.sum() > c.rezerva * S.sum(): n.append("%.1f %% din serviciu vine din rezervă, maximum %.0f %%" % (100 * rez.sum() / S.sum(), 100 * c.rezerva))
    # lipsa nu are voie să fie mai deasă când plouă
    pe, pt = (A[:, 0] + A[:, 1]).sum(), (R[:, 0] + R[:, 1]).sum()
    if pt and pe < c.acoperire * pt: n.append("evaluate pereche numai %.1f %% din cazurile cu ploaie" % (100 * pe / pt))
    if len(Z):
        w, d, _ = numara(Z, R, c)                            # pe toate cazurile cu adevăr, nu numai pe cele rămase în pereche
        if w < c.episoade_umede: n.append("%d episoade cu ploaie, minimum %d" % (w, c.episoade_umede))
        if d < c.episoade_uscate: n.append("%d episoade uscate, minimum %d" % (d, c.episoade_uscate))
    if pe < c.evenimente: n.append("%d evenimente observate, minimum %d" % (pe, c.evenimente))
    return n


def judeca(s, calendar, c, criterii):
    """criterii: {"POD": 0.10, "FA": 0, "FAR": 0, "CSI": ">0", ...}. Număr la POD, CSI, ETS: câștig minim; la FA, FAR: creștere maximă; „>0”: limita inferioară peste zero; „>=0”: limita inferioară nu sub zero.
       Întoarce (verdict, motive, intervale). Aceleași criterii de alarme și de POD se cer și serviciului complet"""
    l = lipsuri(s, calendar, c)
    if l: return NECONCLUDENT, l, None
    A, B, S, R = (np.asarray(x, float) for x in (s.A, s.B, s.serviciu, s.referinta)); e = episoade(s.zile, zi_umeda(R, c)); I = intervale(A, B, e); J = intervale(R, S, e); nec, rau = [], []
    for k, v in criterii.items():
        d, lo, hi = I[k]
        if k not in ("FA", "FAR") and (not np.isfinite([d, lo, hi]).all() or not lo < hi and d != 0): nec.append("%s: interval nedefinit sau degenerat" % k); continue
        if k in ("FA", "FAR"):
            if np.isnan(d) and k == "FAR": nec.append("FAR: nedefinit"); continue
            if d > v + 1e-12: rau.append("%s crește cu %.4g" % (k, d))
        elif v == ">0":
            if not lo > 0: rau.append("%s: %+.4f [%.4f, %.4f], câștigul nu este demonstrat" % (k, d, lo, hi))
        elif v == ">=0":
            if not lo >= 0: rau.append("%s: %+.4f [%.4f, %.4f]" % (k, d, lo, hi))
        else:
            if d < v - 1e-12: rau.append("%s %+.4f, minimum %+.4f" % (k, d, v))
            if v > 0 and not lo > 0: rau.append("%s: limita inferioară %.4f nu este peste zero" % (k, lo))
    if J["FA"][0] > criterii.get("FA", 0) + 1e-12: rau.append("serviciul complet: alarme false în plus")
    if not J["POD"][0] >= 0: rau.append("serviciul complet: POD scade")
    return (RESPINS if rau else NECONCLUDENT if nec else ADMIS), rau + nec, I


def verdict(seturi, cerute, calendar, c, criterii, neregresie, prag_neregresie=1e-6):
    """seturi {cheie: Set}; cerute: cheile obligatorii; criterii {cheie: criteriile}; c: Cerinte sau {cheie: Cerinte}; neregresie {termen: diferența maximă, numeric, față de prognoza actuală}. Un singur RESPINS: respins; altfel un singur gol: neconcludent"""
    M, V = [], []
    for k in cerute:
        cc = c[k] if isinstance(c, dict) else c
        if k not in seturi: V.append(NECONCLUDENT); M.append("%s: nemăsurat" % (k,)); continue
        v, m, _ = judeca(seturi[k], calendar, cc, criterii[k]); V.append(v); M += ["%s: %s" % (k, x) for x in m]
    for L, d in (neregresie or {None: None}).items():
        if d is None or not np.isfinite(d): V.append(NECONCLUDENT); M.append("celelalte termene (%s): nemăsurate" % L)
        elif d > prag_neregresie: V.append(RESPINS); M.append("termenul %s se schimbă cu %.4g" % (L, d))
    return RESPINS if RESPINS in V else NECONCLUDENT if NECONCLUDENT in V else ADMIS, M
