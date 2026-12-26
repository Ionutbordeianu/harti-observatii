"""Toți parametrii meteo din mesajele orare ANM (WIS2), experimental, 27.12.2026. Nu este chemat de producție.

Biții îi citește wis2.elemente (același decodor, nedublat); aici se dă înțelesul: ce mărime, în ce unitate, pe ce interval și cu ce cod. Arhiva, vederea și
WIS2_MOD rămân neschimbate. La integrare, `parametri(b)` se poate chema pe mesajul deja descărcat de wis2.actualizeaza, deci fără cereri în plus.

Reguli:
  - ce nu e raportat este None, niciodată zero; un 0 măsurat rămâne 0;
  - o valoare fără intervalul ei (ploaie, rafală, radiație, soare) nu se folosește;
  - valorile imposibile fizic se resping și se numără, nu se corectează;
  - codurile speciale (508, 509, 510; „cer invizibil”; zăpadă sub 0,5 cm sau petice) au înțelesul lor și nu se transformă în numere."""
import wis2

# parametrul: (unitatea, minimul și maximul acceptate)
UNITATI = {
    "temperatura": ("°C", -45, 48), "punct_roua": ("°C", -60, 40), "umiditate": ("%", 1, 100), "presiune_statie": ("hPa", 650, 1085), "presiune_mare": ("hPa", 920, 1085),
    "tendinta_3h": ("hPa", -30, 30), "variatie_24h": ("hPa", -70, 70), "tendinta_cod": ("tabelul OMM 0 10 063", 0, 8), "vizibilitate": ("m", 0, 100000),
    "fenomen": ("tabelul OMM 0 20 003", 0, 293), "nebulozitate": ("%", 0, 100), "nori_josi_optimi": ("optimi", 0, 8), "baza_norilor": ("m deasupra solului", 0, 20000),
    "zapada_cm": ("cm", 0, 600), "stare_sol": ("tabelul OMM 0 20 062", 0, 19), "vant": ("m/s, medie 10 min", 0, 75), "directie": ("grade", 0, 360),
    "rafala_10min": ("m/s", 0, 100), "rafala_1h": ("m/s", 0, 100), "soare_1h": ("min", 0, 60), "soare_24h": ("min", 0, 1000), "radiatie_1h": ("kJ/m²", -200, 5200), "radiatie_24h": ("kJ/m²", -500, 40000),
    "ploaie_1h": ("mm", 0, 150), "ploaie_3h": ("mm", 0, 250), "ploaie_6h": ("mm", 0, 350), "ploaie_12h": ("mm", 0, 400), "ploaie_24h": ("mm", 0, 500)}
MARIMI = tuple(UNITATI)
# tabelul 0 20 003: fără fenomen de raportat / nu s-a observat / așteptat, dar lipsește
FARA_FENOMEN, NEOBSERVAT, LIPSA_ASTEPTATA = 508, 509, 510
SUME = (3, 6, 12, 24)


def _limite(r, k, v, respinse):
    if v is None:
        return
    _, a, z = UNITATI[k]
    if a - 1e-6 <= v <= z + 1e-6:
        r[k] = round(v, 2)
    else:
        respinse[k] = v


