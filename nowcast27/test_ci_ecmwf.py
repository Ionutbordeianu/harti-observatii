"""B47-12: ce trebuie respins. Mesaje GRIB2 adevărate, făcute cu ecCodes; serverul este simulat"""
import datetime as dt, io, json, os, sys, unittest, urllib.error
from unittest import mock
import eccodes as ec, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ci_ecmwf as c
R = dt.datetime(2026, 7, 1, tzinfo=c.UTC); T0 = "Wed, 01 Jul 2026 07:34:04 GMT"
def grib(par, niv, s=6, zi=20260701, **k):
    g = ec.codes_grib_new_from_samples("regular_ll_sfc_grib2" if niv == "sfc" else "regular_ll_pl_grib2")
    for a, b in {"Ni": 1440, "Nj": 721, "latitudeOfFirstGridPointInDegrees": 90, "longitudeOfFirstGridPointInDegrees": 180, "latitudeOfLastGridPointInDegrees": -90, "longitudeOfLastGridPointInDegrees": 179.75, "iDirectionIncrementInDegrees": .25, "jDirectionIncrementInDegrees": .25, "dataDate": zi, "dataTime": 0}.items(): ec.codes_set(g, a, b)
    ec.codes_set(g, "shortName", par)
    if niv != "sfc": ec.codes_set(g, "level", niv)
    ec.codes_set(g, "stepRange", "0-%d" % s if par == "tp" else str(s)); [ec.codes_set(g, a, b) for a, b in k.items()]
    ec.codes_set_values(g, np.tile(np.linspace(0, .02, 1440) if par == "tp" else np.full(1440, 280.), 721)); b = ec.codes_get_message(g); ec.codes_release(g); return b
class Rasp(io.BytesIO):
    def __init__(s, b, st, h): super().__init__(b); s.status, s.headers = st, h
