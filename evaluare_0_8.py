#!/usr/bin/env python3
"""Evaluarea pereche a precipitațiilor la 0–8 h (experimental, 27.12.2026). Nu este chemată de producție și nu schimbă ponderi, scoruri sau pagini.

Ce o deosebește de pagina Evaluare: toate prognozele se compară pe EXACT aceleași perechi (stație, oră, emitere). O pereche la care lipsește una dintre
prognoze sau măsurătoarea se scoate pentru toate; o lipsă nu devine zero. Pentru fiecare emitere se ia numai ultima rulare a modelului reținută ÎNAINTE de
emitere (momentul reținerii din fișierele evaluării), deci nimic aflat ulterior.

Adevărul: ploaia orară din WIS2 (ANM), neamestecată cu evaluarea oficială. În perioada studiată EUMETNET era oprit, deci prognozele NOWCAST PRO reținute sunt
cele de bază, fără WIS2: observațiile de verificare nu au intrat în ele.

Datele: extrage_0_8.py (rulat numai de citire în Actions) → date_proba/prognoze_0_8.npz.xz."""
import collections
import io
import json
import lzma
import sys
from datetime import datetime, timezone

import numpy as np

PRAGURI = (0.1, 0.5, 1.0, 2.0, 5.0)
INTERVALE = ((0, 60, "0–1 h"), (60, 120, "1–2 h"), (120, 240, "2–4 h"), (240, 360, "4–6 h"), (360, 480, "6–8 h"))   # după sfârșitul orei prognozate
MODELE = ("ALADIN", "ICON", "ECMWF"); IMGW = ("ALARO IMGW", "ICON IMGW", "AROME IMGW")
GALATI = (45.4353, 28.0080); RAZA_KM = 100.0
BLOC_H = 6                                              # orele vecine nu sunt independente: reeșantionarea se face pe blocuri de 6 ore


def epoca(s):
    return int(datetime.strptime(s, {10: "%Y%m%d%H", 12: "%Y%m%d%H%M", 13: "%Y-%m-%dT%H"}[len(s)]).replace(tzinfo=timezone.utc).timestamp())