def parametri(b):
    """{"statie", "ora", mărimile din MARIMI (None = neraportat), "fenomen_trecut", "straturi", "urme", "zapada_text", "fenomen_text", "respinse"}"""
    E = wis2.elemente(b); una = lambda d: next((v for x, v in E if x == d), None)
    if una(4005) != 0 or una(1001) != 15:
        raise ValueError("nu e o oră fixă a unei stații din România")
    r = {k: None for k in MARIMI}; X = {}; per = None; ora = None; nori = []; jos = {}; trecut = []; faza = None; i = 0
    while i < len(E):
        d, v = E[i]
        if d == 4024:
            per, ora = v, True
        elif d == 4025:
            per, ora = v, False
        elif d == 20010:                                # nebulozitatea și norii de jos: 020010 008002 020011 020013 020012×3
            X.setdefault("neb", v); jos = {"semn": E[i + 1][1], "optimi": E[i + 2][1], "baza": E[i + 3][1], "tipuri": [E[i + k][1] for k in (4, 5, 6)]}; faza = "straturi"; i += 7; continue
        elif d == 31001 and faza:                       # straturile: întâi cele cu baza deasupra stației, apoi cele de sub stație
            for k in range(int(v or 0)):
                s = [y for _, y in E[i + 1 + 5 * k:i + 6 + 5 * k]]
                nori.append({"semn": s[0], "optimi": s[1], "tip": s[2], "baza_m": s[4]} if faza == "straturi" else {"semn": s[0], "optimi": s[1], "tip": s[2], "varf_m_peste_mare": s[3], "sub_statie": True})
            i += 1 + 5 * int(v or 0); faza = "sub" if faza == "straturi" else None; continue
        elif d in (20004, 20005) and v is not None and v != 31:
            trecut.append((per, int(v)))
        elif d in (11001, 11002, 11041, 13011, 14028, 14031) and v is not None:
            X.setdefault((d, ora, per), v)              # prima apariție; aceeași mărime revine la sfârșit, în statistici
        i += 1
    rs = {}; p = lambda k, v: _limite(r, k, v, rs); ore = lambda d, h: X.get((d, True, -h)); minute = lambda d, m: X.get((d, False, -m)); hPa = lambda v: None if v is None else v / 100; C = lambda v: None if v is None else v - 273.15
    p("temperatura", C(una(12101))); p("punct_roua", C(una(12103))); p("umiditate", una(13003)); p("presiune_statie", hPa(una(10004))); p("presiune_mare", hPa(una(10051)))
    p("tendinta_3h", hPa(una(10061))); p("variatie_24h", hPa(una(10062))); t = una(10063); p("tendinta_cod", None if t == 15 else t); p("vizibilitate", una(20001))
    ww = una(20003); p("fenomen", None if ww in (None, FARA_FENOMEN, NEOBSERVAT, LIPSA_ASTEPTATA, 511) else ww)
    r["fenomen_text"] = {None: "neraportat", FARA_FENOMEN: "fără fenomen semnificativ", NEOBSERVAT: "neobservat", LIPSA_ASTEPTATA: "lipsă"}.get(ww, "raportat")
    n = X.get("neb"); r["cer_invizibil"] = n == 113; p("nebulozitate", None if n == 113 else n); o = jos.get("optimi"); p("nori_josi_optimi", o if o is not None and o <= 8 else None); p("baza_norilor", jos.get("baza"))
    z = una(13013); r["zapada_text"] = None
    if z is not None:                                   # −0,01 m: strat sub 0,5 cm; −0,02 m: strat discontinuu. Nu sunt grosimi, nici „fără zăpadă”
        s = round(z * 100)
        if s in (-1, -2):
            r["zapada_text"] = {-1: "strat sub 0,5 cm", -2: "strat discontinuu"}[s]
        else:
            p("zapada_cm", float(s))
    g = una(20062); p("stare_sol", None if g == 31 else g)
    v = minute(11002, 10); p("vant", v)
    if r["vant"] is not None:
        p("directie", minute(11001, 10))                # 0 = calm
    p("rafala_10min", minute(11041, 10)); p("rafala_1h", minute(11041, 60))
    for k, d in (("soare", 14031), ("radiatie", 14028)):
        for h in (1, 24):
            x = ore(d, h); p("%s_%dh" % (k, h), x if x is None or k == "soare" else x / 1000)
    r["urme"] = []
    for h in (1,) + SUME:
        x = ore(13011, h)
        if x is not None and -.11 < x < 0:              # −0,1 = urme, sub 0,1 mm
            r["urme"].append(h); x = 0.0
        p("ploaie_%dh" % h, x)
    r["straturi"] = [s for s in nori if any(s[k] is not None for k in ("optimi", "tip"))]; r["nori_josi_tipuri"] = jos.get("tipuri"); r["fenomen_trecut"] = trecut; r["respinse"] = rs
    if r["temperatura"] is not None and r["punct_roua"] is not None and r["punct_roua"] > r["temperatura"] + 0.15:
        rs["punct_roua"] = r["punct_roua"]; r["punct_roua"] = None
    r["statie"] = "%02d%03d" % (una(1001), una(1002)); r["ora"] = "%04d-%02d-%02dT%02d" % tuple(int(una(d)) for d in (4001, 4002, 4003, 4004)); return r


def suma(orare, h):
    """ploaia pe ultimele h ore din valorile orare (cea mai nouă ultima); None dacă lipsește oricare"""
    v = list(orare)[-h:]; return None if len(v) < h or any(x is None for x in v) else round(sum(v), 1)
