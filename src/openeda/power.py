from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import math


@dataclass
class VCDActivity:
    timescale_seconds: float
    duration_seconds: float
    toggles: int
    signals: int
    transition_density_hz: float
    average_activity_factor: float

    def to_dict(self) -> dict:
        return asdict(self)




@dataclass
class SAIFActivity:
    timescale_seconds: float
    duration_seconds: float
    toggles: int
    signals: int
    transition_density_hz: float
    average_activity_factor: float
    scopes: dict[str, dict] | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _saif_tokens(text: str) -> list[str]:
    import re
    return re.findall(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+', text)


def _saif_parse(tokens: list[str]):
    pos = 0
    def parse_one():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError("unexpected end of SAIF")
        tok = tokens[pos]; pos += 1
        if tok != "(":
            return tok.strip('"')
        items=[]
        while pos < len(tokens) and tokens[pos] != ")":
            items.append(parse_one())
        if pos >= len(tokens):
            raise ValueError("unterminated SAIF list")
        pos += 1
        return items
    roots=[]
    while pos < len(tokens):
        roots.append(parse_one())
    return roots


def parse_saif_activity(path: str | Path, *, clock_frequency_hz: float | None = None) -> SAIFActivity:
    """Parse a practical SAIF subset and aggregate toggle activity.

    Reads TIMESCALE, DURATION, and NET entries with TC counters. Hierarchical
    INSTANCE nesting is preserved by the S-expression parser but only aggregate
    activity is reported by this lightweight model.
    """
    roots=_saif_parse(_saif_tokens(Path(path).read_text(encoding="utf-8",errors="replace")))
    duration_raw=0.0; timescale=1e-9; toggles=0; signals=0
    unit_scale={"s":1.0,"ms":1e-3,"us":1e-6,"ns":1e-9,"ps":1e-12,"fs":1e-15}

    def visit(node):
        nonlocal duration_raw,timescale,toggles,signals
        if not isinstance(node,list) or not node:
            return
        head=str(node[0]).upper()
        if head=="TIMESCALE" and len(node)>=2:
            if len(node)>=3:
                value=float(node[1]); unit=str(node[2]).lower()
            else:
                token=str(node[1]).replace(" ","")
                import re
                m=re.fullmatch(r'([-+]?(?:\d+(?:\.\d*)?|\.\d+))(fs|ps|ns|us|ms|s)',token,re.I)
                if not m: raise ValueError(f"unsupported SAIF timescale: {token}")
                value=float(m.group(1)); unit=m.group(2).lower()
            if unit not in unit_scale: raise ValueError(f"unsupported SAIF timescale unit: {unit}")
            timescale=value*unit_scale[unit]
        elif head=="DURATION" and len(node)>=2:
            duration_raw=float(node[1])
        elif head=="NET":
            for entry in node[1:]:
                if isinstance(entry,list) and entry:
                    signals += 1
                    for metric in entry[1:]:
                        if isinstance(metric,list) and metric and str(metric[0]).upper()=="TC" and len(metric)>=2:
                            toggles += int(float(metric[1]))
                            break
        for child in node[1:]:
            if isinstance(child,list): visit(child)
    for root in roots: visit(root)
    duration=duration_raw*timescale
    density=toggles/duration if duration>0 else 0.0
    alpha=(toggles/(duration*clock_frequency_hz*signals)) if clock_frequency_hz and clock_frequency_hz>0 and duration>0 and signals else 0.0

    scopes: dict[str, dict] = {}
    def collect_instance(node, parent=""):
        if not isinstance(node, list) or len(node) < 2 or str(node[0]).upper() != "INSTANCE":
            return
        name = str(node[1])
        path_name = f"{parent}/{name}" if parent else name
        local_toggles = 0
        local_signals = 0
        children = []
        for child in node[2:]:
            if not isinstance(child, list) or not child:
                continue
            head = str(child[0]).upper()
            if head == "NET":
                for entry in child[1:]:
                    if not isinstance(entry, list) or not entry:
                        continue
                    local_signals += 1
                    for metric in entry[1:]:
                        if isinstance(metric, list) and metric and str(metric[0]).upper() == "TC" and len(metric) >= 2:
                            local_toggles += int(float(metric[1])); break
            elif head == "INSTANCE":
                children.append(child)
        local_density = local_toggles / duration if duration > 0 else 0.0
        local_alpha = (local_toggles/(duration*clock_frequency_hz*local_signals)) if clock_frequency_hz and clock_frequency_hz > 0 and duration > 0 and local_signals else 0.0
        scopes[path_name] = {
            "toggles": local_toggles,
            "signals": local_signals,
            "transition_density_hz": local_density,
            "average_activity_factor": local_alpha,
        }
        for child in children:
            collect_instance(child, path_name)

    def find_instances(node):
        if not isinstance(node, list):
            return
        if node and str(node[0]).upper() == "INSTANCE":
            collect_instance(node); return
        for child in node:
            if isinstance(child, list): find_instances(child)
    for root in roots:
        find_instances(root)
    return SAIFActivity(timescale,duration,toggles,signals,density,alpha,scopes or None)


@dataclass
class PowerEstimate:
    voltage: float
    frequency_hz: float
    effective_capacitance_f: float
    activity_factor: float
    dynamic_power_w: float
    static_power_w: float
    total_power_w: float

    def to_dict(self) -> dict:
        return asdict(self)


def _timescale_seconds(token: str) -> float:
    token = token.strip().replace(" ", "")
    units = {"s":1.0,"ms":1e-3,"us":1e-6,"ns":1e-9,"ps":1e-12,"fs":1e-15}
    for unit in sorted(units, key=len, reverse=True):
        if token.endswith(unit):
            return float(token[:-len(unit)]) * units[unit]
    raise ValueError(f"unsupported VCD timescale: {token}")


def _vcd_binary_key(value: str) -> str:
    """Canonicalize a binary VCD value without materializing its padded width."""
    if not value or any(bit not in "01xXzZ" for bit in value):
        return value
    value = value.lower()
    leading = value[0]
    if leading in "xz":
        return leading + value.lstrip(leading)
    shortened = value.lstrip("0")
    if not shortened:
        return "0"
    # Keep the distinction between 00x0 (zero-extended) and xxx0
    # (unknown-extended). Known leading ones are already unambiguous.
    return ("0" if shortened[0] in "xz" else "") + shortened


def parse_vcd_activity(path: str | Path, *, clock_frequency_hz: float | None = None) -> VCDActivity:
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    timescale = 1e-9
    ids: set[str] = set()
    toggles = 0
    last_values: dict[str, str] = {}
    last_time = 0
    in_timescale = False
    ts_parts: list[str] = []
    for raw in lines:
        line = raw.strip()
        if line.startswith("$timescale"):
            in_timescale = True; ts_parts = [line.replace("$timescale", "").replace("$end", "").strip()]
            if "$end" in line:
                in_timescale = False; timescale = _timescale_seconds("".join(ts_parts))
            continue
        if in_timescale:
            ts_parts.append(line.replace("$end", "").strip())
            if "$end" in line:
                in_timescale = False; timescale = _timescale_seconds("".join(ts_parts))
            continue
        if line.startswith("$var"):
            parts = line.split()
            if len(parts) >= 5: ids.add(parts[3])
            continue
        if line.startswith("#"):
            try: last_time = max(last_time, int(line[1:]))
            except ValueError: pass
            continue
        if not line or line.startswith("$"): continue
        ident = None; value = None
        if line[0] in "01xXzZ": value, ident = line[0], line[1:].strip()
        elif line[0] in "bBrR":
            parts = line.split()
            if len(parts) == 2: value, ident = parts[0][1:], parts[1]
        if ident and ident in ids:
            if value is not None and line[0] in "01xXzZbB":
                value = _vcd_binary_key(value)
            prev = last_values.get(ident)
            if prev is not None and prev != value: toggles += 1
            last_values[ident] = value or "x"
    duration = last_time * timescale
    density = (toggles / duration) if duration > 0 else 0.0
    if clock_frequency_hz and clock_frequency_hz > 0 and ids:
        alpha = toggles / (duration * clock_frequency_hz * len(ids)) if duration > 0 else 0.0
    else:
        alpha = 0.0
    return VCDActivity(timescale, duration, toggles, len(ids), density, alpha)


def estimate_dynamic_power(*, voltage: float, frequency_hz: float, effective_capacitance_f: float, activity_factor: float, static_power_w: float = 0.0) -> PowerEstimate:
    if voltage <= 0 or frequency_hz < 0 or effective_capacitance_f < 0 or activity_factor < 0:
        raise ValueError("power inputs must be non-negative and voltage must be > 0")
    dynamic = activity_factor * effective_capacitance_f * voltage * voltage * frequency_hz
    return PowerEstimate(voltage, frequency_hz, effective_capacitance_f, activity_factor, dynamic, static_power_w, dynamic + static_power_w)


def estimate_hierarchical_power(
    activity: SAIFActivity,
    *,
    voltage: float,
    frequency_hz: float,
    capacitance_by_scope_f: dict[str, float],
    static_power_by_scope_w: dict[str, float] | None = None,
    default_activity_factor: float = 0.1,
) -> dict:
    """Estimate power per SAIF instance scope using user-supplied effective C.

    This preserves hierarchy in the activity source while keeping the electrical
    model explicit: OpenEDA does not invent per-instance capacitance.  Missing
    activity scopes use ``default_activity_factor``.
    """
    if voltage < 0 or frequency_hz < 0 or default_activity_factor < 0:
        raise ValueError("power inputs cannot be negative")
    static_power_by_scope_w = static_power_by_scope_w or {}
    scopes = activity.scopes or {}
    rows: dict[str, dict] = {}
    total_dynamic = 0.0
    total_static = 0.0
    for scope, cap in sorted(capacitance_by_scope_f.items()):
        if cap < 0:
            raise ValueError(f"negative effective capacitance for scope {scope}")
        alpha = float(scopes.get(scope, {}).get("average_activity_factor", 0.0))
        if alpha <= 0:
            alpha = default_activity_factor
        static = float(static_power_by_scope_w.get(scope, 0.0))
        estimate = estimate_dynamic_power(
            voltage=voltage, frequency_hz=frequency_hz, effective_capacitance_f=float(cap),
            activity_factor=alpha, static_power_w=static,
        )
        rows[scope] = estimate.to_dict()
        total_dynamic += estimate.dynamic_power_w
        total_static += estimate.static_power_w
    return {
        "schema": "openeda-hierarchical-power-v1",
        "voltage": voltage,
        "frequency_hz": frequency_hz,
        "scopes": rows,
        "total_dynamic_power_w": total_dynamic,
        "total_static_power_w": total_static,
        "total_power_w": total_dynamic + total_static,
        "activity_source": "SAIF",
    }


def _engineering_unit_scale(unit: str | None, *, kind: str) -> float:
    if not unit:
        return 1.0
    import re
    token = str(unit).strip().replace(" ", "")
    m = re.fullmatch(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))([a-zA-Z]+)", token)
    if not m:
        raise ValueError(f"unsupported {kind} unit: {unit}")
    value = float(m.group(1)); suffix = m.group(2).lower()
    if kind == "capacitance":
        scales = {"f":1.0,"mf":1e-3,"uf":1e-6,"nf":1e-9,"pf":1e-12,"ff":1e-15}
    elif kind == "power":
        scales = {"w":1.0,"mw":1e-3,"uw":1e-6,"nw":1e-9,"pw":1e-12}
    else:
        raise ValueError(f"unknown engineering unit kind: {kind}")
    if suffix not in scales:
        raise ValueError(f"unsupported {kind} unit: {unit}")
    return value * scales[suffix]


