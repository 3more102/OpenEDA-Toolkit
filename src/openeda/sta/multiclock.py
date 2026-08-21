from __future__ import annotations

from dataclasses import dataclass, field
import math

from openeda.netlist import Netlist, pin_node, port_node
from openeda.sdc import ClockConstraint, SDCConstraints
from .engine import (
    _derate_tuple,
    _net_loads,
    _path_to,
    _launch_clock_node,
    _propagate_from_sources,
    build_timing_graph,
    _normalize_case_analysis,
    _propagate_case_analysis,
    _active_arcs_for_cell,
    _active_checks_for_cell,
    _case_analysis_summary,
)
from .library import TimingLibrary
from .aocv import normalize_aocv, normalize_distance_map


@dataclass(frozen=True)
class DomainTimingCheck:
    kind: str
    endpoint: str
    launch_clock: str
    capture_clock: str
    data_arrival: float
    clock_arrival: float
    required: float
    slack: float
    path: tuple[str, ...]
    constraint: float = 0.0
    multicycle: int = 1
    cell: str | None = None
    crpr: float = 0.0

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "endpoint": self.endpoint,
            "launch_clock": self.launch_clock,
            "capture_clock": self.capture_clock,
            "data_arrival": round(self.data_arrival, 12),
            "clock_arrival": round(self.clock_arrival, 12),
            "required": round(self.required, 12),
            "slack": round(self.slack, 12),
            "constraint": round(self.constraint, 12),
            "multicycle": self.multicycle,
            "path": list(self.path),
            **({"cell": self.cell} if self.cell else {}),
            **({"crpr": round(self.crpr, 12)} if self.crpr else {}),
        }


@dataclass
class MultiClockSTAResult:
    checks: tuple[DomainTimingCheck, ...]
    clock_domains: dict[str, str]
    clock_arrivals: dict[str, dict[str, dict[str, float]]]
    cut_paths: tuple[dict, ...] = ()
    top_paths: tuple[dict, ...] = ()
    table_interpolation: bool = False
    annotated_nets: int = 0
    derates: dict[str, float] = field(default_factory=dict)
    crpr_enabled: bool = False
    crpr_recovery_total: float = 0.0
    aocv: dict = field(default_factory=dict)
    case_analysis: dict = field(default_factory=dict)

    @property
    def setup_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind in {"setup", "output"})

    @property
    def hold_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind == "hold")

    @property
    def recovery_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind == "recovery")

    @property
    def removal_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind == "removal")

    @property
    def pulse_width_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind.startswith("min_pulse_width_"))

    @property
    def min_period_checks(self) -> tuple[DomainTimingCheck, ...]:
        return tuple(x for x in self.checks if x.kind == "min_period")

    @property
    def worst_setup_slack(self) -> float:
        return min((x.slack for x in self.setup_checks), default=math.inf)

    @property
    def worst_hold_slack(self) -> float:
        return min((x.slack for x in self.hold_checks), default=math.inf)

    @property
    def worst_slack(self) -> float:
        return min((x.slack for x in self.checks), default=math.inf)

    @property
    def met_timing(self) -> bool:
        return self.worst_slack >= 0.0

    def to_dict(self) -> dict:
        worst = min(self.checks, key=lambda x: (x.slack, x.kind, x.endpoint)) if self.checks else None
        return {
            "schema": "openeda-multiclock-sta-v1",
            "met_timing": self.met_timing,
            "worst_slack": None if math.isinf(self.worst_slack) else round(self.worst_slack, 12),
            "worst_setup_slack": None if math.isinf(self.worst_setup_slack) else round(self.worst_setup_slack, 12),
            "worst_hold_slack": None if math.isinf(self.worst_hold_slack) else round(self.worst_hold_slack, 12),
            "critical_check": worst.kind if worst else None,
            "critical_endpoint": worst.endpoint if worst else None,
            "critical_path": list(worst.path) if worst else [],
            "critical_launch_clock": worst.launch_clock if worst else None,
            "critical_capture_clock": worst.capture_clock if worst else None,
            "clock_domains": dict(sorted(self.clock_domains.items())),
            "clock_arrivals": self.clock_arrivals,
            "table_interpolation": self.table_interpolation,
            "annotated_nets": self.annotated_nets,
            "derates": self.derates,
            "crpr_enabled": self.crpr_enabled,
            "crpr_recovery_total": round(self.crpr_recovery_total, 12),
            "aocv": self.aocv,
            "case_analysis": self.case_analysis,
            "cut_paths": list(self.cut_paths),
            "top_paths": list(self.top_paths),
            "setup_checks": [x.to_dict() for x in sorted(self.setup_checks, key=lambda x: (x.slack, x.endpoint, x.launch_clock))],
            "hold_checks": [x.to_dict() for x in sorted(self.hold_checks, key=lambda x: (x.slack, x.endpoint, x.launch_clock))],
            "recovery_checks": [x.to_dict() for x in sorted(self.recovery_checks, key=lambda x: (x.slack, x.endpoint, x.launch_clock))],
            "removal_checks": [x.to_dict() for x in sorted(self.removal_checks, key=lambda x: (x.slack, x.endpoint, x.launch_clock))],
            "pulse_width_checks": [x.to_dict() for x in sorted(self.pulse_width_checks, key=lambda x: (x.slack, x.endpoint))],
            "min_period_checks": [x.to_dict() for x in sorted(self.min_period_checks, key=lambda x: (x.slack, x.endpoint))],
        }


