from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


def _tuple(values, default: float = 1.0) -> tuple[float, ...]:
    if values is None:
        return (default,)
    if isinstance(values, (int, float)):
        values = [values]
    result = tuple(float(v) for v in values)
    if not result:
        result = (default,)
    if any(v <= 0 for v in result):
        raise ValueError("AOCV derates must be greater than zero")
    return result


@dataclass(frozen=True)
class AOCVProfile:
    """Lightweight stage-count AOCV derate profile.

    Index zero corresponds to timing stage 1. Values beyond the supplied table
    clamp to the last entry. This intentionally models depth-dependent derates;
    spatial/distance-based AOCV and POCV sigma propagation remain signoff-backend
    responsibilities.
    """

    cell_early: tuple[float, ...] = (1.0,)
    cell_late: tuple[float, ...] = (1.0,)
    net_early: tuple[float, ...] = (1.0,)
    net_late: tuple[float, ...] = (1.0,)

    def factor(self, kind: str, mode: str, stage: int) -> float:
        if kind not in {"cell", "net"}:
            raise ValueError(f"unsupported AOCV kind: {kind}")
        if mode not in {"early", "late"}:
            raise ValueError(f"unsupported AOCV mode: {mode}")
        values = getattr(self, f"{kind}_{mode}")
        index = max(0, int(stage) - 1)
        return values[min(index, len(values) - 1)]

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-aocv-v1",
            "cell_early": list(self.cell_early),
            "cell_late": list(self.cell_late),
            "net_early": list(self.net_early),
            "net_late": list(self.net_late),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AOCVProfile":
        cell = data.get("cell", {}) if isinstance(data.get("cell"), dict) else {}
        net = data.get("net", {}) if isinstance(data.get("net"), dict) else {}
        return cls(
            cell_early=_tuple(data.get("cell_early", cell.get("early"))),
            cell_late=_tuple(data.get("cell_late", cell.get("late"))),
            net_early=_tuple(data.get("net_early", net.get("early"))),
            net_late=_tuple(data.get("net_late", net.get("late"))),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "AOCVProfile":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def normalize_aocv(value) -> AOCVProfile | None:
    if value is None:
        return None
    if isinstance(value, AOCVProfile):
        return value
    if isinstance(value, dict):
        return AOCVProfile.from_dict(value)
    if isinstance(value, (str, Path)):
        return AOCVProfile.from_json(value)
    raise TypeError(f"unsupported AOCV profile type: {type(value).__name__}")
