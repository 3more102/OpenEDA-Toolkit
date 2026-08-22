import json
from pathlib import Path

import pytest

from openeda.closure_history import (
    build_closure_history,
    evaluate_closure_history_policy,
    write_closure_history_html,
)


def snap(day, *issues):
    return {
        "schema": "openeda-closure-triage-v1",
        "as_of": day,
        "issues": list(issues),
        "summary": {},
    }


def issue(issue_id, severity="ERROR", *, waived=False, owner="sta", priority="P1", code="BAD"):
    return {
        "issue_id": issue_id,
        "source": "openeda-internal-sta",
        "category": "TIMING",
        "severity": severity,
        "code": code,
        "message": code,
        "object": "u1/D",
        "waived": waived,
        "owner": owner,
        "priority": priority,
    }


def by_id(history, issue_id):
    return next(x for x in history["issues"] if x["issue_id"] == issue_id)


def test_history_tracks_new_persistent_resolved_and_reopened():
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A"), issue("OE-B", severity="WARNING")),
        snap("2026-08-05", issue("OE-A")),
        snap("2026-08-10"),
        snap("2026-08-20", issue("OE-A")),
    ])
    a = by_id(history, "OE-A")
    b = by_id(history, "OE-B")
    assert [x["state"] for x in a["timeline"]] == ["NEW", "PERSISTENT", "RESOLVED", "REOPENED"]
    assert a["reopen_count"] == 1
    assert a["current_open"] is True
    assert a["current_episode_age_days"] == 0
    assert a["current_persistent_runs"] == 1
    assert b["current_present"] is False
    assert b["time_to_first_resolution_days"] == 4
    assert history["summary"]["reopened_issues"] == 1
    assert history["runs"][-1]["reopened"] == 1


def test_history_age_and_persistent_runs_use_current_episode():
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A")),
        snap("2026-08-10", issue("OE-A")),
        snap("2026-08-20", issue("OE-A")),
    ])
    a = by_id(history, "OE-A")
    assert a["current_episode_age_days"] == 19
    assert a["current_persistent_runs"] == 3
    assert history["summary"]["oldest_open_age_days"] == 19
    assert history["summary"]["max_current_persistent_runs"] == 3


def test_waived_current_issue_is_present_but_not_open():
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A")),
        snap("2026-08-02", issue("OE-A", waived=True)),
    ])
    a = by_id(history, "OE-A")
    assert a["current_present"] is True
    assert a["current_open"] is False
    assert history["summary"]["currently_waived"] == 1
    assert history["summary"]["current_open"] == 0


def test_history_rejects_duplicate_dates_and_single_snapshot():
    with pytest.raises(ValueError, match="at least two"):
        build_closure_history([snap("2026-08-01")])
    with pytest.raises(ValueError, match="unique as_of"):
        build_closure_history([snap("2026-08-01"), snap("2026-08-01")])


def test_history_policy_detects_age_persistence_and_reopen():
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A")),
        snap("2026-08-10"),
        snap("2026-08-20", issue("OE-A")),
        snap("2026-08-30", issue("OE-A")),
    ])
    result = evaluate_closure_history_policy(history, {
        "max_open_issue_age_days": 5,
        "max_persistent_runs": 1,
        "max_reopen_count_per_issue": 0,
        "max_reopened_open_errors": 0,
    })
    assert result["passed"] is False
    assert {x["check"] for x in result["failed"]} == {
        "open_issue_age_days", "persistent_runs", "reopen_count_per_issue", "reopened_open_errors"
    }


def test_history_policy_per_severity_and_priority():
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A", severity="WARNING", priority="P2")),
        snap("2026-08-10", issue("OE-A", severity="WARNING", priority="P2")),
    ])
    result = evaluate_closure_history_policy(history, {
        "max_open_age_days_by_severity": {"WARNING": 5},
        "max_open_age_days_by_priority": {"P2": 20},
    })
    assert result["passed"] is False
    assert result["failed"][0]["check"] == "open_age_days:severity:WARNING"


def test_history_html_contains_run_trend_and_aging(tmp_path: Path):
    history = build_closure_history([
        snap("2026-08-01", issue("OE-A")),
        snap("2026-08-10", issue("OE-A")),
    ], labels=["baseline", "current"])
    out = write_closure_history_html(history, tmp_path / "history.html")
    text = out.read_text()
    assert "Run trend" in text and "Current open aging" in text
    assert "baseline" in text and "OE-A" in text
