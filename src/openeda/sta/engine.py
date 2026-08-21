from __future__ import annotations

from dataclasses import dataclass, field
import math

from openeda.netlist import DirectedGraph, Netlist, pin_node, port_node
from .library import TimingArc, TimingLibrary
from .aocv import AOCVProfile, normalize_aocv


@dataclass(frozen=True)
class TimingCheckResult:
    cell: str
    data_pin: str
    clock_pin: str
    kind: str
    data_arrival: float
    clock_arrival: float
    required: float
    slack: float
    constraint: float | None = None
    crpr: float = 0.0

    @property
    def endpoint(self) -> str:
        return pin_node(self.cell, self.data_pin)

    def to_dict(self) -> dict:
        return {
            "cell": self.cell,
            "data_pin": self.data_pin,
            "clock_pin": self.clock_pin,
            "kind": self.kind,
            "endpoint": self.endpoint,
            "data_arrival": round(self.data_arrival, 12),
            "clock_arrival": round(self.clock_arrival, 12),
            "required": round(self.required, 12),
            "slack": round(self.slack, 12),
            **({"constraint": round(self.constraint, 12)} if self.constraint is not None else {}),
            **({"crpr": round(self.crpr, 12)} if self.crpr else {}),
        }


@dataclass
class STAResult:
    clock_period: float
    arrivals: dict[str, float]
    required: dict[str, float]
    slack: dict[str, float]
    worst_slack: float
    critical_endpoint: str | None
    critical_path: list[str]
    endpoints: tuple[str, ...]
    min_arrivals: dict[str, float] = field(default_factory=dict)
    setup_checks: tuple[TimingCheckResult, ...] = ()
    hold_checks: tuple[TimingCheckResult, ...] = ()
    recovery_checks: tuple[TimingCheckResult, ...] = ()
    removal_checks: tuple[TimingCheckResult, ...] = ()
    pulse_width_checks: tuple[TimingCheckResult, ...] = ()
    min_period_checks: tuple[TimingCheckResult, ...] = ()
    worst_setup_slack: float = math.inf
    worst_hold_slack: float = math.inf
    critical_check: str | None = None
    clock_arrivals: dict[str, dict[str, float]] = field(default_factory=dict)
    slews: dict[str, dict[str, float]] = field(default_factory=dict)
    table_interpolation: bool = False
    annotated_nets: int = 0
    top_paths: tuple[dict, ...] = ()
    crpr_enabled: bool = False
    crpr_recovery_total: float = 0.0
    aocv: dict = field(default_factory=dict)

    @property
    def met_timing(self) -> bool:
        return self.worst_slack >= 0.0

    def to_dict(self) -> dict:
        endpoints = {
            node: {
                "arrival": round(self.arrivals[node], 12),
                "required": round(self.required[node], 12),
                "slack": round(self.slack[node], 12),
                **({"min_arrival": round(self.min_arrivals[node], 12)} if node in self.min_arrivals and math.isfinite(self.min_arrivals[node]) else {}),
                **({"slew": self.slews[node]} if node in self.slews else {}),
            }
            for node in self.endpoints if node in self.slack
        }
        return {
            "clock_period": self.clock_period,
            "met_timing": self.met_timing,
            "worst_slack": round(self.worst_slack, 12),
            "worst_setup_slack": None if math.isinf(self.worst_setup_slack) else round(self.worst_setup_slack, 12),
            "worst_hold_slack": None if math.isinf(self.worst_hold_slack) else round(self.worst_hold_slack, 12),
            "critical_check": self.critical_check,
            "critical_endpoint": self.critical_endpoint,
            "critical_path": self.critical_path,
            "table_interpolation": self.table_interpolation,
            "annotated_nets": self.annotated_nets,
            "top_paths": list(self.top_paths),
            "crpr_enabled": self.crpr_enabled,
            "crpr_recovery_total": round(self.crpr_recovery_total, 12),
            "aocv": self.aocv,
            "clock_arrivals": self.clock_arrivals,
            "setup_checks": [check.to_dict() for check in self.setup_checks],
            "hold_checks": [check.to_dict() for check in self.hold_checks],
            "recovery_checks": [check.to_dict() for check in self.recovery_checks],
            "removal_checks": [check.to_dict() for check in self.removal_checks],
            "pulse_width_checks": [check.to_dict() for check in self.pulse_width_checks],
            "min_period_checks": [check.to_dict() for check in self.min_period_checks],
            "endpoints": endpoints,
        }


