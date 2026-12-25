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


class Evaluare(unittest.TestCase):
    def reten(self, pint, P, fmt, taie=None):
        """rulează capturarea ALARO pe o pagină falsă; întoarce {numele: {ora: ploaia}}"""
        t = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=6); run = t.strftime("%Y%m%d%H"); hh = [b for _, b in pint]
        G = {"w": 4, "h": 3, "lon0": 20.0, "lat0": 43.0, "dlon": 1.0, "dlat": 1.0}
        F = {"runs.js": "x=" + json.dumps([{"run": run, "h1": hh[-1]}]), run + "/meta.js": "x=" + json.dumps({"hours": hh, "pint": pint, "grid": G, "format": fmt})}
        for h, p in zip(hh, P):
            F["%s/h%02d.js" % (run, h)] = "window.M=window.M||{};window.M[%d]=" % h + json.dumps({"f": {"t2m": camp(280), "u10": camp(2), "v10": camp(0), "prectot": camp(p)}}) + ";"
        def http(u, **k):
            n = u.split("/data/")[1].split("?")[0]
            if n not in F or (taie and "/h" in n and int(n[-5:-3]) > taie[0]):
                raise OSError("lipsă")
            return F[n].encode()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(e, "ED", d), mock.patch.object(e, "http", http), mock.patch.object(e, "MODELS", (("ALARO", "harti-meteo"),)), mock.patch.object(e, "field", lambda f, h, w: np.full((h, w), f["k0"] * f["st"])):
            for _ in range(2):
                e.capture_models(["a", "b"], np.array([21.0, 22.0]), np.array([44.0, 44.0]), 9e18)
                if taie:
                    taie[0] = 999
            out = {}
            for f in sorted(os.listdir(d)):
                if f.startswith("p_"):
                    x = e.citeste(os.path.join(d, f))
                    for l, p, w in zip(x["lead"].tolist(), x["P"][:, 0].tolist(), x["T"][:, 0].tolist()):
                        out.setdefault(f.split("_")[2], {})[l] = (None if np.isnan(p) else round(p, 2), None if np.isnan(w) else round(w, 1))
            return out

    def test_oficialul_ramane_iar_ploaia_orara_e_in_proba(self):
        for fmt, pint, P in ((6, [[0, k] for k in range(1, 6)], CUM), (7, [[k - 1, k] for k in range(1, 6)], ORA)):
            r = self.reten(pint, P, fmt); self.assertEqual({h: x[0] for h, x in r["ALARO"].items()}, {1: .2, 2: None, 3: None, 4: None, 5: None}, fmt); self.assertEqual({x[1] for x in r["ALARO"].values()}, {6.8})
            self.assertEqual({h: x[0] for h, x in r[e.ALARO_ORAR].items()}, dict(enumerate(ORA, 1)), fmt); self.assertEqual({x[1] for x in r[e.ALARO_ORAR].values()}, {None})
        r = self.reten([[0, 1], [1, 2], [2, 3], [3, 6]], [.2, .1, .3, 3], 6); self.assertEqual({h: x[0] for h, x in r["ALARO"].items()}, {1: .2, 2: .1, 3: .3, 6: None})              # paginile vechi: ca azi

    def test_captura_intrerupta(self):
        r = self.reten([[0, k] for k in range(1, 6)], CUM, 6, taie=[2]); self.assertEqual({h: x[0] for h, x in r[e.ALARO_ORAR].items()}, dict(enumerate(ORA, 1)))

    def test_nu_intra_in_ponderi_si_clasament(self):
        self.assertNotIn(e.ALARO_ORAR, e.ALL_MODELS); z = {}
        for d in range(1, 9):
            z["2026-12-%02d" % (d + 10)] = {"modele|%s|P|1–6 h" % m: [1000, 10.0, s, 50.0, 0, 0, 0, 1000, 0, 0, 0, 1000] for m, s in (("ALARO", 40.0), ("ICON", 20.0), (e.ALARO_ORAR, 1.0))}
        with mock.patch.object(e, "datetime", type("C", (datetime,), {"now": classmethod(lambda c, tz=None: datetime(2026, 12, 20, tzinfo=timezone.utc))})):
            self.assertEqual(set(e.weights(z)["var"]["P"]), {"ALARO", "ICON"}); self.assertNotIn(e.ALARO_ORAR, json.dumps(e.ranking(z, {}), ensure_ascii=False))


class Radar(unittest.TestCase):
    def test_intensitatea_orei(self):
        import radar_galati as r
        baza = datetime(2026, 12, 24, tzinfo=timezone.utc); g = {"w": 4, "h": 3}
        for pint, P, asteptat in (([[0, k] for k in range(1, 6)], CUM, ORA), ([[k - 1, k] for k in range(1, 6)], ORA, ORA), ([[0, 1], [1, 2], [2, 5]], [.2, .1, 3], [.2, .1, 1, 1, 1])):
            hh = [b for _, b in pint]; k = (1, "x", "data"); text = {("x/h%02d.js" % h): "w=window.M||{};window.M[%d]=" % h + json.dumps({"f": {"prectot": camp(p)}}) + ";" for h, p in zip(hh, P)}
            with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "CACHE", d), mock.patch.dict(r._SMR, {k: {"meta": {"pint": pint, "hours": hh, "grid": g}, "base": baza, "h": {}, "fj": 0, "fi": 0}}), \
                    mock.patch.object(r, "_sm_text", lambda mi, rel, sub="data": text[rel]), mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i: np.asarray(a)):
                self.assertEqual([round(float(r.sm_rate(k, baza + timedelta(hours=h, minutes=30)).mean()), 2) for h in range(5)], asteptat); self.assertIsNone(r.sm_rate(k, baza + timedelta(hours=5)))
                self.assertEqual(any("_ora" in x for x in os.listdir(d)), pint[1][0] == 0)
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
                        mock.patch.object(r, "_sm_text", lambda mi, rel, sub="data": text[rel]), mock.patch.object(r, "_unpack_med", lambda x, h, w: np.zeros((h, w))), mock.patch.object(r, "bilinear", lambda a, j, i, **q: np.asarray(a)):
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

    def test_campurile_vechi_nu_se_mai_citesc(self):
        """aceeași rulare: codul vechi a păstrat pe disc cumulul împărțit; nici acum, nici după formatul 7 al paginii nu se refolosește"""
        import drumuri as dr
        for extra in (None, {"format": 7}):
            for r, k, meta, baza, x, d in self.cazuri(extra):
                if len(x) != len(meta["hours"]) or (extra is None and meta["pint"][1][0]):
                    continue
                for h in meta["hours"][1:]:
                    np.save(os.path.join(d, "nwp_ALARO_2026122400_h%03d.npy" % h), np.full((r.PH, r.PW), 99, np.float16)); np.save(os.path.join(d, "nwpd_ALARO_2026122400_h%03d_prectot.npy" % h), np.full((3, 4), 99, np.float16))
                dr._MF.clear()
                for h in meta["hours"][1:]:
                    self.assertAlmostEqual(float(r.sm_rate(k, baza + timedelta(hours=h - .5)).mean()), x[h - 1], 2); self.assertAlmostEqual(float(dr.mfield(k, h, "prectot").mean()), x[h - 1], 2)
        dr._MF.clear()


if __name__ == "__main__":
    unittest.main()
