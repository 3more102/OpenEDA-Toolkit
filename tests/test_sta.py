import unittest
from pathlib import Path

from openeda.netlist import Netlist
from openeda.sta import TimingLibrary, analyze_timing


ROOT = Path(__file__).resolve().parents[1]
NETLIST = ROOT / "examples" / "comb_netlist.json"
LIB = ROOT / "examples" / "timing_lib.json"


class STATests(unittest.TestCase):
    def test_combinational_sta(self):
        nl = Netlist.from_json(NETLIST)
        lib = TimingLibrary.from_json(LIB)
        result = analyze_timing(
            nl,
            lib,
            1.0,
            input_delays={"a": 0.05, "b": 0.05, "c": 0.02},
            output_delays={"y": 0.10},
            wire_delay=0.01,
        )
        # b -> AND2(B,Y) -> INV -> OR2(A,Y), including four 0.01 net edges.
        self.assertAlmostEqual(result.arrivals["port:y"], 0.37, places=9)
        self.assertAlmostEqual(result.required["port:y"], 0.90, places=9)
        self.assertAlmostEqual(result.worst_slack, 0.53, places=9)
        self.assertTrue(result.met_timing)
        self.assertEqual(result.critical_path[0], "port:b")
        self.assertEqual(result.critical_path[-1], "port:y")

    def test_slew_load_table_aware_sta(self):
        nl = Netlist.from_json(ROOT / "examples" / "table_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "table_cells.lib")
        result = analyze_timing(nl, lib, 1.0, input_slews={"a":0.055}, output_loads={"y":0.055})
        self.assertTrue(result.table_interpolation)
        self.assertAlmostEqual(result.arrivals["port:y"], 0.065, places=9)
        self.assertAlmostEqual(result.slews["port:y"]["late"], 0.055, places=9)

    def test_timing_failure_exit_condition(self):
        nl = Netlist.from_json(NETLIST)
        lib = TimingLibrary.from_json(LIB)
        result = analyze_timing(nl, lib, 0.20, wire_delay=0.01)
        self.assertFalse(result.met_timing)
        self.assertLess(result.worst_slack, 0)

    def test_cycle_is_rejected(self):
        data = {
            "name": "cycle",
            "ports": {},
            "cell_types": {"INV": {"inputs": ["A"], "outputs": ["Y"]}},
            "cells": [
                {"name": "u0", "type": "INV", "connections": {"A": "n1", "Y": "n0"}},
                {"name": "u1", "type": "INV", "connections": {"A": "n0", "Y": "n1"}}
            ]
        }
        nl = Netlist.from_dict(data)
        lib = TimingLibrary.from_dict({"cells": {"INV": {"arcs": [{"from": "A", "to": "Y", "delay": 0.1}]}}})
        with self.assertRaisesRegex(ValueError, "cycle"):
            analyze_timing(nl, lib, 1.0)


if __name__ == "__main__":
    unittest.main()


class SequentialSTATests(unittest.TestCase):
    def test_setup_hold_and_clock_propagation(self):
        nl = Netlist.from_json(ROOT / "examples" / "seq_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "mini_cells.lib")
        result = analyze_timing(
            nl,
            lib,
            1.0,
            input_delays={"a": 0.05},
            output_delays={"y": 0.10},
            wire_delay=0.01,
            wire_delay_min=0.01,
            clock_port="clk",
            clock_uncertainty=0.01,
        )
        self.assertTrue(result.met_timing)
        self.assertEqual(len(result.setup_checks), 1)
        self.assertEqual(len(result.hold_checks), 1)
        self.assertAlmostEqual(result.clock_arrivals["pin:ff_launch/CLK"]["late"], 0.05, places=9)
        self.assertAlmostEqual(result.clock_arrivals["pin:ff_capture/CLK"]["early"], 0.06, places=9)
        self.assertAlmostEqual(result.arrivals["pin:ff_capture/D"], 0.35, places=9)
        self.assertAlmostEqual(result.min_arrivals["pin:ff_capture/D"], 0.20, places=9)
        self.assertAlmostEqual(result.setup_checks[0].slack, 0.60, places=9)
        self.assertAlmostEqual(result.hold_checks[0].slack, 0.06, places=9)
        self.assertAlmostEqual(result.worst_slack, 0.06, places=9)
        self.assertEqual(result.critical_check, "hold")
        self.assertEqual(result.critical_path[0], "port:clk")
        self.assertEqual(result.critical_path[-1], "pin:ff_capture/D")

    def test_sequential_requires_clock_port(self):
        nl = Netlist.from_json(ROOT / "examples" / "seq_netlist.json")
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "mini_cells.lib")
        with self.assertRaisesRegex(ValueError, "clock_port"):
            analyze_timing(nl, lib, 1.0)
