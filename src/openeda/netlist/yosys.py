from __future__ import annotations

import json
from pathlib import Path

from .model import Cell, CellType, Netlist, Port


def _bit_key(bit: object) -> str:
    if isinstance(bit, int):
        return f"bit_{bit}"
    return str(bit)


def from_yosys_json(path: str | Path, top: str | None = None) -> Netlist:
    """Import a useful scalar subset of Yosys JSON into the OpenEDA IR.

    Multi-bit ports/connections are expanded into one IR net per bit. Cell pin
    directions come from Yosys `port_directions`, making the importer suitable
    for synthesized primitive/netlist JSON without a separate type catalog.
    """
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    modules = raw.get("modules", {})
    if not modules:
        raise ValueError("Yosys JSON contains no modules")
    if top is None:
        top = next(iter(modules)) if len(modules) == 1 else None
    if top is None or top not in modules:
        raise ValueError("top module must be specified when Yosys JSON has multiple modules")

    mod = modules[top]
    bit_to_net: dict[str, str] = {}
    nets: set[str] = set()

    # Preserve human-readable net names when available.
    for net_name, spec in mod.get("netnames", {}).items():
        for idx, bit in enumerate(spec.get("bits", [])):
            name = net_name if len(spec.get("bits", [])) == 1 else f"{net_name}[{idx}]"
            bit_to_net.setdefault(_bit_key(bit), name)
            nets.add(name)

    def net_for(bit: object) -> str:
        key = _bit_key(bit)
        if key not in bit_to_net:
            bit_to_net[key] = key
        nets.add(bit_to_net[key])
        return bit_to_net[key]

    ports: dict[str, Port] = {}
    for port_name, spec in mod.get("ports", {}).items():
        bits = spec.get("bits", [])
        direction = spec["direction"]
        for idx, bit in enumerate(bits):
            scalar_name = port_name if len(bits) == 1 else f"{port_name}[{idx}]"
            ports[scalar_name] = Port(scalar_name, direction, net_for(bit))

    cell_types: dict[str, CellType] = {}
    cells: dict[str, Cell] = {}
    for cell_name, spec in mod.get("cells", {}).items():
        type_name = spec["type"]
        directions = spec.get("port_directions", {})
        inputs: list[str] = []
        outputs: list[str] = []
        connections: dict[str, str] = {}

        for pin_name, bits in spec.get("connections", {}).items():
            direction = directions.get(pin_name)
            for idx, bit in enumerate(bits):
                scalar_pin = pin_name if len(bits) == 1 else f"{pin_name}[{idx}]"
                connections[scalar_pin] = net_for(bit)
                if direction == "input":
                    inputs.append(scalar_pin)
                elif direction == "output":
                    outputs.append(scalar_pin)

        existing = cell_types.get(type_name)
        current = CellType(type_name, tuple(sorted(inputs)), tuple(sorted(outputs)))
        if existing is None:
            cell_types[type_name] = current
        elif existing != current:
            # Width-specialized instances can differ. Give this shape a stable local type.
            type_name = f"{type_name}__{len(inputs)}i_{len(outputs)}o"
            cell_types.setdefault(type_name, current.__class__(type_name, current.inputs, current.outputs))

        cells[cell_name] = Cell(cell_name, type_name, connections)

    nl = Netlist(name=top, ports=ports, nets=nets, cells=cells, cell_types=cell_types)
    nl.validate()
    return nl
