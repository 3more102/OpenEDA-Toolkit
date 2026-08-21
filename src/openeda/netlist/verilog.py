from __future__ import annotations

from pathlib import Path
import re

from .model import Netlist


_SIMPLE_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")
_CONSTANT = re.compile(r"^(?:\d+'[bBoOdDhH][0-9a-fA-FxXzZ_]+|[01])$")


def _vid(name: str) -> str:
    if _SIMPLE_ID.fullmatch(name):
        return name
    return "\\" + name + " "


def _vnet(name: str) -> str:
    return name if _CONSTANT.fullmatch(name) else _vid(name)


def write_structural_verilog(netlist: Netlist, path: str | Path) -> Path:
    """Emit a synthesizable structural Verilog netlist from OpenEDA IR."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    port_names = list(netlist.ports)
    lines = [f"module {_vid(netlist.name)}({', '.join(_vid(x) for x in port_names)});"]
    for name, port in netlist.ports.items():
        if port.direction == "inout" and port.net != name:
            raise ValueError(f"inout port {name} must use a same-named net for Verilog emission")
        lines.append(f"  {port.direction} {_vid(name)};")

    direct_port_nets = {name for name, port in netlist.ports.items() if port.net == name}
    internal_nets = sorted(net for net in netlist.nets if net not in direct_port_nets and not _CONSTANT.fullmatch(net))
    for net in internal_nets:
        lines.append(f"  wire {_vid(net)};")

    for name, port in netlist.ports.items():
        if port.net == name:
            continue
        if port.direction == "input":
            lines.append(f"  assign {_vid(port.net)} = {_vid(name)};")
        elif port.direction == "output":
            lines.append(f"  assign {_vid(name)} = {_vid(port.net)};")

    for cell in sorted(netlist.cells.values(), key=lambda c: c.name):
        pins = ", ".join(f".{_vid(pin)}({_vnet(net)})" for pin, net in sorted(cell.connections.items()))
        lines.append(f"  {_vid(cell.type)} {_vid(cell.name)} ({pins});")
    lines.append("endmodule")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
