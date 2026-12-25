"""Ploaia ALARO cumulată de la începutul rulării: meteogramele, aplicația, radarul și evaluarea iau cantitatea orei. Fără rețea."""
import base64
import gzip
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import numpy as np

import evaluare as e

AICI = os.path.dirname(os.path.abspath(__file__))
ORA = [0.2, 0.0, 1.0, 0.0, 0.6]                                         # ploaia fiecărei ore
CUM = [round(float(x), 2) for x in np.cumsum(ORA)]


def js(cod):
    r = subprocess.run(["node", "-e", cod], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "fără node")
class Pagini(unittest.TestCase):
    def functia(self, f):
        s = open(os.path.join(AICI, f), encoding="utf-8").read(); m = re.search(r"function peInterval\(.*?return q\}\n", s, re.S); self.assertTrue(m, f); return s, m.group(0)

    def test_aceeasi_functie_in_toate(self):
        self.assertEqual(len({self.functia(f)[1] for f in ("meteograme.html", "meteograma.html", "aplicatie/index.html")}), 1)

    def test_functia(self):
        F = self.functia("meteograme.html")[1]
        def r(pint, P, sn=None, der=()):
            return js(F + "const S=%s,p=peInterval(%s,S);console.log(JSON.stringify([p,S.prectot.map(x=>+x.toFixed(3)),S.lssnow&&S.lssnow.map(x=>+x.toFixed(3))]))" % (json.dumps({"prectot": P, **({"lssnow": sn} if sn else {})}), json.dumps({"pint": pint, "derived": list(der)})))
        self.assertEqual(r([[0, k] for k in range(1, 6)], CUM), [[[k - 1, k] for k in range(1, 6)], ORA, None])
        self.assertEqual(r([[0, 1], [1, 2], [2, 3], [3, 6]], [.2, .1, .3, 3]), [[[0, 1], [1, 2], [2, 3], [3, 6]], [.2, .1, .3, 3], None])      # rulări obișnuite: neatinse
        self.assertEqual(r([[0, 1], [0, 2], [0, 5]], [1, .9, 4]), [[[0, 1], [1, 2], [2, 5]], [1, 0, 3.1], None])
        self.assertEqual(r([[0, 1], [0, 2]], [4, 6], [4, 3], ["lssnow"])[2], [4, 1]); self.assertEqual(r([[0, 1], [0, 2]], [4, 6], [1, 2])[2], [1, 1])

    def test_zona_din_alta_publicare(self):
        """meteogramele: adresa poartă publicarea; o zonă cu alte intervale se cere încă o dată, apoi e eroare"""
        for f in ("meteograme.html", "meteograma.html", "aplicatie/index.html"):
            t = open(os.path.join(AICI, f), encoding="utf-8").read(); F = re.search(r"const vers=m=>.*?între timp\"\)\}\n", t, re.S).group(0); self.assertRegex(t, r'meta\.js\?r="\+encodeURIComponent\(runs\[0\]\.updated'); self.assertEqual(len(re.findall(r"await zona\([^\n]*mg/m_", t)), 1); self.assertNotRegex(t, r"txt\([^\n)]*mg/m_")
            cod = "const afterKey=x=>x,u=[];let R;async function txt(a){u.push(a);return R.shift()}" + F + '''(async()=>{const o=[];const c=[[0,1],[0,2]],h=[[0,1],[1,2]];
             for(const [meta,L] of [[{format:7,updated:"B",pint:h},[{pint:h}]],[{format:7,updated:"B",pint:h},[{},{pint:h}]],[{format:7,updated:"B",pint:h},[{},{}]],[{format:6,updated:"A",pint:c},[{}]],[{format:6,updated:"A",pint:c},[{pint:h},{}]],[{format:"aladin1",updated:"A",pint:h},[{}]]]){R=L;u.length=0;let e="ok";try{await zona("z",meta)}catch(x){e=x.message}o.push([e,u.map(x=>x.replace(/\\d{13}/,"T"))])}console.log(JSON.stringify(o))})()'''
            r = js(cod); er = "rularea a fost publicată din nou între timp"
            self.assertEqual(r, [["ok", ["z?r=7-B"]], ["ok", ["z?r=7-B", "z?r=7-B-T"]], [er, ["z?r=7-B", "z?r=7-B-T"]], ["ok", ["z?r=6-A"]], ["ok", ["z?r=6-A", "z?r=6-A-T"]], ["ok", ["z?r=aladin1-A"]]], f)

    def test_seria_orara_a_paginilor(self):
        """bucla fiecărei pagini, scoasă din fișier și rulată pe o rulare cumulată"""
        pint = [[0, k] for k in range(1, 6)]
        for f in ("meteograme.html", "meteograma.html"):
            s, F = self.functia(f); self.assertIn("pint=peInterval(meta,S)", s)
            bucla = re.search(r"const k=pint\.findIndex.*?\n\s*H\.precipitation\.push\([^\n]*?\);", s, re.S).group(0)
            cod = F + "const meta={pint:%s,derived:[]},S={prectot:%s},H={precipitation:[]};const pint=peInterval(meta,S);for(let hh=1;hh<=5;hh++){%s}console.log(JSON.stringify(H.precipitation.map(x=>+x.toFixed(3))))" % (json.dumps(pint), json.dumps(CUM), bucla)
            self.assertEqual(js(cod), ORA, f); vechi = js(cod.replace("pint=peInterval(meta,S);for", "pint=meta.pint;for")); self.assertEqual(vechi, [round(c / k, 3) for k, c in enumerate(CUM, 1)])   # greșeala veche
        s, F = self.functia("aplicatie/index.html"); self.assertIn("pint=peInterval(meta,S);", s)
        bucla = re.search(r"for\(let n=0;n<nh;n\+\+\)\{const \[a,b\]=pint\[n\];const pr=.*?put\(\"S\",r0\+hh\*3600,sn\)\}\}", s, re.S).group(0)
        cod = F + "const meta={pint:%s,derived:[]},S={prectot:%s},nh=5,r0=0,o={},put=(k,t,v)=>{if(k=='P')o[t/3600]=+v.toFixed(3)};const pint=peInterval(meta,S);%s;console.log(JSON.stringify(o))" % (json.dumps(pint), json.dumps(CUM), bucla)
        self.assertEqual(js(cod), {str(k): x for k, x in enumerate(ORA, 1)}); self.assertEqual(js(cod.replace("pint=peInterval(meta,S);", "pint=meta.pint;")), {str(k): round(CUM[-1] / 5, 3) for k in range(1, 6)})


