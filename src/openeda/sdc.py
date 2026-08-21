from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_GET_RE = re.compile(r"\[\s*get_(ports|clocks|pins)\s+(?:\{([^}]*)\}|([^\]]+))\s*\]")


@dataclass(frozen=True)
class SDCObjectSet:
    kind: str
    names: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.kind not in {"ports", "clocks", "pins"}:
            raise ValueError(f"unsupported SDC object kind: {self.kind}")

    def to_dict(self) -> dict:
        return {"kind": self.kind, "names": list(self.names)}


@dataclass
class ClockConstraint:
    name: str
    period: float
    target: str | None = None
    target_kind: str = "ports"
    generated: bool = False
    source: str | None = None
    source_kind: str | None = None
    divide_by: float = 1.0
    multiply_by: float = 1.0
    waveform: tuple[float, float] | None = None
    edges: tuple[int, ...] = ()
    edge_shifts: tuple[float, ...] = ()
    inverted: bool = False
    phase_offset: float = 0.0

    def __post_init__(self) -> None:
        if self.period <= 0:
            raise ValueError("clock period must be > 0")
        if self.target_kind not in {"ports", "pins"}:
            raise ValueError(f"clock target must be ports or pins, got {self.target_kind}")
        if self.divide_by <= 0 or self.multiply_by <= 0:
            raise ValueError("generated-clock divide/multiply ratios must be > 0")
        if self.edges:
            if len(self.edges) != 3 or any(edge < 1 for edge in self.edges) or tuple(sorted(self.edges)) != self.edges:
                raise ValueError("generated-clock -edges requires three strictly increasing positive edge numbers")
            if self.edge_shifts and len(self.edge_shifts) != len(self.edges):
                raise ValueError("generated-clock -edge_shift must contain one value per generated edge")
            if self.divide_by != 1.0 or self.multiply_by != 1.0:
                raise ValueError("generated-clock -edges cannot be combined with divide/multiply ratios")
            if self.inverted:
                raise ValueError("generated-clock -invert cannot be combined with explicit -edges")
        if self.edge_shifts and not self.edges:
            raise ValueError("generated-clock -edge_shift requires -edges")
        if self.waveform is not None:
            rise, fall = self.waveform
            if rise < 0 or fall <= rise or fall > self.period:
                raise ValueError("clock waveform must satisfy 0 <= rise < fall <= period")

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "period": self.period,
            "target": self.target,
            "target_kind": self.target_kind,
            "generated": self.generated,
            **({"source": self.source, "source_kind": self.source_kind} if self.generated else {}),
            **({"divide_by": self.divide_by} if self.generated and self.divide_by != 1.0 else {}),
            **({"multiply_by": self.multiply_by} if self.generated and self.multiply_by != 1.0 else {}),
            **({"edges": list(self.edges)} if self.generated and self.edges else {}),
            **({"edge_shifts": list(self.edge_shifts)} if self.generated and self.edge_shifts else {}),
            **({"inverted": True} if self.generated and self.inverted else {}),
            **({"phase_offset": self.phase_offset} if self.generated and self.phase_offset else {}),
            **({"waveform": list(self.waveform)} if self.waveform is not None else {}),
        }


@dataclass(frozen=True)
class PathException:
    kind: str  # false_path, multicycle
    from_objects: SDCObjectSet | None = None
    to_objects: SDCObjectSet | None = None
    cycles: int | None = None
    check: str = "both"  # setup, hold, both

    def __post_init__(self) -> None:
        if self.kind not in {"false_path", "multicycle"}:
            raise ValueError(f"unsupported path exception kind: {self.kind}")
        if self.check not in {"setup", "hold", "both"}:
            raise ValueError(f"unsupported path-exception check: {self.check}")
        if self.kind == "multicycle" and (self.cycles is None or self.cycles < 0):
            raise ValueError("multicycle path requires a non-negative cycle count")

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "check": self.check,
            **({"cycles": self.cycles} if self.cycles is not None else {}),
            **({"from": self.from_objects.to_dict()} if self.from_objects else {}),
            **({"to": self.to_objects.to_dict()} if self.to_objects else {}),
        }


