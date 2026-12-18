from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import math
import re

from .spef import _unit_scale, _clean_name, _base_net


@dataclass(frozen=True)
class RCResistor:
    node_a: str
    node_b: str
    resistance_ohm: float


@dataclass(frozen=True)
class CouplingCap:
    victim_node: str
    aggressor_node: str
    capacitance_f: float


@dataclass
class DistributedRCNet:
    net: str
    ground_caps_f: dict[str, float]
    resistors: list[RCResistor]
    coupling_caps: list[CouplingCap]

    @property
    def nodes(self) -> tuple[str, ...]:
        names = set(self.ground_caps_f)
        for r in self.resistors:
            names.update((r.node_a, r.node_b))
        for c in self.coupling_caps:
            names.add(c.victim_node)
        return tuple(sorted(names))

    def to_dict(self) -> dict:
        return {
            "net": self.net,
            "nodes": list(self.nodes),
            "ground_caps_f": dict(sorted(self.ground_caps_f.items())),
            "resistors": [asdict(x) for x in self.resistors],
            "coupling_caps": [asdict(x) for x in self.coupling_caps],
        }


def _parse_name_map(lines: list[str]) -> tuple[dict[str, str], float, float]:
    c_scale = 1e-12
    r_scale = 1.0
    name_map: dict[str, str] = {}
    in_name_map = False
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("*C_UNIT"):
            p = line.split(); c_scale = _unit_scale(p[1], p[2])
        elif line.startswith("*R_UNIT"):
            p = line.split(); r_scale = _unit_scale(p[1], p[2])
        elif line == "*NAME_MAP":
            in_name_map = True
        elif in_name_map and re.match(r"^\*\d+\s+", line):
            k, v = line.split(None, 1); name_map[k] = _clean_name(v)
        elif in_name_map and line.startswith("*") and not re.match(r"^\*\d+\s+", line):
            in_name_map = False
    return name_map, c_scale, r_scale


def parse_distributed_spef_net(path: str | Path, net_name: str) -> DistributedRCNet:
    """Parse one SPEF D_NET into a distributed RC topology.

    The parser intentionally keeps only topology needed by the lightweight
    transient screener. It does not claim to implement every SPEF construct.
    """
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    name_map, c_scale, r_scale = _parse_name_map(lines)

    def resolve(name: str) -> str:
        return name_map.get(name, _clean_name(name))

    target_start = None
    resolved_target = resolve(net_name)
    for i, raw in enumerate(lines):
        row = raw.strip()
        if row.startswith("*D_NET"):
            p = row.split()
            if len(p) >= 2 and resolve(p[1]) == resolved_target:
                target_start = i
                break
    if target_start is None:
        raise ValueError(f"SPEF net not found: {net_name}")

    ground: dict[str, float] = {}
    resistors: list[RCResistor] = []
    couplings: list[CouplingCap] = []
    section = None
    i = target_start + 1
    while i < len(lines):
        row = lines[i].strip()
        if row.startswith("*D_NET") or row == "*END":
            break
        if row in {"*CONN", "*CAP", "*RES"}:
            section = row; i += 1; continue
        if row and not row.startswith("*"):
            cols = row.split()
            if section == "*CAP":
                try:
                    if len(cols) == 3:
                        node = resolve(cols[1]); cap = float(cols[2]) * c_scale
                        ground[node] = ground.get(node, 0.0) + cap
                    elif len(cols) >= 4:
                        a = resolve(cols[-3]); b = resolve(cols[-2]); cap = float(cols[-1]) * c_scale
                        a_on = _base_net(a) == resolved_target
                        b_on = _base_net(b) == resolved_target
                        if a_on and not b_on:
                            couplings.append(CouplingCap(a, b, cap))
                        elif b_on and not a_on:
                            couplings.append(CouplingCap(b, a, cap))
                        elif a_on and b_on:
                            # A same-net CAP entry is a distributed internal capacitance.
                            # Split it equally to ground for this diagonal-C screening model.
                            ground[a] = ground.get(a, 0.0) + cap / 2.0
                            ground[b] = ground.get(b, 0.0) + cap / 2.0
                except ValueError:
                    pass
            elif section == "*RES" and len(cols) >= 4:
                try:
                    a = resolve(cols[-3]); b = resolve(cols[-2]); r = float(cols[-1]) * r_scale
                    if r > 0:
                        resistors.append(RCResistor(a, b, r))
                except ValueError:
                    pass
        i += 1

    model = DistributedRCNet(resolved_target, ground, resistors, couplings)
    if not model.nodes:
        raise ValueError(f"SPEF net {net_name} has no distributed topology")
    if not model.resistors:
        raise ValueError(f"SPEF net {net_name} has no resistor topology")
    return model


