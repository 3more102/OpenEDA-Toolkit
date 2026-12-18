from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import math


@dataclass(frozen=True)
class IRNode:
    name: str
    current_a: float = 0.0
    fixed_voltage_v: float | None = None


@dataclass(frozen=True)
class IRResistor:
    a: str
    b: str
    resistance_ohm: float


@dataclass(frozen=True)
class IRNetworkSpec:
    nominal_voltage_v: float
    nodes: tuple[IRNode, ...]
    resistors: tuple[IRResistor, ...]


def load_ir_network_spec(path: str | Path) -> IRNetworkSpec:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    nodes = tuple(
        IRNode(
            name=str(row["name"]),
            current_a=float(row.get("current_a", 0.0)),
            fixed_voltage_v=(float(row["fixed_voltage_v"]) if row.get("fixed_voltage_v") is not None else None),
        )
        for row in raw.get("nodes", [])
    )
    resistors = tuple(
        IRResistor(str(row["a"]), str(row["b"]), float(row["resistance_ohm"]))
        for row in raw.get("resistors", [])
    )
    nominal = float(raw.get("nominal_voltage_v", raw.get("voltage_v", 0.0)))
    return IRNetworkSpec(nominal, nodes, resistors)


def _solve_linear(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    if len(a) != n or any(len(row) != n for row in a):
        raise ValueError("invalid linear-system dimensions")
    aug = [list(map(float, a[i])) + [float(b[i])] for i in range(n)]
    eps = 1e-15
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) <= eps:
            raise ValueError("IR network is singular or contains floating/disconnected nodes")
        if pivot != col:
            aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= scale
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            if abs(factor) <= eps:
                continue
            for j in range(col, n + 1):
                aug[row][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


def analyze_ir_network(spec: IRNetworkSpec, *, max_drop_percent: float | None = None) -> dict:
    if not math.isfinite(spec.nominal_voltage_v) or spec.nominal_voltage_v <= 0:
        raise ValueError("nominal voltage must be finite and positive")
    if max_drop_percent is not None and (
            not math.isfinite(max_drop_percent) or max_drop_percent < 0):
        raise ValueError("max drop percent must be finite and non-negative")
    if not spec.nodes:
        raise ValueError("IR network must contain nodes")
    if not spec.resistors:
        raise ValueError("IR network must contain resistors")

    by_name: dict[str, IRNode] = {}
    for node in spec.nodes:
        if node.name in by_name:
            raise ValueError(f"duplicate IR node: {node.name}")
        if not math.isfinite(node.current_a) or node.current_a < 0:
            raise ValueError(f"current draw must be finite and non-negative for {node.name}")
        if node.fixed_voltage_v is not None and not math.isfinite(node.fixed_voltage_v):
            raise ValueError(f"fixed voltage must be finite for {node.name}")
        by_name[node.name] = node
    fixed = {name: node.fixed_voltage_v for name, node in by_name.items() if node.fixed_voltage_v is not None}
    if not fixed:
        raise ValueError("IR network needs at least one fixed-voltage source node")

    adjacency: dict[str, list[tuple[str, float]]] = {name: [] for name in by_name}
    for r in spec.resistors:
        if not math.isfinite(r.resistance_ohm) or r.resistance_ohm <= 0:
            raise ValueError(f"resistance must be finite and positive between {r.a} and {r.b}")
        if r.a not in by_name or r.b not in by_name:
            raise ValueError(f"unknown resistor endpoint: {r.a}-{r.b}")
        if r.a == r.b:
            raise ValueError(f"self resistor is invalid at {r.a}")
        g = 1.0 / r.resistance_ohm
        adjacency[r.a].append((r.b, g))
        adjacency[r.b].append((r.a, g))

    # Connectivity screening: every unknown node must reach at least one source.
    source_names = set(fixed)
    for start, node in by_name.items():
        if start in source_names:
            continue
        seen = {start}
        stack = [start]
        reaches_source = False
        while stack:
            cur = stack.pop()
            for nxt, _ in adjacency[cur]:
                if nxt in source_names:
                    reaches_source = True
                    stack.clear()
                    break
                if nxt not in seen:
                    seen.add(nxt); stack.append(nxt)
        if not reaches_source:
            raise ValueError(f"IR node {start} is disconnected from every voltage source")

    unknown = sorted(name for name in by_name if name not in fixed)
    index = {name: i for i, name in enumerate(unknown)}
    a = [[0.0 for _ in unknown] for _ in unknown]
    b = [0.0 for _ in unknown]
    for name in unknown:
        i = index[name]
        node = by_name[name]
        for neighbor, conductance in adjacency[name]:
            a[i][i] += conductance
            if neighbor in index:
                a[i][index[neighbor]] -= conductance
            else:
                b[i] += conductance * float(fixed[neighbor])
        # Positive current_a is current drawn out of the node into local load.
        b[i] -= node.current_a

    solved = _solve_linear(a, b) if unknown else []
    voltages = {name: float(v) for name, v in fixed.items()}
    voltages.update({name: solved[index[name]] for name in unknown})

    node_rows = []
    for name in sorted(by_name):
        v = voltages[name]
        drop = spec.nominal_voltage_v - v
        drop_percent = 100.0 * drop / spec.nominal_voltage_v
        node_rows.append({
            "node": name,
            "voltage_v": v,
            "current_a": by_name[name].current_a,
            "fixed": name in fixed,
            "drop_v": drop,
            "drop_percent": drop_percent,
            "violating": bool(max_drop_percent is not None and drop_percent > max_drop_percent),
        })

    branch_rows = []
    total_resistive_loss_w = 0.0
    for r in spec.resistors:
        current = (voltages[r.a] - voltages[r.b]) / r.resistance_ohm
        loss = current * current * r.resistance_ohm
        total_resistive_loss_w += loss
        branch_rows.append({"a": r.a, "b": r.b, "resistance_ohm": r.resistance_ohm, "current_a": current, "loss_w": loss})

    worst = max(node_rows, key=lambda row: (row["drop_percent"], row["node"]))
    violations = [row["node"] for row in node_rows if row["violating"]]
    return {
        "schema": "openeda-ir-network-v1",
        "analysis_class": "linear_resistive_dc_estimate",
        "signoff": False,
        "nominal_voltage_v": spec.nominal_voltage_v,
        "node_count": len(spec.nodes),
        "resistor_count": len(spec.resistors),
        "source_nodes": sorted(source_names),
        "total_load_current_a": sum(node.current_a for node in spec.nodes),
        "total_resistive_loss_w": total_resistive_loss_w,
        "worst_node": worst,
        "max_drop_percent": worst["drop_percent"],
        "nodes": node_rows,
        "branches": branch_rows,
        "limit_drop_percent": max_drop_percent,
        "violations": violations,
        "violation_count": len(violations),
        "passed": not violations,
        "model": "linear DC resistor network with fixed-voltage sources and static current sinks; not signoff IR/EM",
    }
