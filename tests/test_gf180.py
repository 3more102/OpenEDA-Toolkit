import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openeda.flow import run_flow
from openeda.gf180 import discover_gf180, build_gf180_pdn_tcl, write_gf180_workspace
from openeda.pdk import PDKManifest, validate_pdk_manifest
from openeda.backends.openroad import PhysicalConfig, build_openroad_script


class GF180Tests(unittest.TestCase):
    def _fake_pdk(self, root: Path) -> Path:
        pdk = root / "gf180mcuD"
        scl_name = "gf180mcu_fd_sc_mcu7t5v0"
        scl = pdk / "libs.ref" / scl_name
        files = {
            scl / "techlef" / f"{scl_name}__nom.tlef": "VERSION 5.8 ;\nSITE GF018hv5v_mcu_sc7\nEND GF018hv5v_mcu_sc7\n",
            scl / "lef" / f"{scl_name}.lef": "VERSION 5.8 ;\n",
            scl / "lib" / f"{scl_name}__tt_025C_5v00.lib": "library(test) {}\n",
            scl / "lib" / f"{scl_name}__ss_125C_4v50.lib": "library(test_ss) {}\n",
            scl / "lib" / f"{scl_name}__ff_n40C_5v50.lib": "library(test_ff) {}\n",
            scl / "gds" / f"{scl_name}.gds": "fake-gds",
            scl / "spice" / f"{scl_name}.spice": "* fake spice\n",
            scl / "verilog" / f"{scl_name}.v": "module fake; endmodule\n",
            pdk / "libs.tech" / "netgen" / "gf180mcuD_setup.tcl": "# setup\n",
            pdk / "libs.tech" / "magic" / "gf180mcuD.magicrc": "# magic\n",
            pdk / "libs.tech" / "klayout" / "tech" / "gf180mcu.lyt": "<technology/>\n",
            pdk / "libs.tech" / "klayout" / "tech" / "drc" / "gf180mcu.drc": "# drc\n",
            pdk / "libs.tech" / "librelane" / "rules.openrcx.gf180mcuD.nom": "# rcx nom\n",
            pdk / "libs.tech" / "librelane" / "rules.openrcx.gf180mcuD.min": "# rcx min\n",
            pdk / "libs.tech" / "librelane" / "rules.openrcx.gf180mcuD.max": "# rcx max\n",
        }
        for path, data in files.items():
            path.parent.mkdir(parents=True, exist_ok=True); path.write_text(data)
        return pdk

    def test_discover_current_open_pdks_layout(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); self._fake_pdk(root)
            with patch.dict(os.environ, {"PDK_ROOT": str(root), "PDKPATH": ""}, clear=False):
                r = discover_gf180()
            self.assertTrue(r.success)
            self.assertEqual(r.manifest.site, "GF018hv5v_mcu_sc7")
            self.assertEqual(r.manifest.power_net, "VDD")
            self.assertEqual(r.manifest.ground_net, "VSS")
            self.assertIn("tt_025C_5v00", r.manifest.timing_corners)
            self.assertEqual(set(r.manifest.rcx_corners), {"nom", "min", "max"})
            self.assertIn("^VNW$", r.manifest.power_pin_patterns)
            self.assertIn("^VPW$", r.manifest.ground_pin_patterns)
            self.assertTrue(validate_pdk_manifest(r.manifest).ready)

    def test_public_gf180_pdn_geometry(self):
        s7 = build_gf180_pdn_tcl(track="7t")
        self.assertIn("Metal1", s7); self.assertIn("0.600", s7); self.assertIn("3.92", s7)
        self.assertIn("Metal4", s7); self.assertIn("Metal5", s7)
        s9 = build_gf180_pdn_tcl(track="9t")
        self.assertIn("0.900", s9); self.assertIn("5.04", s9)

    def test_openroad_uses_gf180_power_and_endcap_patterns(self):
        cfg = PhysicalConfig(top="top", netlist="n.v", sdc="c.sdc", lefs=["t.lef"], liberties=["c.lib"],
            site="GF018hv5v_mcu_sc7", power_net="VDD", ground_net="VSS",
            power_pin_patterns=["^VDD$", "^VNW$"], ground_pin_patterns=["^VSS$", "^VPW$"],
            tap_cell="gf180__filltie", endcap_cell="gf180__endcap")
        s = build_openroad_script(cfg)
        self.assertIn("-pin_pattern {^VNW$} -power", s)
        self.assertIn("-pin_pattern {^VPW$} -ground", s)
        self.assertIn("-endcap_master gf180__endcap", s)

    def test_workspace_dry_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "pdks"; self._fake_pdk(root)
            rtl = Path(td) / "counter.sv"; rtl.write_text("module counter(input logic clk); always_ff @(posedge clk) begin end endmodule\n")
            r = discover_gf180(root)
            ws = write_gf180_workspace(Path(td) / "ws", r, source=rtl, top="counter", clock_port="clk", clock_period_ns=20.0, dry_run=True)
            pdk = PDKManifest.from_json(ws["pdk"])
            self.assertTrue(Path(pdk.pdn_tcl).exists())
            cfg = json.loads(Path(ws["project"]).read_text())
            self.assertEqual(cfg["physical"]["tap_distance"], 20.0)
            report = run_flow(ws["project"])
            self.assertTrue(report["success"])
            self.assertTrue(report["stages"]["pdk_validation"]["ready"])
            self.assertTrue(report["stages"]["physical_design"]["dry_run"])


if __name__ == "__main__":
    unittest.main()
