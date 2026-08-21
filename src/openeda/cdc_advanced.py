from __future__ import annotations

from dataclasses import dataclass, asdict
from fnmatch import fnmatchcase
import json
from pathlib import Path
from collections import defaultdict, deque
from itertools import combinations

from .cdc import CDCReport
from .netlist import Netlist


@dataclass(frozen=True)
class CDCWaiver:
    id: str
    kind: str = "crossing"  # crossing | reset | reconvergence
    reason: str = ""
    source_cell: str = "*"
    source_domain: str = "*"
    destination_cell: str = "*"
    destination_domain: str = "*"
    classification: str = "*"

    @classmethod
    def from_dict(cls, data: dict) -> "CDCWaiver":
        if not data.get("id"):
            raise ValueError("CDC waiver requires a non-empty id")
        kind = str(data.get("kind", "crossing"))
        if kind not in {"crossing", "reset", "reconvergence"}:
            raise ValueError(f"unsupported CDC waiver kind: {kind}")
        return cls(
            id=str(data["id"]), kind=kind, reason=str(data.get("reason", "")),
            source_cell=str(data.get("source_cell", "*")),
            source_domain=str(data.get("source_domain", "*")),
            destination_cell=str(data.get("destination_cell", "*")),
            destination_domain=str(data.get("destination_domain", "*")),
            classification=str(data.get("classification", "*")),
        )


def load_cdc_waivers(path: str | Path) -> list[CDCWaiver]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("waivers", data) if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("CDC waiver file must contain a list or {'waivers': [...]} object")
    waivers = [CDCWaiver.from_dict(x) for x in rows]
    ids = [w.id for w in waivers]
    if len(ids) != len(set(ids)):
        raise ValueError("CDC waiver ids must be unique")
    return waivers


def _match(pattern: str, value: object) -> bool:
    return fnmatchcase("" if value is None else str(value), pattern)


def _matching_waiver(kind: str, item: dict, waivers: list[CDCWaiver]) -> CDCWaiver | None:
    for w in waivers:
        if w.kind != kind:
            continue
        if not _match(w.source_cell, item.get("source_cell") or item.get("driver")):
            continue
        if not _match(w.source_domain, item.get("source_domain") or item.get("driver_domain")):
            continue
        if not _match(w.destination_cell, item.get("destination_cell")):
            continue
        if not _match(w.destination_domain, item.get("destination_domain")):
            continue
        if not _match(w.classification, item.get("classification")):
            continue
        return w
    return None


def _sequential_names(report: CDCReport) -> set[str]:
    return set(report.sequential_cells)


def _reachable_after_sync(netlist: Netlist, report: CDCReport, first_stage: str, max_depth: int = 64) -> dict[str, tuple[str, ...]]:
    """Return downstream cells reachable from a first-stage synchronizer Q.

    Stops traversal at sequential data pins, but includes that sequential endpoint.
    Paths are cell-name tuples and are intentionally structural/analytical.
    """
    seq_names = _sequential_names(report)
    loads: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for cell in netlist.cells.values():
        ct = netlist.cell_types[cell.type]
        for pin in ct.inputs:
            net = cell.connections.get(pin)
            if net:
                loads[net].append((cell.name, pin))
    info = report.sequential_cells.get(first_stage)
    if info is None:
        return {}
    starts = [netlist.cells[first_stage].connections.get(pin) for pin in info.q_pins]
    queue = deque((net, tuple(), 0, 0) for net in starts if net)
    seen_nets = set(net for net in starts if net)
    reached: dict[str, tuple[str, ...]] = {}
    while queue:
        net, path, depth, seq_hops = queue.popleft()
        if depth >= max_depth:
            continue
        for cell_name, pin in loads.get(net, []):
            if cell_name == first_stage:
                continue
            if cell_name in seq_names:
                seq_info = report.sequential_cells[cell_name]
                if pin in seq_info.data_pins:
                    reached.setdefault(cell_name, path + (cell_name,))
                    # Continue through a small number of same-domain sequential stages so
                    # independently synchronized branches can be screened for downstream
                    # reconvergence after their second-stage flops.
                    if seq_hops < 2:
                        for qpin in seq_info.q_pins:
                            qnet = netlist.cells[cell_name].connections.get(qpin)
                            if qnet and qnet not in seen_nets:
                                seen_nets.add(qnet)
                                queue.append((qnet, path + (cell_name,), depth + 1, seq_hops + 1))
                continue
            cell = netlist.cells[cell_name]
            ct = netlist.cell_types[cell.type]
            reached.setdefault(cell_name, path + (cell_name,))
            for out_pin in ct.outputs:
                out_net = cell.connections.get(out_pin)
                if out_net and out_net not in seen_nets:
                    seen_nets.add(out_net)
                    queue.append((out_net, path + (cell_name,), depth + 1, seq_hops))
    return reached


