"""Verify PDNSim's Voltage field, without treating placement data as volts."""
import json
import subprocess
import sys

import pytest

from openeda.metrics import parse_ir_drop_voltage_csv
from openeda.quality import evaluate_quality_gates


def report(tmp_path, data):
    path = tmp_path / "ir_drop.csv"
    path.write_text(data, encoding="utf-8")
    return path


def test_pdn_voltage_ignores_coordinates_and_numeric_instance(tmp_path):
    path = report(tmp_path, (
        "Instance,Terminal,Layer,X location,Y location,Voltage\n"
        "0,VPWR,M1,0,42,0.97\n"
        '"named,cell",VPWR,M1,-5,207,9.5e-1\n'
    ))
    metrics = parse_ir_drop_voltage_csv(path, supply_voltage=1.0)
    assert metrics["samples"] == 2
    assert metrics["min_voltage"] == pytest.approx(0.95)
    assert metrics["max_voltage"] == pytest.approx(0.97)
    assert metrics["worst_drop_percent"] == pytest.approx(5.0)


def test_zero_voltage_is_retained_missing_and_nonfinite_are_not(tmp_path):
    path = report(tmp_path, (
        "\ufeff Voltage (V),instance,x\n"
        "0,u0,3\n"
        "nan,u1,0\n"
        "+inf,u2,0\n"
        "1e999,u3,0\n"
        ",u4,0\n"
        "-0.3,u5,5\n"
        "0.45,u6,48\n"
    ))
    metrics = parse_ir_drop_voltage_csv(path)
    assert metrics == {"samples": 2, "min_voltage": 0.0, "max_voltage": 0.45}


@pytest.mark.parametrize("header", ["x,layer,y", "Voltage,Voltage (V),Layer"])
def test_unknown_or_ambiguous_voltage_report_is_not_a_valid_measurement(tmp_path, header):
    path = report(tmp_path, f"{header}\n.2,.3,1\n")
    assert parse_ir_drop_voltage_csv(path, supply_voltage=1.0) == {
        "samples": 0, "min_voltage": None, "max_voltage": None,
    }


def test_pnr_cli_and_quality_gate_use_voltage_field(tmp_path):
    report(tmp_path, (
        "Instance,Terminal,Layer,X location,Y location,Voltage\n"
        "u0,VPWR,M1,0,0,0.96\n"
        "u1,VPWR,M1,15,45,0.98\n"
    ))
    done = subprocess.run(
        [sys.executable, "-m", "openeda", "pnr-metrics", str(tmp_path), "--supply-voltage", "1"],
        capture_output=True, text=True, check=True,
    )
    stage = json.loads(done.stdout)
    assert stage["metrics"]["ir_drop"]["worst_drop_v"] == pytest.approx(0.04)
    gates = evaluate_quality_gates(
        {"stages": {"physical_design": {"metrics": stage["metrics"]}}},
        {"max_ir_drop_percent": 5},
    )
    assert gates["success"]
