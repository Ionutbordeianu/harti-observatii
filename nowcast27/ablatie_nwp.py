"""Condițiile auditului 8200259908, punctul 3: efectul modelelor care lipsesc din arhiva verii 2026 (ALARO-4, IMGW), măsurat separat de cel al polarimetriei. 2 × 4 combinații la aceeași emitere:
     radar: A = polarimetrie completă, B = numai dBZ și V      modele: toate | fără IMGW | fără ALARO | fără ALARO și IMGW
   Funcția operațională seamless este neschimbată; i se ascund numai modelele. Prognoza operațională de pe pagină se păstrează separat, exact cum a fost publicată.
   Runda 2 (B47-6): toate cele 8 combinații citesc aceleași intrări înghețate (inghetat.py), cu ora recepției și SHA-256; momentul efectiv al emiterii se notează. Ponderea 1,0 a modelelor de la +180 min NU înseamnă că radarul nu contează: el le aliniază și le calibrează.
   TERMENE: intrările sunt luate de la t + 16 min, iar scorul se socotește de la t. „+4 h” este deci termenul NOMINAL; cel EFECTIV, de la ultima recepție, este mai scurt și se tipărește. Volumele radar citite de motor se amprentează (SHA-256 al conținutului decodat) și se compară între A și B.
   Cumulul orei h: câmpul de la termenul L acoperă [L, L+30), deci ora (h−60, h] = media termenelor h−60 și h−30, ca cele 12 cadre radar h−60 … h−5. Separat: valoarea la termen față de radarul din L ± 5 min.
   python ablatie_nwp.py ruleaza VARIANTA IESIRE EMITERI | operational IESIRE EMITERI | judeca DOSAR ORA_SFARSIT"""
import datetime as dt, glob, hashlib, json, os, sys, time, urllib.request as U
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import ablatie_radar as ab
from inghetat import Inghetat
S = lambda *a: print("AN|", *a, flush=True); K, H1, D5, UTC = ab.K, ab.H1, ab.D5, dt.timezone.utc; TER = (30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360, 390, 420, 450, 480); FARA = {"toate": (), "fara_IMGW": ("IMGW",), "fara_ALARO": ("ALARO",), "fara_ALARO_IMGW": ("ALARO", "IMGW")}; u16 = lambda G: np.where(np.isfinite(G), np.round(np.clip(G, 0, 600) * 100), 65535).astype(np.uint16)


class Motor:
    """aceeași ordine de prelucrare ca radar_galati.main; volumele citite direct de la ANM"""
    def __init__(s, var):
        import radar_galati as rg
        s.rg, s.var, s.ml, s.vpr, s.gata = rg, var, {}, {}, set(); s.necitite = []; s.sha = {}; s.la = {}; c0 = rg.read_volume
        def read_volume(code, ts, prod, names):
            if prod != "Height" and prod not in ab.VAR[var]: raise FileNotFoundError("mărime absentă: " + prod)
            r = c0(code, ts, prod, names); h = hashlib.sha256()
            for n in sorted(r[1]):
                x = r[1][n]; h.update(n.encode()); [h.update(np.ascontiguousarray(y).tobytes()) for y in (x if isinstance(x, (tuple, list)) else x.values() if isinstance(x, dict) else [x]) if isinstance(y, np.ndarray)]; h.update(repr(sorted((k, repr(v)) for k, v in x.items() if not isinstance(v, np.ndarray)) if isinstance(x, dict) else "").encode())
            h.update(repr(sorted(r[0].items(), key=str)).encode()); q_ = "%s_%s%s|%s" % (code, ts, prod, ",".join(names)); s.sha[q_] = h.hexdigest(); s.la.setdefault(q_, dt.datetime.now(UTC).isoformat()); return r
        rg.read_volume = read_volume
    def cadru(s, t, L):
        rg, m = s.rg, K(t); per = {}; are = [c for c in rg.RCODES if m in L[c]]
        def unu(c):
            try: return c, rg.process_radar(c, L[c][m], t.minute % 30 == 0)
            except Exception as e: S(s.var, m, c, "necitit:", repr(e)[:100]); s.necitite.append(m + c); return c, None
        with ThreadPoolExecutor(3) as ex:
            for c, r in ex.map(unu, are):
                if r is None: continue
                if r.get("ml"): s.ml[c] = (t, r["ml"])
                if r.get("vobs") is not None: s.vpr[c] = rg.vpr_update(s.vpr.get(c), r["vobs"], t)
                per[c] = r
        if not per: return None
        mlr = {c: x for c, (q, x) in s.ml.items() if t - q <= 3 * H1}
        try: FL = rg.model_fl_grid(t)
        except Exception: FL = None
        for c, r in per.items():
            mlx, mlb, _ = rg.ml_for_radar(c, r, mlr.get(c), FL); st = s.vpr.get(c)
            if st and t - dt.datetime.fromisoformat(st["t"]) > 3 * H1: st = None
            fl = float(np.nanmedian(mlx[2])) if mlx is not None else None; rg.classify(r, mlx, rg.vpr_profile(st, fl if fl and fl > 0 else None, r["h0"]), mlb)
        rg.save_comp(m, rg.composite(per)); s.gata.add(m); return rg.load_comp(m)[rg.PSL]
    def lista(s): return {c: {ts[:12]: ts for ts, p in s.rg.listing(c).items() if set(ab.VAR["A"]) <= p} for c in s.rg.RCODES}


