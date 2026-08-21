from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import ast
import itertools
import json
import random
import re

from .netlist import Netlist
from .dft import ScanCellSpec


@dataclass(frozen=True)
class LogicCellModel:
    outputs: dict[str, str]

    @classmethod
    def from_dict(cls, data: dict) -> "LogicCellModel":
        outputs = data.get("outputs", data)
        if not isinstance(outputs, dict) or not outputs:
            raise ValueError("logic cell model requires an outputs mapping")
        return cls({str(k): str(v) for k, v in outputs.items()})


@dataclass
class LogicLibrary:
    cells: dict[str, LogicCellModel]

    @classmethod
    def from_dict(cls, data: dict) -> "LogicLibrary":
        raw = data.get("cells", data)
        if not isinstance(raw, dict):
            raise ValueError("logic library must contain a cells mapping")
        return cls({str(name): LogicCellModel.from_dict(spec) for name, spec in raw.items()})

    @classmethod
    def from_json(cls, path: str | Path) -> "LogicLibrary":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def model_for(self, cell_type: str, inputs: tuple[str, ...], outputs: tuple[str, ...]) -> LogicCellModel:
        if cell_type in self.cells:
            return self.cells[cell_type]
        inferred = infer_primitive(cell_type, inputs, outputs)
        if inferred is None:
            raise ValueError(f"no Boolean model for cell type {cell_type}; provide --logic-lib")
        return inferred


@dataclass(frozen=True)
class StuckAtFault:
    net: str
    value: int

    @property
    def name(self) -> str:
        return f"{self.net}/SA{self.value}"

    def to_dict(self) -> dict:
        return {"net": self.net, "stuck_at": self.value, "name": self.name}


@dataclass(frozen=True)
class TransitionFault:
    net: str
    direction: str  # slow_to_rise | slow_to_fall

    def __post_init__(self) -> None:
        if self.direction not in {"slow_to_rise", "slow_to_fall"}:
            raise ValueError("transition fault direction must be slow_to_rise or slow_to_fall")

    @property
    def name(self) -> str:
        return f"{self.net}/{'STR' if self.direction == 'slow_to_rise' else 'STF'}"

    def to_dict(self) -> dict:
        return {"net": self.net, "direction": self.direction, "name": self.name}


@dataclass(frozen=True)
class BridgingFault:
    net_a: str
    net_b: str
    kind: str  # wired_and | wired_or

    def __post_init__(self) -> None:
        if self.net_a == self.net_b:
            raise ValueError("bridging fault requires two distinct nets")
        if self.kind not in {"wired_and", "wired_or"}:
            raise ValueError("bridging fault kind must be wired_and or wired_or")

    @property
    def name(self) -> str:
        op = "WAND" if self.kind == "wired_and" else "WOR"
        a, b = sorted((self.net_a, self.net_b))
        return f"{a}<->{b}/{op}"

    def to_dict(self) -> dict:
        return {"net_a": self.net_a, "net_b": self.net_b, "kind": self.kind, "name": self.name}


@dataclass
class TransitionATPGPattern:
    launch_inputs: dict[str, int]
    capture_inputs: dict[str, int]
    launch_scan_state: dict[str, int]
    capture_scan_state: dict[str, int]
    detects: list[str]
    expected_outputs: dict[str, int]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AdvancedATPGResult:
    fault_model: str
    total_faults: int
    detected_faults: int
    undetected_faults: list[object]
    patterns: list[object]
    controllable_points: int
    observable_points: int
    exhaustive: bool
    candidate_patterns: int

    @property
    def coverage_percent(self) -> float:
        return 100.0 if self.total_faults == 0 else 100.0 * self.detected_faults / self.total_faults

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-atpg-v2",
            "fault_model": self.fault_model,
            "total_faults": self.total_faults,
            "detected_faults": self.detected_faults,
            "coverage_percent": round(self.coverage_percent, 6),
            "undetected_faults": [x.to_dict() for x in self.undetected_faults],
            "patterns": [x.to_dict() if hasattr(x, "to_dict") else asdict(x) for x in self.patterns],
            "pattern_count": len(self.patterns),
            "candidate_patterns": self.candidate_patterns,
            "controllable_points": self.controllable_points,
            "observable_points": self.observable_points,
            "exhaustive": self.exhaustive,
        }


