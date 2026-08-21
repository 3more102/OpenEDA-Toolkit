from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass(frozen=True)
class ECOAction:
    kind: str
    reason: str
    priority: int
    parameters: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "reason": self.reason, "priority": self.priority, "parameters": self.parameters}


@dataclass
class ECOPlan:
    setup_slack: float | None
    hold_slack: float | None
    actions: list[ECOAction]
    goals: dict
    source: str | None = None

    @property
    def needed(self) -> bool:
        return bool(self.actions)

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-eco-plan-v1",
            "model": "QoR-driven ECO planning; physical changes are delegated to the configured backend",
            "source": self.source,
            "needed": self.needed,
            "setup_slack": self.setup_slack,
            "hold_slack": self.hold_slack,
            "goals": self.goals,
            "actions": [a.to_dict() for a in sorted(self.actions, key=lambda x: (x.priority, x.kind))],
        }


def _find_timing(report: dict) -> dict:
    for candidate in (
        report.get("post_route_sta"), report.get("sta"), report.get("qor", {}).get("timing") if isinstance(report.get("qor"), dict) else None,
    ):
        if isinstance(candidate, dict) and any(k in candidate for k in ("worst_setup_slack", "worst_hold_slack", "worst_slack")):
            return candidate
    stages = report.get("stages", {}) if isinstance(report, dict) else {}
    if isinstance(stages, dict):
        for key in ("post_route_sta", "external_sta", "internal_sta", "mmmc", "physical_design"):
            candidate = stages.get(key)
            if isinstance(candidate, dict):
                if any(k in candidate for k in ("worst_setup_slack", "worst_hold_slack", "worst_slack")):
                    return candidate
                metrics = candidate.get("metrics")
                if isinstance(metrics, dict):
                    setup = metrics.get("setup_wns") or metrics.get("setup_timing")
                    hold = metrics.get("hold_wns") or metrics.get("hold_timing")
                    out = {}
                    if isinstance(setup, dict): out["worst_setup_slack"] = setup.get("value", setup.get("worst_slack"))
                    if isinstance(hold, dict): out["worst_hold_slack"] = hold.get("value", hold.get("worst_slack"))
                    if out: return out
    return {}


def _find_physical_metrics(report: dict) -> dict:
    stages = report.get("stages", {}) if isinstance(report, dict) else {}
    physical = stages.get("physical_design", {}) if isinstance(stages, dict) else {}
    metrics = physical.get("metrics", {}) if isinstance(physical, dict) else {}
    return metrics if isinstance(metrics, dict) else {}


def plan_eco(report: dict, *, setup_target: float = 0.0, hold_target: float = 0.0, max_utilization: float = 0.85, recover_power: float = 0.0, source: str | None = None) -> ECOPlan:
    timing = _find_timing(report)
    setup = timing.get("worst_setup_slack")
    hold = timing.get("worst_hold_slack")
    if setup is None and timing.get("critical_check") in (None, "setup"):
        setup = timing.get("worst_slack")
    if hold is None and timing.get("critical_check") == "hold":
        hold = timing.get("worst_slack")
    setup = None if setup is None else float(setup)
    hold = None if hold is None else float(hold)

    metrics = _find_physical_metrics(report)
    actions: list[ECOAction] = []
    if setup is not None and setup < setup_target:
        actions.append(ECOAction("repair_setup", f"setup WNS {setup:g} is below target {setup_target:g}", 10, {"margin": setup_target, "repair_tns_percent": 100.0, "max_utilization": max_utilization}))
    if hold is not None and hold < hold_target:
        actions.append(ECOAction("repair_hold", f"hold WNS {hold:g} is below target {hold_target:g}", 20, {"margin": hold_target, "max_utilization": max_utilization}))

    # DRC/congestion-related cleanup after timing changes.
    route_drc = metrics.get("route_drc")
    if isinstance(route_drc, dict) and (route_drc.get("violations") or 0) > 0:
        actions.append(ECOAction("incremental_route", "route DRC violations remain after implementation", 30, {}))
    congestion = metrics.get("congestion")
    if isinstance(congestion, dict):
        overflow = congestion.get("overflow")
        if isinstance(overflow, (int, float)) and overflow > 0:
            actions.append(ECOAction("routability_repair", f"routing congestion overflow is {overflow:g}", 15, {"overflow": float(overflow)}))

    power = metrics.get("power")
    if recover_power > 0 and setup is not None and setup >= setup_target and hold is not None and hold >= hold_target:
        actions.append(ECOAction("recover_power", "timing targets are met; recover power on positive-slack paths", 40, {"percent": float(recover_power)}))

    return ECOPlan(setup, hold, actions, {"setup_slack": float(setup_target), "hold_slack": float(hold_target), "max_utilization": float(max_utilization), "recover_power_percent": float(recover_power)}, source)


def build_openroad_eco_script(plan: ECOPlan, *, write_prefix: str | None = None, incremental_route: bool = True) -> str:
    """Build an OpenROAD Tcl fragment to apply a QoR-driven ECO to an already loaded design."""
    lines = [
        "# Generated by OpenEDA Toolkit — ECO timing/routability closure",
        "# Assumes technology, design, Liberty, SDC and propagated clocks are already loaded.",
    ]
    if incremental_route and plan.actions:
        lines.append("global_route -start_incremental")
    for action in sorted(plan.actions, key=lambda x: (x.priority, x.kind)):
        p = action.parameters
        if action.kind == "repair_setup":
            lines.append(f"repair_timing -setup -setup_margin {float(p.get('margin',0.0)):g} -repair_tns {float(p.get('repair_tns_percent',100.0)):g} -max_utilization {float(p.get('max_utilization',0.85)):g}")
        elif action.kind == "repair_hold":
            lines.append(f"repair_timing -hold -hold_margin {float(p.get('margin',0.0)):g} -max_utilization {float(p.get('max_utilization',0.85)):g}")
        elif action.kind == "recover_power":
            lines.append(f"repair_timing -recover_power {float(p.get('percent',10.0)):g}")
        elif action.kind == "routability_repair":
            lines.append("global_placement -incremental -timing_driven -routability_driven")
        elif action.kind == "incremental_route":
            # The final -end_incremental below reroutes only modified nets.
            pass
    if plan.actions:
        lines += ["detailed_placement", "check_placement -verbose"]
    if incremental_route and plan.actions:
        lines.append("global_route -end_incremental")
    if plan.actions:
        lines += [
            "report_checks -path_delay max -format full_clock_expanded -digits 4",
            "report_checks -path_delay min -format full_clock_expanded -digits 4",
        ]
    if write_prefix:
        prefix = str(write_prefix).replace('\\','/')
        lines += [f"write_db {prefix}.odb", f"write_def {prefix}.def", f"write_verilog {prefix}.v"]
    return "\n".join(lines) + "\n"


def load_report(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
