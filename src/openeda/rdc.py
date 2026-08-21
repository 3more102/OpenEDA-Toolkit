from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from fnmatch import fnmatchcase
import json
from pathlib import Path

from .cdc import _assign_clock_domains, _net_maps, _pin_roles
from .netlist import Netlist
from .sdc import SDCConstraints
from .sta import TimingLibrary


@dataclass(frozen=True)
class ResetIntent:
    name: str
    source_port: str | None = None
    source_net: str | None = None
    source_pin: str | None = None
    active: str = "low"
    async_assert: bool = True
    sync_deassert_required: bool = True
    min_sync_stages: int = 2
    target_domains: tuple[str, ...] = ()
    target_cells: tuple[str, ...] = ("*",)
    exclude_cells: tuple[str, ...] = ()
    pass_through_cell_types: tuple[str, ...] = ()
    inverting_cell_types: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> "ResetIntent":
        source = data.get("source", {})
        if isinstance(source, str):
            source = {"port": source}
        if not isinstance(source, dict):
            raise ValueError("reset intent source must be an object or port name")
        intent = cls(
            name=str(data.get("name") or source.get("port") or source.get("net") or source.get("pin") or "reset"),
            source_port=source.get("port"),
            source_net=source.get("net"),
            source_pin=source.get("pin"),
            active=str(data.get("active", "low")).lower(),
            async_assert=bool(data.get("async_assert", True)),
            sync_deassert_required=bool(data.get("sync_deassert_required", True)),
            min_sync_stages=int(data.get("min_sync_stages", 2)),
            target_domains=tuple(str(x) for x in data.get("target_domains", [])),
            target_cells=tuple(str(x) for x in data.get("target_cells", ["*"])),
            exclude_cells=tuple(str(x) for x in data.get("exclude_cells", [])),
            pass_through_cell_types=tuple(str(x) for x in data.get("pass_through_cell_types", [])),
            inverting_cell_types=tuple(str(x) for x in data.get("inverting_cell_types", [])),
        )
        intent.validate()
        return intent

    def validate(self) -> None:
        sources = [self.source_port is not None, self.source_net is not None, self.source_pin is not None]
        if sum(sources) != 1:
            raise ValueError(f"reset intent {self.name} requires exactly one source port/net/pin")
        if self.active not in {"low", "high"}:
            raise ValueError(f"reset intent {self.name} active must be 'low' or 'high'")
        if self.min_sync_stages < 1:
            raise ValueError(f"reset intent {self.name} min_sync_stages must be >= 1")


@dataclass(frozen=True)
class ResetSynchronizerProof:
    domain: str
    cells: tuple[str, ...]
    raw_reset_net: str
    output_net: str
    q_to_d_links: tuple[tuple[str, str], ...]
    stage_count: int
    min_required_stages: int

    @property
    def passes(self) -> bool:
        return self.stage_count >= self.min_required_stages

    def to_dict(self) -> dict:
        return {
            "domain": self.domain,
            "cells": list(self.cells),
            "raw_reset_net": self.raw_reset_net,
            "output_net": self.output_net,
            "q_to_d_links": [{"from": a, "to": b} for a, b in self.q_to_d_links],
            "stage_count": self.stage_count,
            "min_required_stages": self.min_required_stages,
            "passes": self.passes,
            "evidence": [
                "all stages are clocked by the destination domain",
                "all stages share the declared asynchronous reset tree",
                "adjacent stages are connected Q-to-D",
            ],
        }


@dataclass(frozen=True)
class ResetTargetFinding:
    cell: str
    pin: str
    domain: str | None
    reset_net: str
    classification: str
    severity: str
    reason: str
    synchronizer_cells: tuple[str, ...] = ()
    path_cells: tuple[str, ...] = ()
    polarity_flips: int = 0

    def to_dict(self) -> dict:
        return {
            "cell": self.cell,
            "pin": self.pin,
            "domain": self.domain,
            "reset_net": self.reset_net,
            "classification": self.classification,
            "severity": self.severity,
            "reason": self.reason,
            "synchronizer_cells": list(self.synchronizer_cells),
            "path_cells": list(self.path_cells),
            "polarity_flips": self.polarity_flips,
        }


