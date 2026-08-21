from __future__ import annotations

from dataclasses import dataclass, field

from .cdc import analyze_cdc
from .netlist import Netlist
from .sdc import SDCConstraints, validate_sdc
from .sta import TimingLibrary


@dataclass
class ConstraintCoverageReport:
    summary: dict
    endpoint_details: list[dict] = field(default_factory=list)
    clock_details: list[dict] = field(default_factory=list)
    missing_input_delays: list[str] = field(default_factory=list)
    missing_output_delays: list[str] = field(default_factory=list)
    validation: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return (
            not self.validation.get("errors")
            and self.summary.get("unconstrained_endpoints", 0) == 0
            and self.summary.get("partially_constrained_endpoints", 0) == 0
            and self.summary.get("input_ports_without_delay", 0) == 0
            and self.summary.get("output_ports_without_delay", 0) == 0
            and self.summary.get("clocks_without_consumers", 0) == 0
        )

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-constraint-coverage-v1",
            "model": "structural SDC coverage using explicit OpenEDA clocks and Liberty sequential models; not signoff constraint coverage",
            "ready": self.ready,
            "summary": self.summary,
            "endpoint_details": self.endpoint_details,
            "clock_details": self.clock_details,
            "missing_input_delays": self.missing_input_delays,
            "missing_output_delays": self.missing_output_delays,
            "validation": self.validation,
            "notes": self.notes,
        }


def _pct(done: int, total: int) -> float:
    return 100.0 if total == 0 else 100.0 * done / total


def analyze_constraint_coverage(netlist: Netlist, library: TimingLibrary, constraints: SDCConstraints) -> ConstraintCoverageReport:
    validation = validate_sdc(constraints, netlist).to_dict()
    cdc = analyze_cdc(netlist, library, constraints, include_async_inputs=False)

    endpoint_details: list[dict] = []
    constrained = 0
    unconstrained = 0
    partial = 0
    for cell_name, info in sorted(cdc.sequential_cells.items()):
        domains = list(info.domains)
        if len(domains) == 1:
            status = "constrained"
            constrained += len(info.data_pins)
        elif len(domains) == 0:
            status = "unconstrained"
            unconstrained += len(info.data_pins)
        else:
            status = "ambiguous"
            partial += len(info.data_pins)
        connected_pins = [pin for pin in info.data_pins if pin in netlist.cells[cell_name].connections]
        if status == "constrained":
            constrained -= len(info.data_pins) - len(connected_pins)
        elif status == "unconstrained":
            unconstrained -= len(info.data_pins) - len(connected_pins)
        else:
            partial -= len(info.data_pins) - len(connected_pins)
        for pin in connected_pins:
            endpoint_details.append({
                "endpoint": f"{cell_name}/{pin}",
                "cell": cell_name,
                "pin": pin,
                "cell_type": info.cell_type,
                "clock_domains": domains,
                "status": status,
            })

    total_endpoints = len(endpoint_details)
    clock_consumers = {name: 0 for name in constraints.clocks}
    for info in cdc.sequential_cells.values():
        for domain in info.domains:
            if domain in clock_consumers:
                clock_consumers[domain] += 1
    clock_details = [
        {
            "clock": name,
            "target": clk.target,
            "target_kind": clk.target_kind,
            "generated": clk.generated,
            "period_ns": clk.period,
            "sequential_consumers": clock_consumers.get(name, 0),
            "status": "used" if clock_consumers.get(name, 0) else "unused",
        }
        for name, clk in sorted(constraints.clocks.items())
    ]

    clock_target_ports = {
        clk.target for clk in constraints.clocks.values()
        if clk.target_kind == "ports" and clk.target in netlist.ports
    }
    inputs = sorted(
        p.name for p in netlist.ports.values()
        if p.direction == "input" and p.name not in clock_target_ports
    )
    outputs = sorted(p.name for p in netlist.ports.values() if p.direction == "output")
    constrained_inputs = sorted(set(inputs) & set(constraints.input_delays))
    constrained_outputs = sorted(set(outputs) & set(constraints.output_delays))
    missing_inputs = sorted(set(inputs) - set(constrained_inputs))
    missing_outputs = sorted(set(outputs) - set(constrained_outputs))

    used_clocks = sum(row["sequential_consumers"] > 0 for row in clock_details)
    summary = {
        "sequential_cells": len(cdc.sequential_cells),
        "total_endpoints": total_endpoints,
        "constrained_endpoints": constrained,
        "partially_constrained_endpoints": partial,
        "unconstrained_endpoints": unconstrained,
        "endpoint_coverage_percent": _pct(constrained, total_endpoints),
        "input_ports_requiring_delay": len(inputs),
        "input_ports_with_delay": len(constrained_inputs),
        "input_ports_without_delay": len(missing_inputs),
        "input_constraint_coverage_percent": _pct(len(constrained_inputs), len(inputs)),
        "output_ports_requiring_delay": len(outputs),
        "output_ports_with_delay": len(constrained_outputs),
        "output_ports_without_delay": len(missing_outputs),
        "output_constraint_coverage_percent": _pct(len(constrained_outputs), len(outputs)),
        "clocks": len(constraints.clocks),
        "clocks_with_consumers": used_clocks,
        "clocks_without_consumers": len(constraints.clocks) - used_clocks,
        "clock_coverage_percent": _pct(used_clocks, len(constraints.clocks)),
        "path_exceptions": len(constraints.path_exceptions),
        "clock_groups": len(constraints.clock_groups),
    }
    notes = [
        "Clock ports are excluded from input-delay coverage because create_clock constrains their timing role.",
        "Endpoint coverage means a Liberty sequential data endpoint is assigned to exactly one explicit SDC clock domain.",
        "Ambiguous multi-domain endpoints are reported as partially constrained rather than counted as covered.",
    ]
    return ConstraintCoverageReport(summary, endpoint_details, clock_details, missing_inputs, missing_outputs, validation, notes)
