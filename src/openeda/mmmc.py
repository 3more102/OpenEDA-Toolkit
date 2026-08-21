from __future__ import annotations

from dataclasses import dataclass, field
import math

from .netlist import Netlist
from .sdc import SDCConstraints
from .sta import TimingLibrary, STAResult, MultiClockSTAResult, analyze_timing, analyze_multiclock_timing


@dataclass
class TimingView:
    name: str
    library: TimingLibrary
    mode: str = "both"  # setup, hold, both
    wire_delay_scale: float = 1.0
    net_delays: dict[str, object] | None = None
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.mode not in {"setup", "hold", "both"}:
            raise ValueError(f"invalid timing view mode: {self.mode}")
        if self.wire_delay_scale < 0:
            raise ValueError("wire_delay_scale cannot be negative")


@dataclass
class MMMCResult:
    views: dict[str, STAResult | MultiClockSTAResult]
    view_modes: dict[str, str]
    worst_setup_slack: float
    worst_hold_slack: float
    worst_setup_view: str | None
    worst_hold_view: str | None

    @property
    def worst_slack(self) -> float:
        values=[x for x in (self.worst_setup_slack,self.worst_hold_slack) if math.isfinite(x)]
        return min(values) if values else math.inf

    @property
    def met_timing(self) -> bool:
        return self.worst_slack >= 0.0

    def to_dict(self) -> dict:
        return {
            "schema":"openeda-mmmc-v1",
            "met_timing":self.met_timing,
            "worst_slack":None if math.isinf(self.worst_slack) else round(self.worst_slack,12),
            "worst_setup_slack":None if math.isinf(self.worst_setup_slack) else round(self.worst_setup_slack,12),
            "worst_hold_slack":None if math.isinf(self.worst_hold_slack) else round(self.worst_hold_slack,12),
            "worst_setup_view":self.worst_setup_view,
            "worst_hold_view":self.worst_hold_view,
            "views":{name:{"mode":self.view_modes[name],**result.to_dict()} for name,result in self.views.items()},
        }


def analyze_mmmc(
    netlist: Netlist,
    views: list[TimingView],
    clock_period: float,
    *,
    input_delays: dict[str,float] | None = None,
    output_delays: dict[str,float] | None = None,
    wire_delay: float = 0.0,
    wire_delay_min: float | None = None,
    clock_port: str | None = None,
    clock_uncertainty: float = 0.0,
    input_slews: dict[str,float] | None = None,
    output_loads: dict[str,float] | None = None,
    clock_slew: float = 0.0,
    use_tables: bool = True,
    max_paths: int = 10,
    constraints: SDCConstraints | None = None,
    crpr: bool = False,
    aocv=None,
    aocv_distances=None,
    case_analysis: dict[str, int | bool] | None = None,
) -> MMMCResult:
    if not views:
        raise ValueError("MMMC requires at least one timing view")
    if len({v.name for v in views}) != len(views):
        raise ValueError("MMMC timing view names must be unique")

    results:dict[str,STAResult | MultiClockSTAResult]={}; modes={}
    setup_candidates:list[tuple[float,str]]=[]; hold_candidates:list[tuple[float,str]]=[]
    for view in views:
        scaled_late=wire_delay*view.wire_delay_scale
        base_min=wire_delay if wire_delay_min is None else wire_delay_min
        scaled_early=base_min*view.wire_delay_scale
        if constraints is not None and constraints.advanced:
            result=analyze_multiclock_timing(
                netlist,view.library,constraints,
                wire_delay=scaled_late,wire_delay_min=scaled_early,
                input_slews=input_slews,output_loads=output_loads,clock_slew=clock_slew,
                use_tables=use_tables,net_delays=view.net_delays,max_paths=max_paths,crpr=crpr,aocv=aocv,aocv_distances=aocv_distances,case_analysis=case_analysis,
            )
        else:
            result=analyze_timing(
                netlist,view.library,clock_period,
                input_delays=input_delays,output_delays=output_delays,
                wire_delay=scaled_late,wire_delay_min=scaled_early,
                clock_port=clock_port,clock_uncertainty=clock_uncertainty,
                input_slews=input_slews,output_loads=output_loads,clock_slew=clock_slew,
                use_tables=use_tables,net_delays=view.net_delays,
                derates=constraints.derates if constraints is not None else None,max_paths=max_paths,
                clock_waveform=(constraints.clocks[constraints.clock_name].waveform if constraints is not None and constraints.clock_name in constraints.clocks else None),
                crpr=crpr,aocv=aocv,aocv_distances=aocv_distances,case_analysis=case_analysis,
            )
        results[view.name]=result; modes[view.name]=view.mode
        if view.mode in {"setup","both"} and math.isfinite(result.worst_setup_slack):
            setup_candidates.append((result.worst_setup_slack,view.name))
        if view.mode in {"hold","both"} and math.isfinite(result.worst_hold_slack):
            hold_candidates.append((result.worst_hold_slack,view.name))

    worst_setup,setup_view=(min(setup_candidates,key=lambda x:(x[0],x[1])) if setup_candidates else (math.inf,None))
    worst_hold,hold_view=(min(hold_candidates,key=lambda x:(x[0],x[1])) if hold_candidates else (math.inf,None))
    return MMMCResult(results,modes,worst_setup,worst_hold,setup_view,hold_view)
