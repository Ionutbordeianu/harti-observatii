"""Probă în GitHub Actions pentru pasul 1 (observații și evaluare). Nu publică nimic și nu salvează memoria rulărilor: lucrează pe o copie a
   stării reale, citește stațiile de la EUMETNET, rulează evaluarea și verifică rezultatul. Iese cu 1 dacă o verificare pică."""
import hashlib
import importlib.util
import json
import logging
import math
import os
import shutil
import sys
import time

for nume in ("GH_TOKEN", "GITHUB_TOKEN", "NTFY_TOPIC", "CRONJOB_KEY"):
    if os.environ.pop(nume, None):
        sys.exit("proba nu trebuie să primească %s" % nume)
if os.path.exists("github.txt"):
    sys.exit("proba nu trebuie să aibă github.txt")

import evaluare as e
import obs_harti as o
from schimb import apply_products

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
R, PICAT = [], []


def scrie(t):
    print(t, flush=True); R.append(t)


def verifica(nume, bine, detalii=""):
    scrie("- %s **%s**%s" % ("✅" if bine else "❌", nume, ": " + str(detalii) if detalii != "" else ""))
    if not bine:
        PICAT.append(nume)


def sume(D):
    t = dict.fromkeys(e.VARS, 0)
    for z in D.values():
        for k, a in z.items():
            c = k.split("|")
            if c[1] != "galati" and c[3] not in ("2–4 h", "4–6 h"):        # subgrupele de audit repetă aceleași comparații
                t[c[2]] += a[0]
    return t


def citeste():
    return e.load_json(os.path.join(e.ED, "zile.json"), {})


def asteptare():
    return len([x for x in os.listdir(e.ED) if x.startswith("p_")])


def ruleaza(nume):
    t = time.time()
    try:
        e.main(); cod = 0
    except SystemExit as x:
        cod = x.code
    scrie("\n### %s (%.0f s, cod %s)\n" % (nume, time.time() - t, cod))
    return cod


def reintrodu(sursa):
    """pune la loc prognozele din copia de la început care nu mai sunt în așteptare, ca și cum ar fi fost reținute din nou; întoarce
       (câte fișiere, câte perechi prognoză–stație cu oră deja trecută, adică în stare să se numere din nou)"""
    n = per = 0
    acum = e.ep_h(e.datetime.now(e.timezone.utc))
    for x in sorted(os.listdir(sursa)):
        if x.startswith("p_") and not os.path.exists(os.path.join(e.ED, x)):
            shutil.copy2(os.path.join(sursa, x), e.ED); n += 1
            d = e.citeste(os.path.join(sursa, x)); per += int((e.cu_prognoza(d) & ~e.stare(d))[d["vt"] <= acum - e.OBS_DELAY_H].sum())
    return n, per


def pune_stare(sursa):
    shutil.rmtree(e.ED); shutil.copytree(sursa, e.ED)


def egale(a, b):
    """aceleași zile, aceleași chei, aceeași lungime; numărătorile identice; sumele reale la fel, cu loc doar pentru ordinea adunării:
       10⁻⁹ din suma însăși la Σe² și Σ|e|; la Σe, unde termenii se anulează, 10⁻⁹ din Σ|e|, mărimea celor adunate"""
    if a.keys() != b.keys():
        return False
    for z in a:
        if a[z].keys() != b[z].keys():
            return False
        for k, x in a[z].items():
            y = b[z][k]
            if len(x) != len(y) or len(x) != len(e.blank(k.split("|")[2])):
                return False
            if any(type(q) is not int for q in [x[0], y[0]] + x[4:] + y[4:]) or x[0] != y[0] or x[4:] != y[4:]:
                return False
            if not all(math.isfinite(q) for q in x[1:4] + y[1:4]):
                return False
            for i, marime in ((1, min(x[3], y[3])), (2, min(x[2], y[2])), (3, min(x[3], y[3]))):
                if abs(x[i] - y[i]) > 1e-9 * abs(marime):
                    return False
    return True


