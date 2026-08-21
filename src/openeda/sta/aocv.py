from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Mapping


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


def _distance_bins(values) -> tuple[float, ...]:
    if values is None:
        return ()
    result = tuple(float(v) for v in values)
    if any(v <= 0 for v in result):
        raise ValueError("AOCV distance bins must be greater than zero")
    if tuple(sorted(result)) != result or len(set(result)) != len(result):
        raise ValueError("AOCV distance bins must be strictly increasing")
    return result


def _distance_tuple(values, bins: tuple[float, ...]) -> tuple[float, ...]:
    if not bins:
        return ()
    if values is None:
        return tuple(1.0 for _ in bins)
    if isinstance(values, (int, float)):
        values = [values] * len(bins)
    result = tuple(float(v) for v in values)
    if len(result) != len(bins):
        raise ValueError("AOCV distance derate table length must match distance_bins_um")
    if any(v <= 0 for v in result):
        raise ValueError("AOCV distance derates must be greater than zero")
    return result


@dataclass(frozen=True)
class AOCVProfile:
    """Stage-count plus optional physical-distance AOCV derate profile.

    Stage index zero corresponds to timing stage 1. Stage values beyond the
    supplied table clamp to the last entry. If ``distance_bins_um`` is present,
    a second multiplicative derate is selected from the first bin whose upper
    bound is >= the annotated edge distance. Distances beyond the last bin clamp
    to the final distance factor.

    The distance model is intentionally deterministic and lightweight. It is
    useful for early physical-aware variation screening; foundry-qualified AOCV,
    POCV/LVF sigma propagation and signoff remain backend responsibilities.
    """

    cell_early: tuple[float, ...] = (1.0,)
    cell_late: tuple[float, ...] = (1.0,)
    net_early: tuple[float, ...] = (1.0,)
    net_late: tuple[float, ...] = (1.0,)
    distance_bins_um: tuple[float, ...] = ()
    cell_early_distance: tuple[float, ...] = ()
    cell_late_distance: tuple[float, ...] = ()
    net_early_distance: tuple[float, ...] = ()
    net_late_distance: tuple[float, ...] = ()

    @property
    def distance_aware(self) -> bool:
        return bool(self.distance_bins_um)

    def distance_factor(self, kind: str, mode: str, distance_um: float | None) -> float:
        if not self.distance_bins_um or distance_um is None:
            return 1.0
        distance = float(distance_um)
        if distance < 0:
            raise ValueError("AOCV edge distance cannot be negative")
        values = getattr(self, f"{kind}_{mode}_distance")
        if not values:
            return 1.0
        index = len(self.distance_bins_um) - 1
        for i, upper in enumerate(self.distance_bins_um):
            if distance <= upper:
                index = i
                break
        return values[index]

    def factor(self, kind: str, mode: str, stage: int, *, distance_um: float | None = None) -> float:
        if kind not in {"cell", "net"}:
            raise ValueError(f"unsupported AOCV kind: {kind}")
        if mode not in {"early", "late"}:
            raise ValueError(f"unsupported AOCV mode: {mode}")
        values = getattr(self, f"{kind}_{mode}")
        index = max(0, int(stage) - 1)
        stage_factor = values[min(index, len(values) - 1)]
        return stage_factor * self.distance_factor(kind, mode, distance_um)

    def to_dict(self) -> dict:
        result = {
            "schema": "openeda-aocv-v2" if self.distance_aware else "openeda-aocv-v1",
            "cell_early": list(self.cell_early),
            "cell_late": list(self.cell_late),
            "net_early": list(self.net_early),
            "net_late": list(self.net_late),
        }
        if self.distance_aware:
            result.update({
                "distance_bins_um": list(self.distance_bins_um),
                "cell_early_distance": list(self.cell_early_distance),
                "cell_late_distance": list(self.cell_late_distance),
                "net_early_distance": list(self.net_early_distance),
                "net_late_distance": list(self.net_late_distance),
                "distance_model": "multiplicative upper-bin derate",
            })
        return result

    @classmethod
    def from_dict(cls, data: dict) -> "AOCVProfile":
        cell = data.get("cell", {}) if isinstance(data.get("cell"), dict) else {}
        net = data.get("net", {}) if isinstance(data.get("net"), dict) else {}
        bins = _distance_bins(data.get("distance_bins_um"))
        distance = data.get("distance", {}) if isinstance(data.get("distance"), dict) else {}
        cell_distance = distance.get("cell", {}) if isinstance(distance.get("cell"), dict) else {}
        net_distance = distance.get("net", {}) if isinstance(distance.get("net"), dict) else {}
        return cls(
            cell_early=_tuple(data.get("cell_early", cell.get("early"))),
            cell_late=_tuple(data.get("cell_late", cell.get("late"))),
            net_early=_tuple(data.get("net_early", net.get("early"))),
            net_late=_tuple(data.get("net_late", net.get("late"))),
            distance_bins_um=bins,
            cell_early_distance=_distance_tuple(data.get("cell_early_distance", cell_distance.get("early")), bins),
            cell_late_distance=_distance_tuple(data.get("cell_late_distance", cell_distance.get("late")), bins),
            net_early_distance=_distance_tuple(data.get("net_early_distance", net_distance.get("early")), bins),
            net_late_distance=_distance_tuple(data.get("net_late_distance", net_distance.get("late")), bins),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "AOCVProfile":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def derive_def_edge_distance_report(def_db) -> dict:
    """Report physical coverage and deterministic HPWL annotations from DEF.

    A net receives a distance annotation when at least two of its connected
    component/pin endpoints have placement coordinates.  Nets with missing
    coordinates remain visible in ``omitted_nets`` or ``partial_nets`` so a
    physical-aware AOCV run can audit how complete its annotations are.
    """
    distances: dict[str, float] = {}
    omitted: list[dict] = []
    partial: list[dict] = []
    for net_name, net in sorted(def_db.nets.items()):
        points: list[tuple[int, int]] = []
        missing: list[str] = []
        for inst, pin in net.connections:
            if inst.upper() == "PIN":
                top = def_db.pins.get(pin)
                if top is not None and top.x is not None and top.y is not None:
                    points.append((top.x, top.y))
                else:
                    missing.append(f"PIN/{pin}")
                continue
            comp = def_db.components.get(inst)
            if comp is not None and comp.x is not None and comp.y is not None:
                points.append((comp.x, comp.y))
            else:
                missing.append(f"{inst}/{pin}")
        if len(points) < 2:
            omitted.append({
                "net": net_name,
                "reason": "fewer_than_two_placed_endpoints",
                "placed_endpoints": len(points),
                "total_endpoints": len(net.connections),
                "missing_endpoints": missing,
            })
            continue
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        hpwl_dbu = (max(xs) - min(xs)) + (max(ys) - min(ys))
        distances[net_name] = def_db.to_microns(hpwl_dbu)
        if missing:
            partial.append({
                "net": net_name,
                "placed_endpoints": len(points),
                "total_endpoints": len(net.connections),
                "missing_endpoints": missing,
            })
    total = len(def_db.nets)
    annotated = len(distances)
    return {
        "schema": "openeda-aocv-distance-map-v1",
        "schema_revision": 2,
        "source_def": str(getattr(def_db, "path", "")),
        "units": "um_hpwl",
        "nets": total,
        "annotated_nets": annotated,
        "omitted_nets_count": len(omitted),
        "partial_nets_count": len(partial),
        "coverage": (annotated / total) if total else 1.0,
        "max_distance_um": max(distances.values(), default=0.0),
        "distances_um": dict(sorted(distances.items())),
        "partial_nets": partial,
        "omitted_nets": omitted,
        "model": "placed-endpoint DEF HPWL; early physical-aware screening, not routed path length",
    }


def derive_def_edge_distances(def_db) -> dict[str, float]:
    """Backward-compatible distance-only view of :func:`derive_def_edge_distance_report`."""
    return dict(derive_def_edge_distance_report(def_db)["distances_um"])

def normalize_distance_map(value) -> dict[str, float]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        raw = value
    elif isinstance(value, (str, Path)):
        raw = json.loads(Path(value).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "distances_um" in raw:
            raw = raw["distances_um"]
    else:
        raise TypeError(f"unsupported AOCV distance map type: {type(value).__name__}")
    if not isinstance(raw, Mapping):
        raise ValueError("AOCV distance map must be a JSON object")
    result = {str(k): float(v) for k, v in raw.items()}
    if any(v < 0 for v in result.values()):
        raise ValueError("AOCV distances cannot be negative")
    return result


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