class Date:
    def __init__(self, cale):
        with lzma.open(cale) as fh:
            z = np.load(io.BytesIO(fh.read()))
        self.ids = [str(x) for x in z["ids"]]; self.nume = [str(x) for x in z["nume"]]; desf = lambda v: np.where(v == 65535, np.nan, v / 100.0)
        self.gal = np.hypot((z["lon"] - GALATI[1]) * 111.32 * np.cos(np.radians(GALATI[0])), (z["lat"] - GALATI[0]) * 110.57) <= RAZA_KM
        self.obs = {epoca(t) // 3600: np.array([np.nan if (w := y.get(s[-5:])) is None or w[0] is None else w[0] for s in self.ids], float) for t, y in json.loads(str(z["w"])).items()}
        self.F = collections.defaultdict(dict)          # nume → {(emiterea în s, ora de valabilitate): (valorile, momentul reținerii)}
        for k, v, c in zip(z["fk"], desf(z["fv"]), z["fc"]):
            n, e, vt, _ = str(k).split("|"); self.F[n][epoca(e), int(vt)] = (v, int(c))
        self.qpe = {epoca(str(k).split("|")[0]) // 3600: v for k, v in zip(z["qk"], desf(z["qv"]))}
        self.mg = collections.defaultdict(dict)
        for k, v in zip(z["mgk"], desf(z["mgv"])):
            e, c = str(k).split("|"); self.mg[e][c] = v

    def model(self, n, t0, vt):
        """valorile ultimei rulări cunoscute la momentul t0 (secunde), sau None"""
        c = [(e, x[0]) for (e, v), x in self.F[n].items() if v == vt and e <= t0 and x[1] <= t0]
        return max(c, key=lambda q: q[0])[1] if c else None


def orar(cadre, minut0, maxim=480):
    """{sfârșitul orei în minute de la emitere: mm} din pagina 0–8 h. cadre: f10 … f480 (mm/h), a60 (cumulul primei ore). Metoda trapezelor, ca în evaluare.py;
       orele care nu sunt acoperite întreg lipsesc"""
    R = {int(k[1:]): v for k, v in cadre.items() if k[0] == "f"}; ks = sorted(R); out = {}

    def la(p):
        a, b = max(k for k in ks if k <= p), min(k for k in ks if k >= p); return R[a] if a == b else R[a] + (R[b] - R[a]) * (p - a) / (b - a)
    for L in range(60 - minut0 if minut0 else 60, maxim + 1, 60):
        if L - 60 == 0 and "a60" in cadre:
            out[L] = cadre["a60"]
        elif L - 60 >= ks[0] and L <= ks[-1]:
            P = sorted({L - 60, L} | {k for k in ks if L - 60 < k < L}); out[L] = sum((la(a) + la(b)) / 2 * (b - a) / 60 for a, b in zip(P, P[1:]))
    return out


# ---------------- variantele experimentale: fără parametri reglați pe aceste date ----------------
def media(M):
    return np.mean(M, 0)


def media_distributie(M):
    """media pentru loc, distribuția membrilor pentru intensitate (probability-matched mean, Ebert 2001): media simplă întinde aria și taie vârfurile"""
    m = np.mean(M, 0); ordin = np.lexsort((np.max(M, 0), m)); s = np.sort(np.asarray(M).ravel()); k = len(M); out = np.empty(m.size); out[ordin] = s[k // 2::k][:m.size]; return out


VARIANTE = {"media modelelor": (media, False), "media, distribuția membrilor": (media_distributie, False), "media cu radarul": (media, True), "media cu radarul, distribuția membrilor": (media_distributie, True)}


def perechi(D, ref, modele, interval, regiune=None):
    """{nume: valori}, cu "obs", "bloc", "ora" și "membri" (modele × perechi), pe perechile comune. ref: „radar” (extrapolarea), „drumuri” sau „pagina 0–8 h”"""
    lo, hi = interval; X = collections.defaultdict(list); ore = set(); emiteri = set()
    if ref == "pagina 0–8 h":
        E = [(epoca(e), (epoca(e) + 60 * L) // 3600, v) for e, c in sorted(D.mg.items()) for L, v in orar(c, int(e[-2:])).items()]
    else:
        E = [(e, vt, v) for (e, vt), (v, _) in sorted(D.F[ref].items())]
    for e, vt, v in E:
        if not lo < vt * 60 - e / 60 <= hi or vt not in D.obs:
            continue
        M = [D.model(n, e, vt) for n in modele]
        if any(m is None for m in M):
            continue
        ok = np.isfinite(D.obs[vt]) & np.isfinite(v) & np.all(np.isfinite(M), 0)
        if ok.sum() < 10:
            continue
        M = [m[ok] for m in M]; g = D.gal[ok] if regiune == "galati" else np.ones(ok.sum(), bool)
        if not g.any():
            continue
        ore.add(vt); emiteri.add(e); X["obs"].append(D.obs[vt][ok][g]); X[ref].append(v[ok][g]); X["bloc"].append(np.full(g.sum(), vt // BLOC_H)); X["membri"].append(np.array(M)[:, g])
        for n, m in zip(modele, M):
            X[n].append(m[g])
        for n, (f, cu) in VARIANTE.items():             # calculate pe toată țara, apoi tăiate la regiune
            X[n].append(f(M + [v[ok]] if cu else M)[g])
    if not X:
        return None
    out = {k: np.concatenate(v, axis=-1) for k, v in X.items()}; out["ore"], out["emiteri"] = len(ore), len(emiteri); return out


# ---------------- scorurile ----------------
def tabel(f, o, prag):
    a, b = f >= prag, o >= prag; return np.array([(a & b).sum(), (~a & b).sum(), (a & ~b).sum()], float)


def rap(a, b):
    return float(a / b) if b else None


def scor(f, o):
    r = {"n": int(o.size), "MAE": float(np.abs(f - o).mean()), "RMSE": float(np.sqrt(((f - o) ** 2).mean())), "ME": float((f - o).mean())}
    for p in PRAGURI:
        h, m, a = tabel(f, o, p); r[p] = {"ev": int(h + m), "POD": rap(h, h + m), "FAR": rap(a, h + a), "CSI": rap(h, h + m + a), "BIAS": rap(h + a, h + m)}
    return r


def diferenta(f, g, o, bloc, prag, n=2000, sem=1):
    """CSI(f) − CSI(g) pe aceleași perechi și intervalul de 95 %, reeșantionând blocuri de 6 ore"""
    B = np.unique(bloc); T = np.array([[tabel(x[bloc == b], o[bloc == b], prag) for b in B] for x in (f, g)]); c = lambda t: t[..., 0] / np.maximum(t.sum(-1), 1e-9)
    i = np.random.default_rng(sem).integers(0, len(B), (n, len(B))); d = c(T[0][i].sum(1)) - c(T[1][i].sum(1)); return float(c(T[0].sum(0)) - c(T[1].sum(0))), float(np.quantile(d, .025)), float(np.quantile(d, .975)), len(B)


def pe_zile(X, nume, prag):
    """{ziua UTC: {prognoza: (cazuri, CSI)}}: un câștig care vine dintr-o singură zi nu este încă o dovadă"""
    zi = X["bloc"] * BLOC_H // 24; return {datetime.fromtimestamp(int(z) * 86400, timezone.utc).strftime("%d.%m"): {n: (int((X["obs"][zi == z] >= prag).sum()), scor(X[n][zi == z], X["obs"][zi == z])[prag]["CSI"]) for n in nume} for z in np.unique(zi)}


def brier(membri, o, prag):
    """Brier al fracției de modele peste prag, față de frecvența din eșantion. Climatologia din același eșantion avantajează referința, deci BSS e prudent"""
    p = (membri >= prag).mean(0); y = o >= prag; c = y.mean(); b = ((p - y) ** 2).mean(); return float(b), (float(1 - b / (c * (1 - c))) if 0 < c < 1 else None)


def plafon(D):
    """cât de bine vede radarul, fără pluviometre, chiar ora deja încheiată: limita practică a oricărei prognoze verificate la pluviometre"""
    P = [(v[ok], D.obs[t][ok]) for t, v in sorted(D.qpe.items()) if t in D.obs for ok in [np.isfinite(v) & np.isfinite(D.obs[t])]]
    f, o = (np.concatenate(x) for x in zip(*P)); return scor(f, o), float(f.sum() / o.sum()), len(P)


def rezultate(D):
    R = {}
    s, rs, no = plafon(D); R["plafon"] = {"scor": s, "raport": rs, "ore": no}
    for reg in (None, "galati"):
        for ref in ("radar", "drumuri", "pagina 0–8 h"):
            for grup, modele in (("trei modele", MODELE), ("cu IMGW", MODELE + IMGW)):
                for lo, hi, lab in INTERVALE:
                    X = perechi(D, ref, modele, (lo, hi), reg)
                    if X is None:
                        continue
                    o = X["obs"]; L = [ref, *modele, *VARIANTE]; r = {"ore": X["ore"], "emiteri": X["emiteri"], "scoruri": {n: scor(X[n], o) for n in L}, "brier": {p: brier(X["membri"], o, p) for p in PRAGURI}}
                    r["dif"] = {n: {p: diferenta(X[n], X[ref], o, X["bloc"], p) for p in (0.1, 0.5, 1.0)} for n in L[1:]}
                    r["zile"] = pe_zile(X, [ref, "ICON", "media modelelor", "media, distribuția membrilor"], 1.0)
                    R["%s|%s|%s|%s" % ({None: "România", "galati": "Galați (100 km)"}[reg], ref, grup, lab)] = r
    return R


# ---------------- raportul ----------------
def nr(x, z=2):
    return "–" if x is None else ("%.*f" % (z, x)).replace(".", ",")


def raport(R):
    p = R["plafon"]; s = p["scor"]; L = ["# Precipitații 0–8 h: comparația pereche", "", "Generat de `evaluare_0_8.py`. Adevărul: ploaia orară WIS2 (ANM). Intervalele sunt după sfârșitul orei prognozate.", "",
         "## Estimarea radar a orei deja încheiate, față de pluviometre", "", "%d ore, %d perechi; suma radar / suma pluviometre: %s" % (p["ore"], s["n"], nr(p["raport"])), "", "|Prag|Cazuri|POD|FAR|CSI|BIAS|", "|---|---:|---:|---:|---:|---:|"]
    L += ["|≥ %s mm|%d|%s|%s|%s|%s|" % (nr(q, 1), s[q]["ev"], *(nr(s[q][k]) for k in ("POD", "FAR", "CSI", "BIAS"))) for q in PRAGURI]
    for k, r in R.items():
        if k == "plafon":
            continue
        reg, ref, grup, lab = k.split("|"); L += ["", "## %s · %s · %s · %s" % (reg, ref, lab, grup), "", "%d ore, %d emiteri, %d perechi. Cazuri: %s" % (r["ore"], r["emiteri"], r["scoruri"][ref]["n"], ", ".join("≥ %s: %d" % (nr(q, 1), r["scoruri"][ref][q]["ev"]) for q in PRAGURI)), "",
              "|Prognoza|MAE|RMSE|eroare medie|" + "".join("≥%s POD/FAR/CSI/BIAS|" % nr(q, 1) for q in PRAGURI) + "ΔCSI ≥0,5 [95%]|ΔCSI ≥1 [95%]|", "|---|" + "---:|" * 10]
        for n, x in r["scoruri"].items():
            d = r["dif"].get(n); L.append("|%s|%s|%s|%s|" % (n, nr(x["MAE"], 3), nr(x["RMSE"], 3), nr(x["ME"], 3)) + "".join("/".join(nr(x[q][c]) for c in ("POD", "FAR", "CSI", "BIAS")) + "|" for q in PRAGURI) + ("".join("%s [%s; %s]|" % tuple(nr(y) for y in d[q][:3]) for q in (0.5, 1.0)) if d else "referință|referință|"))
        L += ["", "Brier (BSS) al fracției de modele: " + "; ".join("≥%s: %s (%s)" % (nr(q, 1), nr(b, 4), nr(z)) for q, (b, z) in r["brier"].items())]
        L += ["", "CSI la ≥1 mm, pe zile: " + "; ".join("%s (%d cazuri): %s" % (z, next(iter(d.values()))[0], ", ".join("%s %s" % (n, nr(c)) for n, (_, c) in d.items())) for z, d in r["zile"].items())]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    D = Date(sys.argv[1]); R = rezultate(D); t = raport(R)
    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        fh.write(t)
    for k, r in R.items():
        if k != "plafon" and k.startswith("România") and "trei" in k:
            print("EV8|", k, "ore", r["ore"], " ; ".join("%s CSI %s %s" % (n[:34], "/".join(nr(x[q]["CSI"]) for q in (0.1, 0.5, 1.0)), "" if n not in r["dif"] else "Δ1 [%s; %s]" % tuple(nr(y) for y in r["dif"][n][1.0][1:3])) for n, x in r["scoruri"].items()))
