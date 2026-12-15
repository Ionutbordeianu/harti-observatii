from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import numpy as np
from PIL import Image
import satelit_nori as S
from tendinta import build


def png(color):
    data = BytesIO()
    Image.new("RGBA",(512,392),color).save(data,"PNG")
    return data.getvalue()


class Nori(unittest.TestCase):
    t = datetime(2026,12,13,12,tzinfo=timezone.utc)

    def test_decodare(self):
        self.assertAlmostEqual(S.decode(png((155,155,155,255)),"ir")[50,50],155)
        self.assertTrue(9<S.decode(png((255,255,0,255)),"ct")[50,50]<11)
        for k,color in (("ir",(0,0,0,0)),("ir",(255,0,0,255)),("ct",(20,65,20,255))):
            with self.assertRaises(ValueError):
                S.decode(png(color),k)

    def test_ora(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = png((160,160,160,255))
        with tempfile.TemporaryDirectory() as d,patch.object(S,"urlopen",return_value=response) as get:
            response.headers = {"Warning":"99 Nearest value used: time=2026-12-13T12:10:00.000Z"}
            with self.assertRaises(ValueError):
                S.frame(Path(d),self.t,"ir")
            response.headers = {"Warning":"99 Nearest value used: time=2026-12-13T12:00:00.000Z"}
            for _ in range(2):
                S.frame(Path(d),self.t,"ir")
            self.assertEqual(get.call_count,2)

    def test_semnale(self):
        b = np.array([0,2,2,2,3,3,5,255],dtype='u1')
        h = np.array([8,8,8,np.nan,4,4,4,4])
        ir = np.array([160,160,160,160,60,60,60,60])
        rise = np.array([2,2,0,2,-2,2,-2,-2])
        np.testing.assert_array_equal(S.adjust(b,ir,h,ir-110,rise),[0,3,2,2,2,3,5,255])
        np.testing.assert_array_equal(S.compare(b,b,np.ones_like(h)),[7,7,3,0,3,0])

    def test_geometrie(self):
        lat,lon = np.full((4,4),50-100.5/49), np.full((4,4),18+100.5*14/512)
        lon += np.arange(4)*14/512
        y,x = np.indices((392,512),dtype="f")
        p = np.array([[1.],[1.]])
        a = S.signals([x,y,x,y],(lat,lon),p,np.array([[0.],[1.]]),240)
        np.testing.assert_allclose(np.array(a).ravel(),[102.125,100,-.125,0],atol=1e-4)

    def test_integrare(self):
        a = np.ones((161,161),dtype="f")
        motion = {"u":a*0,"v":a*0}
        window = (slice(20,141),slice(20,141))
        def run(d,t,m):
            return build(d,t,a,m,window,(60,60),geo=(a*45,a*28))
        with tempfile.TemporaryDirectory() as d:
            with patch.object(S,"load",side_effect=TimeoutError),self.assertLogs(level="ERROR"):
                baseline = run(d,self.t,motion)
            with patch.object(S,"load",return_value=[np.ones((392,512),dtype="f")*v for v in (160,8,140,6)]):
                self.assertEqual(run(d,self.t,motion),baseline)
            folder = Path(d)/"nori_v1"
            with np.load(next(folder.glob("*.npz"))) as f:
                self.assertEqual(sorted(f.files),["240","270","300","330","360"])
                self.assertEqual(f["240"].shape,(2,16,16))
            for _ in range(2):
                run(d,self.t+timedelta(hours=4),None)
            self.assertEqual(np.load(folder/"scor.npy").shape,(2,9))
            run(d,self.t+timedelta(days=1),None)
            self.assertFalse(list(folder.glob("*.npz")))
            self.assertEqual(len(np.load(folder/"scor.npy")),0)
