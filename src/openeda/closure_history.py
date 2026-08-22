from __future__ import annotations

from copy import deepcopy
from datetime import date
from html import escape
import json
from pathlib import Path
from typing import Iterable


_SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "ERROR": 2, "FATAL": 3}
_PRIORITY_ORDER = {"P3": 0, "P2": 1, "P1": 2, "P0": 3}


def _snapshot_date(snapshot: dict) -> date:
    raw = snapshot.get("as_of")
    if not raw:
        raise ValueError("closure history snapshots require an ISO 'as_of' date")
    try:
        return date.fromisoformat(str(raw))
    except ValueError as exc:
        raise ValueError(f"invalid closure snapshot as_of date {raw!r}") from exc


def _validate_snapshot(snapshot: dict) -> None:
    if not isinstance(snapshot, dict):
        raise ValueError("closure history snapshot must be a JSON object")
    schema = str(snapshot.get("schema", ""))
    if not (schema.startswith("openeda-closure-ledger") or schema.startswith("openeda-closure-triage")):
        raise ValueError(f"closure history requires closure ledger/triage snapshots, got schema {schema!r}")
    if not isinstance(snapshot.get("issues", []), list):
        raise ValueError("closure history snapshot issues must be a list")
    _snapshot_date(snapshot)


def _index(snapshot: dict) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for row in snapshot.get("issues", []):
        if not isinstance(row, dict) or not row.get("issue_id"):
            continue
        issue_id = str(row["issue_id"])
        if issue_id in result:
            raise ValueError(f"duplicate closure issue_id {issue_id!r} within one snapshot")
        result[issue_id] = row
    return result


def _open(row: dict | None) -> bool:
    return bool(row is not None and not row.get("waived"))


