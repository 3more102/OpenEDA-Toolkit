import unittest
from pathlib import Path
from openeda.power import parse_vcd_activity, estimate_dynamic_power

ROOT = Path(__file__).resolve().parents[1]

class PowerTests(unittest.TestCase):
    def test_vcd_activity(self):
        a = parse_vcd_activity(ROOT / "examples/full/activity.vcd", clock_frequency_hz=100e6)
        self.assertEqual(a.signals, 2)
        self.assertGreater(a.toggles, 0)
        self.assertGreater(a.average_activity_factor, 0)

    def test_dynamic_power_equation(self):
        p = estimate_dynamic_power(voltage=1.0, frequency_hz=100e6, effective_capacitance_f=20e-12, activity_factor=0.25, static_power_w=0.001)
        self.assertAlmostEqual(p.dynamic_power_w, 0.0005)
        self.assertAlmostEqual(p.total_power_w, 0.0015)

if __name__ == "__main__": unittest.main()

class SAIFPowerTests(unittest.TestCase):
    def test_saif_activity(self):
        from openeda.power import parse_saif_activity
        a = parse_saif_activity(ROOT / "examples/full/activity.saif", clock_frequency_hz=100e6)
        self.assertEqual(a.signals, 2)
        self.assertEqual(a.toggles, 16)
        self.assertAlmostEqual(a.duration_seconds, 100e-9)
        self.assertAlmostEqual(a.average_activity_factor, 0.8)