def copie_de_siguranta():
    """starea evaluării exact cum e în memoria rulărilor, cu amprente; se descarcă din pagina rulării (artefact)"""
    T = os.path.join(e.HERE, "_copie_siguranta"); L = []
    for sursa, nume in ((e.ED, "drumuri_date/evaluare"), (e.OUTE, "drumuri_date/evaluare_pagina")):
        shutil.copytree(sursa, os.path.join(T, nume))
    shutil.copy2(o.STORE, T)
    for rad, _, fis in os.walk(T):
        for f in fis:
            p = os.path.join(rad, f)
            with open(p, "rb") as fh:
                L.append((hashlib.sha256(fh.read()).hexdigest(), os.path.relpath(p, T)))
    with open(os.path.join(T, "SHA256SUMS.txt"), "w", encoding="utf-8") as fh:
        fh.write("".join("%s  %s\n" % x for x in sorted(L, key=lambda x: x[1])))
    scrie("- Copie de siguranță: %d fișiere, %.1f MB, versiunea evaluării %s" % (len(L), sum(os.path.getsize(os.path.join(T, x[1])) for x in L) / 1e6,
                                                                       versiune(open(os.path.join(e.OUTE, "index.js"), encoding="utf-8").read())))


def repetitie_revenire(stare0, doar_tw, tot, D_asteptat):
    """pasul 1 numără temperatura și vântul, apoi se revine la codul vechi și sosește ploaia: suma trebuie să fie cea corectă"""
    dosar = os.path.join(e.HERE, "revenire"); sys.path.insert(0, dosar)
    s = importlib.util.spec_from_file_location("evaluare_vechi", os.path.join(dosar, "evaluare.py")); v = importlib.util.module_from_spec(s); s.loader.exec_module(v)
    v.HERE, v.ED, v.OUTE, v.STORE, v.STATIONS = e.HERE, e.ED, e.OUTE, e.STORE, e.STATIONS
    for f in [f for f in dir(v) if f.startswith("capture_")]:
        g = lambda *a: None
        g.__name__ = f; setattr(v, f, g)
    pune_stare(stare0); e.save_json(o.STORE, doar_tw); ruleaza("Repetiția revenirii: pasul 1 numără temperatura și vântul"); n = asteptare()
    e.save_json(o.STORE, tot); t = time.time(); v.main(); D = citeste(); scrie("\n### Repetiția revenirii: codul vechi, cu starea trecută la forma lui (%.0f s)\n" % (time.time() - t))
    scrie("- În așteptare: %d înainte, %d după" % (n, asteptare()))
    verifica("După revenire, sumele sunt exact cele corecte (nimic dublat, nimic pierdut)", egale(D, D_asteptat),
             ", ".join("%s %d / %d" % (x, sume(D)[x], sume(D_asteptat)[x]) for x in e.VARS))
    v.main(); verifica("A doua rulare cu codul vechi nu schimbă nimic", egale(citeste(), D_asteptat))
    pune_stare(stare0); e.save_json(o.STORE, tot); ruleaza("Înapoi la starea dinaintea repetiției")


def distributie(S, tabel):
    """orele-stație luate din buletin, pe zile și ore, în toată arhiva orară (12 zile); tabel = orele arătate mai sus"""
    d = {}
    for r in S.values():
        for h, a in r.items():
            if len(a) > 9:
                d.setdefault(h, [0, 0, 0]); d[h][0] += 1; d[h][1] += a[2] is not None; d[h][2] += a[0] is not None
    scrie("\n### Orele-stație din buletin, în toată arhiva\n\n| Ziua | Total | Din care cu temperatură | Pe ore UTC (ora: rânduri) |\n|---|---|---|---|")
    for z in sorted({h[:10] for h in d}):
        o_ = {h: x for h, x in sorted(d.items()) if h[:10] == z}
        scrie("| %s | %d | %d | %s |" % (z, sum(x[0] for x in o_.values()), sum(x[1] for x in o_.values()), ", ".join("%s: %d" % (h[11:], x[0]) for h, x in o_.items())))
    tot, intabel = sum(x[0] for x in d.values()), sum(x[0] for h, x in d.items() if h in tabel)
    # rânduri mai vechi de 24 h: EUMETNET nu le mai poate completa
    vechi = sum(x[0] for h, x in d.items() if h < e.hkey(e.datetime.now(e.timezone.utc) - e.timedelta(hours=24)))
    scrie("\n- Total %d = %d în orele din tabelul de mai sus + %d în ore mai vechi. Mai vechi de 24 h: %d" % (tot, intabel, tot - intabel, vechi))
    return tot, d