@dataclass(frozen=True)
class ClockGroupConstraint:
    relationship: str  # asynchronous, logically_exclusive, physically_exclusive
    groups: tuple[tuple[str, ...], ...]

    def __post_init__(self) -> None:
        if self.relationship not in {"asynchronous", "logically_exclusive", "physically_exclusive"}:
            raise ValueError(f"unsupported clock-group relationship: {self.relationship}")
        if len(self.groups) < 2:
            raise ValueError("set_clock_groups requires at least two groups")

    def to_dict(self) -> dict:
        return {"relationship": self.relationship, "groups": [list(g) for g in self.groups]}


@dataclass
class TimingDerates:
    cell_early: float = 1.0
    cell_late: float = 1.0
    net_early: float = 1.0
    net_late: float = 1.0

    def validate(self) -> None:
        for name, value in self.to_dict().items():
            if value <= 0:
                raise ValueError(f"timing derate {name} must be > 0")

    def to_dict(self) -> dict:
        return {
            "cell_early": self.cell_early,
            "cell_late": self.cell_late,
            "net_early": self.net_early,
            "net_late": self.net_late,
        }


@dataclass
class SDCConstraints:
    # Backward-compatible primary-clock fields.
    clock_name: str | None = None
    clock_period: float | None = None
    clock_port: str | None = None
    input_delays: dict[str, float] = field(default_factory=dict)
    output_delays: dict[str, float] = field(default_factory=dict)
    clock_uncertainty: float = 0.0

    # Advanced constraint model.
    clocks: dict[str, ClockConstraint] = field(default_factory=dict)
    input_delay_clocks: dict[str, str] = field(default_factory=dict)
    output_delay_clocks: dict[str, str] = field(default_factory=dict)
    clock_uncertainties: dict[str, float] = field(default_factory=dict)
    path_exceptions: list[PathException] = field(default_factory=list)
    clock_groups: list[ClockGroupConstraint] = field(default_factory=list)
    derates: TimingDerates = field(default_factory=TimingDerates)
    # Canonical keys use ``port:<name>`` or ``pin:<instance>/<pin>``.
    case_analysis: dict[str, int] = field(default_factory=dict)

    @property
    def advanced(self) -> bool:
        return (
            len(self.clocks) > 1
            or any(c.generated for c in self.clocks.values())
            or bool(self.path_exceptions)
            or bool(self.clock_groups)
            or self.derates.to_dict() != TimingDerates().to_dict()
        )

    def clock_uncertainty_for(self, clock: str) -> float:
        if self.clock_uncertainties:
            return self.clock_uncertainties.get(clock, 0.0)
        return self.clock_uncertainty

    def clocks_as_dict(self) -> dict[str, dict]:
        return {name: clock.to_dict() for name, clock in sorted(self.clocks.items())}

    def to_dict(self) -> dict:
        return {
            "clock_name": self.clock_name,
            "clock_period": self.clock_period,
            "clock_port": self.clock_port,
            "input_delays": dict(sorted(self.input_delays.items())),
            "output_delays": dict(sorted(self.output_delays.items())),
            "clock_uncertainty": self.clock_uncertainty,
            "clocks": self.clocks_as_dict(),
            "input_delay_clocks": dict(sorted(self.input_delay_clocks.items())),
            "output_delay_clocks": dict(sorted(self.output_delay_clocks.items())),
            "clock_uncertainties": dict(sorted(self.clock_uncertainties.items())),
            "path_exceptions": [x.to_dict() for x in self.path_exceptions],
            "clock_groups": [x.to_dict() for x in self.clock_groups],
            "derates": self.derates.to_dict(),
            "case_analysis": dict(sorted(self.case_analysis.items())),
            "advanced": self.advanced,
        }

    def is_clock_pair_cut(self, launch: str, capture: str) -> bool:
        if launch == capture:
            return False
        for relation in self.clock_groups:
            memberships = [i for i, group in enumerate(relation.groups) if launch in group or capture in group]
            launch_groups = {i for i, group in enumerate(relation.groups) if launch in group}
            capture_groups = {i for i, group in enumerate(relation.groups) if capture in group}
            if launch_groups and capture_groups and launch_groups.isdisjoint(capture_groups):
                return True
        return False

    def _object_match(self, selector: SDCObjectSet | None, *, clock: str, node: str | None) -> bool:
        if selector is None:
            return True
        if selector.kind == "clocks":
            return clock in selector.names
        if node is None:
            return False
        if selector.kind == "ports":
            return node.startswith("port:") and node[5:] in selector.names
        if selector.kind == "pins":
            return node.startswith("pin:") and node[4:] in selector.names
        return False

    def is_false_path(self, *, launch_clock: str, capture_clock: str, startpoint: str | None, endpoint: str | None, check: str) -> bool:
        if self.is_clock_pair_cut(launch_clock, capture_clock):
            return True
        for exc in self.path_exceptions:
            if exc.kind != "false_path" or exc.check not in {"both", check}:
                continue
            if self._object_match(exc.from_objects, clock=launch_clock, node=startpoint) and self._object_match(exc.to_objects, clock=capture_clock, node=endpoint):
                return True
        return False

    def multicycle(self, *, launch_clock: str, capture_clock: str, startpoint: str | None, endpoint: str | None, check: str) -> int:
        # Setup default is one capture cycle; hold default is the same-edge check (zero shift).
        default = 1 if check == "setup" else 0
        value = default
        for exc in self.path_exceptions:
            if exc.kind != "multicycle" or exc.check not in {"both", check}:
                continue
            if self._object_match(exc.from_objects, clock=launch_clock, node=startpoint) and self._object_match(exc.to_objects, clock=capture_clock, node=endpoint):
                value = int(exc.cycles if exc.cycles is not None else default)
        return value