def _net_delay_pair(value, default_early: float, default_late: float) -> tuple[float, float]:
    if value is None:
        return default_early, default_late
    if isinstance(value, dict):
        early = float(value.get("early", value.get("min", default_early)))
        late = float(value.get("late", value.get("max", early)))
    elif isinstance(value, (list, tuple)):
        if len(value) != 2: raise ValueError("net delay tuple/list must be [early, late]")
        early, late = float(value[0]), float(value[1])
    else:
        early = late = float(value)
    if early < 0 or late < 0: raise ValueError("net delays cannot be negative")
    if early > late: raise ValueError("early net delay cannot exceed late net delay")
    return early, late


def build_timing_graph(
    netlist: Netlist,
    library: TimingLibrary,
    wire_delay: float = 0.0,
    wire_delay_min: float | None = None,
    net_delays: dict[str, object] | None = None,
) -> DirectedGraph:
    """Build the combinational timing graph with optional per-net RC delays."""
    if wire_delay < 0: raise ValueError("wire_delay cannot be negative")
    if wire_delay_min is None: wire_delay_min = wire_delay
    if wire_delay_min < 0: raise ValueError("wire_delay_min cannot be negative")
    if wire_delay_min > wire_delay: raise ValueError("wire_delay_min cannot be greater than wire_delay")
    net_delays = net_delays or {}

    graph = DirectedGraph(); net_drivers: dict[str,str] = {}; net_sinks: dict[str,list[str]] = {net:[] for net in netlist.nets}
    for port in netlist.ports.values():
        node = port_node(port.name); graph.add_node(node)
        if port.direction == "input": net_drivers[port.net] = node
        elif port.direction == "output": net_sinks.setdefault(port.net, []).append(node)

    for cell in netlist.cells.values():
        ct = netlist.cell_types[cell.type]
        for pin in ct.inputs:
            if pin in cell.connections:
                node=pin_node(cell.name,pin); graph.add_node(node); net_sinks.setdefault(cell.connections[pin], []).append(node)
        for pin in ct.outputs:
            if pin in cell.connections:
                node=pin_node(cell.name,pin); graph.add_node(node); net_drivers[cell.connections[pin]] = node
        for arc in library.arcs_for(cell.type, kinds={"combinational"}):
            if arc.src not in cell.connections or arc.dst not in cell.connections: continue
            if arc.delay < 0 or arc.early_delay < 0: raise ValueError(f"negative delay for {cell.type} {arc.src}->{arc.dst}")
            if arc.early_delay > arc.delay: raise ValueError(f"min delay exceeds max delay for {cell.type} {arc.src}->{arc.dst}")
            graph.add_edge(pin_node(cell.name,arc.src), pin_node(cell.name,arc.dst), kind="cell_arc", delay=arc.delay, min_delay=arc.early_delay, ref=cell.name)

    for net in sorted(netlist.nets):
        driver=net_drivers.get(net)
        if driver is None: continue
        early,late=_net_delay_pair(net_delays.get(net), float(wire_delay_min), float(wire_delay))
        for sink in sorted(net_sinks.get(net, [])):
            graph.add_edge(driver,sink,kind="net",delay=late,min_delay=early,ref=net)
    return graph


def _parse_pin_node(node: str) -> tuple[str, str] | None:
    if not node.startswith("pin:"): return None
    body=node[4:]
    if "/" not in body: return None
    return tuple(body.split("/",1))  # type: ignore[return-value]


def _find_arc(netlist: Netlist, library: TimingLibrary, edge) -> TimingArc | None:
    if edge.kind != "cell_arc": return None
    src=_parse_pin_node(edge.src); dst=_parse_pin_node(edge.dst)
    if not src or not dst or src[0] != dst[0]: return None
    cell=netlist.cells.get(src[0])
    if cell is None: return None
    for arc in library.arcs_for(cell.type, kinds={"combinational"}):
        if arc.src == src[1] and arc.dst == dst[1]: return arc
    return None


