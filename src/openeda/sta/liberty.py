from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

from .library import PowerArc, TimingArc, TimingCell, TimingCheck, TimingLibrary, TimingTable


_TOKEN_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|/\*.*?\*/|//[^\n]*|[(){}:,;]|[^\s(){}:,;]+',
    re.DOTALL,
)
_NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")


@dataclass
class LibertyCall:
    name: str
    args: list[str]


@dataclass
class LibertyGroup:
    name: str
    args: list[str] = field(default_factory=list)
    attrs: dict[str, str] = field(default_factory=dict)
    calls: list[LibertyCall] = field(default_factory=list)
    groups: list["LibertyGroup"] = field(default_factory=list)

    def children(self, name: str) -> list["LibertyGroup"]:
        return [group for group in self.groups if group.name == name]

    def calls_named(self, name: str) -> list[LibertyCall]:
        return [call for call in self.calls if call.name == name]


class _Parser:
    def __init__(self, text: str):
        self.tokens = [tok for tok in _TOKEN_RE.findall(text) if not tok.startswith("/*") and not tok.startswith("//")]
        self.pos = 0

    def _peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _take(self, expected: str | None = None) -> str:
        if self.pos >= len(self.tokens):
            raise ValueError("unexpected end of Liberty file")
        token = self.tokens[self.pos]
        self.pos += 1
        if expected is not None and token != expected:
            raise ValueError(f"expected {expected!r}, got {token!r}")
        return token

    def parse(self) -> list[LibertyGroup]:
        groups: list[LibertyGroup] = []
        while self._peek() is not None:
            member = self._parse_member()
            if isinstance(member, LibertyGroup):
                groups.append(member)
        return groups

    def _parse_member(self) -> LibertyGroup | LibertyCall | tuple[str, str]:
        name = self._take()
        nxt = self._peek()
        if nxt == ":":
            self._take(":")
            value_tokens: list[str] = []
            while self._peek() not in {";", None}:
                value_tokens.append(self._take())
            self._take(";")
            return name, " ".join(value_tokens)

        if nxt != "(":
            raise ValueError(f"expected ':' or '(' after Liberty identifier {name!r}")

        self._take("(")
        args: list[str] = []
        depth = 1
        current: list[str] = []
        while depth:
            token = self._take()
            if token == "(":
                depth += 1; current.append(token)
            elif token == ")":
                depth -= 1
                if depth == 0:
                    if current: args.append(" ".join(current).strip())
                    break
                current.append(token)
            elif token == "," and depth == 1:
                args.append(" ".join(current).strip()); current = []
            else:
                current.append(token)

        if self._peek() == ";":
            self._take(";")
            return LibertyCall(name, args)

        self._take("{")
        group = LibertyGroup(name=name, args=args)
        while self._peek() != "}":
            if self._peek() is None:
                raise ValueError(f"unterminated Liberty group {name}")
            member = self._parse_member()
            if isinstance(member, LibertyGroup): group.groups.append(member)
            elif isinstance(member, LibertyCall): group.calls.append(member)
            else:
                key, value = member; group.attrs[key] = value
        self._take("}")
        return group


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return bytes(value[1:-1], "utf-8").decode("unicode_escape")
    return value


def _arg_name(group: LibertyGroup) -> str:
    if not group.args:
        raise ValueError(f"Liberty {group.name} group is missing a name")
    return _unquote(group.args[0]).strip()


def _numbers(text: str) -> list[float]:
    return [float(match.group(0)) for match in _NUMBER_RE.finditer(_unquote(text))]


def _call_numbers(group: LibertyGroup, name: str) -> list[float]:
    result: list[float] = []
    for call in group.calls_named(name):
        for arg in call.args:
            result.extend(_numbers(arg))
    if name in group.attrs:
        result.extend(_numbers(group.attrs[name]))
    return result


def _table_numbers(group: LibertyGroup, names: set[str]) -> list[float]:
    result: list[float] = []
    for child in group.groups:
        if child.name not in names:
            continue
        result.extend(_call_numbers(child, "values"))
    return result


def _delay_range(group: LibertyGroup, scale: float) -> tuple[float, float]:
    values = _table_numbers(group, {"cell_rise", "cell_fall"})
    for key in ("intrinsic_rise", "intrinsic_fall"):
        if key in group.attrs: values.extend(_numbers(group.attrs[key]))
    if not values: return 0.0, 0.0
    return min(values) * scale, max(values) * scale


def _constraint_value(group: LibertyGroup, scale: float) -> float:
    values = _table_numbers(group, {"rise_constraint", "fall_constraint"})
    if not values:
        for key in ("constraint", "rise_constraint", "fall_constraint"):
            if key in group.attrs: values.extend(_numbers(group.attrs[key]))
    return (max(values) if values else 0.0) * scale


