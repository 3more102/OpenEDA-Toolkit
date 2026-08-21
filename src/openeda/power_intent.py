from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import json
from pathlib import Path
from typing import Iterable

from .netlist import Netlist


@dataclass(frozen=True)
class PowerDomain:
    name: str
    voltage: float | None = None
    elements: tuple[str, ...] = ()
    always_on: bool = False


@dataclass(frozen=True)
class InterfaceStrategy:
    name: str
    kind: str
    source_domain: str
    sink_domain: str
    cell_types: tuple[str, ...]
    clamp_value: int | None = None


@dataclass(frozen=True)
class RetentionStrategy:
    name: str
    domain: str
    elements: tuple[str, ...]
    cell_types: tuple[str, ...]


@dataclass(frozen=True)
class PowerState:
    name: str
    domains: dict[str, str]


@dataclass
class PowerIntent:
    domains: dict[str, PowerDomain]
    default_domain: str | None = None
    port_domains: dict[str, str] = field(default_factory=dict)
    level_shifters: list[InterfaceStrategy] = field(default_factory=list)
    isolations: list[InterfaceStrategy] = field(default_factory=list)
    retentions: list[RetentionStrategy] = field(default_factory=list)
    power_states: list[PowerState] = field(default_factory=list)
    source: str | None = None

    @classmethod
    def from_dict(cls, data: dict, *, source: str | None = None) -> "PowerIntent":
        domains: dict[str, PowerDomain] = {}
        for row in data.get("domains", []):
            dom = PowerDomain(
                name=str(row["name"]),
                voltage=float(row["voltage"]) if row.get("voltage") is not None else None,
                elements=tuple(str(x) for x in row.get("elements", [])),
                always_on=bool(row.get("always_on", False)),
            )
            if dom.name in domains:
                raise ValueError(f"duplicate power domain: {dom.name}")
            domains[dom.name] = dom

        def load_interfaces(key: str, kind: str) -> list[InterfaceStrategy]:
            out: list[InterfaceStrategy] = []
            for row in data.get(key, []):
                clamp = row.get("clamp_value")
                if clamp is not None:
                    clamp = int(clamp)
                    if clamp not in (0, 1):
                        raise ValueError(f"{kind} strategy {row.get('name')} clamp_value must be 0 or 1")
                out.append(
                    InterfaceStrategy(
                        name=str(row["name"]),
                        kind=kind,
                        source_domain=str(row["from"]),
                        sink_domain=str(row["to"]),
                        cell_types=tuple(str(x) for x in row.get("cell_types", [])),
                        clamp_value=clamp,
                    )
                )
            return out

        retentions = [
            RetentionStrategy(
                name=str(row["name"]),
                domain=str(row["domain"]),
                elements=tuple(str(x) for x in row.get("elements", [])),
                cell_types=tuple(str(x) for x in row.get("cell_types", [])),
            )
            for row in data.get("retention", data.get("retentions", []))
        ]
        states = [
            PowerState(name=str(row["name"]), domains={str(k): str(v).upper() for k, v in row.get("domains", {}).items()})
            for row in data.get("power_states", [])
        ]
        intent = cls(
            domains=domains,
            default_domain=data.get("default_domain"),
            port_domains={str(k): str(v) for k, v in data.get("port_domains", {}).items()},
            level_shifters=load_interfaces("level_shifters", "level_shifter"),
            isolations=load_interfaces("isolation", "isolation") + load_interfaces("isolations", "isolation"),
            retentions=retentions,
            power_states=states,
            source=source,
        )
        intent.validate()
        return intent

    @classmethod
    def from_json(cls, path: str | Path) -> "PowerIntent":
        p = Path(path)
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")), source=str(p))

    def validate(self) -> None:
        if not self.domains:
            raise ValueError("power intent must define at least one domain")
        if self.default_domain is not None and self.default_domain not in self.domains:
            raise ValueError(f"default_domain {self.default_domain} is not defined")
        for port, domain in self.port_domains.items():
            if domain not in self.domains:
                raise ValueError(f"port {port} references unknown power domain {domain}")
        for row in [*self.level_shifters, *self.isolations]:
            if row.source_domain not in self.domains or row.sink_domain not in self.domains:
                raise ValueError(f"strategy {row.name} references an unknown power domain")
            if not row.cell_types:
                raise ValueError(f"strategy {row.name} must define at least one cell_type")
        for row in self.retentions:
            if row.domain not in self.domains:
                raise ValueError(f"retention strategy {row.name} references unknown power domain {row.domain}")
            if not row.elements or not row.cell_types:
                raise ValueError(f"retention strategy {row.name} requires elements and cell_types")
        for state in self.power_states:
            unknown = set(state.domains) - set(self.domains)
            if unknown:
                raise ValueError(f"power state {state.name} references unknown domains: {', '.join(sorted(unknown))}")
            bad = {v for v in state.domains.values() if v not in {"ON", "OFF"}}
            if bad:
                raise ValueError(f"power state {state.name} uses unsupported states: {', '.join(sorted(bad))}")


