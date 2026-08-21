from __future__ import annotations

from dataclasses import dataclass, asdict
from itertools import product
import json
from pathlib import Path


@dataclass(frozen=True)
class DesignPoint:
    id: str
    core_utilization: float
    aspect_ratio: float
    placement_density: float
    clock_period_ns: float

    def to_dict(self) -> dict:
        return asdict(self)


def generate_floorplan_points(*, utilizations=(0.45,0.55,0.65), aspect_ratios=(0.8,1.0,1.2), densities=(0.55,0.65), clock_periods=(10.0,), limit: int | None = None) -> list[DesignPoint]:
    rows=[]
    for idx,(u,a,d,c) in enumerate(product(utilizations,aspect_ratios,densities,clock_periods),1):
        if not (0 < float(u) < 1 and 0 < float(d) < 1 and float(a) > 0 and float(c) > 0):
            raise ValueError("DSE values require 0<utilization,density<1 and positive aspect ratio/clock period")
        rows.append(DesignPoint(f"p{idx:04d}",float(u),float(a),float(d),float(c)))
        if limit and len(rows) >= limit:
            break
    return rows


def write_dse_manifest(points: list[DesignPoint], path: str | Path) -> Path:
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps({"schema":"openeda-dse-manifest-v1","points":[x.to_dict() for x in points]},indent=2)+"\n",encoding="utf-8")
    return p


def _num(row: dict, *paths: str) -> float | None:
    for path in paths:
        cur=row
        ok=True
        for key in path.split("."):
            if not isinstance(cur,dict) or key not in cur:
                ok=False; break
            cur=cur[key]
        if ok and isinstance(cur,(int,float)) and not isinstance(cur,bool):
            return float(cur)
    return None


def rank_dse_results(results: list[dict], *, timing_target: float = 0.0, weights: dict | None = None) -> dict:
    """Rank completed DSE results using dimensionless normalized PPA/congestion penalties.

    Timing is a hard-feasibility preference: points meeting the target rank ahead of
    violating points. The score is intended for exploration, not signoff acceptance.
    """
    weights={"area":1.0,"power":1.0,"wirelength":0.5,"congestion":1.0,**(weights or {})}
    extracted=[]
    for idx,row in enumerate(results):
        point=row.get("point",{}) if isinstance(row,dict) else {}
        rid=str(row.get("id") or point.get("id") or f"result-{idx+1}")
        timing=_num(row,"worst_setup_slack","qor.timing.worst_setup_slack","timing.worst_setup_slack")
        area=_num(row,"area","qor.physical.area","physical.area","metrics.area")
        power=_num(row,"power_w","qor.physical.total_power_w","physical.total_power_w","metrics.total_power_w")
        wire=_num(row,"wirelength","qor.physical.wirelength","physical.wirelength","metrics.wirelength")
        cong=_num(row,"congestion","qor.physical.congestion_overflow","physical.congestion_overflow","metrics.congestion_overflow")
        extracted.append({"id":rid,"point":point,"timing":timing,"area":area,"power":power,"wirelength":wire,"congestion":cong,"raw":row})
    scales={}
    for key in ("area","power","wirelength","congestion"):
        vals=[x[key] for x in extracted if x[key] is not None and x[key] >= 0]
        scales[key]=min(vals) if vals and min(vals)>0 else (max(vals) if vals else 1.0)
        if not scales[key]: scales[key]=1.0
    ranked=[]
    for x in extracted:
        feasible=x["timing"] is not None and x["timing"] >= timing_target
        penalty=0.0
        contributions={}
        for key in ("area","power","wirelength","congestion"):
            if x[key] is None: continue
            c=weights[key]*(x[key]/scales[key])
            contributions[key]=c; penalty+=c
        timing_violation=max(0.0,timing_target-x["timing"]) if x["timing"] is not None else 1e6
        score=penalty + 1000.0*timing_violation
        ranked.append({**{k:v for k,v in x.items() if k!="raw"},"feasible":feasible,"score":score,"score_terms":contributions})
    ranked.sort(key=lambda x:(not x["feasible"],x["score"],-(x["timing"] if x["timing"] is not None else -1e30),x["id"]))
    for i,row in enumerate(ranked,1): row["rank"]=i
    return {"schema":"openeda-dse-ranking-v1","model":"normalized exploratory PPA/congestion ranking; signoff gates remain separate","timing_target":float(timing_target),"weights":weights,"best":ranked[0] if ranked else None,"results":ranked}