def _time_unit_ns(library: LibertyGroup) -> float:
    raw = _unquote(library.attrs.get("time_unit", '"1ns"')).replace(" ", "")
    match = re.fullmatch(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))(fs|ps|ns|us|ms|s)", raw, re.I)
    if not match: raise ValueError(f"unsupported Liberty time_unit: {raw}")
    value = float(match.group(1)); unit = match.group(2).lower()
    to_ns = {"fs":1e-6,"ps":1e-3,"ns":1.0,"us":1e3,"ms":1e6,"s":1e9}
    return value * to_ns[unit]


def _cap_unit(library: LibertyGroup) -> str | None:
    calls = library.calls_named("capacitive_load_unit")
    if not calls or len(calls[0].args) < 2:
        return None
    return f"{_unquote(calls[0].args[0]).strip()}{_unquote(calls[0].args[1]).strip()}"


def _unit_attr(library: LibertyGroup, name: str) -> str | None:
    raw = library.attrs.get(name)
    return _unquote(raw).strip() if raw is not None else None


def _group_values(group: LibertyGroup, names: set[str]) -> tuple[float, ...]:
    values: list[float] = []
    for child in group.groups:
        if child.name in names:
            values.extend(_call_numbers(child, "values"))
            if "values" in child.attrs:
                values.extend(_numbers(child.attrs["values"]))
    return tuple(values)


def _templates(root: LibertyGroup) -> dict[str, LibertyGroup]:
    kinds = {"lu_table_template", "power_lut_template", "output_current_template"}
    return {_arg_name(g): g for g in root.groups if g.name in kinds and g.args}


def _index(group: LibertyGroup, template: LibertyGroup | None, which: int) -> tuple[float, ...]:
    name = f"index_{which}"
    values = _call_numbers(group, name)
    if not values and template is not None:
        values = _call_numbers(template, name)
    return tuple(values)


def _variables(template: LibertyGroup | None) -> tuple[str, ...]:
    if template is None:
        return ()
    result: list[str] = []
    for i in (1, 2):
        key = f"variable_{i}"
        if key in template.attrs:
            result.append(_unquote(template.attrs[key]).strip())
    return tuple(result)


def _table_from_group(group: LibertyGroup, templates: dict[str, LibertyGroup], scale: float) -> TimingTable | None:
    template_name = _unquote(group.args[0]).strip() if group.args else None
    template = templates.get(template_name) if template_name and template_name != "scalar" else None
    variables = _variables(template)
    idx1 = _index(group, template, 1)
    idx2 = _index(group, template, 2)
    def scale_axis(axis, variable):
        if variable and ("transition" in variable or variable.endswith("time")):
            return tuple(x * scale for x in axis)
        return axis
    idx1 = scale_axis(idx1, variables[0] if len(variables) > 0 else None)
    idx2 = scale_axis(idx2, variables[1] if len(variables) > 1 else None)
    raw_rows: list[list[float]] = []
    for call in group.calls_named("values"):
        for arg in call.args:
            nums = _numbers(arg)
            if nums: raw_rows.append(nums)
    if not raw_rows and "values" in group.attrs:
        nums = _numbers(group.attrs["values"])
        if nums: raw_rows.append(nums)
    if not raw_rows:
        return None
    # Scalar envelopes from older demo libs intentionally remain static delays.
    if not idx1 and not idx2:
        return None

    if idx1 and idx2:
        flat = [x for row in raw_rows for x in row]
        width = len(idx2)
        needed = len(idx1) * width
        if len(flat) < needed:
            raise ValueError(f"Liberty table {group.name} has {len(flat)} values, expected {needed}")
        rows = tuple(tuple(flat[r*width + c] * scale for c in range(width)) for r in range(len(idx1)))
    elif idx1:
        flat = [x for row in raw_rows for x in row]
        if len(flat) < len(idx1):
            raise ValueError(f"Liberty table {group.name} has {len(flat)} values, expected {len(idx1)}")
        rows = (tuple(x * scale for x in flat[:len(idx1)]),)
    else:
        rows = tuple(tuple(x * scale for x in row) for row in raw_rows)
    return TimingTable(variables=variables, index_1=idx1, index_2=idx2, values=rows, name=group.name)


def _tables(group: LibertyGroup, names: set[str], templates: dict[str, LibertyGroup], scale: float) -> tuple[TimingTable, ...]:
    result: list[TimingTable] = []
    for child in group.groups:
        if child.name in names:
            table = _table_from_group(child, templates, scale)
            if table is not None: result.append(table)
    return tuple(result)


