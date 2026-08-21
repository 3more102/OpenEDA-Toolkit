from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from fnmatch import fnmatchcase
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from typing import Iterable


_SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "ERROR": 2, "FATAL": 3}


def _severity(value: object, default: str = "WARNING") -> str:
    text = str(value or default).upper()
    if text == "WARN":
        text = "WARNING"
    if text in {"PASS", "OK", "NONE"}:
        return "INFO"
    return text if text in _SEVERITY_ORDER else default


def _category(schema: str) -> str:
    s = schema.lower()
    for token, category in (
        ("cdc", "CDC"), ("rdc", "RDC"), ("timing", "TIMING"), ("internal-sta", "TIMING"), ("constraint", "CONSTRAINTS"),
        ("exception", "CONSTRAINTS"), ("power-intent", "LOW_POWER"), ("ir-network", "POWER_INTEGRITY"),
        ("clock-tree", "CLOCK"), ("design-check", "DESIGN"), ("distributed-si", "SIGNAL_INTEGRITY"),
        ("spef", "SIGNAL_INTEGRITY"), ("power", "POWER"), ("dft", "DFT"),
    ):
        if token in s:
            return category
    return "GENERAL"


def _stable_id(source: str, category: str, code: str, obj: str | None, fallback: str = "") -> str:
    material = {
        "source": source,
        "category": category,
        "code": code,
        "object": obj or "",
        "fallback": "" if obj else fallback,
    }
    digest = sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]
    return f"OE-{digest}"


@dataclass
class ClosureIssue:
    source: str
    category: str
    severity: str
    code: str
    message: str
    object: str | None = None
    source_file: str | None = None
    evidence: dict = field(default_factory=dict)
    issue_id: str = ""
    waived: bool = False
    waiver_id: str | None = None

    def __post_init__(self) -> None:
        self.severity = _severity(self.severity)
        if not self.issue_id:
            self.issue_id = _stable_id(self.source, self.category, self.code, self.object, self.message)

    def to_dict(self) -> dict:
        return {
            "issue_id": self.issue_id,
            "source": self.source,
            "category": self.category,
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            **({"object": self.object} if self.object else {}),
            **({"source_file": self.source_file} if self.source_file else {}),
            **({"evidence": self.evidence} if self.evidence else {}),
            "waived": self.waived,
            **({"waiver_id": self.waiver_id} if self.waiver_id else {}),
        }


@dataclass(frozen=True)
class ClosureWaiver:
    id: str
    justification: str
    source: str = "*"
    code: str = "*"
    object: str = "*"
    category: str = "*"
    issue_id: str | None = None
    severity: tuple[str, ...] = ()
    expires: str | None = None

    @classmethod
    def from_dict(cls, raw: dict) -> "ClosureWaiver":
        ident = str(raw.get("id", "")).strip()
        justification = str(raw.get("justification", "")).strip()
        if not ident:
            raise ValueError("closure waiver requires a non-empty id")
        if not justification:
            raise ValueError(f"closure waiver {ident!r} requires a justification")
        sev = raw.get("severity", ())
        if isinstance(sev, str):
            sev = [sev]
        sev_tuple = tuple(_severity(x) for x in sev)
        expires = raw.get("expires")
        if expires is not None:
            date.fromisoformat(str(expires))
        return cls(
            id=ident,
            justification=justification,
            source=str(raw.get("source", "*")),
            code=str(raw.get("code", "*")),
            object=str(raw.get("object", "*")),
            category=str(raw.get("category", "*")),
            issue_id=str(raw["issue_id"]) if raw.get("issue_id") else None,
            severity=sev_tuple,
            expires=str(expires) if expires is not None else None,
        )

    def expired(self, as_of: date) -> bool:
        return self.expires is not None and date.fromisoformat(self.expires) < as_of

    def matches(self, issue: ClosureIssue) -> bool:
        if self.issue_id is not None and issue.issue_id != self.issue_id:
            return False
        if self.severity and issue.severity not in self.severity:
            return False
        return (
            fnmatchcase(issue.source, self.source)
            and fnmatchcase(issue.code, self.code)
            and fnmatchcase(issue.object or "", self.object)
            and fnmatchcase(issue.category, self.category)
        )


