from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Iterable


VALID_DIRECTIONS = {"input", "output", "inout"}


@dataclass(frozen=True)
class Port:
    name: str
    direction: str
    net: str

    def __post_init__(self) -> None:
        if self.direction not in VALID_DIRECTIONS:
            raise ValueError(f"invalid port direction {self.direction!r} for {self.name}")


@dataclass(frozen=True)
class CellType:
    name: str
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()

    @property
    def pins(self) -> set[str]:
        return set(self.inputs) | set(self.outputs)


@dataclass(frozen=True)
class Cell:
    name: str
    type: str
    connections: dict[str, str] = field(default_factory=dict)


@dataclass
class Netlist:
    name: str
    ports: dict[str, Port] = field(default_factory=dict)
    nets: set[str] = field(default_factory=set)
    cells: dict[str, Cell] = field(default_factory=dict)
    cell_types: dict[str, CellType] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> "Netlist":
        name = data.get("name", "netlist")

        ports: dict[str, Port] = {}
        for port_name, spec in data.get("ports", {}).items():
            if isinstance(spec, str):
                raise ValueError(f"port {port_name} must define direction and net")
            ports[port_name] = Port(
                name=port_name,
                direction=spec["direction"],
                net=spec.get("net", port_name),
            )

        cell_types: dict[str, CellType] = {}
        for type_name, spec in data.get("cell_types", {}).items():
            cell_types[type_name] = CellType(
                name=type_name,
                inputs=tuple(spec.get("inputs", [])),
                outputs=tuple(spec.get("outputs", [])),
            )

        cells: dict[str, Cell] = {}
        raw_cells = data.get("cells", [])
        if isinstance(raw_cells, dict):
            iterable: Iterable[tuple[str, dict]] = raw_cells.items()
        else:
            iterable = ((item["name"], item) for item in raw_cells)
        for cell_name, spec in iterable:
            if cell_name in cells:
                raise ValueError(f"duplicate cell name: {cell_name}")
            cells[cell_name] = Cell(
                name=cell_name,
                type=spec["type"],
                connections=dict(spec.get("connections", {})),
            )

        nets = set(data.get("nets", []))
        nets.update(port.net for port in ports.values())
        for cell in cells.values():
            nets.update(cell.connections.values())

        nl = cls(name=name, ports=ports, nets=nets, cells=cells, cell_types=cell_types)
        nl.validate()
        return nl

    @classmethod
    def from_json(cls, path: str | Path) -> "Netlist":
        p = Path(path)
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "ports": {
                name: {"direction": port.direction, "net": port.net}
                for name, port in sorted(self.ports.items())
            },
            "nets": sorted(self.nets),
            "cell_types": {
                name: {"inputs": list(ct.inputs), "outputs": list(ct.outputs)}
                for name, ct in sorted(self.cell_types.items())
            },
            "cells": [
                {
                    "name": cell.name,
                    "type": cell.type,
                    "connections": dict(sorted(cell.connections.items())),
                }
                for cell in sorted(self.cells.values(), key=lambda c: c.name)
            ],
        }

    def write_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    def validate(self) -> None:
        for cell in self.cells.values():
            if cell.type not in self.cell_types:
                raise ValueError(f"cell {cell.name} uses unknown cell type {cell.type}")
            cell_type = self.cell_types[cell.type]
            unknown_pins = set(cell.connections) - cell_type.pins
            if unknown_pins:
                pins = ", ".join(sorted(unknown_pins))
                raise ValueError(f"cell {cell.name} has unknown pins for {cell.type}: {pins}")
            missing_outputs = set(cell_type.outputs) - set(cell.connections)
            if missing_outputs:
                pins = ", ".join(sorted(missing_outputs))
                raise ValueError(f"cell {cell.name} is missing output connection(s): {pins}")

        # One active driver per net for this combinational IR. Inouts are intentionally
        # excluded from driver accounting because tri-state resolution is not modeled yet.
        drivers: dict[str, list[str]] = {net: [] for net in self.nets}
        for port in self.ports.values():
            if port.direction == "input":
                drivers.setdefault(port.net, []).append(f"port:{port.name}")
        for cell in self.cells.values():
            ct = self.cell_types[cell.type]
            for pin in ct.outputs:
                if pin in cell.connections:
                    net = cell.connections[pin]
                    drivers.setdefault(net, []).append(f"pin:{cell.name}/{pin}")

        conflicts = {net: ds for net, ds in drivers.items() if len(ds) > 1}
        if conflicts:
            net, ds = sorted(conflicts.items())[0]
            raise ValueError(f"multiple drivers on net {net}: {', '.join(ds)}")

    def summary(self) -> dict:
        return {
            "name": self.name,
            "ports": len(self.ports),
            "inputs": sum(p.direction == "input" for p in self.ports.values()),
            "outputs": sum(p.direction == "output" for p in self.ports.values()),
            "inouts": sum(p.direction == "inout" for p in self.ports.values()),
            "nets": len(self.nets),
            "cells": len(self.cells),
            "cell_types": len(self.cell_types),
        }
