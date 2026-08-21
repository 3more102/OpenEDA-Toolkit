import unittest
from pathlib import Path
from openeda.spef import SPEFParasitics

ROOT=Path(__file__).resolve().parents[1]

class SPEFTests(unittest.TestCase):
    def test_parse_and_lumped_delay(self):
        spef=SPEFParasitics.from_file(ROOT/'examples/sample.spef')
        self.assertEqual(len(spef.nets),2)
        self.assertAlmostEqual(spef.nets['n1'].capacitance_f,20e-15)
        self.assertAlmostEqual(spef.nets['n1'].resistance_ohm,100.0)
        self.assertAlmostEqual(spef.nets['n1'].delay_ns,0.002)
        delays=spef.to_net_delays(early_scale=0.5)
        self.assertAlmostEqual(delays['n1']['early'],0.001)
        self.assertAlmostEqual(delays['n1']['late'],0.002)

if __name__=='__main__': unittest.main()
