import unittest
from pathlib import Path

from openeda.power import parse_saif_activity, estimate_hierarchical_power

ROOT = Path(__file__).resolve().parents[1]


class HierarchicalPowerTests(unittest.TestCase):
    def test_saif_preserves_instance_scopes(self):
        activity = parse_saif_activity(ROOT / "examples/full/hier_activity.saif", clock_frequency_hz=100e6)
        self.assertIn("top", activity.scopes)
        self.assertIn("top/dsp", activity.scopes)
        self.assertIn("top/ctrl", activity.scopes)
        self.assertEqual(activity.scopes["top/dsp"]["toggles"], 16)
        self.assertEqual(activity.scopes["top/dsp"]["signals"], 2)

    def test_hierarchical_power_uses_scope_activity(self):
        activity = parse_saif_activity(ROOT / "examples/full/hier_activity.saif", clock_frequency_hz=100e6)
        report = estimate_hierarchical_power(
            activity,
            voltage=1.0,
            frequency_hz=100e6,
            capacitance_by_scope_f={"top/dsp": 2e-12, "top/ctrl": 1e-12},
        )
        self.assertEqual(report["schema"], "openeda-hierarchical-power-v1")
        self.assertGreater(report["scopes"]["top/dsp"]["dynamic_power_w"], report["scopes"]["top/ctrl"]["dynamic_power_w"])
        self.assertGreater(report["total_power_w"], 0)


if __name__ == "__main__":
    unittest.main()
