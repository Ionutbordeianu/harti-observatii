# -*- coding: utf-8 -*-
"""Municipiul Galați: riscul de străzi inundate la ploi torențiale (24.12.2026).

Treptele se sprijină pe episoadele documentate în presă (EPISOADE): toate au trecut ploaia de 2 ani a zonei, iar două pot fi
sub cea de 5 ani (18.06.2021: 34,5 mm, 15 străzi; 11.09.2024: 25 mm la un pluviometru particular):
  1 atenție       peste ploaia de 2 ani  (12,8 mm în 15 min; 16,4 în 30 min; 19,9 în 1 h; 23,4 în 2 h; 25,5 în 3 h – zona IDF IV)
  2 pericol       peste ploaia de 5 ani  (18,6; 23,7; 28,6; 33,2; 35,9): rețeaua proiectată la norma pentru localități mici e depășită
  3 pericol mare  peste ploaia de 20 de ani (26,2; 33,3; 39,9; 46,1; 49,6)
Se ia ploaia atinsă în cel puțin MIN_CEL celule de 1 km din municipiu (o singură celulă poate fi un ecou fals).
„Dacă ploaia continuă”: ritmul de acum (media dintre ultima oră măsurată și radarul de acum) încă 30–60 min.
Nu știm starea gurilor de scurgere, a colectoarelor și a pompelor: treapta arată ploaia, nu apa de pe străzi."""
from datetime import timedelta
import numpy as np
import drumuri_inundatii as dfl
import idf_ro

D = (0.25, 0.5, 1, 2, 3)
TR = (2, 5, 20)
MIN_CEL = 3
R_MIN = 5.0                                      # mm/h: sub atât nu se face scenariul
NIV = ["fără risc din ploaie", "atenție: străzile joase pot fi inundate", "pericol: străzi și intersecții inundate",
       "pericol mare: inundații în multe zone ale orașului"]
# locurile numite în presă la episoadele de mai jos (fără coordonate: articolele nu le dau)
PUNCTE = [("Valea Orașului (Griviței, Tăuni, Cernei, Vasile Lupu, Farului, Al. Moruzzi)", "2013, 2021, 2023, 2026"), ("Barboși", "2021"),
          ("Micro 19 și Inelul de Rocadă", "2017, 2021"), ("intersecția IFR", "2017"), ("strada Milcov", "2017"),
          ("strada Vezuviului", "2021, 2026"), ("Bariera Traian, strada Olteniței, strada Locomobilei", "2021"),
          ("strada Brăilei la Spitalul Județean, Liceul Dunărea, strada Oțelarilor, Micro 13, Port", "2021"),
          ("Tirighina și adăpostul Help Lăbuș (marginea orașului)", "2021")]
# data, ploaia (mm) cum a fost comunicată, ce s-a întâmplat
EPISOADE = [("29.08.2013", "", "o oră de ploaie; 94 de gospodării afectate, 6 străzi sub apă în Valea Orașului"),
            ("27.07.2017", "35–40", "șase puncte inundate"), ("18.06.2021", "34,5", "după zile cu ploaie: 15 străzi, 27 de gospodării; apă de circa jumătate de metru pe unele străzi"),
            ("20.06.2021", "60–80", "zeci de străzi; Barboși și Valea Orașului"), ("23.06.2021", "80", "30 de străzi, 140 de gospodării"),
            ("28.05.2023", "", "sub o oră de ploaie; circa 50 de curți în Valea Orașului"),
            ("11.09.2024", "30–40 (estimat)", "cele mai multe străzi, după o jumătate de oră"), ("03.07.2026", "peste 60", "Valea Orașului și străzi din tot orașul")]


def praguri(lat, lon):
    z = np.atleast_1d(idf_ro.zone_at(np.asarray(lat, float), np.asarray(lon, float)))
    return {d: np.stack([idf_ro.depth2(z, d), idf_ro.depth(z, 5, d), idf_ro.depth(z, 20, d)], -1) for d in D}


def treapta(A, P):
    """A: {durata: mm pe celule}; întoarce treapta atinsă în cel puțin MIN_CEL celule și câte celule trec pragul de 2 ani"""
    k = np.max([(A[d][:, None] >= P[d]).sum(1) for d in D], axis=0)
    m = min(MIN_CEL, k.size)
    return int(np.sort(k)[-m]), int((k >= 1).sum())


def mm3(a):
    m = min(MIN_CEL, a.size)
    return round(float(np.sort(a)[-m]), 1)


def calcul(pts, leads, P, rate_acum):
    """pts: cumulatele (timp, celulele municipiului); leads: [(L, t)]; rate_acum: mm/h la momentul 0"""
    rows = []
    for L, t in leads:
        A = {d: dfl.accum(pts, t, d) for d in D}
        n, c = treapta(A, P)
        rows.append({"L": L, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "niv": n, "cel": c, "mm": [mm3(A[d]) for d in D]})
    t0 = leads[0][1]
    h1 = dfl.accum(pts, t0, 1); r = np.nan_to_num(np.asarray(rate_acum, float))
    R = np.where((r >= R_MIN) & (h1 >= 1.0), (r + h1) / 2.0, 0.0)
    sc = {"niv": 0, "mm_h": mm3(R)}
    for f in (0.5, 1.0):
        A = {d: R * min(f, d) + (dfl.accum(pts, t0, d - f) if d > f else 0.0) for d in D}
        A = {d: np.where(R > 0, A[d], 0.0) for d in D}
        n, _ = treapta(A, P)
        if n > sc["niv"]:
            sc.update(niv=n, peste_min=int(f * 60))
    zone = [P[d].min(0).tolist() for d in D]          # municipiul e în două zone IDF (IV orașul, V marginea): se arată cele mai mici
    return {"rows": rows, "continua": sc, "celule": int(P[1].shape[0]), "durate": list(D), "niv": NIV, "min_cel": MIN_CEL,
            "praguri": [[round(float(v), 1) for v in z] for z in zone], "puncte": PUNCTE, "episoade": EPISOADE}
