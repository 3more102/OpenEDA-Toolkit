from __future__ import annotations

from dataclasses import dataclass, field
from collections import defaultdict, deque
import re

from .netlist import Netlist
from .sdc import SDCConstraints
from .sta import TimingLibrary

_RESET_RE = re.compile(r"(?:^|_)(?:rst|reset|resetn|rstn|rn|sn|clr|clrn|clear|preset|pre|setn?)(?:$|_)", re.I)


@dataclass(frozen=True)
class SequentialInfo:
    cell: str
    cell_type: str
    clock_pins: tuple[str, ...]
    data_pins: tuple[str, ...]
    q_pins: tuple[str, ...]
    reset_pins: tuple[str, ...]
    domains: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "cell": self.cell,
            "type": self.cell_type,
            "clock_pins": list(self.clock_pins),
            "data_pins": list(self.data_pins),
            "q_pins": list(self.q_pins),
            "reset_pins": list(self.reset_pins),
            "domains": list(self.domains),
        }


@dataclass(frozen=True)
class Crossing:
    source_cell: str | None
    source_pin: str | None
    source_domain: str | None
    source_net: str
    destination_cell: str
    destination_pin: str
    destination_domain: str | None
    path_cells: tuple[str, ...] = ()
    path_nets: tuple[str, ...] = ()
    classification: str = "unsafe"
    severity: str = "warning"
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "source_cell": self.source_cell,
            "source_pin": self.source_pin,
            "source_domain": self.source_domain,
            "source_net": self.source_net,
            "destination_cell": self.destination_cell,
            "destination_pin": self.destination_pin,
            "destination_domain": self.destination_domain,
            "path_cells": list(self.path_cells),
            "path_nets": list(self.path_nets),
            "classification": self.classification,
            "severity": self.severity,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ResetIssue:
    destination_cell: str
    reset_pin: str
    reset_net: str
    destination_domain: str | None
    driver: str | None
    driver_domain: str | None
    classification: str
    severity: str
    reason: str

    def to_dict(self) -> dict:
        return {
            "destination_cell": self.destination_cell,
            "reset_pin": self.reset_pin,
            "reset_net": self.reset_net,
            "destination_domain": self.destination_domain,
            "driver": self.driver,
            "driver_domain": self.driver_domain,
            "classification": self.classification,
            "severity": self.severity,
            "reason": self.reason,
        }


@dataclass
class CDCReport:
    clocks: dict[str, dict]
    sequential_cells: dict[str, SequentialInfo]
    crossings: list[Crossing] = field(default_factory=list)
    reset_issues: list[ResetIssue] = field(default_factory=list)
    ambiguous_clock_cells: dict[str, list[str]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def unsafe_crossings(self) -> list[Crossing]:
        return [x for x in self.crossings if x.classification == "unsafe"]

    @property
    def synchronized_crossings(self) -> list[Crossing]:
        return [x for x in self.crossings if x.classification == "synchronized_2ff"]

    @property
    def ready(self) -> bool:
        return not self.unsafe_crossings and not [x for x in self.reset_issues if x.severity == "error"] and not self.ambiguous_clock_cells

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-cdc-v1",
            "model": "structural CDC/RDC screening; not a replacement for signoff CDC/RDC tools",
            "ready": self.ready,
            "summary": {
                "clocks": len(self.clocks),
                "sequential_cells": len(self.sequential_cells),
                "crossings": len(self.crossings),
                "unsafe_crossings": len(self.unsafe_crossings),
                "synchronized_crossings": len(self.synchronized_crossings),
                "reset_issues": len(self.reset_issues),
                "ambiguous_clock_cells": len(self.ambiguous_clock_cells),
            },
            "clocks": self.clocks,
            "sequential_cells": {k: v.to_dict() for k, v in sorted(self.sequential_cells.items())},
            "crossings": [x.to_dict() for x in self.crossings],
            "reset_issues": [x.to_dict() for x in self.reset_issues],
            "ambiguous_clock_cells": self.ambiguous_clock_cells,
            "notes": self.notes,
        }


def _pin_roles(netlist: Netlist, library: TimingLibrary) -> dict[str, SequentialInfo]:
    result: dict[str, SequentialInfo] = {}
    for cell in netlist.cells.values():
        timing = library.cells.get(cell.type)
        if timing is None or not timing.sequential:
            continue
        clocks = set(timing.clock_pins)
        data = {c.data_pin for c in timing.checks if c.kind.lower() in {"setup", "hold"}}
        q = {a.dst for a in timing.arcs if a.kind == "clock_to_q"}
        if not data:
            data = set(netlist.cell_types[cell.type].inputs) - clocks
        reset = {
            pin for pin in netlist.cell_types[cell.type].inputs
            if pin not in clocks and pin not in data and _RESET_RE.search(pin)
        }
        # Some Liberty models omit reset/recovery pins from setup/hold data-pin roles.
        reset.update(c.data_pin for c in timing.checks if c.kind.lower() in {"recovery", "removal"})
        data -= reset
        result[cell.name] = SequentialInfo(
            cell=cell.name,
            cell_type=cell.type,
            clock_pins=tuple(sorted(clocks)),
            data_pins=tuple(sorted(data)),
            q_pins=tuple(sorted(q)),
            reset_pins=tuple(sorted(reset)),
        )
    return result


