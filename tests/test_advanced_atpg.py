import unittest
from pathlib import Path

from openeda.atpg import generate_transition_tests, generate_bridging_tests
from openeda.netlist import Netlist

ROOT = Path(__file__).resolve().parents[1]


class AdvancedATPGTests(unittest.TestCase):
    def setUp(self):
        self.nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")

    def test_transition_fault_generation(self):
        result = generate_transition_tests(self.nl, max_exhaustive_inputs=4, max_patterns=128)
        self.assertEqual(result.fault_model, "transition")
        self.assertEqual(result.total_faults, 12)
        self.assertGreater(result.detected_faults, 0)
        self.assertGreater(result.coverage_percent, 70.0)
        self.assertGreater(len(result.patterns), 0)
        payload = result.to_dict()
        self.assertEqual(payload["schema"], "openeda-atpg-v2")
        self.assertIn("launch_inputs", payload["patterns"][0])

    def test_bridging_fault_generation_explicit_pairs(self):
        result = generate_bridging_tests(
            self.nl,
            bridge_pairs=[("n1", "n2"), ("n2", "y")],
            max_exhaustive_inputs=8,
        )
        self.assertEqual(result.fault_model, "bridging")
        self.assertEqual(result.total_faults, 4)
        self.assertGreater(result.detected_faults, 0)
        self.assertGreater(len(result.patterns), 0)

    def test_bridging_rejects_unknown_net(self):
        with self.assertRaises(ValueError):
            generate_bridging_tests(self.nl, bridge_pairs=[("n1", "missing")])


if __name__ == "__main__":
    unittest.main()
