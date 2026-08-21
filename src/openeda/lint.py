from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path


_COMMENT_RE = re.compile(r"//.*?$|/\*.*?\*/", re.MULTILINE | re.DOTALL)


@dataclass
class LintIssue:
    severity: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def lint_file(path: str | Path) -> list[LintIssue]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    code = _COMMENT_RE.sub("", text)
    lines = text.splitlines()
    issues: list[LintIssue] = []

    module_count = len(re.findall(r"\bmodule\b", code))
    endmodule_count = len(re.findall(r"\bendmodule\b", code))
    if module_count != endmodule_count:
        issues.append(LintIssue("error", f"module/endmodule mismatch: {module_count}/{endmodule_count}"))

    begin_count = len(re.findall(r"\bbegin\b", code))
    end_count = len(re.findall(r"\bend\b", code))
    if begin_count != end_count:
        issues.append(LintIssue("error", f"begin/end mismatch: {begin_count}/{end_count}"))

    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped and not stripped.startswith("//") and "\t" in line:
            issues.append(LintIssue("warning", "tab character used; prefer spaces", i))
        if re.search(r"\balways\s*@\s*\(\s*\*\s*\)", stripped):
            issues.append(LintIssue("info", "consider always_comb for SystemVerilog combinational logic", i))
        if re.search(r"\bcasex\b", stripped):
            issues.append(LintIssue("warning", "casex can hide X-state bugs; prefer casez/case", i))
        if re.search(r"\b(initial|always)\b", stripped) and "#" in stripped:
            issues.append(LintIssue("warning", "delay control found; usually non-synthesizable RTL", i))
        if re.match(r"^\s*(input|output|inout|wire|reg|logic)\b", stripped) and not stripped.endswith((";", ",", "(", ")")):
            next_nonempty = next((x.strip() for x in lines[i:] if x.strip()), "")
            ansi_port_terminator = next_nonempty.startswith(");")
            if ")" not in stripped and not ansi_port_terminator:
                issues.append(LintIssue("warning", "declaration may be missing ';' or ','", i))

    return issues