def _net_maps(netlist: Netlist, seq: dict[str, SequentialInfo]):
    drivers: dict[str, tuple[str, str] | tuple[str, str, str]] = {}
    loads: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for port in netlist.ports.values():
        if port.direction == "input":
            drivers[port.net] = ("port", port.name)
    for cell in netlist.cells.values():
        ct = netlist.cell_types[cell.type]
        for pin in ct.outputs:
            net = cell.connections.get(pin)
            if net is not None:
                drivers[net] = ("cell", cell.name, pin)
        for pin in ct.inputs:
            net = cell.connections.get(pin)
            if net is not None:
                loads[net].append((cell.name, pin))
    return drivers, loads


def _clock_target_nets(netlist: Netlist, constraints: SDCConstraints, clock_name: str) -> set[str]:
    clk = constraints.clocks[clock_name]
    target = clk.target
    nets: set[str] = set()
    if clk.target_kind == "ports" or target in netlist.ports:
        if target in netlist.ports:
            nets.add(netlist.ports[target].net)
    elif clk.target_kind == "pins" or "/" in target:
        body = target.strip("{}")
        if "/" in body:
            cell_name, pin = body.rsplit("/", 1)
            cell = netlist.cells.get(cell_name)
            if cell and pin in cell.connections:
                nets.add(cell.connections[pin])
    else:
        # Preserve backward compatibility with old parser outputs that only stored target text.
        if target in netlist.ports:
            nets.add(netlist.ports[target].net)
    return nets


def _assign_clock_domains(netlist: Netlist, constraints: SDCConstraints, seq: dict[str, SequentialInfo], loads: dict[str, list[tuple[str, str]]]) -> dict[str, set[str]]:
    domains: dict[str, set[str]] = {name: set() for name in seq}
    seq_names = set(seq)
    for clock_name in sorted(constraints.clocks):
        roots = _clock_target_nets(netlist, constraints, clock_name)
        queue = deque(sorted(roots))
        seen_nets = set(roots)
        while queue:
            net = queue.popleft()
            for cell_name, pin in loads.get(net, []):
                if cell_name in seq_names:
                    if pin in seq[cell_name].clock_pins:
                        domains[cell_name].add(clock_name)
                    continue
                cell = netlist.cells[cell_name]
                ct = netlist.cell_types[cell.type]
                # Clock propagation through combinational/buffer cells only.
                if pin not in ct.inputs:
                    continue
                for out_pin in ct.outputs:
                    out_net = cell.connections.get(out_pin)
                    if out_net and out_net not in seen_nets:
                        seen_nets.add(out_net); queue.append(out_net)
    return domains


def _source_domain_for_driver(driver, domains: dict[str, set[str]]) -> str | None:
    if not driver or driver[0] != "cell":
        return None
    d = domains.get(driver[1], set())
    return next(iter(d)) if len(d) == 1 else None


def _is_two_flop_synchronizer(
    netlist: Netlist,
    first_cell: str,
    dest_domain: str,
    seq: dict[str, SequentialInfo],
    domains: dict[str, set[str]],
    loads: dict[str, list[tuple[str, str]]],
) -> bool:
    info = seq[first_cell]
    q_nets = [netlist.cells[first_cell].connections.get(pin) for pin in info.q_pins]
    q_nets = [n for n in q_nets if n]
    if not q_nets:
        return False
    for qnet in q_nets:
        qloads = loads.get(qnet, [])
        seq_data_loads = [(c, p) for c, p in qloads if c in seq and p in seq[c].data_pins]
        non_seq_loads = [(c, p) for c, p in qloads if c not in seq]
        if non_seq_loads:
            continue
        for second, _pin in seq_data_loads:
            if second == first_cell:
                continue
            if domains.get(second) == {dest_domain}:
                return True
    return False


