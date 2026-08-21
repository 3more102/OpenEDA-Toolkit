from __future__ import annotations

from pathlib import Path
import json
from typing import Any

from .netlist import Netlist, from_yosys_json


def _load_netlist(path: str | Path, top: str | None = None) -> Netlist:
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "modules" in raw:
        return from_yosys_json(p, top=top)
    return Netlist.from_dict(raw)


def _sorted_mapping_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_keys = set(before)
    after_keys = set(after)
    shared = before_keys & after_keys
    changed = {
        key: {"baseline": before[key], "current": after[key]}
        for key in sorted(shared)
        if before[key] != after[key]
    }
    return {
        "added": sorted(after_keys - before_keys),
        "removed": sorted(before_keys - after_keys),
        "changed": changed,
    }


def compare_netlists(
    baseline: Netlist,
    current: Netlist,
    *,
    baseline_source: str | None = None,
    current_source: str | None = None,
) -> dict[str, Any]:
    """Compare two logical netlist views structurally.

    The report is intentionally a structural ECO/debug aid. A structurally
    identical report does not replace formal logical equivalence, and a
    structural difference does not necessarily mean the designs are logically
    inequivalent.
    """
    baseline_ports = {
        name: {"direction": port.direction, "net": port.net}
        for name, port in baseline.ports.items()
    }
    current_ports = {
        name: {"direction": port.direction, "net": port.net}
        for name, port in current.ports.items()
    }

    baseline_cells = {
        name: {"type": cell.type, "connections": dict(sorted(cell.connections.items()))}
        for name, cell in baseline.cells.items()
    }
    current_cells = {
        name: {"type": cell.type, "connections": dict(sorted(cell.connections.items()))}
        for name, cell in current.cells.items()
    }

    baseline_types = {
        name: {"inputs": list(ct.inputs), "outputs": list(ct.outputs)}
        for name, ct in baseline.cell_types.items()
    }
    current_types = {
        name: {"inputs": list(ct.inputs), "outputs": list(ct.outputs)}
        for name, ct in current.cell_types.items()
    }

    port_diff = _sorted_mapping_diff(baseline_ports, current_ports)
    cell_diff = _sorted_mapping_diff(baseline_cells, current_cells)
    type_diff = _sorted_mapping_diff(baseline_types, current_types)
    added_nets = sorted(current.nets - baseline.nets)
    removed_nets = sorted(baseline.nets - current.nets)

    changed_cells = cell_diff["changed"]
    type_changes = {
        name: {"baseline": row["baseline"]["type"], "current": row["current"]["type"]}
        for name, row in changed_cells.items()
        if row["baseline"]["type"] != row["current"]["type"]
    }
    connection_changes: dict[str, Any] = {}
    for name, row in changed_cells.items():
        bconn = row["baseline"]["connections"]
        cconn = row["current"]["connections"]
        if bconn != cconn:
            connection_changes[name] = _sorted_mapping_diff(bconn, cconn)

    structurally_identical = not any([
        port_diff["added"], port_diff["removed"], port_diff["changed"],
        cell_diff["added"], cell_diff["removed"], cell_diff["changed"],
        type_diff["added"], type_diff["removed"], type_diff["changed"],
        added_nets, removed_nets,
    ])

    return {
        "schema": "openeda-netlist-diff-v1",
        "model": "structural logical-netlist comparison; formal equivalence is not implied",
        "baseline": {"source": baseline_source, "summary": baseline.summary()},
        "current": {"source": current_source, "summary": current.summary()},
        "summary": {
            "structurally_identical": structurally_identical,
            "added_ports": len(port_diff["added"]),
            "removed_ports": len(port_diff["removed"]),
            "changed_ports": len(port_diff["changed"]),
            "added_cells": len(cell_diff["added"]),
            "removed_cells": len(cell_diff["removed"]),
            "changed_cells": len(cell_diff["changed"]),
            "cell_type_changes": len(type_changes),
            "connection_changes": len(connection_changes),
            "added_nets": len(added_nets),
            "removed_nets": len(removed_nets),
        },
        "ports": port_diff,
        "cells": cell_diff,
        "cell_type_changes": type_changes,
        "connection_changes": connection_changes,
        "cell_types": type_diff,
        "nets": {"added": added_nets, "removed": removed_nets},
    }


def compare_netlist_files(
    baseline_path: str | Path,
    current_path: str | Path,
    *,
    baseline_top: str | None = None,
    current_top: str | None = None,
) -> dict[str, Any]:
    baseline_p = Path(baseline_path).resolve()
    current_p = Path(current_path).resolve()
    return compare_netlists(
        _load_netlist(baseline_p, top=baseline_top),
        _load_netlist(current_p, top=current_top),
        baseline_source=str(baseline_p),
        current_source=str(current_p),
    )
