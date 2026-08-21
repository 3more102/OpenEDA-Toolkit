from pathlib import Path

from openeda.netlist import Netlist
from openeda.sta import TimingLibrary, analyze_timing


def _netlist():
    return Netlist.from_dict({
        "name": "case_prop",
        "ports": {
            "MODE": {"direction": "input", "net": "nmode"},
            "A": {"direction": "input", "net": "na"},
            "B": {"direction": "input", "net": "nb"},
            "Y": {"direction": "output", "net": "ny"},
        },
        "cell_types": {
            "INV": {"inputs": ["A"], "outputs": ["Y"]},
            "MUX2": {"inputs": ["A", "B", "S"], "outputs": ["Y"]},
        },
        "cells": [
            {"name": "u_inv", "type": "INV", "connections": {"A": "nmode", "Y": "nsel"}},
            {"name": "u_mux", "type": "MUX2", "connections": {"A": "na", "B": "nb", "S": "nsel", "Y": "ny"}},
        ],
    })


def _library():
    return TimingLibrary.from_dict({
        "cells": {
            "INV": {
                "pin_directions": {"A": "input", "Y": "output"},
                "pin_functions": {"Y": "!A"},
                "arcs": [{"from": "A", "to": "Y", "delay": 0.2}],
            },
            "MUX2": {
                "pin_directions": {"A": "input", "B": "input", "S": "input", "Y": "output"},
                "pin_functions": {"Y": "(A & !S) | (B & S)"},
                "arcs": [
                    {"from": "A", "to": "Y", "delay": 5.0, "when": "!S"},
                    {"from": "B", "to": "Y", "delay": 1.0, "when": "S"},
                ],
            },
        }
    })


def test_case_analysis_propagates_through_liberty_function_and_prunes_arc():
    result = analyze_timing(_netlist(), _library(), 10.0, case_analysis={"MODE": 0})
    # MODE=0 -> inverter output/select=1 -> only B->Y MUX arc remains.
    assert result.arrivals["port:Y"] == 1.0
    assert result.case_analysis["resolved_net_values"]["nsel"] == 1
    assert result.case_analysis["conditional_arcs"]["disabled"] == 1
    assert result.case_analysis["conditional_arcs"]["enabled"] == 1
    assert result.case_analysis["propagation"]["derived_pins"]["pin:u_inv/Y"] == 1


def test_unknown_function_inputs_remain_conservative():
    result = analyze_timing(_netlist(), _library(), 10.0)
    # Select is unknown, so both MUX arcs remain and the conservative envelope is 5 ns.
    assert result.arrivals["port:Y"] == 5.0
    assert result.case_analysis["conditional_arcs"]["unknown"] == 2
    assert "u_inv/Y" in result.case_analysis["propagation"]["unresolved_function_outputs"]


def test_liberty_parser_preserves_output_function(tmp_path: Path):
    lib = tmp_path / "tiny.lib"
    lib.write_text('''
      library(tiny) {
        time_unit : "1ns";
        cell(INV) {
          pin(A) { direction : input; capacitance : 0.01; }
          pin(Y) {
            direction : output;
            function : "!A";
            timing() {
              related_pin : "A";
              timing_type : combinational;
              intrinsic_rise : 0.1;
              intrinsic_fall : 0.1;
            }
          }
        }
      }
    ''')
    parsed = TimingLibrary.from_liberty(lib)
    assert parsed.cells["INV"].pin_functions == {"Y": "!A"}
    roundtrip = TimingLibrary.from_dict(parsed.to_dict())
    assert roundtrip.cells["INV"].pin_functions == {"Y": "!A"}