@dataclass(frozen=True)
class _Endpoint:
    kind: str
    name: str
    domain: str | None


@dataclass(frozen=True)
class _InterfaceHop:
    instance: str
    cell_type: str
    roles: tuple[tuple[str, str, str, str], ...]  # kind, strategy, from, to

    def to_dict(self) -> dict:
        return {
            "instance": self.instance,
            "cell_type": self.cell_type,
            "roles": [
                {"kind": kind, "strategy": strategy, "from": src, "to": dst}
                for kind, strategy, src, dst in self.roles
            ],
        }


def _matches(name: str, patterns: Iterable[str]) -> bool:
    return any(fnmatchcase(name, pat) for pat in patterns)


def _assign_cell_domains(netlist: Netlist, intent: PowerIntent, interface_types: set[str]) -> tuple[dict[str, str | None], list[dict]]:
    assigned: dict[str, str | None] = {}
    findings: list[dict] = []
    for name, cell in sorted(netlist.cells.items()):
        if cell.type in interface_types:
            assigned[name] = None
            continue
        matches = [dom.name for dom in intent.domains.values() if _matches(name, dom.elements)]
        if len(matches) > 1:
            findings.append({"severity": "ERROR", "code": "DOMAIN_OVERLAP", "object": name, "message": f"cell matches multiple power domains: {', '.join(matches)}"})
            assigned[name] = None
        elif matches:
            assigned[name] = matches[0]
        else:
            assigned[name] = intent.default_domain
            if intent.default_domain is None:
                findings.append({"severity": "WARNING", "code": "DOMAIN_UNASSIGNED", "object": name, "message": "cell is not assigned to a power domain"})
    return assigned, findings


def _isolation_risk(intent: PowerIntent, src: str, dst: str) -> tuple[bool, list[str]]:
    risky_states: list[str] = []
    if intent.power_states:
        for state in intent.power_states:
            if state.domains.get(src) == "OFF" and state.domains.get(dst) == "ON":
                risky_states.append(state.name)
        return bool(risky_states), risky_states
    src_dom = intent.domains[src]
    dst_dom = intent.domains[dst]
    if not src_dom.always_on and dst_dom.always_on:
        return True, ["implicit:switchable_to_always_on"]
    return False, []


def _strategy_match(hops: list[_InterfaceHop], *, kind: str, src: str, dst: str) -> list[dict]:
    matched: list[dict] = []
    for hop in hops:
        for role_kind, strategy, role_src, role_dst in hop.roles:
            if role_kind == kind and role_src == src and role_dst == dst:
                matched.append({"instance": hop.instance, "cell_type": hop.cell_type, "strategy": strategy})
    return matched


