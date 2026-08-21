import json
import tempfile
import unittest
from pathlib import Path

from openeda.netlist import Netlist
from openeda.flow import run_flow
from openeda.power import derive_hierarchical_capacitance
from openeda.spef import SPEFNet, SPEFParasitics
from openeda.sta import TimingLibrary


class HierarchicalCapacitanceTests(unittest.TestCase):
    def build_design(self):
        nl=Netlist.from_dict({
            "name":"top",
            "ports":{"a":{"direction":"input","net":"a"},"y":{"direction":"output","net":"y"}},
            "cell_types":{"INV":{"inputs":["A"],"outputs":["Y"]}},
            "cells":[
                {"name":"u_blk/u1","type":"INV","connections":{"A":"a","Y":"n1"}},
                {"name":"u_blk/u2","type":"INV","connections":{"A":"n1","Y":"n2"}},
                {"name":"u3","type":"INV","connections":{"A":"n2","Y":"y"}},
            ]
        })
        lib=TimingLibrary.from_dict({
            "capacitive_load_unit":"1pf", "leakage_power_unit":"1uW",
            "cells":{"INV":{"pin_directions":{"A":"input","Y":"output"},"pin_capacitance":{"A":2.0},"leakage_power":5.0,"arcs":[]}}
        })
        return nl,lib

    def test_liberty_pin_caps_and_leakage_by_scope(self):
        nl,lib=self.build_design()
        r=derive_hierarchical_capacitance(nl,lib)
        self.assertAlmostEqual(r["capacitance_by_scope_f"]["top/u_blk"],4e-12)
        self.assertAlmostEqual(r["capacitance_by_scope_f"]["top"],2e-12)
        self.assertAlmostEqual(r["static_power_by_scope_w"]["top/u_blk"],10e-6)
        self.assertAlmostEqual(r["static_power_by_scope_w"]["top"],5e-6)
        self.assertAlmostEqual(r["totals"]["effective_capacitance_f"],6e-12)

    def test_spef_capacitance_is_attributed_to_driver_scope(self):
        nl,lib=self.build_design()
        spef=SPEFParasitics("mem",{
            "n1":SPEFNet("n1",1e-12,10,0.01),
            "y":SPEFNet("y",3e-12,10,0.03),
        })
        r=derive_hierarchical_capacitance(nl,lib,spef=spef)
        self.assertAlmostEqual(r["capacitance_by_scope_f"]["top/u_blk"],5e-12)
        self.assertAlmostEqual(r["capacitance_by_scope_f"]["top"],5e-12)
        self.assertAlmostEqual(r["totals"]["spef_capacitance_f"],4e-12)

    def test_unknown_library_cell_is_reported_without_crash(self):
        nl,lib=self.build_design()
        lib.cells.pop("INV")
        r=derive_hierarchical_capacitance(nl,lib)
        self.assertFalse(r["cell_accounting"]["u_blk/u1"]["library_cell_found"])
        self.assertEqual(r["totals"]["effective_capacitance_f"],0.0)

    def test_flow_can_derive_power_capacitance_without_manual_map(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            saif=root/"activity.saif"
            saif.write_text("""(SAIFILE
  (SAIFVERSION \"2.0\")
  (TIMESCALE 1 ns)
  (DURATION 100)
  (INSTANCE top
    (INSTANCE u_filter
      (NET (n1 (T0 50) (T1 50) (TC 10)) (y (T0 60) (T1 40) (TC 6)))
    )
  )
)
""",encoding="utf-8")
            cfg={
                "name":"auto-power", "build_dir":str(root/"build"), "sources":[],
                "power":{
                    "enabled":True,"saif":str(saif),"voltage":1.0,"frequency_hz":100e6,
                    "hierarchical":{"enabled":True,"derive_capacitance":{
                        "netlist":str(repo/"examples/v20/hier_netlist.json"),
                        "liberty":str(repo/"examples/v20/hier_cells.lib"),
                        "spef":str(repo/"examples/v20/hier.spef")
                    }}
                }
            }
            project=root/"project.json"; project.write_text(json.dumps(cfg),encoding="utf-8")
            report=run_flow(project)
            self.assertTrue(report["success"])
            power=report["stages"]["power"]
            self.assertGreater(power["estimate"]["effective_capacitance_f"],0.0)
            self.assertIn("top/u_filter",power["hierarchical"]["scopes"])
            self.assertAlmostEqual(power["estimate"]["static_power_w"],6e-6)


if __name__ == "__main__":
    unittest.main()