def _power_table_from_group(group: LibertyGroup, templates: dict[str, LibertyGroup], time_scale: float) -> TimingTable | None:
    template_name = _unquote(group.args[0]).strip() if group.args else None
    template = templates.get(template_name) if template_name and template_name != "scalar" else None
    variables = _variables(template)
    idx1 = _index(group, template, 1)
    idx2 = _index(group, template, 2)

    def scale_axis(axis, variable):
        if variable and ("transition" in variable or variable.endswith("time")):
            return tuple(x * time_scale for x in axis)
        return axis

    idx1 = scale_axis(idx1, variables[0] if len(variables) > 0 else None)
    idx2 = scale_axis(idx2, variables[1] if len(variables) > 1 else None)
    raw_rows: list[list[float]] = []
    for call in group.calls_named("values"):
        for arg in call.args:
            nums = _numbers(arg)
            if nums:
                raw_rows.append(nums)
    if not raw_rows and "values" in group.attrs:
        nums = _numbers(group.attrs["values"])
        if nums:
            raw_rows.append(nums)
    if not raw_rows or (not idx1 and not idx2):
        return None
    if idx1 and idx2:
        flat = [x for row in raw_rows for x in row]
        width = len(idx2)
        needed = len(idx1) * width
        if len(flat) < needed:
            raise ValueError(f"Liberty power table {group.name} has {len(flat)} values, expected {needed}")
        rows = tuple(tuple(flat[r*width + c] for c in range(width)) for r in range(len(idx1)))
    elif idx1:
        flat = [x for row in raw_rows for x in row]
        if len(flat) < len(idx1):
            raise ValueError(f"Liberty power table {group.name} has {len(flat)} values, expected {len(idx1)}")
        rows = (tuple(flat[:len(idx1)]),)
    else:
        rows = tuple(tuple(x for x in row) for row in raw_rows)
    return TimingTable(variables=variables, index_1=idx1, index_2=idx2, values=rows, name=group.name)


def _power_tables(group: LibertyGroup, names: set[str], templates: dict[str, LibertyGroup], time_scale: float) -> tuple[TimingTable, ...]:
    result: list[TimingTable] = []
    for child in group.groups:
        if child.name in names:
            table = _power_table_from_group(child, templates, time_scale)
            if table is not None:
                result.append(table)
    return tuple(result)


def _merge_arcs(arcs: list[TimingArc]) -> list[TimingArc]:
    # Keep distinct conditional arcs separate.  Two arcs with different Liberty
    # ``when`` predicates describe different functional modes and must not be
    # collapsed into one unconditional timing envelope.
    merged: dict[tuple[str,str,str,str|None], TimingArc] = {}
    for arc in arcs:
        key = (arc.src, arc.dst, arc.kind, arc.when)
        if key not in merged:
            merged[key] = arc; continue
        old = merged[key]
        merged[key] = TimingArc(
            arc.src, arc.dst, max(old.delay, arc.delay), min(old.early_delay, arc.early_delay), arc.kind,
            old.delay_tables + arc.delay_tables,
            old.transition_tables + arc.transition_tables,
            arc.when,
        )
    return [merged[k] for k in sorted(merged, key=lambda k: (k[0], k[1], k[2], k[3] or ""))]