def analyze_power_intent(netlist: Netlist, intent: PowerIntent, *, voltage_tolerance: float = 1e-6, max_interface_depth: int = 8) -> dict:
    """Audit structural multi-voltage crossings against explicit OpenEDA power intent.

    This is an implementation-oriented structural audit.  It is deliberately not
    presented as IEEE 1801 signoff and it does not model analog power sequencing.
    """
    if voltage_tolerance < 0:
        raise ValueError("voltage_tolerance must be non-negative")
    if max_interface_depth < 1:
        raise ValueError("max_interface_depth must be >= 1")

    strategies = [*intent.level_shifters, *intent.isolations]
    interface_roles: dict[str, list[tuple[str, str, str, str]]] = {}
    for strategy in strategies:
        for cell_type in strategy.cell_types:
            interface_roles.setdefault(cell_type, []).append((strategy.kind, strategy.name, strategy.source_domain, strategy.sink_domain))
    interface_types = set(interface_roles)
    cell_domains, findings = _assign_cell_domains(netlist, intent, interface_types)

    for state in intent.power_states:
        missing = sorted(set(intent.domains) - set(state.domains))
        if missing:
            findings.append({"severity": "WARNING", "code": "POWER_STATE_INCOMPLETE", "object": state.name, "message": f"state omits domains: {', '.join(missing)}"})

    # Build sinks by net and primary-output sinks.
    cell_sinks: dict[str, list[tuple[str, str]]] = {net: [] for net in netlist.nets}
    for cell in netlist.cells.values():
        ct = netlist.cell_types[cell.type]
        for pin in ct.inputs:
            net = cell.connections.get(pin)
            if net is not None:
                cell_sinks.setdefault(net, []).append((cell.name, pin))
    output_sinks: dict[str, list[str]] = {net: [] for net in netlist.nets}
    for port in netlist.ports.values():
        if port.direction == "output":
            output_sinks.setdefault(port.net, []).append(port.name)

    def port_domain(name: str) -> str | None:
        return intent.port_domains.get(name, intent.default_domain)

    crossings: list[dict] = []
    seen_crossings: set[tuple] = set()

    def walk(source: _Endpoint, net: str, hops: list[_InterfaceHop], visited: frozenset[str]) -> None:
        # A top output terminates the interface path.
        for port_name in sorted(output_sinks.get(net, [])):
            dst = _Endpoint("port", port_name, port_domain(port_name))
            record(source, dst, net, hops)
        for cell_name, pin in sorted(cell_sinks.get(net, [])):
            cell = netlist.cells[cell_name]
            if cell.type in interface_types:
                if cell_name in visited or len(hops) >= max_interface_depth:
                    continue
                roles = tuple(sorted(interface_roles[cell.type]))
                hop = _InterfaceHop(cell_name, cell.type, roles)
                ct = netlist.cell_types[cell.type]
                for out_pin in ct.outputs:
                    out_net = cell.connections.get(out_pin)
                    if out_net is not None:
                        walk(source, out_net, [*hops, hop], visited | {cell_name})
            else:
                dst = _Endpoint("pin", f"{cell_name}/{pin}", cell_domains.get(cell_name))
                record(source, dst, net, hops)

    def record(source: _Endpoint, sink: _Endpoint, terminal_net: str, hops: list[_InterfaceHop]) -> None:
        if source.domain is None or sink.domain is None or source.domain == sink.domain:
            return
        key = (source.kind, source.name, source.domain, sink.kind, sink.name, sink.domain, tuple((h.instance, h.cell_type) for h in hops))
        if key in seen_crossings:
            return
        seen_crossings.add(key)
        src_dom = intent.domains[source.domain]
        dst_dom = intent.domains[sink.domain]
        voltage_delta = None
        ls_required = False
        if src_dom.voltage is not None and dst_dom.voltage is not None:
            voltage_delta = dst_dom.voltage - src_dom.voltage
            ls_required = abs(voltage_delta) > voltage_tolerance
        else:
            # If an explicit LS strategy exists for this pair, treat it as a required policy.
            ls_required = any(x.source_domain == source.domain and x.sink_domain == sink.domain for x in intent.level_shifters)
        ls_devices = _strategy_match(hops, kind="level_shifter", src=source.domain, dst=sink.domain)
        isolation_required, risky_states = _isolation_risk(intent, source.domain, sink.domain)
        iso_devices = _strategy_match(hops, kind="isolation", src=source.domain, dst=sink.domain)

        status = "PASS"
        issues: list[str] = []
        if ls_required and not ls_devices:
            issues.append("MISSING_LEVEL_SHIFTER")
            findings.append({
                "severity": "ERROR", "code": "MISSING_LEVEL_SHIFTER", "object": f"{source.name}->{sink.name}",
                "message": f"crossing {source.domain}->{sink.domain} requires level shifting but no matching level-shifter cell is present",
            })
        if isolation_required and not iso_devices:
            issues.append("MISSING_ISOLATION")
            findings.append({
                "severity": "ERROR", "code": "MISSING_ISOLATION", "object": f"{source.name}->{sink.name}",
                "message": f"crossing {source.domain}->{sink.domain} can be active while the source domain is OFF; no matching isolation cell is present",
            })
        if issues:
            status = "ERROR"
        crossings.append({
            "source": {"kind": source.kind, "object": source.name, "domain": source.domain, "voltage": src_dom.voltage},
            "sink": {"kind": sink.kind, "object": sink.name, "domain": sink.domain, "voltage": dst_dom.voltage},
            "terminal_net": terminal_net,
            "voltage_delta": voltage_delta,
            "level_shifter_required": ls_required,
            "level_shifter_devices": ls_devices,
            "isolation_required": isolation_required,
            "isolation_risk_states": risky_states,
            "isolation_devices": iso_devices,
            "interface_path": [h.to_dict() for h in hops],
            "status": status,
            "issues": issues,
        })

    # Primary inputs and non-interface cell outputs are logical sources.
    for port in sorted(netlist.ports.values(), key=lambda x: x.name):
        if port.direction == "input":
            walk(_Endpoint("port", port.name, port_domain(port.name)), port.net, [], frozenset())
    for cell in sorted(netlist.cells.values(), key=lambda x: x.name):
        if cell.type in interface_types:
            continue
        ct = netlist.cell_types[cell.type]
        for pin in ct.outputs:
            net = cell.connections.get(pin)
            if net is not None:
                walk(_Endpoint("pin", f"{cell.name}/{pin}", cell_domains.get(cell.name)), net, [], frozenset())

    # Retention policies audit the actual implemented type on named state elements.
    retention_rows: list[dict] = []
    for strategy in intent.retentions:
        matched = [name for name in sorted(netlist.cells) if _matches(name, strategy.elements)]
        if not matched:
            findings.append({"severity": "WARNING", "code": "RETENTION_SELECTOR_EMPTY", "object": strategy.name, "message": "retention selector matched no cells"})
        bad: list[dict] = []
        for name in matched:
            cell = netlist.cells[name]
            if cell_domains.get(name) != strategy.domain:
                bad.append({"cell": name, "cell_type": cell.type, "reason": "wrong_domain"})
            elif cell.type not in strategy.cell_types:
                bad.append({"cell": name, "cell_type": cell.type, "reason": "non_retention_type"})
        if bad:
            findings.append({"severity": "ERROR", "code": "RETENTION_IMPLEMENTATION_MISMATCH", "object": strategy.name, "message": f"{len(bad)} selected cell(s) do not implement the required retention strategy"})
        retention_rows.append({"strategy": strategy.name, "domain": strategy.domain, "matched": len(matched), "violations": bad, "status": "PASS" if not bad else "ERROR"})

    severity_rank = {"INFO": 0, "WARNING": 1, "ERROR": 2, "FATAL": 3}
    findings = sorted(findings, key=lambda x: (-severity_rank.get(x["severity"], 0), x["code"], x.get("object", "")))
    error_count = sum(x["severity"] in {"ERROR", "FATAL"} for x in findings)
    warning_count = sum(x["severity"] == "WARNING" for x in findings)
    return {
        "schema": "openeda-power-intent-audit-v1",
        "schema_revision": 1,
        "analysis_scope": "structural multi-voltage implementation audit; not IEEE 1801/foundry signoff",
        "ready": error_count == 0,
        "summary": {
            "domains": len(intent.domains),
            "crossings": len(crossings),
            "crossing_errors": sum(x["status"] == "ERROR" for x in crossings),
            "retention_strategies": len(retention_rows),
            "warnings": warning_count,
            "errors": error_count,
        },
        "domains": [
            {"name": d.name, "voltage": d.voltage, "always_on": d.always_on, "elements": list(d.elements)}
            for d in sorted(intent.domains.values(), key=lambda x: x.name)
        ],
        "cell_domains": {name: domain for name, domain in sorted(cell_domains.items()) if domain is not None},
        "crossings": sorted(crossings, key=lambda x: (x["source"]["object"], x["sink"]["object"])),
        "retention": retention_rows,
        "findings": findings,
        "power_states": [{"name": x.name, "domains": dict(sorted(x.domains.items()))} for x in intent.power_states],
    }


def load_power_intent(path: str | Path) -> PowerIntent:
    return PowerIntent.from_json(path)
