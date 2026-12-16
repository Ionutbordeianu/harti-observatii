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

    def test_respins(self):
        from tendinta import shadow, paired
        from unittest.mock import patch
        self.rate[:,60:90]=0
        self.motion["u"][:]=4
        args=(self.rate, self.motion, self.window, (60,60))
        before={k:self.rate for k in (10,30,60)}
        with tempfile.TemporaryDirectory() as d, patch('satelit_nori.experiment') as sat:
            root=Path(d)/'respins_v1'/'scenarii'
            shadow(d,self.t+timedelta(minutes=5),*args)
            self.assertFalse(root.exists())
            self.assertIsNone(shadow(d,self.t,*args,before,self.rate,geo=(1,2)))
            self.assertEqual(set(sat.call_args.args[3]),set(range(240,361,30)))
            with np.load(next(root.glob('*.npz'))) as data:
                for lead,b,c in paired(self.rate,self.motion,self.window,before,self.rate):
                    np.testing.assert_array_equal(data[str(lead)],b[::8,::8])
                    np.testing.assert_array_equal(data['e%d'%lead],c[::8,::8])
            for _ in range(2):
                shadow(d,self.t+timedelta(hours=6),self.rate,None,self.window,(60,60))
            self.assertEqual(np.load(root/'skill.npy').shape,(2,12))
            self.assertFalse((Path(d)/'gl6_v1').exists())
            shadow(d,self.t+timedelta(hours=24),self.rate,None,self.window,(60,60))
            self.assertFalse(list(root.glob('*.npz')))
            self.assertEqual(len(np.load(root/'skill.npy')),0)

    def test_scoruri(self):
        from tendinta import skill_text
        self.assertIn("POD 50.0%, FAR 20.0%, CSI 44.4%",skill_text(4,8,1))
        self.assertEqual(skill_text(0,0,0).count("n/d"),3)

    def test_partial(self):
        from tendinta import partial_codes, paired
        v=np.array([1,1,1,1,1,1,0,1],bool)
        n=np.array([0,1,2,3,4,5,4,3],dtype="u1")
        a=np.array([0,1,2,1,4,5,1,4],dtype="u1")
        np.testing.assert_equal(partial_codes(v,n,a),[0,0,0,31,44,0,0,0])
        self.motion["u"][:]=12
        self.rate[50,80]=np.nan
        original=dict(scenarios(self.rate,self.motion,self.window))
        part={}
        for lead,full,_ in paired(self.rate,self.motion,self.window,partial=part):
            np.testing.assert_equal(full,original[lead])
            self.assertFalse(part[lead][full!=MISSING].any())
            self.assertEqual(part[lead][30,60],0)
            self.assertTrue(np.all(np.isin(part[lead],[0,33,44])))
        self.assertTrue(any(x.any() for x in part.values()))
