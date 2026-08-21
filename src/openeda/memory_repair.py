from __future__ import annotations

from dataclasses import asdict, dataclass, field
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True, order=True)
class MemoryFailure:
    row: int
    column: int

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryFailure":
        return cls(int(data["row"]), int(data["column"]))


@dataclass(frozen=True)
class MemoryRepairSpec:
    name: str
    words: int
    data_width: int
    spare_rows: int = 0
    spare_columns: int = 0
    failures: tuple[MemoryFailure, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryRepairSpec":
        spec = cls(
            name=str(data["name"]),
            words=int(data["words"]),
            data_width=int(data["data_width"]),
            spare_rows=int(data.get("spare_rows", 0)),
            spare_columns=int(data.get("spare_columns", 0)),
            failures=tuple(sorted({MemoryFailure.from_dict(x) for x in data.get("failures", [])})),
        )
        spec.validate()
        return spec

    def validate(self) -> None:
        if self.words < 1 or self.data_width < 1:
            raise ValueError(f"invalid memory geometry for {self.name}")
        if self.spare_rows < 0 or self.spare_columns < 0:
            raise ValueError(f"spare counts cannot be negative for {self.name}")
        for failure in self.failures:
            if not (0 <= failure.row < self.words):
                raise ValueError(f"failure row {failure.row} is outside {self.name} geometry")
            if not (0 <= failure.column < self.data_width):
                raise ValueError(f"failure column {failure.column} is outside {self.name} geometry")


@dataclass(frozen=True)
class RepairAssignment:
    repaired_rows: tuple[int, ...]
    repaired_columns: tuple[int, ...]
    unrepaired_failures: tuple[MemoryFailure, ...]

    @property
    def repairable(self) -> bool:
        return not self.unrepaired_failures

    @property
    def spares_used(self) -> int:
        return len(self.repaired_rows) + len(self.repaired_columns)


@dataclass
class MemoryRepairPlan:
    memory: MemoryRepairSpec
    assignment: RepairAssignment
    row_fuses: list[dict] = field(default_factory=list)
    column_fuses: list[dict] = field(default_factory=list)
    signature: str = ""

    @property
    def repairable(self) -> bool:
        return self.assignment.repairable

    @property
    def repaired_failure_count(self) -> int:
        return len(self.memory.failures) - len(self.assignment.unrepaired_failures)

    @property
    def coverage_percent(self) -> float:
        if not self.memory.failures:
            return 100.0
        return 100.0 * self.repaired_failure_count / len(self.memory.failures)

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-memory-repair-v1",
            "memory": {
                "name": self.memory.name,
                "words": self.memory.words,
                "data_width": self.memory.data_width,
                "spare_rows": self.memory.spare_rows,
                "spare_columns": self.memory.spare_columns,
            },
            "failures": [asdict(x) for x in self.memory.failures],
            "repairable": self.repairable,
            "coverage_percent": self.coverage_percent,
            "repaired_failure_count": self.repaired_failure_count,
            "unrepaired_failure_count": len(self.assignment.unrepaired_failures),
            "repaired_rows": list(self.assignment.repaired_rows),
            "repaired_columns": list(self.assignment.repaired_columns),
            "unrepaired_failures": [asdict(x) for x in self.assignment.unrepaired_failures],
            "row_fuses": self.row_fuses,
            "column_fuses": self.column_fuses,
            "repair_signature_sha256": self.signature,
            "notes": [
                "Exact deterministic spare-row/spare-column allocation for supplied fail coordinates.",
                "This is a logical BIRA/BISR planning model; physical redundancy muxing and foundry fuse programming remain macro-specific.",
            ],
        }