@dataclass
class ATPGPattern:
    inputs: dict[str, int]
    scan_state: dict[str, int]
    detects: list[str]
    expected_outputs: dict[str, int]

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ATPGResult:
    total_faults: int
    detected_faults: int
    undetected_faults: list[StuckAtFault]
    patterns: list[ATPGPattern]
    controllable_points: int
    observable_points: int
    exhaustive: bool
    candidate_patterns: int

    @property
    def coverage_percent(self) -> float:
        return 100.0 if self.total_faults == 0 else 100.0 * self.detected_faults / self.total_faults

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-atpg-v1",
            "fault_model": "single_stuck_at",
            "total_faults": self.total_faults,
            "detected_faults": self.detected_faults,
            "coverage_percent": round(self.coverage_percent, 6),
            "undetected_faults": [x.to_dict() for x in self.undetected_faults],
            "patterns": [x.to_dict() for x in self.patterns],
            "pattern_count": len(self.patterns),
            "candidate_patterns": self.candidate_patterns,
            "controllable_points": self.controllable_points,
            "observable_points": self.observable_points,
            "exhaustive": self.exhaustive,
        }


def _normalized_type(cell_type: str) -> str:
    name = cell_type.upper()
    # Common technology-library naming: sky130_fd_sc_hd__and2_1 -> AND2.
    tail = name.split("__")[-1]
    tail = re.sub(r"_[0-9]+$", "", tail)
    return tail


def infer_primitive(cell_type: str, inputs: tuple[str, ...], outputs: tuple[str, ...]) -> LogicCellModel | None:
    """Infer common one-output Boolean primitives from a cell type name.

    This intentionally covers generic/educational netlists. Production standard-cell
    libraries should provide an explicit logic-model JSON to avoid name heuristics.
    """
    if len(outputs) != 1 or not inputs:
        return None
    kind = _normalized_type(cell_type)
    out = outputs[0]
    ins = list(inputs)
    if kind.startswith(("INV", "NOT")) and len(ins) == 1:
        expr = f"~{ins[0]}"
    elif kind.startswith(("BUF", "CLKBUF")) and len(ins) == 1:
        expr = ins[0]
    elif kind.startswith("XNOR"):
        expr = "~(" + " ^ ".join(ins) + ")"
    elif kind.startswith("XOR"):
        expr = " ^ ".join(ins)
    elif kind.startswith("NAND"):
        expr = "~(" + " & ".join(ins) + ")"
    elif kind.startswith("AND"):
        expr = " & ".join(ins)
    elif kind.startswith("NOR"):
        expr = "~(" + " | ".join(ins) + ")"
    elif kind.startswith("OR"):
        expr = " | ".join(ins)
    else:
        return None
    return LogicCellModel({out: expr})


_ALLOWED_AST = (ast.Expression, ast.Name, ast.Constant, ast.UnaryOp, ast.Invert, ast.BinOp, ast.BitAnd, ast.BitOr, ast.BitXor, ast.Load)


