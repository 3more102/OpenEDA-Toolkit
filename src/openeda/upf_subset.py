from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


_SUPPORTED = {
    "create_power_domain",
    "create_supply_net",
    "create_supply_port",
    "connect_supply_net",
    "set_domain_supply_net",
    "set_isolation",
    "set_level_shifter",
    "set_retention",
    "add_power_state",
}


def _join_commands(text: str) -> list[str]:
    rows: list[str] = []
    current = ""
    for raw in text.splitlines():
        line = re.sub(r"#.*$", "", raw).strip()
        if not line:
            continue
        if line.endswith("\\"):
            current += line[:-1].rstrip() + " "
        else:
            current += line
            if current.strip():
                rows.append(current.strip())
            current = ""
    if current.strip():
        rows.append(current.strip())
    return rows


def _tokens(command: str) -> list[object]:
    # Keep Tcl braced/quoted words together. A braced word is represented as a
    # Python list even when it contains a single element, preserving Tcl list
    # semantics for inventory consumers. Nested braces are intentionally outside
    # this parser's supported subset.
    pattern = re.compile(r'\{[^{}]*\}|"(?:\\.|[^"\\])*"|\S+')
    out: list[object] = []
    for token in pattern.findall(command):
        if token.startswith("{") and token.endswith("}"):
            out.append(token[1:-1].split())
        elif token.startswith('"') and token.endswith('"'):
            out.append(token[1:-1])
        else:
            out.append(token)
    return out


def _option_map(tokens: list[object]) -> tuple[list[str], dict[str, object]]:
    positional: list[str] = []
    options: dict[str, object] = {}
    i = 1
    while i < len(tokens):
        tok = tokens[i]
        if not isinstance(tok, str):
            positional.extend(str(x) for x in tok)
            i += 1
            continue
        if tok.startswith("-"):
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            if nxt is not None and not (isinstance(nxt, str) and nxt.startswith("-")):
                value = nxt
                options[tok] = value
                i += 2
            else:
                options[tok] = True
                i += 1
        else:
            positional.append(str(tok))
            i += 1
    return positional, options


@dataclass(frozen=True)
class UPFCommand:
    name: str
    positional: tuple[str, ...]
    options: dict[str, object]
    raw: str
    supported: bool

    def to_dict(self) -> dict:
        return {
            "command": self.name,
            "positional": list(self.positional),
            "options": self.options,
            "supported": self.supported,
            "raw": self.raw,
        }


@dataclass
class UPFInventory:
    source: str
    commands: list[UPFCommand] = field(default_factory=list)

    @property
    def unsupported(self) -> list[UPFCommand]:
        return [x for x in self.commands if not x.supported]

    def to_dict(self) -> dict:
        by_type: dict[str, int] = {}
        for row in self.commands:
            by_type[row.name] = by_type.get(row.name, 0) + 1
        return {
            "schema": "openeda-upf-inventory-v1",
            "schema_revision": 1,
            "source": self.source,
            "analysis_scope": "inventory parser for an explicit IEEE 1801/UPF subset; not full UPF semantic elaboration or signoff",
            "supported_subset": sorted(_SUPPORTED),
            "summary": {
                "commands": len(self.commands),
                "supported_commands": len(self.commands) - len(self.unsupported),
                "unsupported_commands": len(self.unsupported),
                "by_type": dict(sorted(by_type.items())),
            },
            "commands": [x.to_dict() for x in self.commands],
            "unsupported": [x.to_dict() for x in self.unsupported],
        }


def parse_upf_subset(path: str | Path) -> UPFInventory:
    p = Path(path)
    rows: list[UPFCommand] = []
    for raw in _join_commands(p.read_text(encoding="utf-8")):
        tokens = _tokens(raw)
        if not tokens:
            continue
        positional, options = _option_map(tokens)
        name = str(tokens[0])
        rows.append(UPFCommand(name, tuple(positional), options, raw, name in _SUPPORTED))
    return UPFInventory(str(p), rows)