def _clock_root(clock: ClockConstraint, netlist: Netlist) -> str:
    if clock.target is None:
        raise ValueError(f"clock {clock.name!r} has no target")
    if clock.target_kind == "ports":
        if clock.target not in netlist.ports:
            raise ValueError(f"clock {clock.name!r} target port {clock.target!r} is not in the netlist")
        return port_node(clock.target)
    if clock.target_kind == "pins":
        return f"pin:{clock.target}"
    raise ValueError(f"unsupported clock target kind: {clock.target_kind}")


def _source_clock_name(clock: ClockConstraint, constraints: SDCConstraints) -> str | None:
    if not clock.generated or not clock.source:
        return None
    if clock.source_kind == "clocks":
        return clock.source if clock.source in constraints.clocks else None
    for name, candidate in constraints.clocks.items():
        if name == clock.name:
            continue
        if candidate.target == clock.source and candidate.target_kind == clock.source_kind:
            return name
    return None


def _domain_crpr(launch_ck: str | None, capture_ck: str, launch_state: dict, capture_state: dict, *, max_check: bool) -> float:
    if launch_ck is None:
        return 0.0
    if max_check:
        launch_path = _path_to(launch_ck, launch_state["pred_late"])
        capture_path = _path_to(capture_ck, capture_state["pred_early"])
        launch_values, capture_values = launch_state["late"], capture_state["early"]
    else:
        launch_path = _path_to(launch_ck, launch_state["pred_early"])
        capture_path = _path_to(capture_ck, capture_state["pred_late"])
        launch_values, capture_values = launch_state["early"], capture_state["late"]
    common = None
    for lhs, rhs in zip(launch_path, capture_path):
        if lhs != rhs:
            break
        common = lhs
    if common is None:
        return 0.0
    if max_check:
        spread = launch_values.get(common, -math.inf) - capture_values.get(common, math.inf)
    else:
        spread = capture_values.get(common, -math.inf) - launch_values.get(common, math.inf)
    return max(0.0, spread) if math.isfinite(spread) else 0.0


