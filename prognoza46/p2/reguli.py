"""Protocolul 2, regulile fixate înaintea oricărui scor: calendarul, rulările disponibile la emitere, cumulul → oră, clasele de ecou, verdictul.
   Numai funcții pure, fără rețea și fără fișiere; testele sunt în test_p2.py."""
import collections, datetime as dt, os, re, sys
import numpy as np
from scipy.ndimage import convolve
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import dovada
H = dt.timedelta(hours=1); UTC = dt.timezone.utc; D = dt.date; TERMENE = (4, 5, 6); PRAG = 0.5

# --- calendarul (B45-4). 26–30.09 și 12.10–11.11 au fost folosite în protocolul 1 (comun.py: ZI0 = 26.09, ZI1 = 11.11), deci nu mai sunt nevăzute
PERIOADE = {"incalzire": (D(2026, 6, 25), D(2026, 6, 30)), "calibrare": (D(2026, 7, 1), D(2026, 8, 31)), "pauza": (D(2026, 9, 1), D(2026, 9, 1)), "test_nevazut": (D(2026, 9, 2), D(2026, 9, 25)),
            "reutilizat_sept": (D(2026, 9, 26), D(2026, 9, 30)), "reutilizat_toamna": (D(2026, 10, 12), D(2026, 11, 11))}
# 29.12.2026, după auditul 8186865661: vara și septembrie au fost consultate în diagnosticele OPERA (PR #47), deci nicio perioadă trecută nu mai decide. Decide numai o perioadă viitoare,
# începută după înghețarea variantei. Cât timp nu este înghețată, verdictul nu poate fi decât NECONCLUDENT.
CONSULTATE = (D(2026, 6, 25), D(2026, 11, 11)); INGHETAT = None                # INGHETAT = (sha-ul variantei, prima zi); se completează o singură dată, printr-un commit separat


def calendar_decizie(ultima, inghetat=None):
    """zilele care decid, de la prima zi după înghețare până la `ultima` (dată de dovada.sfarsit, numai din observații)"""
    g = inghetat or INGHETAT
    if g is None or ultima is None: return []
    if not re.fullmatch(r"[0-9a-f]{40}", g[0]) or g[1] <= CONSULTATE[1]: raise ValueError("înghețare nevalidă")
    return [g[1] + dt.timedelta(days=k) for k in range((ultima - g[1]).days + 1)]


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


def motive_intrare(i, t):
    """De ce o intrare din manifest nu are voie în calcul la emiterea t; listă goală dacă are voie (B45-5). Ora la care era valabilă o prognoză și ora la care s-a făcut o observație sunt câmpuri diferite:
       fel = "prognoza": issue_time, run_time, lead_h, valid_start, valid_end, first_available_at.  fel = "observatie": issue_time, obs_start, obs_end, first_available_at (o imagine are obs_start = obs_end)"""
    fel = i.get("fel"); C = {"prognoza": ("issue_time", "run_time", "valid_start", "valid_end", "first_available_at"), "observatie": ("issue_time", "obs_start", "obs_end", "first_available_at")}.get(fel)
    if C is None: return ["felul intrării lipsește sau este necunoscut"]
    r = ["%s lipsește sau nu are fus orar" % k for k in C if not isinstance(i.get(k), dt.datetime) or i[k].utcoffset() is None]
    if r: return r
    if any(i.get(k) is not None for k in (("obs_start", "obs_end") if fel == "prognoza" else ("run_time", "valid_start", "valid_end", "lead_h"))): r.append("câmpuri ale celuilalt fel de intrare")
    a, e = i["first_available_at"], i["issue_time"]
    if e != t: r.append("altă emitere decât cea calculată")
    if a > e: r.append("disponibilă după emitere")
    if fel == "observatie":
        if i["obs_start"] > i["obs_end"]: r.append("interval de observație inversat")
        if i["obs_end"] > a: r.append("observație încheiată după ce ar fi fost disponibilă")
        return r
    R, v0, v1, L = i["run_time"], i["valid_start"], i["valid_end"], i.get("lead_h")
    if R > a: r.append("rulare începută după ce ar fi fost disponibilă")
    if not v0 < v1: r.append("interval de valabilitate gol sau inversat")
    if v0 < R: r.append("valabilă înaintea rulării")
    if not isinstance(L, (int, float)) or isinstance(L, bool) or not np.isfinite(L): r.append("lead_h lipsește")
    elif (v0, v1) != interval(e, L): r.append("intervalul nu este cel al termenului")
    return r


def verifica_intrare(i, t): return not motive_intrare(i, t)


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


