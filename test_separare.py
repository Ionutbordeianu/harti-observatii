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

    @patch.dict(os.environ,{'RADAR_SEPARAT':'1'})
    def test_publicare_comuna(self):
        case=test_publicare.Publicare('test_succesiune')
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.publish('radar_galati')
        self.assertTrue({'data/meta.js','data/stations.js','radar/frames.js','instabilitate/index.js'}<=case.live.keys())
        self.assertNotIn('data/vechi.js',case.live)