@dataclass
class ResetIntentResult:
    intent: ResetIntent
    source_net: str
    source_tree_nets: tuple[str, ...]
    synchronizers: list[ResetSynchronizerProof] = field(default_factory=list)
    targets: list[ResetTargetFinding] = field(default_factory=list)
    synchronizer_stage_cells: tuple[str, ...] = ()

    @property
    def unsafe_targets(self) -> list[ResetTargetFinding]:
        return [x for x in self.targets if x.severity == "error"]

    @property
    def ready(self) -> bool:
        return not self.unsafe_targets

    def to_dict(self) -> dict:
        return {
            "intent": asdict(self.intent),
            "source_net": self.source_net,
            "source_tree_nets": list(self.source_tree_nets),
            "ready": self.ready,
            "summary": {
                "synchronizers": len(self.synchronizers),
                "passing_synchronizers": sum(x.passes for x in self.synchronizers),
                "targets": len(self.targets),
                "synchronized_targets": sum(x.classification == "synchronized_deassertion" for x in self.targets),
                "unsafe_targets": len(self.unsafe_targets),
            },
            "synchronizer_stage_cells": list(self.synchronizer_stage_cells),
            "synchronizers": [x.to_dict() for x in self.synchronizers],
            "targets": [x.to_dict() for x in self.targets],
        }


@dataclass
class RDCIntentReport:
    resets: list[ResetIntentResult]

    @property
    def ready(self) -> bool:
        return all(x.ready for x in self.resets)

    def to_dict(self) -> dict:
        findings = [t for r in self.resets for t in r.targets]
        return {
            "schema": "openeda-rdc-intent-v1",
            "model": "structural reset-intent and synchronized-deassertion evidence; not a replacement for signoff RDC/formal tools",
            "ready": self.ready,
            "summary": {
                "resets": len(self.resets),
                "synchronizers": sum(len(x.synchronizers) for x in self.resets),
                "targets": len(findings),
                "synchronized_targets": sum(x.classification == "synchronized_deassertion" for x in findings),
                "direct_async_targets": sum(x.classification in {"direct_async_reset", "async_reset_allowed"} for x in findings),
                "unsafe_targets": sum(x.severity == "error" for x in findings),
            },
            "resets": [x.to_dict() for x in self.resets],
        }


def load_reset_intents(path: str | Path) -> list[ResetIntent]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = data.get("resets", data) if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError("reset intent file must contain a list or {'resets': [...]} object")
    intents = [ResetIntent.from_dict(x) for x in raw]
    names = [x.name for x in intents]
    if len(names) != len(set(names)):
        raise ValueError("reset intent names must be unique")
    return intents


def _matches_any(patterns: tuple[str, ...], value: str) -> bool:
    return any(fnmatchcase(value, pattern) for pattern in patterns)


def _resolve_source_net(netlist: Netlist, intent: ResetIntent) -> str:
    if intent.source_net is not None:
        if intent.source_net not in netlist.nets:
            raise ValueError(f"reset intent {intent.name} references unknown net {intent.source_net}")
        return intent.source_net
    if intent.source_port is not None:
        port = netlist.ports.get(intent.source_port)
        if port is None:
            raise ValueError(f"reset intent {intent.name} references unknown port {intent.source_port}")
        return port.net
    assert intent.source_pin is not None
    if "/" not in intent.source_pin:
        raise ValueError(f"reset intent {intent.name} source pin must use cell/pin syntax")
    cell_name, pin = intent.source_pin.rsplit("/", 1)
    cell = netlist.cells.get(cell_name)
    if cell is None or pin not in cell.connections:
        raise ValueError(f"reset intent {intent.name} references unknown pin {intent.source_pin}")
    return cell.connections[pin]


