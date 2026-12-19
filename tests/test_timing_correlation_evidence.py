"""Validate timing-correlation verdicts with synthetic tool reports."""
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


def compare(tmp_path, candidate, reference):
    cand_path, ref_path = tmp_path / "candidate.json", tmp_path / "reference.json"
    cand_path.write_text(json.dumps(candidate), encoding="utf-8")
    ref_path.write_text(json.dumps(reference), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-m", "openeda", "correlate-timing",
         str(cand_path), str(ref_path)], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    return run.returncode, json.loads(run.stdout)


@pytest.mark.parametrize("field,key", [("setup_tns", "tns_setup"), ("hold_tns", "tns_hold")])
def test_total_negative_slack_can_fail_with_identical_wns(tmp_path, field, key):
    ref = {"sta": {"setup_wns": -0.12, "hold_wns": -0.04, field: -0.80}}
    cand = {"post_route_sta": {"setup_wns": -0.12, "hold_wns": -0.04, field: -0.60}}
    code, report = compare(tmp_path, cand, ref)
    assert code == 1
    assert report["status"] == "FAIL"
    assert [v["metric"] for v in report["violations"]] == [key]
    assert report["summary"]["maximum_error_ns"] == pytest.approx(0.20)


def test_matching_path_labels_with_no_measured_slack_are_not_evidence(tmp_path):
    path = {"startpoint": "reg1/Q", "endpoint": "reg2/D", "check": "hold", "delay": 0.5}
    code, report = compare(tmp_path, {"paths": [path]}, {"top_paths": [path]})
    assert code == 1
    assert report["status"] == "NOT_COMPARABLE"
    assert report["summary"]["matched_paths"] == 1
    assert report["summary"]["maximum_error_ns"] is None


def test_measured_tns_passes_when_it_agrees_within_tolerance(tmp_path):
    code, report = compare(tmp_path, {"tns_hold": -0.60}, {"tns_hold": -0.61})
    assert code == 0
    assert report["status"] == "PASS"
    assert report["summary"]["maximum_error_ns"] == pytest.approx(0.01)