def build_closure_history(snapshots: Iterable[dict], *, labels: Iterable[str] | None = None) -> dict:
    rows = [deepcopy(x) for x in snapshots]
    if len(rows) < 2:
        raise ValueError("closure history requires at least two snapshots")
    for row in rows:
        _validate_snapshot(row)

    label_rows = list(labels) if labels is not None else [f"run-{i+1}" for i in range(len(rows))]
    if len(label_rows) != len(rows):
        raise ValueError("closure history labels must match snapshot count")

    packed = sorted(
        [(_snapshot_date(row), idx, str(label_rows[idx]), row) for idx, row in enumerate(rows)],
        key=lambda x: (x[0], x[1]),
    )
    dates = [x[0] for x in packed]
    if len(set(dates)) != len(dates):
        raise ValueError("closure history requires unique as_of dates for deterministic ordering")

    run_indexes = [_index(x[3]) for x in packed]
    all_ids = sorted(set().union(*(set(x) for x in run_indexes)))
    issue_history: list[dict] = []
    run_summaries: list[dict] = []

    prev_index: dict[str, dict] = {}
    ever_seen: set[str] = set()
    for run_idx, ((run_date, _orig_idx, label, snapshot), current_index) in enumerate(zip(packed, run_indexes)):
        current_ids = set(current_index)
        prev_ids = set(prev_index)
        new_ids = current_ids - ever_seen
        reopened_ids = {x for x in current_ids if x in ever_seen and x not in prev_ids}
        persistent_ids = current_ids & prev_ids
        resolved_ids = prev_ids - current_ids
        open_rows = [x for x in current_index.values() if _open(x)]
        run_summaries.append({
            "run_index": run_idx,
            "as_of": run_date.isoformat(),
            "label": label,
            "schema": snapshot.get("schema"),
            "issues": len(current_index),
            "open": len(open_rows),
            "open_errors": sum(str(x.get("severity", "")).upper() in {"ERROR", "FATAL"} for x in open_rows),
            "waived": sum(bool(x.get("waived")) for x in current_index.values()),
            "new": len(new_ids),
            "reopened": len(reopened_ids),
            "persistent": len(persistent_ids),
            "resolved": len(resolved_ids),
        })
        ever_seen |= current_ids
        prev_index = current_index

    final_date = packed[-1][0]
    final_index = run_indexes[-1]

    for issue_id in all_ids:
        timeline: list[dict] = []
        first_seen_idx: int | None = None
        current_episode_start_idx: int | None = None
        reopen_count = 0
        consecutive_present = 0
        max_consecutive_present = 0
        last_present_idx: int | None = None
        first_resolution_idx: int | None = None
        prev_present = False
        ever = False
        owner_values: list[str] = []
        severity_values: list[str] = []
        priority_values: list[str] = []

        for idx, ((run_date, _orig_idx, label, _snapshot), index) in enumerate(zip(packed, run_indexes)):
            row = index.get(issue_id)
            present = row is not None
            event: str | None = None
            if present:
                if not ever:
                    event = "NEW"
                    first_seen_idx = idx
                    current_episode_start_idx = idx
                elif not prev_present:
                    event = "REOPENED"
                    reopen_count += 1
                    current_episode_start_idx = idx
                else:
                    event = "PERSISTENT"
                consecutive_present = consecutive_present + 1 if prev_present else 1
                max_consecutive_present = max(max_consecutive_present, consecutive_present)
                last_present_idx = idx
                ever = True
                sev = str(row.get("severity", "WARNING")).upper()
                owner = str(row.get("owner", "")) if row.get("owner") else ""
                priority = str(row.get("priority", "")) if row.get("priority") else ""
                severity_values.append(sev)
                if owner:
                    owner_values.append(owner)
                if priority:
                    priority_values.append(priority)
                timeline.append({
                    "run_index": idx,
                    "as_of": run_date.isoformat(),
                    "label": label,
                    "state": event,
                    "open": _open(row),
                    "waived": bool(row.get("waived")),
                    "severity": sev,
                    **({"owner": owner} if owner else {}),
                    **({"priority": priority} if priority else {}),
                })
            else:
                consecutive_present = 0
                if prev_present:
                    event = "RESOLVED"
                    if first_resolution_idx is None:
                        first_resolution_idx = idx
                    timeline.append({
                        "run_index": idx,
                        "as_of": run_date.isoformat(),
                        "label": label,
                        "state": "RESOLVED",
                        "open": False,
                        "waived": False,
                    })
            prev_present = present

        assert first_seen_idx is not None and last_present_idx is not None
        first_date = packed[first_seen_idx][0]
        last_present_date = packed[last_present_idx][0]
        current = final_index.get(issue_id)
        current_present = current is not None
        current_open = _open(current)
        if current_present and current_episode_start_idx is not None:
            current_episode_age_days = (final_date - packed[current_episode_start_idx][0]).days
            current_persistent_runs = 0
            for index in reversed(run_indexes):
                if issue_id not in index:
                    break
                current_persistent_runs += 1
        else:
            current_episode_age_days = 0
            current_persistent_runs = 0

        record = {
            "issue_id": issue_id,
            "first_seen": first_date.isoformat(),
            "last_seen": last_present_date.isoformat(),
            "span_days": (last_present_date - first_date).days,
            "seen_runs": sum(issue_id in x for x in run_indexes),
            "reopen_count": reopen_count,
            "max_consecutive_present_runs": max_consecutive_present,
            "current_present": current_present,
            "current_open": current_open,
            "current_episode_age_days": current_episode_age_days,
            "current_persistent_runs": current_persistent_runs,
            "owner_changes": sum(a != b for a, b in zip(owner_values, owner_values[1:])),
            "severity_changes": sum(a != b for a, b in zip(severity_values, severity_values[1:])),
            "priority_changes": sum(a != b for a, b in zip(priority_values, priority_values[1:])),
            "timeline": timeline,
        }
        if first_resolution_idx is not None:
            record["first_resolution"] = packed[first_resolution_idx][0].isoformat()
            record["time_to_first_resolution_days"] = (packed[first_resolution_idx][0] - first_date).days
        if current is not None:
            for key in ("severity", "category", "code", "object", "message", "owner", "priority", "waived", "waiver_id", "source"):
                if key in current:
                    record[f"current_{key}"] = current[key]
        issue_history.append(record)

    current_open_records = [x for x in issue_history if x["current_open"]]
    current_open_errors = [x for x in current_open_records if str(x.get("current_severity", "")).upper() in {"ERROR", "FATAL"}]
    reopened_records = [x for x in issue_history if x["reopen_count"] > 0]
    current_by_owner: dict[str, int] = {}
    for row in current_open_records:
        owner = str(row.get("current_owner", "UNASSIGNED"))
        current_by_owner[owner] = current_by_owner.get(owner, 0) + 1

    issue_history.sort(
        key=lambda x: (
            not x["current_open"],
            -_SEVERITY_ORDER.get(str(x.get("current_severity", "INFO")).upper(), 0),
            -int(x["current_episode_age_days"]),
            str(x["issue_id"]),
        )
    )

    return {
        "schema": "openeda-closure-history-v1",
        "schema_revision": 1,
        "start_as_of": packed[0][0].isoformat(),
        "end_as_of": final_date.isoformat(),
        "summary": {
            "runs": len(packed),
            "unique_issues": len(issue_history),
            "current_present": sum(x["current_present"] for x in issue_history),
            "current_open": len(current_open_records),
            "current_open_errors": len(current_open_errors),
            "currently_waived": sum(x["current_present"] and not x["current_open"] for x in issue_history),
            "currently_resolved": sum(not x["current_present"] for x in issue_history),
            "reopened_issues": len(reopened_records),
            "total_reopens": sum(int(x["reopen_count"]) for x in issue_history),
            "oldest_open_age_days": max((int(x["current_episode_age_days"]) for x in current_open_records), default=0),
            "max_current_persistent_runs": max((int(x["current_persistent_runs"]) for x in current_open_records), default=0),
            "current_open_by_owner": dict(sorted(current_by_owner.items())),
        },
        "runs": run_summaries,
        "issues": issue_history,
        "model": "history derived from stable OpenEDA closure issue identity; snapshot cadence bounds resolution/reopen timing precision",
    }


