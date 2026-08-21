from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys


def _run(*args: str):
    env = dict(os.environ)
    root = Path(__file__).resolve().parents[1]
    env["PYTHONPATH"] = str(root / "src")
    return subprocess.run([sys.executable, "-m", "openeda", *args], cwd=root, env=env, text=True, capture_output=True)


def test_cdc_temporal_cli_and_fail_on_error(tmp_path: Path):
    intent = tmp_path / "intent.json"
    intent.write_text(json.dumps({"protocols": [{"id": "gray", "kind": "gray_bus", "members": ["gray*"]}]}), encoding="utf-8")
    good = tmp_path / "good.vcd"
    good.write_text(
        '$timescale 1ns $end\n$scope module top $end\n$var wire 2 ! gray [1:0] $end\n$upscope $end\n$enddefinitions $end\n#0\nb00 !\n#5\nb01 !\n#10\nb11 !\n',
        encoding="utf-8",
    )
    proc = _run("cdc-temporal", str(good), "--intent", str(intent), "--fail-on-error")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["schema"] == "openeda-cdc-temporal-v1"
    assert data["findings"][0]["status"] == "PASS"

    bad = tmp_path / "bad.vcd"
    bad.write_text(good.read_text(encoding="utf-8").replace("b01 !", "b11 !"), encoding="utf-8")
    proc = _run("cdc-temporal", str(bad), "--intent", str(intent), "--fail-on-error")
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["ready"] is False


def test_sta_cli_case_analysis_changes_timing(tmp_path: Path):
    netlist = tmp_path / "mux.json"
    netlist.write_text(
        json.dumps({
            "name": "mux",
            "ports": {"A": {"direction": "input", "net": "a"}, "B": {"direction": "input", "net": "b"}, "S": {"direction": "input", "net": "s"}, "Y": {"direction": "output", "net": "y"}},
            "cell_types": {"MUX2": {"inputs": ["A", "B", "S"], "outputs": ["Y"]}},
            "cells": [{"name": "u_mux", "type": "MUX2", "connections": {"A": "a", "B": "b", "S": "s", "Y": "y"}}],
        }),
        encoding="utf-8",
    )
    lib = tmp_path / "mux.lib"
    lib.write_text(
        '''library(test) { time_unit : "1ns"; cell(MUX2) {
          pin(A) { direction : input; } pin(B) { direction : input; } pin(S) { direction : input; }
          pin(Y) { direction : output;
            timing() { related_pin : "A"; when : "!S"; intrinsic_rise : 1; intrinsic_fall : 1; }
            timing() { related_pin : "B"; when : "S"; intrinsic_rise : 5; intrinsic_fall : 5; }
          }
        }}''',
        encoding="utf-8",
    )
    conservative = _run("sta", str(netlist), "--lib", str(lib), "--clock-period", "3")
    assert conservative.returncode == 1
    selected = _run("sta", str(netlist), "--lib", str(lib), "--clock-period", "3", "--case-analysis", "S=0")
    assert selected.returncode == 0, selected.stderr
    report = json.loads(selected.stdout)
    assert report["endpoints"]["port:Y"]["arrival"] == 1.0
    assert report["case_analysis"]["conditional_arcs"]["disabled"] == 1