def compara(A, ta, B, tb):
    """compară conținutul statistic a două versiuni ale arhivei zilnice (ta, tb = momentele „updated”). Reguli: aceeași versiune = totul
       identic; versiuni diferite = același număr de comparații cere sume identice, iar unde numărul diferă, versiunea mai nouă trebuie să
       aibă cel puțin cât cea veche la fiecare numărătoare, într-o zi în care se mai pot aduna comparații (ultimele 10 zile)"""
    gresit, diferite, identice = [], [], 0
    chei = lambda D: {(z, k) for z, v in D.items() for k in v}
    ca, cb = chei(A), chei(B); vechi, nou = (A, B) if ta <= tb else (B, A)
    lim = (e.datetime.now(e.timezone.utc) - e.timedelta(days=10)).strftime("%Y-%m-%d")
    for z, k in sorted(ca | cb):
        x, y = vechi.get(z, {}).get(k), nou.get(z, {}).get(k)
        if x == y:
            identice += 1; continue
        if ta == tb:
            gresit.append((z, k, "diferă, deși versiunea e aceeași")); continue
        if y is None:
            gresit.append((z, k, "lipsește din versiunea mai nouă")); continue
        x = x or [0] * len(y)
        numar = [0] + list(range(4, len(y)))
        if z < lim:
            gresit.append((z, k, "zi încheiată, dar diferită"))
        elif len(x) != len(y) or any(y[i] < x[i] for i in numar) or y[2] < x[2] - 1e-6 or y[3] < x[3] - 1e-6:
            gresit.append((z, k, "versiunea mai nouă are mai puțin"))
        elif x[0] == y[0]:
            gresit.append((z, k, "același număr de comparații, alte sume"))
        else:
            diferite.append((z, k, y[0] - x[0]))
    return {"zile": len(set(A) & set(B)), "chei": len(ca & cb), "identice": identice, "diferite": diferite, "gresit": gresit}


def versiune(txt):
    return e.js_obj(txt).get("updated", "")


def revenire(S, copie):
    """Simulează, peste prognozele reale în așteptare, revenirea EUMETNET pentru orele care au acum doar buletin: întâi temperatura și
       vântul (valorile reale din buletin), apoi ploaia și rafala (valori de probă). Verifică numărarea, nu calitatea prognozei."""
    scrie("\n### Revenirea EUMETNET, simulată pe prognozele reale\n")
    gol, doar_tw, tot, n = {}, {}, {}, 0
    for w, r in S.items():
        for d in (gol, doar_tw, tot):
            d[w] = dict(r)
        for h, a in r.items():
            if len(a) > 9:
                b = list(a[:9]); b[1] = b[4] = None; doar_tw[w][h] = b
                c = list(b); c[1], c[4] = round((b[0] or 0) * 1.5, 1), float(int(w[-2:]) % 3) / 2; tot[w][h] = c; n += 1
    scrie("- Ore-stație completate: %d" % n)
    stare0 = os.path.join(e.HERE, "_proba_inainte"); shutil.copytree(e.ED, stare0); D0 = citeste(); s0 = sume(D0)

    def pas(nume, St):
        e.save_json(o.STORE, St); c = ruleaza(nume); D = citeste(); s = sume(D)
        scrie("- Comparații în plus față de început: " + ", ".join("%s %d" % (v, s[v] - s0[v]) for v in e.VARS) + "; în așteptare: %d" % asteptare())
        return c, D, {v: s[v] - s0[v] for v in e.VARS}
    c1, D1, n1 = pas("Sosesc temperatura și vântul, ploaia nu", doar_tw)
    verifica("Temperatura și vântul se numără, ploaia rămâne în așteptare", c1 == 0 and n1["T"] > 0 and n1["W"] > 0 and n1["P"] == 0)
    c2, D2, n2 = pas("Sosește și ploaia", tot)
    verifica("Ploaia întârziată se recuperează", c2 == 0 and n2["P"] > 0, n2["P"]); verifica("Temperatura și vântul nu se numără din nou", (n2["T"], n2["W"]) == (n1["T"], n1["W"]))
    pune_stare(stare0); c3, D3, n3 = pas("Aceeași stare, toate măsurătorile deodată", tot)
    verifica("Sosirea pe rând dă exact aceleași sume ca sosirea deodată", c3 == 0 and egale(D2, D3))
    repetitie_revenire(stare0, doar_tw, tot, D3)
    verifica("Starea de după repetiție e cea de dinainte", egale(citeste(), D3))
    # o rulare se încheie abia după GIVE_UP_H, fiindcă unele stații nu raportează niciodată: se mută ceasul evaluării înainte
    real = e.datetime; lim = e.hkey(real.now(e.timezone.utc) - e.timedelta(hours=e.OBS_DELAY_H)); po = os.path.join(e.ED, "ore.json"); H3 = e.load_json(po, {})

    class Ceas(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) + e.timedelta(hours=e.GIVE_UP_H + 1)
    e.datetime = Ceas
    ruleaza("Trec %d de ore (ceasul evaluării mutat înainte)" % (e.GIVE_UP_H + 1)); D4 = citeste()
    # orele mai noi de OBS_DELAY_H nu se puteau evalua înainte; ele, și numai ele, pot aduce comparații
    H4 = e.load_json(po, {}); pe_ore = {h: {v: sume({"x": H4[h]})[v] - sume({"x": H3.get(h, {})})[v] for v in e.VARS} for h in H4}
    noi = {h: x for h, x in pe_ore.items() if any(x.values())}
    scrie("- Comparații noi pe ore UTC: " + ("; ".join("%s: %s" % (h, ", ".join("%s %d" % q for q in x.items())) for h, x in sorted(noi.items())) or "niciuna") + ". Ultima oră evaluabilă înainte: %s" % lim)
    verifica("Orele deja evaluate nu se schimbă", all(h > lim for h in noi) and all(egale({"x": H3[h]}, {"x": H4[h]}) for h in H3 if h in H4))
    verifica("Tot ce s-a adăugat vine din orele prea recente înainte", all(sume(D4)[v] - sume(D3)[v] == sum(x[v] for x in noi.values()) for v in e.VARS))
    scrie("- În așteptare: %d" % asteptare()); D3 = D4
    n = len(e.evid_citeste()["rulari"]); verifica("Evidența are rulări încheiate, deci verificările de mai jos au ce dubla", n > 0, n)
    verifica("Arhiva trece validarea", e.arhiva_buna(D3), e.arhiva_gresita(D3) or "")
    return D3


