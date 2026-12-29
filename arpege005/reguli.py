"""Regulile din PROTOCOL.md: alegerea rulării la ora emiterii, cazurile comune, episoadele, verdictul. Funcții pure; niciun fișier, nicio rețea."""
import collections, datetime as dt
import numpy as np
H = dt.timedelta(hours=1); TERMENE = (4, 5, 6); DOMENII = ("romania", "galati"); ZILE_MIN = 30; PRAG = .5


def alege(t, L, aparut):
    """aparut {(rulare, termen de la rulare): ora la care câmpul era disponibil sau None}. Rularea cea mai nouă al cărei câmp pentru ora valabilă t+L exista la t; (rulare, termen) sau None"""
    B = [(r, h) for (r, h), a in aparut.items() if r + h * H == t + L * H and a is not None and a <= t]; return max(B) if B else None


def comune(y, **parti):
    """cazul rămâne numai dacă adevărul și toate părțile au valoare finită; ce este negativ se consideră nevalid, nu zero"""
    X = {"adevar": y, **parti}; bun = {k: np.isfinite(v) & (np.nan_to_num(v, nan=-1) >= 0) for k, v in X.items()}; k = np.logical_and.reduce(list(bun.values())); return k, {"cazuri": int(k.size), "comune": int(k.sum()), **{"nevalid_" + n: int((~b).sum()) for n, b in bun.items()}}


def episoade(zile, ploaie):
    """numărul blocului pentru fiecare zi: zile consecutive cu ploaie observată = un episod; zile uscate consecutive = alt bloc; un gol în calendar rupe blocul"""
    o, b = [], -1
    for i, z in enumerate(zile):
        if i == 0 or (z - zile[i - 1]).days != 1 or ploaie[i] != ploaie[i - 1]: b += 1
        o.append(b)
    return np.array(o)


def tabel(y, f, zi, nz, prag=PRAG): o, p = y >= prag, f >= prag; return np.stack([np.bincount(zi[k], minlength=nz) for k in (o & p, o & ~p, ~o & p, ~o & ~p)], 1).astype(float)


def scor(x):
    h, m, f, c = np.moveaxis(np.asarray(x, float), -1, 0); r = (h + m) * (h + f) / np.maximum(h + m + f + c, 1)
    with np.errstate(all="ignore"): return {"POD": h / (h + m), "FAR": f / (h + f), "CSI": h / (h + m + f), "ETS": (h - r) / (h + m + f - r)}


def interval(A, B, bloc, rep=2000, sam=5):
    """B − A, reeșantionare pereche pe blocuri întregi"""
    n = int(bloc.max()) + 1; S = lambda T: np.stack([T[bloc == b].sum(0) for b in range(n)]); a, b = S(A), S(B); i = np.random.default_rng(sam).integers(0, n, (rep, n)); x, y = scor(a[i].sum(1)), scor(b[i].sum(1)); return {k: np.nanpercentile(y[k] - x[k], [2.5, 97.5]).tolist() for k in x}


def verdict(T, zile, bloc, intens=None):
    """T[(domeniu, termen)] = (tabelul A, tabelul C) pe zile, la 0,5 mm; intens: la fel, la 2,5 mm"""
    n = [] if len(zile) >= ZILE_MIN else ["numai %d zile din %d" % (len(zile), ZILE_MIN)]
    for d in DOMENII:
        for L in TERMENE:
            q = "%s +%d h: " % (d, L)
            if (d, L) not in T: n.append(q + "nemăsurat"); continue
            A, C = T[d, L]
            if not (np.array_equal(A[:, 0] + A[:, 1], C[:, 0] + C[:, 1]) and np.array_equal(A.sum(1), C.sum(1))): n.append(q + "alte cazuri la cele două părți"); continue
            a, c = scor(A.sum(0)), scor(C.sum(0)); i = interval(A, C, bloc)
            if not (A[:, 0] + A[:, 1]).sum(): n.append(q + "fără ploaie observată"); continue
            if C[:, 2].sum() > A[:, 2].sum(): n.append(q + "alarme false în plus")
            if c["POD"] < a["POD"]: n.append(q + "POD scade")
            for k in ("CSI", "ETS"):
                if not i[k][0] > 0: n.append(q + k + " fără câștig demonstrat")
            if intens is None or (d, L) not in intens: n.append(q + "≥ 2,5 mm nemăsurat")
            else:
                x, y = (scor(z.sum(0)) for z in intens[d, L])
                if not (y["POD"] >= x["POD"] and intens[d, L][1][:, 2].sum() <= intens[d, L][0][:, 2].sum()): n.append(q + "regresie la ≥ 2,5 mm")
    return not n, n
