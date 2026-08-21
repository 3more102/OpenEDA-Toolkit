from __future__ import annotations

from dataclasses import dataclass
import math


def _number(obj: dict, *paths: str) -> float | None:
    for path in paths:
        cur = obj
        ok = True
        for token in path.split('.'):
            if not isinstance(cur, dict) or token not in cur:
                ok = False
                break
            cur = cur[token]
        if ok and isinstance(cur, (int, float)) and not isinstance(cur, bool):
            return float(cur)
    return None


def normalize_timing_result(report: dict, *, label: str = "timing") -> dict:
    if "sta" in report and isinstance(report["sta"], dict):
        report = report["sta"]
    elif "post_route_sta" in report and isinstance(report["post_route_sta"], dict):
        report = report["post_route_sta"]
    paths = report.get("top_paths") or report.get("paths") or []
    normalized_paths = []
    for row in paths if isinstance(paths, list) else []:
        if not isinstance(row, dict):
            continue
        normalized_paths.append({
            "startpoint": row.get("startpoint") or row.get("launch") or row.get("source"),
            "endpoint": row.get("endpoint") or row.get("capture") or row.get("destination"),
            "check": row.get("check") or row.get("kind") or row.get("mode"),
            "slack": _number(row, "slack"),
            "arrival": _number(row, "arrival", "arrival_time"),
            "required": _number(row, "required", "required_time"),
            "delay": _number(row, "path_delay", "delay"),
        })
    return {
        "schema": "openeda-canonical-timing-v1",
        "label": label,
        "worst_setup_slack": _number(report, "worst_setup_slack", "wns_setup", "setup_wns", "timing.worst_setup_slack"),
        "worst_hold_slack": _number(report, "worst_hold_slack", "wns_hold", "hold_wns", "timing.worst_hold_slack"),
        "tns_setup": _number(report, "tns_setup", "setup_tns", "timing.tns_setup"),
        "tns_hold": _number(report, "tns_hold", "hold_tns", "timing.tns_hold"),
        "paths": normalized_paths,
    }


def _delta(candidate: float | None, reference: float | None) -> dict | None:
    if candidate is None or reference is None:
        return None
    absolute = candidate - reference
    percent = None if reference == 0 else 100.0 * absolute / abs(reference)
    return {"candidate": candidate, "reference": reference, "delta": absolute, "delta_percent": percent}


def correlate_timing(candidate: dict, reference: dict, *, slack_tolerance_ns: float = 0.02, path_tolerance_ns: float = 0.02) -> dict:
    if slack_tolerance_ns < 0 or path_tolerance_ns < 0:
        raise ValueError("correlation tolerances cannot be negative")
    cand = normalize_timing_result(candidate, label="candidate")
    ref = normalize_timing_result(reference, label="reference")
    metrics = {name: _delta(cand.get(name), ref.get(name)) for name in ("worst_setup_slack", "worst_hold_slack", "tns_setup", "tns_hold")}

    ref_paths = {}
    for row in ref["paths"]:
        key = (row.get("startpoint"), row.get("endpoint"), row.get("check"))
        if key != (None, None, None):
            ref_paths[key] = row
    matches = []
    unmatched_candidate = []
    for row in cand["paths"]:
        key = (row.get("startpoint"), row.get("endpoint"), row.get("check"))
        other = ref_paths.pop(key, None)
        if other is None:
            unmatched_candidate.append(row)
            continue
        sd = _delta(row.get("slack"), other.get("slack"))
        dd = _delta(row.get("delay"), other.get("delay"))
        matches.append({"key": {"startpoint": key[0], "endpoint": key[1], "check": key[2]}, "slack": sd, "delay": dd})

    slack_errors = [abs(x["slack"]["delta"]) for x in matches if x.get("slack")]
    delay_errors = [abs(x["delay"]["delta"]) for x in matches if x.get("delay")]
    top_metric_errors = [
        abs(row["delta"]) for name, row in metrics.items()
        if row is not None and "slack" in name
    ]
    errors = slack_errors + top_metric_errors
    max_error = max(errors, default=0.0)
    mae = sum(errors) / len(errors) if errors else None
    rms = math.sqrt(sum(x * x for x in errors) / len(errors)) if errors else None

    comparable = any(row is not None for row in metrics.values()) or bool(matches)
    violations = []
    for name in ("worst_setup_slack", "worst_hold_slack"):
        row = metrics[name]
        if row and abs(row["delta"]) > slack_tolerance_ns:
            violations.append({"metric": name, "delta_ns": row["delta"], "tolerance_ns": slack_tolerance_ns})
    for match in matches:
        if match.get("slack") and abs(match["slack"]["delta"]) > path_tolerance_ns:
            violations.append({"metric": "path_slack", "path": match["key"], "delta_ns": match["slack"]["delta"], "tolerance_ns": path_tolerance_ns})

    if not comparable:
        status = "NOT_COMPARABLE"
    elif violations:
        status = "FAIL"
    elif ref["paths"] and (unmatched_candidate or ref_paths):
        status = "WARNING"
    else:
        status = "PASS"
    return {
        "schema": "openeda-timing-correlation-v1",
        "status": status,
        "tolerances": {"slack_ns": slack_tolerance_ns, "path_ns": path_tolerance_ns},
        "metrics": metrics,
        "summary": {
            "matched_paths": len(matches),
            "unmatched_candidate_paths": len(unmatched_candidate),
            "unmatched_reference_paths": len(ref_paths),
            "mean_absolute_error_ns": mae,
            "rms_error_ns": rms,
            "maximum_error_ns": max_error if comparable else None,
            "violations": len(violations),
        },
        "matched_paths": matches,
        "unmatched_candidate_paths": unmatched_candidate,
        "unmatched_reference_paths": list(ref_paths.values()),
        "violations": violations,
        "candidate": cand,
        "reference": ref,
    }
