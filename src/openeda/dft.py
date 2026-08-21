from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from .netlist.model import Cell, CellType, Netlist, Port


@dataclass(frozen=True)
class ScanCellSpec:
    original_type: str
    scan_type: str
    scan_in_pin: str = "SI"
    scan_enable_pin: str = "SE"
    scan_out_pin: str = "Q"
    data_pin: str = "D"
    inputs: tuple[str, ...] = ("CLK", "D", "SI", "SE")
    outputs: tuple[str, ...] = ("Q",)


    @property
    def scan_enable_port_name(self) -> str:
        return "scan_enable"

    @property
    def scan_input_port_names(self) -> tuple[str, ...]:
        return ("scan_in",)

    @classmethod
    def from_dict(cls, data: dict) -> "ScanCellSpec":
        return cls(
            original_type=str(data["original_type"]),
            scan_type=str(data["scan_type"]),
            scan_in_pin=str(data.get("scan_in_pin", "SI")),
            scan_enable_pin=str(data.get("scan_enable_pin", "SE")),
            scan_out_pin=str(data.get("scan_out_pin", "Q")),
            data_pin=str(data.get("data_pin", "D")),
            inputs=tuple(data.get("inputs", ["CLK", "D", "SI", "SE"])),
            outputs=tuple(data.get("outputs", ["Q"])),
        )


@dataclass
class ScanInsertionResult:
    netlist: Netlist
    chains: list[list[str]]
    replaced_cells: int
    scan_enable_port: str
    scan_input_ports: list[str]
    scan_output_ports: list[str]

    def to_dict(self, *, include_netlist: bool = False) -> dict:
        return {
            "schema": "openeda-scan-v1",
            "replaced_cells": self.replaced_cells,
            "chains": self.chains,
            "chain_lengths": [len(x) for x in self.chains],
            "scan_enable_port": self.scan_enable_port,
            "scan_input_ports": self.scan_input_ports,
            "scan_output_ports": self.scan_output_ports,
            **({"netlist": self.netlist.to_dict()} if include_netlist else {}),
        }


def insert_scan_chains(
    netlist: Netlist,
    spec: ScanCellSpec,
    *,
    chains: int = 1,
    scan_in_base: str = "scan_in",
    scan_out_base: str = "scan_out",
    scan_enable_port: str = "scan_enable",
    cells: list[str] | None = None,
) -> ScanInsertionResult:
    """Replace sequential cells with a scan variant and stitch deterministic chains.

    This structural DFT transform intentionally does not attempt ATPG or test-mode
    clock/reset conditioning. It produces a scan-ready netlist IR that can be fed
    to technology-specific synthesis/P&R or exported as JSON.
    """
    if chains < 1:
        raise ValueError("scan chain count must be >= 1")
    selected = sorted(cells if cells is not None else [c.name for c in netlist.cells.values() if c.type == spec.original_type])
    if not selected:
        raise ValueError(f"no cells of type {spec.original_type} selected for scan insertion")
    unknown = [name for name in selected if name not in netlist.cells]
    if unknown:
        raise ValueError(f"unknown scan cell(s): {', '.join(unknown)}")
    wrong = [name for name in selected if netlist.cells[name].type != spec.original_type]
    if wrong:
        raise ValueError(f"selected cells are not type {spec.original_type}: {', '.join(wrong)}")
    if spec.scan_in_pin not in spec.inputs or spec.scan_enable_pin not in spec.inputs:
        raise ValueError("scan input and enable pins must be declared as scan-cell inputs")
    if spec.scan_out_pin not in spec.outputs:
        raise ValueError("scan output pin must be declared as a scan-cell output")

    ports = dict(netlist.ports)
    cell_types = dict(netlist.cell_types)
    cells_out = dict(netlist.cells)
    nets = set(netlist.nets)
    cell_types[spec.scan_type] = CellType(spec.scan_type, spec.inputs, spec.outputs)

    if scan_enable_port in ports:
        raise ValueError(f"scan enable port already exists: {scan_enable_port}")
    se_net = f"__openeda_{scan_enable_port}"
    ports[scan_enable_port] = Port(scan_enable_port, "input", se_net)
    nets.add(se_net)

    chain_cells: list[list[str]] = [[] for _ in range(chains)]
    for idx, name in enumerate(selected):
        chain_cells[idx % chains].append(name)

    scan_inputs: list[str] = []
    scan_outputs: list[str] = []
    for chain_idx, chain in enumerate(chain_cells):
        if not chain:
            continue
        suffix = "" if chains == 1 else str(chain_idx)
        sin = f"{scan_in_base}{suffix}"
        sout = f"{scan_out_base}{suffix}"
        if sin in ports or sout in ports:
            raise ValueError(f"scan port collision for chain {chain_idx}")
        sin_net = f"__openeda_{sin}"
        ports[sin] = Port(sin, "input", sin_net)
        nets.add(sin_net)
        scan_inputs.append(sin)

        previous_scan_net = sin_net
        for name in chain:
            old = netlist.cells[name]
            connections = dict(old.connections)
            connections[spec.scan_in_pin] = previous_scan_net
            connections[spec.scan_enable_pin] = se_net
            if spec.scan_out_pin not in connections:
                out_net = f"__openeda_scan_{name}_{spec.scan_out_pin}"
                connections[spec.scan_out_pin] = out_net
                nets.add(out_net)
            previous_scan_net = connections[spec.scan_out_pin]
            cells_out[name] = Cell(name, spec.scan_type, connections)

        ports[sout] = Port(sout, "output", previous_scan_net)
        scan_outputs.append(sout)

    result = Netlist(netlist.name, ports, nets, cells_out, cell_types)
    result.validate()
    return ScanInsertionResult(result, [x for x in chain_cells if x], len(selected), scan_enable_port, scan_inputs, scan_outputs)


def load_scan_spec(path: str | Path) -> ScanCellSpec:
    return ScanCellSpec.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