def _solve_linear(a: list[list[float]], b: list[float]) -> list[float]:
    """Small dense Gaussian elimination with partial pivoting."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[pivot][col]) < 1e-24:
            raise ValueError("singular RC network matrix; check connectivity/driver resistance")
        m[col], m[pivot] = m[pivot], m[col]
        piv = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= piv
        for r in range(n):
            if r == col:
                continue
            f = m[r][col]
            if f == 0:
                continue
            for j in range(col, n + 1):
                m[r][j] -= f * m[col][j]
    return [m[i][n] for i in range(n)]


def simulate_crosstalk_transient(
    model: DistributedRCNet,
    *,
    driver_node: str,
    receiver_node: str,
    driver_resistance_ohm: float = 50.0,
    victim_dc_v: float = 0.0,
    aggressor_step_v: float = 1.0,
    aggressor_rise_ns: float = 0.05,
    duration_ns: float = 1.0,
    timestep_ns: float = 0.005,
    receiver_threshold_v: float | None = None,
) -> dict:
    """Backward-Euler distributed RC crosstalk transient screening.

    Coupling capacitors connect victim nodes to a common ideal aggressor ramp.
    This is intentionally a linear early-analysis model: no nonlinear cell
    drivers/receivers, distributed aggressor resistance, or signoff noise windows.
    """
    if driver_resistance_ohm <= 0:
        raise ValueError("driver_resistance_ohm must be > 0")
    if aggressor_rise_ns <= 0 or duration_ns <= 0 or timestep_ns <= 0:
        raise ValueError("rise/duration/timestep must be > 0")
    if timestep_ns > duration_ns:
        raise ValueError("timestep_ns cannot exceed duration_ns")
    nodes = list(model.nodes)
    if driver_node not in nodes:
        raise ValueError(f"unknown driver node: {driver_node}")
    if receiver_node not in nodes:
        raise ValueError(f"unknown receiver node: {receiver_node}")
    idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    dt = timestep_ns * 1e-9

    cdiag = [max(0.0, model.ground_caps_f.get(name, 0.0)) for name in nodes]
    coupling_by_node = [0.0] * n
    for c in model.coupling_caps:
        if c.victim_node in idx:
            coupling_by_node[idx[c.victim_node]] += c.capacitance_f
            cdiag[idx[c.victim_node]] += c.capacitance_f

    g = [[0.0] * n for _ in range(n)]
    for r in model.resistors:
        ia, ib = idx[r.node_a], idx[r.node_b]
        cond = 1.0 / r.resistance_ohm
        g[ia][ia] += cond; g[ib][ib] += cond
        g[ia][ib] -= cond; g[ib][ia] -= cond
    gd = 1.0 / driver_resistance_ohm
    g[idx[driver_node]][idx[driver_node]] += gd

    a = [row[:] for row in g]
    for i in range(n):
        a[i][i] += cdiag[i] / dt

    volt = [victim_dc_v] * n
    samples: list[dict] = []
    peak = -math.inf
    peak_t = 0.0
    peak_abs = -1.0
    crossing_times: list[float] = []
    prev_recv = volt[idx[receiver_node]]

    steps = int(math.ceil(duration_ns / timestep_ns))
    for step in range(1, steps + 1):
        t_ns = min(duration_ns, step * timestep_ns)
        prev_t_ns = (step - 1) * timestep_ns
        if t_ns <= prev_t_ns:
            break
        step_dt = dt
        step_matrix = a
        if t_ns < step * timestep_ns:
            step_dt = (t_ns - prev_t_ns) * 1e-9
            step_matrix = [row[:] for row in g]
            for i in range(n):
                step_matrix[i][i] += cdiag[i] / step_dt
        va_prev = aggressor_step_v * min(1.0, prev_t_ns / aggressor_rise_ns)
        va_new = aggressor_step_v * min(1.0, t_ns / aggressor_rise_ns)
        dva = va_new - va_prev
        rhs = [(cdiag[i] / step_dt) * volt[i] + (coupling_by_node[i] / step_dt) * dva for i in range(n)]
        rhs[idx[driver_node]] += gd * victim_dc_v
        volt = _solve_linear(step_matrix, rhs)
        recv = volt[idx[receiver_node]]
        samples.append({"time_ns": round(t_ns, 12), "receiver_voltage_v": recv, "aggressor_voltage_v": va_new})
        if abs(recv - victim_dc_v) > peak_abs:
            peak_abs = abs(recv - victim_dc_v); peak = recv; peak_t = t_ns
        if receiver_threshold_v is not None:
            lo = min(prev_recv, recv); hi = max(prev_recv, recv)
            if lo < receiver_threshold_v <= hi:
                crossing_times.append(t_ns)
        prev_recv = recv

    return {
        "schema": "openeda-distributed-si-v1",
        "analysis_class": "distributed_rc_transient_screening",
        "signoff": False,
        "net": model.net,
        "driver_node": driver_node,
        "receiver_node": receiver_node,
        "nodes": n,
        "resistors": len(model.resistors),
        "coupling_caps": len(model.coupling_caps),
        "driver_resistance_ohm": driver_resistance_ohm,
        "victim_dc_v": victim_dc_v,
        "aggressor_step_v": aggressor_step_v,
        "aggressor_rise_ns": aggressor_rise_ns,
        "duration_ns": duration_ns,
        "timestep_ns": timestep_ns,
        "peak_receiver_voltage_v": peak,
        "peak_noise_magnitude_v": peak_abs,
        "peak_time_ns": peak_t,
        "receiver_threshold_v": receiver_threshold_v,
        "threshold_crossings": crossing_times,
        "samples": samples,
        "model": "linear backward-Euler victim RC network with ideal common aggressor ramp; screening only, not signoff SI",
    }