def emiteri(n, pas=30):
    a = dt.datetime.now(UTC); t = a.replace(minute=a.minute // 30 * 30, second=0, microsecond=0)
    if a - t > dt.timedelta(minutes=20): t += dt.timedelta(minutes=30)
    return [t + k * dt.timedelta(minutes=pas) for k in range(n)]
def asteapta(t):
    while dt.datetime.now(UTC) < t: time.sleep(10)


def ruleaza(var, ies, n):
    M = Motor(var); rg = M.rg; os.makedirs(ies, exist_ok=True); runs, im = rg.sm_runs, rg.imgw_models; nume = [m[0] for m in rg.SM_MODELS]; Z = Inghetat(os.path.join(os.path.dirname(os.path.abspath(ies)), "inghetat")); U.urlopen = Z.urlopen; rg.sm_cleanup = lambda k: None; assert "ALARO" in nume; urm = None; os.path.exists(ies + "/plan.json") or json.dump({"emiteri": n.split(","), "scris": dt.datetime.now(UTC).isoformat()}, open(ies + "/plan.json", "w"))
    for t in [dt.datetime.fromisoformat(x) for x in n.split(",")]:
        asteapta(t + dt.timedelta(minutes=16)); Z.emitere(K(t)); L = Z.lista(M.lista); M.necitite = []; M.sha = {}; M.la = {}; F = {}; urm = urm or t - 3 * H1; t9 = time.time()
        while urm <= t: q = M.cadru(urm, L); q is None or F.__setitem__("cadru_" + K(urm), u16(q)); urm += D5
        rg._IMGW.clear(); m = K(t); ok = {}; nc = rg.nowcast(m)          # grila IMGW se recitește la fiecare emitere, ca în producție
        for f, fara in FARA.items():
            rg.sm_runs = lambda mi, tt: [] if nume[mi] in fara else runs(mi, tt); rg.imgw_models = (lambda *a: []) if "IMGW" in fara else im
            try: o = rg.seamless(m, t, nc)
            except Exception as e: S(var, m, f, "eșec:", repr(e)[:200]); o = None
            if o is None: ok[f] = None; continue
            for l in TER:
                if l in o["f"]: F["p_%s_%03d" % (f, l)] = u16(o["f"][l])
            ok[f] = {"modele": o["run"], "imgw": o["imgw"], "s0": o["s0"], "cal": o["cal"], "w": {l: o["w"][l] for l in (180, 240, 360, 480) if l in o["w"]}}
            if f == "toate":
                for l in TER:
                    if l in o["E"]: F["p_radar_%03d" % l] = u16(o["E"][l])
        ok["intrari"] = Z.citit; ok["radar"] = {"cadre": {c: max(x) for c, x in L.items() if x}, "necitite": M.necitite, "sha": dict(M.sha), "receptie": dict(M.la)}; ok["stari_intrari"] = {k: v for k, v in Z.stari.items() if v != "bine"}; ok["prima_cerere"] = (t + dt.timedelta(minutes=16)).isoformat(); ok["emis"] = dt.datetime.now(UTC).isoformat(); F["stare"] = np.array(json.dumps(ok, ensure_ascii=False, default=str)); np.savez_compressed("%s/n_%s_%s.npz" % (ies, var, m), **F); S(var, m, "%.0f s" % (time.time() - t9), "gata la", dt.datetime.now(UTC).strftime("%H:%M"), {f: (len(x["modele"].split(", ")), x["imgw"], x["w"]) if x else None for f, x in ok.items() if f in FARA}, "intrări înghețate", len(Z.citit), "ultima recepție", max((x[1] for x in Z.citit.values()), default="–")[11:19])


def operational(ies, n):
    """prognoza operațională reală 0–8 h, octeții publicați: mg_ultima.dat cu mg_index.js (rulările și ponderile folosite) și …_N.dat al aceleiași emiteri; prima recepție și SHA-256. mg_ultima.dat se rescrie la 30 min:
       se păstrează numai dacă indexul spune aceeași emitere și înainte, și după descărcare"""
    d = ies + "/operational"; os.makedirs(d, exist_ok=True); B = "https://ionutbordeianu.github.io/harti-observatii/radar/"; ia = lambda f: U.urlopen(U.Request(B + f + "?x=%d" % time.time(), headers={"User-Agent": "harti-observatii nowcast27 (cercetare)"}), timeout=60).read(); cheie = lambda x: json.loads(x.decode().split("=", 1)[1].strip().rstrip(";"))["key"]
    for t in [dt.datetime.fromisoformat(x) for x in n.split(",")]:
        m = K(t); are = {}; er = ""
        while dt.datetime.now(UTC) < t + dt.timedelta(minutes=34) and len(are) < 2:
            try:
                if "mg" not in are:
                    x = ia("mg_index.js")
                    if cheie(x) == m:
                        b = ia("mg_ultima.dat"); y = ia("mg_index.js")
                        if cheie(y) == m and x == y: are["mg"] = {"mg_ultima.dat": b, "mg_index.js": x}
                if "N" not in are: are["N"] = {"N.dat": ia(m + "_N.dat")}
            except Exception as e: er = repr(e)[:80]
            for k in are:
                for f, b in are[k].items():
                    q = "%s/%s_%s" % (d, m, f)
                    if not os.path.exists(q): open(q, "wb").write(b); json.dump({"emitere": m, "fisier": f, "prima_receptie": dt.datetime.now(UTC).isoformat(), "octeti": len(b), "sha256": hashlib.sha256(b).hexdigest()}, open(q + ".json", "w"))
            len(are) < 2 and time.sleep(40)
        S("operațional", m, "păstrate:", sorted(are), "la", dt.datetime.now(UTC).strftime("%H:%M"), er)


def cumul_ora(ia_, h):
    """mm/h medii ai orei (h−60, h], h în minute; ia_(L) = câmpul termenului L sau None. Câmpul de la L acoperă [L, L+30)"""
    X = [ia_(h - 60), ia_(h - 30)]; return None if any(x is None for x in X) else (X[0] + X[1]) / 2


def volume_radar(ra, rb):
    """identitatea volumelor radar citite de A și de B. Cheia: „RADAR_momentMĂRIME|seturile citite” → SHA-256. Se cere REUNIUNEA volumelor (B47-6a, reauditul 8227615205): un volum văzut numai de unul este permis numai dacă este polarimetric (ZDR, KDP, RhoHV) și numai la A.
    Același volum citit pe alte seturi de elevații (A calibrează ZDR cu dBZ) nu este o diferență, dar se numără. → {"comune", "diferite", "numai_A", "numai_B", "polarimetrice", "alte_seturi"}"""
    v = lambda k: k.split("|")[0]; pol = lambda k: k.endswith(("ZDR", "KDP", "RhoHV")); A, B = {v(k) for k in ra}, {v(k) for k in rb}
    return {"comune": len(A & B), "diferite": sorted(k for k in set(ra) & set(rb) if ra[k] != rb[k]) + sorted(x for x in A & B if not {k for k in ra if v(k) == x} & {k for k in rb if v(k) == x}), "numai_A": sorted(k for k in A - B if not pol(k)), "numai_B": sorted(B - A), "polarimetrice": sum(pol(k) for k in A - B), "alte_seturi": sum(v(k) in B for k in set(ra) - set(rb))}


FARA_REC = "fără ora recepției radarului: numai diagnostic"
def lant(porniri, ore=3, spin=60, receptie=None):
    """istoricul stării radar (izoterma ținută 3 ore; profilul vertical se adună recursiv, deci fără limită de vârstă cât timp procesul merge). porniri = [(planul procesului: lista emiterilor PROGRAMATE sau None, {emitere: rezultatul aceleasi_intrari sau None}), …], câte una pe proces (job).
    Planul se citește din manifestul sau din jurnalul procesului, niciodată din fișierele existente (B47-6c): altfel absența simultană A + B, chiar prima, dispare. Fără plan nu se validează nimic din acel proces.
    O emitere programată și absentă, fără pereche, sau cu ORICE neconcordanță (volume, cadre, liste de momente, intrări de model, intrări stricate) este ruptă și le compromite pe TOATE cele de după ea din același proces.
    Un proces nou pornește curat, cu `spin` minute de încălzire; sub `ore` ore de istoric comun emiterea este „istoric scurt”; fără ora recepției volumelor (receptie = mulțimea emiterilor care o au) este numai diagnostic. → {emitere: None (bună) sau motivul}"""
    T = lambda m: dt.datetime.strptime(m, "%Y%m%d%H%M"); r = {}
    for plan, X in porniri:
        if not plan: r.update({m: "plan necunoscut: nevalidată" for m in X}); continue
        plan = sorted(plan); rupt = None
        for m in sorted(set(plan) | set(X)):
            if m not in plan: r[m] = "în afara planului: nevalidată"; rupt = rupt or m; continue
            x = X.get(m); lung = (T(m) - T(plan[0])).total_seconds() / 60 + spin
            if x is None or not x["valid"]: mo = ("absentă sau fără pereche" + (", chiar la începutul procesului" if m == plan[0] else "")) if x is None else "intrări neconcordante"; r[m] = mo if rupt is None else mo + "; istoric rupt la " + rupt; rupt = rupt or m
            elif rupt: r[m] = "istoric rupt la " + rupt
            elif lung < 60 * ore: r[m] = "istoric scurt: %.0f min din %d" % (lung, 60 * ore) + ("" if receptie is None or m in receptie else "; " + FARA_REC)
            else: r[m] = None if receptie is None or m in receptie else FARA_REC
    return r


def planuri(dos):
    """{dosarul jobului: [emiterile programate]}: plan.json, scris de proces la pornire (PLAN_LOT: {numele dosarului: „t1,t2,…”} citit din jurnalele joburilor unui lot pornit înainte de regula aceasta)"""
    r = {}; f = os.environ.get("PLAN_LOT")
    if f:
        for d, n in json.load(open(f)).items(): r[os.path.join(dos, d)] = [K(dt.datetime.fromisoformat(x)) for x in n.split(",")]
    for p in glob.glob(dos + "/**/plan.json", recursive=True): r[os.path.dirname(p)] = [K(dt.datetime.fromisoformat(x)) for x in json.load(open(p))["emiteri"]]
    return r


def aceleasi_intrari(a, b):
    """stările celor două procese la aceeași emitere. Se cere reuniunea cheilor, nu numai intersecția: o intrare citită de un singur proces este permisă numai dacă este un volum polarimetric (ZDR, KDP, RhoHV), citit numai de A: aceasta este ablația.
    Întoarce None (fără înghețare) sau {"comune", "diferite", "numai_A", "numai_B", "intentionate", "cadre", "valid"}"""
    if "intrari" not in a or "intrari" not in b: return None
    A, B = a["intrari"], b["intrari"]; pol = lambda k: any(k.split("?")[0].endswith(x + ".hdf") for x in ("ZDR", "KDP", "RhoHV")); c = set(A) & set(B); dif = [k for k in c if A[k][0] != B[k][0]]; na, nb = [k for k in set(A) - set(B) if not pol(k)], sorted(set(B) - set(A)); cadre = sorted(set(a["radar"]["necitite"]) ^ set(b["radar"]["necitite"])); ra, rb = a["radar"].get("sha") or {}, b["radar"].get("sha") or {}; V = volume_radar(ra, rb); cr = V["comune"]; vd = V["diferite"]; vn = ["numai A: " + k for k in V["numai_A"]] + ["numai B: " + k for k in V["numai_B"]]; rele = [k for x in (a, b) for k, v in (x.get("stari_intrari") or {}).items() if v in ("stricat", "așteptare")]
    return {"comune": len(c), "diferite": dif, "numai_A": sorted(na), "numai_B": nb, "intentionate": sum(pol(k) for k in set(A) - set(B)), "cadre": cadre, "momente_diferite": sorted(c_ for c_ in set(a["radar"]["cadre"]) | set(b["radar"]["cadre"]) if a["radar"]["cadre"].get(c_) != b["radar"]["cadre"].get(c_)), "volume_comune": cr, "volume_polarimetrice_A": V["polarimetrice"], "alte_seturi": V["alte_seturi"], "volume_diferite": vd + vn, "stricate": rele, "valid": bool(c) and bool(cr) and not (dif or na or nb or cadre or vd or vn or rele) and a["radar"]["cadre"] == b["radar"]["cadre"]}


def citeste_mg(b):
    import gzip, struct
    x = gzip.decompress(b); n = struct.unpack("<I", x[4:8])[0]; H = json.loads(x[8:8 + n]); a = np.frombuffer(x, "<i2", offset=8 + n).reshape(-1, H["h"], H["w"]); return {f: np.where(q <= -32701, np.nan, q / k).astype(np.float32) for (f, k), q in zip(H["f"], a)}


def judeca(dos, sfarsit):
    """adevărul: radarul A (cadrele de 5 min ale probei, completate din volumele ANM) și, separat, pluviometrele orare. Blocul statistic este ziua; sub 5 zile nu se dă niciun interval și niciun verdict"""
    import radar_galati as rg; from dovada import scor
    la, lo = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]; DOM = {"cercul de 400 km": rg.INSIDE, "Galați 100 km": rg.INSIDE & (np.hypot((la - 45.43) * 110.57, (lo - 28.05) * 78.2) <= 100)}; de = lambda a: np.where(a == 65535, np.nan, a / 100.).astype(np.float32); f3 = lambda x: "–" if not np.isfinite(x) else "%.3f" % x
    N = {}; Y = {}; JOB = {}
    for p in sorted(glob.glob(dos + "/**/n_*.npz", recursive=True)):
        z = np.load(p); v, m = os.path.basename(p)[2:-4].split("_"); N[v, m] = z; JOB.setdefault(os.path.dirname(p), set()).add(m)
        if v == "A": Y.update({k[6:]: z[k] for k in z.files if k.startswith("cadru_")})
    E = sorted(m for v, m in N if v == "A" and ("B", m) in N); TM = lambda m: dt.datetime.strptime(m, "%Y%m%d%H%M").replace(tzinfo=UTC); fin = min(TM(sfarsit), dt.datetime.now(UTC) - dt.timedelta(minutes=20)); cer = sorted({TM(m) + k * D5 for m in E for k in range(-1, 98)}); lip = [t for t in cer if t <= fin and K(t) not in Y]
    if os.environ.get("FARA_REFACERE"): lip = []; S("cadrele de adevăr lipsă NU se refac: cazurile lor rămân fără adevăr")
    S("emiteri", len(E), E[0], "…", E[-1], "| cadre de adevăr", len(Y), "de refăcut", len(lip)); M = Motor("A"); L = M.lista(); t9 = time.time(); inainte = None
    for t in lip:
        for q in ([t - k * D5 for k in range(12, 0, -1)] if inainte is None or t - inainte > dt.timedelta(minutes=30) else []) + [t]:      # izoterma și profilul au nevoie de ultima oră
            x = M.cadru(q, L)
            if x is not None: Y.setdefault(K(q), u16(x))
        inainte = t
    S("cadre de adevăr acum", len(Y), "%.0f s" % (time.time() - t9)); st = {k: json.loads(str(z["stare"])) for k, z in N.items()}; I = {m: aceleasi_intrari(st["A", m], st["B", m]) for m in E}; rec = [m for m in E if all((st[v, m].get("radar") or {}).get("receptie") for v in "AB")]; PL = planuri(dos); S("PLANURI: joburi cu plan cunoscut", len(PL), "| cu fișiere dar fără plan:", sorted(os.path.basename(d) for d in set(JOB) - set(PL))); PJ = [(PL.get(d), {m: I.get(m) for m in JOB.get(d, ())}) for d in sorted(set(JOB) | set(PL))]; ist = lant(PJ, spin=int(os.environ.get("INCALZIRE_MIN", "180")), receptie=set(rec)); bun = [m for m in E if ist.get(m, "x") is None]; S("ISTORIC COMUN: validate", len(bun), "din", len(ist), "| motive:", {m: x for m, x in sorted(ist.items()) if x})
    if os.environ.get("DIAGNOSTIC") and not bun: bun = [m for m in E if I[m] and (ist.get(m) is None or ist[m].startswith(("istoric scurt", "fără ora")))]; S("DIAGNOSTIC: intră și emiterile cu istoric scurt sau fără ora recepției; NU este validare", len(bun))
    S("ora recepției volumelor radar: păstrată la", len(rec), "emiteri din", len(E), "" if len(rec) == len(E) else "| la celelalte, tăierea de mai jos este NUMAI a intrărilor de model; validarea cauzală completă nu se poate susține"); veche = all(x is None for x in I.values())
    val = [m for m in E if ist.get(m, "x") is None]; S("VALIDARE CAUZALĂ: emiteri", len(val), "din", len(E), "| intră numai ca DIAGNOSTIC, nevalidate:", len([m for m in bun if m not in val]), "| volume polarimetrice citite numai de A:", sorted({x.get("volume_polarimetrice_A", 0) for x in I.values() if x}))
    for m, x in I.items():
        if x and not x["valid"]: S("   EXCLUSĂ", m, {k: (v[:4] if isinstance(v, list) else v) for k, v in x.items()})
    if not veche:
        R_ = [((dt.datetime.fromisoformat(max([x[1] for v in "AB" for x in st[v, m]["intrari"].values()] + [y for v in "AB" for y in ((st[v, m].get("radar") or {}).get("receptie") or {}).values()])) - TM(m)).total_seconds() / 60, max((dt.datetime.fromisoformat(st[v, m]["emis"]) - TM(m)).total_seconds() / 60 for v in "AB")) for m in E if st["A", m].get("intrari") and st["B", m].get("intrari")]
        if R_: q = np.array(R_); S("TERMENE: tăierea comună a intrărilor, minute după t: median %.0f, max %.0f; prognoza gata: median %.0f, max %.0f. Termenul nominal +180 min are efectiv, de la tăiere, %.0f min; +480: %.0f; iar de la prognoza GATA, adică utilizabil, %.0f și %.0f. Scorurile de mai jos sunt pe termene NOMINALE" % (*np.median(q, 0)[:1], q[:, 0].max(), np.median(q[:, 1]), q[:, 1].max(), 180 - np.median(q[:, 0]), 480 - np.median(q[:, 0]), 180 - np.median(q[:, 1]), 480 - np.median(q[:, 1])))
        S("VOLUME RADAR comune, cu același SHA-256:", sorted({x["volume_comune"] for x in I.values() if x}), "| diferite:", sum(len(x["volume_diferite"]) for x in I.values() if x))
    if veche: S("PROBĂ FĂRĂ ÎNGHEȚARE: numai diagnostic, nicio comparație A–B nu este validată")
    elif not bun: S("nicio emitere validată: fără scoruri"); return
    else: E = bun                                             # cele nevalidate nu intră în niciun scor
    for m in E:                                              # fidelitatea: A „toate” față de ce a publicat pagina la aceeași emitere
        p = glob.glob(dos + "/**/%s_mg_ultima.dat" % m, recursive=True)
        if p:
            G = citeste_mg(open(p[0], "rb").read()); q = []
            for l in (150, 240, 360, 480):
                if "f%d" % l in G and "p_toate_%03d" % l in N["A", m].files: a, b = de(N["A", m]["p_toate_%03d" % l]), G["f%d" % l]; w = np.isfinite(a) & np.isfinite(b) & rg.INSIDE; q.append("+%d: pixeli identici %.1f %%, raport %.2f, corelație %.3f" % (l, 100 * (np.abs(a - b)[w] <= .011).mean(), a[w].sum() / max(b[w].sum(), 1e-9), np.corrcoef(a[w], b[w])[0, 1]))
            S("FIDELITATE", m, "| emis de probă la", str(st["A", m].get("emis"))[11:16], "|", "; ".join(q))
    O, P = ab.pluvio(); ST = {}
    for s, (a, o) in P.items():
        i, j = int(round((a - la[0, 0]) / (la[1, 0] - la[0, 0]))), int(round((o - lo[0, 0]) / (lo[0, 1] - lo[0, 0])))
        if 0 <= i < la.shape[0] and 0 <= j < la.shape[1] and rg.INSIDE[i, j]: ST[s] = (i, j)
    C = [(v, f) for v in "AB" for f in FARA]; J, nr = {}, {}
    def pune(fel, h, d, p, c, zi, o, q): D_ = J.setdefault((fel, h, d, p, c), {}); D_[zi] = D_.get(zi, 0) + np.array([(o & q).sum(), (o & ~q).sum(), (~o & q).sum(), (~o & ~q).sum()], float)
    def cadre(tt): k = [K(x) for x in tt]; return np.stack([de(Y[x]) for x in k]) if all(x in Y for x in k) else None
    for m in E:
        t = TM(m); zi = m[:8]; F = {c: (lambda l, c=c: de(N[c[0], m]["p_%s_%03d" % (c[1], l)]) if "p_%s_%03d" % (c[1], l) in N[c[0], m].files else None) for c in C}
        for h in range(3, 9):
            b = 60 * h; T_ = {"cumul": ({c: cumul_ora(F[c], b) for c in C}, cadre([t + dt.timedelta(minutes=b - 60 + 5 * i) for i in range(12)]), 10), "la termen": ({c: F[c](b) for c in C}, cadre([t + dt.timedelta(minutes=b + i) for i in (-5, 0, 5)]), 2)}
            for fel, (X, y, nmin) in T_.items():
                n = nr.setdefault((fel, h), [0, 0, 0]); n[0] += 1; n[1] += any(x is None for x in X.values()); n[2] += y is None
                if y is None or any(x is None for x in X.values()): continue
                with np.errstate(all="ignore"): y = np.where(np.isfinite(y).sum(0) >= nmin, np.nansum(y, 0) / np.maximum(np.isfinite(y).sum(0), 1), np.nan)
                for d, D in DOM.items():
                    w = D & np.isfinite(y) & np.logical_and.reduce([np.isfinite(x) for x in X.values()])
                    for c, x in X.items():
                        for p in (.1, .5, 2.): pune(fel, h, d, p, c, zi, y[w] >= p, x[w] >= p)
                if fel == "cumul" and t.minute == 0:
                    g = [(r, ST[s]) for s, r in O.get(t + dt.timedelta(minutes=b), {}).items() if s in ST and all(np.isfinite(x[ST[s]]) for x in X.values())]
                    for c, x in X.items():
                        for p in (.1, .5): g and pune("pluviometre", h, "stații", p, c, zi, np.array([r >= p for r, _ in g]), np.array([x[k] >= p for _, k in g]))
    zile = sorted({m[:8] for m in E}); S("zile", len(zile), zile, "| emiterile aceleiași zile NU sunt independente", "| sub 5 zile: numai diagnostic, fără interval" if len(zile) < 5 else ""); g_ = np.random.default_rng(27)
    for k, n in sorted(nr.items()): S("cazuri", *k, "| emiteri %d, fără prognoză %d, fără adevăr %d" % tuple(n))
    for fel, h, d, p in sorted({k[:4] for k in J}, key=str):
        T_ = {c: J[fel, h, d, p, c] for c in C}; z = sorted(T_[C[0]]); A0 = np.array([T_[C[0]][q] for q in z]); x = []
        for c in C:
            B = np.array([T_[c][q] for q in z]); s = scor(B.sum(0)); e = ""
            if len(z) >= 5 and c != C[0]: i = g_.integers(0, len(z), (1000, len(z))); u, v = scor(A0[i].sum(1)), scor(B[i].sum(1)); e = " ΔCSI [%+.3f, %+.3f]" % tuple(np.nanpercentile(v["CSI"] - u["CSI"], [2.5, 97.5]))
            x.append("%s %s: POD %s CSI %s FA %d%s" % (*c, f3(s["POD"]), f3(s["CSI"]), s["FA"], e))
        S(fel, "+%d h" % h, d, "≥", p, "observați", int(A0[:, :2].sum()), "|", " | ".join(x))


if __name__ == "__main__":
    if sys.argv[1] == "emiteri": print(",".join(t.isoformat() for t in emiteri(*map(int, sys.argv[2:]))))
    else: {"ruleaza": ruleaza, "operational": operational, "judeca": judeca}[sys.argv[1]](*sys.argv[2:])
