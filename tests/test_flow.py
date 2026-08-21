import unittest
from pathlib import Path

from openeda.flow import run_flow


ROOT = Path(__file__).resolve().parents[1]


class FlowTests(unittest.TestCase):
    def test_phase2_flow_includes_sta(self):
        report = run_flow(ROOT / "examples" / "project_phase2.json")
        self.assertTrue(report["success"])
        self.assertIsNotNone(report["sta"])
        self.assertTrue(report["sta"]["met_timing"])
        self.assertAlmostEqual(report["sta"]["worst_slack"], 0.53, places=9)


if __name__ == "__main__":
    unittest.main()


class Phase3FlowTests(unittest.TestCase):
    def test_phase3_flow_uses_liberty_and_sequential_sta(self):
        report = run_flow(ROOT / "examples" / "project_phase3.json")
        self.assertTrue(report["success"])
        self.assertEqual(report["sta"]["critical_check"], "hold")
        self.assertAlmostEqual(report["sta"]["worst_hold_slack"], 0.06, places=9)


class DFTFlowTests(unittest.TestCase):
    def test_dft_flow_emits_json_and_verilog(self):
        report = run_flow(ROOT / "examples" / "dft_project.json")
        self.assertTrue(report["success"])
        stage = report["stages"]["dft_scan"]
        self.assertEqual(stage["replaced_cells"], 2)
        self.assertTrue(Path(stage["outputs"]["json"]).exists())
        self.assertTrue(Path(stage["outputs"]["verilog"]).exists())

class ATPGFlowTests(unittest.TestCase):
    def test_atpg_stage_and_qor_summary(self):
        import json, tempfile
        from pathlib import Path
        from openeda.flow import run_flow
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cfg = td / "project.json"
            cfg.write_text(json.dumps({
                "name": "atpg-flow",
                "top": "comb_path_demo",
                "sources": [],
                "build_dir": str(td / "build"),
                "atpg": {
                    "enabled": True,
                    "netlist": str(root / "examples/comb_netlist.json"),
                    "min_coverage": 100.0
                },
                "report": str(td / "report.json")
            }), encoding="utf-8")
            report = run_flow(cfg)
            self.assertTrue(report["success"])
            self.assertEqual(report["stages"]["atpg"]["coverage_percent"], 100.0)
            self.assertEqual(report["qor"]["atpg"]["coverage_percent"], 100.0)
            self.assertTrue(Path(report["stages"]["atpg"]["report"]).exists())
