"""Simularea locală a publicării, fără rețea sau fișiere meteo reale."""
import ast
import base64
import hashlib
import logging
import os
from pathlib import Path
import tempfile
import unittest
import unittest.mock
from unittest.mock import Mock



class Publicare(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.live = {"alte/fisiere": "static", "data/vechi.js": "old"}
        self.head = "initial"
        self.truncated = False
        self.conflict = False
        self.paths = {"index.html", "portal.html", "data/meta.js", "data/stations.js",
                      "radar.html", "radar/frames.js", "radar/harta_ro.js", "satelit.html",
                      "meteograma.html", "meteograme.html", "merge.html", "sezonier.html",
                      "radar_cache/inst_pagina/index.js", "aplicatie/index.html"}
        for path in self.paths:
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(path)

    def gh(self, conf, method, path, data=None, **options):
        self.assertNotEqual(method, "PATCH", "ramura nu se mai mută fără comparare")
        if path == "/graphql":
            if "query($o" in data["query"]:
                return {"data": {"repository": {"id": "R"}}}
            u, = data["variables"]["u"]
            if u["beforeOid"] != self.head:
                return {"data": {"updateRefs": None}, "errors": [{"message": "nu se potrivește"}]}
            self.head, self.live = u["afterOid"], self.pending
            return {"data": {"updateRefs": {"clientMutationId": None}}}
        if method == "GET":
            if path == "/pages":
                return {}
            if path.startswith("/git/refs/"):
                return {"object": {"sha": self.head}}
            if path.startswith("/git/commits/"):
                return {"tree": {"sha": "tree"}}
            if path.startswith("/git/trees/"):
                return {"truncated": self.truncated, "tree": [
                    {"type": "blob", "path": k, "sha": v} for k, v in self.live.items()]}
        if path == "/git/trees":
            self.pending = {e["path"]: e["sha"] for e in data["tree"]}
            self.assertEqual(len(self.pending), len(data["tree"]))
        elif path == "/git/commits" and self.conflict:
            self.head += "x"
        return {"sha": self.head + "1"}

    def publish(self, name):
        acum = unittest.mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
        with acum:
            self._publish(name)

    def _publish(self, name):
        # Izolează funcția reală de importurile științifice și de rețea.
        p = Path(__file__).with_name(name + ".py")
        f = next(n for n in ast.parse(p.read_text(encoding="utf-8")).body
                 if isinstance(n, ast.FunctionDef) and n.name == "publish")
        conf = lambda: {"repo": "test/local"}
        env = dict(HERE=str(self.root), DATA=str(self.root / "data"),
                   CACHE=str(self.root / "radar_cache"), OUT=str(self.root / "radar"),
                   GH_MARK=str(self.root / "mark"), gh=self.gh, gh_conf=conf, gh_config=conf,
                   os=os, hashlib=hashlib, base64=base64, time=Mock(), log=logging.getLogger())
        exec(compile(ast.Module(body=[f], type_ignores=[]), str(p), "exec"), env)
        env["publish"](*([True] if name == "obs_harti" else []))

    def test_succesiune(self):
        for name in ("radar_galati", "obs_harti", "obs_harti", "radar_galati"):
            self.publish(name)
            self.assertTrue({"satelit.html", "merge.html", "meteograma.html", "sezonier.html",
                             "instabilitate/index.js", "alte/fisiere", "portal.html"} <= self.live.keys())
        self.assertIn("data/stations.js", self.live)
        self.assertNotIn("data/vechi.js", self.live)

    def test_arbore_incomplet(self):
        self.truncated = True
        for name in ("obs_harti", "radar_galati"):
            with self.assertRaises(RuntimeError):
                self.publish(name)
        self.assertEqual(self.head, "initial")

    def test_conflict(self):
        self.conflict = True
        for name in ("obs_harti", "radar_galati"):
            with self.assertRaises(RuntimeError):
                self.publish(name)
        self.assertFalse((self.root / "mark").exists())

    def test_lipsa_statii(self):
        (self.root / "data/stations.js").unlink()
        with self.assertRaises(RuntimeError):
            self.publish("obs_harti")

    def test_cache_partial(self):
        self.live["instabilitate/index.js"] = "previous"
        (self.root / "radar_cache/inst_pagina/index.js").unlink()
        self.publish("radar_galati")
        self.assertEqual(self.live["instabilitate/index.js"], "previous")


if __name__ == "__main__":
    unittest.main()