def find_reconvergence_issues(netlist: Netlist, report: CDCReport) -> list[dict]:
    """Screen independently synchronized CDC branches that structurally reconverge.

    This is a conservative structural screen, not a metastability-probability or
    protocol-aware signoff CDC engine.
    """
    sync = [x for x in report.crossings if x.classification == "synchronized_2ff"]
    groups: dict[tuple[str | None, str | None], list] = defaultdict(list)
    for x in sync:
        groups[(x.source_domain, x.destination_domain)].append(x)
    cache: dict[str, dict[str, tuple[str, ...]]] = {}
    issues: list[dict] = []
    seen: set[tuple] = set()
    for (src_domain, dst_domain), rows in groups.items():
        if len(rows) < 2:
            continue
        for left, right in combinations(rows, 2):
            # Different independently synchronized branches are the interesting case.
            if left.destination_cell == right.destination_cell:
                continue
            lreach = cache.setdefault(left.destination_cell, _reachable_after_sync(netlist, report, left.destination_cell))
            rreach = cache.setdefault(right.destination_cell, _reachable_after_sync(netlist, report, right.destination_cell))
            common = sorted(set(lreach) & set(rreach))
            if not common:
                continue
            reconv = common[0]
            key = (src_domain, dst_domain, left.destination_cell, right.destination_cell, reconv)
            if key in seen:
                continue
            seen.add(key)
            issues.append({
                "source_cell": f"{left.destination_cell}|{right.destination_cell}",
                "source_domain": src_domain,
                "destination_cell": reconv,
                "destination_domain": dst_domain,
                "classification": "reconvergent_synchronizers",
                "severity": "warning",
                "branches": [left.destination_cell, right.destination_cell],
                "reconvergence_cell": reconv,
                "left_path": list(lreach[reconv]),
                "right_path": list(rreach[reconv]),
                "reason": "independently synchronized CDC branches structurally reconverge; verify coherency/protocol assumptions",
            })
    return issues


def apply_cdc_waivers(report: CDCReport, *, netlist: Netlist | None = None, waivers: list[CDCWaiver] | None = None, reconvergence: bool = True) -> dict:
    waivers = list(waivers or [])
    base = report.to_dict()
    crossings = []
    for row in base["crossings"]:
        row = dict(row)
        w = _matching_waiver("crossing", row, waivers)
        row["waived"] = w is not None
        if w:
            row["waiver"] = {"id": w.id, "reason": w.reason}
        crossings.append(row)
    resets = []
    for row in base["reset_issues"]:
        row = dict(row)
        w = _matching_waiver("reset", row, waivers)
        row["waived"] = w is not None
        if w:
            row["waiver"] = {"id": w.id, "reason": w.reason}
        resets.append(row)
    reconv = find_reconvergence_issues(netlist, report) if reconvergence and netlist is not None else []
    for row in reconv:
        w = _matching_waiver("reconvergence", row, waivers)
        row["waived"] = w is not None
        if w:
            row["waiver"] = {"id": w.id, "reason": w.reason}

    unsafe = [x for x in crossings if x.get("classification") == "unsafe" and not x.get("waived")]
    reset_errors = [x for x in resets if x.get("severity") == "error" and not x.get("waived")]
    reconv_open = [x for x in reconv if not x.get("waived")]
    ready = not unsafe and not reset_errors and not base.get("ambiguous_clock_cells") and not reconv_open
    used = sorted({x["waiver"]["id"] for x in crossings + resets + reconv if x.get("waiver")})
    declared = sorted(w.id for w in waivers)
    return {
        **base,
        "schema": "openeda-cdc-v2",
        "ready": ready,
        "crossings": crossings,
        "reset_issues": resets,
        "reconvergence_issues": reconv,
        "waivers": {
            "declared": [asdict(w) for w in waivers],
            "used_ids": used,
            "unused_ids": sorted(set(declared) - set(used)),
        },
        "summary": {
            **base["summary"],
            "unwaived_unsafe_crossings": len(unsafe),
            "unwaived_reset_errors": len(reset_errors),
            "reconvergence_issues": len(reconv),
            "unwaived_reconvergence_issues": len(reconv_open),
            "waived_findings": sum(1 for x in crossings + resets + reconv if x.get("waived")),
        },
        "model": "structural CDC/RDC + reconvergence screening with auditable waivers; not a replacement for signoff CDC/RDC tools",
    }
