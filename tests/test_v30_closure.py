from datetime import date
import json
from pathlib import Path

from openeda.closure import (
    ClosureWaiver,
    build_closure_ledger,
    diff_closure_ledgers,
    extract_closure_issues,
    load_closure_waivers,
    write_closure_html,
)


def design_report():
    return {
        "schema": "openeda-design-check-v1",
        "ready": False,
        "findings": [
            {"severity": "ERROR", "code": "LIBERTY_CELL_MISSING", "message": "missing BUF_X1", "object": "BUF_X1"},
            {"severity": "WARNING", "code": "DEF_COMPONENT_MISSING", "message": "u2 absent", "object": "u2"},
        ],
    }


def test_stable_issue_ids_do_not_depend_on_source_file():
    a = extract_closure_issues(design_report(), source_file="run_a.json")
    b = extract_closure_issues(design_report(), source_file="run_b.json")
    assert [x.issue_id for x in a] == [x.issue_id for x in b]


def test_active_waiver_keeps_issue_visible_but_closes_gate():
    issues = extract_closure_issues(design_report())
    waiver = ClosureWaiver(
        id="W-001",
        source="openeda-design-check-v1",
        code="LIBERTY_CELL_MISSING",
        object="BUF_*",
        justification="temporary characterized macro handoff",
        expires="2026-12-31",
    )
    ledger = build_closure_ledger(issues, waivers=[waiver], as_of=date(2026, 8, 21))
    assert ledger["ready"] is True
    assert ledger["summary"]["waived"] == 1
    assert ledger["summary"]["open_errors"] == 0
    row = next(x for x in ledger["issues"] if x["code"] == "LIBERTY_CELL_MISSING")
    assert row["waived"] is True and row["waiver_id"] == "W-001"
    assert any(x["status"] == "used" for x in ledger["waiver_audit"])


def test_expired_waiver_does_not_hide_error():
    issue = extract_closure_issues(design_report())[0]
    waiver = ClosureWaiver(id="OLD", justification="expired", issue_id=issue.issue_id, expires="2026-01-01")
    ledger = build_closure_ledger([issue], waivers=[waiver], as_of=date(2026, 8, 21))
    assert ledger["ready"] is False
    assert ledger["issues"][0]["waived"] is False
    assert ledger["waiver_audit"][0]["status"] == "expired"
    assert ledger["waiver_audit"][0]["matched_issue_ids"] == [issue.issue_id]


def test_unused_waiver_is_audited(tmp_path: Path):
    path = tmp_path / "waivers.json"
    path.write_text(json.dumps({"waivers": [{"id": "UNUSED", "code": "NOPE", "justification": "audit me"}]}))
    waivers = load_closure_waivers(path)
    ledger = build_closure_ledger([], waivers=waivers, as_of=date(2026, 8, 21))
    assert ledger["summary"]["unused_waivers"] == 1
    assert ledger["waiver_audit"][0]["status"] == "unused"


def test_closure_diff_tracks_new_resolved_persistent():
    base_issues = extract_closure_issues(design_report())
    baseline = build_closure_ledger(base_issues, as_of=date(2026, 8, 21))
    current_report = {
        "schema": "openeda-design-check-v1",
        "findings": [
            {"severity": "WARNING", "code": "DEF_COMPONENT_MISSING", "message": "u2 absent changed wording", "object": "u2"},
            {"severity": "ERROR", "code": "LEF_MACRO_MISSING", "message": "AND2 missing", "object": "AND2"},
        ],
    }
    current = build_closure_ledger(extract_closure_issues(current_report), as_of=date(2026, 8, 21))
    diff = diff_closure_ledgers(baseline, current)
    assert diff["summary"] == {"new": 1, "resolved": 1, "persistent": 1, "waiver_changed": 0, "severity_changed": 0}
    assert diff["persistent"][0]["code"] == "DEF_COMPONENT_MISSING"