def analyze_multiclock_timing(
    netlist: Netlist,
    library: TimingLibrary,
    constraints: SDCConstraints,
    *,
    wire_delay: float = 0.0,
    wire_delay_min: float | None = None,
    input_slews: dict[str, float] | None = None,
    output_loads: dict[str, float] | None = None,
    clock_slew: float = 0.0,
    use_tables: bool = True,
    net_delays: dict[str, object] | None = None,
    max_paths: int = 10,
    crpr: bool = False,
    aocv=None,
    aocv_distances=None,
    case_analysis: dict[str, int | bool] | None = None,
) -> MultiClockSTAResult:
    """Run domain-aware max/min STA for the explicit-clock SDC subset.

    The engine tracks launch domains independently, so asynchronous/false paths
    are removed before worst-path selection instead of being hidden by a scalar
    arrival envelope. Generated clocks support divide/multiply ratios, inversion,
    and three-edge/edge-shift waveform transforms.  Resolved phase offsets are
    applied to the generated clock root before clock-tree propagation.
    """
    if not constraints.clocks:
        raise ValueError("multi-clock STA requires at least one parsed clock")
    if wire_delay_min is None:
        wire_delay_min = wire_delay
    if max_paths < 0:
        raise ValueError("max_paths cannot be negative")
    aocv = normalize_aocv(aocv)
    aocv_distances = normalize_distance_map(aocv_distances)
    input_slews = input_slews or {}
    output_loads = output_loads or {}
    table_mode = bool(use_tables and any(a.delay_tables or a.transition_tables for c in library.cells.values() for a in c.arcs))
    case_summary = _case_analysis_summary(netlist, library, case_analysis)
    canonical_case, case_net_values, _case_propagation = _propagate_case_analysis(netlist, library, case_analysis)
    graph = build_timing_graph(netlist, library, wire_delay=wire_delay, wire_delay_min=wire_delay_min, net_delays=net_delays, case_analysis=canonical_case)
    order = graph.topological_order()
    loads = _net_loads(netlist, library, {k: float(v) for k, v in output_loads.items()})
    cell_early_derate, cell_late_derate, _, _ = _derate_tuple(constraints.derates)

    sequential_cells = [cell for cell in netlist.cells.values() if library.cells[cell.type].sequential]

    # Propagate every clock independently through combinational clock logic.
    clock_state: dict[str, dict] = {}
    for name, clock in constraints.clocks.items():
        root = _clock_root(clock, netlist)
        if root not in graph.nodes:
            raise ValueError(f"clock {name!r} target {root!r} is not represented in the timing graph")
        initial_early = initial_late = 0.0
        source_name = _source_clock_name(clock, constraints)
        if source_name and source_name in clock_state:
            source_state = clock_state[source_name]
            if math.isfinite(source_state["early"].get(root, math.inf)):
                initial_early = source_state["early"][root]
            if math.isfinite(source_state["late"].get(root, -math.inf)):
                initial_late = source_state["late"][root]
        if clock.generated and clock.phase_offset:
            initial_early += clock.phase_offset
            initial_late += clock.phase_offset
        late, early, pred_late, pred_early, slew_late, slew_early, _, _ = _propagate_from_sources(
            graph,
            order,
            {root: initial_late},
            {root: initial_early},
            netlist=netlist,
            library=library,
            source_slews_max={root: clock_slew},
            source_slews_min={root: clock_slew},
            loads=loads,
            use_tables=table_mode,
            derates=constraints.derates,
            aocv=aocv,
            aocv_distances=aocv_distances,
            case_analysis=canonical_case,
        )
        clock_state[name] = {
            "root": root,
            "late": late,
            "early": early,
            "pred_late": pred_late,
            "pred_early": pred_early,
            "slew_late": slew_late,
            "slew_early": slew_early,
        }

    # Associate every sequential instance with the most-specific clock that reaches it.
    cell_domains: dict[str, str] = {}
    clock_report: dict[str, dict[str, dict[str, float]]] = {name: {} for name in constraints.clocks}
    for cell in sequential_cells:
        clock_pins = library.cells[cell.type].clock_pins
        candidates: set[str] = set()
        for pin in clock_pins:
            if pin not in cell.connections:
                continue
            node = pin_node(cell.name, pin)
            for name, state in clock_state.items():
                if math.isfinite(state["early"].get(node, math.inf)) and math.isfinite(state["late"].get(node, -math.inf)):
                    candidates.add(name)
                    clock_report[name][node] = {
                        "early": round(state["early"][node], 12),
                        "late": round(state["late"][node], 12),
                        "early_slew": round(state["slew_early"].get(node, 0.0), 12),
                        "late_slew": round(state["slew_late"].get(node, 0.0), 12),
                    }
        if not candidates:
            raise ValueError(f"no declared clock reaches sequential cell {cell.name}")
        generated = [name for name in candidates if constraints.clocks[name].generated]
        if len(generated) == 1:
            cell_domains[cell.name] = generated[0]
        elif len(candidates) == 1:
            cell_domains[cell.name] = next(iter(candidates))
        else:
            raise ValueError(f"multiple clocks reach sequential cell {cell.name}: {', '.join(sorted(candidates))}")

    # Per-launch-domain data propagation.
    domain_data: dict[str, dict] = {}
    primary_name = constraints.clock_name or next(iter(constraints.clocks))
    for launch_name, clock in constraints.clocks.items():
        max_sources: dict[str, float] = {}
        min_sources: dict[str, float] = {}
        source_slew_max: dict[str, float] = {}
        source_slew_min: dict[str, float] = {}
        c2q_map: dict[str, str] = {}

        for port in netlist.ports.values():
            if port.direction != "input":
                continue
            if any(c.target_kind == "ports" and c.target == port.name for c in constraints.clocks.values()):
                continue
            assigned = constraints.input_delay_clocks.get(port.name)
            if assigned is None:
                assigned = primary_name
            if assigned != launch_name:
                continue
            delay = float(constraints.input_delays.get(port.name, 0.0))
            node = port_node(port.name)
            max_sources[node] = delay
            min_sources[node] = delay
            source_slew_max[node] = float(input_slews.get(port.name, 0.0))
            source_slew_min[node] = float(input_slews.get(port.name, 0.0))

        for cell in sequential_cells:
            if cell_domains[cell.name] != launch_name:
                continue
            state = clock_state[launch_name]
            for arc in _active_arcs_for_cell(cell, library, {"clock_to_q"}, canonical_case, case_net_values):
                if arc.src not in cell.connections or arc.dst not in cell.connections:
                    continue
                ck = pin_node(cell.name, arc.src)
                q = pin_node(cell.name, arc.dst)
                if not math.isfinite(state["late"].get(ck, -math.inf)):
                    continue
                c2q_map[q] = ck
                qnet = cell.connections.get(arc.dst)
                load = loads.get(qnet, 0.0) if qnet else 0.0
                if table_mode and arc.delay_tables:
                    early_d, late_d, out_slew_late = arc.evaluate(input_slew=state["slew_late"].get(ck, clock_slew), output_load=load)
                    early_d2, _, out_slew_early = arc.evaluate(input_slew=state["slew_early"].get(ck, clock_slew), output_load=load)
                    early_d = min(early_d, early_d2)
                else:
                    early_d, late_d = arc.early_delay, arc.delay
                    out_slew_late = state["slew_late"].get(ck, clock_slew)
                    out_slew_early = state["slew_early"].get(ck, clock_slew)
                cell_distance = aocv_distances.get(cell.name)
                late = state["late"][ck] + late_d * cell_late_derate * (aocv.factor("cell", "late", 1, distance_um=cell_distance) if aocv else 1.0)
                early = state["early"][ck] + early_d * cell_early_derate * (aocv.factor("cell", "early", 1, distance_um=cell_distance) if aocv else 1.0)
                if late > max_sources.get(q, -math.inf):
                    max_sources[q] = late
                    source_slew_max[q] = out_slew_late
                if early < min_sources.get(q, math.inf):
                    min_sources[q] = early
                    source_slew_min[q] = out_slew_early

        late, early, pred_late, pred_early, slew_late, slew_early, _, _ = _propagate_from_sources(
            graph,
            order,
            max_sources,
            min_sources,
            netlist=netlist,
            library=library,
            source_slews_max=source_slew_max,
            source_slews_min=source_slew_min,
            loads=loads,
            use_tables=table_mode,
            derates=constraints.derates,
            aocv=aocv,
            aocv_distances=aocv_distances,
            case_analysis=canonical_case,
        )
        # Stitch clock-to-Q ancestry into reported paths.
        for cell in sequential_cells:
            if cell_domains[cell.name] != launch_name:
                continue
            state = clock_state[launch_name]
            for arc in _active_arcs_for_cell(cell, library, {"clock_to_q"}, canonical_case, case_net_values):
                if arc.src not in cell.connections or arc.dst not in cell.connections:
                    continue
                ck = pin_node(cell.name, arc.src)
                q = pin_node(cell.name, arc.dst)
                if q in max_sources and math.isfinite(max_sources[q]):
                    pred_late[q] = ck
                    cursor = ck
                    while cursor in state["pred_late"] and cursor not in pred_late:
                        pred_late[cursor] = state["pred_late"][cursor]
                        cursor = state["pred_late"][cursor]
                if q in min_sources and math.isfinite(min_sources[q]):
                    pred_early[q] = ck
                    cursor = ck
                    while cursor in state["pred_early"] and cursor not in pred_early:
                        pred_early[cursor] = state["pred_early"][cursor]
                        cursor = state["pred_early"][cursor]
        domain_data[launch_name] = {
            "late": late,
            "early": early,
            "pred_late": pred_late,
            "pred_early": pred_early,
            "slew_late": slew_late,
            "slew_early": slew_early,
            "c2q": c2q_map,
        }

    checks: list[DomainTimingCheck] = []
    cut_paths: list[dict] = []

    for cell in sequential_cells:
        capture_name = cell_domains[cell.name]
        capture_clock = constraints.clocks[capture_name]
        capture_state = clock_state[capture_name]
        uncertainty = constraints.clock_uncertainty_for(capture_name)
        for lib_check in _active_checks_for_cell(cell, library, canonical_case, case_net_values):
            if lib_check.data_pin not in cell.connections or lib_check.clock_pin not in cell.connections:
                continue
            data_node = pin_node(cell.name, lib_check.data_pin)
            clock_node = pin_node(cell.name, lib_check.clock_pin)
            if lib_check.kind not in {"setup", "hold", "recovery", "removal"}:
                continue
            for launch_name, data in domain_data.items():
                is_max_check = lib_check.kind in {"setup", "recovery"}
                exception_check = "setup" if is_max_check else "hold"
                arrival = data["late"].get(data_node, -math.inf) if is_max_check else data["early"].get(data_node, math.inf)
                if (is_max_check and not math.isfinite(arrival)) or (not is_max_check and not math.isfinite(arrival)):
                    continue
                pred = data["pred_late"] if is_max_check else data["pred_early"]
                path = tuple(_path_to(data_node, pred))
                startpoint = path[0] if path else None
                if constraints.is_false_path(
                    launch_clock=launch_name,
                    capture_clock=capture_name,
                    startpoint=startpoint,
                    endpoint=data_node,
                    check=exception_check,
                ):
                    cut_paths.append({
                        "kind": lib_check.kind,
                        "launch_clock": launch_name,
                        "capture_clock": capture_name,
                        "startpoint": startpoint,
                        "endpoint": data_node,
                        "reason": "clock_group_or_false_path",
                    })
                    continue
                multicycle = constraints.multicycle(
                    launch_clock=launch_name,
                    capture_clock=capture_name,
                    startpoint=startpoint,
                    endpoint=data_node,
                    check=exception_check,
                )
                if is_max_check:
                    capture_arrival = capture_state["early"].get(clock_node, math.inf)
                    if not math.isfinite(capture_arrival):
                        continue
                    constraint = lib_check.evaluate(
                        data_slew=data["slew_late"].get(data_node, 0.0),
                        clock_slew=capture_state["slew_early"].get(clock_node, 0.0),
                    ) if table_mode else lib_check.value
                    launch_ck = _launch_clock_node(data_node, pred, data.get("c2q", {}))
                    recovery = _domain_crpr(launch_ck, clock_node, clock_state[launch_name], capture_state, max_check=True) if crpr else 0.0
                    required = capture_arrival + multicycle * capture_clock.period - constraint - uncertainty + recovery
                    slack = required - arrival
                else:
                    capture_arrival = capture_state["late"].get(clock_node, -math.inf)
                    if not math.isfinite(capture_arrival):
                        continue
                    constraint = lib_check.evaluate(
                        data_slew=data["slew_early"].get(data_node, 0.0),
                        clock_slew=capture_state["slew_late"].get(clock_node, 0.0),
                    ) if table_mode else lib_check.value
                    launch_ck = _launch_clock_node(data_node, pred, data.get("c2q", {}))
                    recovery = _domain_crpr(launch_ck, clock_node, clock_state[launch_name], capture_state, max_check=False) if crpr else 0.0
                    required = capture_arrival + multicycle * capture_clock.period + constraint + uncertainty - recovery
                    slack = arrival - required
                checks.append(DomainTimingCheck(
                    lib_check.kind,
                    data_node,
                    launch_name,
                    capture_name,
                    arrival,
                    capture_arrival,
                    required,
                    slack,
                    path,
                    constraint,
                    multicycle,
                    cell.name,
                    recovery,
                ))

    # Per-domain clock integrity checks from Liberty pin attributes.
    for cell in sequential_cells:
        capture_name = cell_domains[cell.name]
        capture_clock = constraints.clocks[capture_name]
        capture_state = clock_state[capture_name]
        waveform = capture_clock.waveform or (0.0, capture_clock.period / 2.0)
        high_width = waveform[1] - waveform[0]
        low_width = capture_clock.period - high_width
        timing_cell = library.cells[cell.type]
        for pin, edges in timing_cell.min_pulse_width.items():
            if pin not in cell.connections:
                continue
            clock_node = pin_node(cell.name, pin)
            capture_arrival = capture_state["early"].get(clock_node, math.inf)
            if not math.isfinite(capture_arrival):
                continue
            path = tuple(_path_to(clock_node, capture_state["pred_late"]))
            for edge_name, constraint in sorted(edges.items()):
                actual = high_width if edge_name == "high" else low_width
                checks.append(DomainTimingCheck(
                    f"min_pulse_width_{edge_name}", clock_node, capture_name, capture_name,
                    actual, capture_arrival, constraint, actual - constraint, path,
                    constraint, 1, cell.name,
                ))
        for pin, constraint in timing_cell.min_period.items():
            if pin not in cell.connections:
                continue
            clock_node = pin_node(cell.name, pin)
            capture_arrival = capture_state["early"].get(clock_node, math.inf)
            if not math.isfinite(capture_arrival):
                continue
            path = tuple(_path_to(clock_node, capture_state["pred_late"]))
            checks.append(DomainTimingCheck(
                "min_period", clock_node, capture_name, capture_name,
                capture_clock.period, capture_arrival, constraint,
                capture_clock.period - constraint, path, constraint, 1, cell.name,
            ))

    # Output timing checks, including clock-domain association from set_output_delay -clock.
    for port in netlist.ports.values():
        if port.direction != "output":
            continue
        endpoint = port_node(port.name)
        capture_name = constraints.output_delay_clocks.get(port.name, primary_name)
        if capture_name not in constraints.clocks:
            raise ValueError(f"output {port.name} references unknown clock {capture_name!r}")
        capture_clock = constraints.clocks[capture_name]
        uncertainty = constraints.clock_uncertainty_for(capture_name)
        out_delay = float(constraints.output_delays.get(port.name, 0.0))
        for launch_name, data in domain_data.items():
            arrival = data["late"].get(endpoint, -math.inf)
            if not math.isfinite(arrival):
                continue
            path = tuple(_path_to(endpoint, data["pred_late"]))
            startpoint = path[0] if path else None
            if constraints.is_false_path(launch_clock=launch_name, capture_clock=capture_name, startpoint=startpoint, endpoint=endpoint, check="setup"):
                cut_paths.append({"kind": "output", "launch_clock": launch_name, "capture_clock": capture_name, "startpoint": startpoint, "endpoint": endpoint, "reason": "clock_group_or_false_path"})
                continue
            multicycle = constraints.multicycle(launch_clock=launch_name, capture_clock=capture_name, startpoint=startpoint, endpoint=endpoint, check="setup")
            required = multicycle * capture_clock.period - out_delay - uncertainty
            checks.append(DomainTimingCheck("output", endpoint, launch_name, capture_name, arrival, 0.0, required, required - arrival, path, 0.0, multicycle))

    checks.sort(key=lambda x: (x.slack, x.kind, x.endpoint, x.launch_clock, x.capture_clock))
    top_paths = tuple(x.to_dict() for x in checks[:max_paths]) if max_paths else ()
    return MultiClockSTAResult(
        tuple(checks),
        cell_domains,
        {name: values for name, values in clock_report.items() if values},
        tuple(cut_paths),
        top_paths,
        table_mode,
        len(net_delays or {}),
        constraints.derates.to_dict(),
        bool(crpr),
        sum(c.crpr for c in checks),
        {**aocv.to_dict(), "distance_annotations": len(aocv_distances)} if aocv else {},
        case_summary,
    )
