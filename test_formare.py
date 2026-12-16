import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
import numpy as np
import formare as m
import fuziune as f
import statii_fuziune as stations


class Formation(unittest.TestCase):
    def setUp(self):
        self.obs=np.zeros((5,5))
        self.base=np.zeros((5,5),"u1")
        self.light=self.base>0
        self.sky=np.broadcast_to(np.array([120.,3.,7.,.5])[:,None,None],(4,5,5)).copy()
        self.env=np.broadcast_to(np.array([97.,92.,4.,0.,0.,2.,400.])[:,None,None],(7,5,5)).copy()
        self.earlier=self.env.copy()
        self.t=datetime(2026,12,16,6,tzinfo=timezone.utc)

    def signal(self):
        return m.diagnose(self.obs,self.base,self.light,self.sky,self.env,self.earlier)

    def test_strictly_dry(self):
        self.obs[0]=[np.nan,-1,.01,.1,1]
        self.base[1]=[1,2,3,4,255]
        self.light[2]=True
        self.assertFalse(self.signal()[:3].any())
        self.assertTrue((self.signal()[3:]==2).all())

    def test_column_and_time(self):
        self.earlier[0]=60
        self.assertFalse((self.signal()>=2).any())
        self.earlier[0]=92
        self.env[0]=np.nan
        self.assertFalse(self.signal().any())
        self.env[0,2,2]=95
        self.assertEqual(self.signal()[2,2],1)

    def test_ir(self):
        self.sky[1::2]=np.nan
        self.assertEqual(self.signal()[2,2],4)
        self.sky[2]=0
        self.assertEqual(self.signal()[2,2],1)
        self.sky[0]=np.nan
        self.assertFalse(self.signal().any())

    def test_deep(self):
        self.env[3]=350
        self.sky[1:]=np.array([6,12,1.5])[:,None,None]
        self.assertEqual(self.signal()[2,2],3)
        self.env[4]=-150
        self.assertEqual(self.signal()[2,2],1)

    def test_statistics(self):
        row=m.score(np.array([0,1,2,3,4]),np.ones(5,bool),np.array([1.,0.,.1,1.,0.]),240,1)
        self.assertEqual(row,[4,2,1,2,1,1,1,0,1,1,0,0,1,0,0,1])

    def test_station(self):
        frame={}
        for lead in (180,210,240):
            frame[str(lead)]=np.zeros((4,5,5),"u1")
            frame['s'+str(lead)]=np.zeros((4,5,5),"u1")
            frame['w'+str(lead)]=np.zeros((2,5,5),"u1")
            frame['i'+str(lead)]=self.signal()
        rows=list(stations.extract(frame,self.t,[("x",2,2,1),("y",1,1,0)]))[-1][2]
        self.assertEqual(stations.onset_score(rows,{"x":.2,"y":0},{"x":3}),
                         [[1,0,0,0,1,0,0],[1,1,1,1,0,1,1]])
        self.assertEqual(stations.score(rows,{"x":.2},{})[1][0],[1,1,0,0,0,0,0])

    def test_still(self):
        with tempfile.TemporaryDirectory() as d, patch('satelit_nori.load'), \
             patch.object(f,'profiles',return_value=lambda lead:self.env), \
             patch.object(f.stratiform,'imagery',return_value=[]),patch.object(f,'signals',return_value=self.sky):
            f.run(d,self.t,(self.obs,self.obs),{},self.obs,(0,0),1,d,origin=(0,0))
            folder=Path(d)/'fuziune_v1'
            with np.load(folder/'202612160600.npz') as data:
                self.assertNotIn('360',data)
                self.assertTrue((data['i360']==2).all())
            rec=f.verify(folder,self.t+timedelta(hours=6),self.obs,self.obs==0)
            self.assertTrue(all(not k.endswith('/360/1') for k in rec))
            self.assertEqual(sum(v[7] for v in rec.values()),25)