def _eval_expr(expr: str, values: dict[str, int]) -> int:
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_AST):
            raise ValueError(f"unsupported Boolean expression node {type(node).__name__}: {expr}")
        if isinstance(node, ast.Constant) and node.value not in {0, 1, False, True}:
            raise ValueError(f"Boolean constants must be 0/1: {expr}")

    def walk(node: ast.AST) -> int:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise ValueError(f"Boolean expression references unknown pin {node.id}: {expr}")
            return int(bool(values[node.id]))
        if isinstance(node, ast.Constant):
            return int(bool(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
            return 1 - walk(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.BitAnd): return left & right
            if isinstance(node.op, ast.BitOr): return left | right
            if isinstance(node.op, ast.BitXor): return left ^ right
        raise ValueError(f"unsupported Boolean expression: {expr}")

    return walk(tree) & 1


def _cell_order(netlist: Netlist, cut_cells: set[str]) -> list[str]:
    drivers: dict[str, str] = {}
    for cell in netlist.cells.values():
        if cell.name in cut_cells:
            continue
        ct = netlist.cell_types[cell.type]
        for pin in ct.outputs:
            if pin in cell.connections:
                drivers[cell.connections[pin]] = cell.name
    deps: dict[str, set[str]] = {name: set() for name in netlist.cells if name not in cut_cells}
    for name in deps:
        cell = netlist.cells[name]
        ct = netlist.cell_types[cell.type]
        for pin in ct.inputs:
            net = cell.connections.get(pin)
            if net in drivers and drivers[net] != name:
                deps[name].add(drivers[net])
    order: list[str] = []
    ready = sorted(name for name, ds in deps.items() if not ds)
    while ready:
        name = ready.pop(0)
        order.append(name)
        for other in sorted(deps):
            if name in deps[other]:
                deps[other].remove(name)
                if not deps[other] and other not in order and other not in ready:
                    ready.append(other); ready.sort()
    if len(order) != len(deps):
        remaining = sorted(set(deps) - set(order))
        raise ValueError(f"ATPG requires acyclic combinational logic; cycle/unmodeled sequential logic near: {', '.join(remaining[:5])}")
    return order


def _scan_cut(netlist: Netlist, scan_spec: ScanCellSpec | None) -> tuple[set[str], dict[str, str], dict[str, str]]:
    cut_cells: set[str] = set()
    pseudo_inputs: dict[str, str] = {}
    pseudo_outputs: dict[str, str] = {}
    if scan_spec is None:
        return cut_cells, pseudo_inputs, pseudo_outputs
    for cell in netlist.cells.values():
        if cell.type != scan_spec.scan_type:
            continue
        cut_cells.add(cell.name)
        if scan_spec.scan_out_pin in cell.connections:
            pseudo_inputs[f"scanstate:{cell.name}"] = cell.connections[scan_spec.scan_out_pin]
        if scan_spec.data_pin in cell.connections:
            pseudo_outputs[f"scancapture:{cell.name}"] = cell.connections[scan_spec.data_pin]
    return cut_cells, pseudo_inputs, pseudo_outputs


def _simulate_state(
    netlist: Netlist,
    logic: LogicLibrary,
    order: list[str],
    pattern: dict[str, int],
    pseudo_inputs: dict[str, str],
    pseudo_outputs: dict[str, str],
    *,
    fault: StuckAtFault | None = None,
    transition_fault: TransitionFault | None = None,
    launch_values: dict[str, int] | None = None,
    bridge_fault: BridgingFault | None = None,
    reference_values: dict[str, int] | None = None,
) -> tuple[dict[str, int], dict[str, int]]:
    values: dict[str, int] = {}
    stuck_net = fault.net if fault else None
    stuck_value = fault.value if fault else None

    def drive(net: str, value: int) -> None:
        resolved = int(bool(value))
        if net == stuck_net:
            resolved = int(stuck_value)
        if transition_fault is not None and net == transition_fault.net and launch_values is not None:
            previous = launch_values.get(net)
            if previous == 0 and resolved == 1 and transition_fault.direction == "slow_to_rise":
                resolved = 0
            elif previous == 1 and resolved == 0 and transition_fault.direction == "slow_to_fall":
                resolved = 1
        if bridge_fault is not None and reference_values is not None and net in {bridge_fault.net_a, bridge_fault.net_b}:
            a = int(bool(reference_values.get(bridge_fault.net_a, 0)))
            b = int(bool(reference_values.get(bridge_fault.net_b, 0)))
            resolved = (a & b) if bridge_fault.kind == "wired_and" else (a | b)
        values[net] = resolved

    for port in netlist.ports.values():
        if port.direction == "input":
            drive(port.net, pattern.get(port.name, 0))
    for name, net in pseudo_inputs.items():
        drive(net, pattern.get(name, 0))

    for cell_name in order:
        cell = netlist.cells[cell_name]
        ct = netlist.cell_types[cell.type]
        model = logic.model_for(cell.type, ct.inputs, ct.outputs)
        pin_values: dict[str, int] = {}
        for pin in ct.inputs:
            net = cell.connections.get(pin)
            if net is None:
                pin_values[pin] = 0
            elif net not in values:
                raise ValueError(f"ATPG cannot resolve {cell_name}/{pin} on net {net}")
            else:
                pin_values[pin] = values[net]
        for pin, expr in model.outputs.items():
            if pin not in cell.connections:
                continue
            drive(cell.connections[pin], _eval_expr(expr, pin_values))

    outputs: dict[str, int] = {}
    for port in netlist.ports.values():
        if port.direction == "output":
            outputs[port.name] = values.get(port.net, 0)
    for name, net in pseudo_outputs.items():
        outputs[name] = values.get(net, 0)
    return outputs, values


def _simulate(
    netlist: Netlist,
    logic: LogicLibrary,
    order: list[str],
    pattern: dict[str, int],
    pseudo_inputs: dict[str, str],
    pseudo_outputs: dict[str, str],
    *,
    fault: StuckAtFault | None = None,
) -> dict[str, int]:
    outputs, _ = _simulate_state(
        netlist, logic, order, pattern, pseudo_inputs, pseudo_outputs, fault=fault
    )
    return outputs


def _pattern_stream(names: list[str], *, max_exhaustive_inputs: int, max_patterns: int, seed: int):
    exhaustive = len(names) <= max_exhaustive_inputs and (1 << len(names)) <= max_patterns
    if exhaustive:
        for bits in itertools.product((0, 1), repeat=len(names)):
            yield dict(zip(names, bits)), True
        return
    rng = random.Random(seed)
    seen: set[tuple[int, ...]] = set()
    # Deterministic corner cases first.
    corners = [tuple(0 for _ in names), tuple(1 for _ in names)]
    for bits in corners:
        if bits not in seen:
            seen.add(bits); yield dict(zip(names, bits)), False
    while len(seen) < max_patterns:
        bits = tuple(rng.getrandbits(1) for _ in names)
        if bits in seen:
            continue
        seen.add(bits)
        yield dict(zip(names, bits)), False


def generate_stuck_at_tests(
    netlist: Netlist,
    *,
    logic_library: LogicLibrary | None = None,
    scan_spec: ScanCellSpec | None = None,
    max_exhaustive_inputs: int = 12,
    max_patterns: int = 4096,
    seed: int = 1,
    include_port_nets: bool = True,
    exclude_inputs: set[str] | None = None,
) -> ATPGResult:
    """Generate compact single stuck-at patterns using deterministic fault simulation.

    The engine is intentionally technology-independent. For scan-inserted netlists,
    scan-cell Q pins are treated as controllable pseudo-inputs and D pins as
    observable capture points, approximating a full-scan combinational ATPG model.
    """
    if max_exhaustive_inputs < 0 or max_patterns < 1:
        raise ValueError("invalid ATPG pattern limits")
    logic = logic_library or LogicLibrary({})
    cut_cells, pseudo_inputs, pseudo_outputs = _scan_cut(netlist, scan_spec)
    order = _cell_order(netlist, cut_cells)

    exclude_inputs = set(exclude_inputs or ())
    primary_inputs = sorted(p.name for p in netlist.ports.values() if p.direction == "input" and p.name not in exclude_inputs)
    # Scan controls/clocks are not functional controllability points in a capture pattern.
    if scan_spec is not None:
        primary_inputs = [x for x in primary_inputs if x not in {scan_spec.scan_enable_port_name, *scan_spec.scan_input_port_names}]
    control_names = primary_inputs + sorted(pseudo_inputs)

    observable_nets = {p.net for p in netlist.ports.values() if p.direction == "output"} | set(pseudo_outputs.values())
    driven_nets = set()
    for cell in netlist.cells.values():
        if cell.name in cut_cells:
            continue
        ct = netlist.cell_types[cell.type]
        for pin in ct.outputs:
            if pin in cell.connections:
                driven_nets.add(cell.connections[pin])
    if include_port_nets:
        driven_nets.update(p.net for p in netlist.ports.values() if p.direction == "input")
        driven_nets.update(pseudo_inputs.values())
    fault_nets = sorted(driven_nets | observable_nets)
    faults = [StuckAtFault(net, sa) for net in fault_nets for sa in (0, 1)]

    undetected = {f.name: f for f in faults}
    chosen: list[ATPGPattern] = []
    candidate_count = 0
    exhaustive_flag = len(control_names) <= max_exhaustive_inputs and (1 << len(control_names)) <= max_patterns

    for pattern, _ in _pattern_stream(control_names, max_exhaustive_inputs=max_exhaustive_inputs, max_patterns=max_patterns, seed=seed):
        candidate_count += 1
        good = _simulate(netlist, logic, order, pattern, pseudo_inputs, pseudo_outputs)
        newly: list[str] = []
        for name, fault in list(undetected.items()):
            faulty = _simulate(netlist, logic, order, pattern, pseudo_inputs, pseudo_outputs, fault=fault)
            if faulty != good:
                newly.append(name)
        if newly:
            for name in newly:
                undetected.pop(name, None)
            chosen.append(ATPGPattern(
                inputs={k: pattern[k] for k in primary_inputs if k in pattern},
                scan_state={k.split(":", 1)[1]: pattern[k] for k in sorted(pseudo_inputs)},
                detects=sorted(newly),
                expected_outputs=good,
            ))
        if not undetected:
            break

    return ATPGResult(
        total_faults=len(faults),
        detected_faults=len(faults) - len(undetected),
        undetected_faults=[undetected[k] for k in sorted(undetected)],
        patterns=chosen,
        controllable_points=len(control_names),
        observable_points=len([p for p in netlist.ports.values() if p.direction == "output"]) + len(pseudo_outputs),
        exhaustive=exhaustive_flag,
        candidate_patterns=candidate_count,
    )



def _atpg_context(
    netlist: Netlist,
    scan_spec: ScanCellSpec | None,
    exclude_inputs: set[str] | None,
):
    cut_cells, pseudo_inputs, pseudo_outputs = _scan_cut(netlist, scan_spec)
    order = _cell_order(netlist, cut_cells)
    exclude_inputs = set(exclude_inputs or ())
    primary_inputs = sorted(
        p.name for p in netlist.ports.values()
        if p.direction == "input" and p.name not in exclude_inputs
    )
    if scan_spec is not None:
        primary_inputs = [
            x for x in primary_inputs
            if x not in {scan_spec.scan_enable_port_name, *scan_spec.scan_input_port_names}
        ]
    control_names = primary_inputs + sorted(pseudo_inputs)
    observable_nets = {p.net for p in netlist.ports.values() if p.direction == "output"} | set(pseudo_outputs.values())
    driven_nets = set()
    for cell in netlist.cells.values():
        if cell.name in cut_cells:
            continue
        ct = netlist.cell_types[cell.type]
        for pin in ct.outputs:
            if pin in cell.connections:
                driven_nets.add(cell.connections[pin])
    driven_nets.update(p.net for p in netlist.ports.values() if p.direction == "input")
    driven_nets.update(pseudo_inputs.values())
    fault_nets = sorted(driven_nets | observable_nets)
    observable_points = len([p for p in netlist.ports.values() if p.direction == "output"]) + len(pseudo_outputs)
    return order, pseudo_inputs, pseudo_outputs, primary_inputs, control_names, fault_nets, observable_points


def _transition_pair_stream(names: list[str], *, max_exhaustive_inputs: int, max_patterns: int, seed: int):
    states = 1 << len(names)
    exhaustive = len(names) <= max_exhaustive_inputs and states * states <= max_patterns
    if exhaustive:
        all_states = [dict(zip(names, bits)) for bits in itertools.product((0, 1), repeat=len(names))]
        for launch in all_states:
            for capture in all_states:
                if launch != capture:
                    yield launch, capture, True
        return
    rng = random.Random(seed)
    seen: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()
    # High-value global transition corners first.
    corners = [
        (tuple(0 for _ in names), tuple(1 for _ in names)),
        (tuple(1 for _ in names), tuple(0 for _ in names)),
    ]
    for launch_bits, capture_bits in corners:
        if launch_bits != capture_bits:
            seen.add((launch_bits, capture_bits))
            yield dict(zip(names, launch_bits)), dict(zip(names, capture_bits)), False
    finite_pairs = states * max(0, states - 1)
    target = min(max_patterns, finite_pairs)
    while len(seen) < target:
        launch_bits = tuple(rng.getrandbits(1) for _ in names)
        capture_bits = tuple(rng.getrandbits(1) for _ in names)
        if launch_bits == capture_bits or (launch_bits, capture_bits) in seen:
            continue
        seen.add((launch_bits, capture_bits))
        yield dict(zip(names, launch_bits)), dict(zip(names, capture_bits)), False


def generate_transition_tests(
    netlist: Netlist,
    *,
    logic_library: LogicLibrary | None = None,
    scan_spec: ScanCellSpec | None = None,
    max_exhaustive_inputs: int = 5,
    max_patterns: int = 4096,
    seed: int = 1,
    exclude_inputs: set[str] | None = None,
) -> AdvancedATPGResult:
    """Generate two-vector slow-to-rise/slow-to-fall transition-fault tests.

    The capture simulator models a transition fault as the target net retaining
    its launch value for the faulty edge.  This is a deterministic educational
    delay-fault model; at-speed clock generation and tester timing are outside
    this internal engine.
    """
    if max_exhaustive_inputs < 0 or max_patterns < 1:
        raise ValueError("invalid ATPG pattern limits")
    logic = logic_library or LogicLibrary({})
    order, pseudo_inputs, pseudo_outputs, primary_inputs, control_names, fault_nets, observable_points = _atpg_context(
        netlist, scan_spec, exclude_inputs
    )
    faults = [TransitionFault(net, direction) for net in fault_nets for direction in ("slow_to_rise", "slow_to_fall")]
    undetected = {f.name: f for f in faults}
    chosen: list[TransitionATPGPattern] = []
    candidate_count = 0
    states = 1 << len(control_names)
    exhaustive = len(control_names) <= max_exhaustive_inputs and states * states <= max_patterns

    for launch, capture, _ in _transition_pair_stream(
        control_names, max_exhaustive_inputs=max_exhaustive_inputs, max_patterns=max_patterns, seed=seed
    ):
        candidate_count += 1
        _, launch_values = _simulate_state(netlist, logic, order, launch, pseudo_inputs, pseudo_outputs)
        good, capture_values = _simulate_state(netlist, logic, order, capture, pseudo_inputs, pseudo_outputs)
        newly: list[str] = []
        for name, fault in list(undetected.items()):
            before = launch_values.get(fault.net)
            after = capture_values.get(fault.net)
            excited = (before == 0 and after == 1 and fault.direction == "slow_to_rise") or (
                before == 1 and after == 0 and fault.direction == "slow_to_fall"
            )
            if not excited:
                continue
            faulty, _ = _simulate_state(
                netlist, logic, order, capture, pseudo_inputs, pseudo_outputs,
                transition_fault=fault, launch_values=launch_values,
            )
            if faulty != good:
                newly.append(name)
        if newly:
            for name in newly:
                undetected.pop(name, None)
            chosen.append(TransitionATPGPattern(
                launch_inputs={k: launch[k] for k in primary_inputs if k in launch},
                capture_inputs={k: capture[k] for k in primary_inputs if k in capture},
                launch_scan_state={k.split(":", 1)[1]: launch[k] for k in sorted(pseudo_inputs)},
                capture_scan_state={k.split(":", 1)[1]: capture[k] for k in sorted(pseudo_inputs)},
                detects=sorted(newly),
                expected_outputs=good,
            ))
        if not undetected:
            break

    return AdvancedATPGResult(
        fault_model="transition",
        total_faults=len(faults),
        detected_faults=len(faults) - len(undetected),
        undetected_faults=[undetected[k] for k in sorted(undetected)],
        patterns=chosen,
        controllable_points=len(control_names),
        observable_points=observable_points,
        exhaustive=exhaustive,
        candidate_patterns=candidate_count,
    )


def generate_bridging_tests(
    netlist: Netlist,
    *,
    logic_library: LogicLibrary | None = None,
    scan_spec: ScanCellSpec | None = None,
    bridge_pairs: list[tuple[str, str]] | None = None,
    max_bridge_pairs: int = 256,
    max_exhaustive_inputs: int = 12,
    max_patterns: int = 4096,
    seed: int = 1,
    exclude_inputs: set[str] | None = None,
) -> AdvancedATPGResult:
    """Generate wired-AND/wired-OR bridging-fault tests.

    When no explicit bridge pairs are supplied, the engine enumerates
    lexicographically ordered net pairs up to ``max_bridge_pairs``.  Layout-aware
    coupling/proximity should be used to provide realistic pairs for production.
    """
    if max_bridge_pairs < 1:
        raise ValueError("max_bridge_pairs must be >= 1")
    logic = logic_library or LogicLibrary({})
    order, pseudo_inputs, pseudo_outputs, primary_inputs, control_names, fault_nets, observable_points = _atpg_context(
        netlist, scan_spec, exclude_inputs
    )
    if bridge_pairs is None:
        pairs = list(itertools.islice(itertools.combinations(fault_nets, 2), max_bridge_pairs))
    else:
        pairs = []
        valid = set(fault_nets)
        for a, b in bridge_pairs:
            if a == b:
                raise ValueError("bridge pair requires distinct nets")
            if a not in valid or b not in valid:
                raise ValueError(f"unknown bridge net pair: {a}, {b}")
            pair = tuple(sorted((a, b)))
            if pair not in pairs:
                pairs.append(pair)
        pairs = pairs[:max_bridge_pairs]
    faults = [BridgingFault(a, b, kind) for a, b in pairs for kind in ("wired_and", "wired_or")]
    undetected = {f.name: f for f in faults}
    chosen: list[ATPGPattern] = []
    candidate_count = 0
    exhaustive_flag = len(control_names) <= max_exhaustive_inputs and (1 << len(control_names)) <= max_patterns

    for pattern, _ in _pattern_stream(control_names, max_exhaustive_inputs=max_exhaustive_inputs, max_patterns=max_patterns, seed=seed):
        candidate_count += 1
        good, good_values = _simulate_state(netlist, logic, order, pattern, pseudo_inputs, pseudo_outputs)
        newly: list[str] = []
        for name, fault in list(undetected.items()):
            # A wired bridge has no logical effect when both nodes already agree.
            if good_values.get(fault.net_a) == good_values.get(fault.net_b):
                continue
            faulty, _ = _simulate_state(
                netlist, logic, order, pattern, pseudo_inputs, pseudo_outputs,
                bridge_fault=fault, reference_values=good_values,
            )
            if faulty != good:
                newly.append(name)
        if newly:
            for name in newly:
                undetected.pop(name, None)
            chosen.append(ATPGPattern(
                inputs={k: pattern[k] for k in primary_inputs if k in pattern},
                scan_state={k.split(":", 1)[1]: pattern[k] for k in sorted(pseudo_inputs)},
                detects=sorted(newly),
                expected_outputs=good,
            ))
        if not undetected:
            break

    return AdvancedATPGResult(
        fault_model="bridging",
        total_faults=len(faults),
        detected_faults=len(faults) - len(undetected),
        undetected_faults=[undetected[k] for k in sorted(undetected)],
        patterns=chosen,
        controllable_points=len(control_names),
        observable_points=observable_points,
        exhaustive=exhaustive_flag,
        candidate_patterns=candidate_count,
    )


@dataclass(frozen=True)
class PathDelayFault:
    path: tuple[str, ...]
    direction: str  # rise | fall at path source

    def __post_init__(self) -> None:
        if len(self.path) < 2:
            raise ValueError("path-delay fault requires at least two ordered nets")
        if self.direction not in {"rise", "fall"}:
            raise ValueError("path-delay direction must be rise or fall")

    @property
    def name(self) -> str:
        return f"{'->'.join(self.path)}/PD{'R' if self.direction == 'rise' else 'F'}"

    def to_dict(self) -> dict:
        return {"path": list(self.path), "direction": self.direction, "name": self.name}


def generate_path_delay_tests(
    netlist: Netlist,
    paths: list[list[str] | tuple[str, ...]],
    *,
    logic_library: LogicLibrary | None = None,
    scan_spec: ScanCellSpec | None = None,
    max_exhaustive_inputs: int = 5,
    max_patterns: int = 4096,
    seed: int = 1,
    exclude_inputs: set[str] | None = None,
) -> AdvancedATPGResult:
    """Generate two-vector sensitization tests for explicitly supplied net paths.

    A candidate is accepted when the source has the requested transition, every
    net on the ordered path toggles, and a one-cycle transition fault injected at
    every path net propagates to an observable point.  This is a deterministic
    path-sensitization model for early DFT work; it does not model tester timing,
    launch-on-capture hazards, or path-delay defect size distributions.
    """
    if not paths:
        raise ValueError("at least one path must be supplied for path-delay ATPG")
    logic = logic_library or LogicLibrary({})
    order, pseudo_inputs, pseudo_outputs, primary_inputs, control_names, fault_nets, observable_points = _atpg_context(
        netlist, scan_spec, exclude_inputs
    )
    valid = set(fault_nets)
    faults: list[PathDelayFault] = []
    for raw in paths:
        path = tuple(str(x) for x in raw)
        unknown = [x for x in path if x not in valid]
        if unknown:
            raise ValueError(f"unknown path net(s): {', '.join(unknown)}")
        faults.extend([PathDelayFault(path, "rise"), PathDelayFault(path, "fall")])
    undetected = {f.name: f for f in faults}
    chosen: list[TransitionATPGPattern] = []
    candidate_count = 0
    states = 1 << len(control_names)
    exhaustive = len(control_names) <= max_exhaustive_inputs and states * states <= max_patterns

    for launch, capture, _ in _transition_pair_stream(
        control_names, max_exhaustive_inputs=max_exhaustive_inputs, max_patterns=max_patterns, seed=seed
    ):
        candidate_count += 1
        _, launch_values = _simulate_state(netlist, logic, order, launch, pseudo_inputs, pseudo_outputs)
        good, capture_values = _simulate_state(netlist, logic, order, capture, pseudo_inputs, pseudo_outputs)
        newly: list[str] = []
        for name, fault in list(undetected.items()):
            source_before = launch_values.get(fault.path[0])
            source_after = capture_values.get(fault.path[0])
            source_excited = (source_before, source_after) == ((0, 1) if fault.direction == "rise" else (1, 0))
            if not source_excited:
                continue
            # Require each path node to toggle. Polarity may invert through the path.
            if any(launch_values.get(net) == capture_values.get(net) for net in fault.path):
                continue
            sensitized = True
            for net in fault.path:
                before, after = launch_values.get(net), capture_values.get(net)
                direction = "slow_to_rise" if (before, after) == (0, 1) else "slow_to_fall"
                faulty, _ = _simulate_state(
                    netlist, logic, order, capture, pseudo_inputs, pseudo_outputs,
                    transition_fault=TransitionFault(net, direction), launch_values=launch_values,
                )
                if faulty == good:
                    sensitized = False
                    break
            if sensitized:
                newly.append(name)
        if newly:
            for name in newly:
                undetected.pop(name, None)
            chosen.append(TransitionATPGPattern(
                launch_inputs={k: launch[k] for k in primary_inputs if k in launch},
                capture_inputs={k: capture[k] for k in primary_inputs if k in capture},
                launch_scan_state={k.split(":", 1)[1]: launch[k] for k in sorted(pseudo_inputs)},
                capture_scan_state={k.split(":", 1)[1]: capture[k] for k in sorted(pseudo_inputs)},
                detects=sorted(newly),
                expected_outputs=good,
            ))
        if not undetected:
            break
    return AdvancedATPGResult(
        fault_model="path_delay",
        total_faults=len(faults), detected_faults=len(faults)-len(undetected),
        undetected_faults=[undetected[k] for k in sorted(undetected)], patterns=chosen,
        controllable_points=len(control_names), observable_points=observable_points,
        exhaustive=exhaustive, candidate_patterns=candidate_count,
    )