def parse_liberty(path: str | Path) -> TimingLibrary:
    """Parse a practical dependency-free Liberty timing subset.

    In addition to scalar timing, v1.4 preserves one- and two-dimensional
    timing tables plus Liberty internal/leakage power characterization.
    """
    p = Path(path)
    roots = _Parser(p.read_text(encoding="utf-8")).parse()
    libraries = [group for group in roots if group.name == "library"]
    if not libraries: raise ValueError(f"{p}: no library(...) group found")
    if len(libraries) > 1: raise ValueError(f"{p}: multiple library groups are not supported in one file")
    root = libraries[0]
    scale = _time_unit_ns(root)
    templates = _templates(root)

    cells: dict[str, TimingCell] = {}
    for cell_group in root.children("cell"):
        cell_name = _arg_name(cell_group)
        pin_directions: dict[str,str] = {}
        pin_capacitance: dict[str,float] = {}
        pin_functions: dict[str,str] = {}
        arcs: list[TimingArc] = []
        checks: list[TimingCheck] = []
        internal_power: list[PowerArc] = []
        leakage_values: list[float] = []
        min_pulse_width: dict[str, dict[str, float]] = {}
        min_period: dict[str, float] = {}
        if "cell_leakage_power" in cell_group.attrs:
            leakage_values.extend(_numbers(cell_group.attrs["cell_leakage_power"]))
        for leakage in cell_group.children("leakage_power"):
            if "value" in leakage.attrs:
                leakage_values.extend(_numbers(leakage.attrs["value"]))

        for pin_group in cell_group.children("pin"):
            pin_name = _arg_name(pin_group)
            direction = _unquote(pin_group.attrs.get("direction", "")).strip()
            if direction: pin_directions[pin_name] = direction
            function = _unquote(pin_group.attrs.get("function", "")).strip()
            if function: pin_functions[pin_name] = function
            caps: list[float] = []
            for key in ("capacitance", "rise_capacitance", "fall_capacitance"):
                if key in pin_group.attrs: caps.extend(_numbers(pin_group.attrs[key]))
            if caps: pin_capacitance[pin_name] = max(caps)
            pulse: dict[str, float] = {}
            if "min_pulse_width_high" in pin_group.attrs:
                vals = _numbers(pin_group.attrs["min_pulse_width_high"])
                if vals: pulse["high"] = max(vals) * scale
            if "min_pulse_width_low" in pin_group.attrs:
                vals = _numbers(pin_group.attrs["min_pulse_width_low"])
                if vals: pulse["low"] = max(vals) * scale
            if pulse: min_pulse_width[pin_name] = pulse
            if "minimum_period" in pin_group.attrs:
                vals = _numbers(pin_group.attrs["minimum_period"])
                if vals: min_period[pin_name] = max(vals) * scale

            for power in pin_group.children("internal_power"):
                related = _unquote(power.attrs.get("related_pin", "")).strip() or None
                when = _unquote(power.attrs.get("when", "")).strip() or None
                internal_power.append(PowerArc(
                    related_pin=related,
                    when=when,
                    rise_values=_group_values(power, {"rise_power"}),
                    fall_values=_group_values(power, {"fall_power"}),
                    rise_tables=_power_tables(power, {"rise_power"}, templates, scale),
                    fall_tables=_power_tables(power, {"fall_power"}, templates, scale),
                ))

            for timing in pin_group.children("timing"):
                related_raw = _unquote(timing.attrs.get("related_pin", "")).strip()
                if not related_raw: continue
                related_pins = related_raw.split()
                timing_type = _unquote(timing.attrs.get("timing_type", "combinational")).strip()
                when = _unquote(timing.attrs.get("when", "")).strip() or None

                if timing_type.startswith("setup_"):
                    value = _constraint_value(timing, scale)
                    tables = _tables(timing, {"rise_constraint","fall_constraint"}, templates, scale)
                    for clock_pin in related_pins:
                        checks.append(TimingCheck(pin_name, clock_pin, "setup", value, tables, when))
                    continue
                if timing_type.startswith("hold_"):
                    value = _constraint_value(timing, scale)
                    tables = _tables(timing, {"rise_constraint","fall_constraint"}, templates, scale)
                    for clock_pin in related_pins:
                        checks.append(TimingCheck(pin_name, clock_pin, "hold", value, tables, when))
                    continue

                if timing_type.startswith("recovery_"):
                    value = _constraint_value(timing, scale)
                    tables = _tables(timing, {"rise_constraint","fall_constraint"}, templates, scale)
                    for clock_pin in related_pins:
                        checks.append(TimingCheck(pin_name, clock_pin, "recovery", value, tables, when))
                    continue
                if timing_type.startswith("removal_"):
                    value = _constraint_value(timing, scale)
                    tables = _tables(timing, {"rise_constraint","fall_constraint"}, templates, scale)
                    for clock_pin in related_pins:
                        checks.append(TimingCheck(pin_name, clock_pin, "removal", value, tables, when))
                    continue

                early, late = _delay_range(timing, scale)
                delay_tables = _tables(timing, {"cell_rise","cell_fall"}, templates, scale)
                transition_tables = _tables(timing, {"rise_transition","fall_transition"}, templates, scale)
                if timing_type in {"rising_edge", "falling_edge"}: kind = "clock_to_q"
                elif timing_type.startswith("combinational") or not timing_type: kind = "combinational"
                else: continue
                for src in related_pins:
                    arcs.append(TimingArc(src, pin_name, late, early, kind, delay_tables, transition_tables, when))

        cells[cell_name] = TimingCell(
            name=cell_name,
            arcs=_merge_arcs(arcs),
            checks=checks,
            pin_directions=pin_directions,
            pin_capacitance=pin_capacitance,
            pin_functions=pin_functions,
            leakage_power=max(leakage_values) if leakage_values else None,
            internal_power=internal_power,
            min_pulse_width=min_pulse_width,
            min_period=min_period,
        )

    if not cells: raise ValueError(f"{p}: Liberty file contains no cell groups")
    return TimingLibrary(
        cells, source=str(p), time_unit_ns=scale, capacitive_load_unit=_cap_unit(root),
        power_unit=_unit_attr(root, "power_unit"), leakage_power_unit=_unit_attr(root, "leakage_power_unit"),
    )
