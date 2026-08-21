import unittest
from pathlib import Path

from openeda.sdc import parse_sdc


ROOT = Path(__file__).resolve().parents[1]


class SDCTests(unittest.TestCase):
    def test_parse_supported_subset(self):
        c = parse_sdc(ROOT / "examples" / "constraints.sdc")
        self.assertEqual(c.clock_name, "core_clk")
        self.assertAlmostEqual(c.clock_period, 1.0)
        self.assertEqual(c.input_delays, {"a": 0.05, "b": 0.05, "c": 0.02})
        self.assertEqual(c.output_delays, {"y": 0.10})


if __name__ == "__main__":
    unittest.main()


class SDCPhase3Tests(unittest.TestCase):
    def test_clock_port_and_uncertainty(self):
        c = parse_sdc(ROOT / "examples" / "seq_constraints.sdc")
        self.assertEqual(c.clock_port, "clk")
        self.assertEqual(c.clock_name, "core_clk")
        self.assertAlmostEqual(c.clock_uncertainty, 0.01)


class SDCAdvancedTests(unittest.TestCase):
    def test_multiclock_exceptions_and_derates(self):
        c = parse_sdc(ROOT / "examples" / "multiclock_constraints.sdc")
        self.assertEqual(set(c.clocks), {"A", "B"})
        self.assertEqual(c.clocks["A"].period, 1.0)
        self.assertEqual(c.clocks["B"].period, 1.5)
        self.assertTrue(c.advanced)
        self.assertTrue(c.is_clock_pair_cut("A", "B"))
        self.assertEqual(c.multicycle(launch_clock="A", capture_clock="A", startpoint=None, endpoint=None, check="setup"), 2)
        self.assertAlmostEqual(c.derates.cell_early, 0.90)
        self.assertAlmostEqual(c.derates.cell_late, 1.10)
        self.assertAlmostEqual(c.derates.net_early, 0.95)
        self.assertAlmostEqual(c.derates.net_late, 1.05)
        self.assertAlmostEqual(c.clock_uncertainty_for("A"), 0.01)
        self.assertAlmostEqual(c.clock_uncertainty_for("B"), 0.02)

    def test_generated_clock_period(self):
        c = parse_sdc(ROOT / "examples" / "generated_clock_constraints.sdc")
        self.assertTrue(c.clocks["div2_clk"].generated)
        self.assertAlmostEqual(c.clocks["div2_clk"].period, 2.0)
        self.assertTrue(c.is_false_path(launch_clock="root_clk", capture_clock="div2_clk", startpoint=None, endpoint=None, check="setup"))


class SDCValidationTests(unittest.TestCase):
    def test_multiclock_sdc_validates_against_netlist(self):
        from openeda.netlist import Netlist
        from openeda.sdc import validate_sdc
        c = parse_sdc(ROOT / "examples" / "multiclock_constraints.sdc")
        nl = Netlist.from_json(ROOT / "examples" / "multiclock_netlist.json")
        self.assertTrue(validate_sdc(c, nl).ready)