def load_closure_waivers(path: str | Path | None) -> list[ClosureWaiver]:
    if path is None:
        return []
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("waivers", raw) if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        raise ValueError("closure waiver database must be a list or {'waivers': [...]} object")
    waivers = [ClosureWaiver.from_dict(x) for x in rows]
    ids = [w.id for w in waivers]
    if len(ids) != len(set(ids)):
        raise ValueError("closure waiver ids must be unique")
    return waivers


def _issue(source: str, severity: object, code: object, message: object, obj: object = None, *, source_file: str | None = None, evidence: dict | None = None) -> ClosureIssue:
    return ClosureIssue(
        source=source,
        category=_category(source),
        severity=_severity(severity),
        code=str(code or "UNSPECIFIED"),
        message=str(message or code or "OpenEDA finding"),
        object=None if obj in (None, "") else str(obj),
        source_file=source_file,
        evidence=evidence or {},
    )


def _extract_findings(report: dict, schema: str, source_file: str | None) -> list[ClosureIssue]:
    issues: list[ClosureIssue] = []
    for idx, finding in enumerate(report.get("findings", [])):
        if not isinstance(finding, dict):
            continue
        status = finding.get("severity", finding.get("status", "WARNING"))
        sev = _severity(status)
        if sev == "INFO":
            continue
        obj = finding.get("object") or finding.get("protocol_id")
        issues.append(_issue(schema, sev, finding.get("code", "FINDING"), finding.get("message", "analysis finding"), obj, source_file=source_file, evidence={"finding_index": idx}))
    return issues