def analyze_cdc(netlist: Netlist, library: TimingLibrary, constraints: SDCConstraints, *, include_async_inputs: bool = True) -> CDCReport:
    seq = _pin_roles(netlist, library)
    drivers, loads = _net_maps(netlist, seq)
    domains = _assign_clock_domains(netlist, constraints, seq, loads)
    seq = {
        name: SequentialInfo(**{**info.__dict__, "domains": tuple(sorted(domains.get(name, set())))})
        for name, info in seq.items()
    }
    ambiguous = {name: sorted(ds) for name, ds in domains.items() if len(ds) > 1}

    crossings: list[Crossing] = []
    seen_crossings: set[tuple] = set()

    # Trace every sequential Q through combinational logic until another sequential data pin.
    for source_name, source_info in seq.items():
        source_domain = source_info.domains[0] if len(source_info.domains) == 1 else None
        cell = netlist.cells[source_name]
        for qpin in source_info.q_pins:
            start_net = cell.connections.get(qpin)
            if not start_net:
                continue
            queue = deque([(start_net, tuple(), (start_net,))])
            seen = {start_net}
            while queue:
                net, path_cells, path_nets = queue.popleft()
                for dest_cell, dest_pin in loads.get(net, []):
                    if dest_cell in seq:
                        if dest_pin not in seq[dest_cell].data_pins:
                            continue
                        dest_domains = seq[dest_cell].domains
                        dest_domain = dest_domains[0] if len(dest_domains) == 1 else None
                        if source_domain is None or dest_domain is None or source_domain == dest_domain:
                            continue
                        sync = _is_two_flop_synchronizer(netlist, dest_cell, dest_domain, seq, domains, loads)
                        classification = "synchronized_2ff" if sync and not path_cells else "unsafe"
                        severity = "info" if classification == "synchronized_2ff" else "error"
                        reason = (
                            "direct domain crossing enters a first-stage flop whose Q feeds another flop in the capture domain"
                            if classification == "synchronized_2ff"
                            else "data crosses between unrelated clock domains without a recognized 2-flop synchronizer"
                        )
                        key = (source_name, qpin, dest_cell, dest_pin, tuple(path_cells))
                        if key not in seen_crossings:
                            seen_crossings.add(key)
                            crossings.append(Crossing(source_name, qpin, source_domain, start_net, dest_cell, dest_pin, dest_domain, path_cells, path_nets, classification, severity, reason))
                        continue
                    comb = netlist.cells[dest_cell]
                    ct = netlist.cell_types[comb.type]
                    if dest_pin not in ct.inputs:
                        continue
                    for out_pin in ct.outputs:
                        out_net = comb.connections.get(out_pin)
                        if out_net and out_net not in seen:
                            seen.add(out_net)
                            queue.append((out_net, path_cells + (dest_cell,), path_nets + (out_net,)))

    # Primary async inputs sampled directly by clocked state are useful CDC lint findings.
    if include_async_inputs:
        for port in netlist.ports.values():
            if port.direction != "input":
                continue
            for dest_cell, dest_pin in loads.get(port.net, []):
                if dest_cell not in seq or dest_pin not in seq[dest_cell].data_pins:
                    continue
                dest_domains = seq[dest_cell].domains
                dest_domain = dest_domains[0] if len(dest_domains) == 1 else None
                # Clock inputs themselves are naturally excluded by data-pin filtering.
                sync = bool(dest_domain and _is_two_flop_synchronizer(netlist, dest_cell, dest_domain, seq, domains, loads))
                classification = "synchronized_2ff" if sync else "async_input"
                severity = "info" if sync else "warning"
                crossings.append(Crossing(None, port.name, None, port.net, dest_cell, dest_pin, dest_domain, (), (port.net,), classification, severity,
                    "asynchronous primary input enters a recognized 2-flop synchronizer" if sync else "primary input is sampled directly; declare/synchronize it if asynchronous to the capture clock"))

    reset_issues: list[ResetIssue] = []
    for dest_name, info in seq.items():
        dest_domain = info.domains[0] if len(info.domains) == 1 else None
        cell = netlist.cells[dest_name]
        for reset_pin in info.reset_pins:
            net = cell.connections.get(reset_pin)
            if not net:
                continue
            driver = drivers.get(net)
            driver_label = None
            driver_domain = _source_domain_for_driver(driver, domains)
            classification = "async_reset_port"
            severity = "warning"
            reason = "asynchronous reset reaches state directly; use synchronized deassertion unless the reset strategy proves otherwise"
            if driver:
                if driver[0] == "port":
                    driver_label = f"port:{driver[1]}"
                else:
                    driver_label = f"{driver[1]}/{driver[2]}"
                    if driver_domain and dest_domain and driver_domain != dest_domain:
                        classification = "reset_domain_crossing"; severity = "error"
                        reason = "reset/control signal is generated in a different clock domain"
                    else:
                        classification = "generated_reset"; severity = "warning"
                        reason = "reset/control pin is driven by internal logic; verify glitch freedom and synchronized deassertion"
            reset_issues.append(ResetIssue(dest_name, reset_pin, net, dest_domain, driver_label, driver_domain, classification, severity, reason))

    clock_dict = {name: constraints.clocks[name].to_dict() for name in sorted(constraints.clocks)}
    notes = []
    unknown = [name for name, ds in domains.items() if not ds]
    if unknown:
        notes.append(f"{len(unknown)} sequential cell(s) could not be assigned to an SDC clock domain")
    if ambiguous:
        notes.append("clock-domain propagation reached some sequential cells from multiple SDC clocks")
    return CDCReport(clock_dict, seq, crossings, reset_issues, ambiguous, notes)
