import json
import tempfile
import unittest
from pathlib import Path

from openeda.plugins import load_plugin, discover_plugins
from openeda.plugin_runner import run_plugin_pipeline
from openeda.flow import run_flow


PLUGIN_TEXT = '''\nfrom pathlib import Path\n\ndef audit(ctx, cfg):\n    out = ctx.artifacts_dir / "audit.txt"\n    text = str(cfg.get("message", "ok"))\n    out.write_text(text, encoding="utf-8")\n    return {"success": True, "message": text, "artifact": str(out)}\n\ndef check(ctx, cfg):\n    return {"success": bool(cfg.get("pass", True)), "value": cfg.get("value", 0)}\n\nOPENEDA_PLUGIN = {\n  "name": "demo", "version": "1.2.3", "api_version": "1",\n  "description": "test plugin",\n  "stages": {"audit": audit, "check": check}\n}\n'''


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.plugin = self.root / "demo_plugin.py"
        self.plugin.write_text(PLUGIN_TEXT, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_and_discover(self):
        p = load_plugin(self.plugin)
        self.assertEqual(p.name, "demo")
        self.assertEqual(p.version, "1.2.3")
        self.assertEqual(sorted(p.stages), ["audit", "check"])
        self.assertEqual(discover_plugins([self.plugin])["demo"].api_version, "1")

    def test_pipeline_dependency_order_and_cache(self):
        inp = self.root / "input.txt"; inp.write_text("a", encoding="utf-8")
        cfg = {
            "paths": [str(self.plugin)],
            "stages": [
                {"id": "first", "plugin": "demo", "stage": "audit", "config": {"message": "hello"}, "inputs": [str(inp)]},
                {"id": "second", "plugin": "demo", "stage": "check", "depends_on": ["first"], "config": {"value": 7}},
            ],
        }
        r1 = run_plugin_pipeline(project_dir=self.root, build_dir=self.root / "build", report={}, config=cfg)
        self.assertTrue(r1["success"])
        self.assertEqual(r1["order"], ["first", "second"])
        self.assertFalse(r1["stages"]["first"]["cached"])
        r2 = run_plugin_pipeline(project_dir=self.root, build_dir=self.root / "build", report={}, config=cfg)
        self.assertTrue(r2["stages"]["first"]["cached"])
        self.assertTrue(r2["stages"]["second"]["cached"])

    def test_input_hash_invalidates_cache(self):
        inp = self.root / "input.txt"; inp.write_text("a", encoding="utf-8")
        cfg = {"paths":[str(self.plugin)],"stages":[{"id":"x","plugin":"demo","stage":"audit","inputs":[str(inp)]}]}
        a = run_plugin_pipeline(project_dir=self.root, build_dir=self.root/"build", report={}, config=cfg)
        inp.write_text("b", encoding="utf-8")
        b = run_plugin_pipeline(project_dir=self.root, build_dir=self.root/"build", report={}, config=cfg)
        self.assertNotEqual(a["stages"]["x"]["cache_key"], b["stages"]["x"]["cache_key"])
        self.assertFalse(b["stages"]["x"]["cached"])

    def test_cycle_is_rejected(self):
        cfg={"paths":[str(self.plugin)],"stages":[
            {"id":"a","plugin":"demo","stage":"audit","depends_on":["b"]},
            {"id":"b","plugin":"demo","stage":"check","depends_on":["a"]},
        ]}
        with self.assertRaisesRegex(ValueError,"cycle"):
            run_plugin_pipeline(project_dir=self.root,build_dir=self.root/"build",report={},config=cfg)

    def test_required_failure_propagates_to_flow(self):
        project = self.root / "project.json"
        project.write_text(json.dumps({
            "name":"plugin-flow", "build_dir":"build-flow", "sources":[],
            "plugins":{"paths":[str(self.plugin)],"stages":[{"id":"gate","plugin":"demo","stage":"check","config":{"pass":False},"required":True}]}
        }), encoding="utf-8")
        report = run_flow(project)
        self.assertFalse(report["success"])
        self.assertFalse(report["stages"]["plugin:gate"]["success"])

    def test_api_mismatch_rejected(self):
        bad=self.root/"bad.py"
        bad.write_text('OPENEDA_PLUGIN={"name":"bad","version":"1","api_version":"99","stages":{"x":lambda c,k:{}}}',encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"supports API"):
            load_plugin(bad)


if __name__ == "__main__":
    unittest.main()
