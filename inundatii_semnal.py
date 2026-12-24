# -*- coding: utf-8 -*-
"""Semnale timpurii pentru văi, pe lângă clasa de ploaie din inundatii_tara.py (care rămâne neschimbată). Cerute după
testul pe viitura din 13–14.09.2024 (Pechea, Cudalbi, Slobozia Conachi, Tudor Vladimirescu): modelele dădeau 35–70 mm,
au căzut 148 mm la Gănești, iar pragul bazinelor de 12 h se atingea abia când apa era deja mare.

1. „Dacă ploaia continuă” (sc): celule care trec una după alta peste aceeași vale. Dacă pe bazin a plouat cel puțin REP_MM
   în cel puțin 2 din ultimele 3 ore, ploaia căzută se prelungește 1–3 h în ritmul ultimelor ore (persistență: ritmul de
   acum rămâne pe loc, reperul obișnuit al prognozelor pe termen foarte scurt) și se compară cu aceleași praguri.
2. „Din amonte” (am): clasa atinsă de o vale se transmite pe rețeaua de scurgere HydroSHEDS spre aval, cât timp bazinul
   ei e cel puțin AM_PART din bazinul de acolo și apa ajunge în cel mult AM_ORE (diferența timpilor de concentrare).
3. „Sol îmbibat” (so): ploaia din cele 5 zile dinainte (stațiile ANM), clasele de umiditate SCS (NEH-4: umed peste 28 mm în
   sezonul rece, peste 53 mm în cel de vegetație). Pe sol umed, aceeași ploaie dă mai multă scurgere: ploaia se înlocuiește
   cu cea care ar da aceeași scurgere pe sol obișnuit (metoda CN; CN = CN_II, culturi pe soluri lutoase, alegere).
   Pe sol uscat NU se ridică pragurile: viitura din 2024 a venit după secetă.
4. „Iazuri” (iaz): câte iazuri / lacuri sunt cartate în OpenStreetMap pe văile din amonte. Doar informativ: nu știm starea
   digurilor (în 2024 au cedat baraje piscicole pe Vameș, Tăploani și Călmățui)."""
import numpy as np
from datetime import timedelta
import drumuri_inundatii as dfl

REP_MM = 1.0; SC_ORE = (1, 2, 3)
AM_PART = 0.2; AM_ORE = 6.0
CN_II = 75.0


def scenariu(H, pts_b, t0, durs, ore=SC_ORE):
    """clasa și raportul maxim dacă ploaia ultimelor 3 h continuă încă 1–3 h; 0 unde ploaia nu se repetă"""
    h = [dfl.accum(pts_b, t0 - timedelta(hours=k), 1) for k in range(3)]                 # ultimele 3 ore, separat
    rep = sum((x >= REP_MM).astype(int) for x in h) >= 2
    rep &= h[0] >= REP_MM                                                               # și plouă încă
    R = (h[0] + h[1] + h[2]) / 3.0
    cls = np.zeros(H.ci.size, np.int8); rat = np.zeros(H.ci.size)
    if not rep.any():
        return cls, rat
    for kd, d in enumerate(durs):
        sel = (H.dur == d) & rep
        if not sel.any():
            continue
        thr = H.thr[sel, kd, :]
        for f in ore:
            p = R[sel] * min(f, d) + (dfl.accum(pts_b, t0, d - f)[sel] if d > f else 0.0)
            cls[sel] = np.maximum(cls[sel], dfl.classify_thr(p, thr)); rat[sel] = np.maximum(rat[sel], p / thr[:, 0])
    return cls, rat


def din_amonte(H, cls, amin=2.0):
    """clasa cea mai mare a unei văi din amonte, dusă pe rețea spre aval (fără valea însăși)"""
    out = np.zeros(H.rec.size, np.int8)
    k = np.flatnonzero((cls >= 1) & (cls <= 5))
    if k.size:
        src = H.ci[k]; c = cls[k].astype(np.int8); cur = src.copy()
        for _ in range(3000):
            nx = H.rec[cur]; ok = nx >= 0
            ok[ok] &= (H.area[src[ok]] >= AM_PART * H.area[nx[ok]]) & (H.tc[nx[ok]] - H.tc[src[ok]] <= AM_ORE)
            src, c, cur = src[ok], c[ok], nx[ok]
            if not cur.size:
                break
            np.maximum.at(out, cur, c)
    return out[H.ci]


def cn3(cn2=CN_II):
    return 23.0 * cn2 / (10.0 + 0.13 * cn2)


def ploaie_echivalenta(P, cn2=CN_II):
    """ploaia (mm) care pe sol obișnuit dă aceeași scurgere ca P pe sol îmbibat"""
    P = np.asarray(P, np.float64)
    s2 = 25400.0 / cn2 - 254.0; s3 = 25400.0 / cn3(cn2) - 254.0
    Q = np.where(P > 0.2 * s3, (P - 0.2 * s3) ** 2 / (P + 0.8 * s3), 0.0)
    # (P2 − 0,2·S2)² = Q·(P2 + 0,8·S2)
    b = 0.4 * s2 + Q; c = 0.04 * s2 ** 2 - 0.8 * Q * s2
    p2 = (b + np.sqrt(np.maximum(b ** 2 - 4 * c, 0.0))) / 2.0
    return np.where(Q > 0, np.maximum(p2, P), P)


