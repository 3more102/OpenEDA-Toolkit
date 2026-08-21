from openeda.cdc import analyze_cdc
from openeda.netlist import Netlist
from openeda.sdc import SDCConstraints, ClockConstraint
from openeda.sta import TimingLibrary


def lib():
    return TimingLibrary.from_dict({"cells": {
        "DFF": {
            "arcs": [{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],
            "checks": [
                {"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},
                {"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02},
            ],
        },
        "DFFR": {
            "arcs": [{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],
            "checks": [
                {"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},
                {"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02},
                {"data_pin":"RSTN","clock_pin":"CLK","kind":"recovery","value":0.1},
            ],
        },
        "BUF": {"arcs":[{"from":"A","to":"Y","delay":0.03}]},
    }})


def constraints():
    c=SDCConstraints()
    c.clocks["a"]=ClockConstraint("a",10.0,"clk_a","ports")
    c.clocks["b"]=ClockConstraint("b",12.0,"clk_b","ports")
    c.clock_name="a"; c.clock_period=10.0; c.clock_port="clk_a"
    return c


def test_recognizes_direct_two_flop_synchronizer():
    nl=Netlist.from_dict({
        "name":"cdc_sync",
        "ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"},"y":{"direction":"output","net":"n2"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},
        "cells":[
            {"name":"src","type":"DFF","connections":{"CLK":"ca","Q":"n0"}},
            {"name":"sync1","type":"DFF","connections":{"CLK":"cb","D":"n0","Q":"n1"}},
            {"name":"sync2","type":"DFF","connections":{"CLK":"cb","D":"n1","Q":"n2"}},
        ]})
    r=analyze_cdc(nl,lib(),constraints(),include_async_inputs=False)
    assert r.ready
    assert len(r.synchronized_crossings)==1
    assert r.synchronized_crossings[0].destination_cell == "sync1"


def test_flags_combinational_cross_domain_path():
    nl=Netlist.from_dict({
        "name":"cdc_bad",
        "ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"},"y":{"direction":"output","net":"q1"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]},"BUF":{"inputs":["A"],"outputs":["Y"]}},
        "cells":[
            {"name":"src","type":"DFF","connections":{"CLK":"ca","Q":"n0"}},
            {"name":"logic","type":"BUF","connections":{"A":"n0","Y":"n1"}},
            {"name":"dst","type":"DFF","connections":{"CLK":"cb","D":"n1","Q":"q1"}},
        ]})
    r=analyze_cdc(nl,lib(),constraints(),include_async_inputs=False)
    assert not r.ready
    assert len(r.unsafe_crossings)==1
    assert r.unsafe_crossings[0].path_cells == ("logic",)


def test_flags_reset_generated_in_other_clock_domain():
    nl=Netlist.from_dict({
        "name":"rdc_bad",
        "ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"},"y":{"direction":"output","net":"q1"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]},"DFFR":{"inputs":["CLK","D","RSTN"],"outputs":["Q"]}},
        "cells":[
            {"name":"rst_gen","type":"DFF","connections":{"CLK":"ca","Q":"rst_net"}},
            {"name":"dst","type":"DFFR","connections":{"CLK":"cb","RSTN":"rst_net","Q":"q1"}},
        ]})
    r=analyze_cdc(nl,lib(),constraints(),include_async_inputs=False)
    assert not r.ready
    assert any(x.classification == "reset_domain_crossing" and x.severity == "error" for x in r.reset_issues)
