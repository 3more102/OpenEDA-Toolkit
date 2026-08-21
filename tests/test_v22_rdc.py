from openeda.netlist import Netlist
from openeda.rdc import ResetIntent, analyze_rdc_intent
from openeda.sdc import ClockConstraint, SDCConstraints
from openeda.sta import TimingLibrary


def _library():
    return TimingLibrary.from_dict({
        "cells": {
            "DFFR": {
                "arcs": [{"from": "CLK", "to": "Q", "delay": 0.1, "kind": "clock_to_q"}],
                "checks": [
                    {"data_pin": "D", "clock_pin": "CLK", "kind": "setup", "value": 0.1},
                    {"data_pin": "D", "clock_pin": "CLK", "kind": "hold", "value": 0.05},
                    {"data_pin": "RESETN", "clock_pin": "CLK", "kind": "recovery", "value": 0.1},
                    {"data_pin": "RESETN", "clock_pin": "CLK", "kind": "removal", "value": 0.05},
                ],
            }
        }
    })


def _constraints():
    clk = ClockConstraint("core", 10.0, target="clk", target_kind="ports")
    return SDCConstraints(clock_name="core", clock_period=10.0, clock_port="clk", clocks={"core": clk})


def _netlist(state_reset="sync_rst_n"):
    return Netlist.from_dict({
        "name": "rdc_demo",
        "ports": {
            "clk": {"direction": "input", "net": "clk"},
            "rst_n": {"direction": "input", "net": "rst_n"},
            "data": {"direction": "input", "net": "data"},
            "q": {"direction": "output", "net": "q_state"},
        },
        "cell_types": {"DFFR": {"inputs": ["D", "CLK", "RESETN"], "outputs": ["Q"]}},
        "cells": [
            {"name": "u_sync1", "type": "DFFR", "connections": {"D": "1", "CLK": "clk", "RESETN": "rst_n", "Q": "sync1_q"}},
            {"name": "u_sync2", "type": "DFFR", "connections": {"D": "sync1_q", "CLK": "clk", "RESETN": "rst_n", "Q": "sync_rst_n"}},
            {"name": "u_state", "type": "DFFR", "connections": {"D": "data", "CLK": "clk", "RESETN": state_reset, "Q": "q_state"}},
        ],
    })


def test_rdc_recognizes_two_stage_synchronized_deassertion():
    intent = ResetIntent(name="por", source_port="rst_n", target_domains=("core",), min_sync_stages=2)
    report = analyze_rdc_intent(_netlist(), _library(), _constraints(), [intent]).to_dict()
    assert report["ready"] is True
    assert report["summary"]["synchronizers"] == 1
    reset = report["resets"][0]
    assert reset["synchronizers"][0]["cells"] == ["u_sync1", "u_sync2"]
    assert reset["targets"][0]["cell"] == "u_state"
    assert reset["targets"][0]["classification"] == "synchronized_deassertion"


def test_rdc_flags_direct_async_reset_when_sync_deassert_required():
    intent = ResetIntent(name="por", source_port="rst_n", target_domains=("core",), min_sync_stages=2)
    report = analyze_rdc_intent(_netlist(state_reset="rst_n"), _library(), _constraints(), [intent]).to_dict()
    assert report["ready"] is False
    finding = report["resets"][0]["targets"][0]
    assert finding["classification"] == "direct_async_reset"
    assert finding["severity"] == "error"


def test_rdc_can_explicitly_allow_direct_async_reset():
    intent = ResetIntent(name="por", source_port="rst_n", target_domains=("core",), sync_deassert_required=False)
    report = analyze_rdc_intent(_netlist(state_reset="rst_n"), _library(), _constraints(), [intent]).to_dict()
    assert report["ready"] is True
    assert report["resets"][0]["targets"][0]["classification"] == "async_reset_allowed"
