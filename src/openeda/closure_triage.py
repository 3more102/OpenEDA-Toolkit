from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from fnmatch import fnmatchcase
from html import escape
import json
from pathlib import Path
from typing import Iterable


_PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
_SEVERITY_BASE = {"FATAL": 100, "ERROR": 80, "WARNING": 40, "INFO": 10}


def _priority(value: object) -> str:
    text = str(value or "P2").upper()
    if text not in _PRIORITY_ORDER:
        raise ValueError(f"invalid closure priority {value!r}; expected P0, P1, P2, or P3")
    return text


def _default_priority(issue: dict, change: str) -> tuple[str, int]:
    severity = str(issue.get("severity", "WARNING")).upper()
    score = _SEVERITY_BASE.get(severity, 40)
    if change == "NEW":
        score += 10
    if issue.get("waived"):
        score = max(0, score - 50)
    if score >= 100:
        return "P0", score
    if score >= 75:
        return "P1", score
    if score >= 40:
        return "P2", score
    return "P3", score


@dataclass(frozen=True)
class ClosureAssignmentRule:
    id: str
    owner: str
    priority: str | None = None
    source: str = "*"
    code: str = "*"
    object: str = "*"
    category: str = "*"
    issue_id: str | None = None
    severity: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, raw: dict) -> "ClosureAssignmentRule":
        ident = str(raw.get("id", "")).strip()
        owner = str(raw.get("owner", "")).strip()
        if not ident:
            raise ValueError("closure assignment rule requires a non-empty id")
        if not owner:
            raise ValueError(f"closure assignment rule {ident!r} requires an owner")
        sev = raw.get("severity", ())
        if isinstance(sev, str):
            sev = [sev]
        severities = tuple(str(x).upper() for x in sev)
        unknown = [x for x in severities if x not in {"INFO", "WARNING", "ERROR", "FATAL"}]
        if unknown:
            raise ValueError(f"closure assignment rule {ident!r} has invalid severity values: {unknown}")
        priority = raw.get("priority")
        return cls(
            id=ident,
            owner=owner,
            priority=_priority(priority) if priority is not None else None,
            source=str(raw.get("source", "*")),
            code=str(raw.get("code", "*")),
            object=str(raw.get("object", "*")),
            category=str(raw.get("category", "*")),
            issue_id=str(raw["issue_id"]) if raw.get("issue_id") else None,
            severity=severities,
        )

    def matches(self, issue: dict) -> bool:
        if self.issue_id is not None and str(issue.get("issue_id", "")) != self.issue_id:
            return False
        if self.severity and str(issue.get("severity", "")).upper() not in self.severity:
            return False
        return (
            fnmatchcase(str(issue.get("source", "")), self.source)
            and fnmatchcase(str(issue.get("code", "")), self.code)
            and fnmatchcase(str(issue.get("object", "")), self.object)
            and fnmatchcase(str(issue.get("category", "")), self.category)
        )


def load_closure_assignments(path: str | Path | None) -> list[ClosureAssignmentRule]:
    if path is None:
        return []
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("assignments", raw) if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        raise ValueError("closure assignment database must be a list or {'assignments': [...]} object")
    rules = [ClosureAssignmentRule.from_dict(x) for x in rows]
    ids = [x.id for x in rules]
    if len(ids) != len(set(ids)):
        raise ValueError("closure assignment rule ids must be unique")
    return rules


