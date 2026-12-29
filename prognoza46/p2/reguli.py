"""Protocolul 2, regulile fixate înaintea oricărui scor: calendarul, rulările disponibile la emitere, cumulul → oră, clasele de ecou, verdictul.
   Numai funcții pure, fără rețea și fără fișiere; testele sunt în test_p2.py."""
import collections, datetime as dt
import numpy as np
from scipy.ndimage import convolve
H = dt.timedelta(hours=1); UTC = dt.timezone.utc; D = dt.date; TERMENE = (4, 5, 6); PRAG = 0.5

# --- calendarul (B45-4). 26–30.09 și 12.10–11.11 au fost folosite în protocolul 1 (comun.py: ZI0 = 26.09, ZI1 = 11.11), deci nu mai sunt nevăzute
PERIOADE = {"incalzire": (D(2026, 6, 25), D(2026, 6, 30)), "calibrare": (D(2026, 7, 1), D(2026, 8, 31)), "pauza": (D(2026, 9, 1), D(2026, 9, 1)), "test_nevazut": (D(2026, 9, 2), D(2026, 9, 25)),
            "reutilizat_sept": (D(2026, 9, 26), D(2026, 9, 30)), "reutilizat_toamna": (D(2026, 10, 12), D(2026, 11, 11))}
DECIDE = "test_nevazut"


def perioada(z): return next((n for n, (a, b) in PERIOADE.items() if a <= z <= b), None)


# --- disponibilitatea la emitere (§3). Orele de la începutul rulării: maximul observat + 15 min
INTARZ = {"ecmwf_ifs": {0: 7.5, 6: 7.0, 12: 7.5, 18: 7.0}, "icon_eu": {0: 4.5, 6: 4.5, 12: 4.5, 18: 4.5}, "aladin_chmi": {0: 6.75, 6: 8.0, 12: 6.75, 18: 7.0}}
REZOLUTIE = {"ecmwf_ifs": "O1280, circa 9 km (grila nativă)", "icon_eu": "0,0625°", "aladin_chmi": "2,3 km"}      # ecmwf_ifs025 (0,25°) nu este ECMWF 9 km și nu are voie aici
INTARZ_RADAR = dt.timedelta(minutes=15); INTARZ_SATELIT = dt.timedelta(minutes=45); ORIZONT = 42


def disponibila_de(model, run, plus=0.0): return run + dt.timedelta(hours=INTARZ[model][run.hour] + plus)


def alege(model, t, existente, cicluri=(0, 6, 12, 18), plus=0.0, cate=2, termen=6):
    """cele mai noi `cate` rulări existente cu first_available_at ≤ t, al căror orizont acoperă t+termen; și numărătoarea celor excluse"""
    if model not in INTARZ: raise KeyError("model neadmis în protocol: " + model)
    ex = collections.Counter(); o = []
    for r in sorted(existente, reverse=True):
        if r > t: ex["în viitor"] += 1
        elif r.hour not in cicluri: ex["alt ciclu"] += 1
        elif disponibila_de(model, r, plus) > t: ex["nedisponibilă încă"] += 1
        elif t + termen * H > r + ORIZONT * H: ex["orizont insuficient"] += 1; break
        else:
            o.append(r)
            if len(o) == cate: break
    return o, dict(ex)


def verifica_intrare(i, t):
    """o intrare din manifest intră în calcul numai dacă era disponibilă; lipsa unui câmp de timp o exclude"""
    return all(i.get(k) is not None for k in ("run_time", "valid_start", "valid_end", "first_available_at")) and i["first_available_at"] <= t and i["valid_start"] < i["valid_end"]


def interval(t, L): return t + (L - 1) * H, t + L * H       # același pentru referință, variantă, radar și pluviometre


# --- cumulul de la începutul rulării → ploaia pe oră (B45-3)
RECUL_MM = 0.01                                              # sub atât, scăderea cumulului este rotunjirea împachetării GRIB


def orar(C, pasi):
    """C[pas, …] = cumul de la începutul rulării, la orele `pasi`. Întoarce (P[oră−1, …], numărători). Ora la care lipsește un capăt este NaN. O scădere mai mare decât
       rotunjirea înseamnă altă semantică sau reluare: NaN, nu zero. Un câmp deja orar (stepRange h−1…h) nu se trece pe aici"""
    pasi = list(pasi); n = max(pasi); P = np.full((n,) + C.shape[1:], np.nan, np.float32); c = {"rotunjire": 0, "reluare": 0, "lipsa": 0}
    for h in range(1, n + 1):
        if h not in pasi or h - 1 not in pasi: c["lipsa"] += int(np.prod(C.shape[1:])); continue
        d = C[pasi.index(h)].astype(np.float64) - C[pasi.index(h - 1)]; mic, mare = (d < 0) & (d >= -RECUL_MM), d < -RECUL_MM; c["rotunjire"] += int(mic.sum()); c["reluare"] += int(mare.sum()); c["lipsa"] += int(np.isnan(d).sum()); P[h - 1] = np.where(mare, np.nan, np.where(mic, 0.0, d))
    return P, c


# --- radarul: ecou, absență confirmată, necunoscut (B45-2)
QI_MIN, ACOP_MIN, RAZA_KM, ECOU_MM, PIX_KM = 0.5, 0.95, 50.0, 0.1, 2.0         # QI_MIN: preînregistrat; sensibilitate raportată la 0,3 și 0,7
ECOU, FARA, NECUNOSCUT = 1, 0, -1