def _trace_tree(
    netlist: Netlist,
    loads: dict[str, list[tuple[str, str]]],
    seq_names: set[str],
    start_net: str,
    pass_types: tuple[str, ...],
    invert_types: tuple[str, ...],
) -> dict[str, tuple[tuple[str, ...], int]]:
    """Trace an explicitly declared reset distribution tree.

    Only combinational cell types matching pass_types are traversed.  This avoids
    guessing that arbitrary logic is transparent to reset.  The result maps each
    reachable net to (path cells, inversion parity/count).
    """
    reached: dict[str, tuple[tuple[str, ...], int]] = {start_net: ((), 0)}
    queue = deque([start_net])
    while queue:
        net = queue.popleft()
        path, flips = reached[net]
        for cell_name, _pin in loads.get(net, []):
            if cell_name in seq_names:
                continue
            cell = netlist.cells[cell_name]
            if not _matches_any(pass_types, cell.type):
                continue
            ct = netlist.cell_types[cell.type]
            next_flips = flips + int(_matches_any(invert_types, cell.type))
            for out_pin in ct.outputs:
                out_net = cell.connections.get(out_pin)
                if out_net is None or out_net in reached:
                    continue
                reached[out_net] = (path + (cell_name,), next_flips)
                queue.append(out_net)
    return reached


def _domain_of(cell_name: str, domains: dict[str, set[str]]) -> str | None:
    values = domains.get(cell_name, set())
    return next(iter(values)) if len(values) == 1 else None


def _q_nets(netlist: Netlist, info) -> tuple[str, ...]:
    cell = netlist.cells[info.cell]
    return tuple(net for pin in info.q_pins if (net := cell.connections.get(pin)))


def _raw_reset_members(netlist: Netlist, seq: dict, raw_tree: dict[str, tuple[tuple[str, ...], int]]) -> set[str]:
    result: set[str] = set()
    for cell_name, info in seq.items():
        cell = netlist.cells[cell_name]
        if any(cell.connections.get(pin) in raw_tree for pin in info.reset_pins):
            result.add(cell_name)
    return result


def _sync_graph(netlist: Netlist, seq: dict, domains: dict[str, set[str]], loads: dict[str, list[tuple[str, str]]], raw_members: set[str]):
    successors: dict[str, set[str]] = defaultdict(set)
    predecessors: dict[str, set[str]] = defaultdict(set)
    for source in sorted(raw_members):
        source_domain = _domain_of(source, domains)
        if source_domain is None:
            continue
        for qnet in _q_nets(netlist, seq[source]):
            for dest, pin in loads.get(qnet, []):
                if dest not in raw_members or dest == source:
                    continue
                if _domain_of(dest, domains) != source_domain:
                    continue
                if pin not in seq[dest].data_pins:
                    continue
                successors[source].add(dest)
                predecessors[dest].add(source)
    return successors, predecessors


def _enumerate_sync_chains(netlist: Netlist, seq: dict, domains: dict[str, set[str]], raw_members: set[str], successors, predecessors, min_stages: int, raw_net: str) -> list[ResetSynchronizerProof]:
    chains: list[ResetSynchronizerProof] = []
    roots = [x for x in sorted(raw_members) if not predecessors.get(x)]
    for root in roots:
        stack: list[tuple[str, tuple[str, ...]]] = [(root, (root,))]
        while stack:
            node, path = stack.pop()
            nexts = sorted(successors.get(node, set()) - set(path))
            if nexts:
                for nxt in reversed(nexts):
                    stack.append((nxt, path + (nxt,)))
                continue
            if len(path) < min_stages:
                continue
            domain = _domain_of(path[-1], domains)
            if domain is None:
                continue
            qnets = _q_nets(netlist, seq[path[-1]])
            if not qnets:
                continue
            links = tuple((a, b) for a, b in zip(path, path[1:]))
            for out_net in qnets:
                chains.append(ResetSynchronizerProof(domain, path, raw_net, out_net, links, len(path), min_stages))
    return chains


