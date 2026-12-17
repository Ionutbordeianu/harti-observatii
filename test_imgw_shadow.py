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

    def test_station_pairs(self):
        import evaluare as e
        import radar_galati as rg
        t=datetime(2026,1,1,10,20,tzinfo=timezone.utc)
        with TemporaryDirectory() as d,patch.object(rg,'CACHE',d):
            mask=m.RoadRain(d,t,rg.GLAT[rg.PSL],rg.GLON[rg.PSL]).mask
            folder=Path(d)/'imgw_test_v1'
            folder.mkdir()
            args=(['Tecuci','Galati'],np.array([27.4339,28.008]),np.array([45.8481,45.4353]),t)
            def write(i,h,code,signal):
                tag=m.MODELS[i]+'-precip-0-sfc-20260101T%d0000Z_202601010600.npz'%h
                m.save(folder/tag,rain_class=np.full(mask.sum(),code,'u1'),signal=np.full(mask.sum(),signal,'i1'))
            for i in range(3):
                write(i,14,4,1)
                write(i,15,0,-1)
            self.assertIsNone(e.imgw_sample(*args))
            for i in range(3):
                write(i,15,0,0)
            key,values=e.imgw_sample(*args)
            self.assertEqual(values,{'Tecuci':[.75]*3})
            state={'pending':{key:values}}
            store={'Tecuci':{'2026-01-01T15':[0,0,0,0,1.]}}
            self.assertEqual(e.imgw_verify(state,store,t)['n'],0)
            for _ in range(2):
                result=e.imgw_verify(state,store,t+timedelta(hours=7))
                self.assertEqual(result['n'],1)
                self.assertIsNone(result['ponderi'])

    def test_independent_validation(self):
        import evaluare as e
        def day(x):
            return dict(n=650,wet=40,cross=(np.outer(x,x)*650).tolist())
        days={str(i):day([.1,1,2]) for i in range(6)}
        self.assertIsNone(e.imgw_summary(days)['ponderi'])
        days['6']=day([.1,1,2])
        w=e.imgw_summary(days)['ponderi']
        self.assertAlmostEqual(sum(w.values()),1)
        self.assertGreater(w['alaro'],w['icon'])
        days['5']=days['6']=day([2,1,.1])
        self.assertIsNone(e.imgw_summary(days)['ponderi'])

    def test_initiation_requires_persistent_support(self):
        mask=np.ones((5,5),bool)
        initial=np.zeros(25)
        physical=np.zeros(25,bool)
        votes=np.zeros(25,'u1')
        signals=np.ones((3,25),'i1')
        near=signals.copy()
        age=np.full(3,6.)
        def candidate(other=None):
            return m.initiation(votes,signals,age,near,age if other is None else other,mask,initial,physical)
        self.assertTrue(candidate()[12])
        self.assertFalse(candidate(age+1).any())
        signals[2]=-1
        self.assertFalse(candidate().any())
        physical[12]=True
        self.assertEqual(candidate().sum(),1)
        near[0,12]=-1
        self.assertFalse(candidate().any())
        near[0,12]=1
        age[0]=13
        self.assertFalse(candidate().any())
        age[0]=6
        signals[:,:]=0
        signals[:,12]=1
        self.assertFalse(candidate().any())
        signals[:,:]=1
        votes[:]=255
        self.assertFalse(candidate().any())

    def test_false_addition_counted_and_unknown_excluded(self):
        d={'300':np.array([0,1,1,0,255]),'a300':np.ones(3),'s300':np.ones((3,5)),
           'w300':np.ones(3),'initial_wet':np.zeros(5),'trial300':np.ones(5,bool)}
        rows=[]
        m.audit_trial(rows,d,'300','202612171000',np.array([.3,0.,np.nan,-1.,2.]))
        self.assertEqual(rows[0][5:7],[[2,1,0,0,0],[2,1,1,1,1]])
        self.assertEqual(rows[0][7:9],[[1,0,0,0,0,0],[0,0,0,1]])

    def test_issued_before_observation(self):
        t=datetime(2026,1,1,10,tzinfo=timezone.utc)
        d={}
        for k in ('240','300'):
            d.update({k:np.zeros(9,'u1'),'s'+k:np.ones((3,9)),'w'+k:np.ones(3),'a'+k:np.ones(3)})
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            m.trial(path,t,np.ones((3,3),bool),d,np.zeros(9))
            self.assertTrue(d['trial240'].all())
            m.save(path/'f202601011000.npz',**d)
            for _ in range(2):
                result=m.verify(path,t+timedelta(hours=4),np.ones(9))
                trials=[r for r in result if r[3]=='init_v1']
                self.assertEqual(len(trials),1)
                self.assertEqual(trials[0][6],[9,9,9,0,0])
            self.assertEqual(m.verify(path,t+timedelta(hours=5),None),result)

    def test_replay_dry_and_wet(self):
        import io,contextlib
        with TemporaryDirectory() as d:
            folder=Path(d)/'gl6_v1'
            folder.mkdir()
            mask=np.ones((3,3),bool)
            m.save(folder/'202601010600.npz',initial=np.zeros((3,3)),**{'240':mask.astype('u1'),'300':mask.astype('u1')})
            m.save(folder/'202601011000.npz',initial=mask.astype(float))
            m.save(folder/'202601011100.npz',initial=np.zeros((3,3)))
            buf=io.StringIO()
            with contextlib.redirect_stdout(buf):
                m.replay46(Path(d),mask,{('202601011000',240,'mix'):1,('202601011100',300,'mix'):1})
            self.assertIn('2 18 9 [[0, 0], [9, 9]',buf.getvalue())
