import json
from pathlib import Path

import openeda
from openeda.closure import build_closure_from_files, diff_closure_ledgers

ROOT = Path(__file__).resolve().parents[1]


def test_v30_version():
    assert openeda.__version__ == "3.0.0"


def test_v30_example_current_closure_is_ready_with_visible_waiver():
    ledger = build_closure_from_files(
        [ROOT / "examples/v30/current_design_check.json", ROOT / "examples/v30/current_cdc_protocol.json"],
        waiver_path=ROOT / "examples/v30/closure_waivers.json",
        as_of="2026-08-21",
    )
    assert ledger["ready"] is True
    assert ledger["summary"]["issues"] == 3
    assert ledger["summary"]["waived"] == 1
    assert ledger["summary"]["open_errors"] == 0
    waived = [x for x in ledger["issues"] if x["waived"]]
    assert len(waived) == 1 and waived[0]["waiver_id"] == "LP-LEF-001"


def test_v30_example_baseline_diff_counts():
    baseline = build_closure_from_files([ROOT / "examples/v30/baseline_design_check.json"], as_of="2026-08-21")
    current = build_closure_from_files(
        [ROOT / "examples/v30/current_design_check.json", ROOT / "examples/v30/current_cdc_protocol.json"],
        waiver_path=ROOT / "examples/v30/closure_waivers.json",
        as_of="2026-08-21",
    )
    diff = diff_closure_ledgers(baseline, current)
    assert diff["summary"]["new"] == 2
    assert diff["summary"]["resolved"] == 1
    assert diff["summary"]["persistent"] == 1
