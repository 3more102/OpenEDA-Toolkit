import json
from pathlib import Path

from openeda.cdc import analyze_cdc
from openeda.cdc_advanced import CDCWaiver, apply_cdc_waivers, load_cdc_waivers
from openeda.netlist import Netlist
from openeda.sdc import SDCConstraints, ClockConstraint
from openeda.sta import TimingLibrary


def lib():
    return TimingLibrary.from_dict({"cells": {
        "DFF": {"arcs":[{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],"checks":[{"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},{"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02}]},
        "AND": {"arcs":[{"from":"A","to":"Y","delay":0.02},{"from":"B","to":"Y","delay":0.02}]},
    }})


def constraints():
    c=SDCConstraints(); c.clocks["a"]=ClockConstraint("a",10,"clk_a","ports"); c.clocks["b"]=ClockConstraint("b",10,"clk_b","ports"); c.clock_name="a"; c.clock_period=10; c.clock_port="clk_a"; return c


def test_cdc_waiver_is_auditable_and_changes_ready():
    nl=Netlist.from_dict({"name":"x","ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"}},"cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},"cells":[{"name":"src","type":"DFF","connections":{"CLK":"ca","Q":"n0"}},{"name":"dst","type":"DFF","connections":{"CLK":"cb","D":"n0","Q":"n1"}}]})
    base=analyze_cdc(nl,lib(),constraints(),include_async_inputs=False)
    assert not base.ready
    out=apply_cdc_waivers(base,netlist=nl,waivers=[CDCWaiver(id="W1",source_cell="src",destination_cell="dst",classification="unsafe",reason="protocol-reviewed")],reconvergence=False)
    assert out["ready"]
    assert out["crossings"][0]["waived"]
    assert out["crossings"][0]["waiver"]["id"] == "W1"
    assert out["waivers"]["unused_ids"] == []


def test_reconvergence_after_independent_two_flop_synchronizers():
    nl=Netlist.from_dict({
        "name":"reconv","ports":{"clk_a":{"direction":"input","net":"ca"},"clk_b":{"direction":"input","net":"cb"},"y":{"direction":"output","net":"y"}},
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]},"AND":{"inputs":["A","B"],"outputs":["Y"]}},
        "cells":[
            {"name":"src0","type":"DFF","connections":{"CLK":"ca","Q":"a0"}}, {"name":"src1","type":"DFF","connections":{"CLK":"ca","Q":"a1"}},
            {"name":"s0a","type":"DFF","connections":{"CLK":"cb","D":"a0","Q":"b0a"}}, {"name":"s0b","type":"DFF","connections":{"CLK":"cb","D":"b0a","Q":"b0"}},
            {"name":"s1a","type":"DFF","connections":{"CLK":"cb","D":"a1","Q":"b1a"}}, {"name":"s1b","type":"DFF","connections":{"CLK":"cb","D":"b1a","Q":"b1"}},
            {"name":"join","type":"AND","connections":{"A":"b0","B":"b1","Y":"y"}},
        ]})
    base=analyze_cdc(nl,lib(),constraints(),include_async_inputs=False)
    assert len(base.synchronized_crossings) == 2
    out=apply_cdc_waivers(base,netlist=nl,waivers=[],reconvergence=True)
    assert len(out["reconvergence_issues"]) == 1
    assert out["reconvergence_issues"][0]["reconvergence_cell"] == "join"
    assert not out["ready"]


def test_waiver_loader_rejects_duplicate_ids(tmp_path):
    p=tmp_path/"w.json"; p.write_text(json.dumps({"waivers":[{"id":"x"},{"id":"x"}]}))
    try: load_cdc_waivers(p)
    except ValueError as e: assert "unique" in str(e)
    else: raise AssertionError("expected duplicate waiver failure")
