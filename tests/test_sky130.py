import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openeda.pdk import PDKManifest, validate_pdk_manifest
from openeda.sky130 import discover_sky130, build_sky130_pdn_tcl, write_sky130_workspace
from openeda.flow import run_flow


class Sky130Tests(unittest.TestCase):
    def _fake_pdk(self, root: Path) -> Path:
        pdk = root / "sky130A"
        scl = pdk / "libs.ref" / "sky130_fd_sc_hd"
        files = {
            scl / "techlef" / "sky130_fd_sc_hd.tlef": "VERSION 5.8 ;\n",
            scl / "lef" / "sky130_fd_sc_hd.lef": "VERSION 5.8 ;\nSITE unithd\nEND unithd\n",
            scl / "lib" / "sky130_fd_sc_hd__tt_025C_1v80.lib": "library(test) {}\n",
            scl / "lib" / "sky130_fd_sc_hd__ss_100C_1v60.lib": "library(test_ss) {}\n",
            scl / "gds" / "sky130_fd_sc_hd.gds": "fake-gds",
            scl / "spice" / "sky130_fd_sc_hd.spice": "* fake spice\n",
            scl / "verilog" / "sky130_fd_sc_hd.v": "module fake; endmodule\n",
            pdk / "libs.tech" / "netgen" / "sky130A_setup.tcl": "# setup\n",
            pdk / "libs.tech" / "klayout" / "sky130A.lyt": "<technology/>\n",
        }
        for path, data in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)
        return pdk

    def test_discover_open_pdks_layout(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self._fake_pdk(root)
            with patch.dict(os.environ, {"PDK_ROOT": str(root)}, clear=False):
                r = discover_sky130()
            self.assertTrue(r.success)
            self.assertEqual(r.manifest.site, "unithd")
            self.assertEqual(r.manifest.power_net, "VPWR")
            self.assertTrue(r.manifest.liberties[0].endswith("sky130_fd_sc_hd__tt_025C_1v80.lib"))
            self.assertIn("sky130_fd_sc_hd__fill_8", r.manifest.filler_cells)
            self.assertIn("tt_025C_1v80", r.manifest.timing_corners)
            self.assertIn("ss_100C_1v60", r.manifest.timing_corners)
            self.assertTrue(validate_pdk_manifest(r.manifest).ready)

    def test_missing_pdk_is_reported(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.dict(os.environ, {"PDK_ROOT": td, "PDKPATH": ""}, clear=False):
                r = discover_sky130(td)
            self.assertFalse(r.success)
            self.assertIsNone(r.manifest)
            self.assertTrue(r.missing)

    def test_pdn_contains_public_sky130_layers(self):
        s = build_sky130_pdn_tcl()
        self.assertIn("set_voltage_domain", s)
        self.assertIn("met1", s)
        self.assertIn("met4", s)
        self.assertIn("met5", s)
        self.assertNotIn("pdngen", s)  # Backend invokes generation after sourcing definition.

    def test_workspace_is_runnable_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pdks"
            self._fake_pdk(root)
            rtl = Path(td) / "counter.sv"
            rtl.write_text("module counter(input logic clk); always_ff @(posedge clk) begin end endmodule\n")
            r = discover_sky130(root)
            ws = write_sky130_workspace(Path(td) / "ws", r, source=rtl, top="counter", clock_port="clk", clock_period_ns=10.0, dry_run=True)
            self.assertTrue(ws["success"])
            cfg = json.loads(Path(ws["project"]).read_text())
            self.assertEqual(cfg["top"], "counter")
            self.assertEqual(cfg["physical"]["sdc"], ws["sdc"])
            pdk = PDKManifest.from_json(ws["pdk"])
            self.assertTrue(Path(pdk.pdn_tcl).exists())
            report = run_flow(ws["project"])
            self.assertTrue(report["success"])
            self.assertTrue(report["stages"]["pdk_validation"]["ready"])
            self.assertTrue(report["stages"]["synthesis"]["dry_run"])
            self.assertTrue(report["stages"]["physical_design"]["dry_run"])
            self.assertTrue(report["stages"]["streamout"]["dry_run"])


if __name__ == "__main__":
    unittest.main()
