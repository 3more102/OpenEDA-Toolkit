from __future__ import annotations

import json
from pathlib import Path

import pytest

from openeda.netlist import Netlist
from openeda.sdc import parse_sdc, validate_sdc
from openeda.sta import TimingLibrary, analyze_timing
from openeda.sta.conditions import ConditionSyntaxError, evaluate_condition


def _write_mux_lib(path: Path) -> None:
    path.write_text(
        '''
library(test) {
  time_unit : "1ns";
  cell(MUX2) {
    pin(A) { direction : input; }
    pin(B) { direction : input; }
    pin(S) { direction : input; }
    pin(Y) {
      direction : output;
      timing() {
        related_pin : "A";
        timing_type : combinational;
        when : "!S";
        intrinsic_rise : 1.0;
        intrinsic_fall : 1.0;
      }
      timing() {
        related_pin : "B";
        timing_type : combinational;
        when : "S";
        intrinsic_rise : 5.0;
        intrinsic_fall : 5.0;
      }
    }
  }
}
''',
        encoding="utf-8",
    )


def _mux_netlist() -> Netlist:
    return Netlist.from_dict(
        {
            "name": "mux_top",
            "ports": {
                "A": {"direction": "input", "net": "a"},
                "B": {"direction": "input", "net": "b"},
                "S": {"direction": "input", "net": "s"},
                "Y": {"direction": "output", "net": "y"},
            },
            "cell_types": {"MUX2": {"inputs": ["A", "B", "S"], "outputs": ["Y"]}},
            "cells": [{"name": "u_mux", "type": "MUX2", "connections": {"A": "a", "B": "b", "S": "s", "Y": "y"}}],
        }
    )


def test_liberty_boolean_three_state_evaluation():
    assert evaluate_condition("!S", {"S": 0}) is True
    assert evaluate_condition("!S", {"S": 1}) is False
    assert evaluate_condition("A & B", {"A": 0}) is False
    assert evaluate_condition("A | B", {"A": 1}) is True
    assert evaluate_condition("A ^ B", {"A": 1, "B": 0}) is True
    assert evaluate_condition("A + B'", {"A": 0, "B": 0}) is True
    assert evaluate_condition("A & B", {"A": 1}) is None
    with pytest.raises(ConditionSyntaxError):
        evaluate_condition("A ? B", {"A": 1, "B": 0})


def test_liberty_when_round_trip(tmp_path: Path):
    lib_path = tmp_path / "mux.lib"
    _write_mux_lib(lib_path)
    lib = TimingLibrary.from_liberty(lib_path)
    assert sorted(arc.when for arc in lib.cells["MUX2"].arcs) == ["!S", "S"]
    out = tmp_path / "mux.json"
    lib.write_json(out)
    again = TimingLibrary.from_json(out)
    assert sorted(arc.when for arc in again.cells["MUX2"].arcs) == ["!S", "S"]


def test_case_analysis_disables_impossible_mux_arc(tmp_path: Path):
    lib_path = tmp_path / "mux.lib"
    _write_mux_lib(lib_path)
    lib = TimingLibrary.from_liberty(lib_path)
    nl = _mux_netlist()

    conservative = analyze_timing(nl, lib, 10.0)
    select_a = analyze_timing(nl, lib, 10.0, case_analysis={"S": 0})
    select_b = analyze_timing(nl, lib, 10.0, case_analysis={"port:S": 1})

    assert conservative.arrivals["port:Y"] == pytest.approx(5.0)
    assert select_a.arrivals["port:Y"] == pytest.approx(1.0)
    assert select_b.arrivals["port:Y"] == pytest.approx(5.0)
    assert conservative.case_analysis["conditional_arcs"]["unknown"] == 2
    assert select_a.case_analysis["conditional_arcs"] == {"total": 2, "enabled": 1, "disabled": 1, "unknown": 0}


