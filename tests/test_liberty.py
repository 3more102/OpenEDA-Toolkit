import unittest
from pathlib import Path

from openeda.sta import TimingLibrary


ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "examples" / "mini_cells.lib"


class LibertyTests(unittest.TestCase):
    def test_parse_liberty_timing_subset(self):
        lib = TimingLibrary.from_liberty(LIB)
        self.assertEqual(lib.time_unit_ns, 1.0)
        self.assertEqual(len(lib.cells), 5)
        self.assertEqual(lib.summary()["sequential_cells"], 1)

        and_arc = next(a for a in lib.arcs_for("AND2") if a.src == "A")
        self.assertAlmostEqual(and_arc.min_delay, 0.10)
        self.assertAlmostEqual(and_arc.delay, 0.20)

        dff = lib.cells["DFF"]
        c2q = next(a for a in dff.arcs if a.kind == "clock_to_q")
        self.assertAlmostEqual(c2q.min_delay, 0.04)
        self.assertAlmostEqual(c2q.delay, 0.08)
        setup = next(c for c in dff.checks if c.kind == "setup")
        hold = next(c for c in dff.checks if c.kind == "hold")
        self.assertAlmostEqual(setup.value, 0.10)
        self.assertAlmostEqual(hold.value, 0.05)


    def test_lookup_table_interpolation(self):
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "table_cells.lib")
        self.assertEqual(lib.capacitive_load_unit, "1pf")
        self.assertAlmostEqual(lib.cells["INV_T"].pin_capacitance["A"], 0.02)
        arc = lib.arcs_for("INV_T")[0]
        self.assertEqual(len(arc.delay_tables), 2)
        early, late, slew = arc.evaluate(input_slew=0.055, output_load=0.055)
        self.assertAlmostEqual(early, 0.055, places=9)
        self.assertAlmostEqual(late, 0.065, places=9)
        self.assertAlmostEqual(slew, 0.055, places=9)

    def test_liberty_json_round_trip(self):
        lib = TimingLibrary.from_liberty(LIB)
        clone = TimingLibrary.from_dict(lib.to_dict())
        self.assertEqual(clone.summary()["cells"], 5)
        self.assertEqual(clone.summary()["checks"], 2)


if __name__ == "__main__":
    unittest.main()


class LibertyPowerTests(unittest.TestCase):
    def test_internal_and_leakage_power_tables(self):
        lib = TimingLibrary.from_liberty(ROOT / "examples" / "power_cells.lib")
        self.assertEqual(lib.power_unit, "1mW")
        self.assertEqual(lib.leakage_power_unit, "1uW")
        self.assertAlmostEqual(lib.cells["PWRBUF"].leakage_power, 2.5)
        self.assertEqual(len(lib.cells["PWRBUF"].internal_power), 1)
        p = lib.characterize_power("PWRBUF", input_slew=0.055, output_load=0.055)
        self.assertAlmostEqual(p["internal_power"][0]["rise"], 2.5, places=9)
        self.assertAlmostEqual(p["internal_power"][0]["fall"], 2.0, places=9)
        self.assertAlmostEqual(p["internal_power_sum_average"], 2.25, places=9)
        roundtrip = TimingLibrary.from_dict(lib.to_dict())
        self.assertEqual(roundtrip.power_unit, "1mW")
        self.assertAlmostEqual(roundtrip.characterize_power("PWRBUF", input_slew=0.055, output_load=0.055)["internal_power_sum_average"], 2.25, places=9)