@dataclass
class MemoryRepairBatch:
    plans: list[MemoryRepairPlan]

    @property
    def repairable(self) -> bool:
        return all(plan.repairable for plan in self.plans)

    def to_dict(self) -> dict:
        total_failures = sum(len(p.memory.failures) for p in self.plans)
        repaired = sum(p.repaired_failure_count for p in self.plans)
        return {
            "schema": "openeda-memory-repair-batch-v1",
            "repairable": self.repairable,
            "summary": {
                "memories": len(self.plans),
                "repairable_memories": sum(p.repairable for p in self.plans),
                "unrepairable_memories": sum(not p.repairable for p in self.plans),
                "failures": total_failures,
                "repaired_failures": repaired,
                "coverage_percent": 100.0 if total_failures == 0 else 100.0 * repaired / total_failures,
                "spare_rows_used": sum(len(p.assignment.repaired_rows) for p in self.plans),
                "spare_columns_used": sum(len(p.assignment.repaired_columns) for p in self.plans),
            },
            "plans": [p.to_dict() for p in self.plans],
        }


def _best_partial_assignment(failures: tuple[MemoryFailure, ...], row_budget: int, col_budget: int) -> RepairAssignment:
    """Find a deterministic exact row/column spare assignment.

    The branch-and-bound state contains only still-uncovered failures.  For the
    first failure an optimal solution may repair its row, repair its column, or
    deliberately leave that bit unrepaired when redundancy is insufficient.
    This third branch is important for returning the true maximum-coverage plan
    rather than merely the best failed attempt at a complete cover.
    """
    failures = tuple(sorted(set(failures)))

    def score(result: tuple[tuple[int, ...], tuple[int, ...], tuple[MemoryFailure, ...]]) -> tuple:
        rows, cols, unrepaired = result
        covered = len(failures) - len(unrepaired)
        return (-covered, len(rows) + len(cols), rows, cols, unrepaired)

    @lru_cache(maxsize=None)
    def solve(uncovered: tuple[MemoryFailure, ...], rows_left: int, cols_left: int):
        if not uncovered:
            return (), (), ()
        first = uncovered[0]
        candidates = []

        # Leave this coordinate uncovered and optimize the remainder.
        r, c, u = solve(uncovered[1:], rows_left, cols_left)
        candidates.append((r, c, tuple(sorted((first,) + u))))

        if rows_left > 0:
            rest = tuple(f for f in uncovered if f.row != first.row)
            r, c, u = solve(rest, rows_left - 1, cols_left)
            candidates.append((tuple(sorted((first.row,) + r)), c, u))
        if cols_left > 0:
            rest = tuple(f for f in uncovered if f.column != first.column)
            r, c, u = solve(rest, rows_left, cols_left - 1)
            candidates.append((r, tuple(sorted((first.column,) + c)), u))
        return min(candidates, key=score)

    rows, cols, unrepaired = solve(failures, row_budget, col_budget)
    return RepairAssignment(rows, cols, unrepaired)


def plan_memory_repair(spec: MemoryRepairSpec) -> MemoryRepairPlan:
    spec.validate()
    assignment = _best_partial_assignment(spec.failures, spec.spare_rows, spec.spare_columns)
    row_fuses = [
        {"spare_index": i, "bad_row": row, "replacement": f"spare_row_{i}"}
        for i, row in enumerate(assignment.repaired_rows)
    ]
    column_fuses = [
        {"spare_index": i, "bad_column": col, "replacement": f"spare_column_{i}"}
        for i, col in enumerate(assignment.repaired_columns)
    ]
    canonical = json.dumps(
        {"memory": spec.name, "rows": list(assignment.repaired_rows), "columns": list(assignment.repaired_columns)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return MemoryRepairPlan(spec, assignment, row_fuses, column_fuses, hashlib.sha256(canonical).hexdigest())


def plan_memory_repairs(specs: Iterable[MemoryRepairSpec]) -> MemoryRepairBatch:
    plans = [plan_memory_repair(spec) for spec in specs]
    if not plans:
        raise ValueError("at least one memory repair specification is required")
    return MemoryRepairBatch(plans)


def load_memory_repair_specs(path: str | Path) -> list[MemoryRepairSpec]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = data.get("memories", data) if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError("memory repair file must contain a list or {'memories': [...]} object")
    specs = [MemoryRepairSpec.from_dict(x) for x in raw]
    names = [x.name for x in specs]
    if len(names) != len(set(names)):
        raise ValueError("memory repair specification names must be unique")
    return specs