def camp(v, h=3, w=4):
    """codarea paginilor pentru un câmp constant"""
    n = h * w; return {"d": base64.b64encode(gzip.compress(bytes(2 * n))).decode(), "k0": int(round(v / .02)), "st": .02}


cumul = lambda n, p=1: [[0, h] for h in range(p, n + 1, p)]                # (0,1], (0,2] …
ore = lambda a, b: [[h - 1, h] for h in range(a, b + 1)]


class Evaluare(unittest.TestCase):
    def reten(self, *etape):
        """rulări succesive ale capturii ALARO, cu același dosar; etapă: dict(fmt, pint, P, raw=intervalele ANM, lipsa=orele care nu se pot citi, upd).
           Întoarce, după fiecare etapă, {seria: {ora: ploaia}} și temperatura oficială"""
        t = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=6); run = t.strftime("%Y%m%d%H"); out = []; self.cereri = []
        G = {"w": 4, "h": 3, "lon0": 20.0, "lat0": 43.0, "dlon": 1.0, "dlat": 1.0}
        with tempfile.TemporaryDirectory() as d:
            for q in etape:
                hh = [b for _, b in q["pint"]]; meta = {"hours": hh, "pint": q["pint"], "grid": G, "format": q["fmt"], "updated": q.get("upd", "2026-12-24T10:00:00Z"), **({"rev": q["rev"]} if "rev" in q else {}), **({"pint_raw": q["raw"]} if "raw" in q else {})}
                F = {"runs.js": "x=" + json.dumps([{"run": run, "h1": hh[-1]}]), run + "/meta.js": "x=" + json.dumps(meta)}
                for h, p, (a, b) in zip(hh, q["P"], q.get("pfis", q["pint"])):
                    F["%s/h%02d.js" % (run, h)] = "window.M=window.M||{};window.M[%d]=" % h + json.dumps({**({"rev": q.get("revfis", q["rev"])} if "rev" in q else {}), "f": {"t2m": camp(280), "u10": camp(2), "v10": camp(0), "prectot": dict(camp(p), p1=a, p2=b)}}) + ";"

                def http(u, **k):
                    n = u.split("/data/")[1].split("?")[0]; self.cereri.append(n)
                    if n not in F or "/h" in n and int(n[-5:-3]) in q.get("lipsa", ()):
                        raise OSError("lipsă")
                    return F[n].encode()
                with mock.patch.object(e, "ED", d), mock.patch.object(e, "http", http), mock.patch.object(e, "MODELS", (("ALARO", "harti-meteo"),)), mock.patch.object(e, "field", lambda f, h, w: np.full((h, w), f["k0"] * f["st"])):
                    for f in (e.capture_models, e.capture_alaro_orar):     # aici în același dosar, ca să se compare seriile; în main() proba are dosarul ei
                        f(["a", "b"], np.array([21.0, 22.0]), np.array([44.0, 44.0]), 9e18)
                r = {}
                for f in sorted(os.listdir(d)):
                    if f.startswith("p_"):
                        x = e.citeste(os.path.join(d, f))
                        for l, p, w in zip(x["lead"].tolist(), x["P"][:, 0].tolist(), x["T"][:, 0].tolist()):
                            y = r.setdefault(f.split("_")[2], {}); self.assertNotIn(l, y, "același termen de două ori în serie")
                            y[l] = None if np.isnan(p) else round(p, 2); self.assertEqual(None if np.isnan(w) else round(w, 1), 6.8 if f.split("_")[2] == "ALARO" else None)
                out.append(r)
        return out

    @staticmethod
    def main(pint, P):
        """regula oficială din main (81cbe93), pe pagina de formatul 6: orice interval de o oră"""
        return {b: p if b - a == 1 else None for (a, b), p in zip(pint, P)}

    def test_oficialul_ramane_ca_in_main(self):
        """auditul, runda 1: eligibilitatea vine din intervalele ANM, la ambele formate"""
        autentic = ore(6, 10); mixt = [[0, 1], [1, 2], [2, 3], [3, 6], [6, 12]]
        for ce, raw, P6, pub, P7 in (("oră de oră de la început", ore(1, 5), ORA, ore(1, 5), ORA), ("ca rularea 09.12.2026: (5,6], (6,7] …", autentic, [.2, .4, .6, .2, .4], autentic, [.2, .4, .6, .2, .4]),
                                     ("cumul orar", cumul(5), CUM, ore(1, 5), ORA), ("cumul la 3 ore", cumul(9, 3), [.6, .6, 3], [[0, 3], [3, 6], [6, 9]], [.6, 0, 2.4]), ("cumul la 6 ore", cumul(12, 6), [.6, 3], [[0, 6], [6, 12]], [.6, 2.4]),
                                     ("pași micști", mixt, [.2, .1, .3, 3, 4], mixt, [.2, .1, .3, 3, 4]), ("cumul, apoi 3 ore", [[0, 1], [0, 2], [2, 5]], [.2, .6, 3], [[0, 1], [1, 2], [2, 5]], [.2, .4, 3])):
            asteptat = self.main(raw, P6)
            self.assertEqual(self.reten(dict(fmt=6, pint=raw, P=P6))[0]["ALARO"], asteptat, ce); self.assertEqual(self.reten(dict(fmt=7, pint=pub, raw=raw, P=P7))[0]["ALARO"], asteptat, ce)
        self.assertEqual(self.reten(dict(fmt=7, pint=ore(1, 5), P=ORA))[0]["ALARO"], {1: .2, 2: None, 3: None, 4: None, 5: None})                       # format 7 fără pint_raw: numai ora sigură

    def test_seriile_de_proba_dupa_provenienta(self):
        r = self.reten(dict(fmt=6, pint=cumul(5), P=CUM))[0]; self.assertEqual(r[e.ALARO_ORAR6], dict(enumerate(ORA, 1))); self.assertNotIn(e.ALARO_ORAR, r)
        r = self.reten(dict(fmt=7, pint=ore(1, 5), raw=cumul(5), P=ORA))[0]; self.assertEqual(r[e.ALARO_ORAR], dict(enumerate(ORA, 1))); self.assertNotIn(e.ALARO_ORAR6, r)
        self.assertEqual(self.reten(dict(fmt=6, pint=ore(6, 8), P=[.2, .4, .6]))[0][e.ALARO_ORAR], {6: .2, 7: .4, 8: .6}); self.assertEqual(set(self.reten(dict(fmt=6, pint=cumul(12, 6), P=[.6, 3]))[0]), {"ALARO"})

    def test_termen_reluat_dupa_o_citire_esuata(self):
        """auditul, runda 1: +2 h sosește când +1 h nu se poate reciti; la a treia rulare se recuperează, iar oficialul nu se schimbă"""
        a = dict(fmt=6, pint=cumul(2), P=[.2, 1.2]); r = self.reten(dict(a, lipsa={2}), dict(a, lipsa={1}), a, a)
        self.assertEqual([x[e.ALARO_ORAR6] for x in r], [{1: .2}, {1: .2}, {1: .2, 2: 1.0}, {1: .2, 2: 1.0}]); self.assertEqual([x["ALARO"] for x in r], [{1: .2}, {1: .2, 2: None}, {1: .2, 2: None}, {1: .2, 2: None}])
        n = len(self.cereri); self.assertEqual(self.cereri[n - 2:], ["runs.js", self.cereri[-1]]); self.assertTrue(self.cereri[-1].endswith("meta.js"))                 # totul reținut: nu mai citește ore
        lung = dict(fmt=6, pint=cumul(5), P=CUM); r = self.reten(dict(lung, lipsa={3}), dict(lung, lipsa={3}), lung); self.assertEqual(r[0][e.ALARO_ORAR6], {1: .2, 2: 0, 5: .6}); self.assertEqual(r[2][e.ALARO_ORAR6], dict(enumerate(ORA, 1)))

    def test_aceeasi_rulare_trece_intre_formate(self):
        """6 → 7 → 6: oficialul rămâne cel din main, seriile de probă nu se amestecă, niciun termen nu apare de două ori"""
        f6 = dict(fmt=6, pint=cumul(5), P=CUM); f7 = dict(fmt=7, pint=ore(1, 5), raw=cumul(5), P=[2 * x for x in ORA], upd="2026-12-24T12:00:00Z")          # valori dublate, ca să se vadă sursa
        for A in ((f6, f7, f6), (f7, f6, f7), (dict(f6, lipsa={3, 4, 5}), f7, f6)):
            r = self.reten(*A)[-1]; self.assertEqual(r[e.ALARO_ORAR6], dict(enumerate(ORA, 1))); self.assertEqual(r[e.ALARO_ORAR], {h: round(2 * x, 2) for h, x in enumerate(ORA, 1)}); self.assertEqual({h: x is None for h, x in r["ALARO"].items()}, {1: False, 2: True, 3: True, 4: True, 5: True})

    def test_fisiere_din_alta_publicare(self):
        """meta nou, ore vechi din cache: seria de probă nu le ia; le reia după ce se împrospătează"""
        f7 = dict(fmt=7, pint=ore(1, 5), raw=cumul(5), P=ORA); r = self.reten(dict(f7, P=CUM, pfis=cumul(5)), f7); self.assertEqual(r[0].get(e.ALARO_ORAR), {1: .2}); self.assertEqual(r[1][e.ALARO_ORAR], dict(enumerate(ORA, 1)))

    def test_oficialul_refuza_fisierele_altei_publicari(self):
        """auditul, runda 2: meta nou cu ore vechi și invers, la captura oficială: termenul nu se reține și nu se marchează; după împrospătare vine valoarea bună"""
        o, c = ore(6, 8), [[0, 6], [0, 7], [0, 8]]; f7 = dict(fmt=7, pint=o, raw=o, P=[.2, .4, .6]); bun = {6: .2, 7: .4, 8: .6}
        r = self.reten(dict(f7, P=[6, 7, 8], pfis=c), f7); self.assertEqual([x.get("ALARO") for x in r], [None, bun]); self.assertEqual([x.get(e.ALARO_ORAR) for x in r], [None, bun])
        f6 = dict(fmt=6, pint=c, P=[6, 7, 8]); r = self.reten(dict(f6, P=[.2, .4, .6], pfis=o), f6); self.assertEqual([x.get("ALARO") for x in r], [None, {6: None, 7: None, 8: None}])
        a = dict(f7, rev="7-B"); r = self.reten(dict(a, P=[6, 7, 8], revfis="7-A"), dict(a, lipsa={7}), a); self.assertEqual([x.get("ALARO") for x in r], [None, {6: .2}, bun])      # aceleași intervale: numai rev le deosebește
        r = self.reten(dict(f7, rev="7-B", revfis=None), dict(f7, rev="7-B")); self.assertEqual([x.get("ALARO") for x in r], [None, bun])                                           # fișier fără rev sub un meta cu rev

    def test_proba_nu_atinge_evaluarea_oficiala(self):
        """auditul, runda 2: main() cu și fără probă dă aceleași fișiere oficiale; proba pornește după scrierea lor, în dosarul ei, și nu dă ponderi la a cincea zi"""
        acum = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); t = acum - timedelta(hours=8); ids = ["a", "b"]; rez = {}; ordine = []
        zile = {(acum - timedelta(days=d)).strftime("%Y-%m-%d"): {"modele|%s|P|1–6 h" % m: [1000, 10.0, s, 50.0, 0, 0, 0, 1000, 0, 0, 0, 1000] for m, s in (("ALARO", 40.0), ("ICON", 20.0))} for d in range(2, 6)}

        def prinde(nume, val):
            def f(*a):
                ordine.append(nume)
                if nume:
                    e.save_pending("modele", nume, t.strftime("%Y%m%d%H") + "_001", ids, [e.ep_h(t) + 1], [1], {"P": np.array([[val, val]])}, [1])
            return f
        for caz in ("fara", "cu", "eroare"):
            ordine.clear()
            with tempfile.TemporaryDirectory() as d:
                E, O, P = (os.path.join(d, x) for x in ("evaluare", "pagina", "evaluare_proba")); os.makedirs(E); e.save_json(os.path.join(E, "zile.json"), zile)

                def orar(*a):
                    self.assertTrue(os.path.exists(os.path.join(O, "ponderi.js"))); self.assertEqual(e.ED, P); prinde(e.ALARO_ORAR, .4)()
                    if caz == "eroare":
                        raise RuntimeError("probă")
                with mock.patch.multiple(e, ED=E, OUTE=O, STORE=os.path.join(d, "a.json"), stations=lambda: (ids, np.zeros(2), np.zeros(2), ids), obs_value=lambda s, tt, v: .2 if v == "P" else None, repara=lambda a, b: (a, b), copie_lim=lambda: 0,
                                         capture_radar=prinde("", 0), capture_drumuri=prinde("", 0), capture_openmeteo=prinde("ICON", .1), capture_models=prinde("ALARO", .3), capture_raw=prinde("", 0), capture_imgw=prinde("", 0),
                                         capture_alaro_orar=orar, **({"proba_alaro": lambda *a: None} if caz == "fara" else {})):
                    e.save_json(e.STORE, {i: {"x": 1} for i in ids}); e.main(); self.assertEqual(e.ED, E)
                    rez[caz] = {n: re.sub(r'"updated": "[^"]*"', "", open(os.path.join(x, n), encoding="utf-8").read()) for x in (E, O) for n in os.listdir(x) if n.endswith((".json", ".js"))}
                    rez[caz]["fisiere"] = sorted(os.listdir(E))
                    if caz == "cu":
                        self.assertIn(e.ALARO_ORAR, open(os.path.join(P, "zile.json"), encoding="utf-8").read()); self.assertEqual(ordine[-1], e.ALARO_ORAR)
        self.assertEqual(rez["fara"], rez["cu"]); self.assertEqual(rez["fara"], rez["eroare"]); self.assertNotIn("ALARO orar", json.dumps(rez["cu"], ensure_ascii=False)); self.assertIn("ALARO", rez["cu"]["zile.json"])
        z4 = {k: v for k, v in list(zile.items())}; self.assertEqual(e.weights(z4)["var"], {})

    def test_nu_intra_in_ponderi_si_clasament(self):
        self.assertNotIn(e.ALARO_ORAR, e.ALL_MODELS); z = {}
        for d in range(1, 9):
            z["2026-12-%02d" % (d + 10)] = {"modele|%s|P|1–6 h" % m: [1000, 10.0, s, 50.0, 0, 0, 0, 1000, 0, 0, 0, 1000] for m, s in (("ALARO", 40.0), ("ICON", 20.0), (e.ALARO_ORAR, 1.0), (e.ALARO_ORAR6, 1.0))}
        with mock.patch.object(e, "datetime", type("C", (datetime,), {"now": classmethod(lambda c, tz=None: datetime(2026, 12, 20, tzinfo=timezone.utc))})):
            self.assertEqual(set(e.weights(z)["var"]["P"]), {"ALARO", "ICON"}); self.assertNotIn(e.ALARO_ORAR, json.dumps(e.ranking(z, {}), ensure_ascii=False))