def _net_loads(netlist: Netlist, library: TimingLibrary, output_loads: dict[str,float]) -> dict[str,float]:
    loads={net:0.0 for net in netlist.nets}
    for cell in netlist.cells.values():
        ct=netlist.cell_types[cell.type]
        for pin in ct.inputs:
            if pin in cell.connections:
                loads[cell.connections[pin]] = loads.get(cell.connections[pin],0.0) + library.pin_cap(cell.type,pin)
    for port_name,load in output_loads.items():
        if load < 0: raise ValueError(f"output load cannot be negative: {port_name}")
        port=netlist.ports.get(port_name)
        if port and port.direction == "output": loads[port.net] = loads.get(port.net,0.0) + float(load)
    return loads


def _edge_output_load(netlist: Netlist, edge, loads: dict[str,float]) -> float:
    dst=_parse_pin_node(edge.dst)
    if edge.kind != "cell_arc" or not dst: return 0.0
    cell=netlist.cells.get(dst[0])
    if cell is None: return 0.0
    net=cell.connections.get(dst[1])
    return 0.0 if net is None else loads.get(net,0.0)


def _edge_key(edge) -> tuple[str,str,str,str|None]:
    return edge.src,edge.dst,edge.kind,edge.ref


def _derate_tuple(derates) -> tuple[float, float, float, float]:
    """Return (cell_early, cell_late, net_early, net_late)."""
    if derates is None:
        return 1.0, 1.0, 1.0, 1.0
    if isinstance(derates, dict):
        values = tuple(float(derates.get(k, 1.0)) for k in ("cell_early", "cell_late", "net_early", "net_late"))
    else:
        values = tuple(float(getattr(derates, k, 1.0)) for k in ("cell_early", "cell_late", "net_early", "net_late"))
    if any(v <= 0 for v in values):
        raise ValueError("timing derates must be > 0")
    return values  # type: ignore[return-value]


def _edge_derates(edge, derates, aocv: AOCVProfile | None = None, stage: int = 1) -> tuple[float, float]:
    cell_early, cell_late, net_early, net_late = _derate_tuple(derates)
    kind = "net" if edge.kind == "net" else "cell"
    early, late = (net_early, net_late) if kind == "net" else (cell_early, cell_late)
    if aocv is not None:
        early *= aocv.factor(kind, "early", stage)
        late *= aocv.factor(kind, "late", stage)
    return early, late


def _propagate_from_sources(
    graph: DirectedGraph,
    order: list[str],
    max_sources: dict[str,float],
    min_sources: dict[str,float],
    *,
    netlist: Netlist | None = None,
    library: TimingLibrary | None = None,
    source_slews_max: dict[str,float] | None = None,
    source_slews_min: dict[str,float] | None = None,
    loads: dict[str,float] | None = None,
    use_tables: bool = False,
    derates=None,
    aocv=None,
):
    aocv = normalize_aocv(aocv)
    succ=graph.successors(); late={n:-math.inf for n in graph.nodes}; early={n:math.inf for n in graph.nodes}
    pred_late:dict[str,str]={}; pred_early:dict[str,str]={}; slew_late={n:0.0 for n in graph.nodes}; slew_early={n:0.0 for n in graph.nodes}
    depth_late={n:0 for n in graph.nodes}; depth_early={n:0 for n in graph.nodes}
    used_late={}; used_early={}
    source_slews_max=source_slews_max or {}; source_slews_min=source_slews_min or {}; loads=loads or {}
    for node,value in max_sources.items():
        if node in late:
            late[node]=max(late[node],float(value)); slew_late[node]=float(source_slews_max.get(node,0.0))
    for node,value in min_sources.items():
        if node in early:
            early[node]=min(early[node],float(value)); slew_early[node]=float(source_slews_min.get(node,0.0))

    for node in order:
        for edge in succ[node]:
            arc=_find_arc(netlist,library,edge) if use_tables and netlist is not None and library is not None else None
            load=_edge_output_load(netlist,edge,loads) if netlist is not None else 0.0
            if math.isfinite(late[node]):
                delay=edge.delay; out_slew=slew_late[node]
                if arc is not None and arc.delay_tables:
                    _,delay,out_slew=arc.evaluate(input_slew=slew_late[node],output_load=load)
                next_depth = depth_late[node] + (0 if edge.kind == "net" else 1)
                _, late_derate = _edge_derates(edge, derates, aocv, max(1, next_depth))
                delay *= late_derate
                candidate=late[node]+delay
                if candidate > late[edge.dst]:
                    late[edge.dst]=candidate; pred_late[edge.dst]=node; slew_late[edge.dst]=out_slew; used_late[_edge_key(edge)]=delay; depth_late[edge.dst]=next_depth
            if math.isfinite(early[node]):
                delay=edge.early_delay; out_slew=slew_early[node]
                if arc is not None and arc.delay_tables:
                    delay,_,out_slew=arc.evaluate(input_slew=slew_early[node],output_load=load)
                next_depth = depth_early[node] + (0 if edge.kind == "net" else 1)
                early_derate, _ = _edge_derates(edge, derates, aocv, max(1, next_depth))
                delay *= early_derate
                candidate=early[node]+delay
                if candidate < early[edge.dst]:
                    early[edge.dst]=candidate; pred_early[edge.dst]=node; slew_early[edge.dst]=out_slew; used_early[_edge_key(edge)]=delay; depth_early[edge.dst]=next_depth
    return late,early,pred_late,pred_early,slew_late,slew_early,used_late,used_early


