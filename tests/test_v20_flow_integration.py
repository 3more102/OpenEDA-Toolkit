import json

from openeda.flow import run_flow


def test_v20_flow_constraint_design_correlation_and_pareto(tmp_path):
    netlist={
        "name":"chip",
        "ports":{"clk":{"direction":"input","net":"clk"},"a":{"direction":"input","net":"a"},"y":{"direction":"output","net":"q"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},
        "cells":[{"name":"ff","type":"DFF","connections":{"CLK":"clk","D":"a","Q":"q"}}],
    }
    lib={"cells":{"DFF":{"arcs":[{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],"checks":[{"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},{"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02}]}}}
    (tmp_path/'nl.json').write_text(json.dumps(netlist)); (tmp_path/'lib.json').write_text(json.dumps(lib))
    (tmp_path/'c.sdc').write_text('create_clock -name clk -period 10 [get_ports clk]\nset_input_delay 1 -clock clk [get_ports a]\nset_output_delay 1 -clock clk [get_ports y]\n')
    timing={"worst_setup_slack":0.1,"worst_hold_slack":0.05}
    (tmp_path/'cand.json').write_text(json.dumps(timing)); (tmp_path/'ref.json').write_text(json.dumps(timing))
    dse=[
      {"id":"a","power_w":1.0,"area":100,"worst_setup_slack":0.1},
      {"id":"b","power_w":1.2,"area":120,"worst_setup_slack":0.05},
    ]
    (tmp_path/'dse.json').write_text(json.dumps(dse))
    scenario_cfg={'netlist':'nl.json','modes':{'functional':{'sdc':'c.sdc'}},'corners':{'nominal':{'library':'lib.json'}}}
    (tmp_path/'scenarios.json').write_text(json.dumps(scenario_cfg))
    cfg={
      "name":"v20","build_dir":"build",
      "constraint_coverage":{"netlist":"nl.json","library":"lib.json","sdc":"c.sdc"},
      "exception_analysis":{"netlist":"nl.json","library":"lib.json","sdc":"c.sdc"},
      "scenarios":{"config":"scenarios.json"},
      "design_check":{"netlist":"nl.json","library":"lib.json","sdc":"c.sdc"},
      "timing_correlation":{"candidate":"cand.json","reference":"ref.json"},
      "dse":{"generate":False,"results":"dse.json","pareto":{"enabled":True,"constraints":{"worst_setup_slack":{"min":0.0}}}},
    }
    (tmp_path/'project.json').write_text(json.dumps(cfg))
    r=run_flow(tmp_path/'project.json')
    assert r['success']
    assert r['stages']['constraint_coverage']['summary']['endpoint_coverage_percent']==100.0
    assert r['stages']['exception_analysis']['ready']
    assert r['stages']['scenarios']['summary']['scenarios']==1
    assert r['stages']['design_check']['ready']
    assert r['stages']['timing_correlation']['status']=='PASS'
    assert r['stages']['dse']['pareto_optimal']==1
    assert (tmp_path/'build/dse/pareto.json').exists()