def main():
    scrie("## Proba pasului 1\n")
    verifica("Ultimul set de produse preluat", apply_products(e.HERE))
    if not os.path.isdir(e.ED) or not os.path.exists(o.STORE):
        verifica("Starea reală a rulărilor e disponibilă", False, "lipsește memoria rulărilor"); return
    copie_de_siguranta()
    copie = os.path.join(e.HERE, "_proba_copie"); shutil.copytree(e.ED, copie)
    D0, n0 = citeste(), asteptare()
    verifica("Arhiva reală din memorie trece validarea", e.arhiva_buna(D0), e.arhiva_gresita(D0) or "%d zile" % len(D0))
    scrie("- Prognoze în așteptare: %d; mărime: %.1f MB" % (n0, sum(os.path.getsize(os.path.join(e.ED, x)) for x in os.listdir(e.ED)) / 1e6))

    scrie("\n### Observațiile\n")
    vechi = e.load_json(o.STORE, {}); t = time.time(); S = o.update_store()
    pierdute = sum(1 for w, r in vechi.items() for h, a in r.items() if len(a) <= 9 and h in S.get(w, {})
                   for x, y in zip(a, S[w][h]) if x is not None and y is None)
    verifica("Nicio valoare din arhiva orară nu s-a șters", pierdute == 0, pierdute)
    scrie("- Citire: %.0f s; stații în arhivă: %d" % (time.time() - t, len(S)))
    ore = sorted({h for r in S.values() for h in r})[-16:]
    scrie("\n| Ora UTC | Temperatură | Ploaie | Din buletin |\n|---|---|---|---|")
    for h in ore:
        L = [r[h] for r in S.values() if h in r]
        scrie("| %s | %d | %d | %d |" % (h, sum(a[2] is not None for a in L), sum(a[4] is not None for a in L), sum(len(a) > 9 for a in L)))

    distributie(S, ore); V0 = versiune(open(os.path.join(e.OUTE, "index.js"), encoding="utf-8").read())

    c1 = ruleaza("Prima evaluare, peste starea reală"); D1 = citeste()
    verifica("S-a încheiat fără eroare", c1 == 0)
    if c1:
        return
    verifica("Nicio zi pierdută", set(D0) <= set(D1), "%d → %d zile" % (len(D0), len(D1)))
    verifica("Nicio sumă micșorată", all(D1[z][k][0] >= a[0] for z, v in D0.items() for k, a in v.items()))
    verifica("Arhiva nouă trece validarea", e.arhiva_buna(D1), e.arhiva_gresita(D1) or "")
    verifica("Prima pornire a fost recunoscută ca legitimă", not os.path.exists(os.path.join(e.ED, "refacut.json")))
    verifica("Evidența, copia și semnul există", all(os.path.exists(os.path.join(e.ED, x)) for x in e.EVID + (e.EVID_SEMN,)))
    s0, s1 = sume(D0), sume(D1)
    scrie("- Comparații noi: " + ", ".join("%s %d" % (v, s1[v] - s0[v]) for v in e.VARS) + "; prognoze în așteptare: %d → %d" % (n0, asteptare()))

    E = e.evid_citeste(); scrie("- Rulări încheiate în evidență: %d" % len(E["rulari"]))
    c2 = ruleaza("A doua evaluare, imediat"); D2 = citeste()
    verifica("Nu numără din nou ce s-a numărat", c2 == 0 and all(D2[z][k][:1] == a[:1] for z, v in D1.items() for k, a in v.items() if k.startswith("radar|") or k.startswith("drumuri|")),
             ", ".join("%s +%d" % (v, sume(D2)[v] - s1[v]) for v in e.VARS) + " (pot apărea rulări de model reținute abia acum)")

    e_capt = [f for f in dir(e) if f.startswith("capture_")]; reale = {f: getattr(e, f) for f in e_capt}
    for f in e_capt:                                   # de aici încolo fără capturi: orice comparație nouă ar fi o dublură
        g = lambda *a: None
        g.__name__ = f; setattr(e, f, g)
    try:
        D3 = revenire(S, copie)
        # rulările încheiate acum, reintroduse din copia de la început, cu evidența întreagă și apoi cu fișierul principal șters
        for nume, sterge in (("Rulări reintroduse, evidența întreagă", ()), ("Rulări reintroduse, evidența principală ștearsă", e.EVID[:1]),
                             ("Rulări reintroduse, evidența și copia șterse", e.EVID)):
            for x in sterge:
                os.remove(os.path.join(e.ED, x))
            ramase = asteptare(); puse, perechi = reintrodu(copie); c = ruleaza(nume); D = citeste()
            scrie("- Rămase în așteptare: %d; efectiv reintroduse: %d prognoze, cu %d perechi care s-ar putea număra din nou" % (ramase, puse, perechi))
            verifica("S-a reintrodus ceva", puse > 0 and perechi > 0)
            verifica("Nicio dublură", c == 0 and D == D3, "%s" % (", ".join("%s +%d" % (v, sume(D)[v] - sume(D3)[v]) for v in e.VARS)))
        # memoria pierdută: arhiva se reface de pe site, din copia publicată reală
        shutil.rmtree(e.ED); http, primit = e.http, []

        def retine(u, *a, **k):
            b = http(u, *a, **k)
            if "evaluare/zile.json" in u:
                primit.append(b)
            return b
        e.http = retine
        v1 = versiune(http(e.SITE + "harti-observatii/evaluare/index.js?t=%d" % time.time()).decode("utf-8"))
        c = ruleaza("Memoria evaluării pierdută, refăcută de pe site"); D4 = citeste()
        v2 = versiune(http(e.SITE + "harti-observatii/evaluare/index.js?t=%d" % time.time()).decode("utf-8")); e.http = http
        verifica("Arhiva refăcută este exact cea primită de pe site", len(primit) == 1 and json.loads(primit[0].decode("utf-8")) == D4)
        verifica("Versiunea de pe site nu s-a schimbat în timpul citirii", v1 == v2, v1)
        K = compara(D0, V0, D4, v1)
        scrie("- Versiunea din memorie: %s; de pe site: %s" % (V0, v1))
        scrie("- Zile comune: %d; sume comune: %d; identice element cu element: %d; diferite legitim: %d%s" % (
            K["zile"], K["chei"], K["identice"], len(K["diferite"]), "" if not K["diferite"] else " (zilele %s)" % ", ".join(sorted({x[0] for x in K["diferite"]}))))
        scrie("- Comparații în total, memorie și site: " + ", ".join("%s %d / %d" % (v, sume(D0)[v], sume(D4)[v]) for v in e.VARS))
        verifica("Conținutul statistic comun corespunde", not K["gresit"] and K["zile"] == len(D0) and K["chei"] > 0, "; ".join("%s %s: %s" % x for x in K["gresit"][:5]))
        verifica("Arhiva de pe site s-a citit și nu s-a scurtat", c == 0 and len(D4) >= len(D0) and max(D4) >= max(D0), "%d zile, până la %s" % (len(D4), max(D4 or ["–"])))
    finally:
        for f, g in reale.items():
            setattr(e, f, g)


if __name__ == "__main__":
    try:
        main()
    except Exception as x:
        logging.exception("proba s-a oprit"); verifica("Proba a mers până la capăt", False, "%s: %s" % (type(x).__name__, x))
    scrie("\n**%s**" % ("Toate verificările au trecut." if not PICAT else "Au picat: " + "; ".join(PICAT)))
    with open("proba_pas1.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(R) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write("\n".join(R) + "\n")
    sys.exit(1 if PICAT else 0)
