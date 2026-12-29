"""Regulile din PROTOCOL.md: alegerea rulării la ora emiterii, cazurile comune, episoadele, verdictul. Funcții pure; niciun fișier, nicio rețea."""
import datetime as dt, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dovada
H = dt.timedelta(hours=1); TERMENE = (4, 5, 6); DOMENII = ("romania", "galati"); PRAG = .5


def alege(t, L, aparut):
    """aparut {(rulare, termen de la rulare): ora la care câmpul era disponibil sau None}. Rularea cea mai nouă al cărei câmp pentru ora valabilă t+L exista la t; (rulare, termen) sau None"""
    B = [(r, h) for (r, h), a in aparut.items() if r + h * H == t + L * H and a is not None and a <= t]; return max(B) if B else None


def comune(y, **parti):
    """cazul rămâne numai dacă adevărul și toate părțile au valoare finită; ce este negativ se consideră nevalid, nu zero"""
    X = {"adevar": y, **parti}; bun = {k: np.isfinite(v) & (np.nan_to_num(v, nan=-1) >= 0) for k, v in X.items()}; k = np.logical_and.reduce(list(bun.values())); return k, {"cazuri": int(k.size), "comune": int(k.sum()), **{"nevalid_" + n: int((~b).sum()) for n, b in bun.items()}}


def tabel(y, f, zi, nz, prag=PRAG): o, p = y >= prag, f >= prag; return np.stack([np.bincount(zi[k], minlength=nz) for k in (o & p, o & ~p, ~o & p, ~o & ~p)], 1).astype(float)


def fa_set(zile, zi, y, A, B, C, prag=PRAG):
    """Set-ul pentru dovada.py. A: produsul de azi al portalului; B: 0,1° oficial (numai pentru cazurile comune); C: 0,05° oficial; NaN sau negativ = lipsă.
       Serviciul complet: unde C lipsește se dă A, pe toate cazurile cu adevăr și A valide, deci o cădere a sursei noi nu poate scoate din calcul cazurile ei grele"""
    zi = np.asarray(zi); y, A, B, C = (np.where(np.nan_to_num(np.asarray(x, float), nan=-1) >= 0, x, np.nan).astype(float) for x in (y, A, B, C)); n = len(zile); k = comune(y, A=A, B=B, C=C)[0]; v = np.isfinite(y); s = v & np.isfinite(A); r = np.isnan(C); f = np.where(r, A, C); T = lambda x, m: tabel(y[m], x[m], zi[m], n, prag)
    return dovada.Set(list(zile), T(A, k), T(C, k), np.bincount(zi[v], minlength=n), T(f, s), T(A, s), np.bincount(zi[s & r], minlength=n))


# fixate pe 29.12.2026, înaintea oricărui scor (B46-6)
STRATURI = {"0,5 mm": (.5, dovada.Cerinte(zile=30), {"POD": 0, "FA": 0, "CSI": ">0", "ETS": ">0"}),
            "2,5 mm": (2.5, dovada.Cerinte(zile=30, episoade_umede=8, evenimente=100, umed=.001), {"POD": 0, "FA": 0})}
CERUTE = [(d, s, L) for d in DOMENII for s in STRATURI for L in TERMENE]
CELELALTE = tuple("%s +%d h" % (c, L) for c in ("t2m", "vant 10 m", "rafala", "umezeala") for L in TERMENE)


def verdict(seturi, calendar, celelalte):
    """seturi {(domeniu, strat, termen): Set}; calendar: zilele perioadei fixate; celelalte {mărime și termen: cu cât crește eroarea medie absolută față de A}, numeric, cel mult 0"""
    c = celelalte or {}; return dovada.verdict(seturi, CERUTE, calendar, {k: STRATURI[k[1]][1] for k in CERUTE}, {k: STRATURI[k[1]][2] for k in CERUTE}, {k: c.get(k) for k in CELELALTE}, 0)
