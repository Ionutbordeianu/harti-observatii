from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import numpy as np
import fuziune as f
import tendinta
import radar_galati as radar


class Fusion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.t = datetime(2026,12,16,5,30,tzinfo=timezone.utc)

    def test_onset_and_missing(self):
        b = np.array([0,2,1,2,0,3,4,255],dtype="u1")
        sat = np.tile([[140.,7.,16.,2.]],(len(b),1)).T
        atm = np.tile([[90.,80.,6.,400.,-20.,2.]],(len(b),1)).T
        sat[:,5:7] = np.array([[90.,4.,-15.,-2.]]).T
        atm[:3,5:7] = np.array([[60.,45.,-1.]]).T
        atm[3,2]=0
        sat[0,3]=np.nan
        atm[5,4]=0
        rain,valid=f.candidate(b,np.zeros(len(b)),sat,atm)
        self.assertEqual(rain.tolist(),[True,True,False,False,False,False,True,True])
        self.assertEqual(valid.tolist(),[True,True,True,False,False,True,True,False])
        np.testing.assert_array_equal(b,[0,2,1,2,0,3,4,255])

    def test_operational_tracks(self):
        a=np.ones((161,161),dtype="f")
        m={"u":a*2,"v":a*0}
        window=(slice(20,141),)*2
        args=(self.t,a,m,window,(60,60))
        tracks={}
        baseline=tendinta.build(self.root/'one',*args)
        self.assertEqual(tendinta.build(self.root/'two',*args,fusion=tracks),baseline)
        other={}
        tendinta.shadow(self.root,*args,fusion=other)
        self.assertEqual(tuple(other),f.TERMS)
        for k in f.TERMS:
            for x,y in zip(tracks[k],other[k]):
                np.testing.assert_allclose(x,y)
        with self.assertLogs(level="WARNING"):
            f.run(self.root,self.t,(a,a),tracks,a[window][::8,::8],(60,60),8,self.root)
        self.assertFalse(any((self.root/'fuziune_v1').glob("*.npz")))

    def test_time_and_grid(self):
        meta=dict(issue="2026-12-16T05:00Z",updated="2026-12-16T05:21:00Z",
                  grid=dict(lat0=40,lon0=20,dlat=1,dlon=1,h=3,w=3),leads=[])
        for hr in (8,9):
            name=f"v20261216{hr:02d}.dat"
            meta["leads"].append(dict(t=f"2026-12-16T{hr:02d}:00Z",f=name))
            fields=[(k,np.full((3,3),float(hr)),100) for k in f.FIELDS]
            fields[0][1][0,0]=np.nan
            (self.root/name).write_bytes(radar.pack(fields,0,0,3,3))
        (self.root/"index.js").write_text("window.INST="+json.dumps(meta)+";")
        coords=(np.array([41.,40.,55.]),np.array([21.,20.,20.]))
        out=f.profiles(self.root,self.t,coords)(180)
        self.assertAlmostEqual(out[0,0],8.5)
        self.assertTrue(np.isnan(out[0,1:]).all())
        for dt in (-30,180):
            with self.assertRaises(ValueError):
                f.profiles(self.root,self.t+timedelta(minutes=dt),coords)

    def test_score(self):
        obs=np.array([[.2,0.,0.,1.,np.nan]])
        local=np.array([[1,1,1,1,1]],bool)
        a=np.array([[[2,3,255,4,0]],[[1,0,1,1,0]],[[0,1,1,1,0]],[[1,1,0,1,0]]])
        path=self.root/"202612160530.npz"
        f.save(path,initial=np.array([[0.,.1,.1,.2,0.]]),**{"240":a})
        self.assertFalse(f.verify(self.root,self.t+timedelta(minutes=210),obs,local))
        for _ in range(2):
            rows=f.verify(self.root,self.t+timedelta(minutes=240),obs,local)
            self.assertEqual(list(rows.values()),[[2,1,1,2,0,1,1,1,0,1,3,3,1,1,0,1,1,1]])
        self.assertFalse(f.verify(self.root,self.t+timedelta(hours=24),obs,local))
        self.assertFalse(path.exists())

    def test_adaptive(self):
        good=[4,2,3,3,2]
        self.assertTrue(f.eligible([good]*6))
        self.assertFalse(f.eligible([good]*5))
        self.assertFalse(f.eligible([[4,2,3,3,3]]*10))
        self.assertFalse(f.eligible([[4,2,3,2,1]]*10))
        self.assertFalse(f.eligible([[50,2,3,3,2]]*2+[[0,0,0,0,0]]*4))