def test_sdc_set_case_analysis(tmp_path: Path):
    sdc = tmp_path / "mode.sdc"
    sdc.write_text(
        "create_clock -name clk -period 10 [get_ports A]\n"
        "set_case_analysis 0 [get_ports S]\n"
        "set_case_analysis 1 [get_pins u_mux/S]\n",
        encoding="utf-8",
    )
    constraints = parse_sdc(sdc)
    assert constraints.case_analysis == {"port:S": 0, "pin:u_mux/S": 1}
    result = validate_sdc(constraints, _mux_netlist())
    assert result.ready
    assert constraints.to_dict()["case_analysis"]["port:S"] == 0


def test_conflicting_case_aliases_are_rejected(tmp_path: Path):
    lib_path = tmp_path / "mux.lib"
    _write_mux_lib(lib_path)
    lib = TimingLibrary.from_liberty(lib_path)
    with pytest.raises(ValueError, match="conflicting case analysis"):
        analyze_timing(_mux_netlist(), lib, 10.0, case_analysis={"S": 0, "port:S": 1})


def test_conditional_setup_check_respects_case_analysis(tmp_path: Path):
    lib_path = tmp_path / "ff.lib"
    lib_path.write_text(
        '''
library(test) {
  time_unit : "1ns";
  cell(DFFEN) {
    pin(D) {
      direction : input;
      timing() { related_pin : "CLK"; timing_type : setup_rising; when : "EN"; constraint : 1.0; }
    }
    pin(CLK) { direction : input; }
    pin(EN) { direction : input; }
    pin(Q) {
      direction : output;
      timing() { related_pin : "CLK"; timing_type : rising_edge; intrinsic_rise : 0.2; intrinsic_fall : 0.2; }
    }
  }
}
''',
        encoding="utf-8",
    )
    nl = Netlist.from_dict(
        {
            "name": "ff",
            "ports": {
                "clk": {"direction": "input", "net": "clk"},
                "d": {"direction": "input", "net": "d"},
                "en": {"direction": "input", "net": "en"},
                "q": {"direction": "output", "net": "q"},
            },
            "cell_types": {"DFFEN": {"inputs": ["D", "CLK", "EN"], "outputs": ["Q"]}},
            "cells": [{"name": "u_ff", "type": "DFFEN", "connections": {"D": "d", "CLK": "clk", "EN": "en", "Q": "q"}}],
        }
    )
    lib = TimingLibrary.from_liberty(lib_path)
    unknown = analyze_timing(nl, lib, 10.0, clock_port="clk")
    disabled = analyze_timing(nl, lib, 10.0, clock_port="clk", case_analysis={"en": 0})
    enabled = analyze_timing(nl, lib, 10.0, clock_port="clk", case_analysis={"en": 1})
    assert len(unknown.setup_checks) == 1
    assert len(disabled.setup_checks) == 0
    assert len(enabled.setup_checks) == 1
    assert disabled.case_analysis["conditional_checks"]["disabled"] == 1


def test_conditional_internal_power_uses_pin_values(tmp_path: Path):
    lib_path = tmp_path / "power.lib"
    lib_path.write_text(
        '''
library(test) {
  time_unit : "1ns";
  power_unit : "1mW";
  cell(MUXP) {
    pin(A) { direction : input; }
    pin(S) { direction : input; }
    pin(Y) {
      direction : output;
      internal_power() {
        related_pin : "A";
        when : "!S";
        rise_power(scalar) { values("1.0"); }
        fall_power(scalar) { values("1.0"); }
      }
      internal_power() {
        related_pin : "A";
        when : "S";
        rise_power(scalar) { values("2.0"); }
        fall_power(scalar) { values("2.0"); }
      }
    }
  }
}
''',
        encoding="utf-8",
    )
    lib = TimingLibrary.from_liberty(lib_path)
    unknown = lib.characterize_power("MUXP")
    s0 = lib.characterize_power("MUXP", pin_values={"S": 0})
    s1 = lib.characterize_power("MUXP", pin_values={"S": 1})
    assert unknown["internal_power_sum_average"] == pytest.approx(3.0)
    assert s0["internal_power_sum_average"] == pytest.approx(1.0)
    assert s1["internal_power_sum_average"] == pytest.approx(2.0)
    assert s0["conditional_power_arcs"] == {"total": 2, "enabled": 1, "disabled": 1, "unknown": 0}