def triage_closure_ledger(
    ledger: dict,
    *,
    assignments: Iterable[ClosureAssignmentRule] = (),
    baseline: dict | None = None,
) -> dict:
    if not isinstance(ledger, dict) or not isinstance(ledger.get("issues", []), list):
        raise ValueError("closure triage requires a closure ledger JSON object")
    result = deepcopy(ledger)
    rules = list(assignments)
    baseline_ids = {
        str(row.get("issue_id"))
        for row in (baseline or {}).get("issues", [])
        if isinstance(row, dict) and row.get("issue_id")
    }
    conflicts: list[dict] = []
    audit = {r.id: {"id": r.id, "owner": r.owner, "matched_issue_ids": []} for r in rules}

    for issue in result.get("issues", []):
        if not isinstance(issue, dict):
            continue
        issue_id = str(issue.get("issue_id", ""))
        change = "UNTRACKED" if baseline is None else ("PERSISTENT" if issue_id in baseline_ids else "NEW")
        issue["change"] = change
        default_priority, score = _default_priority(issue, change)
        issue["priority"] = default_priority
        issue["priority_score"] = score
        issue.pop("owner", None)
        issue.pop("assignment_rule_id", None)
        issue.pop("assignment_conflict", None)

        matches = sorted((r for r in rules if r.matches(issue)), key=lambda r: r.id)
        for rule in matches:
            audit[rule.id]["matched_issue_ids"].append(issue_id)
        if len(matches) == 1:
            rule = matches[0]
            issue["owner"] = rule.owner
            issue["assignment_rule_id"] = rule.id
            if rule.priority is not None:
                issue["priority"] = rule.priority
        elif len(matches) > 1:
            rule_ids = [r.id for r in matches]
            owners = sorted({r.owner for r in matches})
            priorities = sorted({r.priority for r in matches if r.priority is not None}, key=lambda x: _PRIORITY_ORDER[x])
            conflict = {
                "issue_id": issue_id,
                "assignment_rule_ids": rule_ids,
                "owners": owners,
                "priorities": priorities,
            }
            conflicts.append(conflict)
            issue["assignment_conflict"] = True

    issues = [x for x in result.get("issues", []) if isinstance(x, dict)]
    open_issues = [x for x in issues if not x.get("waived")]
    assigned_open = [x for x in open_issues if x.get("owner")]
    unassigned_open = [x for x in open_issues if not x.get("owner")]
    unassigned_open_errors = [x for x in unassigned_open if str(x.get("severity")) in {"ERROR", "FATAL"}]
    by_owner: dict[str, int] = {}
    by_priority = {p: 0 for p in _PRIORITY_ORDER}
    change_counts = {"NEW": 0, "PERSISTENT": 0, "UNTRACKED": 0}
    for issue in issues:
        owner = issue.get("owner")
        if owner:
            by_owner[str(owner)] = by_owner.get(str(owner), 0) + 1
        by_priority[str(issue.get("priority", "P2"))] = by_priority.get(str(issue.get("priority", "P2")), 0) + 1
        change = str(issue.get("change", "UNTRACKED"))
        change_counts[change] = change_counts.get(change, 0) + 1

    result["schema"] = "openeda-closure-triage-v1"
    result["schema_revision"] = 1
    result["closure_schema"] = ledger.get("schema")
    result["summary"] = {
        **dict(result.get("summary", {})),
        "assigned_open": len(assigned_open),
        "unassigned_open": len(unassigned_open),
        "unassigned_open_errors": len(unassigned_open_errors),
        "assignment_conflicts": len(conflicts),
        "assignment_rules": len(rules),
        "unused_assignment_rules": sum(not row["matched_issue_ids"] for row in audit.values()),
        "by_owner": dict(sorted(by_owner.items())),
        "by_priority": by_priority,
        "change": change_counts,
    }
    result["assignment_audit"] = [
        {**audit[r.id], "status": "used" if audit[r.id]["matched_issue_ids"] else "unused"}
        for r in sorted(rules, key=lambda x: x.id)
    ]
    result["assignment_conflicts"] = sorted(conflicts, key=lambda x: x["issue_id"])
    result["triage_model"] = "auditable closure ownership and deterministic priority classification; assignment does not waive or close an issue"
    return result


def triage_closure_from_files(
    ledger_path: str | Path,
    *,
    assignments_path: str | Path | None = None,
    baseline_path: str | Path | None = None,
) -> dict:
    ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8")) if baseline_path else None
    return triage_closure_ledger(ledger, assignments=load_closure_assignments(assignments_path), baseline=baseline)


def load_closure_policy(path: str | Path) -> dict:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("closure policy must be a JSON object")
    allowed = {
        "max_open_errors", "max_open_warnings", "max_unassigned_open_errors",
        "max_assignment_conflicts", "max_waiver_conflicts", "max_expired_waivers",
        "max_new_errors", "max_new_warnings", "max_p0_open", "max_p1_open",
        "require_owner_for_severity", "max_open_by_category",
    }
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValueError(f"unsupported closure policy keys: {unknown}")
    return raw