def build_closure_history_from_files(paths: Iterable[str | Path]) -> dict:
    file_paths = [Path(x) for x in paths]
    snapshots = [json.loads(p.read_text(encoding="utf-8")) for p in file_paths]
    return build_closure_history(snapshots, labels=[p.name for p in file_paths])


def load_closure_history_policy(path: str | Path) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("closure history policy must be a JSON object")
    allowed = {
        "max_open_issue_age_days",
        "max_persistent_runs",
        "max_reopen_count_per_issue",
        "max_reopened_open_errors",
        "max_open_age_days_by_severity",
        "max_open_age_days_by_priority",
    }
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValueError(f"unsupported closure history policy keys: {unknown}")
    return raw


def evaluate_closure_history_policy(history: dict, policy: dict) -> dict:
    if str(history.get("schema", "")) != "openeda-closure-history-v1":
        raise ValueError("closure history gate requires an openeda-closure-history-v1 report")
    issues = [x for x in history.get("issues", []) if isinstance(x, dict)]
    current_open = [x for x in issues if x.get("current_open")]
    checks: list[dict] = []

    def issue_limit(name: str, candidates: list[dict], field: str, limit: int) -> None:
        failing = [x for x in candidates if int(x.get(field, 0)) > limit]
        checks.append({
            "check": name,
            "actual": max((int(x.get(field, 0)) for x in candidates), default=0),
            "limit": limit,
            "passed": not failing,
            "issue_ids": [str(x.get("issue_id")) for x in failing],
        })

    if "max_open_issue_age_days" in policy:
        issue_limit("open_issue_age_days", current_open, "current_episode_age_days", int(policy["max_open_issue_age_days"]))
    if "max_persistent_runs" in policy:
        issue_limit("persistent_runs", current_open, "current_persistent_runs", int(policy["max_persistent_runs"]))
    if "max_reopen_count_per_issue" in policy:
        issue_limit("reopen_count_per_issue", issues, "reopen_count", int(policy["max_reopen_count_per_issue"]))
    if "max_reopened_open_errors" in policy:
        candidates = [x for x in current_open if str(x.get("current_severity", "")).upper() in {"ERROR", "FATAL"} and int(x.get("reopen_count", 0)) > 0]
        limit = int(policy["max_reopened_open_errors"])
        checks.append({
            "check": "reopened_open_errors",
            "actual": len(candidates),
            "limit": limit,
            "passed": len(candidates) <= limit,
            "issue_ids": [str(x.get("issue_id")) for x in candidates],
        })

    for policy_key, issue_key, label in (
        ("max_open_age_days_by_severity", "current_severity", "severity"),
        ("max_open_age_days_by_priority", "current_priority", "priority"),
    ):
        mapping = policy.get(policy_key, {})
        if mapping:
            if not isinstance(mapping, dict):
                raise ValueError(f"{policy_key} must be an object mapping {label} to days")
            for selector, value in sorted(mapping.items()):
                selector_text = str(selector).upper()
                selected = [x for x in current_open if str(x.get(issue_key, "")).upper() == selector_text]
                issue_limit(f"open_age_days:{label}:{selector_text}", selected, "current_episode_age_days", int(value))

    failed = [x for x in checks if not x["passed"]]
    return {
        "schema": "openeda-closure-history-policy-v1",
        "schema_revision": 1,
        "passed": not failed,
        "summary": {"checks": len(checks), "failed_checks": len(failed)},
        "checks": checks,
        "failed": failed,
        "model": "history/aging policy evaluated on sampled closure snapshots; snapshot cadence limits temporal precision",
    }