def _path_to(endpoint: str | None, predecessor: dict[str,str]) -> list[str]:
    if endpoint is None: return []
    path=[]; cursor: str|None=endpoint; seen=set()
    while cursor is not None and cursor not in seen:
        path.append(cursor); seen.add(cursor); cursor=predecessor.get(cursor)
    path.reverse(); return path


def _launch_clock_node(endpoint: str, predecessor: dict[str, str], c2q_predecessor: dict[str, str]) -> str | None:
    path = _path_to(endpoint, predecessor)
    for node in reversed(path):
        if node in c2q_predecessor:
            return c2q_predecessor[node]
    return None


def _crpr_value(
    launch_clock_node: str | None,
    capture_clock_node: str,
    clock_pred_late: dict[str, str],
    clock_pred_early: dict[str, str],
    clock_late: dict[str, float],
    clock_early: dict[str, float],
) -> float:
    if launch_clock_node is None:
        return 0.0
    launch_path = _path_to(launch_clock_node, clock_pred_late)
    capture_path = _path_to(capture_clock_node, clock_pred_early)
    common = None
    for lhs, rhs in zip(launch_path, capture_path):
        if lhs != rhs:
            break
        common = lhs
    if common is None:
        return 0.0
    late = clock_late.get(common, -math.inf)
    early = clock_early.get(common, math.inf)
    if not (math.isfinite(late) and math.isfinite(early)):
        return 0.0
    return max(0.0, late - early)


