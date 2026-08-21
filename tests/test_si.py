import unittest
from pathlib import Path

from openeda.spef import SPEFParasitics

ROOT = Path(__file__).resolve().parents[1]


class SignalIntegrityTests(unittest.TestCase):
    def test_coupling_is_parsed_without_double_counting(self):
        spef = SPEFParasitics.from_file(ROOT / "examples/coupled.spef")
        self.assertEqual(len(spef.couplings), 1)
        self.assertAlmostEqual(spef.couplings[0].capacitance_f, 20e-15)
        self.assertAlmostEqual(spef.nets["n1"].ground_capacitance_f, 10e-15)
        self.assertAlmostEqual(spef.nets["n1"].coupling_capacitance_f, 20e-15)

    def test_miller_si_delay_window(self):
        spef = SPEFParasitics.from_file(ROOT / "examples/coupled.spef")
        delays = spef.to_si_net_delays(early_coupling_factor=0.0, late_coupling_factor=2.0)
        # n1: R=100 ohm, Cearly=10fF => 0.001ns; Clate=50fF => 0.005ns.
        self.assertAlmostEqual(delays["n1"]["early"], 0.001, places=9)
        self.assertAlmostEqual(delays["n1"]["late"], 0.005, places=9)
        self.assertGreater(delays["n1"]["late"], delays["n1"]["early"])

    def test_legacy_spef_still_parses(self):
        spef = SPEFParasitics.from_file(ROOT / "examples/sample.spef")
        self.assertEqual(len(spef.couplings), 0)
        self.assertEqual(len(spef.nets), 2)
        self.assertGreater(spef.nets["n1"].delay_ns, 0)


if __name__ == "__main__":
    unittest.main()