def write_closure_history_html(history: dict, path: str | Path, *, title: str = "OpenEDA Closure History") -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    summary = history.get("summary", {})
    run_rows = []
    for run in history.get("runs", []):
        run_rows.append(
            "<tr>"
            f"<td>{escape(str(run.get('as_of','')))}</td>"
            f"<td>{escape(str(run.get('label','')))}</td>"
            f"<td>{run.get('issues',0)}</td><td>{run.get('open',0)}</td><td>{run.get('open_errors',0)}</td>"
            f"<td>{run.get('new',0)}</td><td>{run.get('reopened',0)}</td><td>{run.get('resolved',0)}</td>"
            "</tr>"
        )
    issue_rows = []
    for issue in history.get("issues", []):
        if not isinstance(issue, dict) or not issue.get("current_open"):
            continue
        issue_rows.append(
            "<tr>"
            f"<td><code>{escape(str(issue.get('issue_id','')))}</code></td>"
            f"<td>{escape(str(issue.get('current_severity','')))}</td>"
            f"<td>{escape(str(issue.get('current_priority','')))}</td>"
            f"<td>{escape(str(issue.get('current_owner','UNASSIGNED')))}</td>"
            f"<td>{escape(str(issue.get('current_code','')))}</td>"
            f"<td>{issue.get('current_episode_age_days',0)}</td>"
            f"<td>{issue.get('current_persistent_runs',0)}</td>"
            f"<td>{issue.get('reopen_count',0)}</td>"
            "</tr>"
        )
    html = f'''<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:system-ui;margin:2rem;color:#1f2937}}.cards{{display:flex;gap:12px;flex-wrap:wrap}}.card{{border:1px solid #ddd;border-radius:9px;padding:12px 16px;min-width:130px}}.v{{font-size:1.5rem;font-weight:700}}table{{border-collapse:collapse;width:100%;margin-top:1.2rem}}th,td{{border-bottom:1px solid #ddd;padding:.5rem;text-align:left}}code{{font-size:.82rem}}</style></head><body>
<h1>{escape(title)}</h1><div class="cards"><div class="card">Runs<div class="v">{summary.get('runs',0)}</div></div><div class="card">Current open<div class="v">{summary.get('current_open',0)}</div></div><div class="card">Open errors<div class="v">{summary.get('current_open_errors',0)}</div></div><div class="card">Reopened issues<div class="v">{summary.get('reopened_issues',0)}</div></div><div class="card">Oldest open (days)<div class="v">{summary.get('oldest_open_age_days',0)}</div></div></div>
<h2>Run trend</h2><table><thead><tr><th>Date</th><th>Run</th><th>Issues</th><th>Open</th><th>Errors</th><th>New</th><th>Reopened</th><th>Resolved</th></tr></thead><tbody>{''.join(run_rows)}</tbody></table>
<h2>Current open aging</h2><table><thead><tr><th>ID</th><th>Severity</th><th>Priority</th><th>Owner</th><th>Code</th><th>Age days</th><th>Persistent runs</th><th>Reopens</th></tr></thead><tbody>{''.join(issue_rows)}</tbody></table></body></html>'''
    p.write_text(html, encoding="utf-8")
    return p
