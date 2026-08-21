from pathlib import Path
import json

from openeda.netlist import Netlist
from openeda.power_intent import PowerIntent, analyze_power_intent
from openeda.upf_subset import parse_upf_subset


def _netlist(*, with_iso=True, retention_type="RETFF"):
    cells = [
        {"name": "u_core/src", "type": "BUF", "connections": {"A": "in", "Y": "n0"}},
        {"name": "u_ls", "type": "LS_UP", "connections": {"A": "n0", "Y": "n1"}},
    ]
    sink_net = "n1"
    if with_iso:
        cells.append({"name": "u_iso", "type": "ISO0", "connections": {"A": "n1", "Y": "n2"}})
        sink_net = "n2"
    cells.extend([
        {"name": "u_aon/sink", "type": "BUF", "connections": {"A": sink_net, "Y": "out"}},
        {"name": "u_core/state0", "type": retention_type, "connections": {"D": "state_d", "Q": "state_q"}},
    ])
    return Netlist.from_dict({
        "name": "lp_demo",
        "ports": {
            "in": {"direction": "input", "net": "in"},
            "state_d": {"direction": "input", "net": "state_d"},
            "out": {"direction": "output", "net": "out"},
        },
        "cell_types": {
            "BUF": {"inputs": ["A"], "outputs": ["Y"]},
            "LS_UP": {"inputs": ["A"], "outputs": ["Y"]},
            "ISO0": {"inputs": ["A"], "outputs": ["Y"]},
            "DFF": {"inputs": ["D"], "outputs": ["Q"]},
            "RETFF": {"inputs": ["D"], "outputs": ["Q"]},
        },
        "cells": cells,
    })


def _intent():
    return PowerIntent.from_dict({
        "default_domain": "PD_AON",
        "domains": [
            {"name": "PD_CORE", "voltage": 0.8, "elements": ["u_core/*"], "always_on": False},
            {"name": "PD_AON", "voltage": 1.0, "elements": ["u_aon/*"], "always_on": True},
        ],
        "port_domains": {"in": "PD_CORE", "state_d": "PD_CORE", "out": "PD_AON"},
        "level_shifters": [
            {"name": "LS_CORE_AON", "from": "PD_CORE", "to": "PD_AON", "cell_types": ["LS_UP"]}
        ],
        "isolation": [
            {"name": "ISO_CORE_AON", "from": "PD_CORE", "to": "PD_AON", "cell_types": ["ISO0"], "clamp_value": 0}
        ],
        "retention": [
            {"name": "RET_CORE", "domain": "PD_CORE", "elements": ["u_core/state*"], "cell_types": ["RETFF"]}
        ],
        "power_states": [
            {"name": "RUN", "domains": {"PD_CORE": "ON", "PD_AON": "ON"}},
            {"name": "CORE_OFF", "domains": {"PD_CORE": "OFF", "PD_AON": "ON"}},
        ],
    })


def test_power_intent_passes_ls_iso_and_retention():
    report = analyze_power_intent(_netlist(), _intent())
    assert report["ready"] is True
    assert report["summary"]["errors"] == 0
    crossing = next(x for x in report["crossings"] if x["source"]["object"] == "u_core/src/Y")
    assert crossing["level_shifter_required"] is True
    assert crossing["isolation_required"] is True
    assert crossing["status"] == "PASS"
    assert [x["cell_type"] for x in crossing["interface_path"]] == ["LS_UP", "ISO0"]
    assert crossing["level_shifter_devices"][0]["instance"] == "u_ls"
    assert crossing["isolation_devices"][0]["instance"] == "u_iso"
    assert report["retention"][0]["status"] == "PASS"


def test_power_intent_detects_missing_isolation():
    report = analyze_power_intent(_netlist(with_iso=False), _intent())
    assert report["ready"] is False
    assert any(x["code"] == "MISSING_ISOLATION" for x in report["findings"])
    crossing = next(x for x in report["crossings"] if x["source"]["object"] == "u_core/src/Y")
    assert crossing["level_shifter_devices"]
    assert crossing["isolation_devices"] == []


def test_power_intent_detects_retention_mismatch():
    report = analyze_power_intent(_netlist(retention_type="DFF"), _intent())
    assert report["ready"] is False
    assert any(x["code"] == "RETENTION_IMPLEMENTATION_MISMATCH" for x in report["findings"])
    assert report["retention"][0]["violations"][0]["reason"] == "non_retention_type"


def test_domain_overlap_is_error():
    data = {
        "domains": [
            {"name": "A", "voltage": 1.0, "elements": ["u_core/*"]},
            {"name": "B", "voltage": 1.0, "elements": ["u_core/state*"]},
        ]
    }
    report = analyze_power_intent(_netlist(), PowerIntent.from_dict(data))
    assert report["ready"] is False
    assert any(x["code"] == "DOMAIN_OVERLAP" for x in report["findings"])


def test_upf_subset_inventory_reports_supported_and_unsupported(tmp_path: Path):
    upf = tmp_path / "design.upf"
    upf.write_text("""
create_power_domain PD_CORE -elements {u_core/*}
create_supply_net VDD_CORE -domain PD_CORE
set_isolation ISO_CORE -domain PD_CORE -applies_to outputs -clamp_value 0
set_level_shifter LS_CORE -domain PD_CORE -applies_to outputs -rule low_to_high
set_retention RET_CORE -domain PD_CORE -elements {u_core/state*}
add_power_state PD_CORE -state ON
set_port_attributes -ports {in out} -driver_supply VDD_CORE
""", encoding="utf-8")
    report = parse_upf_subset(upf).to_dict()
    assert report["summary"]["commands"] == 7
    assert report["summary"]["supported_commands"] == 6
    assert report["summary"]["unsupported_commands"] == 1
    assert report["unsupported"][0]["command"] == "set_port_attributes"
    domain = report["commands"][0]
    assert domain["command"] == "create_power_domain"
    assert domain["options"]["-elements"] == ["u_core/*"]
