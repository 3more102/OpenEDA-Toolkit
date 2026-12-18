from __future__ import annotations

from dataclasses import dataclass
import math
import re


class UnitError(ValueError):
    pass


@dataclass(frozen=True)
class UnitDef:
    dimension: str
    scale_to_si: float


_UNITS = {
    "s": UnitDef("time", 1.0),
    "ms": UnitDef("time", 1e-3),
    "us": UnitDef("time", 1e-6),
    "ns": UnitDef("time", 1e-9),
    "ps": UnitDef("time", 1e-12),
    "fs": UnitDef("time", 1e-15),
    "V": UnitDef("voltage", 1.0),
    "mV": UnitDef("voltage", 1e-3),
    "A": UnitDef("current", 1.0),
    "mA": UnitDef("current", 1e-3),
    "uA": UnitDef("current", 1e-6),
    "W": UnitDef("power", 1.0),
    "mW": UnitDef("power", 1e-3),
    "uW": UnitDef("power", 1e-6),
    "F": UnitDef("capacitance", 1.0),
    "pF": UnitDef("capacitance", 1e-12),
    "fF": UnitDef("capacitance", 1e-15),
    "ohm": UnitDef("resistance", 1.0),
    "kohm": UnitDef("resistance", 1e3),
    "m": UnitDef("length", 1.0),
    "mm": UnitDef("length", 1e-3),
    "um": UnitDef("length", 1e-6),
    "nm": UnitDef("length", 1e-9),
}

_QUANTITY_RE = re.compile(r"^\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-z]+)\s*$")


def available_units() -> list[str]:
    return sorted(_UNITS)


def _finite(value: float) -> float:
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise UnitError("quantity must be finite") from exc
    if not math.isfinite(numeric):
        raise UnitError("quantity must be finite")
    return numeric


def convert(value: float, from_unit: str, to_unit: str) -> float:
    if from_unit not in _UNITS:
        raise UnitError(f"unknown unit: {from_unit}")
    if to_unit not in _UNITS:
        raise UnitError(f"unknown unit: {to_unit}")
    src, dst = _UNITS[from_unit], _UNITS[to_unit]
    if src.dimension != dst.dimension:
        raise UnitError(f"incompatible units: {from_unit} ({src.dimension}) -> {to_unit} ({dst.dimension})")
    numeric = _finite(value)
    # Convert directly between units. An SI intermediate can overflow or
    # underflow even when the final answer is representable.
    return _finite(numeric * (src.scale_to_si / dst.scale_to_si))


def parse_quantity(text: str, *, to_unit: str | None = None) -> tuple[float, str] | float:
    m = _QUANTITY_RE.match(text)
    if not m:
        raise UnitError(f"invalid quantity: {text!r}")
    value, unit = _finite(m.group(1)), m.group(2)
    if unit not in _UNITS:
        raise UnitError(f"unknown unit: {unit}")
    if to_unit is None:
        return value, unit
    return convert(value, unit, to_unit)
