import unittest
from pathlib import Path

from openeda.dft import insert_scan_chains, load_scan_spec
from openeda.netlist import Netlist

ROOT = Path(__file__).resolve().parents[1]


class DFTTests(unittest.TestCase):
    def test_scan_chain_insertion(self):
        nl = Netlist.from_json(ROOT / "examples" / "seq_netlist.json")
        spec = load_scan_spec(ROOT / "examples" / "scan_cell.json")
        result = insert_scan_chains(nl, spec)
        self.assertEqual(result.replaced_cells, 2)
        self.assertEqual(result.chains, [["ff_capture", "ff_launch"]])
        self.assertIn("scan_in", result.netlist.ports)
        self.assertIn("scan_out", result.netlist.ports)
        self.assertIn("scan_enable", result.netlist.ports)
        self.assertEqual(result.netlist.cells["ff_capture"].type, "SDFF")
        self.assertEqual(result.netlist.cells["ff_launch"].connections["SI"], result.netlist.cells["ff_capture"].connections["Q"])

    def test_multiple_scan_chains(self):
        nl = Netlist.from_json(ROOT / "examples" / "seq_netlist.json")
        spec = load_scan_spec(ROOT / "examples" / "scan_cell.json")
        result = insert_scan_chains(nl, spec, chains=2)
        self.assertEqual(result.scan_input_ports, ["scan_in0", "scan_in1"])
        self.assertEqual(result.scan_output_ports, ["scan_out0", "scan_out1"])
        self.assertEqual(result.to_dict()["chain_lengths"], [1, 1])


if __name__ == "__main__":
    unittest.main()
