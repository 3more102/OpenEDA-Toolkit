import json

from openeda.scenarios import run_internal_scenarios


def _lib(setup):
    return {"cells": {"DFF": {
        "arcs": [{"from": "CLK", "to": "Q", "delay": 0.05, "kind": "clock_to_q"}],
        "checks": [
            {"data_pin": "D", "clock_pin": "CLK", "kind": "setup", "value": setup},
            {"data_pin": "D", "clock_pin": "CLK", "kind": "hold", "value": 0.02},
        ],
    }}}


def _fixture(tmp_path):
    nl = {
        "name": "chip",
        "ports": {
            "clk": {"direction": "input", "net": "clk"},
            "a": {"direction": "input", "net": "a"},
            "y": {"direction": "output", "net": "q"},
        },
        "cell_types": {"DFF": {"inputs": ["CLK", "D"], "outputs": ["Q"]}},
        "cells": [{"name": "ff", "type": "DFF", "connections": {"CLK": "clk", "D": "a", "Q": "q"}}],
    }
    (tmp_path / "nl.json").write_text(json.dumps(nl))
    (tmp_path / "fast.json").write_text(json.dumps(_lib(0.1)))
    (tmp_path / "slow.json").write_text(json.dumps(_lib(0.5)))
    for mode in ("func", "scan"):
        (tmp_path / f"{mode}.sdc").write_text(
            "create_clock -name clk -period 2 [get_ports clk]\n"
            "set_input_delay 0.2 -clock clk [get_ports a]\n"
            "set_output_delay 0.2 -clock clk [get_ports y]\n"
        )
    cfg = {
        "netlist": "nl.json",
        "modes": {"functional": {"sdc": "func.sdc"}, "scan": {"sdc": "scan.sdc"}},
        "corners": {"fast": {"library": "fast.json"}, "slow": {"library": "slow.json"}},
    }
    path = tmp_path / "scenarios.json"; path.write_text(json.dumps(cfg)); return path


def test_parallel_scenarios_are_deterministic_and_build_matrix(tmp_path):
    path = _fixture(tmp_path)
    serial = run_internal_scenarios(path, jobs=1)
    parallel = run_internal_scenarios(path, jobs=4)
    assert [x["scenario"]["id"] for x in serial["results"]] == [x["scenario"]["id"] for x in parallel["results"]]
    assert serial["summary"] == parallel["summary"]
    assert parallel["execution"]["parallel"]
    assert parallel["matrix"]["functional"]["slow"]["scenario"] == "functional__slow"


def test_scenario_filters_select_mode_and_corner(tmp_path):
    path = _fixture(tmp_path)
    result = run_internal_scenarios(path, jobs=2, modes=["scan"], corners=["fast"])
    assert result["selection"]["total_available"] == 4
    assert result["selection"]["selected"] == 1
    assert result["results"][0]["scenario"]["id"] == "scan__fast"