def _objects(text: str) -> list[SDCObjectSet]:
    result: list[SDCObjectSet] = []
    for match in _GET_RE.finditer(text):
        payload = (match.group(2) or match.group(3) or "").strip()
        names = tuple(x for x in payload.split() if x)
        if names:
            result.append(SDCObjectSet(match.group(1), names))
    return result


def _first_object(text: str) -> SDCObjectSet:
    objects = _objects(text)
    if not objects:
        raise ValueError(f"expected [get_ports ...], [get_pins ...], or [get_clocks ...]: {text}")
    return objects[0]


def _option_object(line: str, option: str) -> SDCObjectSet | None:
    match = re.search(rf"(?:^|\s)-{re.escape(option)}\s+(\[\s*get_(?:ports|clocks|pins)\s+(?:\{{[^}}]*\}}|[^\]]+)\s*\])", line)
    return _first_object(match.group(1)) if match else None


def _clock_option(line: str) -> str | None:
    match = re.search(r"(?:^|\s)-clock\s+([^\s\[]+)", line)
    return match.group(1) if match else None


def _set_primary_compat(constraints: SDCConstraints, clock: ClockConstraint) -> None:
    if constraints.clock_period is not None:
        return
    constraints.clock_period = clock.period
    constraints.clock_name = clock.name
    constraints.clock_port = clock.target if clock.target_kind == "ports" else None


