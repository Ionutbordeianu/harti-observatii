"""Verificări pentru dezvoltare, dispariție, lipsuri și alegerea la termen."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

import numpy as np
from evolutie import prepare
from tendinta import paired, build, evolution_quality, use_evolution, check, MISSING


class Evolutie(unittest.TestCase):
    def setUp(self):
        self.rate = np.zeros((161,161),"f")
        self.motion = {name:np.zeros_like(self.rate) for name in ("u","v")}
        self.window = (slice(20,141),)*2
        self.t = datetime(2026,12,13,0,0,tzinfo=timezone.utc)

    def first(self, old):
        return next(paired(self.rate, self.motion, self.window,
                           {10:old,30:old},self.rate))[1:]

    def test_crestere_si_initiere(self):
        self.rate.fill(.08)
        a,b = self.first(self.rate.copy())
        self.assertEqual((a[60,60],b[60,60]),(0,0))
        a,b = self.first(np.zeros_like(self.rate))
        self.assertEqual((a[60,60],b[60,60]),(0,5))

    def test_disipare(self):
        self.rate.fill(.15)
        a,b = self.first(np.ones_like(self.rate))
        self.assertEqual((a[60,60],b[60,60]),(5,0))

    def test_uscat_si_lipsuri(self):
        self.rate[80,80] = np.nan
        a,b = self.first(np.zeros_like(self.rate))
        np.testing.assert_equal(a,b)
        self.assertEqual(b[60,60],MISSING)
        self.assertEqual(b[55,55],0)
        self.assertIsNone(next(paired(self.rate,self.motion,self.window,{10:self.rate},self.rate))[2])

    def test_fara_crestere_la_translatie(self):
        self.rate[60:100,70:90] = .8
        flow = np.stack([self.motion["v"],self.motion["u"]-1])
        old = {m:np.roll(self.rate,-m//5,axis=1) for m in (10,30,60)}
        fields = prepare(self.rate,self.rate,flow,old,self.rate)
        self.assertAlmostEqual(float(fields[1][80,80]),0,places=5)

    def test_selectie(self):
        rows = np.array([[i,180,1,-.01,-.02,3.,10.,5.,-.02,-.03,4.,3.] for i in range(6)])
        self.assertTrue(use_evolution(240, self.rate))
        self.assertFalse(use_evolution(150, None))
        self.assertFalse(use_evolution(270, self.rate))
        self.assertFalse(use_evolution(360, self.rate))
        self.assertEqual(evolution_quality(rows,180,1),"ok")
        self.assertEqual(evolution_quality(rows,180,0),"test")
        self.assertEqual(evolution_quality(rows,210,1),"test")
        self.assertEqual(evolution_quality(rows[:5],180,1),"test")
        for col,value in ((10,2),(8,0),(9,0)):
            bad=rows.copy()
            bad[:,col]=value
            self.assertEqual(evolution_quality(bad,180,1),"stop")

    def test_cache(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"gl6_v1"
            self.rate.fill(.08)
            old = {m:np.zeros_like(self.rate) for m in (10,30)}
            out=build(d,self.t,self.rate,self.motion,self.window,(60,60),old,self.rate)
            self.assertTrue(out["150"]["evolution"])
            self.assertFalse(out["270"]["evolution"])
            obs=np.ones((16,16))
            result=check(folder,self.t+timedelta(minutes=150),obs,(60,60))
            self.assertEqual(len(result),2)
            self.assertTrue((result[:,10]>result[:,5]).all())
            self.assertTrue((result[:,11]==0).all())
            np.save(folder/'skill.npy',result[:,:7])
            migrated=check(folder,self.t+timedelta(minutes=155),obs,(60,60))
            self.assertTrue(np.isnan(migrated[:,8:]).all())
