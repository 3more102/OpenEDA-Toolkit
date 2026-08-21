import unittest
from pathlib import Path

from openeda.netlist import Netlist
from openeda.sdc import parse_sdc
from openeda.sta import TimingLibrary, analyze_multiclock_timing

ROOT = Path(__file__).resolve().parents[1]


class MultiClockSTATests(unittest.TestCase):
    def test_domain_aware_exceptions_multicycle_and_ocv(self):
        nl = Netlist.from_json(ROOT / "examples" / "multiclock_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "mini_cells.lib")
        sdc = parse_sdc(ROOT / "examples" / "multiclock_constraints.sdc")
        result = analyze_multiclock_timing(nl, lib, sdc, wire_delay=0.01, wire_delay_min=0.01)

        self.assertEqual(result.clock_domains["ff_a_launch"], "A")
        self.assertEqual(result.clock_domains["ff_a_capture"], "A")
        self.assertEqual(result.clock_domains["ff_b_capture"], "B")
        self.assertTrue(any(x["launch_clock"] == "A" and x["capture_clock"] == "B" for x in result.cut_paths))
        same_setup = [x for x in result.setup_checks if x.cell == "ff_a_capture" and x.launch_clock == "A" and x.kind == "setup"][0]
        self.assertEqual(same_setup.multicycle, 2)
        self.assertGreater(same_setup.slack, 1.0)
        self.assertTrue(result.met_timing)
        self.assertEqual(result.derates["cell_late"], 1.10)


if __name__ == "__main__":
    unittest.main()