def analyze_timing(
    netlist: Netlist,
    library: TimingLibrary,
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
    net_delays: dict[str,object] | None = None,
    derates=None,
    max_paths: int = 10,
    clock_waveform: tuple[float, float] | None = None,
    crpr: bool = False,
    aocv=None,
) -> STAResult:
    """Run max/min STA with optional Liberty table and per-net RC annotation."""
    if clock_period <= 0: raise ValueError("clock_period must be greater than zero")
    if clock_uncertainty < 0: raise ValueError("clock_uncertainty cannot be negative")
    if clock_slew < 0: raise ValueError("clock_slew cannot be negative")
    if max_paths < 0: raise ValueError("max_paths cannot be negative")
    if clock_waveform is not None:
        rise, fall = clock_waveform
        if rise < 0 or fall <= rise or fall > clock_period:
            raise ValueError("clock_waveform must satisfy 0 <= rise < fall <= clock_period")
    cell_early_derate, cell_late_derate, _, _ = _derate_tuple(derates)
    aocv = normalize_aocv(aocv)
    input_delays=input_delays or {}; output_delays=output_delays or {}; input_slews=input_slews or {}; output_loads=output_loads or {}
    for name,value in input_slews.items():
        if float(value)<0: raise ValueError(f"input slew cannot be negative: {name}")
    table_mode=bool(use_tables and any(a.delay_tables or a.transition_tables for c in library.cells.values() for a in c.arcs))
    graph=build_timing_graph(netlist,library,wire_delay=wire_delay,wire_delay_min=wire_delay_min,net_delays=net_delays)
    order=graph.topological_order(); succ=graph.successors(); loads=_net_loads(netlist,library,{k:float(v) for k,v in output_loads.items()})

    sequential_cells=[cell for cell in netlist.cells.values() if library.cells[cell.type].sequential]
    if sequential_cells and not clock_port: raise ValueError("clock_port is required for sequential STA")
    if clock_port and clock_port not in netlist.ports: raise ValueError(f"clock port {clock_port!r} is not a top-level port")
    if clock_port and netlist.ports[clock_port].direction != "input": raise ValueError(f"clock port {clock_port!r} must be an input")

    clock_late={n:-math.inf for n in graph.nodes}; clock_early={n:math.inf for n in graph.nodes}; clock_pred_late={}; clock_pred_early={}; clock_slew_late={n:0.0 for n in graph.nodes}; clock_slew_early={n:0.0 for n in graph.nodes}
    if clock_port:
        root=port_node(clock_port)
        clock_late,clock_early,clock_pred_late,clock_pred_early,clock_slew_late,clock_slew_early,_,_=_propagate_from_sources(
            graph,order,{root:0.0},{root:0.0},netlist=netlist,library=library,source_slews_max={root:clock_slew},source_slews_min={root:clock_slew},loads=loads,use_tables=table_mode,derates=derates,aocv=aocv)

    max_sources={}; min_sources={}; max_source_slews={}; min_source_slews={}
    for port in netlist.ports.values():
        if port.direction != "input" or port.name == clock_port: continue
        delay=float(input_delays.get(port.name,0.0))
        if delay<0: raise ValueError(f"input delay cannot be negative: {port.name}")
        node=port_node(port.name); max_sources[node]=delay; min_sources[node]=delay
        slew=float(input_slews.get(port.name,0.0)); max_source_slews[node]=slew; min_source_slews[node]=slew

    c2q_pred_late={}; c2q_pred_early={}; clock_report_nodes=set()
    for cell in sequential_cells:
        for arc in library.arcs_for(cell.type,kinds={"clock_to_q"}):
            if arc.src not in cell.connections or arc.dst not in cell.connections: continue
            ck=pin_node(cell.name,arc.src); q=pin_node(cell.name,arc.dst); clock_report_nodes.add(ck)
            if not math.isfinite(clock_late.get(ck,-math.inf)) or not math.isfinite(clock_early.get(ck,math.inf)): raise ValueError(f"clock {clock_port!r} does not reach {cell.name}/{arc.src}")
            qnet=cell.connections.get(arc.dst); load=loads.get(qnet,0.0) if qnet else 0.0
            if table_mode and arc.delay_tables:
                early_d,late_d,q_slew_late=arc.evaluate(input_slew=clock_slew_late.get(ck,clock_slew),output_load=load)
                early_d2,_,q_slew_early=arc.evaluate(input_slew=clock_slew_early.get(ck,clock_slew),output_load=load)
                early_d=min(early_d,early_d2)
            else:
                early_d,late_d,q_slew_late,q_slew_early=arc.early_delay,arc.delay,clock_slew_late.get(ck,clock_slew),clock_slew_early.get(ck,clock_slew)
            late_d *= cell_late_derate * (aocv.factor("cell", "late", 1) if aocv else 1.0); early_d *= cell_early_derate * (aocv.factor("cell", "early", 1) if aocv else 1.0)
            late=clock_late[ck]+late_d; early=clock_early[ck]+early_d
            if late>max_sources.get(q,-math.inf): max_sources[q]=late; c2q_pred_late[q]=ck; max_source_slews[q]=q_slew_late
            if early<min_sources.get(q,math.inf): min_sources[q]=early; c2q_pred_early[q]=ck; min_source_slews[q]=q_slew_early

    arrivals,min_arrivals,pred_late,pred_early,slew_late,slew_early,used_late,used_early=_propagate_from_sources(
        graph,order,max_sources,min_sources,netlist=netlist,library=library,source_slews_max=max_source_slews,source_slews_min=min_source_slews,loads=loads,use_tables=table_mode,derates=derates,aocv=aocv)

    for q,ck in c2q_pred_late.items():
        pred_late[q]=ck; cursor=ck
        while cursor in clock_pred_late and cursor not in pred_late: pred_late[cursor]=clock_pred_late[cursor]; cursor=clock_pred_late[cursor]
    for q,ck in c2q_pred_early.items():
        pred_early[q]=ck; cursor=ck
        while cursor in clock_pred_early and cursor not in pred_early: pred_early[cursor]=clock_pred_early[cursor]; cursor=clock_pred_early[cursor]

    required={n:math.inf for n in graph.nodes}; output_nodes=[]; output_slacks={}
    for port in netlist.ports.values():
        if port.direction != "output": continue
        node=port_node(port.name)
        if not math.isfinite(arrivals.get(node,-math.inf)): continue
        out_delay=float(output_delays.get(port.name,0.0))
        if out_delay<0: raise ValueError(f"output delay cannot be negative: {port.name}")
        required[node]=clock_period-out_delay-clock_uncertainty; output_nodes.append(node); output_slacks[node]=required[node]-arrivals[node]

    setup_results=[]; hold_results=[]; recovery_results=[]; removal_results=[]; pulse_results=[]; period_results=[]
    for cell in sequential_cells:
        for check in library.checks_for(cell.type):
            if check.data_pin not in cell.connections or check.clock_pin not in cell.connections: continue
            data_node=pin_node(cell.name,check.data_pin); clock_node=pin_node(cell.name,check.clock_pin); clock_report_nodes.add(clock_node)
            if check.kind=="setup":
                if not math.isfinite(arrivals.get(data_node,-math.inf)): continue
                capture=clock_early.get(clock_node,math.inf)
                if not math.isfinite(capture): raise ValueError(f"clock {clock_port!r} does not reach {cell.name}/{check.clock_pin}")
                constraint=check.evaluate(data_slew=slew_late.get(data_node,0.0),clock_slew=clock_slew_early.get(clock_node,0.0)) if table_mode else check.value
                launch_ck=_launch_clock_node(data_node,pred_late,c2q_pred_late); recovery=_crpr_value(launch_ck,clock_node,clock_pred_late,clock_pred_early,clock_late,clock_early) if crpr else 0.0
                req=capture+clock_period-constraint-clock_uncertainty+recovery; value=req-arrivals[data_node]; required[data_node]=min(required[data_node],req)
                setup_results.append(TimingCheckResult(cell.name,check.data_pin,check.clock_pin,"setup",arrivals[data_node],capture,req,value,constraint,recovery))
            elif check.kind=="hold":
                if not math.isfinite(min_arrivals.get(data_node,math.inf)): continue
                capture=clock_late.get(clock_node,-math.inf)
                if not math.isfinite(capture): raise ValueError(f"clock {clock_port!r} does not reach {cell.name}/{check.clock_pin}")
                constraint=check.evaluate(data_slew=slew_early.get(data_node,0.0),clock_slew=clock_slew_late.get(clock_node,0.0)) if table_mode else check.value
                launch_ck=_launch_clock_node(data_node,pred_early,c2q_pred_early); recovery=_crpr_value(launch_ck,clock_node,clock_pred_late,clock_pred_early,clock_late,clock_early) if crpr else 0.0
                req=capture+constraint+clock_uncertainty-recovery; value=min_arrivals[data_node]-req
                hold_results.append(TimingCheckResult(cell.name,check.data_pin,check.clock_pin,"hold",min_arrivals[data_node],capture,req,value,constraint,recovery))
            elif check.kind=="recovery":
                if not math.isfinite(arrivals.get(data_node,-math.inf)): continue
                capture=clock_early.get(clock_node,math.inf)
                if not math.isfinite(capture): raise ValueError(f"clock {clock_port!r} does not reach {cell.name}/{check.clock_pin}")
                constraint=check.evaluate(data_slew=slew_late.get(data_node,0.0),clock_slew=clock_slew_early.get(clock_node,0.0)) if table_mode else check.value
                req=capture+clock_period-constraint-clock_uncertainty; value=req-arrivals[data_node]
                recovery_results.append(TimingCheckResult(cell.name,check.data_pin,check.clock_pin,"recovery",arrivals[data_node],capture,req,value,constraint))
            elif check.kind=="removal":
                if not math.isfinite(min_arrivals.get(data_node,math.inf)): continue
                capture=clock_late.get(clock_node,-math.inf)
                if not math.isfinite(capture): raise ValueError(f"clock {clock_port!r} does not reach {cell.name}/{check.clock_pin}")
                constraint=check.evaluate(data_slew=slew_early.get(data_node,0.0),clock_slew=clock_slew_late.get(clock_node,0.0)) if table_mode else check.value
                req=capture+constraint+clock_uncertainty; value=min_arrivals[data_node]-req
                removal_results.append(TimingCheckResult(cell.name,check.data_pin,check.clock_pin,"removal",min_arrivals[data_node],capture,req,value,constraint))

    # Clock integrity checks from Liberty pin attributes. If no SDC waveform is
    # provided, use a conventional 50% duty-cycle clock for this lightweight STA.
    wave_rise, wave_fall = clock_waveform if clock_waveform is not None else (0.0, clock_period / 2.0)
    high_width = wave_fall - wave_rise
    low_width = clock_period - high_width
    for cell in sequential_cells:
        timing_cell = library.cells[cell.type]
        for pin, edges in timing_cell.min_pulse_width.items():
            if pin not in cell.connections: continue
            clock_node=pin_node(cell.name,pin); clock_report_nodes.add(clock_node)
            capture=clock_early.get(clock_node,math.inf)
            if not math.isfinite(capture): continue
            for edge, constraint in sorted(edges.items()):
                actual = high_width if edge == "high" else low_width
                slack_value = actual - constraint
                pulse_results.append(TimingCheckResult(cell.name,pin,pin,f"min_pulse_width_{edge}",actual,capture,constraint,slack_value,constraint))
        for pin, constraint in timing_cell.min_period.items():
            if pin not in cell.connections: continue
            clock_node=pin_node(cell.name,pin); clock_report_nodes.add(clock_node)
            capture=clock_early.get(clock_node,math.inf)
            if not math.isfinite(capture): continue
            period_results.append(TimingCheckResult(cell.name,pin,pin,"min_period",clock_period,capture,constraint,clock_period-constraint,constraint))

    for node in reversed(order):
        for edge in succ[node]:
            if math.isfinite(required[edge.dst]):
                delay=used_late.get(_edge_key(edge),edge.delay)
                required[node]=min(required[node],required[edge.dst]-delay)
    slack={n:required[n]-arrivals[n] for n in graph.nodes if math.isfinite(arrivals[n]) and math.isfinite(required[n])}
    setup_candidates=[(v,"output",n) for n,v in output_slacks.items()]+[(c.slack,"setup",c.endpoint) for c in setup_results]+[(c.slack,"recovery",c.endpoint) for c in recovery_results]+[(c.slack,c.kind,c.endpoint) for c in pulse_results+period_results]
    hold_candidates=[(c.slack,"hold",c.endpoint) for c in hold_results]+[(c.slack,"removal",c.endpoint) for c in removal_results]
    worst_setup=min((x[0] for x in setup_candidates),default=math.inf); worst_hold=min((x[0] for x in hold_candidates),default=math.inf); all_candidates=setup_candidates+hold_candidates
    if all_candidates:
        worst_slack,critical_check,critical_endpoint=min(all_candidates,key=lambda x:(x[0],x[1],x[2])); predecessor=pred_early if critical_check in {"hold","removal"} else (clock_pred_late if critical_check and critical_check.startswith("min_") else pred_late); critical_path=_path_to(critical_endpoint,predecessor)
    else: worst_slack=math.inf; critical_check=None; critical_endpoint=None; critical_path=[]

    path_rows=[]
    for node,value in output_slacks.items():
        path_rows.append({"kind":"output","endpoint":node,"slack":round(value,12),"arrival":round(arrivals[node],12),"required":round(required[node],12),"path":_path_to(node,pred_late)})
    for check in setup_results:
        path_rows.append({"kind":"setup","endpoint":check.endpoint,"cell":check.cell,"slack":round(check.slack,12),"arrival":round(check.data_arrival,12),"required":round(check.required,12),"path":_path_to(check.endpoint,pred_late),**({"crpr":round(check.crpr,12)} if check.crpr else {})})
    for check in hold_results:
        path_rows.append({"kind":"hold","endpoint":check.endpoint,"cell":check.cell,"slack":round(check.slack,12),"arrival":round(check.data_arrival,12),"required":round(check.required,12),"path":_path_to(check.endpoint,pred_early),**({"crpr":round(check.crpr,12)} if check.crpr else {})})
    for check in recovery_results:
        path_rows.append({"kind":"recovery","endpoint":check.endpoint,"cell":check.cell,"slack":round(check.slack,12),"arrival":round(check.data_arrival,12),"required":round(check.required,12),"path":_path_to(check.endpoint,pred_late)})
    for check in removal_results:
        path_rows.append({"kind":"removal","endpoint":check.endpoint,"cell":check.cell,"slack":round(check.slack,12),"arrival":round(check.data_arrival,12),"required":round(check.required,12),"path":_path_to(check.endpoint,pred_early)})
    for check in pulse_results + period_results:
        node=pin_node(check.cell,check.clock_pin)
        path_rows.append({"kind":check.kind,"endpoint":check.endpoint,"cell":check.cell,"slack":round(check.slack,12),"actual":round(check.data_arrival,12),"required":round(check.required,12),"path":_path_to(node,clock_pred_late)})
    path_rows.sort(key=lambda row:(row["slack"],row["kind"],row["endpoint"]))
    top_paths=tuple(path_rows[:max_paths]) if max_paths else ()

    clock_arrivals={node:{"early":round(clock_early[node],12),"late":round(clock_late[node],12),"early_slew":round(clock_slew_early.get(node,0.0),12),"late_slew":round(clock_slew_late.get(node,0.0),12)} for node in sorted(clock_report_nodes) if math.isfinite(clock_early.get(node,math.inf)) and math.isfinite(clock_late.get(node,-math.inf))}
    slews={node:{"early":round(slew_early[node],12),"late":round(slew_late[node],12)} for node in graph.nodes if math.isfinite(arrivals.get(node,-math.inf)) or math.isfinite(min_arrivals.get(node,math.inf))}
    return STAResult(
        clock_period=clock_period, arrivals=arrivals, required=required, slack=slack,
        worst_slack=worst_slack, critical_endpoint=critical_endpoint, critical_path=critical_path,
        endpoints=tuple(sorted(output_nodes)), min_arrivals=min_arrivals,
        setup_checks=tuple(sorted(setup_results,key=lambda c:(c.slack,c.cell,c.data_pin))),
        hold_checks=tuple(sorted(hold_results,key=lambda c:(c.slack,c.cell,c.data_pin))),
        recovery_checks=tuple(sorted(recovery_results,key=lambda c:(c.slack,c.cell,c.data_pin))),
        removal_checks=tuple(sorted(removal_results,key=lambda c:(c.slack,c.cell,c.data_pin))),
        pulse_width_checks=tuple(sorted(pulse_results,key=lambda c:(c.slack,c.cell,c.kind))),
        min_period_checks=tuple(sorted(period_results,key=lambda c:(c.slack,c.cell))),
        worst_setup_slack=worst_setup, worst_hold_slack=worst_hold, critical_check=critical_check,
        clock_arrivals=clock_arrivals, slews=slews, table_interpolation=table_mode,
        annotated_nets=len(net_delays or {}), top_paths=top_paths,
        crpr_enabled=bool(crpr), crpr_recovery_total=sum(c.crpr for c in setup_results + hold_results),
        aocv=aocv.to_dict() if aocv else {},
    )