def pareto_front(results: list[dict], *, objectives: list[dict] | None = None, constraints: dict | None = None) -> dict:
    """Return a deterministic multi-objective Pareto front over measured results.

    Objective entries use {metric, direction} where direction is minimize/maximize.
    Hard constraints are {metric: {min/max: value}} and are evaluated before
    dominance. Missing objective values make a point non-comparable and therefore
    infeasible for the Pareto front.
    """
    objectives = objectives or [
        {"metric":"power_w","direction":"minimize"},
        {"metric":"area","direction":"minimize"},
        {"metric":"worst_setup_slack","direction":"maximize"},
    ]
    constraints = constraints or {}
    for obj in objectives:
        if obj.get("direction") not in {"minimize","maximize"}:
            raise ValueError("Pareto objective direction must be minimize or maximize")
        if not obj.get("metric"):
            raise ValueError("Pareto objective requires metric")

    def value(row, metric):
        aliases={
            "power_w":("power_w","qor.physical.total_power_w","physical.total_power_w","metrics.total_power_w"),
            "area":("area","qor.physical.area","physical.area","metrics.area"),
            "worst_setup_slack":("worst_setup_slack","qor.timing.worst_setup_slack","timing.worst_setup_slack"),
            "worst_hold_slack":("worst_hold_slack","qor.timing.worst_hold_slack","timing.worst_hold_slack"),
            "wirelength":("wirelength","qor.physical.wirelength","physical.wirelength","metrics.wirelength"),
            "congestion":("congestion","qor.physical.congestion_overflow","physical.congestion_overflow","metrics.congestion_overflow"),
            "drc_count":("drc_count","qor.physical.route_drc","physical.route_drc","metrics.drc_count"),
            "runtime_s":("runtime_s","runtime","metrics.runtime_s"),
        }
        return _num(row, *(aliases.get(metric,(metric,))))

    points=[]
    for idx,row in enumerate(results):
        rid=str(row.get("id") or row.get("point",{}).get("id") or f"result-{idx+1}")
        vals={o["metric"]:value(row,o["metric"]) for o in objectives}
        reasons=[]
        for metric,rule in constraints.items():
            v=value(row,metric)
            if v is None:
                reasons.append(f"missing constrained metric {metric}"); continue
            if "min" in rule and v < float(rule["min"]): reasons.append(f"{metric} < {rule['min']}")
            if "max" in rule and v > float(rule["max"]): reasons.append(f"{metric} > {rule['max']}")
        missing=[m for m,v in vals.items() if v is None]
        if missing: reasons.append("missing objective metric(s): " + ", ".join(missing))
        points.append({"id":rid,"values":vals,"feasible":not reasons,"constraint_violations":reasons,"raw":row})

    def dominates(a,b):
        better=False
        for obj in objectives:
            metric=obj["metric"]; av=a["values"][metric]; bv=b["values"][metric]
            if av is None or bv is None: return False
            if obj["direction"]=="minimize":
                if av > bv: return False
                if av < bv: better=True
            else:
                if av < bv: return False
                if av > bv: better=True
        return better

    feasible=[p for p in points if p["feasible"]]
    front=[]
    for p in feasible:
        dominators=[q["id"] for q in feasible if q is not p and dominates(q,p)]
        p["dominated_by"]=sorted(dominators)
        p["pareto_optimal"]=not dominators
        if not dominators: front.append(p)
    front.sort(key=lambda x:x["id"])
    rows=[]
    for p in points:
        rows.append({k:v for k,v in p.items() if k!="raw"})
    rows.sort(key=lambda x:(not x["feasible"],not x.get("pareto_optimal",False),x["id"]))
    return {
        "schema":"openeda-dse-pareto-v1",
        "objectives":objectives,
        "constraints":constraints,
        "summary":{"points":len(points),"feasible":len(feasible),"pareto_optimal":len(front)},
        "pareto_front":[{k:v for k,v in p.items() if k!="raw"} for p in front],
        "results":rows,
    }
