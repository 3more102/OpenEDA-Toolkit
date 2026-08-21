import unittest
from pathlib import Path
from openeda.flow import run_flow
from openeda.pdk import PDKManifest

ROOT = Path(__file__).resolve().parents[1]

class FullFlowTests(unittest.TestCase):
    def test_pdk_manifest_resolves(self):
        p = PDKManifest.from_json(ROOT / "examples/full/pdk.json")
        self.assertEqual(p.site, "CoreSite")
        self.assertTrue(p.liberties[0].endswith("mini_cells.lib"))

    def test_full_dry_run_flow(self):
        r = run_flow(ROOT / "examples/full_project.json")
        self.assertTrue(r["success"])
        self.assertEqual(r["schema"], "openeda-flow-v1")
        self.assertTrue(r["stages"]["synthesis"]["dry_run"])
        self.assertTrue(r["stages"]["physical_design"]["dry_run"])
        self.assertIn("power", r["stages"])
        self.assertTrue(r["stages"]["streamout"]["dry_run"])
        self.assertTrue(r["stages"]["drc"]["dry_run"])
        self.assertTrue(r["stages"]["lvs_extract"]["dry_run"])
        self.assertTrue(r["stages"]["lvs"]["dry_run"])
        self.assertIn("ir_drop_report", r["stages"]["physical_design"]["outputs"])
        self.assertIn("antenna_report", r["stages"]["physical_design"]["outputs"])
        self.assertTrue(r["stages"]["post_route_sta"]["skipped"])
        self.assertTrue(Path(r["run_manifest"]).exists())
        self.assertTrue(Path(r["html_report"]).exists())

if __name__ == "__main__": unittest.main()
