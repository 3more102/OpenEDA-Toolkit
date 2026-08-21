import json
import tempfile
import unittest
from pathlib import Path

from openeda.flow import run_flow

ROOT = Path(__file__).resolve().parents[1]


class V15IntegratedFlowTests(unittest.TestCase):
    def test_si_transition_atpg_hier_power_and_history(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cfg = {
                "name": "v15-internal-demo",
                "build_dir": str(td / "build"),
                "atpg": {
                    "netlist": str(ROOT / "examples/comb_netlist.json"),
                    "fault_model": "transition",
                    "max_exhaustive_inputs": 4,
                    "max_patterns": 128,
                    "min_coverage": 90.0,
                    "out_dir": str(td / "atpg"),
                },
                "sta": {
                    "netlist": str(ROOT / "examples/comb_netlist.json"),
                    "library": str(ROOT / "examples/timing_lib.json"),
                    "clock_period": 1.0,
                    "spef": str(ROOT / "examples/coupled.spef"),
                    "spef_early_scale": 1.0,
                    "spef_late_scale": 1.0,
                    "si": {"enabled": True, "early_coupling_factor": 0.0, "late_coupling_factor": 2.0},
                },
                "power": {
                    "enabled": True,
                    "frequency_hz": 100e6,
                    "voltage": 1.0,
                    "effective_capacitance_f": 3e-12,
                    "saif": str(ROOT / "examples/full/hier_activity.saif"),
                    "hierarchical": {
                        "enabled": True,
                        "capacitance_by_scope_f": {"top/dsp": 2e-12, "top/ctrl": 1e-12},
                    },
                },
                "qor_history": {"path": str(td / "qor.jsonl"), "label": "v15"},
            }
            path = td / "project.json"
            path.write_text(json.dumps(cfg), encoding="utf-8")
            report = run_flow(path)
            self.assertTrue(report["success"])
            self.assertEqual(report["stages"]["atpg"]["fault_model"], "transition")
            self.assertGreaterEqual(report["stages"]["atpg"]["coverage_percent"], 90.0)
            self.assertEqual(report["sta"]["signal_integrity"]["coupling_pairs"], 1)
            self.assertIn("hierarchical", report["stages"]["power"])
            self.assertEqual(report["qor_history"]["entries"], 1)


if __name__ == "__main__":
    unittest.main()
