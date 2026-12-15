import base64
from datetime import datetime, timezone, timedelta
from pathlib import Path
import tempfile
import unittest

import numpy as np
from tendinta import build, check, encode, quality, scenarios, LEADS, MISSING


class TestTendinta(unittest.TestCase):
    def setUp(self):
        self.rate = np.ones((161,161),dtype="f")
        self.motion = {name:np.zeros_like(self.rate) for name in ("u","v")}
        self.window = (slice(20,141),slice(20,141))
        self.t = datetime(2026,12,13,0,0,tzinfo=timezone.utc)

    def test_stationar(self):
        self.rate[80,80] = np.nan
        frames = dict(scenarios(self.rate,self.motion,self.window))
        self.assertEqual(tuple(frames), LEADS)
        for field in frames.values():
            self.assertEqual(field[60,60],MISSING)
            self.assertEqual(field[40,40],5)

    def test_deplasare(self):
        self.rate[:]=0
        self.rate[:,40:61]=1
        self.motion["u"][:]=10
        frames = dict(scenarios(self.rate,self.motion,self.window))
        self.assertEqual(frames[180][60,60],5)
        self.assertEqual(frames[180][60,30],0)
        self.assertEqual(frames[360][60,0],MISSING)

    def test_codec(self):
        for a in (np.zeros(10000,'u1'),np.arange(100,dtype='u1')%6):
            tag,b=encode(a).split(':')
            raw=base64.b64decode(b)
            if tag=='rle':
                runs=np.frombuffer(raw,dtype=[('n','<u4'),('v','u1')])
                got=np.repeat(runs['v'],runs['n'])
            else:
                got=np.frombuffer(raw,'u1')
            np.testing.assert_array_equal(a,got)

    def test_filtru(self):
        history=np.array([[k,180,1,-.01,-.02,3.,10.] for k in range(6)])
        self.assertEqual(quality(history,180,1),"ok")
        self.assertEqual(quality(history,180,0),"test")
        history[:,5]=2
        self.assertEqual(quality(history,180,1),"stop")
        history[:,5]=6
        history[:,3]=.1
        self.assertEqual(quality(history,180,1),"stop")

    def test_memorie(self):
        with tempfile.TemporaryDirectory() as d:
            tr=build(d,self.t,self.rate,self.motion,self.window,(60,60))
            self.assertEqual(len(tr),8)
            folder=Path(d)/'gl6_v1'
            t=self.t+timedelta(hours=3)
            for _ in range(2):
                result=check(folder,t,self.rate[self.window][::8,::8],(60,60))
                self.assertEqual(result.shape,(2,12))
            out=build(d,self.t+timedelta(hours=24),self.rate,None,self.window,(60,60))
            self.assertEqual(out,{})
            self.assertEqual(list(folder.glob('*.npz')),[])
            self.assertEqual(len(np.load(folder/'skill.npy')),0)