def prag_umed(luna):
    """ploaia din 5 zile (mm) peste care solul e socotit îmbibat: aprilie–octombrie 53, altfel 28"""
    return 53.0 if 4 <= luna <= 10 else 28.0


ORE5 = 120; PART_ORE = 0.5; MIN_ST5 = 80


def ploaie5(st, store, t0, lat, lon):
    """ploaia ultimelor 120 de ore până la t0, pe punctele date, din valorile orare ale stațiilor (arhiva_orara.json,
       coloana 4), invers cu pătratul distanței, 6 stații. Orele lipsă (întreruperi ale fluxului european) NU se completează: rezultatul e
       ploaia minimă sigură, deci semnalul nu poate apărea din ore inventate. Intră stațiile cu cel puțin jumătate din ore.
       Întoarce (ploaia, nr. stații, acoperirea medie a orelor); ploaia e None dacă rămân sub 80 de stații"""
    from scipy.spatial import cKDTree
    keys = [(t0 - timedelta(hours=k)).strftime("%Y-%m-%dT%H") for k in range(ORE5)]
    P = []; ac = []
    for s in st:
        r = store.get(s[0], {})
        v = [float(r[k][4]) for k in keys if k in r and len(r[k]) > 4 and r[k][4] is not None and np.isfinite(r[k][4]) and r[k][4] >= 0]
        if len(v) >= PART_ORE * ORE5:
            P.append((s[3], s[2], sum(v))); ac.append(len(v) / ORE5)
    if len(P) < MIN_ST5:
        return None, len(P), 0.0
    P = np.array(P, float); k = np.cos(np.radians(45.9))
    d, i = cKDTree(np.c_[P[:, 0], P[:, 1] * k]).query(np.c_[lat, np.asarray(lon) * k], k=6)
    w = 1.0 / np.maximum(d, 0.02) ** 2
    return (P[i, 2] * w).sum(1) / w.sum(1), len(P), float(np.mean(ac))


def sol(H, dep, p5b, luna, durs):
    """clasa pe sol îmbibat, unde ploaia din 5 zile pe bazin trece pragul; 0 în rest"""
    cls = np.zeros(H.ci.size, np.int8)
    ud = p5b >= prag_umed(luna)
    if ud.any():
        pe = ploaie_echivalenta(dep)
        for kd, d in enumerate(durs):
            s = ud & (H.dur == d)
            if s.any():
                cls[s] = dfl.classify_thr(pe[s], H.thr[s, kd, :])
    return cls


# ---------------- iazurile (OpenStreetMap) ----------------
def osm_iazuri(path):
    """(lon, lat, ha) pentru apele închise: natural=water, landuse=reservoir (fără râuri, canale, bazine tehnice)"""
    import osmium
    fp = (osmium.FileProcessor(path).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
          .with_filter(osmium.filter.TagFilter(("natural", "water"), ("landuse", "reservoir"))))
    out = []
    for w in fp:
        if w.tags.get("water", "") in ("river", "stream", "canal", "ditch", "wastewater", "moat", "fountain", "pool"):
            continue
        c = np.array([(n.lon, n.lat) for n in w.nodes if n.location.valid()], np.float64)
        if len(c) < 4 or (c[0] != c[-1]).any():
            continue
        x = (c[:, 0] - c[0, 0]) * 111.32 * np.cos(np.radians(c[0, 1])); y = (c[:, 1] - c[0, 1]) * 111.13
        ha = abs((x[:-1] * y[1:] - x[1:] * y[:-1]).sum()) / 2.0 * 100.0
        if ha >= 0.5:
            out.append((c[:-1, 0].mean(), c[:-1, 1].mean(), ha))
    return np.array(out, np.float64).reshape(-1, 3)


def iazuri_pe_vai(H, P, top, left, hs, hx, hy, amax=1000.0):
    """numărul și suprafața (ha) iazurilor din amonte (inclusiv pe loc), pe fiecare vale. Un iaz se leagă de valea cu
       bazinul cel mai mare din cele 3×3 celule de 15\" din jurul centrului lui, dacă bazinul are cel puțin 2 km²"""
    n = np.zeros((H.rec.size, 2), np.float64)
    r = np.floor((top - P[:, 1]) * hs).astype(int); c = np.floor((P[:, 0] - left) * hs).astype(int)
    best = np.full(len(P), -1); ba = np.zeros(len(P))
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            rr, cc = r + dr, c + dc; ok = (rr >= 0) & (rr < hy) & (cc >= 0) & (cc < hx)
            i = np.where(ok, rr * hx + cc, 0); a = np.where(ok & (H.area[i] <= amax), H.area[i], 0.0)
            b = a > ba; best[b] = i[b]; ba[b] = a[b]
    ok = ba >= 2.0
    np.add.at(n, best[ok], np.c_[np.ones(ok.sum()), P[ok, 2]])
    y = H.accumulate(n)[H.ci]
    return y[:, 0], y[:, 1], int(ok.sum())