def disc(r): k = int(r // PIX_KM); y, x = np.mgrid[-k:k + 1, -k:k + 1]; return (np.hypot(x, y) * PIX_KM <= r).astype(np.float64)


def suma_disc(M, r):
    from scipy.signal import fftconvolve
    return np.rint(fftconvolve(M.astype(np.float64), disc(r), mode="same"))


def clase(rate, qi, qi_min=QI_MIN, raza=RAZA_KM):
    """rate: mm/h, NaN = nodata, 0 = undetect; qi: 0…1, NaN = lipsă. Un pixel este văzut numai cu valoare și QI ≥ prag. În jurul punctului, pe `raza`:
       ECOU dacă cel puțin 2 pixeli văzuți vecini au ≥ 0,1 mm/h; FARA dacă nu și cel puțin 95 % din disc este văzut; altfel NECUNOSCUT. Afara câmpului = nevăzut"""
    vaz = np.isfinite(rate) & np.isfinite(qi) & (np.nan_to_num(qi) >= qi_min); e = vaz & (np.nan_to_num(rate) >= ECOU_MM); e &= convolve(e.astype(int), np.ones((3, 3), int), mode="constant") >= 2
    ac = suma_disc(vaz, raza) / disc(raza).sum(); are = suma_disc(e, raza) > 0
    return np.where(are, ECOU, np.where(ac >= ACOP_MIN, FARA, NECUNOSCUT)).astype(np.int8), ac


# --- verdictul (§7)
def tabel(o, p, zi, nz):
    """[zi, 4]: lovituri, ratări, alarme false, corecte uscate"""
    return np.stack([np.bincount(zi[k], minlength=nz) for k in (o & p, o & ~p, ~o & p, ~o & ~p)], 1).astype(float)


def scor(h, m, f, c):
    h, m, f, c = (np.asarray(x, float) for x in (h, m, f, c)); r = (h + m) * (h + f) / (h + m + f + c)
    with np.errstate(all="ignore"): return {"POD": h / (h + m), "FAR": f / (h + f), "CSI": h / (h + m + f), "ETS": (h - r) / (h + m + f - r)}


def blocuri(A, B, rep=2000, bloc=2, sam=46):
    """diferențele B − A pe reeșantionări pereche de blocuri de zile consecutive: limitele 2,5 și 97,5 %"""
    n = len(A); g = np.random.default_rng(sam); s = g.integers(0, max(n - bloc + 1, 1), (rep, -(-n // bloc))); i = np.minimum((s[..., None] + np.arange(bloc)).reshape(rep, -1)[:, :n], n - 1); a, b = scor(*A[i].sum(1).T), scor(*B[i].sum(1).T)
    r = {k: np.nanpercentile(b[k] - a[k], [2.5, 97.5]).tolist() for k in a}; r["alarme"] = np.percentile(B[i].sum(1)[:, 2] - A[i].sum(1)[:, 2], [2.5, 97.5]).tolist(); return r


def aceleasi_cazuri(y, ref, nou):
    """masca pereche: un caz lipsă la oricare parte iese la amândouă; se numără"""
    k = np.isfinite(y) & np.isfinite(ref) & np.isfinite(nou); return k, {"cazuri": int(k.size), "comune": int(k.sum()), "fara_adevar": int((~np.isfinite(y)).sum()), "fara_referinta": int((~np.isfinite(ref)).sum()), "fara_varianta": int((~np.isfinite(nou)).sum())}


CERUTE = [(dom, cl) for dom in ("romania", "galati") for cl in ("toate", "fara_ecou")]


def verdict(T, perioada_=DECIDE, pluviometre=None, intens=None, celelalte_neschimbate=None):
    """T[(domeniu, clasă, termen)] = (tabelul referinței, tabelul variantei), pe zile, aceleași cazuri. Un criteriu neîndeplinit, nemăsurat sau lipsă la un singur termen: respins"""
    n = []
    if perioada_ != DECIDE: n.append("perioada %s nu decide" % perioada_)
    for dom, cl in CERUTE:
        for L in TERMENE:
            q = "%s, %s, +%d h: " % (dom, cl, L)
            if (dom, cl, L) not in T: n.append(q + "nemăsurat"); continue
            A, B = T[dom, cl, L]
            if not np.array_equal(A[:, 0] + A[:, 1], B[:, 0] + B[:, 1]) or not np.array_equal(A.sum(1), B.sum(1)): n.append(q + "alte cazuri la cele două părți"); continue
            a, b = scor(*A.sum(0)), scor(*B.sum(0))
            if not np.isfinite([a["POD"], b["POD"]]).all(): n.append(q + "fără ploaie observată"); continue
            if B[:, 2].sum() > A[:, 2].sum(): n.append(q + "alarme false %d > %d" % (B[:, 2].sum(), A[:, 2].sum()))
            if cl == "toate":
                if b["POD"] - a["POD"] < .10 - 1e-12: n.append(q + "POD %+.3f, sub +0,10" % (b["POD"] - a["POD"]))
                if not (b["FAR"] <= a["FAR"] or np.isnan(b["FAR"])): n.append(q + "FAR crește")
                for k in ("CSI", "ETS"):
                    if not b[k] > a[k]: n.append(q + k + " nu crește")
            elif not blocuri(A, B)["POD"][0] > 0: n.append(q + "câștigul de POD nu este demonstrat statistic")
    for nume, x in (("confirmarea la pluviometre", pluviometre), ("fără regresie la ≥ 2,5 mm/h", intens), ("celelalte termene neschimbate", celelalte_neschimbate)):
        if x is not True: n.append(nume + (": nemăsurat" if x is None else ": neîndeplinit"))
    return not n, n