class Radar(unittest.TestCase):
    def test_intensitatea_orei(self):
        import radar_galati as r
        baza = datetime(2026, 12, 24, tzinfo=timezone.utc); g = {"w": 4, "h": 3}
        for pint, P, asteptat in (([[0, k] for k in range(1, 6)], CUM, ORA), ([[k - 1, k] for k in range(1, 6)], ORA, ORA), ([[0, 1], [1, 2], [2, 5]], [.2, .1, 3], [.2, .1, 1, 1, 1])):
            hh = [b for _, b in pint]; k = (1, "x", "data"); text = {("x/h%02d.js" % h): "w=window.M||{};window.M[%d]=" % h + json.dumps({"f": {"prectot": camp(p)}}) + ";" for h, p in zip(hh, P)}      # fără p1/p2: pagini foarte vechi
            with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "CACHE", d), mock.patch.dict(r._SMR, {k: {"meta": {"pint": pint, "hours": hh, "grid": g}, "base": baza, "h": {}, "fj": 0, "fi": 0}}), \
                    mock.patch.object(r, "_sm_text", lambda mi, rel, sub="data", ver="": text[rel]), mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i: np.asarray(a)):
                self.assertEqual([round(float(r.sm_rate(k, baza + timedelta(hours=h, minutes=30)).mean()), 2) for h in range(5)], asteptat); self.assertIsNone(r.sm_rate(k, baza + timedelta(hours=5)))
                self.assertTrue(os.listdir(d) and all("_ora_f0_0" in x for x in os.listdir(d)))
                for f in os.listdir(d):                                        # numele noi sunt recunoscute la curățare
                    self.assertTrue(re.match(r"nwp_([A-Za-z]+)_(\d{10})_h\d{3}(?:_\w+)?\.npy$", f.replace("_x_", "_2026122400_")))

    def cazuri(self, extra=None):
        """rulări de probă pentru drumuri.py și instabilitate.py: cumul, ore, pași mixți → ploaia fiecărei ore"""
        import radar_galati as r
        baza = datetime(2026, 12, 24, tzinfo=timezone.utc); g = {"w": 4, "h": 3, "lat0": 43, "lon0": 20, "dlat": 1, "dlon": 1}
        for pint, P, x in (([[0, n] for n in range(1, 6)], CUM, ORA), ([[n - 1, n] for n in range(1, 6)], ORA, ORA), ([[0, 1], [1, 2], [2, 5]], [.2, .1, 3], [.2, .1, None, None, 1])):
            hh = [b for _, b in pint]; Z = [p / 2 for p in P]                    # ninsoarea: jumătate din cantitate
            text = {("2026122400/h%02d.js" % h): "w=window.M||{};window.M[%d]=" % h + json.dumps({"f": {"prectot": dict(camp(p), p1=q[0], p2=q[1]), "lssnow": dict(camp(z), p1=q[0], p2=q[1])}}) + ";" for h, p, z, q in zip(hh, P, Z, pint)}
            for calc in ([], ["lssnow"]):
                k = (1, "2026122400", "data"); meta = {"pint": pint, "hours": hh, "grid": g, "derived": calc, **(extra or {})}
                with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "CACHE", d), mock.patch.dict(r._SMR, {k: {"meta": meta, "base": baza, "h": {}, "fj": 0, "fi": 0}}), \
                        mock.patch.object(r, "_sm_text", lambda mi, rel, sub="data", ver="": text[rel]), mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i, **q: np.asarray(a)):
                    yield r, k, meta, baza, x, d

    def test_drumuri(self):
        import drumuri as dr
        for r, k, meta, baza, x, d in self.cazuri():
            for _ in "12":                                                      # a doua oară din fișierele păstrate
                dr._MF.clear()
                for h in meta["hours"]:
                    self.assertAlmostEqual(float(dr.mfield(k, h, "prectot").mean()), x[h - 1], 2); self.assertAlmostEqual(float(dr.mfield(k, h, "lssnow").mean()), x[h - 1] / 2, delta=.011)      # pasul de împachetare: 0,02
        dr._MF.clear()

    def test_instabilitate(self):
        import instabilitate as ins
        for r, k, meta, baza, x, d in self.cazuri():
            with mock.patch.object(ins, "meta_of", lambda *a: meta), mock.patch.object(ins, "dec", lambda f, h, w: np.full((h, w), f["k0"] * f["st"])):
                for h in meta["hours"]:
                    self.assertAlmostEqual(float(ins.precip_hour(*k, baza + timedelta(hours=h), baza).mean()), x[h - 1], 2)
                self.assertIsNone(ins.precip_hour(*k, baza + timedelta(hours=9), baza))

    def etape(self, *E):
        """aceeași rulare publicată succesiv; discul rămâne, memoria se golește ca la un proces nou. E: (format, updated, pint, ploaia, ninsoarea[, pint din fișiere])"""
        import drumuri as dr, instabilitate as ins, radar_galati as r
        baza = datetime(2026, 12, 24, tzinfo=timezone.utc); g = {"w": 4, "h": 3, "lat0": 43, "lon0": 20, "dlat": 1, "dlon": 1}; k = (1, "2026122400", "data"); out = []
        with tempfile.TemporaryDirectory() as d:
            for h in (1, 2):                                                    # câmpurile codului din main: cumulul împărțit
                np.save(os.path.join(d, "nwp_ALARO_2026122400_h%03d.npy" % h), np.full((r.PH, r.PW), 99, np.float16))
                for n in ("prectot", "lssnow"):
                    np.save(os.path.join(d, "nwpd_ALARO_2026122400_h%03d_%s.npy" % (h, n)), np.full((3, 4), 99, np.float16))
            for fmt, upd, pint, P, Z, *fis in E:
                text = {"2026122400/h%02d.js" % q[1]: "w=window.M||{};window.M[1]=" + json.dumps({"f": {"prectot": dict(camp(p), p1=f[0], p2=f[1]), "lssnow": dict(camp(z), p1=f[0], p2=f[1])}}) + ";" for q, p, z, f in zip(pint, P, Z, (fis or [pint])[0])}
                meta = {"pint": pint, "hours": [q[1] for q in pint], "grid": g, "derived": ["lssnow"], "format": fmt, "updated": upd}; dr._MF.clear(); rez = []
                with mock.patch.object(r, "CACHE", d), mock.patch.dict(r._SMR, {k: {"meta": meta, "base": baza, "h": {}, "fj": 0, "fi": 0}}), mock.patch.object(r, "_sm_text", lambda mi, rel, sub="data", ver="": text[rel]), \
                        mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i, **q: np.asarray(a)), mock.patch.object(ins, "meta_of", lambda *a: meta), mock.patch.object(ins, "dec", lambda f, h, w: np.full((h, w), f["k0"] * f["st"])):
                    for f in (lambda: r.sm_rate(k, baza + timedelta(hours=1.5)), lambda: dr.mfield(k, 2, "prectot"), lambda: dr.mfield(k, 2, "lssnow"), lambda: ins.precip_hour(*k, baza + timedelta(hours=2), baza)):
                        try:
                            x = f(); rez.append(None if x is None else round(float(np.mean(x)), 2))
                        except ValueError as er:
                            self.assertIn("meta.js", str(er)); rez.append(None)
                out.append(rez)
        dr._MF.clear(); return out

    def test_aceeasi_rulare_republicata(self):
        """auditul, runda 1: 6 → 7 → 6 și aceeași versiune cu date noi, cu discul păstrat; exemplul lui: 10 → 14 mm, apoi intervale 10 și 0"""
        A = (6, "2026-12-24T10:00:00Z", [[0, 1], [0, 2]], [10, 14], [5, 7]); B = (7, "2026-12-24T12:00:00Z", [[0, 1], [1, 2]], [10, 0], [5, 0]); C = (7, "2026-12-24T13:00:00Z", [[0, 1], [1, 2]], [10, 1], [5, 1])
        cald = {"A": [4, 4, 2, 4], "B": [0, 0, 0, 0], "C": [1, 1, 1, 1]}
        for sir in ("AB", "BA", "ABA", "BAB", "ABCBA", "AABBA"):
            self.assertEqual(self.etape(*({"A": A, "B": B, "C": C}[x] for x in sir)), [cald[x] for x in sir], sir)

    def test_meta_si_ore_din_publicari_diferite(self):
        """meta nou cu ore vechi (sau invers): fără valoare și fără să se păstreze pe disc; după împrospătare, valoarea bună"""
        c, o = [[0, 1], [0, 2]], [[0, 1], [1, 2]]
        for M, bun in (((7, "2026-12-24T12:00:00Z", o, [10, 14], [5, 7], c), (7, "2026-12-24T12:00:00Z", o, [10, 0], [5, 0])), ((6, "2026-12-24T10:00:00Z", c, [10, 0], [5, 0], o), (6, "2026-12-24T10:00:00Z", c, [10, 14], [5, 7]))):
            r = self.etape(M, bun); self.assertEqual(r[0], [None] * 4); self.assertEqual(r[1], [0, 0, 0, 0] if bun[0] == 7 else [4, 4, 2, 4])

    def test_memoria_urmareste_publicarea(self):
        """auditul, runda 2: aceeași rulare republicată în timpul procesului: meta și câmpurile se iau din nou"""
        import drumuri as dr, instabilitate as ins, radar_galati as r
        baza = datetime(2026, 12, 24, tzinfo=timezone.utc); g = {"w": 4, "h": 3, "lat0": 43, "lon0": 20, "dlat": 1, "dlon": 1}; k = (1, "2026122400", "data"); cer = []; out = []
        S = {6: ([[0, h] for h in range(1, 9)], [10] + [14] * 7), 7: ([[h - 1, h] for h in range(1, 9)], [10] + [0] * 7)}; stare = [6]

        def text(mi, rel, sub="data", ver=""):
            cer.append(rel + ver); f = stare[0]; u = "2026-12-24T1%d:00:00Z" % f; pint, P = S[f]
            if sub != "data":
                raise OSError("lipsă")
            if rel == "runs.js":
                return "x=" + json.dumps([{"run": "2026122400", "updated": u, "h0": 1, "h1": 8}])
            if rel.endswith("meta.js"):
                return "x=" + json.dumps({"pint": pint, "hours": list(range(1, 9)), "grid": g, "format": f, "updated": u, "rev": "r%d" % f, "derived": []})
            h = int(rel[-5:-3]); return "w=window.M||{};window.M[1]=" + json.dumps({"rev": "r%d" % f, "f": {"prectot": dict(camp(P[h - 1]), p1=pint[h - 1][0], p2=h)}}) + ";"
        with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "CACHE", d), mock.patch.dict(r._SMR, clear=True), mock.patch.dict(ins._META, clear=True), mock.patch.dict(ins._UPD, clear=True), mock.patch.object(r, "_sm_text", text), \
                mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i, **q: np.asarray(a)), mock.patch.object(ins, "dec", lambda f, h, w: np.full((h, w), f["k0"] * f["st"])):
            dr._MF.clear()
            for f in (6, 7, 6):
                stare[0] = f; r.sm_runs(1, baza + timedelta(hours=1)); ins.runs_for(1, baza + timedelta(hours=1), baza + timedelta(hours=6))
                out.append([round(float(np.mean(x)), 2) for x in (r.sm_rate(k, baza + timedelta(hours=1.5)), dr.mfield(k, 2, "prectot"), ins.precip_hour(*k, baza + timedelta(hours=2), baza))])
        dr._MF.clear(); self.assertEqual(out, [[4] * 3, [0] * 3, [4] * 3]); self.assertTrue(all("?r=" in c for c in cer if "runs.js" not in c), cer)

    def test_celelalte_modele_pastreaza_numele(self):
        import radar_galati as r
        self.assertEqual([r.sm_set(mi, {"format": 7, "updated": "2026-12-24T10:00:00Z"}) for mi in range(4)], ["", "_ora_f7_20261224100000", "", ""])


if __name__ == "__main__":
    unittest.main()
