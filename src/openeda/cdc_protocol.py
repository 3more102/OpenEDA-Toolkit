from __future__ import annotations

from dataclasses import dataclass, asdict
from fnmatch import fnmatchcase
import json
from pathlib import Path

from .cdc import CDCReport, Crossing


_KINDS = {"coherent_bus", "gray_bus", "handshake", "bundled_data"}


def _patterns(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(x) for x in value)


@dataclass(frozen=True)
class CDCProtocolIntent:
    id: str
    kind: str
    source_domain: str = "*"
    destination_domain: str = "*"
    members: tuple[str, ...] = ()
    request: tuple[str, ...] = ()
    acknowledge: tuple[str, ...] = ()
    data: tuple[str, ...] = ()
    control: tuple[str, ...] = ()
    reason: str = ""
    # Optional dynamic-trace requirements used by ``cdc-temporal``.
    max_latency_ns: float | None = None
    require_request_hold: bool = True
    data_setup_ns: float = 0.0
    data_hold_ns: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "CDCProtocolIntent":
        ident = str(data.get("id", "")).strip()
        if not ident:
            raise ValueError("CDC protocol intent requires a non-empty id")
        kind = str(data.get("kind", "")).strip().lower()
        if kind not in _KINDS:
            raise ValueError(f"unsupported CDC protocol kind: {kind}")
        intent = cls(
            id=ident,
            kind=kind,
            source_domain=str(data.get("source_domain", "*")),
            destination_domain=str(data.get("destination_domain", "*")),
            members=_patterns(data.get("members")),
            request=_patterns(data.get("request")),
            acknowledge=_patterns(data.get("acknowledge")),
            data=_patterns(data.get("data")),
            control=_patterns(data.get("control")),
            reason=str(data.get("reason", "")),
            max_latency_ns=None if data.get("max_latency_ns") is None else float(data.get("max_latency_ns")),
            require_request_hold=bool(data.get("require_request_hold", True)),
            data_setup_ns=float(data.get("data_setup_ns", 0.0)),
            data_hold_ns=float(data.get("data_hold_ns", 0.0)),
        )
        if kind in {"coherent_bus", "gray_bus"} and not intent.members:
            raise ValueError(f"{kind} protocol {ident!r} requires members")
        if kind == "handshake" and (not intent.request or not intent.acknowledge):
            raise ValueError(f"handshake protocol {ident!r} requires request and acknowledge patterns")
        if kind == "bundled_data" and (not intent.data or not intent.control):
            raise ValueError(f"bundled_data protocol {ident!r} requires data and control patterns")
        if intent.max_latency_ns is not None and intent.max_latency_ns < 0:
            raise ValueError(f"protocol {ident!r} max_latency_ns cannot be negative")
        if intent.data_setup_ns < 0 or intent.data_hold_ns < 0:
            raise ValueError(f"protocol {ident!r} bundled-data timing windows cannot be negative")
        return intent

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "members": list(self.members),
            "request": list(self.request),
            "acknowledge": list(self.acknowledge),
            "data": list(self.data),
            "control": list(self.control),
        }


def load_cdc_protocol_intents(path: str | Path) -> list[CDCProtocolIntent]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = data.get("protocols", data) if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError("CDC protocol file must contain a list or {'protocols': [...]} object")
    intents = [CDCProtocolIntent.from_dict(x) for x in raw]
    ids = [x.id for x in intents]
    if len(ids) != len(set(ids)):
        raise ValueError("CDC protocol intent ids must be unique")
    return intents


def _crossing_label(c: Crossing) -> str:
    return "/".join(x for x in (c.source_cell, c.source_pin, c.source_net) if x)


def _matches_signal(c: Crossing, patterns: tuple[str, ...]) -> bool:
    values = [c.source_net, c.source_cell or "", c.source_pin or "", _crossing_label(c)]
    return any(fnmatchcase(value, pattern) for pattern in patterns for value in values)