def extract_closure_issues(report: dict, *, source_file: str | None = None) -> list[ClosureIssue]:
    """Normalize one OpenEDA machine report into stable closure issues.

    The adapter is intentionally conservative: PASS/INFO evidence is not promoted
    to a closure issue, while unsupported/unknown schemas still use common
    ``findings``/``violations`` conventions rather than being silently ignored.
    """
    if not isinstance(report, dict):
        raise ValueError("closure input report must be a JSON object")
    schema = str(report.get("schema") or "openeda-generic-report")
    issues = _extract_findings(report, schema, source_file)

    if schema.startswith("openeda-cdc-protocol"):
        return issues

    if schema.startswith("openeda-rdc-intent"):
        for reset in report.get("resets", []):
            if not isinstance(reset, dict):
                continue
            reset_name = str((reset.get("intent") or {}).get("name", "reset"))
            for target in reset.get("targets", []):
                if not isinstance(target, dict):
                    continue
                sev = _severity(target.get("severity", "INFO"))
                if sev == "INFO":
                    continue
                obj = f"{target.get('cell','?')}/{target.get('pin','?')}"
                code = str(target.get("classification", "RDC_TARGET")).upper()
                issues.append(_issue(schema, sev, code, target.get("reason", "RDC target finding"), obj, source_file=source_file, evidence={"reset": reset_name, "reset_net": target.get("reset_net"), "domain": target.get("domain")}))
        return issues

    if schema.startswith("openeda-clock-tree"):
        for idx, row in enumerate(report.get("violations", [])):
            if not isinstance(row, dict):
                continue
            kind = str(row.get("type", "limit"))
            obj = row.get("node") or row.get("sink") or report.get("clock")
            issues.append(_issue(schema, "ERROR", f"CLOCK_{kind.upper()}_LIMIT", f"clock-tree {kind} limit exceeded", obj, source_file=source_file, evidence={"violation_index": idx, **row}))
        return issues

    if schema.startswith("openeda-ir-network"):
        violating = {str(x) for x in report.get("violations", [])}
        for row in report.get("nodes", []):
            if isinstance(row, dict) and (row.get("violating") or str(row.get("node")) in violating):
                node = str(row.get("node"))
                issues.append(_issue(schema, "ERROR", "IR_DROP_LIMIT", f"IR drop limit exceeded at {node}", node, source_file=source_file, evidence={k: row.get(k) for k in ("voltage_v", "drop_v", "drop_percent") if k in row}))
        return issues

    if schema.startswith("openeda-constraint-coverage"):
        validation = report.get("validation", {}) if isinstance(report.get("validation"), dict) else {}
        for idx, msg in enumerate(validation.get("errors", [])):
            issues.append(_issue(schema, "ERROR", "SDC_VALIDATION_ERROR", msg, f"validation:{idx}", source_file=source_file))
        for idx, msg in enumerate(validation.get("warnings", [])):
            issues.append(_issue(schema, "WARNING", "SDC_VALIDATION_WARNING", msg, f"validation-warning:{idx}", source_file=source_file))
        for row in report.get("endpoint_details", []):
            if not isinstance(row, dict):
                continue
            status = row.get("status")
            if status in {"unconstrained", "ambiguous"}:
                issues.append(_issue(schema, "ERROR", f"ENDPOINT_{str(status).upper()}", f"timing endpoint is {status}", row.get("endpoint"), source_file=source_file, evidence={"clock_domains": row.get("clock_domains", [])}))
        for name in report.get("missing_input_delays", []):
            issues.append(_issue(schema, "ERROR", "INPUT_DELAY_MISSING", "input port has no input delay", name, source_file=source_file))
        for name in report.get("missing_output_delays", []):
            issues.append(_issue(schema, "ERROR", "OUTPUT_DELAY_MISSING", "output port has no output delay", name, source_file=source_file))
        for row in report.get("clock_details", []):
            if isinstance(row, dict) and row.get("status") == "unused":
                issues.append(_issue(schema, "ERROR", "CLOCK_WITHOUT_CONSUMERS", "clock has no sequential consumers", row.get("clock"), source_file=source_file))
        return issues

    # Raw internal STA result has historically had no schema. Recognize it by its
    # canonical keys, and emit per-check negative-slack issues when available.
    if "met_timing" in report and "worst_slack" in report:
        for group in ("setup_checks", "hold_checks", "recovery_checks", "removal_checks", "pulse_width_checks", "min_period_checks"):
            for idx, row in enumerate(report.get(group, [])):
                if not isinstance(row, dict) or row.get("slack") is None or float(row["slack"]) >= 0:
                    continue
                kind = str(row.get("kind") or group.removesuffix("_checks"))
                obj = row.get("endpoint") or (f"{row.get('cell')}/{row.get('data_pin')}" if row.get("cell") else None)
                issues.append(_issue("openeda-internal-sta", "ERROR", f"TIMING_{kind.upper()}_VIOLATION", f"{kind} slack is negative ({row['slack']} ns)", obj, source_file=source_file, evidence={"slack": row.get("slack"), "required": row.get("required"), "data_arrival": row.get("data_arrival"), "check_index": idx}))
        if not issues and report.get("met_timing") is False:
            issues.append(_issue("openeda-internal-sta", "ERROR", "TIMING_NOT_MET", f"worst timing slack is {report.get('worst_slack')} ns", report.get("critical_endpoint"), source_file=source_file, evidence={"worst_slack": report.get("worst_slack"), "critical_check": report.get("critical_check")}))
        return issues

    # Generic reports with explicit violations but no findings adapter.
    if not issues and report.get("violations"):
        for idx, row in enumerate(report.get("violations", [])):
            if isinstance(row, dict):
                code = row.get("code") or row.get("type") or "VIOLATION"
                obj = row.get("object") or row.get("node") or row.get("sink")
                message = row.get("message") or f"{code} violation"
                evidence = dict(row)
            else:
                code, obj, message, evidence = "VIOLATION", row, f"violation on {row}", {"value": row}
            issues.append(_issue(schema, "ERROR", str(code).upper(), message, obj, source_file=source_file, evidence={"violation_index": idx, **evidence}))
    return issues