def test_cdc_adapter_normalizes_error_and_warning():
    report = {
        "schema": "openeda-cdc-protocol-v1",
        "findings": [
            {"protocol_id": "bus", "status": "ERROR", "code": "unsynchronized_member", "message": "unsafe"},
            {"protocol_id": "gray", "status": "WARNING", "code": "gray_temporal_property_unproven", "message": "needs proof"},
            {"protocol_id": "ok", "status": "PASS", "code": "coherent_structure", "message": "ok"},
        ],
    }
    issues = extract_closure_issues(report)
    assert [(x.object, x.severity) for x in issues] == [("bus", "ERROR"), ("gray", "WARNING")]


def test_rdc_adapter_normalizes_nested_targets():
    report = {
        "schema": "openeda-rdc-intent-v1",
        "resets": [{
            "intent": {"name": "rst_core"},
            "targets": [
                {"cell": "u_ff", "pin": "RN", "domain": "clk", "reset_net": "rst_n", "classification": "direct_async_reset", "severity": "error", "reason": "unsafe"},
                {"cell": "u_ok", "pin": "RN", "classification": "synchronized_deassertion", "severity": "info", "reason": "safe"},
            ],
        }],
    }
    issues = extract_closure_issues(report)
    assert len(issues) == 1
    assert issues[0].code == "DIRECT_ASYNC_RESET"
    assert issues[0].object == "u_ff/RN"
    assert issues[0].category == "RDC"


def test_ir_adapter_emits_per_node_issue():
    report = {
        "schema": "openeda-ir-network-v1",
        "violations": ["n2"],
        "nodes": [
            {"node": "n1", "drop_percent": 1.0, "violating": False},
            {"node": "n2", "drop_percent": 4.2, "drop_v": 0.042, "voltage_v": 0.958, "violating": True},
        ],
    }
    issues = extract_closure_issues(report)
    assert len(issues) == 1
    assert issues[0].code == "IR_DROP_LIMIT"
    assert issues[0].object == "n2"


def test_raw_sta_adapter_emits_negative_check_issue():
    report = {
        "met_timing": False,
        "worst_slack": -0.2,
        "setup_checks": [{"kind": "setup", "endpoint": "pin:u1/D", "slack": -0.2, "required": 1.0, "data_arrival": 1.2}],
        "hold_checks": [], "recovery_checks": [], "removal_checks": [], "pulse_width_checks": [], "min_period_checks": [],
    }
    issues = extract_closure_issues(report)
    assert len(issues) == 1
    assert issues[0].code == "TIMING_SETUP_VIOLATION"
    assert issues[0].object == "pin:u1/D"
    assert issues[0].category == "TIMING"


def test_html_writer_contains_issue_id(tmp_path: Path):
    ledger = build_closure_ledger(extract_closure_issues(design_report()), as_of=date(2026, 8, 21))
    out = write_closure_html(ledger, tmp_path / "closure.html")
    text = out.read_text()
    assert "OpenEDA Closure Ledger" in text
    assert ledger["issues"][0]["issue_id"] in text


def test_reusing_issue_objects_does_not_leak_previous_waiver_state():
    issue = extract_closure_issues(design_report())[0]
    waiver = ClosureWaiver(id="W", justification="temporary", issue_id=issue.issue_id)
    first = build_closure_ledger([issue], waivers=[waiver], as_of=date(2026, 8, 21))
    assert first["issues"][0]["waived"] is True
    second = build_closure_ledger([issue], waivers=[], as_of=date(2026, 8, 21))
    assert second["issues"][0]["waived"] is False
    assert second["ready"] is False


def test_overlapping_active_waivers_are_conflict_not_silent_choice():
    issue = extract_closure_issues(design_report())[0]
    waivers = [
        ClosureWaiver(id="W-A", justification="first", code="LIBERTY_*"),
        ClosureWaiver(id="W-B", justification="second", object="BUF_*"),
    ]
    ledger = build_closure_ledger([issue], waivers=waivers, as_of=date(2026, 8, 21))
    assert ledger["ready"] is False
    assert ledger["issues"][0]["waived"] is False
    assert ledger["summary"]["waiver_conflicts"] == 1
    assert ledger["waiver_conflicts"][0]["waiver_ids"] == ["W-A", "W-B"]
    assert {x["status"] for x in ledger["waiver_audit"]} == {"conflict"}
