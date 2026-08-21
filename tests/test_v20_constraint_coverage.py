import json

from openeda.constraint_coverage import analyze_constraint_coverage
from openeda.netlist import Netlist
from openeda.sdc import parse_sdc
from openeda.sta import TimingLibrary


def _netlist():
    return Netlist.from_dict({
        "name":"cov",
        "ports":{
            "clk":{"direction":"input","net":"clk"},
            "a":{"direction":"input","net":"a"},
            "y":{"direction":"output","net":"q"},
        },
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},
        "cells":[{"name":"ff","type":"DFF","connections":{"CLK":"clk","D":"a","Q":"q"}}],
    })


def _lib():
    return TimingLibrary.from_dict({"cells":{"DFF":{
        "arcs":[{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],
        "checks":[{"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},{"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02}],
    }}})


def test_constraint_coverage_complete(tmp_path):
    sdc=tmp_path/'c.sdc'
    sdc.write_text('create_clock -name clk -period 10 [get_ports clk]\nset_input_delay 1 -clock clk [get_ports a]\nset_output_delay 1 -clock clk [get_ports y]\n')
    r=analyze_constraint_coverage(_netlist(),_lib(),parse_sdc(sdc)).to_dict()
    assert r['ready']
    assert r['summary']['endpoint_coverage_percent'] == 100.0
    assert r['summary']['input_constraint_coverage_percent'] == 100.0
    assert r['summary']['output_constraint_coverage_percent'] == 100.0
    assert r['summary']['clocks_with_consumers'] == 1


def test_constraint_coverage_flags_missing_io_and_unclocked_endpoint(tmp_path):
    sdc=tmp_path/'c.sdc'; sdc.write_text('create_clock -name other -period 10\n')
    r=analyze_constraint_coverage(_netlist(),_lib(),parse_sdc(sdc)).to_dict()
    assert not r['ready']
    assert r['summary']['unconstrained_endpoints'] == 1
    assert r['summary']['input_ports_without_delay'] == 2  # clk is not the target of the virtual clock
    assert r['summary']['output_ports_without_delay'] == 1
    assert r['summary']['clocks_without_consumers'] == 1