def _target_selected(intent: ResetIntent, cell: str, domain: str | None) -> bool:
    if intent.target_domains and domain not in intent.target_domains:
        return False
    if not _matches_any(intent.target_cells, cell):
        return False
    if intent.exclude_cells and _matches_any(intent.exclude_cells, cell):
        return False
    return True


def analyze_rdc_intent(netlist: Netlist, library: TimingLibrary, constraints: SDCConstraints, intents: list[ResetIntent]) -> RDCIntentReport:
    if not intents:
        raise ValueError("at least one reset intent is required")
    seq = _pin_roles(netlist, library)
    _drivers, loads = _net_maps(netlist, seq)
    domains = _assign_clock_domains(netlist, constraints, seq, loads)
    seq_names = set(seq)
    results: list[ResetIntentResult] = []

    for intent in intents:
        raw_net = _resolve_source_net(netlist, intent)
        raw_tree = _trace_tree(netlist, loads, seq_names, raw_net, intent.pass_through_cell_types, intent.inverting_cell_types)
        raw_members = _raw_reset_members(netlist, seq, raw_tree)
        successors, predecessors = _sync_graph(netlist, seq, domains, loads, raw_members)
        syncs = _enumerate_sync_chains(netlist, seq, domains, raw_members, successors, predecessors, intent.min_sync_stages, raw_net)
        sync_stage_cells = {cell for proof in syncs for cell in proof.cells}

        synchronized_nets: dict[str, tuple[ResetSynchronizerProof, tuple[str, ...], int]] = {}
        for proof in syncs:
            tree = _trace_tree(netlist, loads, seq_names, proof.output_net, intent.pass_through_cell_types, intent.inverting_cell_types)
            for net, (path, flips) in tree.items():
                # Deterministic preference: longer chain, then lexical chain name.
                previous = synchronized_nets.get(net)
                if previous is None or (-proof.stage_count, proof.cells) < (-previous[0].stage_count, previous[0].cells):
                    synchronized_nets[net] = (proof, path, flips)

        findings: list[ResetTargetFinding] = []
        for cell_name, info in sorted(seq.items()):
            domain = _domain_of(cell_name, domains)
            if cell_name in sync_stage_cells or not _target_selected(intent, cell_name, domain):
                continue
            cell = netlist.cells[cell_name]
            for pin in info.reset_pins:
                reset_net = cell.connections.get(pin)
                if reset_net is None:
                    continue
                if reset_net in synchronized_nets:
                    proof, path, flips = synchronized_nets[reset_net]
                    classification = "synchronized_deassertion"
                    severity = "info"
                    reason = f"reset deassertion is structurally sourced by a {proof.stage_count}-stage same-domain synchronizer"
                    findings.append(ResetTargetFinding(cell_name, pin, domain, reset_net, classification, severity, reason, proof.cells, path, flips))
                elif reset_net in raw_tree:
                    path, flips = raw_tree[reset_net]
                    if intent.sync_deassert_required:
                        classification = "direct_async_reset"
                        severity = "error"
                        reason = "declared asynchronous reset reaches state directly; synchronous deassertion is required by intent"
                    else:
                        classification = "async_reset_allowed"
                        severity = "info"
                        reason = "direct asynchronous reset is explicitly allowed by reset intent"
                    findings.append(ResetTargetFinding(cell_name, pin, domain, reset_net, classification, severity, reason, (), path, flips))
                else:
                    classification = "unproven_reset_path"
                    severity = "error" if intent.sync_deassert_required else "warning"
                    reason = "reset pin is in the intent target set but is not traceable to the declared source or a recognized synchronizer output"
                    findings.append(ResetTargetFinding(cell_name, pin, domain, reset_net, classification, severity, reason))

        results.append(ResetIntentResult(
            intent=intent,
            source_net=raw_net,
            source_tree_nets=tuple(sorted(raw_tree)),
            synchronizers=sorted(syncs, key=lambda x: (x.domain, x.cells, x.output_net)),
            targets=findings,
            synchronizer_stage_cells=tuple(sorted(sync_stage_cells)),
        ))
    return RDCIntentReport(results)
