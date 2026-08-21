import json

from openeda.netlist_diff import compare_netlist_files


def _net(cell_type="BUF", input_net="a"):
    return {
        "name": "top",
        "ports": {
            "a": {"direction": "input", "net": "a"},
            "y": {"direction": "output", "net": "y"},
        },
        "cell_types": {
            "BUF": {"inputs": ["A"], "outputs": ["Y"]},
            "INV": {"inputs": ["A"], "outputs": ["Y"]},
        },
        "cells": [{"name": "u0", "type": cell_type, "connections": {"A": input_net, "Y": "y"}}],
    }


def test_structural_netlist_diff_identical(tmp_path):
    a = tmp_path / "a.json"; b = tmp_path / "b.json"
    a.write_text(json.dumps(_net())); b.write_text(json.dumps(_net()))
    result = compare_netlist_files(a, b)
    assert result["summary"]["structurally_identical"]
    assert result["summary"]["changed_cells"] == 0


def test_structural_netlist_diff_reports_type_and_connection_changes(tmp_path):
    a = tmp_path / "a.json"; b = tmp_path / "b.json"
    a.write_text(json.dumps(_net()))
    changed = _net(cell_type="INV")
    changed["ports"]["b"] = {"direction": "input", "net": "b"}
    changed["cells"][0]["connections"]["A"] = "b"
    b.write_text(json.dumps(changed))
    result = compare_netlist_files(a, b)
    assert not result["summary"]["structurally_identical"]
    assert result["summary"]["cell_type_changes"] == 1
    assert result["summary"]["connection_changes"] == 1
    assert result["ports"]["added"] == ["b"]
