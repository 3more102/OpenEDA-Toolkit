from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


_SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "ERROR": 2, "FATAL": 3}


def _issues(report: dict) -> list[dict]:
    if not isinstance(report, dict) or not isinstance(report.get("issues", []), list):
        raise ValueError("closure export requires a closure ledger/triage report with an issues list")
    return [x for x in report.get("issues", []) if isinstance(x, dict) and x.get("issue_id")]


def _rule_id(issue: dict) -> str:
    category = re.sub(r"[^a-z0-9]+", "-", str(issue.get("category", "general")).lower()).strip("-") or "general"
    code = re.sub(r"[^a-z0-9]+", "-", str(issue.get("code", "finding")).lower()).strip("-") or "finding"
    return f"openeda.{category}.{code}"


def _sarif_level(severity: str) -> str:
    severity = severity.upper()
    if severity in {"ERROR", "FATAL"}:
        return "error"
    if severity == "WARNING":
        return "warning"
    return "note"


def _line(issue: dict) -> int | None:
    evidence = issue.get("evidence") if isinstance(issue.get("evidence"), dict) else {}
    for key in ("line", "line_number", "start_line"):
        try:
            value = int(evidence.get(key))
        except (TypeError, ValueError):
            continue
        if value > 0:
            return value
    return None


def closure_to_sarif(report: dict) -> dict:
    issues = _issues(report)
    rule_map: dict[str, dict] = {}
    results: list[dict] = []
    for issue in issues:
        rid = _rule_id(issue)
        if rid not in rule_map:
            rule_map[rid] = {
                "id": rid,
                "name": str(issue.get("code", "OpenEDAFinding")),
                "shortDescription": {"text": f"OpenEDA {issue.get('category','GENERAL')} / {issue.get('code','FINDING')}"},
                "properties": {"category": issue.get("category", "GENERAL")},
            }
        result = {
            "ruleId": rid,
            "level": _sarif_level(str(issue.get("severity", "WARNING"))),
            "message": {"text": str(issue.get("message", issue.get("code", "OpenEDA closure finding")))},
            "partialFingerprints": {"openedaIssueId": str(issue.get("issue_id"))},
            "properties": {
                "issue_id": issue.get("issue_id"),
                "severity": issue.get("severity"),
                "category": issue.get("category"),
                "code": issue.get("code"),
                "object": issue.get("object"),
                "waived": bool(issue.get("waived")),
                **({"owner": issue.get("owner")} if issue.get("owner") else {}),
                **({"priority": issue.get("priority")} if issue.get("priority") else {}),
                **({"change": issue.get("change")} if issue.get("change") else {}),
            },
        }
        change = str(issue.get("change", "")).upper()
        if change == "NEW":
            result["baselineState"] = "new"
        elif change == "PERSISTENT":
            result["baselineState"] = "unchanged"
        if issue.get("waived"):
            result["suppressions"] = [{
                "kind": "external",
                "status": "accepted",
                "justification": f"OpenEDA waiver {issue.get('waiver_id','accepted')}",
            }]
        source_file = issue.get("source_file")
        if source_file:
            region = {}
            line = _line(issue)
            if line is not None:
                region["startLine"] = line
            location = {"physicalLocation": {"artifactLocation": {"uri": str(source_file)}}}
            if region:
                location["physicalLocation"]["region"] = region
            result["locations"] = [location]
        results.append(result)
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "OpenEDA Toolkit", "rules": [rule_map[k] for k in sorted(rule_map)]}},
            "results": results,
        }],
    }


def write_closure_sarif(report: dict, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(closure_to_sarif(report), indent=2) + "\n", encoding="utf-8")
    return p