def derive_hierarchical_capacitance(
    netlist,
    timing_library,
    *,
    spef=None,
    hierarchy_separator: str = "/",
    root_scope: str | None = None,
    include_pin_capacitance: bool = True,
    include_spef_capacitance: bool = True,
) -> dict:
    """Derive an explicit per-scope capacitance/leakage map from design data.

    Cell input-pin capacitance is accumulated in the owning hierarchical scope.
    When SPEF is supplied, each net's extracted capacitance is attributed to the
    scope of its driving cell (or the root scope for a primary-input driven net).
    This is an accounting model for hierarchical power estimation; it is not a
    replacement for signoff vector-based power analysis.
    """
    from collections import defaultdict

    root = root_scope or getattr(netlist, "name", "top")
    cap_scale = _engineering_unit_scale(getattr(timing_library, "capacitive_load_unit", None), kind="capacitance")
    leakage_scale = _engineering_unit_scale(getattr(timing_library, "leakage_power_unit", None) or getattr(timing_library, "power_unit", None), kind="power")
    caps = defaultdict(float)
    leakage = defaultdict(float)
    cell_rows: dict[str, dict] = {}
    net_owner: dict[str, str] = {}

    def scope_of(cell_name: str) -> str:
        if hierarchy_separator and hierarchy_separator in cell_name:
            parent = cell_name.rsplit(hierarchy_separator, 1)[0]
            if parent == root or parent.startswith(root + hierarchy_separator):
                return parent
            return root + hierarchy_separator + parent
        return root

    # Primary input nets are owned by the root until a cell driver overrides them.
    for port in netlist.ports.values():
        if port.direction == "input":
            net_owner[port.net] = root

    for cell in netlist.cells.values():
        scope = scope_of(cell.name)
        model = timing_library.cells.get(cell.type)
        pin_cap = 0.0
        cell_leak = 0.0
        if model is not None:
            if include_pin_capacitance:
                for pin, direction in model.pin_directions.items():
                    if direction == "input" and pin in cell.connections:
                        pin_cap += float(model.pin_capacitance.get(pin, 0.0)) * cap_scale
                caps[scope] += pin_cap
            if model.leakage_power is not None:
                cell_leak = float(model.leakage_power) * leakage_scale
                leakage[scope] += cell_leak
        ct = netlist.cell_types.get(cell.type)
        if ct is not None:
            for pin in ct.outputs:
                if pin in cell.connections:
                    net_owner[cell.connections[pin]] = scope
        cell_rows[cell.name] = {
            "scope": scope,
            "type": cell.type,
            "input_pin_capacitance_f": pin_cap,
            "leakage_power_w": cell_leak,
            "library_cell_found": model is not None,
        }

    spef_total = 0.0
    spef_unowned: list[str] = []
    if spef is not None and include_spef_capacitance:
        for net_name, parasitic in spef.nets.items():
            cap = float(parasitic.capacitance_f)
            owner = net_owner.get(net_name)
            if owner is None:
                # Best effort for hierarchical SPEF names: net scope before final '/'.
                if hierarchy_separator and hierarchy_separator in net_name:
                    parent = net_name.rsplit(hierarchy_separator, 1)[0]
                    owner = parent if parent == root or parent.startswith(root + hierarchy_separator) else root + hierarchy_separator + parent
                else:
                    owner = root
                spef_unowned.append(net_name)
            caps[owner] += cap
            spef_total += cap

    return {
        "schema": "openeda-hierarchical-capacitance-v1",
        "root_scope": root,
        "hierarchy_separator": hierarchy_separator,
        "capacitance_by_scope_f": dict(sorted(caps.items())),
        "static_power_by_scope_w": dict(sorted(leakage.items())),
        "cell_accounting": dict(sorted(cell_rows.items())),
        "totals": {
            "effective_capacitance_f": sum(caps.values()),
            "library_input_pin_capacitance_f": sum(row["input_pin_capacitance_f"] for row in cell_rows.values()),
            "spef_capacitance_f": spef_total,
            "library_leakage_power_w": sum(leakage.values()),
        },
        "spef_unowned_nets": sorted(spef_unowned),
        "model": "hierarchical accounting from Liberty pin capacitance/leakage plus optional SPEF net capacitance; non-signoff",
    }