def clase(rate, qi, qi_min=QI_MIN, raza=RAZA_KM, izolat_este_ecou=False):
    """rate: mm/h, NaN = nodata, 0 = undetect; qi: 0…1, NaN = lipsă. Un pixel este văzut numai cu valoare și QI ≥ prag. În jurul punctului, pe `raza`:
       ECOU dacă cel puțin 2 pixeli văzuți vecini au ≥ 0,1 mm/h; FARA dacă în disc nu este NICIO valoare ≥ 0,1 mm/h, nici izolată, nici cu calitate mică, și cel puțin 95 % din disc este văzut; altfel NECUNOSCUT.
       Un pixel izolat poate fi începutul unei celule: nu este zgomot dovedit (B45-2). `izolat_este_ecou` este stratul de sensibilitate în care un pixel văzut, singur, este ecou"""
    vaz = np.isfinite(rate) & np.isfinite(qi) & (np.nan_to_num(qi) >= qi_min); orice = np.nan_to_num(rate) >= ECOU_MM; v = vaz & orice; e = v if izolat_este_ecou else v & (convolve(v.astype(int), np.ones((3, 3), int), mode="constant") >= 2)
    ac = suma_disc(vaz, raza) / disc(raza).sum(); are = suma_disc(e, raza) > 0; urma = suma_disc(orice, raza) > 0
    return np.where(are, ECOU, np.where((ac >= ACOP_MIN) & ~urma, FARA, NECUNOSCUT)).astype(np.int8), ac


# --- verdictul (§7), prin dovada.py: tabele pe zile, serviciul complet, episoade, intervale; nicio confirmare prin „adevărat / fals” (B45-6)
def tabel(o, p, zi, nz):
    """[zi, 4]: lovituri, ratări, alarme false, corecte uscate"""
    return np.stack([np.bincount(zi[k], minlength=nz) for k in (o & p, o & ~p, ~o & p, ~o & ~p)], 1).astype(float)


def aceleasi_cazuri(y, ref, nou):
    """masca pereche: un caz lipsă la oricare parte iese la amândouă; se numără"""
    k = np.isfinite(y) & np.isfinite(ref) & np.isfinite(nou); return k, {"cazuri": int(k.size), "comune": int(k.sum()), "fara_adevar": int((~np.isfinite(y)).sum()), "fara_referinta": int((~np.isfinite(ref)).sum()), "fara_varianta": int((~np.isfinite(nou)).sum())}


def fa_set(zile, zi, y, ref, nou, prag=PRAG):
    """Set-ul pentru dovada.py. y: adevărul valid; ref, nou: prognozele; NaN = lipsă. Serviciul complet: unde varianta lipsește se dă referința, cum ar face produsul. Un caz fără referință rămâne numărat între cele nominale"""
    y, ref, nou, zi = (np.asarray(x) for x in (y, ref, nou, zi)); n = len(zile); a = np.isfinite(y); k = aceleasi_cazuri(y, ref, nou)[0]; s = a & np.isfinite(ref); f = np.where(np.isfinite(nou), nou, ref); T = lambda x, m: tabel(y[m] >= prag, x[m] >= prag, zi[m], n)
    return dovada.Set(list(zile), T(ref, k), T(nou, k), np.bincount(zi[a], minlength=n), T(f, s), T(ref, s), np.bincount(zi[s & ~np.isfinite(nou)], minlength=n))


STRATURI = {"toate": ("radar ANM, toate cazurile, 0,5 mm", dovada.Cerinte(zile=60), {"POD": .10, "FA": 0, "FAR": 0, "CSI": ">0", "ETS": ">0"}),
            "fara_ecou": ("radar ANM, fără ecou confirmat la emitere, 0,5 mm", dovada.Cerinte(zile=60, evenimente=100), {"POD": ">0", "FA": 0}),
            "pluviometre": ("pluviometre, 0,5 mm", dovada.Cerinte(zile=60, evenimente=100), {"POD": ">0", "FA": 0}),
            "intens": ("radar ANM, 2,5 mm", dovada.Cerinte(zile=60, episoade_umede=8, evenimente=100, umed=.001), {"POD": 0, "FA": 0})}
CERUTE = [(d, s, L) for d in ("romania", "galati") for s in STRATURI for L in TERMENE]
CELELALTE = (1, 2, 3, 7, 8)                                   # termenele care nu au voie să se schimbe; se dă diferența maximă, în mm/h


def verdict(seturi, calendar, celelalte):
    """seturi {(domeniu, strat, termen): dovada.Set}; calendar: calendar_decizie(…); celelalte {termen: diferența numerică maximă față de prognoza actuală}"""
    if not calendar: return dovada.NECONCLUDENT, ["varianta nu este înghețată sau perioada nu s-a încheiat"]
    if calendar[0] <= CONSULTATE[1]: return dovada.NECONCLUDENT, ["perioada a mai fost consultată și nu decide"]
    c = celelalte or {}; return dovada.verdict(seturi, CERUTE, calendar, {k: STRATURI[k[1]][1] for k in CERUTE}, {k: STRATURI[k[1]][2] for k in CERUTE}, {L: c.get(L) for L in CELELALTE})
