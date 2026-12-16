from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
import numpy as np
from test_satelit_nori import png
import fuziune as f
import stratiform as s


class Winter(unittest.TestCase):
    def setUp(self):
        self.b=np.full((5,5),2,"u1")
        self.r=np.zeros((5,5),"f")
        self.sat=np.broadcast_to(np.array([86.,1.4,0.,0.])[:,None,None],(4,5,5)).copy()
        self.env=np.broadcast_to(np.array([95.,90.,1.,0.,0.,2.,400.])[:,None,None],(7,5,5)).copy()
        self.t=datetime(2026,12,16,6,tzinfo=timezone.utc)

    def test_rece(self):
        def signal():
            return s.band(self.b,self.r,self.sat,self.env,self.b>=3)[0][2,2]
        self.assertTrue(signal())
        self.env[-1]=1500
        self.assertFalse(signal())
        self.env[-1]=0
        self.assertTrue(signal())
        self.b[:]=0
        self.b[2,2]=2
        self.assertFalse(signal())

    def test_ir(self):
        self.sat[[1,3]]=np.nan
        self.sat[0]=110
        self.sat[2,1,1]=np.nan
        self.env[1,2,1]=45
        self.b[3,3]=255
        p,v,c,i=s.band(self.b,self.r,self.sat,self.env,self.b>=3)
        self.assertTrue(p[2,2] and i[2,2])
        self.assertFalse(v[1,1] or p[1,1] or p[2,1] or i[3,3])
        self.assertFalse(v[0,0])

    def test_dry(self):
        self.b[2,2]=3
        self.sat[:]=np.array([85.,2.,-7.,-1.])[:,None,None]
        self.env[:3]=np.array([65.,55.,-2.])[:,None,None]
        self.assertFalse(s.band(self.b,self.r,self.sat,self.env,self.b>=3)[0][2,2])
        self.sat[1]=np.nan
        self.assertTrue(s.band(self.b,self.r,self.sat,self.env,self.b>=3)[0][2,2])

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            for stamp in ("202612160530","202612160500"):
                p=Path(d)/(stamp+"ir.png")
                p.write_bytes(png((120,120,120,255)))
            imgs=s.imagery(d,self.t)
            self.assertTrue(np.isnan(imgs[1]).all() and np.isnan(imgs[3]).all())
            p.unlink()
            with self.assertRaises(FileNotFoundError):
                s.imagery(d,self.t)

    def test_old_cache_and_scores(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            old=np.zeros((4,5,5),dtype="u1")
            old[0]=self.b
            new=np.ones_like(old)
            f.save(root/"202612160600.npz",initial=self.r,**{"240":old,"s240":new})
            self.r[2,2]=.2
            rec=f.verify(root,self.t+timedelta(hours=4),self.r,self.b==2)
            row=next(iter(rec.values()))
            self.assertEqual(row[18:24],[25,1,0,0,1,24])
            self.assertFalse(f.eligible([row[:18],row]*3))

    def test_previous(self):
        from schimb import apply_products
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cache=root/"radar_cache"
            current=cache/"inst_pagina"
            current.mkdir(parents=True)
            (current/"index.js").write_text("1")
            for _ in range(2):
                new=root/"_produse/radar_cache/inst_pagina"
                new.mkdir(parents=True)
                (new/"index.js").write_text("2")
                (root/"_produse/complet").touch()
                self.assertTrue(apply_products(root))
                self.assertEqual((cache/"inst_anterior/index.js").read_text(),"1")
                self.assertEqual((current/"index.js").read_text(),"2")
            xy=np.indices((5,5),dtype="f")
            tracks={240:(xy,xy*0,self.b)}
            with patch.object(f,"profiles",side_effect=[ValueError(),lambda lead:self.env]) as profiles, \
                 patch.object(s,"imagery",return_value=[]),patch.object(f,"signals",return_value=self.sat):
                f.run(cache,self.t,(self.r,self.r),tracks,self.r,(0,0),8,root)
                self.assertEqual(profiles.call_args.args[0],cache/"inst_anterior")
                self.assertEqual(profiles.call_args.args[1],self.t)
                self.assertTrue((cache/"fuziune_v1/202612160600.npz").exists())
