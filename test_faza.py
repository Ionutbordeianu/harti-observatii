import tempfile
import unittest
from pathlib import Path
import numpy as np
import faza as f


class Phase(unittest.TestCase):
    def test_column(self):
        z=np.tile(np.arange(100,3100,100),(6,1))
        t=np.array([3.,1.,-3.,-1.,-3.,-1.])
        w=np.broadcast_to(t[:,None],z.shape).copy()
        w[1]=1-z[1]/800
        w[3:5,0:15]=2
        w[4,:6]=-3
        w[5,3:9]=np.nan
        p=f.profile(t,t,z,w)
        np.testing.assert_equal(f.classify(np.stack(list(p.values()))),[1,2,3,4,0,0])
        self.assertAlmostEqual(p['phase_melt'][1],400)
        self.assertTrue(np.isnan(p['phase_t'][5]))

    def test_votes(self):
        def member(t):
            return {k:np.array([v]) for k,v in zip(f.KEYS,[t,t,1600,130,2])},None
        a,b=member(-1),member(2)
        self.assertIsNone(f.votes([({},None)]))
        for members,expected in [([a],0),([a,b],0),([a,a,b],4),([b],1)]:
            self.assertEqual(f.consensus([f.votes(members)]).item(),expected)

    def test_times(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            path=folder/'faza.npz'
            grid=np.zeros((5,1,1),'u1')
            grid[3]=2
            f.write(path,'now',{'4':grid,'5':grid,'6':grid[::-1]})
            def read(stamp):
                return f.reader(folder,stamp,(np.array([0,-1]),np.array([0,0])),(1,1))
            get=read('now')
            for offset,expected in [(4,3),(4.5,3),(5.5,0),(6,1),(6.5,0)]:
                np.testing.assert_equal(get(offset),[expected,0])
            self.assertFalse(read('old')(4).any())
            path.write_bytes(b'PK\x03\x04bad')
            self.assertFalse(read('now')(4).any())

    def test_weak(self):
        base=np.zeros((5,5),'u1')
        base[2,1:4]=2
        env=np.broadcast_to(np.array([95,85,1,0,0,2,500])[:,None,None],(7,5,5))
        sat=np.broadcast_to(np.array([90.,2.,0.,0.])[:,None,None],(4,5,5)).copy()
        def proposal():
            return f.weak(base,base>=3,base<=5,env,sat)
        self.assertEqual(proposal().sum(),1)
        sat[1]=np.nan
        self.assertFalse(proposal().any())
        env=env.copy()
        env[1]=90
        sat[0]=110
        self.assertFalse(proposal().any())
        base[1,2]=2
        self.assertTrue(proposal()[2,2])
        base[:]=0
        base[2,2]=3
        env=np.broadcast_to(np.array([60,50,-1,0,0,2,500])[:,None,None],(7,5,5))
        sat[2]=-6
        self.assertTrue(proposal()[2,2])
        sat[1]=2
        self.assertFalse(proposal().any())

    def test_score(self):
        obs=np.array([0,.1,.9,1,2])
        row=f.score(obs,np.array([0,1,3,4,5]),obs>=0,obs>.1,obs>=0,np.array([0,1,0,4,1]),360,1)
        self.assertEqual(row[:5],[2,1,2,0,1])
        table=np.array(row[5:]).reshape(4,5)
        self.assertEqual(table.sum(),3)
        self.assertEqual(table[0,1]+table[2,0]+table[3,4],3)
