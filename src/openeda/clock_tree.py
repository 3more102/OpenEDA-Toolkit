from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class ClockTreeNode:
    name: str
    parent: str | None = None
    delay_ns: float = 0.0
    sink: bool = False


@dataclass(frozen=True)
class ClockTreeSpec:
    clock: str
    source: str
    nodes: tuple[ClockTreeNode, ...]


def load_clock_tree_spec(path: str | Path) -> ClockTreeSpec:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("nodes", [])
    if not isinstance(rows, list):
        raise ValueError("clock-tree nodes must be a list")
    nodes = tuple(
        ClockTreeNode(
            name=str(row["name"]),
            parent=(str(row["parent"]) if row.get("parent") is not None else None),
            delay_ns=float(row.get("delay_ns", 0.0)),
            sink=bool(row.get("sink", False)),
        )
        for row in rows
    )
    source = str(raw.get("source", ""))
    if not source:
        raise ValueError("clock-tree source is required")
    return ClockTreeSpec(str(raw.get("clock", source)), source, nodes)


def analyze_clock_tree(
    spec: ClockTreeSpec,
    *,
    max_skew_ns: float | None = None,
    max_fanout: int | None = None,
    max_latency_ns: float | None = None,
) -> dict:
    if max_skew_ns is not None and max_skew_ns < 0:
        raise ValueError("max skew must be non-negative")
    if max_fanout is not None and max_fanout <= 0:
        raise ValueError("max fanout must be positive")
    if max_latency_ns is not None and max_latency_ns < 0:
        raise ValueError("max latency must be non-negative")
    if not spec.nodes:
        raise ValueError("clock-tree must contain nodes")

    by_name: dict[str, ClockTreeNode] = {}
    for node in spec.nodes:
        if node.name in by_name:
            raise ValueError(f"duplicate clock-tree node: {node.name}")
        if node.delay_ns < 0:
            raise ValueError(f"negative clock-tree delay for {node.name}")
        by_name[node.name] = node
    if spec.source not in by_name:
        raise ValueError(f"clock-tree source not found: {spec.source}")

    source = by_name[spec.source]
    if source.parent is not None:
        raise ValueError("clock-tree source must not have a parent")

    children: dict[str, list[str]] = {name: [] for name in by_name}
    for node in spec.nodes:
        if node.name == spec.source:
            continue
        if node.parent is None:
            raise ValueError(f"non-source clock-tree node has no parent: {node.name}")
        if node.parent not in by_name:
            raise ValueError(f"unknown parent {node.parent} for {node.name}")
        children[node.parent].append(node.name)
    for value in children.values():
        value.sort()

    memo: dict[str, tuple[float, int]] = {spec.source: (source.delay_ns, 0)}

    def walk(name: str) -> tuple[float, int]:
        pending = []
        visiting = set()
        cursor = name
        while cursor not in memo:
            if cursor in visiting:
                raise ValueError(f"clock-tree cycle detected at {cursor}")
            visiting.add(cursor)
            pending.append(cursor)
            parent = by_name[cursor].parent
            assert parent is not None
            cursor = parent
        latency, depth = memo[cursor]
        for child in reversed(pending):
            latency += by_name[child].delay_ns
            depth += 1
            memo[child] = latency, depth
        return memo[name]

    # Force validation of every node, including disconnected cycles that are not sinks.
    for name in sorted(by_name):
        walk(name)

    sinks = [node for node in spec.nodes if node.sink]
    if not sinks:
        sinks = [by_name[name] for name, kids in children.items() if not kids]
    if not sinks:
        raise ValueError("clock-tree has no sinks")

    sink_rows = []
    for node in sorted(sinks, key=lambda n: n.name):
        latency, depth = walk(node.name)
        path = [node.name]
        while path[-1] != spec.source:
            parent = by_name[path[-1]].parent
            assert parent is not None
            path.append(parent)
        path.reverse()
        sink_rows.append({"sink": node.name, "latency_ns": latency, "depth": depth, "path": path})

    latencies = [row["latency_ns"] for row in sink_rows]
    min_latency = min(latencies)
    max_latency = max(latencies)
    skew = max_latency - min_latency
    fastest = min(sink_rows, key=lambda row: (row["latency_ns"], row["sink"]))
    slowest = max(sink_rows, key=lambda row: (row["latency_ns"], row["sink"]))

    fanout_rows = [
        {"node": name, "fanout": len(kids), "children": kids}
        for name, kids in sorted(children.items())
    ]
    worst_fanout = max(fanout_rows, key=lambda row: (row["fanout"], row["node"]))

    violations: list[dict] = []
    if max_skew_ns is not None and skew > max_skew_ns:
        violations.append({"type": "skew", "value": skew, "limit": max_skew_ns})
    if max_fanout is not None:
        for row in fanout_rows:
            if row["fanout"] > max_fanout:
                violations.append({"type": "fanout", "node": row["node"], "value": row["fanout"], "limit": max_fanout})
    if max_latency_ns is not None:
        for row in sink_rows:
            if row["latency_ns"] > max_latency_ns:
                violations.append({"type": "latency", "sink": row["sink"], "value": row["latency_ns"], "limit": max_latency_ns})

    return {
        "schema": "openeda-clock-tree-v1",
        "analysis_class": "analytical_clock_tree_quality",
        "signoff": False,
        "clock": spec.clock,
        "source": spec.source,
        "node_count": len(spec.nodes),
        "sink_count": len(sink_rows),
        "min_sink_latency_ns": min_latency,
        "max_sink_latency_ns": max_latency,
        "skew_ns": skew,
        "fastest_sink": fastest,
        "slowest_sink": slowest,
        "max_fanout": worst_fanout["fanout"],
        "worst_fanout_node": worst_fanout,
        "sinks": sink_rows,
        "fanout": fanout_rows,
        "limits": {"max_skew_ns": max_skew_ns, "max_fanout": max_fanout, "max_latency_ns": max_latency_ns},
        "violations": violations,
        "violation_count": len(violations),
        "passed": not violations,
        "model": "explicit clock-tree topology with additive segment delay; not CTS/signoff extraction",
    }
