from __future__ import annotations

from dataclasses import dataclass, field

from .cdc import analyze_cdc
from .netlist import Netlist
from .sdc import PathException, SDCConstraints, SDCObjectSet
from .sta import TimingLibrary


@dataclass(frozen=True)
class ExceptionFinding:
    severity: str
    code: str
    message: str
    exception_index: int | None = None

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            **({"exception_index": self.exception_index} if self.exception_index is not None else {}),
        }


@dataclass
class ExceptionAnalysisReport:
    exceptions: list[dict] = field(default_factory=list)
    findings: list[ExceptionFinding] = field(default_factory=list)
    total_launch_objects: int = 0
    total_capture_objects: int = 0

    @property
    def ready(self) -> bool:
        return not any(x.severity == "ERROR" for x in self.findings)

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-exception-analysis-v1",
            "model": "structural selector-effectiveness audit; affected endpoint pairs are potential matches, not enumerated signoff timing paths",
            "ready": self.ready,
            "summary": {
                "exceptions": len(self.exceptions),
                "findings": len(self.findings),
                "total_launch_objects": self.total_launch_objects,
                "total_capture_objects": self.total_capture_objects,
                "potential_endpoint_pairs": self.total_launch_objects * self.total_capture_objects,
                "zero_match_exceptions": sum(x.get("potential_pairs", 0) == 0 for x in self.exceptions),
                "broad_exceptions": sum(bool(x.get("broad")) for x in self.exceptions),
            },
            "exceptions": self.exceptions,
            "findings": [x.to_dict() for x in self.findings],
        }


def _selector_key(obj: SDCObjectSet | None):
    return None if obj is None else (obj.kind, tuple(obj.names))


def _exception_key(exc: PathException):
    return (exc.kind, exc.check, exc.cycles, _selector_key(exc.from_objects), _selector_key(exc.to_objects))


def _matches(selector: SDCObjectSet | None, obj: dict) -> bool:
    if selector is None:
        return True
    if selector.kind == "clocks":
        return any(name in obj.get("clocks", ()) for name in selector.names)
    if selector.kind == "ports":
        return obj.get("kind") == "ports" and obj.get("name") in selector.names
    if selector.kind == "pins":
        return obj.get("kind") == "pins" and obj.get("name") in selector.names
    return False


def analyze_timing_exceptions(
    netlist: Netlist,
    library: TimingLibrary,
    constraints: SDCConstraints,
    *,
    broad_fraction: float = 0.25,
) -> ExceptionAnalysisReport:
    if not 0 < broad_fraction <= 1:
        raise ValueError("broad_fraction must satisfy 0 < value <= 1")
    cdc = analyze_cdc(netlist, library, constraints, include_async_inputs=False)

    launches: list[dict] = []
    captures: list[dict] = []
    for port in sorted(netlist.ports.values(), key=lambda x: x.name):
        if port.direction == "input":
            launches.append({"kind": "ports", "name": port.name, "clocks": ()})
        elif port.direction == "output":
            captures.append({"kind": "ports", "name": port.name, "clocks": ()})

    for cell_name, info in sorted(cdc.sequential_cells.items()):
        clocks = tuple(info.domains)
        cell = netlist.cells[cell_name]
        for pin in info.q_pins:
            if pin in cell.connections:
                launches.append({"kind": "pins", "name": f"{cell_name}/{pin}", "clocks": clocks})
        for pin in info.data_pins:
            if pin in cell.connections:
                captures.append({"kind": "pins", "name": f"{cell_name}/{pin}", "clocks": clocks})

    report = ExceptionAnalysisReport(total_launch_objects=len(launches), total_capture_objects=len(captures))
    possible = max(1, len(launches) * len(captures))
    seen: dict[tuple, int] = {}

    for idx, exc in enumerate(constraints.path_exceptions):
        matched_launch = [x for x in launches if _matches(exc.from_objects, x)]
        matched_capture = [x for x in captures if _matches(exc.to_objects, x)]
        potential_pairs = len(matched_launch) * len(matched_capture)
        fraction = potential_pairs / possible
        broad = fraction >= broad_fraction and potential_pairs > 0
        duplicate_of = seen.get(_exception_key(exc))
        seen.setdefault(_exception_key(exc), idx)
        row = {
            "index": idx,
            "kind": exc.kind,
            "check": exc.check,
            "cycles": exc.cycles,
            "from": exc.from_objects.to_dict() if exc.from_objects else None,
            "to": exc.to_objects.to_dict() if exc.to_objects else None,
            "matched_launch_objects": len(matched_launch),
            "matched_capture_objects": len(matched_capture),
            "potential_pairs": potential_pairs,
            "potential_pair_fraction": fraction,
            "broad": broad,
            "duplicate_of": duplicate_of,
            "sample_launch_objects": [x["name"] for x in matched_launch[:10]],
            "sample_capture_objects": [x["name"] for x in matched_capture[:10]],
        }
        report.exceptions.append(row)
        if potential_pairs == 0:
            report.findings.append(ExceptionFinding("ERROR", "DEAD_EXCEPTION", "timing exception matches zero structural launch/capture endpoint pairs", idx))
        if broad:
            report.findings.append(ExceptionFinding("WARNING", "BROAD_EXCEPTION", f"timing exception potentially covers {fraction*100:.1f}% of structural endpoint pairs", idx))
        if duplicate_of is not None:
            report.findings.append(ExceptionFinding("WARNING", "DUPLICATE_EXCEPTION", f"timing exception duplicates exception {duplicate_of}", idx))

    return report
