import json
import unittest
from pathlib import Path

from openeda.atpg import generate_stuck_at_tests
from openeda.netlist import Netlist

ROOT = Path(__file__).resolve().parents[1]


class ATPGTests(unittest.TestCase):
    def test_comb_stuck_at_coverage(self):
        nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")
        result = generate_stuck_at_tests(nl, max_exhaustive_inputs=8)
        self.assertEqual(result.total_faults, 12)
        self.assertEqual(result.detected_faults, 12)
        self.assertAlmostEqual(result.coverage_percent, 100.0)
        self.assertGreater(len(result.patterns), 0)
        self.assertLessEqual(len(result.patterns), 8)

    def test_report_is_json_serializable(self):
        nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")
        report = generate_stuck_at_tests(nl).to_dict()
        payload = json.dumps(report)
        self.assertIn("openeda-atpg-v1", payload)


if __name__ == "__main__":
    unittest.main()
