import unittest
from pathlib import Path

from openeda.netlist import Netlist
from openeda.sdc import parse_sdc
from openeda.sta import TimingLibrary, analyze_timing, analyze_multiclock_timing

ROOT = Path(__file__).resolve().parents[1]


class SignoffTimingTests(unittest.TestCase):
    def test_liberty_async_and_clock_integrity_checks(self):
        lib = TimingLibrary.from_liberty(ROOT / "examples/signoff_checks.lib")
        kinds = {c.kind for c in lib.checks_for("DFFR")}
        self.assertTrue({"setup", "hold", "recovery", "removal"}.issubset(kinds))
        cell = lib.cells["DFFR"]
        self.assertEqual(cell.min_pulse_width["CLK"]["high"], 0.45)
        self.assertEqual(cell.min_pulse_width["CLK"]["low"], 0.35)
        self.assertEqual(cell.min_period["CLK"], 0.80)

    def test_recovery_removal_and_pulse_width_analysis(self):
        nl = Netlist.from_json(ROOT / "examples/signoff_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples/signoff_checks.lib")
        sdc = parse_sdc(ROOT / "examples/signoff_constraints.sdc")
        clock = sdc.clocks["core_clk"]
        self.assertEqual(clock.waveform, (0.0, 0.4))
        result = analyze_timing(
            nl,
            lib,
            clock_period=clock.period,
            clock_port="clk",
            input_delays=sdc.input_delays,
            output_delays=sdc.output_delays,
            clock_waveform=clock.waveform,
        )
        self.assertEqual(len(result.recovery_checks), 1)
        self.assertEqual(len(result.removal_checks), 1)
        self.assertEqual(len(result.pulse_width_checks), 2)
        self.assertEqual(len(result.min_period_checks), 1)
        high = next(c for c in result.pulse_width_checks if c.kind == "min_pulse_width_high")
        self.assertAlmostEqual(high.slack, -0.05)
        self.assertEqual(result.critical_check, "min_pulse_width_high")
        self.assertFalse(result.met_timing)

    def test_multiclock_engine_includes_async_and_integrity_checks(self):
        nl = Netlist.from_json(ROOT / "examples/signoff_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples/signoff_checks.lib")
        sdc = parse_sdc(ROOT / "examples/signoff_constraints.sdc")
        result = analyze_multiclock_timing(nl, lib, sdc)
        kinds = {c.kind for c in result.checks}
        self.assertTrue({"setup", "hold", "recovery", "removal", "min_pulse_width_high", "min_pulse_width_low", "min_period"}.issubset(kinds))
        self.assertEqual(result.to_dict()["critical_check"], "min_pulse_width_high")


if __name__ == "__main__":
    unittest.main()