def _source_edge_time(clock: ClockConstraint, edge_number: int) -> float:
    waveform = clock.waveform or (0.0, clock.period / 2.0)
    rise, fall = waveform
    if edge_number % 2:
        return rise + ((edge_number - 1) // 2) * clock.period
    return fall + ((edge_number - 2) // 2) * clock.period


def _resolve_generated_periods(constraints: SDCConstraints, unresolved: list[tuple[ClockConstraint, str | None, str | None]]) -> None:
    # Resolve iteratively so generated clocks may derive from another generated clock.
    pending = list(unresolved)
    for _ in range(len(pending) + 1):
        if not pending:
            return
        progress = False
        next_pending = []
        for clock, source, source_kind in pending:
            source_clock: ClockConstraint | None = None
            if source_kind == "clocks" and source:
                source_clock = constraints.clocks.get(source)
            elif source:
                for candidate in constraints.clocks.values():
                    if candidate.target == source and candidate.target_kind == source_kind:
                        source_clock = candidate
                        break
            if source_clock is None:
                next_pending.append((clock, source, source_kind))
                continue

            if clock.edges:
                shifts = clock.edge_shifts or (0.0, 0.0, 0.0)
                selected = tuple(_source_edge_time(source_clock, edge) + shift for edge, shift in zip(clock.edges, shifts))
                t0, t1, t2 = selected
                period = t2 - t0
                high = t1 - t0
                if period <= 0 or high <= 0 or high >= period:
                    raise ValueError(f"generated clock {clock.name}: edge/shift transform produces an invalid waveform")
                clock.period = period
                clock.phase_offset = t0 - _source_edge_time(source_clock, 1)
                clock.waveform = (0.0, high)
            else:
                clock.period = source_clock.period * clock.divide_by / clock.multiply_by
                src_waveform = source_clock.waveform or (0.0, source_clock.period / 2.0)
                src_high_fraction = (src_waveform[1] - src_waveform[0]) / source_clock.period
                high = clock.period * src_high_fraction
                if clock.inverted:
                    clock.phase_offset = high
                    high = clock.period - high
                else:
                    clock.phase_offset = 0.0
                clock.waveform = (0.0, high)
            progress = True
        if not progress:
            missing = ", ".join(c.name for c, _, _ in next_pending)
            raise ValueError(f"cannot resolve source clock for generated clock(s): {missing}")
        pending = next_pending


def parse_sdc(path: str | Path) -> SDCConstraints:
    """Parse the OpenEDA SDC subset.

    Supported v1.3 commands include multiple ``create_clock`` statements,
    ``create_generated_clock`` (divide/multiply, invert, and three-edge/edge-shift transforms), input/output delays,
    clock uncertainty, asynchronous/exclusive clock groups, false paths,
    setup/hold multicycle paths, global cell/net early/late timing derates,
    and scalar ``set_case_analysis`` assignments on explicit ports/pins.

    Collection expressions are intentionally limited to explicit ``get_ports``,
    ``get_pins`` and ``get_clocks`` names; Tcl variables/wildcards are not
    evaluated by this dependency-free parser.
    """
    p = Path(path)
    constraints = SDCConstraints()
    unresolved_generated: list[tuple[ClockConstraint, str | None, str | None]] = []

    for lineno, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue

        if line.startswith("create_clock"):
            period_match = re.search(rf"(?:^|\s)-period\s+({_NUMBER})(?:\s|$)", line)
            if not period_match:
                raise ValueError(f"{p}:{lineno}: create_clock requires -period")
            period = float(period_match.group(1))
            name_match = re.search(r"(?:^|\s)-name\s+([^\s\[]+)", line)
            objects = _objects(line)
            target = objects[-1] if objects else None
            if target and target.kind not in {"ports", "pins"}:
                raise ValueError(f"{p}:{lineno}: create_clock target must be a port or pin")
            if target and len(target.names) != 1:
                raise ValueError(f"{p}:{lineno}: one create_clock target is supported per command")
            name = name_match.group(1) if name_match else (target.names[0] if target else "clock")
            if name in constraints.clocks:
                raise ValueError(f"{p}:{lineno}: duplicate clock name {name}")
            waveform_match = re.search(rf"(?:^|\s)-waveform\s+\{{\s*({_NUMBER})\s+({_NUMBER})\s*\}}", line)
            waveform = (float(waveform_match.group(1)), float(waveform_match.group(2))) if waveform_match else None
            clock = ClockConstraint(name, period, target.names[0] if target else None, target.kind if target else "ports", waveform=waveform)
            constraints.clocks[name] = clock
            _set_primary_compat(constraints, clock)
            continue

        if line.startswith("create_generated_clock"):
            name_match = re.search(r"(?:^|\s)-name\s+([^\s\[]+)", line)
            if not name_match:
                raise ValueError(f"{p}:{lineno}: create_generated_clock requires -name")
            name = name_match.group(1)
            if name in constraints.clocks:
                raise ValueError(f"{p}:{lineno}: duplicate clock name {name}")
            source_obj = _option_object(line, "source")
            if source_obj is None or len(source_obj.names) != 1:
                raise ValueError(f"{p}:{lineno}: create_generated_clock requires one -source object")
            objects = _objects(line)
            target_candidates = [obj for obj in objects if obj is not source_obj]
            # Dataclass equality can make identity filtering fragile; select the last object
            # when source and target use the same textual collection.
            target = objects[-1] if len(objects) >= 2 else None
            if target is None or target.kind not in {"ports", "pins"} or len(target.names) != 1:
                raise ValueError(f"{p}:{lineno}: create_generated_clock requires one port/pin target")
            divide_match = re.search(rf"(?:^|\s)-divide_by\s+({_NUMBER})(?:\s|$)", line)
            multiply_match = re.search(rf"(?:^|\s)-multiply_by\s+({_NUMBER})(?:\s|$)", line)
            edges_match = re.search(r"(?:^|\s)-edges\s+\{([^}]*)\}", line)
            shifts_match = re.search(r"(?:^|\s)-edge_shift\s+\{([^}]*)\}", line)
            divide = float(divide_match.group(1)) if divide_match else 1.0
            multiply = float(multiply_match.group(1)) if multiply_match else 1.0
            edges = tuple(int(x) for x in re.findall(r"\d+", edges_match.group(1))) if edges_match else ()
            shifts = tuple(float(x) for x in re.findall(_NUMBER, shifts_match.group(1))) if shifts_match else ()
            inverted = bool(re.search(r"(?:^|\s)-invert(?:\s|$)", line))
            # Temporary period/waveform are resolved after all clocks have been parsed.
            clock = ClockConstraint(name, 1.0, target.names[0], target.kind, True, source_obj.names[0], source_obj.kind, divide, multiply, None, edges, shifts, inverted)
            constraints.clocks[name] = clock
            unresolved_generated.append((clock, source_obj.names[0], source_obj.kind))
            continue

        if line.startswith("set_input_delay"):
            value_match = re.match(rf"set_input_delay\s+({_NUMBER})(?:\s|$)", line)
            if not value_match:
                raise ValueError(f"{p}:{lineno}: set_input_delay requires a numeric delay")
            value = float(value_match.group(1))
            targets = [x for x in _objects(line) if x.kind == "ports"]
            if not targets:
                raise ValueError(f"{p}:{lineno}: set_input_delay requires get_ports")
            clock_name = _clock_option(line)
            for port in targets[-1].names:
                constraints.input_delays[port] = value
                if clock_name:
                    constraints.input_delay_clocks[port] = clock_name
            continue

        if line.startswith("set_output_delay"):
            value_match = re.match(rf"set_output_delay\s+({_NUMBER})(?:\s|$)", line)
            if not value_match:
                raise ValueError(f"{p}:{lineno}: set_output_delay requires a numeric delay")
            value = float(value_match.group(1))
            targets = [x for x in _objects(line) if x.kind == "ports"]
            if not targets:
                raise ValueError(f"{p}:{lineno}: set_output_delay requires get_ports")
            clock_name = _clock_option(line)
            for port in targets[-1].names:
                constraints.output_delays[port] = value
                if clock_name:
                    constraints.output_delay_clocks[port] = clock_name
            continue

        if line.startswith("set_case_analysis"):
            value_match = re.match(r"set_case_analysis\s+([01])(?:\s|$)", line)
            if not value_match:
                raise ValueError(f"{p}:{lineno}: set_case_analysis requires scalar 0 or 1")
            value = int(value_match.group(1))
            objects = _objects(line)
            if not objects:
                raise ValueError(f"{p}:{lineno}: set_case_analysis requires get_ports or get_pins")
            target = objects[-1]
            if target.kind not in {"ports", "pins"}:
                raise ValueError(f"{p}:{lineno}: set_case_analysis target must be ports or pins")
            prefix = "port:" if target.kind == "ports" else "pin:"
            for name in target.names:
                key = prefix + name
                previous = constraints.case_analysis.get(key)
                if previous is not None and previous != value:
                    raise ValueError(f"{p}:{lineno}: conflicting set_case_analysis values for {name}")
                constraints.case_analysis[key] = value
            continue

        if line.startswith("set_clock_uncertainty"):
            value_match = re.match(rf"set_clock_uncertainty\s+({_NUMBER})(?:\s|$)", line)
            if not value_match:
                raise ValueError(f"{p}:{lineno}: set_clock_uncertainty requires a numeric value")
            value = float(value_match.group(1))
            if value < 0:
                raise ValueError(f"{p}:{lineno}: clock uncertainty cannot be negative")
            targets = [x for x in _objects(line) if x.kind == "clocks"]
            if targets:
                for name in targets[-1].names:
                    constraints.clock_uncertainties[name] = max(constraints.clock_uncertainties.get(name, 0.0), value)
                # Backward-compatible summary value used by legacy single-clock flows.
                constraints.clock_uncertainty = max(constraints.clock_uncertainty, value)
            else:
                constraints.clock_uncertainty = max(constraints.clock_uncertainty, value)
            continue

        if line.startswith("set_clock_groups"):
            if "-asynchronous" in line:
                relationship = "asynchronous"
            elif "-logically_exclusive" in line:
                relationship = "logically_exclusive"
            elif "-physically_exclusive" in line:
                relationship = "physically_exclusive"
            else:
                raise ValueError(f"{p}:{lineno}: set_clock_groups requires a supported relationship")
            groups = tuple(obj.names for obj in _objects(line) if obj.kind == "clocks")
            constraints.clock_groups.append(ClockGroupConstraint(relationship, groups))
            continue

        if line.startswith("set_false_path"):
            check = "setup" if "-setup" in line else "hold" if "-hold" in line else "both"
            constraints.path_exceptions.append(PathException("false_path", _option_object(line, "from"), _option_object(line, "to"), check=check))
            continue

        if line.startswith("set_multicycle_path"):
            value_match = re.match(r"set_multicycle_path\s+(\d+)(?:\s|$)", line)
            if not value_match:
                raise ValueError(f"{p}:{lineno}: set_multicycle_path requires an integer cycle count")
            check = "setup" if "-setup" in line else "hold" if "-hold" in line else "both"
            constraints.path_exceptions.append(PathException("multicycle", _option_object(line, "from"), _option_object(line, "to"), int(value_match.group(1)), check))
            continue

        if line.startswith("set_timing_derate"):
            nums = re.findall(_NUMBER, line[len("set_timing_derate"):])
            if not nums:
                raise ValueError(f"{p}:{lineno}: set_timing_derate requires a numeric factor")
            value = float(nums[-1])
            if value <= 0:
                raise ValueError(f"{p}:{lineno}: timing derate must be > 0")
            early = "-early" in line
            late = "-late" in line
            if not early and not late:
                early = late = True
            cell = "-cell_delay" in line
            net = "-net_delay" in line
            if not cell and not net:
                cell = net = True
            if cell and early: constraints.derates.cell_early = value
            if cell and late: constraints.derates.cell_late = value
            if net and early: constraints.derates.net_early = value
            if net and late: constraints.derates.net_late = value
            continue

        raise ValueError(f"{p}:{lineno}: unsupported SDC command: {line.split()[0]}")

    if not constraints.clocks:
        raise ValueError(f"{p}: no create_clock command found")
    _resolve_generated_periods(constraints, unresolved_generated)
    constraints.derates.validate()
    # Backward-compatible primary period must reflect a generated first clock only in
    # the unusual case where no primary was seen before it; normal SDCs have a root clock.
    if constraints.clock_name and constraints.clock_name in constraints.clocks:
        constraints.clock_period = constraints.clocks[constraints.clock_name].period
    return constraints


@dataclass
class SDCValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"ready": self.ready, "errors": self.errors, "warnings": self.warnings}


def validate_sdc(constraints: SDCConstraints, netlist) -> SDCValidationResult:
    """Validate explicit SDC objects against an OpenEDA Netlist."""
    result = SDCValidationResult()

    def has_pin(name: str) -> bool:
        if "/" not in name:
            return False
        cell_name, pin = name.split("/", 1)
        cell = netlist.cells.get(cell_name)
        return bool(cell and pin in cell.connections)

    def check_objects(obj: SDCObjectSet | None, context: str) -> None:
        if obj is None:
            return
        if obj.kind == "clocks":
            for name in obj.names:
                if name not in constraints.clocks:
                    result.errors.append(f"{context}: unknown clock {name}")
        elif obj.kind == "ports":
            for name in obj.names:
                if name not in netlist.ports:
                    result.errors.append(f"{context}: unknown port {name}")
        elif obj.kind == "pins":
            for name in obj.names:
                if not has_pin(name):
                    result.errors.append(f"{context}: unknown pin {name}")

    for name, clock in constraints.clocks.items():
        if clock.target is None:
            result.warnings.append(f"clock {name} is virtual and has no design target")
        elif clock.target_kind == "ports":
            port = netlist.ports.get(clock.target)
            if port is None:
                result.errors.append(f"clock {name}: target port {clock.target} does not exist")
            elif port.direction != "input":
                result.errors.append(f"clock {name}: target port {clock.target} is not an input")
        elif clock.target_kind == "pins" and not has_pin(clock.target):
            result.errors.append(f"clock {name}: target pin {clock.target} does not exist")
        if clock.generated and clock.source_kind == "clocks" and clock.source not in constraints.clocks:
            result.errors.append(f"generated clock {name}: source clock {clock.source} does not exist")

    for port in constraints.input_delays:
        p = netlist.ports.get(port)
        if p is None:
            result.errors.append(f"input delay references unknown port {port}")
        elif p.direction != "input":
            result.errors.append(f"input delay references non-input port {port}")
    for port in constraints.output_delays:
        p = netlist.ports.get(port)
        if p is None:
            result.errors.append(f"output delay references unknown port {port}")
        elif p.direction != "output":
            result.errors.append(f"output delay references non-output port {port}")
    for port, clock in constraints.input_delay_clocks.items():
        if clock not in constraints.clocks:
            result.errors.append(f"input delay on {port} references unknown clock {clock}")
    for port, clock in constraints.output_delay_clocks.items():
        if clock not in constraints.clocks:
            result.errors.append(f"output delay on {port} references unknown clock {clock}")
    for key, value in sorted(constraints.case_analysis.items()):
        if value not in {0, 1}:
            result.errors.append(f"case analysis {key}: value must be 0 or 1")
            continue
        if key.startswith("port:"):
            name = key[5:]
            if name not in netlist.ports:
                result.errors.append(f"case analysis references unknown port {name}")
        elif key.startswith("pin:"):
            name = key[4:]
            if not has_pin(name):
                result.errors.append(f"case analysis references unknown pin {name}")
        else:
            result.errors.append(f"case analysis has invalid canonical object {key}")
    for idx, exc in enumerate(constraints.path_exceptions):
        check_objects(exc.from_objects, f"path exception {idx} -from")
        check_objects(exc.to_objects, f"path exception {idx} -to")
    for idx, relation in enumerate(constraints.clock_groups):
        for gidx, group in enumerate(relation.groups):
            for clock in group:
                if clock not in constraints.clocks:
                    result.errors.append(f"clock group {idx}/{gidx}: unknown clock {clock}")
    return result
