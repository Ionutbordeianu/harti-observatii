from datetime import datetime, timezone
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import statii_fuziune as f


class Ground(unittest.TestCase):
    def setUp(self):
        self.st=[["a","Galați",28.,45.,1]]
        self.t=datetime(2026,12,16,10,tzinfo=timezone.utc)
        self.p={"actualizat":"16-12-2026&nbsp;ora&nbsp;12:00","fenomen_e":"ninsoare","nume":"GALATI"}
        self.data={"date":"2026-12-16T12:00:00+02:00","features":[
            {"geometry":{"coordinates":[3116945,5621521]},"properties":self.p}]}
        self.grid=(np.array([[45.,45.],[44.,44.]]),np.array([[28.,29.],[28.,29.]]))

    def test_exact(self):
        self.assertEqual(f.reports(self.data,self.st),(self.t,{"a":3}))
        for label,expected in [("burniță cu depunere de polei",6),("ploaie cu depunere de polei",4),
                               ("lapoviță",2),("ploaie",1)]:
            self.p["fenomen_e"]=label
            self.assertEqual(f.reports(self.data,self.st)[1],{"a":expected})
        self.p["actualizat"]="16-12-2026 ora 11:00"
        self.assertFalse(f.reports(self.data,self.st)[1])

    def test_unknown(self):
        for label in ["transport de zapada","indisponibil","ceață","polei"]:
            self.p["fenomen_e"]=label
            self.assertFalse(f.reports(self.data,self.st)[1])
        self.p["fenomen_e"]="ninsoare"
        self.st[0][2]=26.
        self.assertFalse(f.reports(self.data,self.st)[1])

    def test_counts(self):
        rows={"a":[1,1,0,0,0],"b":[0,0,1,1,0],"c":[0,1,1,1,4],"d":[1,1,1,1,2]}
        outside,inside=f.score(rows,{"a":0,"b":.1,"c":1,"d":None},{"a":1,"b":2,"c":6})
        self.assertEqual(outside[0],[2,1,0,1,0,0,0])
        self.assertEqual(inside[0],[1,0,0,0,1,1,0])
        self.assertEqual(inside[1][0][0]+outside[1][1][1]+outside[1][5][5],3)

    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"data").mkdir()
            (root/"data/stations.js").write_text("window.OBS_ST="+json.dumps({"st":self.st})+";")
            folder=root/"fuziune_v1"
            folder.mkdir()
            frame={}
            for m in [180,210,240]:
                frame[str(m)]=np.ones((4,2,2),'u1')
                frame["s"+str(m)]=np.zeros((4,2,2),'u1')
                frame["w"+str(m)]=np.full((2,2,2),int(m==210),'u1')
            path=folder/"202612160600.npz"
            np.savez(path,**frame)
            def run():
                f.run(root,root,self.t,self.grid,(0,0),8,fetch=False)
                return json.loads((folder/"statii.json").read_text())["2026-12-16T10"]["scores"]["240"][1][0]
            self.assertEqual(run()[0],0)
            path.unlink()
            (root/"arhiva_orara.json").write_text(json.dumps({"a":{"2026-12-16T10":[0,0,0,0,.2]}}))
            self.assertEqual(run(),[1,1,0,1,0,0,0])
            self.assertEqual(run(),run())
            with patch.object(f,"urlopen",side_effect=TimeoutError):
                f.run(root,root,self.t,self.grid,(0,0),8)
            self.assertEqual(run()[0],1)

    def test_missing(self):
        frame={}
        for m in [180,210,240]:
            frame[str(m)]=np.ones((4,2,2),'u1')
            frame["s"+str(m)]=np.ones((4,2,2),'u1')
            frame["w"+str(m)]=np.ones((2,2,2),'u1')
        frame["210"][0]=255
        data=list(f.extract(frame,self.t,[("a",0,0,0)]))
        self.assertEqual(data[-1][2]["a"],[0,None,None,1,1])
