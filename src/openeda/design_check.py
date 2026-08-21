from __future__ import annotations

from dataclasses import dataclass, field

from .def_parser import DEFDatabase
from .lef import LEFDatabase
from .netlist import Netlist
from .sdc import SDCConstraints, validate_sdc
from .spef import SPEFParasitics
from .sta import TimingLibrary


_SEVERITY_ORDER = {"INFO": 0, "WARNING": 1, "ERROR": 2, "FATAL": 3}


@dataclass(frozen=True)
class DesignFinding:
    severity: str
    code: str
    message: str
    object: str | None = None

    def to_dict(self) -> dict:
        return {"severity": self.severity, "code": self.code, "message": self.message, **({"object": self.object} if self.object else {})}


@dataclass
class DesignCheckReport:
    findings: list[DesignFinding] = field(default_factory=list)
    inputs: dict = field(default_factory=dict)

    @property
    def ready(self) -> bool:
        return not any(_SEVERITY_ORDER.get(x.severity, 0) >= _SEVERITY_ORDER["ERROR"] for x in self.findings)

    def to_dict(self) -> dict:
        counts = {k: sum(x.severity == k for x in self.findings) for k in _SEVERITY_ORDER}
        return {
            "schema": "openeda-design-check-v1",
            "ready": self.ready,
            "summary": {"findings": len(self.findings), **{k.lower(): v for k, v in counts.items()}},
            "inputs": self.inputs,
            "findings": [x.to_dict() for x in sorted(self.findings, key=lambda x: (-_SEVERITY_ORDER.get(x.severity, 0), x.code, x.object or ""))],
        }


def analyze_design_consistency(
    netlist: Netlist,
    *,
    library: TimingLibrary | None = None,
    lef: LEFDatabase | None = None,
    deffile: DEFDatabase | None = None,
    spef: SPEFParasitics | None = None,
    constraints: SDCConstraints | None = None,
) -> DesignCheckReport:
    findings: list[DesignFinding] = []
    used_types = sorted({c.type for c in netlist.cells.values()})

    if library is not None:
        for cell_type in used_types:
            if cell_type not in library.cells:
                findings.append(DesignFinding("ERROR", "LIBERTY_CELL_MISSING", f"cell type {cell_type} is used by the netlist but missing from the timing library", cell_type))
        for name, cell in netlist.cells.items():
            tcell = library.cells.get(cell.type)
            if not tcell:
                continue
            modeled = set(tcell.pin_directions) | {a.src for a in tcell.arcs} | {a.dst for a in tcell.arcs}
            modeled |= {c.data_pin for c in tcell.checks} | {c.clock_pin for c in tcell.checks}
            for pin in cell.connections:
                if modeled and pin not in modeled:
                    findings.append(DesignFinding("WARNING", "LIBERTY_PIN_UNMODELED", f"pin {pin} has no Liberty timing/direction model on {cell.type}", f"{name}/{pin}"))

    if lef is not None:
        for cell_type in used_types:
            if cell_type not in lef.macros:
                findings.append(DesignFinding("ERROR", "LEF_MACRO_MISSING", f"cell type {cell_type} is used by the netlist but missing from LEF", cell_type))
        for name, cell in netlist.cells.items():
            macro = lef.macros.get(cell.type)
            if not macro:
                continue
            macro_pins = {p.name for p in macro.pins}
            for pin in cell.connections:
                if macro_pins and pin not in macro_pins:
                    findings.append(DesignFinding("ERROR", "LEF_PIN_MISSING", f"connected netlist pin {pin} is missing from LEF macro {cell.type}", f"{name}/{pin}"))

    if deffile is not None:
        for name, comp in sorted(deffile.components.items()):
            logical = netlist.cells.get(name)
            if logical is None:
                findings.append(DesignFinding("ERROR", "DEF_COMPONENT_UNKNOWN", "DEF component has no logical netlist instance", name))
            elif logical.type != comp.macro:
                findings.append(DesignFinding("ERROR", "DEF_MACRO_MISMATCH", f"DEF macro {comp.macro} differs from netlist cell type {logical.type}", name))
        for name in sorted(set(netlist.cells) - set(deffile.components)):
            findings.append(DesignFinding("WARNING", "DEF_COMPONENT_MISSING", "logical instance is absent from DEF", name))
        for name, pin in sorted(deffile.pins.items()):
            logical = netlist.ports.get(name)
            if logical is None:
                findings.append(DesignFinding("WARNING", "DEF_PIN_UNKNOWN", "DEF pin has no logical top-level port", name))
            elif pin.net and pin.net != logical.net:
                findings.append(DesignFinding("WARNING", "DEF_PIN_NET_MISMATCH", f"DEF pin net {pin.net} differs from logical net {logical.net}", name))

    if spef is not None:
        for name in sorted(set(spef.nets) - netlist.nets):
            findings.append(DesignFinding("WARNING", "SPEF_NET_UNKNOWN", "SPEF parasitic net is not present in the logical netlist", name))
        missing = sorted(netlist.nets - set(spef.nets))
        if missing:
            findings.append(DesignFinding("INFO", "SPEF_COVERAGE", f"{len(missing)} logical nets have no SPEF D_NET entry; this can be expected for ideal/unrouted/global nets"))

    if constraints is not None:
        validation = validate_sdc(constraints, netlist)
        findings.extend(DesignFinding("ERROR", "SDC_OBJECT_INVALID", x) for x in validation.errors)
        findings.extend(DesignFinding("WARNING", "SDC_WARNING", x) for x in validation.warnings)

    if not findings:
        findings.append(DesignFinding("INFO", "CONSISTENT", "no cross-view consistency issue was detected by the available OpenEDA checks"))

    inputs = {
        "netlist": netlist.name,
        "library": library.source if library is not None else None,
        "lef": lef.path if lef is not None else None,
        "def": deffile.path if deffile is not None else None,
        "spef": spef.source if spef is not None else None,
        "sdc": constraints is not None,
    }
    return DesignCheckReport(findings, inputs)
