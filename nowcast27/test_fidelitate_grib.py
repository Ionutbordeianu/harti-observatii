import os, sys, tempfile, unittest
import eccodes as ec, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import fidelitate_grib as f
def mesaj(v, t=(0, 1), lat=(41., 50.), lon=(22., 34.), nume="tp", zi=20270110):
    i = ec.codes_grib_new_from_samples("regular_ll_sfc_grib2"); n = v.shape
    for k, x in (("Ni", n[1]), ("Nj", n[0]), ("latitudeOfFirstGridPointInDegrees", lat[1]), ("latitudeOfLastGridPointInDegrees", lat[0]), ("longitudeOfFirstGridPointInDegrees", lon[0]), ("longitudeOfLastGridPointInDegrees", lon[1]), ("iDirectionIncrementInDegrees", (lon[1] - lon[0]) / (n[1] - 1)), ("jDirectionIncrementInDegrees", (lat[1] - lat[0]) / (n[0] - 1)), ("dataDate", zi), ("dataTime", 0)): ec.codes_set(i, k, x)
    if nume == "tp": ec.codes_set(i, "productDefinitionTemplateNumber", 8); ec.codes_set(i, "shortName", "tp"); ec.codes_set(i, "stepType", "accum"); ec.codes_set(i, "startStep", t[0]); ec.codes_set(i, "endStep", t[1])
    else: ec.codes_set(i, "shortName", nume); ec.codes_set(i, "endStep", t[1])
    ec.codes_set(i, "bitsPerValue", 16); ec.codes_set_values(i, v.ravel().astype(float)); b = ec.codes_get_message(i); ec.codes_release(i); return b
class T(unittest.TestCase):
    def r(s, *b): p = tempfile.mktemp(); open(p, "wb").write(b"".join(b)); return f.raport([p])
    def c(s, x): return np.full((91, 121), float(x))
    def test_bun(s): r = s.r(*[mesaj(s.c(k), (0, k)) for k in (1, 2, 3)]); s.assertEqual((r["mesaje"], r["probleme"], r["rulari"], r["acoperire 400 km"]), (3, [], ["20270110 0000"], 1.0)); s.assertEqual([v["fel"] for v in r["marimi"].values()], ["cumul de la începutul rulării"])
    def test_pe_ora(s): r = s.r(*[mesaj(s.c(1), (k - 1, k)) for k in (1, 2, 3)]); s.assertEqual([v["fel"] for v in r["marimi"].values()], ["pe intervale"]); s.assertEqual(r["probleme"], [])
    def test_domeniu_mic(s): r = s.r(mesaj(s.c(1), lat=(29., 36.), lon=(30., 38.))); s.assertEqual(r["acoperire Galați 100 km"], 0); s.assertIn("nu acoperă tot cercul de 400 km", r["probleme"])
    def test_cumul_care_scade(s): s.assertTrue(any("scade" in p for p in s.r(mesaj(s.c(5), (0, 1)), mesaj(s.c(3), (0, 2)))["probleme"]))
    def test_taiat_si_rulari(s): b = mesaj(s.c(1)); r = s.r(b, mesaj(s.c(1), zi=20270111), b[:-9]); s.assertEqual(r["stricate"], 1); s.assertIn("mai multe rulări amestecate", r["probleme"])
    def test_unitati(s): s.assertTrue(any("limitelor" in p for p in s.r(mesaj(s.c(20), nume="2t"))["probleme"]))
    def test_gol(s): s.assertEqual(s.r(b"nimic")["probleme"], ["niciun mesaj GRIB"])
if __name__ == "__main__": unittest.main()