def _matches_domains(c: Crossing, source: str, destination: str) -> bool:
    src = c.source_domain or ""
    dst = c.destination_domain or ""
    return fnmatchcase(src, source) and fnmatchcase(dst, destination)


def _rows(crossings: list[Crossing]) -> list[dict]:
    return [x.to_dict() for x in sorted(crossings, key=lambda c: (c.source_net, c.destination_cell, c.destination_pin))]


def _all_synchronized(crossings: list[Crossing]) -> bool:
    return bool(crossings) and all(x.classification == "synchronized_2ff" for x in crossings)


def _finding(protocol: CDCProtocolIntent, status: str, code: str, message: str, crossings: list[Crossing], **extra) -> dict:
    return {
        "protocol_id": protocol.id,
        "kind": protocol.kind,
        "status": status,
        "code": code,
        "message": message,
        "crossings": _rows(crossings),
        **extra,
    }


def analyze_cdc_protocols(report: CDCReport, intents: list[CDCProtocolIntent], *, strict_coverage: bool = False) -> dict:
    """Audit structural CDC findings against explicit protocol intent.

    The checker proves only structural evidence: recognized two-flop synchronizers,
    crossing direction, and whether coherent multi-bit signals are being synchronized
    independently. Temporal properties such as Gray one-bit transitions, bundled-data
    stability, and request/ack liveness require formal/dynamic verification.
    """
    findings: list[dict] = []
    coverage_owners: dict[int, set[str]] = {}
    crossings = list(report.crossings)

    def cover(pairs, protocol_id: str) -> None:
        for idx, _ in pairs:
            coverage_owners.setdefault(idx, set()).add(protocol_id)

    for protocol in intents:
        forward = [
            (idx, c) for idx, c in enumerate(crossings)
            if _matches_domains(c, protocol.source_domain, protocol.destination_domain)
        ]

        if protocol.kind in {"coherent_bus", "gray_bus"}:
            matched = [(idx, c) for idx, c in forward if _matches_signal(c, protocol.members)]
            cover(matched, protocol.id)
            rows = [c for _, c in matched]
            if not rows:
                findings.append(_finding(protocol, "ERROR", "no_matching_crossings", "no CDC crossings matched the declared protocol members", []))
                continue
            unsafe = [c for c in rows if c.classification != "synchronized_2ff"]
            if unsafe:
                findings.append(_finding(protocol, "ERROR", "unsynchronized_member", "one or more protocol members do not use a recognized 2-flop synchronizer", unsafe))
                continue
            if protocol.kind == "coherent_bus":
                first_stages = {c.destination_cell for c in rows}
                if len(rows) > 1 and len(first_stages) > 1:
                    findings.append(_finding(
                        protocol, "ERROR", "independent_sync_breaks_coherency",
                        "coherent multi-bit data is independently synchronized and may be captured on different cycles; use a handshake, FIFO, Gray encoding, or other coherency protocol",
                        rows,
                        independent_first_stages=sorted(first_stages),
                    ))
                else:
                    findings.append(_finding(protocol, "PASS", "coherent_structure", "declared coherent members share the same recognized synchronization structure", rows))
            else:
                findings.append(_finding(
                    protocol, "WARNING", "gray_temporal_property_unproven",
                    "all matched Gray-code bits use recognized synchronizers, but the one-bit-transition property is not proven structurally",
                    rows,
                    formal_properties_required=["$onehot0(gray_next ^ gray_prev) in the source domain"],
                ))
            continue

        if protocol.kind == "handshake":
            req = [(idx, c) for idx, c in forward if _matches_signal(c, protocol.request)]
            reverse = [
                (idx, c) for idx, c in enumerate(crossings)
                if _matches_domains(c, protocol.destination_domain, protocol.source_domain)
            ]
            ack = [(idx, c) for idx, c in reverse if _matches_signal(c, protocol.acknowledge)]
            cover(req + ack, protocol.id)
            req_rows, ack_rows = [c for _, c in req], [c for _, c in ack]
            if not req_rows or not ack_rows:
                findings.append(_finding(
                    protocol, "ERROR", "incomplete_handshake",
                    "request and acknowledge crossings must both be present in opposite directions",
                    req_rows + ack_rows,
                    request_crossings=len(req_rows), acknowledge_crossings=len(ack_rows),
                ))
            elif not _all_synchronized(req_rows + ack_rows):
                findings.append(_finding(protocol, "ERROR", "unsafe_handshake_control", "request/acknowledge control must cross through recognized synchronizers", req_rows + ack_rows))
            else:
                findings.append(_finding(
                    protocol, "WARNING", "handshake_structure_valid",
                    "request/acknowledge controls are structurally synchronized; liveness, pulse persistence, and data stability still require protocol verification",
                    req_rows + ack_rows,
                    formal_properties_required=["request persists until observed", "acknowledge eventually follows request", "payload remains stable for the transfer window"],
                ))
            continue

        # bundled_data
        data = [(idx, c) for idx, c in forward if _matches_signal(c, protocol.data)]
        ctrl = [(idx, c) for idx, c in forward if _matches_signal(c, protocol.control)]
        cover(data + ctrl, protocol.id)
        data_rows, ctrl_rows = [c for _, c in data], [c for _, c in ctrl]
        if not data_rows:
            findings.append(_finding(protocol, "ERROR", "missing_bundled_data", "no data crossings matched the bundled-data intent", []))
        elif not ctrl_rows:
            findings.append(_finding(protocol, "ERROR", "missing_bundled_control", "no qualifier/control crossing matched the bundled-data intent", data_rows))
        elif not _all_synchronized(ctrl_rows):
            findings.append(_finding(protocol, "ERROR", "unsafe_bundled_control", "bundled-data qualifier/control must use a recognized synchronizer", ctrl_rows))
        else:
            independent_data_sync = [c for c in data_rows if c.classification == "synchronized_2ff"]
            status = "WARNING"
            message = "control is structurally synchronized; payload stability around the synchronized control event is a temporal assumption that remains unproven"
            extra = {
                "formal_properties_required": ["payload stable before control launch", "payload remains stable until destination capture"],
                "independently_synchronized_data_members": len(independent_data_sync),
            }
            if independent_data_sync:
                extra["note"] = "some data members are independently synchronized; this can defeat atomic bundled-data capture"
            findings.append(_finding(protocol, status, "bundled_data_requires_stability_proof", message, data_rows + ctrl_rows, **extra))

    errors = [x for x in findings if x["status"] == "ERROR"]
    warnings = [x for x in findings if x["status"] == "WARNING"]
    covered = set(coverage_owners)
    uncovered = [c.to_dict() for idx, c in enumerate(crossings) if idx not in covered]
    conflicts = [
        {"crossing": crossings[idx].to_dict(), "protocol_ids": sorted(owners)}
        for idx, owners in sorted(coverage_owners.items()) if len(owners) > 1
    ]
    coverage_ready = not uncovered and not conflicts
    ready = not errors and (coverage_ready or not strict_coverage)
    return {
        "schema": "openeda-cdc-protocol-v1",
        "schema_revision": 2,
        "ready": ready,
        "coverage_ready": coverage_ready,
        "proof_complete": ready and not warnings and coverage_ready,
        "strict_coverage": bool(strict_coverage),
        "model": "protocol-intent structural CDC audit; temporal/protocol properties require formal or dynamic verification",
        "summary": {
            "protocols": len(intents),
            "pass": sum(x["status"] == "PASS" for x in findings),
            "warnings": len(warnings),
            "errors": len(errors),
            "covered_crossings": len(covered),
            "uncovered_crossings": len(uncovered),
            "overlapping_crossings": len(conflicts),
        },
        "protocols": [x.to_dict() for x in intents],
        "findings": findings,
        "uncovered_crossings": uncovered,
        "coverage_conflicts": conflicts,
    }
