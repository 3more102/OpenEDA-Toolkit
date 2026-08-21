from __future__ import annotations

from html import escape
import json
from pathlib import Path


def summarize_qor(report: dict) -> dict:
    """Return a compact machine-readable quality-of-results summary."""
    stages = report.get("stages", {}) if isinstance(report, dict) else {}
    status = {"passed": 0, "failed": 0, "skipped": 0, "total": 0}
    for data in stages.values():
        if not isinstance(data, dict):
            continue
        status["total"] += 1
        if data.get("skipped"):
            status["skipped"] += 1
        elif data.get("success", True):
            status["passed"] += 1
        else:
            status["failed"] += 1

    qor: dict = {"success": bool(report.get("success", False)), "stages": status}

    # Internal/post-route STA. Prefer post-route if available.
    timing = report.get("post_route_sta") or report.get("sta")
    if not isinstance(timing, dict):
        for key in ("post_route_sta", "internal_sta", "mmmc"):
            candidate = stages.get(key)
            if isinstance(candidate, dict):
                timing = candidate
                break
    if isinstance(timing, dict):
        keys = ("worst_slack", "worst_setup_slack", "worst_hold_slack", "met_timing")
        picked = {k: timing[k] for k in keys if k in timing}
        if picked:
            qor["timing"] = picked

    atpg = stages.get("atpg")
    if isinstance(atpg, dict) and "coverage_percent" in atpg:
        qor["atpg"] = {
            "coverage_percent": atpg.get("coverage_percent"),
            "detected_faults": atpg.get("detected_faults"),
            "total_faults": atpg.get("total_faults"),
            "patterns": atpg.get("selected_patterns", len(atpg.get("patterns", [])) if isinstance(atpg.get("patterns"), list) else None),
        }

    physical = stages.get("physical_design")
    if isinstance(physical, dict):
        metrics = physical.get("metrics")
        if isinstance(metrics, dict) and metrics:
            # Keep only scalar signoff/QoR data in the dashboard summary.
            flat = {k: v for k, v in metrics.items() if isinstance(v, (int, float, bool, str)) or v is None}
            if flat:
                qor["physical"] = flat

    for name in ("drc", "lvs", "quality_gates"):
        data = stages.get(name)
        if isinstance(data, dict):
            compact = {k: v for k, v in data.items() if k in {"success", "violations", "violation_count", "matched", "passed", "failed"}}
            if compact:
                qor[name] = compact
    return qor


def _card(label: str, value: object) -> str:
    return f'<div class="card"><div class="label">{escape(label)}</div><div class="value">{escape(str(value))}</div></div>'


def write_html_report(report: dict, path: str | Path) -> Path:
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    success = bool(report.get("success", False))
    stages = report.get("stages", {})
    rows = []
    for name, data in stages.items():
        if isinstance(data, dict):
            status = "SKIPPED" if data.get("skipped") else ("PASS" if data.get("success", True) else "FAIL")
            detail = data.get("reason") or data.get("backend") or ""
        else:
            status, detail = "INFO", str(data)
        rows.append(f"<tr><td>{escape(name)}</td><td>{escape(status)}</td><td>{escape(str(detail))}</td></tr>")

    qor = report.get("qor") if isinstance(report.get("qor"), dict) else summarize_qor(report)
    cards = [_card("Flow", "PASS" if success else "FAIL")]
    stage_qor = qor.get("stages", {})
    cards.extend([_card("Stages passed", stage_qor.get("passed", 0)), _card("Stages failed", stage_qor.get("failed", 0))])
    timing = qor.get("timing", {})
    if isinstance(timing, dict):
        for label, key in (("Worst slack", "worst_slack"), ("Setup slack", "worst_setup_slack"), ("Hold slack", "worst_hold_slack")):
            if key in timing:
                cards.append(_card(label, timing[key]))
    atpg = qor.get("atpg", {})
    if isinstance(atpg, dict) and atpg.get("coverage_percent") is not None:
        cards.append(_card("ATPG coverage", f"{atpg['coverage_percent']:.2f}%" if isinstance(atpg['coverage_percent'], (int, float)) else atpg['coverage_percent']))
    raw = escape(json.dumps(report, indent=2))
    html = f'''<!doctype html><html><head><meta charset="utf-8"><title>OpenEDA QoR Report</title>
<style>body{{font-family:system-ui;margin:2rem;max-width:1180px;color:#1f2937}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:1rem 0 1.5rem}}.card{{border:1px solid #e5e7eb;border-radius:10px;padding:14px;background:#fafafa}}.label{{font-size:.8rem;color:#6b7280}}.value{{font-size:1.35rem;font-weight:700;margin-top:4px}}table{{border-collapse:collapse;width:100%}}td,th{{padding:.55rem;border-bottom:1px solid #ddd;text-align:left}}pre{{background:#111;color:#eee;padding:1rem;overflow:auto;border-radius:8px}}.ok{{color:#087f23}}.bad{{color:#b00020}}</style></head>
<body><h1>OpenEDA — {escape(str(report.get('project','project')))}</h1><h2 class="{'ok' if success else 'bad'}">{'PASS' if success else 'FAIL'}</h2>
<div class="grid">{''.join(cards)}</div>
<table><thead><tr><th>Stage</th><th>Status</th><th>Backend / detail</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<h2>Machine report</h2><pre>{raw}</pre></body></html>'''
    p.write_text(html, encoding="utf-8")
    return p