def load_report_issues(paths: Iterable[str | Path]) -> list[ClosureIssue]:
    issues: list[ClosureIssue] = []
    for value in paths:
        p = Path(value)
        raw = json.loads(p.read_text(encoding="utf-8"))
        issues.extend(extract_closure_issues(raw, source_file=str(p)))
    # Duplicate issue ids indicate the same logical issue was reported more than
    # once. Keep deterministic source evidence rather than double-counting it.
    by_id: dict[str, ClosureIssue] = {}
    for issue in sorted(issues, key=lambda x: (x.issue_id, x.source_file or "")):
        if issue.issue_id not in by_id:
            by_id[issue.issue_id] = issue
        else:
            prior = by_id[issue.issue_id]
            files = sorted({x for x in (prior.source_file, issue.source_file) if x})
            prior.evidence = {**prior.evidence, "duplicate_sources": files}
    return list(by_id.values())


def build_closure_ledger(
    issues: Iterable[ClosureIssue],
    *,
    waivers: Iterable[ClosureWaiver] = (),
    as_of: date | None = None,
) -> dict:
    as_of = as_of or date.today()
    issue_rows = list(issues)
    waiver_rows = list(waivers)
    used: set[str] = set()
    conflicted: set[str] = set()
    expired_matches: dict[str, list[str]] = {}
    waiver_conflicts: list[dict] = []

    for issue in issue_rows:
        # A ledger build must be idempotent even when callers reuse issue objects.
        issue.waived = False
        issue.waiver_id = None
        candidates = [w for w in waiver_rows if w.matches(issue)]
        active = sorted((w for w in candidates if not w.expired(as_of)), key=lambda w: w.id)
        if len(active) == 1:
            chosen = active[0]
            issue.waived = True
            issue.waiver_id = chosen.id
            used.add(chosen.id)
        elif len(active) > 1:
            ids = [w.id for w in active]
            conflicted.update(ids)
            waiver_conflicts.append({"issue_id": issue.issue_id, "waiver_ids": ids})
        for waiver in candidates:
            if waiver.expired(as_of):
                expired_matches.setdefault(waiver.id, []).append(issue.issue_id)

    sorted_issues = sorted(issue_rows, key=lambda x: (-_SEVERITY_ORDER[x.severity], x.category, x.code, x.object or "", x.issue_id))
    open_issues = [x for x in sorted_issues if not x.waived]
    open_errors = [x for x in open_issues if _SEVERITY_ORDER[x.severity] >= _SEVERITY_ORDER["ERROR"]]
    counts = {s.lower(): sum(x.severity == s for x in sorted_issues) for s in _SEVERITY_ORDER}
    open_counts = {s.lower(): sum((not x.waived) and x.severity == s for x in sorted_issues) for s in _SEVERITY_ORDER}
    waiver_audit = []
    for waiver in sorted(waiver_rows, key=lambda w: w.id):
        state = "expired" if waiver.expired(as_of) else ("conflict" if waiver.id in conflicted else ("used" if waiver.id in used else "unused"))
        waiver_audit.append({
            "id": waiver.id,
            "status": state,
            "justification": waiver.justification,
            **({"expires": waiver.expires} if waiver.expires else {}),
            "matched_issue_ids": sorted([x.issue_id for x in sorted_issues if x.waiver_id == waiver.id] or expired_matches.get(waiver.id, [])),
        })

    return {
        "schema": "openeda-closure-ledger-v1",
        "schema_revision": 1,
        "as_of": as_of.isoformat(),
        "ready": not open_errors,
        "summary": {
            "issues": len(sorted_issues),
            "open": len(open_issues),
            "waived": sum(x.waived for x in sorted_issues),
            "open_errors": len(open_errors),
            **counts,
            "open_by_severity": open_counts,
            "waivers": len(waiver_rows),
            "used_waivers": sum(x["status"] == "used" for x in waiver_audit),
            "unused_waivers": sum(x["status"] == "unused" for x in waiver_audit),
            "expired_waivers": sum(x["status"] == "expired" for x in waiver_audit),
            "waiver_conflicts": len(waiver_conflicts),
        },
        "issues": [x.to_dict() for x in sorted_issues],
        "waiver_audit": waiver_audit,
        "waiver_conflicts": sorted(waiver_conflicts, key=lambda x: x["issue_id"]),
        "model": "normalized OpenEDA analysis closure ledger with auditable waivers; signoff authority remains with qualified underlying analyzers/backends",
    }


