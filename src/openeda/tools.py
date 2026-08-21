from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, asdict


@dataclass
class ToolStatus:
    name: str
    executable: str
    available: bool
    path: str | None

    def to_dict(self) -> dict:
        return asdict(self)


def discover_tools() -> list[ToolStatus]:
    tools = [
        ("Icarus Verilog", "iverilog"),
        ("Verilator", "verilator"),
        ("Yosys", "yosys"),
        ("GTKWave", "gtkwave"),
        ("OpenROAD", "openroad"),
        ("KLayout", "klayout"),
        ("Netgen", "netgen"),
        ("Magic", "magic"),
        ("OpenSTA", "sta"),
        ("Ngspice", "ngspice"),
        ("Graphviz", "dot"),
    ]
    result = []
    for name, exe in tools:
        path = shutil.which(exe)
        result.append(ToolStatus(name, exe, path is not None, path))
    return result


def run_command(argv: list[str], cwd: str | None = None) -> dict:
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    return {
        "command": argv,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }
