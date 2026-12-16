from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import opera_radar as op
from tendinta import MEMBERS,paired


class Europe(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,12,16,11,tzinfo=timezone.utc)
        y,x=np.indices((6,6))
        self.geo=(47-y*.01,19+x*.01)

    def test_grid(self):
        np.testing.assert_allclose(op.project(67.0228327624372,-39.5357864125034),[0,0],atol=.01)
        np.testing.assert_allclose(op.project(31.987650276733,29.421038635578),[3800000,-4400000],atol=.01)
        x,y=op.project(47,19)
        self.assertEqual((int(-y/2000),int(x/2000)),(1473,1317))

    def test_time(self):
        with tempfile.TemporaryDirectory() as d,patch.object(op,"read",return_value=np.zeros((1,1))):
            folder=Path(d)/"opera_v1"
            folder.mkdir()
            (folder/"202612161100.h5").touch()
            self.assertIsNone(op.latest(d,self.t-timedelta(minutes=1),self.geo))
            self.assertIsNone(op.latest(d,self.t+timedelta(minutes=21),self.geo))
            self.assertEqual(op.latest(d,self.t+timedelta(minutes=20),self.geo).age,20)

    def test_priority(self):
        n=np.array([[0,1,2,3,4,5,0]],'u1')
        missing=np.array([[31,30,28,24,16,0,31]],'u1')
        wet=np.zeros_like(n)
        valid=n>=0
        valid[0,-1]=False
        eu=op.Composite(np.ones((1,1)),10,self.t,self.geo)
        with patch.object(op,'project',side_effect=lambda a,b:(a*0+1,b*0-1)):
            def calc():
                return eu.supplement(np.zeros((2,1,7)),wet,wet,MEMBERS,150,missing,valid,n,wet)
            np.testing.assert_equal(calc(),[[55,54,53,0,0,0,0]])
            eu.rate[:]=np.nan
            self.assertFalse(calc().any())
            eu.rate[:]=0
            np.testing.assert_equal(calc(),[[50,50,50,0,0,0,0]])

    def test_failure_isolated(self):
        from unittest.mock import Mock
        eu=Mock()
        eu.supplement.side_effect=ValueError("test")
        args=(np.zeros((20,20)),dict(u=np.ones((20,20)),v=np.ones((20,20))),(slice(1,19),slice(1,19)))
        with self.assertLogs(level="ERROR"):
            result=list(paired(*args,partial={},opera=eu,europe={}))
        for (_,a,_),(_,b,_) in zip(result,paired(*args)):
            np.testing.assert_equal(a,b)

    def test_reject_bad_payload(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as d,patch.object(op,"urlopen",return_value=BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                op.refresh(d,self.t)
            self.assertFalse(list(Path(d).rglob("*.h5")))
