from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
import re


@dataclass
class LEFLayer:
    name: str
    layer_type: str | None = None
    direction: str | None = None
    pitch: float | None = None
    width: float | None = None


@dataclass
class LEFPin:
    name: str
    direction: str | None = None
    use: str | None = None


@dataclass
class LEFMacro:
    name: str
    width: float | None = None
    height: float | None = None
    klass: str | None = None
    site: str | None = None
    pins: list[LEFPin] = field(default_factory=list)
    obstructions: int = 0

    @property
    def area(self) -> float | None:
        return None if self.width is None or self.height is None else self.width * self.height


@dataclass
class LEFDatabase:
    path: str
    database_microns: int | None = None
    sites: dict[str, tuple[float, float]] = field(default_factory=dict)
    layers: dict[str, LEFLayer] = field(default_factory=dict)
    macros: dict[str, LEFMacro] = field(default_factory=dict)

    def summary(self) -> dict:
        routing = [x for x in self.layers.values() if (x.layer_type or "").upper() == "ROUTING"]
        return {
            "schema": "openeda-lef-v1",
            "path": self.path,
            "database_microns": self.database_microns,
            "sites": len(self.sites),
            "layers": len(self.layers),
            "routing_layers": len(routing),
            "macros": len(self.macros),
            "macro_area_total_um2": sum(m.area or 0.0 for m in self.macros.values()),
            "routing": [asdict(x) for x in routing],
        }


def _first_float(line: str, keyword: str) -> float | None:
    m = re.search(rf"\b{keyword}\s+([-+]?\d+(?:\.\d+)?)", line, re.I)
    return float(m.group(1)) if m else None


def parse_lef(path: str | Path) -> LEFDatabase:
    p = Path(path)
    db = LEFDatabase(str(p.resolve()))
    current_layer: LEFLayer | None = None
    current_macro: LEFMacro | None = None
    current_pin: LEFPin | None = None
    in_obs = False

    for raw in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"DATABASE\s+MICRONS\s+(\d+)\s*;", line, re.I)
        if m:
            db.database_microns = int(m.group(1)); continue
        m = re.match(r"SITE\s+(\S+)", line, re.I)
        if m and current_macro is None:
            name = m.group(1)
            db.sites.setdefault(name, (0.0, 0.0)); continue
        if db.sites and current_macro is None:
            m = re.match(r"SIZE\s+([\d.]+)\s+BY\s+([\d.]+)\s*;", line, re.I)
            if m:
                # Assign to most recently inserted site only when inside a SITE block.
                last = next(reversed(db.sites))
                if db.sites[last] == (0.0, 0.0):
                    db.sites[last] = (float(m.group(1)), float(m.group(2))); continue
        # VIA and VIARULE geometry references end in a semicolon;
        # only the top-level technology layer header is a declaration.
        m = re.fullmatch(r"LAYER\s+([^\s;]+)", line.partition("#")[0].rstrip(), re.I)
        if m and current_macro is None:
            current_layer = LEFLayer(m.group(1)); db.layers[current_layer.name] = current_layer; continue
        if current_layer:
            m = re.match(r"TYPE\s+(\S+)\s*;", line, re.I)
            if m: current_layer.layer_type = m.group(1).upper(); continue
            m = re.match(r"DIRECTION\s+(\S+)\s*;", line, re.I)
            if m: current_layer.direction = m.group(1).upper(); continue
            v = _first_float(line, "PITCH")
            if v is not None: current_layer.pitch = v; continue
            v = _first_float(line, "WIDTH")
            if v is not None: current_layer.width = v; continue
            if re.match(rf"END\s+{re.escape(current_layer.name)}\b", line, re.I): current_layer = None; continue
        m = re.match(r"MACRO\s+(\S+)", line, re.I)
        if m:
            current_macro = LEFMacro(m.group(1)); db.macros[current_macro.name] = current_macro; continue
        if current_macro:
            if re.match(r"OBS\b", line, re.I): in_obs = True; continue
            if in_obs:
                if re.match(r"END\b", line, re.I): in_obs = False; continue
                if re.match(r"RECT\b", line, re.I): current_macro.obstructions += 1; continue
            m = re.match(r"CLASS\s+(.+?)\s*;", line, re.I)
            if m: current_macro.klass = m.group(1).strip(); continue
            m = re.match(r"SITE\s+(\S+)\s*;", line, re.I)
            if m: current_macro.site = m.group(1); continue
            m = re.match(r"SIZE\s+([\d.]+)\s+BY\s+([\d.]+)\s*;", line, re.I)
            if m: current_macro.width, current_macro.height = float(m.group(1)), float(m.group(2)); continue
            m = re.match(r"PIN\s+(\S+)", line, re.I)
            if m:
                current_pin = LEFPin(m.group(1)); current_macro.pins.append(current_pin); continue
            if current_pin:
                m = re.match(r"DIRECTION\s+(\S+)\s*;", line, re.I)
                if m: current_pin.direction = m.group(1).upper(); continue
                m = re.match(r"USE\s+(\S+)\s*;", line, re.I)
                if m: current_pin.use = m.group(1).upper(); continue
                if re.match(rf"END\s+{re.escape(current_pin.name)}\b", line, re.I): current_pin = None; continue
            if re.match(rf"END\s+{re.escape(current_macro.name)}\b", line, re.I): current_macro = None; continue
    return db