def _flatten_numeric(data: dict, prefix: str = "") -> dict[str, float]:
    result: dict[str, float] = {}
    for key, value in data.items():
        name = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            result[name] = float(value)
        elif isinstance(value, dict):
            result.update(_flatten_numeric(value, name))
    return result


def compare_qor(current: dict, baseline: dict) -> dict:
    """Compare two OpenEDA reports or already-summarized QoR dictionaries."""
    cur = summarize_qor(current) if "stages" in current and "qor" not in current else current.get("qor", current)
    base = summarize_qor(baseline) if "stages" in baseline and "qor" not in baseline else baseline.get("qor", baseline)
    cur_values = _flatten_numeric(cur)
    base_values = _flatten_numeric(base)
    rows: dict[str, dict] = {}

    higher_better = ("slack", "coverage", "frequency", "passed")
    lower_better = ("power", "area", "violations", "violation_count", "wirelength", "runtime", "failed")
    improved = regressed = unchanged = 0
    for name in sorted(set(cur_values) & set(base_values)):
        c = cur_values[name]; b = base_values[name]; delta = c - b
        lname = name.lower()
        direction = "neutral"
        if any(token in lname for token in higher_better):
            direction = "higher_is_better"
        elif any(token in lname for token in lower_better):
            direction = "lower_is_better"
        status = "unchanged"
        tol = max(1e-15, 1e-12 * max(abs(c), abs(b), 1.0))
        if abs(delta) > tol and direction != "neutral":
            good = delta > 0 if direction == "higher_is_better" else delta < 0
            status = "improved" if good else "regressed"
        if status == "improved": improved += 1
        elif status == "regressed": regressed += 1
        else: unchanged += 1
        rows[name] = {
            "baseline": b,
            "current": c,
            "delta": delta,
            "delta_percent": None if b == 0 else 100.0 * delta / abs(b),
            "direction": direction,
            "status": status,
        }
    return {
        "schema": "openeda-qor-compare-v1",
        "improved": improved,
        "regressed": regressed,
        "unchanged_or_neutral": unchanged,
        "metrics": rows,
    }


def append_qor_history(path: str | Path, report: dict, *, label: str | None = None) -> dict:
    """Append one compact QoR snapshot to a JSON-lines history file."""
    from datetime import datetime, timezone
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    snapshot = report.get("qor") if isinstance(report.get("qor"), dict) else summarize_qor(report)
    row = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "label": label or report.get("project") or "run",
        "qor": snapshot,
    }
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    entries = []
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entries.append(json.loads(line))
    comparison = None
    if len(entries) >= 2:
        comparison = compare_qor(entries[-1]["qor"], entries[-2]["qor"])
    return {"schema": "openeda-qor-history-v1", "path": str(p), "entries": len(entries), "latest": row, "comparison_to_previous": comparison}


def read_qor_history(path: str | Path) -> dict:
    p = Path(path)
    entries = [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {"schema": "openeda-qor-history-v1", "path": str(p), "entries": entries, "count": len(entries)}
