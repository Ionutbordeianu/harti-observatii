"""Fișier FĂCUT DE NOI: dovedește numai decodarea. Nu seamănă neapărat cu produsul real și nu spune nimic despre vreme"""
import io, os, sys, unittest
from unittest import mock
import h5py, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import irs, mtg
def fisier(**k):
    b = io.BytesIO(); ny, nx, nz = 40, 60, 12; la, lo = np.meshgrid(np.linspace(52, 38, ny), np.linspace(15, 42, nx), indexing="ij")
    with h5py.File(b, "w") as f:
        def v(n, x, ln, u, scala=None, umplere=None, **a):
            if scala: x = np.where(np.isfinite(x), np.round(np.nan_to_num(x) / scala), umplere).astype("i4" if umplere < -40000 else "i2")
            d = f.create_dataset(n, data=x); d.attrs["long_name"], d.attrs["units"] = ln, u
            if scala: d.attrs["scale_factor"], d.attrs["_FillValue"] = np.array([scala]), np.array([umplere], d.dtype)
            for a_, y in a.items(): d.attrs[a_] = y
        v("data/latitude", la, "Latitude of the field of view", "degrees_north"); v("data/longitude", lo, "Longitude of the field of view", "degrees_east"); v("data/p", np.linspace(1e5, 1e4, nz), "Pressure of the levels", "Pa"); T = np.broadcast_to(np.linspace(300, 220, nz)[:, None, None], (nz, ny, nx)).copy(); T[3, 20, 30] = np.nan
        v("data/ta", T, "Atmospheric temperature profile", "K", .01, -32768); v("data/hus", T * 0 + 5., "Water vapour mass mixing ratio profile", "g/kg", .001, -32768); v("data/ta_err", T * 0 + 1, "Atmospheric temperature profile error", "K"); C = la * 0 + 1500.; C[0, 0] = -5; v("data/mucape", C, "Most unstable convective available potential energy", "J/kg", valid_range=np.array([0., 8000.]))
        if k.get("doua"): v("data/ta2", T, "Second atmospheric temperature profile", "K")
    return b.getvalue()
class T(unittest.TestCase):
    def test_decodarea(s): O = irs.citeste(fisier()); s.assertEqual(O["harta"]["T"], "data/ta"); d = np.hypot((O["lat"] - irs.GAL[0]) * 110.57, (O["lon"] - irs.GAL[1]) * 111.32 * np.cos(np.radians(O["lat"]))); s.assertTrue(0 < O["n"] < 400 and d.max() <= 400); np.testing.assert_allclose([O["p"][0], O["p"][-1], O["T"][0, 0], O["q"][0, 0], O["mucape"][0]], [1000, 100, 300, .005, 1500], rtol=1e-5); s.assertEqual(O["T"].shape, (12, O["n"])); s.assertEqual(O["valide"]["T"], O["n"] - 1); s.assertIn("cin", O["neclare"])
    def test_ambiguitatea_opreste(s):
        with s.assertRaises(irs.Neclar): irs.citeste(fisier(doua=1))
        s.assertEqual(irs.citeste(fisier(doua=1), {"T": "data/ta"})["harta"]["T"], "data/ta")
        with s.assertRaises(irs.Neclar): irs.citeste(fisier(), {"T": "data/nu_exista"})
    def test_in_afara_zonei(s): s.assertEqual(irs.citeste(fisier(), raza=.5)["n"], 0)
    def test_adresele(s):
        for v, a, b in (("1", "search-products/1.0.0/os", "epcs/info"), ("2", "search-products/2.0.0/os", "epcs/2.0.0/info")):
            with mock.patch.dict(os.environ, MTG_API=v): s.assertTrue(mtg.adresa("cauta").endswith(a)); s.assertTrue(mtg.adresa("tailor", "info").endswith(b)); s.assertIn("/%s.0.0/collections/EO%%3AEUM%%3ADAT%%3A0681/products/x" % v, mtg.adresa("descarca", "EO:EUM:DAT:0681", "x"))
        with mock.patch.dict(os.environ, {"EUMDAC_USER": "x"}, clear=True): s.assertEqual(mtg.versiune(), "2")
        with mock.patch.dict(os.environ, {}, clear=True): s.assertEqual(mtg.versiune(), "1")
    def test_recunoasterea_colectiei(s):
        for t, r in (("HIRS Level 1B - Metop - Global", (False, False)), ("IASI Level 2 - Metop", (False, False)), ("IRS Level 1c Radiances - MTG - 0 degree", (True, False)), ("Infrared Sounder State Vector Product - MTG", (True, True)), ("FCI Level 2 Cloud Mask - MTG", (False, False)), ("IRS Level 2 SVP - MTG - 0 degree", (True, True))): s.assertEqual(irs.este_irs(t), r, t)
    def test_nicio_adresa_veche_in_cod(s):
        """numai mtg.py poate scrie adresa API-ului"""
        d = os.path.dirname(os.path.abspath(__file__)); s.assertEqual([f for f in os.listdir(d) if f.endswith(".py") and f not in ("mtg.py", "test_irs.py") and "api.eumetsat.int" in open(os.path.join(d, f), encoding="utf-8").read()], [])
if __name__ == "__main__": unittest.main()
