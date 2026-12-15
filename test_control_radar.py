import os
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import control_radar as cr


@patch.dict(os.environ, {"GITHUB_REPOSITORY":"org/meteo"})
class ControlRadar(unittest.TestCase):
    def setUp(self):
        self.job=dict(url="https://api.github.com/repos/org/meteo/actions/workflows/actualizare.yml/dispatches",
                      enabled=False,jobId=1,schedule={"minutes":[0],"timezone":"Europe/Bucharest"})
        self.history={"history":[{"date":10,"status":1,"httpStatus":204}]}

    def test_selectie(self):
        for jobs in ([],[self.job,self.job],[dict(self.job,url="https://example.com")]):
            with patch.object(cr,"api",return_value={"jobs":jobs}) as api:
                with self.assertRaises(SystemExit):
                    cr.main()
                api.assert_called_once_with("")

    def test_autorizare(self):
        self.history["history"][0]["httpStatus"]=401
        with patch.object(cr,"api",side_effect=[{"jobs":[self.job]},self.history]) as api:
            with self.assertRaises(SystemExit),redirect_stdout(io.StringIO()):
                cr.main()
            self.assertEqual(api.call_count,2)

    def test_programare(self):
        with patch.object(cr,"api",side_effect=[{"jobs":[self.job]},self.history,{}]) as api:
            with redirect_stdout(io.StringIO()):
                cr.main()
            path,change=api.call_args.args
            self.assertEqual(path,"/1")
            self.assertEqual(set(change),{"enabled","schedule"})
            self.assertTrue(change["enabled"])
            self.assertEqual(change["schedule"]["minutes"],list(range(0,60,5)))
            self.assertEqual(change["schedule"]["timezone"],"Europe/Bucharest")