def build_closure_from_files(report_paths: Iterable[str | Path], *, waiver_path: str | Path | None = None, as_of: str | date | None = None) -> dict:
    resolved_date = date.fromisoformat(as_of) if isinstance(as_of, str) else (as_of or date.today())
    return build_closure_ledger(load_report_issues(report_paths), waivers=load_closure_waivers(waiver_path), as_of=resolved_date)


def diff_closure_ledgers(baseline: dict, current: dict) -> dict:
    def index(data: dict) -> dict[str, dict]:
        return {str(row["issue_id"]): row for row in data.get("issues", []) if isinstance(row, dict) and row.get("issue_id")}
    b = index(baseline); c = index(current)
    new_ids = sorted(set(c) - set(b))
    resolved_ids = sorted(set(b) - set(c))
    persistent_ids = sorted(set(b) & set(c))
    waiver_changed = [
        issue_id for issue_id in persistent_ids
        if bool(b[issue_id].get("waived")) != bool(c[issue_id].get("waived")) or b[issue_id].get("waiver_id") != c[issue_id].get("waiver_id")
    ]
    severity_changed = [
        issue_id for issue_id in persistent_ids
        if b[issue_id].get("severity") != c[issue_id].get("severity")
    ]
    return {
        "schema": "openeda-closure-diff-v1",
        "summary": {
            "new": len(new_ids),
            "resolved": len(resolved_ids),
            "persistent": len(persistent_ids),
            "waiver_changed": len(waiver_changed),
            "severity_changed": len(severity_changed),
        },
        "new": [c[x] for x in new_ids],
        "resolved": [b[x] for x in resolved_ids],
        "persistent": [c[x] for x in persistent_ids],
        "waiver_changed": waiver_changed,
        "severity_changed": severity_changed,
    }


def write_closure_html(ledger: dict, path: str | Path, *, title: str = "OpenEDA Closure Ledger") -> Path:
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    summary = ledger.get("summary", {})
    rows = []
    for issue in ledger.get("issues", []):
        state = f"WAIVED ({issue.get('waiver_id')})" if issue.get("waived") else "OPEN"
        rows.append(
            "<tr>"
            f"<td><code>{escape(str(issue.get('issue_id','')))}</code></td>"
            f"<td>{escape(str(issue.get('severity','')))}</td>"
            f"<td>{escape(str(issue.get('category','')))}</td>"
            f"<td>{escape(str(issue.get('code','')))}</td>"
            f"<td>{escape(str(issue.get('object','')))}</td>"
            f"<td>{escape(str(issue.get('message','')))}</td>"
            f"<td>{escape(state)}</td>"
            "</tr>"
        )
    html = f'''<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:system-ui;margin:2rem;color:#1f2937}}.cards{{display:flex;gap:12px;flex-wrap:wrap}}.card{{border:1px solid #ddd;border-radius:9px;padding:12px 16px;min-width:120px}}.v{{font-size:1.5rem;font-weight:700}}table{{border-collapse:collapse;width:100%;margin-top:1.5rem}}th,td{{border-bottom:1px solid #ddd;padding:.5rem;text-align:left;vertical-align:top}}code{{font-size:.82rem}}.ok{{color:#087f23}}.bad{{color:#b00020}}</style></head><body>
<h1>{escape(title)}</h1><h2 class="{'ok' if ledger.get('ready') else 'bad'}">{'READY' if ledger.get('ready') else 'OPEN ERRORS'}</h2>
<div class="cards"><div class="card">Issues<div class="v">{summary.get('issues',0)}</div></div><div class="card">Open<div class="v">{summary.get('open',0)}</div></div><div class="card">Open errors<div class="v">{summary.get('open_errors',0)}</div></div><div class="card">Waived<div class="v">{summary.get('waived',0)}</div></div></div>
<table><thead><tr><th>ID</th><th>Severity</th><th>Category</th><th>Code</th><th>Object</th><th>Message</th><th>State</th></tr></thead><tbody>{''.join(rows)}</tbody></table></body></html>'''
    p.write_text(html, encoding="utf-8")
    return p
