from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from scipy.spatial import cKDTree
import miscare_opera as m


class TestMovement(unittest.TestCase):
    def setUp(self):
        self.stamp=datetime(2026,12,16,6,tzinfo=timezone.utc)
        self.now=np.random.default_rng(42).random((180,180))
        self.frames=[np.roll(self.now,(2*i,-4*i),(0,1)) for i in [2,1,0]]

    def test_persistent(self):
        vec=m.vectors(self.frames)
        self.assertGreater(len(vec),4)
        self.assertTrue(np.all(vec[:,2]==4))
        self.assertTrue(np.all(vec[:,3]==-8))

    def test_invalid(self):
        self.assertFalse(len(m.vectors([self.now,*self.frames[1:]])))
        self.assertFalse(len(m.vectors([np.full_like(self.now,np.nan),*self.frames[1:]])))
        self.assertFalse(len(m.vectors([np.zeros_like(self.now)]*3)))

    def test_nearby_only(self):
        vec=m.vectors(self.frames)
        points=np.array([[80.,80.],[900.,900.]])
        result=m.adjust(points,points,vec,cKDTree(vec[:,:2]),240,1.,0.)
        self.assertGreater(result[0,0],80)
        self.assertLess(result[0,1],80)
        np.testing.assert_equal(result[1],points[1])
        self.assertLessEqual(np.linalg.norm(result[0]-points[0]),40)

    def test_no_substitute(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            for minutes in (0,15,45):
                (folder/((self.stamp-timedelta(minutes=minutes)).strftime(m.FMT)+'.h5')).touch()
            self.assertIsNone(m.load_sequence(folder,self.stamp))

    def test_paired(self):
        pair=np.array([[55,50,53,0,50],[55,51,52,0,53],[1,1,1,0,1],[54,50,52,0,53]])
        obs=np.array([.5,0,0,1,np.nan])
        self.assertEqual(m.score(pair,obs),[3,3,1,1,1,1,1,1,0,1,2,1,0,1,1])

    def test_persistence(self):
        grid=np.indices((3,3),dtype=float)
        current=np.full((940,940),.2)
        vec=np.array([[930,930,0,0,1],[931,931,0,0,1]])
        empty=np.zeros((3,3),dtype='u1')
        base=empty+54
        bits=empty+1
        def xy(y,x):
            return x*0+1860000,y*0-1860000
        with patch.object(m,'project',side_effect=xy):
            for value,expected in [(0,53),(.1,54),(np.nan,54)]:
                history=[np.full((12,12),value)]*2
                result=m.compare(current,vec,grid,(grid,grid*0,empty),240,10,base,bits,history)
                self.assertTrue((result[3]==expected).all())
                np.testing.assert_equal(result[0],base)
                np.testing.assert_equal(result[1],base)
