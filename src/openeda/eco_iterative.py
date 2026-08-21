from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from .eco import plan_eco


def _timing(report: dict) -> tuple[float | None,float | None]:
    plan=plan_eco(report)
    return plan.setup_slack,plan.hold_slack


def _metric(report: dict, names: tuple[str,...]) -> float | None:
    stack=[report]
    while stack:
        obj=stack.pop()
        if not isinstance(obj,dict): continue
        for k,v in obj.items():
            if k in names and isinstance(v,(int,float)) and not isinstance(v,bool): return float(v)
            if isinstance(v,dict): stack.append(v)
    return None


def eco_objective(report: dict, *, setup_target=0.0, hold_target=0.0, power_weight=0.0, congestion_weight=1.0, drc_weight=100.0) -> dict:
    setup,hold=_timing(report)
    timing_penalty=max(0.0,setup_target-(setup if setup is not None else -1e6))+max(0.0,hold_target-(hold if hold is not None else -1e6))
    power=_metric(report,("total_power_w","power_w")) or 0.0
    congestion=_metric(report,("overflow","congestion_overflow")) or 0.0
    drc=_metric(report,("violations","violation_count","route_drc_violations")) or 0.0
    score=1e6*timing_penalty + power_weight*power + congestion_weight*max(0.0,congestion) + drc_weight*max(0.0,drc)
    return {"score":score,"setup_slack":setup,"hold_slack":hold,"timing_penalty":timing_penalty,"power_w":power,"congestion":congestion,"drc":drc}


def optimize_eco_candidates(baseline: dict, candidates: list[dict], *, setup_target=0.0, hold_target=0.0, max_iterations: int = 10, min_improvement: float = 1e-9, power_weight: float = 0.0, congestion_weight: float = 1.0, drc_weight: float = 100.0) -> dict:
    """Evaluate iterative ECO candidate reports with explicit accept/rollback decisions.

    This orchestration logic is backend-independent: each candidate is a measured QoR
    report from an ECO attempt. Regressing candidates are rolled back to the last
    accepted checkpoint in the decision history.
    """
    current=baseline
    current_obj=eco_objective(current,setup_target=setup_target,hold_target=hold_target,power_weight=power_weight,congestion_weight=congestion_weight,drc_weight=drc_weight)
    history=[{"iteration":0,"decision":"baseline","objective":current_obj}]
    accepted=0
    for i,candidate in enumerate(candidates[:max_iterations],1):
        obj=eco_objective(candidate,setup_target=setup_target,hold_target=hold_target,power_weight=power_weight,congestion_weight=congestion_weight,drc_weight=drc_weight)
        improvement=current_obj["score"]-obj["score"]
        if improvement > min_improvement:
            decision="accept"; current=candidate; current_obj=obj; accepted+=1
        else:
            decision="rollback"
        history.append({"iteration":i,"decision":decision,"improvement":improvement,"objective":obj,"checkpoint_iteration":i if decision=="accept" else history[-1].get("checkpoint_iteration",0)})
        if current_obj["timing_penalty"] <= 0 and current_obj["drc"] <= 0 and current_obj["congestion"] <= 0:
            history[-1]["stop_reason"]="targets_met"
            break
    return {"schema":"openeda-eco-iterate-v1","model":"measured-candidate ECO optimizer with explicit rollback decisions","accepted_iterations":accepted,"iterations":history,"best_objective":current_obj,"targets_met":current_obj["timing_penalty"]<=0 and current_obj["drc"]<=0 and current_obj["congestion"]<=0}


def load_reports(paths: list[str | Path]) -> list[dict]:
    return [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths]
