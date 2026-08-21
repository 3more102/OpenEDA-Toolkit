import unittest
from pathlib import Path

from openeda.netlist import Netlist
from openeda.sdc import parse_sdc
from openeda.sta import AOCVProfile, TimingLibrary, analyze_timing, analyze_multiclock_timing

ROOT = Path(__file__).resolve().parents[1]


class VariationTests(unittest.TestCase):
    def test_stage_based_aocv_changes_combinational_delay(self):
        nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")
        lib = TimingLibrary.from_json(ROOT / "examples/timing_lib.json")
        profile = AOCVProfile.from_json(ROOT / "examples/aocv.json")
        base = analyze_timing(nl, lib, 1.0)
        varied = analyze_timing(nl, lib, 1.0, aocv=profile)
        self.assertLess(varied.worst_slack, base.worst_slack)
        self.assertEqual(varied.aocv["schema"], "openeda-aocv-v1")
        self.assertAlmostEqual(profile.factor("cell", "late", 1), 1.12)
        self.assertAlmostEqual(profile.factor("cell", "late", 99), 1.03)

    def test_crpr_recovers_common_clock_pessimism(self):
        nl = Netlist.from_json(ROOT / "examples/crpr_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples/mini_cells.lib")
        sdc = parse_sdc(ROOT / "examples/crpr_constraints.sdc")
        no_crpr = analyze_multiclock_timing(nl, lib, sdc, crpr=False)
        with_crpr = analyze_multiclock_timing(nl, lib, sdc, crpr=True)
        a = [c for c in no_crpr.setup_checks if c.cell == "ff_capture" and c.kind == "setup"][0]
        b = [c for c in with_crpr.setup_checks if c.cell == "ff_capture" and c.kind == "setup"][0]
        self.assertGreater(b.crpr, 0.0)
        self.assertGreater(b.slack, a.slack)
        self.assertTrue(with_crpr.crpr_enabled)


if __name__ == "__main__":
    unittest.main()
