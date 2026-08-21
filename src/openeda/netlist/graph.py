from __future__ import annotations

from dataclasses import dataclass, field
from collections import deque

from .model import Netlist


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    kind: str
    delay: float = 0.0
    min_delay: float | None = None
    ref: str | None = None

    @property
    def early_delay(self) -> float:
        return self.delay if self.min_delay is None else self.min_delay


@dataclass
class DirectedGraph:
    nodes: set[str] = field(default_factory=set)
    edges: list[Edge] = field(default_factory=list)

    def add_node(self, node: str) -> None:
        self.nodes.add(node)

    def add_edge(
        self,
        src: str,
        dst: str,
        kind: str,
        delay: float = 0.0,
        min_delay: float | None = None,
        ref: str | None = None,
    ) -> None:
        self.nodes.update((src, dst))
        self.edges.append(Edge(src, dst, kind, delay, min_delay, ref))

    def successors(self) -> dict[str, list[Edge]]:
        out = {n: [] for n in self.nodes}
        for edge in self.edges:
            out[edge.src].append(edge)
        return out

    def predecessors(self) -> dict[str, list[Edge]]:
        out = {n: [] for n in self.nodes}
        for edge in self.edges:
            out[edge.dst].append(edge)
        return out

    def topological_order(self) -> list[str]:
        indegree = {n: 0 for n in self.nodes}
        succ = self.successors()
        for edge in self.edges:
            indegree[edge.dst] += 1

        queue = deque(sorted(n for n, degree in indegree.items() if degree == 0))
        order: list[str] = []
        while queue:
            node = queue.popleft()
            order.append(node)
            for edge in sorted(succ[node], key=lambda e: (e.dst, e.kind)):
                indegree[edge.dst] -= 1
                if indegree[edge.dst] == 0:
                    queue.append(edge.dst)

        if len(order) != len(self.nodes):
            cyclic = sorted(n for n, degree in indegree.items() if degree > 0)
            preview = ", ".join(cyclic[:8])
            raise ValueError(f"combinational cycle detected involving: {preview}")
        return order


    def to_dot(self, name: str = "openeda_graph") -> str:
        def esc(value: str) -> str:
            return value.replace("\\", "\\\\").replace('"', '\\"')

        lines = [f'digraph "{esc(name)}" {{', "  rankdir=LR;"]
        for node in sorted(self.nodes):
            shape = "box" if node.startswith("port:") else "ellipse"
            lines.append(f'  "{esc(node)}" [shape={shape}];')
        for edge in self.edges:
            label = edge.kind if edge.delay == 0 else f"{edge.kind} {edge.delay:g}"
            if edge.min_delay is not None and edge.min_delay != edge.delay:
                label += f" [{edge.min_delay:g},{edge.delay:g}]"
            lines.append(f'  "{esc(edge.src)}" -> "{esc(edge.dst)}" [label="{esc(label)}"];')
        lines.append("}")
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict:
        return {
            "nodes": sorted(self.nodes),
            "edges": [
                {"src": e.src, "dst": e.dst, "kind": e.kind, "delay": e.delay, **({"min_delay": e.min_delay} if e.min_delay is not None else {}), **({"ref": e.ref} if e.ref else {})}
                for e in self.edges
            ],
        }


def port_node(name: str) -> str:
    return f"port:{name}"


def pin_node(cell: str, pin: str) -> str:
    return f"pin:{cell}/{pin}"


def build_connectivity_graph(netlist: Netlist) -> DirectedGraph:
    """Build a directed combinational connectivity graph.

    Net edges connect drivers to cell input pins/output ports. Cell-arc edges
    connect every declared input pin to every declared output pin. The latter
    are delay-free here; the STA layer replaces them with library timing arcs.
    """
    graph = DirectedGraph()
    net_drivers: dict[str, str] = {}
    net_sinks: dict[str, list[str]] = {net: [] for net in netlist.nets}

    for port in netlist.ports.values():
        node = port_node(port.name)
        graph.add_node(node)
        if port.direction == "input":
            net_drivers[port.net] = node
        elif port.direction == "output":
            net_sinks.setdefault(port.net, []).append(node)

    for cell in netlist.cells.values():
        ct = netlist.cell_types[cell.type]
        for pin in ct.inputs:
            if pin not in cell.connections:
                continue
            node = pin_node(cell.name, pin)
            graph.add_node(node)
            net_sinks.setdefault(cell.connections[pin], []).append(node)
        for pin in ct.outputs:
            if pin not in cell.connections:
                continue
            node = pin_node(cell.name, pin)
            graph.add_node(node)
            net_drivers[cell.connections[pin]] = node

        for in_pin in ct.inputs:
            if in_pin not in cell.connections:
                continue
            for out_pin in ct.outputs:
                if out_pin not in cell.connections:
                    continue
                graph.add_edge(
                    pin_node(cell.name, in_pin),
                    pin_node(cell.name, out_pin),
                    kind="cell_arc",
                    ref=f"{cell.type}:{in_pin}->{out_pin}",
                )

    for net in sorted(netlist.nets):
        driver = net_drivers.get(net)
        if not driver:
            continue
        for sink in sorted(net_sinks.get(net, [])):
            graph.add_edge(driver, sink, kind="net", ref=net)

    return graph