class T(unittest.TestCase):
    def setUp(s):
        for n, v in (("SFC", {"tp": "m"}), ("PL", {"t": ("K", (850,))}), ("CERUTE", {"tp_sfc", "t_850"})): p = mock.patch.object(c, n, v); p.start(); s.addCleanup(p.stop)
        s.F = {B: s.fis([("tp", "sfc", grib("tp", "sfc")), ("t", 850, grib("t", 850))]) for B in c.OGLINZI}; s.H = {B: {} for B in c.OGLINZI}; s.cer = []; s.strica = lambda B, f, a, b, d, st, h: (d, st, h)
    def fis(s, X, gol=0):
        b, ix = b"", []
        for p, n, g in X: ix.append({"date": "20260701", "time": "0000", "step": "6", "levtype": "sfc" if n == "sfc" else "pl", "param": p, **({} if n == "sfc" else {"levelist": str(n)}), "_offset": len(b), "_length": len(g)}); b += g + b"\0" * gol
        return "\n".join(map(json.dumps, ix)).encode(), b
    def deschide(s, q, timeout=0):
        B = next(x for x in c.OGLINZI if q.full_url.startswith(x)); f = q.full_url.rsplit(".", 1)[1]; s.cer.append((B, f)); ix, g = s.F[B]; h = {"Last-Modified": T0, "ETag": B[8:12]}
        if f == "index": d, st, a, b = ix, 200, 0, 0
        else: a, b = (int(x) for x in q.get_header("Range")[6:].split("-")); d = g[a:b + 1]; st = 206; h["Content-Range"] = "bytes %d-%d/%d" % (a, b, len(g))
        d, st, h = s.strica(B, f, a, b, d, st, h); return Rasp(d, st, h)
    def ia(s): return c.fisier(R, 6, s.deschide, lambda x: None, ec)
    def test_bun(s): O, LL, m = s.ia(); s.assertEqual((m["lipsa"], m["respinse"], m["publicat"]), ([], [], "2026-07-01T07:34:04+00:00")); s.assertAlmostEqual(float(O["tp_sfc"].max()), 20 * (33.75 + 180) / 359.75, 1); s.assertTrue(18.25 <= LL[1][0] < LL[1][-1] <= 33.75 and LL[0][0] > LL[0][-1])
    def test_interval_gresit(s):
        """206 cu alt Content-Range decât cel cerut: se trece la altă oglindă, cu index cu tot"""
        def f(B, n, a, b, d, st, h): return (d, st, {**h, "Content-Range": "bytes %d-%d/999" % (a + 1, b + 1)}) if B == c.OGLINZI[0] and n == "grib2" else (d, st, h)
        s.strica = f; O, _, m = s.ia(); s.assertEqual(m["oglinda"], c.OGLINZI[1][8:40]); s.assertIn("Content-Range", m["incercari"][0]); s.assertEqual([x[1] for x in s.cer if x[0] == c.OGLINZI[1]], ["index", "grib2"])
    def test_200_in_loc_de_206(s): s.strica = lambda B, n, a, b, d, st, h: (d, 200, h); O, _, m = s.ia(); s.assertEqual((O, m["publicat"]), ({}, None)); s.assertEqual(m["lipsa"], ["t_850", "tp_sfc"])
    def test_oglinzi_diferite(s):
        """indexul nu descrie fișierul aceleiași oglinzi: respins; niciodată index de la una și GRIB de la alta"""
        s.F[c.OGLINZI[0]] = s.F[c.OGLINZI[0]][0], b"XX" + s.F[c.OGLINZI[0]][1]; O, _, m = s.ia(); s.assertIn("nu se potrivește", m["incercari"][0]); s.assertEqual((m["oglinda"], m["lipsa"]), (c.OGLINZI[1][8:40], []))
    def test_obiect_schimbat_intre_bucati(s):
        for B in c.OGLINZI: s.F[B] = s.fis([("tp", "sfc", grib("tp", "sfc")), ("t", 850, grib("t", 850))], gol=2_000_000)
        n = [0]
        def f(B, x, a, b, d, st, h):
            if x == "grib2" and B == c.OGLINZI[0]: n[0] += 1; h = {**h, "ETag": "v%d" % n[0]}
            return d, st, h
        s.strica = f; O, _, m = s.ia(); s.assertIn("alt obiect", m["incercari"][0]); s.assertEqual(m["bucati"], 2)
    def test_ora_este_maximul(s):
        for B in c.OGLINZI: s.F[B] = s.fis([("tp", "sfc", grib("tp", "sfc")), ("t", 850, grib("t", 850))], gol=2_000_000)
        s.strica = lambda B, x, a, b, d, st, h: (d, st, {**h, "Last-Modified": "Wed, 01 Jul 2026 09:00:00 GMT"} if x == "grib2" and a else h); s.assertEqual(s.ia()[2]["publicat"], "2026-07-01T09:00:00+00:00"); s.strica = lambda B, x, a, b, d, st, h: (d, st, {**h, "Last-Modified": "Wed, 01 Jul 2026 10:00:00 GMT"} if x == "index" else h); s.assertEqual(s.ia()[2]["publicat"], "2026-07-01T10:00:00+00:00")
    def test_ora_absenta_sau_nevalida(s):
        for v in (None, "ieri", ""): s.strica = lambda B, x, a, b, d, st, h, v=v: (d, st, {k: y for k, y in {**h, "Last-Modified": v}.items() if y is not None} if x == "grib2" else h); O, _, m = s.ia(); s.assertEqual((len(O), m["publicat"]), (2, None))
    def test_grib_gresit(s):
        for g, k in ((grib("t", 850, s=9), "termenul"), (grib("t", 700), "nivelul"), (grib("r", 850), "parametrul"), (grib("t", 850, zi=20260630), "rularea")):
            for B in c.OGLINZI: s.F[B] = s.fis([("tp", "sfc", grib("tp", "sfc")), ("t", 850, g)])
            O, _, m = s.ia(); s.assertEqual((set(O), m["lipsa"]), ({"tp_sfc"}, ["t_850"]), k); s.assertIn(k, m["respinse"][0])
    def test_unitati_si_cumul(s):
        for g, k in ((grib("tp", "sfc", stepRange="3-6"), "cumulul"),):
            for B in c.OGLINZI: s.F[B] = s.fis([("tp", "sfc", g), ("t", 850, grib("t", 850))])
            s.assertIn(k, s.ia()[2]["respinse"][0])
        c.SFC["tp"] = "kg m**-2"; s.assertIn("unitatea", s.ia()[2]["respinse"][0])
    def test_camp_lipsa(s):
        for B in c.OGLINZI: s.F[B] = s.fis([("tp", "sfc", grib("tp", "sfc"))])
        s.assertEqual(s.ia()[2]["lipsa"], ["t_850"])
    def test_index_strain(s): s.F[c.OGLINZI[0]] = s.F[c.OGLINZI[0]][0].replace(b'"6"', b'"9"'), s.F[c.OGLINZI[0]][1]; s.assertIn("altui termen", s.ia()[2]["incercari"][0])
if __name__ == "__main__": unittest.main()
