import tempfile
import unittest
from pathlib import Path

from openeda.dft import insert_scan_chains, load_scan_spec
from openeda.netlist import Netlist, write_structural_verilog

ROOT = Path(__file__).resolve().parents[1]


class StructuralVerilogTests(unittest.TestCase):
    def test_emit_scan_netlist(self):
        nl = Netlist.from_json(ROOT / "examples" / "seq_netlist.json")
        scan = insert_scan_chains(nl, load_scan_spec(ROOT / "examples" / "scan_cell.json"))
        with tempfile.TemporaryDirectory() as td:
            out = write_structural_verilog(scan.netlist, Path(td) / "scan.v")
            text = out.read_text()
            self.assertIn("module phase3_seq_demo", text)
            self.assertIn("input scan_enable;", text)
            self.assertIn("SDFF ff_capture", text)
            self.assertIn("assign scan_out = q0;", text)


if __name__ == "__main__":
    unittest.main()
