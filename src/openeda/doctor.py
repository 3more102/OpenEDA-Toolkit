from __future__ import annotations

import platform
import sys
from .tools import discover_tools


def doctor_report() -> dict:
    tools = [t.to_dict() for t in discover_tools()]
    core = {"yosys", "verilator", "iverilog", "openroad"}
    available_core = sum(t["executable"] in core and t["available"] for t in tools)
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "tools": tools,
        "core_backends_available": available_core,
        "ready_for_internal_analysis": True,
        "ready_for_rtl_to_gds": any(t["executable"] == "openroad" and t["available"] for t in tools)
            and any(t["executable"] == "yosys" and t["available"] for t in tools),
    }
