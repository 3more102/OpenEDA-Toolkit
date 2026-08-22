import json
from pathlib import Path
import pytest

from openeda.closure import build_closure_ledger, extract_closure_issues
from openeda.closure_triage import (
    ClosureAssignmentRule,
    evaluate_closure_policy,
    load_closure_assignments,
    triage_closure_ledger,
    write_closure_triage_html,
)


def ledger(*findings):
    report={"schema":"openeda-design-check-v1","findings":list(findings)}
    return build_closure_ledger(extract_closure_issues(report))


def issue(severity, code, obj):
    return {"severity":severity,"code":code,"message":code,"object":obj}


def test_assignment_rule_sets_owner_and_priority():
    data=ledger(issue("ERROR","LIB_MISSING","u1"))
    rule=ClosureAssignmentRule(id="DESIGN",owner="physical-team",category="DESIGN",priority="P0")
    triage=triage_closure_ledger(data,assignments=[rule])
    row=triage["issues"][0]
    assert row["owner"] == "physical-team"
    assert row["priority"] == "P0"
    assert row["assignment_rule_id"] == "DESIGN"
    assert triage["summary"]["unassigned_open_errors"] == 0


def test_default_priority_and_baseline_change_are_deterministic():
    base=ledger(issue("WARNING","OLD","u_old"), issue("ERROR","KEEP","u_keep"))
    cur=ledger(issue("ERROR","KEEP","u_keep"), issue("ERROR","NEW","u_new"))
    triage=triage_closure_ledger(cur,baseline=base)
    by_code={x["code"]:x for x in triage["issues"]}
    assert by_code["KEEP"]["change"] == "PERSISTENT"
    assert by_code["NEW"]["change"] == "NEW"
    assert by_code["NEW"]["priority"] == "P1"
    assert by_code["NEW"]["priority_score"] == 90


def test_overlapping_assignments_are_conflict_not_silent_owner():
    data=ledger(issue("ERROR","BAD","u1"))
    rules=[
        ClosureAssignmentRule(id="A",owner="team-a",code="BAD"),
        ClosureAssignmentRule(id="B",owner="team-b",object="u1"),
    ]
    triage=triage_closure_ledger(data,assignments=rules)
    row=triage["issues"][0]
    assert "owner" not in row
    assert row["assignment_conflict"] is True
    assert triage["summary"]["assignment_conflicts"] == 1
    assert triage["assignment_conflicts"][0]["owners"] == ["team-a","team-b"]


def test_unused_assignment_rule_is_audited(tmp_path: Path):
    path=tmp_path/"assign.json"
    path.write_text(json.dumps({"assignments":[{"id":"NOPE","owner":"nobody","code":"NO_MATCH"}]}))
    rules=load_closure_assignments(path)
    triage=triage_closure_ledger(ledger(issue("WARNING","WARN","u1")),assignments=rules)
    assert triage["summary"]["unused_assignment_rules"] == 1
    assert triage["assignment_audit"][0]["status"] == "unused"


def test_duplicate_assignment_ids_are_rejected(tmp_path: Path):
    path=tmp_path/"assign.json"
    path.write_text(json.dumps({"assignments":[{"id":"X","owner":"a"},{"id":"X","owner":"b"}]}))
    with pytest.raises(ValueError):
        load_closure_assignments(path)


def test_policy_gate_passes_owned_error_when_limits_allow_it():
    triage=triage_closure_ledger(
        ledger(issue("ERROR","BAD","u1")),
        assignments=[ClosureAssignmentRule(id="A",owner="timing",code="BAD")],
    )
    policy={"max_open_errors":1,"max_unassigned_open_errors":0,"require_owner_for_severity":["ERROR","FATAL"]}
    result=evaluate_closure_policy(triage,policy)
    assert result["passed"] is True
    assert result["summary"]["failed_checks"] == 0


def test_policy_gate_detects_new_unowned_error():
    base=ledger(issue("WARNING","OLD","u_old"))
    triage=triage_closure_ledger(ledger(issue("ERROR","NEW_ERR","u2")),baseline=base)
    result=evaluate_closure_policy(triage,{"max_new_errors":0,"max_unassigned_open_errors":0})
    assert result["passed"] is False
    assert {x["check"] for x in result["failed"]} == {"new_errors","unassigned_open_errors"}


def test_policy_category_limit():
    triage=triage_closure_ledger(ledger(issue("WARNING","W1","u1"),issue("WARNING","W2","u2")))
    result=evaluate_closure_policy(triage,{"max_open_by_category":{"DESIGN":1}})
    assert result["passed"] is False
    assert result["failed"][0]["actual"] == 2


def test_triage_html_contains_owner_and_change(tmp_path: Path):
    base=ledger()
    triage=triage_closure_ledger(
        ledger(issue("ERROR","BAD","u1")),
        baseline=base,
        assignments=[ClosureAssignmentRule(id="A",owner="sta-team",code="BAD")],
    )
    out=write_closure_triage_html(triage,tmp_path/"triage.html")
    text=out.read_text()
    assert "sta-team" in text and "NEW" in text and "P1" in text


def test_new_issue_policy_requires_baseline_tracking():
    triage=triage_closure_ledger(ledger(issue("ERROR","BAD","u1")))
    with pytest.raises(ValueError,match="require triage generated with --baseline"):
        evaluate_closure_policy(triage,{"max_new_errors":0})
