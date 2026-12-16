import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta, timezone
import json
import imgw_shadow as m


class IMGW(unittest.TestCase):
    def test_missing_is_not_dry(self):
        pixels=np.array([[255,255,255,0],[120,120,120,180],[228,248,220,255],
                         [255,239,255,255],[223,243,255,255],[20,20,20,255],[120,120,120,0]])
        np.testing.assert_array_equal(m.classify(pixels),[-1,0,1,1,1,-1,-1])

    def test_agreement(self):
        base=np.array([0,1,2,3,4,5,255,2,3])
        s=np.array([[1,1,1,0,0,0,1,1,0],[1,1,1,0,0,0,1,-1,-1],[-1]*9])
        valid,new=m.combine(base,s,np.ones(3))
        np.testing.assert_array_equal(valid,[1,1,1,1,1,1,0,0,0])
        np.testing.assert_array_equal(new[valid],[0,0,1,0,1,1])

    def test_metadata(self):
        t=datetime(2026,1,1,12,tzinfo=timezone.utc)
        for tag,h in [('tag',-19),('wrong',-5),('tag',1),('tag',-12)]:
            run=t+timedelta(hours=h)
            meta={'name':tag,'metadata-when':run.strftime('%Y-%m-%d %H:%M:%S')}
            with patch.object(m,'get',return_value=json.dumps(meta)):
                if h==-12:
                    self.assertEqual(m.metadata('tag',t),run)
                else:
                    with self.assertRaises(ValueError):
                        m.metadata('tag',t)

    def test_matching(self):
        t=datetime(2026,1,1,12,tzinfo=timezone.utc)
        obs=np.array([.2,0,np.nan,-1,2.])
        base=np.array([2,3,3,2,255])
        data=dict(s240=np.array([[1,0,1,1,0]]*3),a240=np.array([6,6,16]),
                  w240=np.ones(3))
        data['240']=base
        with TemporaryDirectory() as d:
            folder=Path(d)
            path=folder/'f202601010800.npz'
            m.save(path,**data)
            self.assertFalse(m.verify(folder,t-timedelta(minutes=30),obs))
            for _ in range(2):
                rows=m.verify(folder,t,obs)
                mix=[r for r in rows if r[3]=='mix']
                self.assertEqual(len(mix),1)
                self.assertEqual(mix[0][1:3],['4-6','recent'])
                self.assertEqual(mix[0][-2:],[[2,1,0,1,0],[2,1,1,0,1]])
            m.verify(folder,t+timedelta(hours=3),obs)
            self.assertFalse(path.exists())

    def test_learning(self):
        rows=[['202612%02d'%day,'4-6','recent','a',240,[],[200,100,100,0,20]]
              for day in range(1,13)]
        self.assertEqual(m.weight(rows[:11],'a',0,'4-6'),1)
        self.assertEqual(m.weight(rows,'a',0,'2-4'),1)
        self.assertGreater(m.weight(rows,'a',0,'4-6'),1)
        self.assertLess(m.weight(rows,'a',12,'4-6'),1)

    def test_change_during_download(self):
        from concurrent.futures import ThreadPoolExecutor
        t=datetime(2026,1,1,12,tzinfo=timezone.utc)
        valid=t+timedelta(hours=4)
        with TemporaryDirectory() as d, ThreadPoolExecutor(1) as pool:
            folder=Path(d)
            with patch.object(m,'metadata',side_effect=[t-timedelta(hours=6),t]), \
                 patch.object(m,'tile',return_value=(np.array([0]),1)):
                with self.assertRaises(ValueError):
                    m.collect(folder,t,valid,'arome2k0',[None],1,pool)
                self.assertFalse(list(folder.glob('*.npz')))

    def test_separate_ages(self):
        t=datetime(2026,1,1,12,tzinfo=timezone.utc)
        with TemporaryDirectory() as d:
            folder=Path(d)
            data={'360':np.array([2]),'s360':np.array([[1],[1],[-1]]),
                  'a360':np.array([6,14,np.nan]),'w360':np.array([1.,.5,0.])}
            m.save(folder/'f202601010600.npz',**data)
            rows=m.verify(folder,t,np.array([1.]))
            self.assertEqual([(r[2],r[3]) for r in rows],[('recent','alaro4k0'),('vechi','arome2k0')])
