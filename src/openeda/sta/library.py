from __future__ import annotations

from dataclasses import dataclass, field
import bisect
import json
from pathlib import Path

from .conditions import evaluate_condition


def _bracket(axis: tuple[float, ...], value: float) -> tuple[int, int, float]:
    """Return clamped interpolation indices and fraction for a monotonic axis."""
    if not axis:
        return 0, 0, 0.0
    if len(axis) == 1 or value <= axis[0]:
        return 0, 0, 0.0
    if value >= axis[-1]:
        last = len(axis) - 1
        return last, last, 0.0
    hi = bisect.bisect_right(axis, value)
    lo = hi - 1
    span = axis[hi] - axis[lo]
    return lo, hi, 0.0 if span == 0 else (value - axis[lo]) / span


@dataclass(frozen=True)
class TimingTable:
    """Dependency-free scalar/1-D/2-D Liberty lookup table.

    Values are stored row-major: index_1 selects rows and index_2 selects columns.
    Lookup clamps outside the characterized range, matching the safe behavior
    expected from a lightweight timing estimator.
    """

    variables: tuple[str, ...] = ()
    index_1: tuple[float, ...] = ()
    index_2: tuple[float, ...] = ()
    values: tuple[tuple[float, ...], ...] = ()
    name: str | None = None

    def lookup(self, *coords: float) -> float:
        if not self.values:
            raise ValueError("timing table has no values")
        if not self.index_1:
            flat = [v for row in self.values for v in row]
            return max(flat)

        x = float(coords[0] if coords else self.index_1[0])
        x0, x1, tx = _bracket(self.index_1, x)
        if not self.index_2:
            row = self.values[0] if len(self.values) == 1 else tuple(r[0] for r in self.values)
            y0 = row[min(x0, len(row) - 1)]
            y1 = row[min(x1, len(row) - 1)]
            return y0 + (y1 - y0) * tx

        y = float(coords[1] if len(coords) > 1 else self.index_2[0])
        y0i, y1i, ty = _bracket(self.index_2, y)

        def at(i: int, j: int) -> float:
            i = min(i, len(self.values) - 1)
            row = self.values[i]
            j = min(j, len(row) - 1)
            return row[j]

        q00 = at(x0, y0i)
        q10 = at(x1, y0i)
        q01 = at(x0, y1i)
        q11 = at(x1, y1i)
        a = q00 + (q10 - q00) * tx
        b = q01 + (q11 - q01) * tx
        return a + (b - a) * ty

    def lookup_named(self, values: dict[str, float]) -> float:
        coords = [float(values.get(var, 0.0)) for var in self.variables]
        return self.lookup(*coords)

    def to_dict(self) -> dict:
        return {
            **({"name": self.name} if self.name else {}),
            "variables": list(self.variables),
            "index_1": list(self.index_1),
            "index_2": list(self.index_2),
            "values": [list(row) for row in self.values],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TimingTable":
        return cls(
            variables=tuple(str(x) for x in data.get("variables", [])),
            index_1=tuple(float(x) for x in data.get("index_1", [])),
            index_2=tuple(float(x) for x in data.get("index_2", [])),
            values=tuple(tuple(float(x) for x in row) for row in data.get("values", [])),
            name=data.get("name"),
        )


@dataclass(frozen=True)
class TimingArc:
    src: str
    dst: str
    delay: float
    min_delay: float | None = None
    kind: str = "combinational"
    delay_tables: tuple[TimingTable, ...] = ()
    transition_tables: tuple[TimingTable, ...] = ()
    when: str | None = None

    @property
    def early_delay(self) -> float:
        return self.delay if self.min_delay is None else self.min_delay

    def evaluate(self, *, input_slew: float = 0.0, output_load: float = 0.0) -> tuple[float, float, float]:
        """Return (early delay, late delay, output slew) at the operating point."""
        env = {
            "input_net_transition": input_slew,
            "total_output_net_capacitance": output_load,
            "constrained_pin_transition": input_slew,
            "related_pin_transition": input_slew,
        }
        delays = [table.lookup_named(env) for table in self.delay_tables]
        if delays:
            early, late = min(delays), max(delays)
        else:
            early, late = self.early_delay, self.delay
        transitions = [table.lookup_named(env) for table in self.transition_tables]
        output_slew = max(transitions) if transitions else max(0.0, input_slew)
        return early, late, output_slew


@dataclass(frozen=True)
class TimingCheck:
    data_pin: str
    clock_pin: str
    kind: str
    value: float
    constraint_tables: tuple[TimingTable, ...] = ()
    when: str | None = None

    def evaluate(self, *, data_slew: float = 0.0, clock_slew: float = 0.0) -> float:
        if not self.constraint_tables:
            return self.value
        env = {
            "constrained_pin_transition": data_slew,
            "input_net_transition": data_slew,
            "related_pin_transition": clock_slew,
        }
        return max(table.lookup_named(env) for table in self.constraint_tables)


@dataclass(frozen=True)
class PowerArc:
    related_pin: str | None = None
    when: str | None = None
    rise_values: tuple[float, ...] = ()
    fall_values: tuple[float, ...] = ()
    rise_tables: tuple[TimingTable, ...] = ()
    fall_tables: tuple[TimingTable, ...] = ()

    def evaluate(self, *, input_slew: float = 0.0, output_load: float = 0.0) -> dict[str, float]:
        env = {
            "input_transition_time": input_slew,
            "input_net_transition": input_slew,
            "total_output_net_capacitance": output_load,
            "related_pin_transition": input_slew,
        }
        rise = [table.lookup_named(env) for table in self.rise_tables] or list(self.rise_values)
        fall = [table.lookup_named(env) for table in self.fall_tables] or list(self.fall_values)
        rise_value = max(rise) if rise else 0.0
        fall_value = max(fall) if fall else 0.0
        return {"rise": rise_value, "fall": fall_value, "average": (rise_value + fall_value) / 2.0}

    def to_dict(self) -> dict:
        return {
            **({"related_pin": self.related_pin} if self.related_pin else {}),
            **({"when": self.when} if self.when else {}),
            **({"rise_values": list(self.rise_values)} if self.rise_values else {}),
            **({"fall_values": list(self.fall_values)} if self.fall_values else {}),
            **({"rise_tables": [t.to_dict() for t in self.rise_tables]} if self.rise_tables else {}),
            **({"fall_tables": [t.to_dict() for t in self.fall_tables]} if self.fall_tables else {}),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PowerArc":
        return cls(
            related_pin=data.get("related_pin"),
            when=data.get("when"),
            rise_values=tuple(float(x) for x in data.get("rise_values", [])),
            fall_values=tuple(float(x) for x in data.get("fall_values", [])),
            rise_tables=tuple(TimingTable.from_dict(x) for x in data.get("rise_tables", [])),
            fall_tables=tuple(TimingTable.from_dict(x) for x in data.get("fall_tables", [])),
        )


@dataclass
class TimingCell:
    name: str
    arcs: list[TimingArc] = field(default_factory=list)
    checks: list[TimingCheck] = field(default_factory=list)
    pin_directions: dict[str, str] = field(default_factory=dict)
    pin_capacitance: dict[str, float] = field(default_factory=dict)
    pin_functions: dict[str, str] = field(default_factory=dict)
    leakage_power: float | None = None
    internal_power: list[PowerArc] = field(default_factory=list)
    min_pulse_width: dict[str, dict[str, float]] = field(default_factory=dict)
    min_period: dict[str, float] = field(default_factory=dict)

    @property
    def sequential(self) -> bool:
        return bool(self.checks or any(a.kind == "clock_to_q" for a in self.arcs))

    @property
    def clock_pins(self) -> set[str]:
        pins = {c.clock_pin for c in self.checks}
        pins.update(a.src for a in self.arcs if a.kind == "clock_to_q")
        return pins


@dataclass
class TimingLibrary:
    cells: dict[str, TimingCell]
    source: str | None = None
    time_unit_ns: float = 1.0
    capacitive_load_unit: str | None = None
    power_unit: str | None = None
    leakage_power_unit: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "TimingLibrary":
        cells: dict[str, TimingCell] = {}
        for cell_name, spec in data.get("cells", {}).items():
            arcs = []
            for a in spec.get("arcs", []):
                delay = float(a["delay"])
                min_delay = a.get("min_delay")
                arcs.append(
                    TimingArc(
                        str(a["from"]),
                        str(a["to"]),
                        delay,
                        None if min_delay is None else float(min_delay),
                        str(a.get("kind", "combinational")),
                        tuple(TimingTable.from_dict(x) for x in a.get("delay_tables", [])),
                        tuple(TimingTable.from_dict(x) for x in a.get("transition_tables", [])),
                        a.get("when"),
                    )
                )
            checks = [
                TimingCheck(
                    str(c["data_pin"]),
                    str(c["clock_pin"]),
                    str(c["kind"]),
                    float(c["value"]),
                    tuple(TimingTable.from_dict(x) for x in c.get("constraint_tables", [])),
                    c.get("when"),
                )
                for c in spec.get("checks", [])
            ]
            cells[cell_name] = TimingCell(
                name=cell_name,
                arcs=arcs,
                checks=checks,
                pin_directions={str(k): str(v) for k, v in spec.get("pin_directions", {}).items()},
                pin_capacitance={str(k): float(v) for k, v in spec.get("pin_capacitance", {}).items()},
                pin_functions={str(k): str(v) for k, v in spec.get("pin_functions", {}).items()},
                leakage_power=None if spec.get("leakage_power") is None else float(spec.get("leakage_power")),
                internal_power=[PowerArc.from_dict(x) for x in spec.get("internal_power", [])],
                min_pulse_width={str(pin): {str(edge): float(v) for edge, v in vals.items()} for pin, vals in spec.get("min_pulse_width", {}).items()},
                min_period={str(pin): float(v) for pin, v in spec.get("min_period", {}).items()},
            )
        return cls(
            cells,
            source=data.get("source"),
            time_unit_ns=float(data.get("time_unit_ns", 1.0)),
            capacitive_load_unit=data.get("capacitive_load_unit"),
            power_unit=data.get("power_unit"),
            leakage_power_unit=data.get("leakage_power_unit"),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "TimingLibrary":
        p = Path(path)
        lib = cls.from_dict(json.loads(p.read_text(encoding="utf-8")))
        if lib.source is None:
            lib.source = str(p)
        return lib

    @classmethod
    def from_liberty(cls, path: str | Path) -> "TimingLibrary":
        from .liberty import parse_liberty
        return parse_liberty(path)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "time_unit_ns": self.time_unit_ns,
            "capacitive_load_unit": self.capacitive_load_unit,
            "power_unit": self.power_unit,
            "leakage_power_unit": self.leakage_power_unit,
            "cells": {
                name: {
                    "pin_directions": dict(sorted(cell.pin_directions.items())),
                    "pin_capacitance": dict(sorted(cell.pin_capacitance.items())),
                    **({"pin_functions": dict(sorted(cell.pin_functions.items()))} if cell.pin_functions else {}),
                    **({"leakage_power": cell.leakage_power} if cell.leakage_power is not None else {}),
                    **({"internal_power": [arc.to_dict() for arc in cell.internal_power]} if cell.internal_power else {}),
                    **({"min_pulse_width": cell.min_pulse_width} if cell.min_pulse_width else {}),
                    **({"min_period": cell.min_period} if cell.min_period else {}),
                    "arcs": [
                        {
                            "from": arc.src,
                            "to": arc.dst,
                            "delay": arc.delay,
                            **({"min_delay": arc.min_delay} if arc.min_delay is not None else {}),
                            **({"kind": arc.kind} if arc.kind != "combinational" else {}),
                            **({"delay_tables": [t.to_dict() for t in arc.delay_tables]} if arc.delay_tables else {}),
                            **({"transition_tables": [t.to_dict() for t in arc.transition_tables]} if arc.transition_tables else {}),
                            **({"when": arc.when} if arc.when else {}),
                        }
                        for arc in cell.arcs
                    ],
                    "checks": [
                        {
                            "data_pin": check.data_pin,
                            "clock_pin": check.clock_pin,
                            "kind": check.kind,
                            "value": check.value,
                            **({"constraint_tables": [t.to_dict() for t in check.constraint_tables]} if check.constraint_tables else {}),
                            **({"when": check.when} if check.when else {}),
                        }
                        for check in cell.checks
                    ],
                }
                for name, cell in sorted(self.cells.items())
            },
        }

    def write_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    def arcs_for(self, cell_type: str, *, kinds: set[str] | None = None) -> list[TimingArc]:
        if cell_type not in self.cells:
            raise ValueError(f"timing library has no cell model for {cell_type}")
        arcs = self.cells[cell_type].arcs
        return arcs if kinds is None else [arc for arc in arcs if arc.kind in kinds]

    def checks_for(self, cell_type: str) -> list[TimingCheck]:
        if cell_type not in self.cells:
            raise ValueError(f"timing library has no cell model for {cell_type}")
        return self.cells[cell_type].checks

    def pin_cap(self, cell_type: str, pin: str) -> float:
        cell = self.cells.get(cell_type)
        return 0.0 if cell is None else float(cell.pin_capacitance.get(pin, 0.0))

    def characterize_power(self, cell_type: str, *, input_slew: float = 0.0, output_load: float = 0.0, pin_values: dict[str, int | bool] | None = None) -> dict:
        if cell_type not in self.cells:
            raise ValueError(f"timing library has no cell model for {cell_type}")
        cell = self.cells[cell_type]
        values = {str(k): int(v) for k, v in (pin_values or {}).items()}
        for pin, value in values.items():
            if value not in {0, 1}:
                raise ValueError(f"pin value for {pin} must be 0 or 1")
        arcs = []
        counts = {"total": 0, "enabled": 0, "disabled": 0, "unknown": 0}
        for arc in cell.internal_power:
            state = evaluate_condition(arc.when, values)
            if arc.when:
                counts["total"] += 1
                counts["enabled" if state is True else "disabled" if state is False else "unknown"] += 1
            if state is False:
                continue
            arcs.append({
                **({"related_pin": arc.related_pin} if arc.related_pin else {}),
                **({"when": arc.when} if arc.when else {}),
                **({"condition_state": "enabled" if state is True else "unknown"} if arc.when else {}),
                **arc.evaluate(input_slew=input_slew, output_load=output_load),
            })
        return {
            "cell": cell_type,
            "input_slew": input_slew,
            "output_load": output_load,
            "pin_values": dict(sorted(values.items())),
            "power_unit": self.power_unit,
            "leakage_power_unit": self.leakage_power_unit,
            "leakage_power": cell.leakage_power,
            "conditional_power_arcs": counts,
            "unknown_policy": "retain conservatively",
            "internal_power": arcs,
            "internal_power_sum_average": sum(x["average"] for x in arcs),
        }

    def summary(self) -> dict:
        arcs = sum(len(cell.arcs) for cell in self.cells.values())
        checks = sum(len(cell.checks) for cell in self.cells.values())
        tables = sum(len(a.delay_tables) + len(a.transition_tables) for c in self.cells.values() for a in c.arcs)
        tables += sum(len(ch.constraint_tables) for c in self.cells.values() for ch in c.checks)
        sequential = sum(cell.sequential for cell in self.cells.values())
        power_arcs = sum(len(cell.internal_power) for cell in self.cells.values())
        power_tables = sum(len(a.rise_tables) + len(a.fall_tables) for c in self.cells.values() for a in c.internal_power)
        leakage_cells = sum(cell.leakage_power is not None for cell in self.cells.values())
        pulse_checks = sum(len(v) for cell in self.cells.values() for v in cell.min_pulse_width.values())
        min_period_checks = sum(len(cell.min_period) for cell in self.cells.values())
        return {
            "source": self.source,
            "time_unit_ns": self.time_unit_ns,
            "capacitive_load_unit": self.capacitive_load_unit,
            "power_unit": self.power_unit,
            "leakage_power_unit": self.leakage_power_unit,
            "cells": len(self.cells),
            "arcs": arcs,
            "checks": checks,
            "lookup_tables": tables,
            "sequential_cells": sequential,
            "internal_power_arcs": power_arcs,
            "power_lookup_tables": power_tables,
            "leakage_power_cells": leakage_cells,
            "min_pulse_width_checks": pulse_checks,
            "min_period_checks": min_period_checks,
        }