def evaluate_closure_policy(triage: dict, policy: dict) -> dict:
    issues = [x for x in triage.get("issues", []) if isinstance(x, dict)]
    if any(key in policy for key in ("max_new_errors", "max_new_warnings")) and issues and all(x.get("change") == "UNTRACKED" for x in issues):
        raise ValueError("closure policy new-issue gates require triage generated with --baseline")
    open_issues = [x for x in issues if not x.get("waived")]
    checks: list[dict] = []

    def add_limit(name: str, actual: int, key: str) -> None:
        if key not in policy:
            return
        limit = int(policy[key])
        checks.append({"check": name, "actual": actual, "limit": limit, "passed": actual <= limit})

    add_limit("open_errors", sum(str(x.get("severity")) in {"ERROR", "FATAL"} for x in open_issues), "max_open_errors")
    add_limit("open_warnings", sum(str(x.get("severity")) == "WARNING" for x in open_issues), "max_open_warnings")
    add_limit("unassigned_open_errors", sum(str(x.get("severity")) in {"ERROR", "FATAL"} and not x.get("owner") for x in open_issues), "max_unassigned_open_errors")
    add_limit("assignment_conflicts", len(triage.get("assignment_conflicts", [])), "max_assignment_conflicts")
    add_limit("waiver_conflicts", int(triage.get("summary", {}).get("waiver_conflicts", 0)), "max_waiver_conflicts")
    add_limit("expired_waivers", int(triage.get("summary", {}).get("expired_waivers", 0)), "max_expired_waivers")
    add_limit("new_errors", sum(x.get("change") == "NEW" and str(x.get("severity")) in {"ERROR", "FATAL"} and not x.get("waived") for x in issues), "max_new_errors")
    add_limit("new_warnings", sum(x.get("change") == "NEW" and str(x.get("severity")) == "WARNING" and not x.get("waived") for x in issues), "max_new_warnings")
    add_limit("p0_open", sum(x.get("priority") == "P0" for x in open_issues), "max_p0_open")
    add_limit("p1_open", sum(x.get("priority") == "P1" for x in open_issues), "max_p1_open")

    required = policy.get("require_owner_for_severity", [])
    if isinstance(required, str):
        required = [required]
    required = [str(x).upper() for x in required]
    invalid = [x for x in required if x not in {"INFO", "WARNING", "ERROR", "FATAL"}]
    if invalid:
        raise ValueError(f"invalid require_owner_for_severity values: {invalid}")
    if required:
        missing = [x for x in open_issues if str(x.get("severity")).upper() in required and not x.get("owner")]
        checks.append({
            "check": "required_owner",
            "actual": len(missing),
            "limit": 0,
            "passed": not missing,
            "issue_ids": [str(x.get("issue_id")) for x in missing],
        })

    category_limits = policy.get("max_open_by_category", {})
    if category_limits:
        if not isinstance(category_limits, dict):
            raise ValueError("max_open_by_category must be an object mapping category to integer limit")
        for category, value in sorted(category_limits.items()):
            actual = sum(str(x.get("category")) == str(category) for x in open_issues)
            checks.append({"check": f"open_category:{category}", "actual": actual, "limit": int(value), "passed": actual <= int(value)})

    failed = [x for x in checks if not x["passed"]]
    return {
        "schema": "openeda-closure-policy-v1",
        "schema_revision": 1,
        "passed": not failed,
        "summary": {"checks": len(checks), "failed_checks": len(failed)},
        "checks": checks,
        "failed": failed,
        "model": "CI/project closure policy evaluated on normalized OpenEDA closure triage; policy does not upgrade underlying analysis authority",
    }


def write_closure_triage_html(triage: dict, path: str | Path, *, title: str = "OpenEDA Closure Triage") -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    summary = triage.get("summary", {})
    rows = []
    for issue in triage.get("issues", []):
        if not isinstance(issue, dict):
            continue
        state = f"WAIVED ({issue.get('waiver_id')})" if issue.get("waived") else "OPEN"
        if issue.get("assignment_conflict"):
            owner = "CONFLICT"
        else:
            owner = str(issue.get("owner", "UNASSIGNED"))
        rows.append(
            "<tr>"
            f"<td><code>{escape(str(issue.get('issue_id','')))}</code></td>"
            f"<td>{escape(str(issue.get('change','')))}</td>"
            f"<td>{escape(str(issue.get('priority','')))}</td>"
            f"<td>{escape(str(issue.get('severity','')))}</td>"
            f"<td>{escape(str(issue.get('category','')))}</td>"
            f"<td>{escape(owner)}</td>"
            f"<td>{escape(str(issue.get('code','')))}</td>"
            f"<td>{escape(str(issue.get('object','')))}</td>"
            f"<td>{escape(state)}</td>"
            "</tr>"
        )
    html = f'''<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:system-ui;margin:2rem;color:#1f2937}}.cards{{display:flex;gap:12px;flex-wrap:wrap}}.card{{border:1px solid #ddd;border-radius:9px;padding:12px 16px;min-width:125px}}.v{{font-size:1.5rem;font-weight:700}}table{{border-collapse:collapse;width:100%;margin-top:1.5rem}}th,td{{border-bottom:1px solid #ddd;padding:.5rem;text-align:left;vertical-align:top}}code{{font-size:.82rem}}</style></head><body>
<h1>{escape(title)}</h1><div class="cards"><div class="card">Issues<div class="v">{summary.get('issues',0)}</div></div><div class="card">Open errors<div class="v">{summary.get('open_errors',0)}</div></div><div class="card">Unassigned open<div class="v">{summary.get('unassigned_open',0)}</div></div><div class="card">Assignment conflicts<div class="v">{summary.get('assignment_conflicts',0)}</div></div></div>
<table><thead><tr><th>ID</th><th>Change</th><th>Priority</th><th>Severity</th><th>Category</th><th>Owner</th><th>Code</th><th>Object</th><th>State</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>'''
    p.write_text(html, encoding="utf-8")
    return p
