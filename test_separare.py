import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from schimb import apply_products, stage
from publicare import incarca, observatii_complete, pastreaza
import test_publicare


class Flux(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        for f in ('radar/frames.js','radar_cache/obs_conv_1.npz','radar_cache/inst_pagina/index.js',
                  'radar_cache/instf_1.npz','data/meta.js','data/stations.js','index.html',
                  'qpe/ora.npz','github.txt','drumuri/index.js'):
            p = self.root/f
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text("inițial")

    def test_schimb(self):
        d=self.root
        stage(d)
        for f in ('radar/frames.js','radar_cache/obs_conv_1.npz','qpe/ora.npz','github.txt'):
            self.assertFalse((d/'_produse'/f).exists())
            (d/f).write_text('nou')
        (d/'radar_cache/instf_0.npz').touch()
        self.assertTrue(apply_products(d))
        self.assertFalse((d/'radar_cache/instf_0.npz').exists())
        self.assertTrue((d/'radar_cache/instf_1.npz').exists())
        self.assertEqual((d/'radar/frames.js').read_text(),'nou')
        self.assertEqual((d/'drumuri/index.js').read_text(),'inițial')
        self.assertFalse(apply_products(d))

    def test_set_vechi(self):
        """22.12.2026: un set din 18.12, fără dată, a înlocuit drumurile și arhivele."""
        import time
        for stamp in ('1','%.0f'%(time.time()-7*3600),''):
            stage(self.root)
            (self.root/'_produse/complet').write_text(stamp)
            (self.root/'drumuri').mkdir(exist_ok=True)
            (self.root/'drumuri/index.js').write_text('actual')
            self.assertFalse(apply_products(self.root))
            self.assertEqual((self.root/'drumuri/index.js').read_text(),'actual')
        stage(self.root)
        self.assertTrue(apply_products(self.root))
        stage(self.root)
        (self.root/'_produse/complet').write_text('%.0f'%(time.time()-600))
        self.assertFalse(apply_products(self.root))

    def test_incomplet(self):
        (self.root/'_produse').mkdir()
        self.assertFalse(apply_products(self.root))
        (self.root/'data/meta.js').unlink()
        self.assertEqual(observatii_complete(self.root),[])
        retained=pastreaza({'data/stations.js':'vechi'},[(k,'') for k in ('radar.html','radar/harta_ro.js','radar/frames.js')],observatii=False)
        self.assertEqual(retained[0]['sha'],'vechi')

    def test_eroare_upload(self):
        def fail(_):
            raise RuntimeError('test')
        with self.assertRaises(RuntimeError):
            incarca(observatii_complete(self.root),set(),fail)

    def test_limitare(self):
        raspuns=iter([RuntimeError('403 secondary rate limit')]+['x']*9)
        def up(_):
            v=next(raspuns)
            if isinstance(v,Exception):
                raise v
            return v
        intrari,n=incarca(observatii_complete(self.root),set(),up,pauza=0)
        self.assertEqual(n,3)
        self.assertEqual(len(intrari),3)

    @patch.dict(os.environ,{'RADAR_SEPARAT':'1'})
    def test_doi_editori(self):
        """Radarul nu readuce observații vechi peste cele publicate de obs_harti.py, nici invers."""
        case=test_publicare.Publicare('test_succesiune')
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.publish('radar_galati')
        self.assertEqual(case.live['data/vechi.js'],'old')
        case.live['data/meta.js']='publicat de observații'
        case.publish('radar_galati')
        self.assertEqual(case.live['data/meta.js'],'publicat de observații')
        case.live['radar/frames.js']='publicat de radar'
        case.publish('obs_harti')
        self.assertEqual(case.live['radar/frames.js'],'publicat de radar')
        self.assertNotIn('data/vechi.js',case.live)
        self.assertEqual(case.live['alte/fisiere'],'static')
