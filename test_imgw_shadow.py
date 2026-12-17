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

    def test_rain_class(self):
        px=np.array([[228,248,220,255],[78,212,55,255],[166,0,7,255],[124,0,12,255],
                     [255,239,255,255],[223,243,255,255],[228,248,220,0]])
        np.testing.assert_array_equal(m.rain_class(px),[1,4,8,0,0,0,0])

    def test_roads_and_flash_flood_forcing(self):
        t=datetime(2026,1,1,12,tzinfo=timezone.utc)
        y,x=np.mgrid[0:17,0:17]
        with TemporaryDirectory() as d:
            road=m.RoadRain(d,t,46+y*.01,25+x*.01)
            road.folder.mkdir()
            self.assertTrue(road.mask.all())
            rain=np.ones(x.shape)
            snow=np.zeros(x.shape)
            ice=np.zeros(x.shape,bool)
            rain[0,0]=0
            snow[0,1]=1
            ice[0,2]=True
            def adjust(hours):
                return road.adjust(t+timedelta(hours=hours),rain,snow,ice)
            def write(i,h,age):
                tag=m.MODELS[i]+(t+timedelta(hours=h)).strftime('-precip-0-sfc-%Y%m%dT%H0000Z_')
                m.save(road.folder/(tag+(t-timedelta(hours=age)).strftime(m.FMT)+'.npz'),
                       rain_class=np.full(road.mask.sum(),4,'u1'))
                road.hours.clear()
            write(0,3,1)
            write(1,3,19)
            self.assertEqual(adjust(3)[1],0)
            write(2,3,1)
            out,n=adjust(3)
            self.assertEqual(n,rain.size-3)
            np.testing.assert_array_equal(out[0,:3],rain[0,:3])
            self.assertAlmostEqual(out[2,2],1.05)
            self.assertEqual(adjust(3.5)[1],0)
            write(2,4,1)
            write(0,4,0)
            self.assertEqual(adjust(3.5)[1],0)
            write(1,3,1)
            write(1,4,1)
            self.assertEqual(adjust(3.5)[1],n)
            self.assertEqual(adjust(1)[1],0)
            self.assertEqual(adjust(7)[1],0)

    def test_local_window_uses_national_nodes(self):
        import radar_galati as rg
        t=datetime(2026,1,1,10,tzinfo=timezone.utc)
        page=np.s_[rg.PAGE_PR0:rg.PAGE_PR0+rg.PAGE_PH,rg.PAGE_PC0:rg.PAGE_PC0+rg.PAGE_PW]
        national=(rg.GLAT[page],rg.GLON[page])
        local=np.s_[-501:,-501:]
        with TemporaryDirectory() as d:
            ro=m.RoadRain(d,t,*national)
            gl=m.RoadRain(d,t,*(a[local] for a in national),national=national)
            self.assertEqual(ro.mask.sum(),gl.mask.sum())
            self.assertEqual(gl.y[0],11)
            self.assertEqual(gl.x[0],47)
            ro.folder.mkdir()
            for model in m.MODELS:
                tag=model+'-precip-0-sfc-20260101T130000Z_202601010600.npz'
                m.save(ro.folder/tag,rain_class=np.resize(np.array([3,4],'u1'),ro.mask.sum()))
            def apply(road):
                base=np.ones(road.lat.shape)
                return road.adjust(t+timedelta(hours=3),base,base*0,base==0)
            full,_=apply(ro)
            selected,n=apply(gl)
            self.assertGreater(n,0)
            self.assertEqual(gl.audit['ajustate'],n)
            np.testing.assert_array_equal(full[local],selected)
