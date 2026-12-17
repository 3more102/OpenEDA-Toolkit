from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
import re


@dataclass
class DEFComponent:
    name: str
    macro: str
    status: str | None = None
    x: int | None = None
    y: int | None = None
    orient: str | None = None


@dataclass
class DEFPin:
    name: str
    net: str | None = None
    direction: str | None = None
    x: int | None = None
    y: int | None = None


@dataclass
class DEFNet:
    name: str
    connections: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class DEFDatabase:
    path: str
    units_per_micron: int = 1000
    diearea: tuple[int, int, int, int] | None = None
    rows: list[tuple[str, str, int, int]] = field(default_factory=list)
    components: dict[str, DEFComponent] = field(default_factory=dict)
    pins: dict[str, DEFPin] = field(default_factory=dict)
    nets: dict[str, DEFNet] = field(default_factory=dict)
    specialnets: int = 0
    vias: int = 0

    def to_microns(self, value: int) -> float:
        return value / float(self.units_per_micron)

    def summary(self) -> dict:
        die = None
        if self.diearea:
            x1,y1,x2,y2 = self.diearea
            die = {"x1":self.to_microns(x1),"y1":self.to_microns(y1),"x2":self.to_microns(x2),"y2":self.to_microns(y2),"area_um2":self.to_microns(x2-x1)*self.to_microns(y2-y1)}
        return {"schema":"openeda-def-v1","path":self.path,"units_per_micron":self.units_per_micron,"die":die,"rows":len(self.rows),"components":len(self.components),"pins":len(self.pins),"nets":len(self.nets),"specialnets":self.specialnets,"vias":self.vias}


def _tokens(block: str) -> str:
    return re.sub(r"\s+", " ", block.strip())


# DEF 5.8 lists pin tuples before options; VPIN and routing options contain
# coordinate tuples with the same basic shape. SUBNET has its own pin list.
_PIN_TUPLE = re.compile(r"\s*\(\s*([^\s()]+)\s+([^\s()]+)(?:\s+\+\s+SYNTHESIZED)?\s*\)", re.I)
_SUBNET_OPTION = re.compile(r'"(?:\\.|[^"\\])*"|(?P<subnet>\+\s+SUBNET\s+[^\s()]+)', re.I)


def _connections(rest: str) -> list[tuple[str, str]]:
    result = []

    def read_pin_list(start: int) -> None:
        while (pin := _PIN_TUPLE.match(rest, start)) is not None:
            result.append((pin.group(1), pin.group(2)))
            start = pin.end()

    read_pin_list(0)
    for option in _SUBNET_OPTION.finditer(rest):
        if option.group("subnet") is not None:
            read_pin_list(option.end())
    return result


def parse_def(path: str | Path) -> DEFDatabase:
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    db = DEFDatabase(str(p.resolve()))
    m = re.search(r"UNITS\s+DISTANCE\s+MICRONS\s+(\d+)\s*;", text, re.I)
    if m: db.units_per_micron = int(m.group(1))
    m = re.search(r"DIEAREA\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*;", text, re.I)
    if m: db.diearea = tuple(map(int,m.groups()))  # type: ignore[assignment]
    for m in re.finditer(r"^\s*ROW\s+(\S+)\s+(\S+)\s+(-?\d+)\s+(-?\d+).*?;", text, re.I|re.M):
        db.rows.append((m.group(1),m.group(2),int(m.group(3)),int(m.group(4))))
    sec = re.search(r"COMPONENTS\s+\d+\s*;(.*?)END\s+COMPONENTS", text, re.I|re.S)
    if sec:
        for m in re.finditer(r"-\s+(\S+)\s+(\S+)(.*?);", sec.group(1), re.S):
            name,macro,rest=m.group(1),m.group(2),_tokens(m.group(3)); c=DEFComponent(name,macro)
            pm=re.search(r"\+\s+(PLACED|FIXED|COVER)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\S+)",rest,re.I)
            if pm: c.status,c.x,c.y,c.orient=pm.group(1).upper(),int(pm.group(2)),int(pm.group(3)),pm.group(4)
            db.components[name]=c
    sec = re.search(r"PINS\s+\d+\s*;(.*?)END\s+PINS", text, re.I|re.S)
    if sec:
        for m in re.finditer(r"-\s+(\S+)(.*?);", sec.group(1), re.S):
            name,rest=m.group(1),_tokens(m.group(2)); pin=DEFPin(name)
            nm=re.search(r"\+\s+NET\s+(\S+)",rest,re.I); dm=re.search(r"\+\s+DIRECTION\s+(\S+)",rest,re.I)
            pm=re.search(r"\+\s+(?:PLACED|FIXED)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)",rest,re.I)
            if nm: pin.net=nm.group(1)
            if dm: pin.direction=dm.group(1).upper()
            if pm: pin.x,pin.y=int(pm.group(1)),int(pm.group(2))
            db.pins[name]=pin
    for sec in re.finditer(r"(?<!\S)NETS\s+\d+\s*;(.*?)\bEND\s+NETS\b", text, re.I | re.S):
        for m in re.finditer(r"-\s+(\S+)(.*?);", sec.group(1), re.S):
            net = db.nets.setdefault(m.group(1), DEFNet(m.group(1)))
            net.connections.extend(_connections(m.group(2)))
    sm=re.search(r"SPECIALNETS\s+(\d+)\s*;",text,re.I); vm=re.search(r"VIAS\s+(\d+)\s*;",text,re.I)
    if sm: db.specialnets=int(sm.group(1))
    if vm: db.vias=int(vm.group(1))
    return db
