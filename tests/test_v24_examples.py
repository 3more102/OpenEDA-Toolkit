from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "v24"


def _run_cli(*args: str) -> dict:
    env = os.environ.copy()
    src = str(ROOT / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    completed = subprocess.run(
        [sys.executable, "-m", "openeda", *args],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(completed.stdout)


def test_v24_conditional_mux_example_selects_a_path():
    report = _run_cli(
        "sta",
        str(EXAMPLES / "mux_netlist.json"),
        "--lib",
        str(EXAMPLES / "mux.lib"),
        "--sdc",
        str(EXAMPLES / "case_analysis.sdc"),
    )
    assert report["met_timing"] is True
    assert report["critical_endpoint"] == "port:Y"
    assert report["top_paths"][0]["arrival"] == pytest.approx(1.0)
    assert report["case_analysis"]["assignments"] == {"port:S": 0}
    assert report["case_analysis"]["conditional_arcs"] == {
        "total": 2,
        "enabled": 1,
        "disabled": 1,
        "unknown": 0,
    }


def test_v24_temporal_cdc_example_is_clean_but_not_formal_proof():
    report = _run_cli(
        "cdc-temporal",
        str(EXAMPLES / "protocol_trace.vcd"),
        "--intent",
        str(EXAMPLES / "protocols.json"),
        "--fail-on-error",
    )
    assert report["ready"] is True
    assert report["formal_proof"] is False
    assert report["summary"] == {"protocols": 3, "pass": 3, "warning": 0, "error": 0}


def test_v24_conditional_power_example_filters_inactive_arc():
    report = _run_cli(
        "liberty-power",
        str(EXAMPLES / "mux.lib"),
        "--cell",
        "MUX2",
        "--pin-value",
        "S=0",
    )
    assert report["internal_power_sum_average"] == pytest.approx(1.0)
    assert report["conditional_power_arcs"] == {
        "total": 2,
        "enabled": 1,
        "disabled": 1,
        "unknown": 0,
    }
