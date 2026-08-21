import json
from pathlib import Path
from openeda.flow import run_flow


def test_v17_formal_cdc_eco_flow(tmp_path):
    (tmp_path/"dut.sv").write_text("module dut(input a, output y); assign y=a; endmodule\n")
    netlist={
        "name":"cdc_sync",
        "ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"},"y":{"direction":"output","net":"n2"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},
        "cells":[
            {"name":"src","type":"DFF","connections":{"CLK":"ca","Q":"n0"}},
            {"name":"sync1","type":"DFF","connections":{"CLK":"cb","D":"n0","Q":"n1"}},
            {"name":"sync2","type":"DFF","connections":{"CLK":"cb","D":"n1","Q":"n2"}},
        ]}
    (tmp_path/"cdc.json").write_text(json.dumps(netlist))
    lib={"cells":{"DFF":{"arcs":[{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],"checks":[{"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},{"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02}]}}}
    (tmp_path/"lib.json").write_text(json.dumps(lib))
    (tmp_path/"cdc.sdc").write_text("create_clock -name a -period 10 [get_ports clk_a]\ncreate_clock -name b -period 12 [get_ports clk_b]\n")
    cfg={
        "name":"v17",
        "top":"dut",
        "sources":["dut.sv"],
        "build_dir":"build",
        "formal":{"enabled":True,"dry_run":True,"depth":8},
        "cdc":{"enabled":True,"netlist":"cdc.json","library":"lib.json","sdc":"cdc.sdc","include_async_inputs":False},
        "eco":{"enabled":True},
        "report":"build/report.json",
    }
    (tmp_path/"project.json").write_text(json.dumps(cfg))
    r=run_flow(tmp_path/"project.json")
    assert r["success"]
    assert r["stages"]["formal"]["dry_run"]
    assert r["stages"]["cdc"]["ready"]
    assert r["stages"]["eco_plan"]["success"]
    assert Path(r["stages"]["eco_plan"]["tcl"]).exists()
