import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from openeda.power import parse_vcd_activity, estimate_dynamic_power

ROOT = Path(__file__).resolve().parents[1]

class PowerTests(unittest.TestCase):
    def test_vcd_activity(self):
        a = parse_vcd_activity(ROOT / "examples/full/activity.vcd", clock_frequency_hz=100e6)
        self.assertEqual(a.signals, 2)
        self.assertGreater(a.toggles, 0)
        self.assertGreater(a.average_activity_factor, 0)

    def test_equivalent_binary_vcd_spellings_do_not_inflate_activity(self):
        data = """$timescale 1 ns $end
$scope module dut $end
$var wire 4 a bus [3:0] $end
$var wire 4 a bus_alias [3:0] $end
$var wire 1 ! flag $end
$upscope $end
$enddefinitions $end
#0
b1 a
X!
#10
b0001 a
x!
#20
bX0 a
#30
bxxx0 a
#40
b0X0 a
#50
b00x0 a
#60
bZ1 a
#70
bzzz1 a
#80
b0010 a
#100
"""
        with TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.vcd"
            path.write_text(data, encoding="ascii")
            result = parse_vcd_activity(path, clock_frequency_hz=100e6)
        self.assertEqual(result.signals, 2)  # the alias is not another net
        self.assertEqual(result.toggles, 4)  # 0001, xxx0, 00x0, zzz1, 0010
        self.assertAlmostEqual(result.duration_seconds, 100e-9)
        self.assertAlmostEqual(result.average_activity_factor, 0.2)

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
