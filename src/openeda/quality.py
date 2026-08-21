from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class QualityCheck:
    name: str
    passed: bool
    actual: float | int | None
    limit: float | int
    relation: str

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_quality_gates(report: dict, gates: dict) -> dict:
    """Evaluate optional project-level acceptance thresholds.

    Unknown/unavailable metrics fail a requested gate rather than silently passing.
    """
    checks: list[QualityCheck] = []
    stages = report.get("stages", {})
    physical = stages.get("physical_design", {}) if isinstance(stages.get("physical_design"), dict) else {}
    metrics = physical.get("metrics", {}) if isinstance(physical.get("metrics"), dict) else {}
    sta = report.get("sta") or {}

    def add_max(name: str, actual, limit):
        checks.append(QualityCheck(name, actual is not None and float(actual) <= float(limit), actual, limit, "<="))

    def add_min(name: str, actual, limit):
        checks.append(QualityCheck(name, actual is not None and float(actual) >= float(limit), actual, limit, ">="))

    if "min_setup_slack" in gates:
        actual = sta.get("worst_setup_slack")
        if actual is None:
            actual = (metrics.get("setup_wns") or {}).get("value")
        if actual is None:
            actual = (metrics.get("setup_timing") or {}).get("worst_slack")
        add_min("min_setup_slack", actual, gates["min_setup_slack"])
    if "min_hold_slack" in gates:
        actual = sta.get("worst_hold_slack")
        if actual is None:
            actual = (metrics.get("hold_wns") or {}).get("value")
        if actual is None:
            actual = (metrics.get("hold_timing") or {}).get("worst_slack")
        add_min("min_hold_slack", actual, gates["min_hold_slack"])
    if "max_route_drc" in gates:
        add_max("max_route_drc", (metrics.get("route_drc") or {}).get("violations"), gates["max_route_drc"])
    if "max_antenna_violations" in gates:
        add_max("max_antenna_violations", (metrics.get("antenna") or {}).get("violations"), gates["max_antenna_violations"])
    if "max_ir_drop_percent" in gates:
        add_max("max_ir_drop_percent", (metrics.get("ir_drop") or {}).get("worst_drop_percent"), gates["max_ir_drop_percent"])
    if "max_total_power_w" in gates:
        add_max("max_total_power_w", (metrics.get("power") or {}).get("total_w"), gates["max_total_power_w"])
    if "min_tns" in gates:
        add_min("min_tns", (metrics.get("tns") or {}).get("value"), gates["min_tns"])
    if "max_clock_skew" in gates:
        skew=(metrics.get("clock_skew") or {}).get("value")
        add_max("max_clock_skew", abs(float(skew)) if skew is not None else None, gates["max_clock_skew"])

    drc = stages.get("drc") if isinstance(stages.get("drc"), dict) else None
    if "max_signoff_drc" in gates:
        add_max("max_signoff_drc", (drc or {}).get("violations"), gates["max_signoff_drc"])
    lvs = stages.get("lvs") if isinstance(stages.get("lvs"), dict) else None
    if gates.get("require_lvs_match"):
        matched = (lvs or {}).get("matched")
        checks.append(QualityCheck("require_lvs_match", matched is True, 1 if matched is True else (0 if matched is False else None), 1, "=="))

    return {"success": all(c.passed for c in checks), "checks": [c.to_dict() for c in checks]}
