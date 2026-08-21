from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path


_COMMENT_RE = re.compile(r"//.*?$|/\*.*?\*/", re.MULTILINE | re.DOTALL)


def _strip_comments(text: str) -> str:
    return _COMMENT_RE.sub("", text)


@dataclass
class RTLStats:
    file: str
    modules: int
    inputs: int
    outputs: int
    inouts: int
    wires: int
    regs: int
    logics: int
    always_blocks: int
    assigns: int
    instances: int
    lines: int

    def to_dict(self) -> dict:
        return asdict(self)


def analyze_file(path: str | Path) -> RTLStats:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    code = _strip_comments(text)

    modules = len(re.findall(r"\bmodule\b", code))
    inputs = len(re.findall(r"\binput\b", code))
    outputs = len(re.findall(r"\boutput\b", code))
    inouts = len(re.findall(r"\binout\b", code))
    wires = len(re.findall(r"\bwire\b", code))
    regs = len(re.findall(r"\breg\b", code))
    logics = len(re.findall(r"\blogic\b", code))
    always_blocks = len(re.findall(r"\balways(?:_ff|_comb|_latch)?\b", code))
    assigns = len(re.findall(r"\bassign\b", code))

    # Heuristic module-instance pattern: type instance_name (...)
    instance_pattern = re.compile(
        r"(?m)^\s*(?!module\b|if\b|else\b|for\b|while\b|case\b|always\b|assign\b|begin\b|end\b)"
        r"([A-Za-z_][A-Za-z0-9_$]*)\s+(?:#\s*\([^;]*?\)\s*)?"
        r"([A-Za-z_][A-Za-z0-9_$]*)\s*\("
    )
    instances = len(instance_pattern.findall(code))

    return RTLStats(
        file=str(p),
        modules=modules,
        inputs=inputs,
        outputs=outputs,
        inouts=inouts,
        wires=wires,
        regs=regs,
        logics=logics,
        always_blocks=always_blocks,
        assigns=assigns,
        instances=instances,
        lines=len(text.splitlines()),
    )
