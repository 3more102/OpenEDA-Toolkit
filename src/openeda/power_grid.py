from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from math import isfinite
import json


@dataclass(frozen=True)
class PowerStripe:
    layer: str
    width_um: float
    length_um: float
    count: int
    sheet_resistance_ohm_per_sq: float
    thickness_um: float | None = None

    def resistance_ohm(self) -> float:
        if self.width_um <= 0 or self.length_um < 0 or self.count <= 0:
            raise ValueError("stripe width/count must be positive and length non-negative")
        return self.sheet_resistance_ohm_per_sq * (self.length_um / self.width_um) / self.count


@dataclass(frozen=True)
class PowerGridSpec:
    voltage_v: float
    total_current_a: float
    stripes: tuple[PowerStripe, ...]
    macro_connections_required: tuple[str, ...] = ()
    macro_connections_present: tuple[str, ...] = ()


def analyze_power_grid(spec: PowerGridSpec) -> dict:
    if spec.voltage_v <= 0:
        raise ValueError("supply voltage must be positive")
    if spec.total_current_a < 0:
        raise ValueError("total current must be non-negative")
    if not spec.stripes:
        raise ValueError("at least one stripe group is required")
    # Treat stripe groups as series contributors along the supply path. Within a
    # group, ``count`` stripes are parallel. This is an early analytical model.
    details=[]; total_r=0.0
    for s in spec.stripes:
        r=s.resistance_ohm(); total_r += r
        per_stripe_current = spec.total_current_a / s.count
        current_density = None
        if s.thickness_um and s.thickness_um > 0:
            current_density = per_stripe_current / (s.width_um * s.thickness_um)
        details.append({**asdict(s),"effective_resistance_ohm":r,"current_per_stripe_a":per_stripe_current,"current_density_a_per_um2":current_density})
    drop=spec.total_current_a*total_r
    missing=sorted(set(spec.macro_connections_required)-set(spec.macro_connections_present))
    return {
        "schema":"openeda-pdn-screen-v1",
        "analysis_class":"analytical_estimate",
        "signoff":False,
        "voltage_v":spec.voltage_v,
        "total_current_a":spec.total_current_a,
        "effective_resistance_ohm":total_r,
        "estimated_drop_v":drop,
        "estimated_drop_percent":100.0*drop/spec.voltage_v,
        "estimated_min_voltage_v":spec.voltage_v-drop,
        "stripe_groups":details,
        "missing_macro_power_connections":missing,
        "connectivity_ok":not missing,
    }


def load_power_grid_spec(path: str | Path) -> PowerGridSpec:
    raw=json.loads(Path(path).read_text(encoding="utf-8"))
    stripes=tuple(PowerStripe(
        layer=str(x["layer"]),width_um=float(x["width_um"]),length_um=float(x["length_um"]),count=int(x.get("count",1)),
        sheet_resistance_ohm_per_sq=float(x["sheet_resistance_ohm_per_sq"]),
        thickness_um=float(x["thickness_um"]) if x.get("thickness_um") is not None else None,
    ) for x in raw.get("stripes",[]))
    return PowerGridSpec(float(raw["voltage_v"]),float(raw["total_current_a"]),stripes,tuple(raw.get("macro_connections_required",[])),tuple(raw.get("macro_connections_present",[])))


def screen_em(nets: list[dict]) -> dict:
    findings=[]
    for item in nets:
        name=str(item.get("net","<unnamed>")); current=float(item["current_a"]); width=float(item["width_um"]); thickness=float(item["thickness_um"]); limit=float(item["limit_a_per_um2"])
        if not all(isfinite(x) for x in (current, width, thickness, limit)):
            raise ValueError(f"nonfinite EM input for {name}")
        if width <= 0 or thickness <= 0 or limit <= 0:
            raise ValueError(f"invalid EM geometry/limit for {name}")
        density=abs(current)/(width*thickness); margin=limit-density
        severity="pass"
        if density > limit: severity="critical"
        elif density > 0.9*limit: severity="warning"
        findings.append({"net":name,"layer":item.get("layer"),"current_a":current,"width_um":width,"thickness_um":thickness,"current_density_a_per_um2":density,"limit_a_per_um2":limit,"margin_a_per_um2":margin,"severity":severity,"violating":density>limit})
    findings.sort(key=lambda x:x["current_density_a_per_um2"]/x["limit_a_per_um2"],reverse=True)
    violations=sum(1 for x in findings if x["violating"])
    return {"schema":"openeda-em-screen-v1","analysis_class":"analytical_estimate","signoff":False,"nets":findings,"violations":violations,"passed":violations==0}


def load_em_nets(path: str | Path) -> list[dict]:
    raw=json.loads(Path(path).read_text(encoding="utf-8")); rows=raw.get("nets",raw) if isinstance(raw,dict) else raw
    if not isinstance(rows,list): raise ValueError("EM input must be a list or {'nets': [...]} object")
    return rows
