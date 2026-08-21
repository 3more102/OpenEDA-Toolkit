import unittest
from pathlib import Path

from openeda.backends import SynthesisConfig, PhysicalConfig, build_yosys_script, build_openroad_script


class BackendScriptTests(unittest.TestCase):
    def test_yosys_script_has_technology_mapping_and_outputs(self):
        s = build_yosys_script(SynthesisConfig(["rtl.sv"], "top", "build/s", "cells.lib", flatten=True))
        self.assertIn("hierarchy -check -top top", s)
        self.assertIn("dfflibmap -liberty", s)
        self.assertIn("abc -liberty", s)
        self.assertIn("write_verilog -noattr", s)
        self.assertIn("write_json", s)


    def test_openroad_sky130_physical_cells(self):
        c = PhysicalConfig(top="top", netlist="netlist.v", sdc="top.sdc", lefs=["tech.lef"], liberties=["cells.lib"], site="unithd", power_net="VPWR", ground_net="VGND", tap_cell="TAP", filler_cells=["FILL1", "FILL2"], pdn_tcl="pdn.tcl")
        s = build_openroad_script(c)
        self.assertIn("add_global_connection -net VPWR", s)
        self.assertIn("tapcell -distance 14 -tapcell_master TAP", s)
        self.assertIn("source {pdn.tcl}", s)
        self.assertIn("pdngen", s)
        self.assertIn("filler_placement {FILL1 FILL2}", s)
    def test_openroad_signoff_prep_commands(self):
        c = PhysicalConfig(top="top", netlist="netlist.v", sdc="top.sdc", lefs=["tech.lef"], liberties=["cells.lib"], site="CoreSite", out_dir="build/pnr", power_net="VDD", density_fill_rules="fill.json", antenna_repair=True, ir_drop_enabled=True, ir_drop_voltage=1.0, ir_drop_em=True)
        s = build_openroad_script(c)
        for command in ["repair_antennas", "check_antennas", "density_fill -rules", "set_pdnsim_net_voltage", "check_power_grid", "analyze_power_grid", "-enable_em"]:
            self.assertIn(command, s)

    def test_openroad_script_covers_full_physical_flow(self):
        c = PhysicalConfig(top="top", netlist="netlist.v", sdc="top.sdc", lefs=["tech.lef"], liberties=["cells.lib"], site="CoreSite", out_dir="build/pnr", clock_buffers=["BUF"], root_clock_buffer="BUF", rcx_rules="rcx.rules")
        s = build_openroad_script(c)
        for command in ["initialize_floorplan", "global_placement", "detailed_placement", "clock_tree_synthesis", "global_route", "detailed_route", "extract_parasitics", "write_spef", "write_def", "write_db"]:
            self.assertIn(command, s)

if __name__ == "__main__": unittest.main()

class StreamoutScriptTests(unittest.TestCase):
    def test_streamout_uses_klayout_lefdef_api(self):
        from openeda.gds import StreamoutConfig, build_klayout_streamout_script
        s = build_klayout_streamout_script(StreamoutConfig("final.def", ["tech.lef"], "final.gds", []))
        self.assertIn("LEF", "LEF")
        self.assertIn("lef_files", s)
        self.assertIn("produce_routing", s)
        self.assertIn("layout.write", s)


class MacroPlacementBackendTests(unittest.TestCase):
    def test_current_openroad_macro_planning_commands(self):
        c = PhysicalConfig(
            top="top", netlist="netlist.v", sdc="top.sdc", lefs=["tech.lef"], liberties=["cells.lib"], site="CoreSite",
            macro_placer_enabled=True, macro_target_util=0.30, macro_base_halo=[2.0, 3.0],
            macro_guidance={"u_sram": [10, 20, 100, 120]}, block_macro_channels=True,
            placement_blockages=[{"region": [0, 0, 20, 20], "soft": True, "max_density": 35}],
        )
        script = build_openroad_script(c)
        self.assertIn("set_macro_base_halo 2 3", script)
        self.assertIn("set_macro_guidance_region -macro_name u_sram -region {10 20 100 120}", script)
        self.assertIn("rtl_macro_placer -target_util 0.3", script)
        self.assertIn("block_macro_channels", script)
        self.assertIn("create_blockage -region {0 0 20 20} -max_density 35 -soft", script)

class PowerBackendTests(unittest.TestCase):
    def test_openroad_power_activity_and_report(self):
        cfg=PhysicalConfig(top='top',netlist='n.v',sdc='c.sdc',lefs=['t.lef'],liberties=['c.lib'],site='site',power_report_enabled=True,power_vcd='activity.vcd')
        script=build_openroad_script(cfg)
        self.assertIn('read_vcd {activity.vcd}',script)
        self.assertIn('report_power',script)
        self.assertIn('power.rpt',script)


class DFTAndActivityBackendTests(unittest.TestCase):
    def test_openroad_dft_order_and_plan(self):
        cfg = PhysicalConfig(
            top="top", netlist="n.v", sdc="c.sdc", lefs=["t.lef"], liberties=["c.lib"], site="site",
            dft_enabled=True, dft_max_chains=4, dft_max_length=100, dft_clock_mixing="no_mix",
            dft_scan_enable_pattern="scan_en*", dft_scan_in_pattern="scan_in*", dft_scan_out_pattern="scan_out*",
        )
        script = build_openroad_script(cfg)
        self.assertIn("set_dft_config -clock_mixing no_mix -max_length 100 -max_chains 4", script)
        self.assertIn("scan_replace", script)
        self.assertIn("report_dft_plan -verbose", script)
        self.assertIn("execute_dft_plan", script)
        self.assertLess(script.index("scan_replace"), script.index("global_placement"))
        self.assertLess(script.index("global_placement"), script.index("execute_dft_plan"))
        self.assertNotIn("scan_opt", script)

    def test_current_vcd_and_saif_power_commands(self):
        vcd = build_openroad_script(PhysicalConfig(top="top", netlist="n.v", sdc="c.sdc", lefs=["t.lef"], liberties=["c.lib"], site="site", power_report_enabled=True, power_vcd="activity.vcd"))
        saif = build_openroad_script(PhysicalConfig(top="top", netlist="n.v", sdc="c.sdc", lefs=["t.lef"], liberties=["c.lib"], site="site", power_report_enabled=True, power_saif="activity.saif"))
        self.assertIn("read_vcd {activity.vcd}", vcd)
        self.assertIn("read_saif {activity.saif}", saif)
        self.assertIn("-recovery -removal -min_pulse_width -min_period", vcd)

class StatisticalTimingBackendTests(unittest.TestCase):
    def test_openroad_ssta_lvf_commands(self):
        cfg = PhysicalConfig(
            top="top", netlist="top.v", sdc="top.sdc", lefs=["tech.lef"],
            liberties=["lvf.lib"], site="unithd", out_dir="build/pnr",
            ssta_mode="skew_normal", ssta_quantile=3.5,
        )
        script = build_openroad_script(cfg)
        self.assertIn("set sta_pocv_mode skew_normal", script)
        self.assertIn("set sta_pocv_quantile 3.5", script)
        self.assertIn("variation input_pin", script)

    def test_openroad_ssta_mode_validation(self):
        cfg = PhysicalConfig(top="top", netlist="top.v", sdc="top.sdc", lefs=[], liberties=[], site="site", ssta_mode="bad")
        with self.assertRaises(ValueError):
            build_openroad_script(cfg)