def write_closure_junit(report: dict, path: str | Path, *, failure_threshold: str = "ERROR") -> Path:
    threshold = str(failure_threshold).upper()
    if threshold not in _SEVERITY_ORDER:
        raise ValueError("JUnit failure threshold must be INFO, WARNING, ERROR, or FATAL")
    issues = _issues(report)
    failures = 0
    skipped = 0
    suite = ET.Element("testsuite", name="OpenEDA Closure", tests=str(len(issues)))
    for issue in issues:
        issue_id = str(issue.get("issue_id"))
        code = str(issue.get("code", "FINDING"))
        case = ET.SubElement(
            suite,
            "testcase",
            classname=f"OpenEDA.{issue.get('category','GENERAL')}",
            name=f"{issue_id} {code}",
        )
        props = ET.SubElement(case, "properties")
        for key in ("severity", "category", "code", "object", "owner", "priority", "change"):
            if issue.get(key) not in (None, ""):
                ET.SubElement(props, "property", name=key, value=str(issue.get(key)))
        if issue.get("waived"):
            skipped += 1
            ET.SubElement(case, "skipped", message=f"waived by {issue.get('waiver_id','OpenEDA waiver')}")
        elif _SEVERITY_ORDER.get(str(issue.get("severity", "WARNING")).upper(), 1) >= _SEVERITY_ORDER[threshold]:
            failures += 1
            failure = ET.SubElement(case, "failure", message=str(issue.get("message", code)), type=str(issue.get("severity", "ERROR")))
            failure.text = json.dumps({k: issue.get(k) for k in ("issue_id", "code", "object", "owner", "priority") if issue.get(k) is not None})
        else:
            out = ET.SubElement(case, "system-out")
            out.text = str(issue.get("message", code))
    suite.set("failures", str(failures))
    suite.set("skipped", str(skipped))
    root = ET.Element("testsuites", tests=str(len(issues)), failures=str(failures), skipped=str(skipped))
    root.append(suite)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(p, encoding="utf-8", xml_declaration=True)
    return p


def write_closure_markdown(report: dict, path: str | Path, *, max_issues: int = 50) -> Path:
    issues = _issues(report)
    open_issues = [x for x in issues if not x.get("waived")]
    errors = [x for x in open_issues if str(x.get("severity", "")).upper() in {"ERROR", "FATAL"}]
    warnings = [x for x in open_issues if str(x.get("severity", "")).upper() == "WARNING"]
    waived = [x for x in issues if x.get("waived")]
    lines = [
        "# OpenEDA Closure Summary",
        "",
        f"- Total issues: **{len(issues)}**",
        f"- Open issues: **{len(open_issues)}**",
        f"- Open errors: **{len(errors)}**",
        f"- Open warnings: **{len(warnings)}**",
        f"- Waived: **{len(waived)}**",
    ]
    if "ready" in report:
        lines.append(f"- Closure ready: **{'YES' if report.get('ready') else 'NO'}**")
    lines.extend(["", "## Open issues", "", "| ID | Severity | Priority | Owner | Category | Code | Object | Change |", "|---|---|---|---|---|---|---|---|"])

    def md(value: object) -> str:
        return str(value if value not in (None, "") else "-").replace("|", "\\|").replace("\n", " ")

    ordered = sorted(
        open_issues,
        key=lambda x: (-_SEVERITY_ORDER.get(str(x.get("severity", "INFO")).upper(), 0), str(x.get("issue_id"))),
    )
    for issue in ordered[:max_issues]:
        lines.append(
            "| " + " | ".join(md(issue.get(k)) for k in ("issue_id", "severity", "priority", "owner", "category", "code", "object", "change")) + " |"
        )
    if not ordered:
        lines.append("| - | - | - | - | - | - | - | - |")
    if len(ordered) > max_issues:
        lines.extend(["", f"_Showing {max_issues} of {len(ordered)} open issues._"])
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def export_closure_report(
    report: dict,
    *,
    sarif_path: str | Path | None = None,
    junit_path: str | Path | None = None,
    markdown_path: str | Path | None = None,
    failure_threshold: str = "ERROR",
) -> dict:
    if not any((sarif_path, junit_path, markdown_path)):
        raise ValueError("closure export requires at least one of SARIF, JUnit, or Markdown output")
    issues = _issues(report)
    outputs: dict[str, str] = {}
    if sarif_path:
        outputs["sarif"] = str(write_closure_sarif(report, sarif_path))
    if junit_path:
        outputs["junit"] = str(write_closure_junit(report, junit_path, failure_threshold=failure_threshold))
    if markdown_path:
        outputs["markdown"] = str(write_closure_markdown(report, markdown_path))
    return {
        "schema": "openeda-closure-export-v1",
        "summary": {
            "issues": len(issues),
            "open": sum(not x.get("waived") for x in issues),
            "waived": sum(bool(x.get("waived")) for x in issues),
            "outputs": len(outputs),
        },
        "outputs": outputs,
        "failure_threshold": str(failure_threshold).upper(),
    }
