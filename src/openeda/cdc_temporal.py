from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
import math
import re

from .cdc_protocol import CDCProtocolIntent


_TIME_RE = re.compile(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))(fs|ps|ns|us|ms|s)", re.I)


def _timescale_ns(text: str) -> float:
    token = text.strip().replace(" ", "")
    match = _TIME_RE.fullmatch(token)
    if not match:
        raise ValueError(f"unsupported VCD timescale: {text}")
    value = float(match.group(1))
    scale = {"fs": 1e-6, "ps": 1e-3, "ns": 1.0, "us": 1e3, "ms": 1e6, "s": 1e9}
    return value * scale[match.group(2).lower()]


def _normalize_value(value: str, width: int) -> str:
    value = value.lower()
    if width <= 1:
        return value[-1:] if value else "x"
    if len(value) < width:
        fill = value[0] if value and value[0] in "xz" else "0"
        value = fill * (width - len(value)) + value
    return value[-width:]


@dataclass(frozen=True)
class VCDSignal:
    code: str
    width: int
    name: str
    leaf: str


@dataclass
class VCDTrace:
    timescale_ns: float
    end_time_ns: float
    signals: dict[str, VCDSignal]
    events: dict[str, list[tuple[float, str]]] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "timescale_ns": self.timescale_ns,
            "end_time_ns": self.end_time_ns,
            "signals": len(self.signals),
            "events": sum(len(rows) for rows in self.events.values()),
        }

    def match(self, patterns: tuple[str, ...]) -> list[str]:
        result = []
        for name, signal in self.signals.items():
            if any(fnmatchcase(name, pattern) or fnmatchcase(signal.leaf, pattern) for pattern in patterns):
                result.append(name)
        return sorted(set(result))


def parse_vcd_trace(path: str | Path) -> VCDTrace:
    """Parse value-change waveforms needed for protocol-level dynamic checks.

    The parser preserves hierarchical signal names, scalar/vector values and
    event timestamps.  It is intentionally a focused trace parser rather than a
    full simulator database reader.
    """
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    scope: list[str] = []
    code_to_signal: dict[str, VCDSignal] = {}
    signals: dict[str, VCDSignal] = {}
    events: dict[str, list[tuple[float, str]]] = {}
    timescale = 1.0
    in_timescale = False
    ts_parts: list[str] = []
    current_time_ticks = 0
    max_time_ticks = 0

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.startswith("$timescale"):
            in_timescale = True
            body = line[len("$timescale"):].replace("$end", "").strip()
            if body:
                ts_parts.append(body)
            if "$end" in line:
                in_timescale = False
                timescale = _timescale_ns("".join(ts_parts))
            continue
        if in_timescale:
            body = line.replace("$end", "").strip()
            if body:
                ts_parts.append(body)
            if "$end" in line:
                in_timescale = False
                timescale = _timescale_ns("".join(ts_parts))
            continue
        if line.startswith("$scope"):
            parts = line.split()
            if len(parts) >= 3:
                scope.append(parts[2])
            continue
        if line.startswith("$upscope"):
            if scope:
                scope.pop()
            continue
        if line.startswith("$var"):
            parts = line.split()
            if len(parts) < 6:
                continue
            try:
                width = int(parts[2])
            except ValueError:
                continue
            code = parts[3]
            # Everything between id-code and $end belongs to the reference;
            # preserve a range token when present (e.g. bus [3:0]).
            ref_parts = []
            for token in parts[4:]:
                if token == "$end":
                    break
                ref_parts.append(token)
            leaf = "".join(ref_parts) if ref_parts else parts[4]
            name = ".".join(scope + [leaf]) if scope else leaf
            signal = VCDSignal(code, width, name, leaf)
            code_to_signal[code] = signal
            signals[name] = signal
            events.setdefault(name, [])
            continue
        if line.startswith("#"):
            try:
                current_time_ticks = int(line[1:].strip())
                max_time_ticks = max(max_time_ticks, current_time_ticks)
            except ValueError:
                pass
            continue
        if line.startswith("$"):
            continue

        value: str | None = None
        code: str | None = None
        if line[0] in "01xXzZ":
            value, code = line[0], line[1:].strip()
        elif line[0] in "bB":
            parts = line.split()
            if len(parts) == 2:
                value, code = parts[0][1:], parts[1]
        if value is None or code not in code_to_signal:
            continue
        signal = code_to_signal[code]
        value = _normalize_value(value, signal.width)
        time_ns = current_time_ticks * timescale
        rows = events[signal.name]
        if rows and rows[-1][0] == time_ns:
            rows[-1] = (time_ns, value)
        elif not rows or rows[-1][1] != value:
            rows.append((time_ns, value))

    return VCDTrace(timescale, max_time_ticks * timescale, signals, events)


def _unknown(value: str | None) -> bool:
    return value is None or any(bit not in "01" for bit in value.lower())


def _active(value: str | None) -> bool | None:
    if _unknown(value):
        return None
    assert value is not None
    return any(bit == "1" for bit in value)


def _group_event_stream(trace: VCDTrace, names: list[str]) -> list[tuple[float, str, str]]:
    rows: list[tuple[float, str, str]] = []
    for name in names:
        for time_ns, value in trace.events.get(name, []):
            rows.append((time_ns, name, value))
    return sorted(rows, key=lambda x: (x[0], x[1]))


def _group_transitions(trace: VCDTrace, names: list[str]) -> list[tuple[float, dict[str, str], dict[str, str]]]:
    state: dict[str, str] = {}
    rows = _group_event_stream(trace, names)
    result = []
    i = 0
    while i < len(rows):
        time_ns = rows[i][0]
        before = dict(state)
        while i < len(rows) and rows[i][0] == time_ns:
            _, name, value = rows[i]
            state[name] = value
            i += 1
        result.append((time_ns, before, dict(state)))
    return result


def _snapshot_bits(trace: VCDTrace, names: list[str], state: dict[str, str]) -> str | None:
    bits = []
    for name in sorted(names):
        signal = trace.signals[name]
        value = state.get(name)
        if value is None or _unknown(value):
            return None
        bits.append(_normalize_value(value, signal.width))
    return "".join(bits)


def _aggregate_boolean_transitions(trace: VCDTrace, names: list[str]) -> list[tuple[float, bool | None, bool | None]]:
    state: dict[str, str] = {}
    previous: bool | None = None
    result = []
    for time_ns, before, after in _group_transitions(trace, names):
        def aggregate(snapshot: dict[str, str]) -> bool | None:
            values = [_active(snapshot.get(name)) for name in names]
            if any(value is True for value in values):
                return True
            if any(value is None for value in values):
                return None
            return False
        before_value = aggregate(before)
        after_value = aggregate(after)
        if before_value != after_value:
            result.append((time_ns, before_value, after_value))
        previous = after_value
    return result


def _rising_edges(transitions: list[tuple[float, bool | None, bool | None]]) -> list[float]:
    return [t for t, before, after in transitions if before is False and after is True]


def _falling_edges(transitions: list[tuple[float, bool | None, bool | None]]) -> list[float]:
    return [t for t, before, after in transitions if before is True and after is False]


def _finding(intent: CDCProtocolIntent, status: str, code: str, message: str, **extra) -> dict:
    return {
        "protocol_id": intent.id,
        "kind": intent.kind,
        "status": status,
        "code": code,
        "message": message,
        **extra,
    }


def _analyze_gray(trace: VCDTrace, intent: CDCProtocolIntent) -> dict:
    names = trace.match(intent.members)
    if not names:
        return _finding(intent, "ERROR", "signals_missing", "no VCD signals matched the declared Gray-code members", matched_signals=[])
    violations = []
    unknown_events = []
    observed = 0
    for time_ns, before, after in _group_transitions(trace, names):
        lhs = _snapshot_bits(trace, names, before)
        rhs = _snapshot_bits(trace, names, after)
        if lhs is None or rhs is None:
            # Initial dump values are naturally unknown in the before snapshot;
            # report only later unknown transitions after at least one complete state.
            if before:
                unknown_events.append(time_ns)
            continue
        if lhs == rhs:
            continue
        observed += 1
        changed = sum(a != b for a, b in zip(lhs, rhs))
        if changed > 1:
            violations.append({"time_ns": time_ns, "before": lhs, "after": rhs, "changed_bits": changed})
    if violations:
        return _finding(intent, "ERROR", "gray_multi_bit_transition", "one or more observed Gray-code transitions changed more than one bit", matched_signals=names, observed_transitions=observed, violations=violations, unknown_event_times_ns=unknown_events)
    status = "WARNING" if unknown_events else "PASS"
    code = "gray_trace_has_unknowns" if unknown_events else "gray_one_bit_transition_observed"
    message = "Gray-code trace contained unknown values, so some transitions were inconclusive" if unknown_events else "every fully known observed Gray-code transition changed at most one bit"
    return _finding(intent, status, code, message, matched_signals=names, observed_transitions=observed, violations=[], unknown_event_times_ns=unknown_events)


def _analyze_handshake(trace: VCDTrace, intent: CDCProtocolIntent) -> dict:
    req_names = trace.match(intent.request)
    ack_names = trace.match(intent.acknowledge)
    if not req_names or not ack_names:
        return _finding(intent, "ERROR", "signals_missing", "request and acknowledge signals must both be present in the VCD", request_signals=req_names, acknowledge_signals=ack_names)
    req_t = _aggregate_boolean_transitions(trace, req_names)
    ack_t = _aggregate_boolean_transitions(trace, ack_names)
    req_rises = _rising_edges(req_t)
    req_falls = _falling_edges(req_t)
    ack_rises = _rising_edges(ack_t)
    transactions = []
    violations = []
    for request_time in req_rises:
        ack_time = next((t for t in ack_rises if t >= request_time), None)
        row = {"request_time_ns": request_time, "acknowledge_time_ns": ack_time}
        if ack_time is None:
            row["status"] = "missing_acknowledge"
            violations.append(dict(row))
            transactions.append(row)
            continue
        latency = ack_time - request_time
        row["latency_ns"] = latency
        if intent.max_latency_ns is not None and latency > intent.max_latency_ns + 1e-15:
            row["status"] = "latency_exceeded"
            row["max_latency_ns"] = intent.max_latency_ns
            violations.append(dict(row))
        elif intent.require_request_hold:
            fall = next((t for t in req_falls if t > request_time), None)
            if fall is not None and fall < ack_time:
                row["status"] = "request_dropped_before_ack"
                row["request_fall_time_ns"] = fall
                violations.append(dict(row))
            else:
                row["status"] = "pass"
        else:
            row["status"] = "pass"
        transactions.append(row)
    if not req_rises:
        return _finding(intent, "WARNING", "no_request_observed", "no request rising edge was observed; handshake liveness was not exercised", request_signals=req_names, acknowledge_signals=ack_names, transactions=[])
    if violations:
        return _finding(intent, "ERROR", "handshake_temporal_violation", "one or more observed handshakes violated the declared temporal requirements", request_signals=req_names, acknowledge_signals=ack_names, transactions=transactions, violations=violations)
    return _finding(intent, "PASS", "handshake_trace_valid", "every observed request completed with an acknowledge and satisfied the configured hold/latency requirements", request_signals=req_names, acknowledge_signals=ack_names, transactions=transactions, violations=[])


def _data_changes(trace: VCDTrace, names: list[str]) -> list[tuple[float, str, str]]:
    rows = []
    for name in names:
        prev = None
        for time_ns, value in trace.events.get(name, []):
            if prev is not None and value != prev:
                rows.append((time_ns, name, value))
            prev = value
    return sorted(rows)


def _value_at(trace: VCDTrace, name: str, time_ns: float) -> str | None:
    value = None
    for t, v in trace.events.get(name, []):
        if t > time_ns:
            break
        value = v
    return value


def _analyze_bundled(trace: VCDTrace, intent: CDCProtocolIntent) -> dict:
    data_names = trace.match(intent.data)
    control_names = trace.match(intent.control)
    if not data_names or not control_names:
        return _finding(intent, "ERROR", "signals_missing", "bundled-data payload and control signals must both be present in the VCD", data_signals=data_names, control_signals=control_names)
    control_rises = _rising_edges(_aggregate_boolean_transitions(trace, control_names))
    if not control_rises:
        return _finding(intent, "WARNING", "no_transfer_observed", "no bundled-data control rising edge was observed", data_signals=data_names, control_signals=control_names, transfers=[])
    if intent.data_setup_ns == 0.0 and intent.data_hold_ns == 0.0:
        return _finding(intent, "WARNING", "stability_window_unconfigured", "bundled-data transfer was observed but data_setup_ns/data_hold_ns are both zero, so no stability window can be proven dynamically", data_signals=data_names, control_signals=control_names, transfer_times_ns=control_rises)
    changes = _data_changes(trace, data_names)
    transfers = []
    violations = []
    for control_time in control_rises:
        start = control_time - intent.data_setup_ns
        end = control_time + intent.data_hold_ns
        change_rows = [
            {"time_ns": t, "signal": name, "value": value}
            for t, name, value in changes
            if start < t <= end
        ]
        unknown = [name for name in data_names if _unknown(_value_at(trace, name, control_time))]
        row = {"control_time_ns": control_time, "window_start_ns": start, "window_end_ns": end, "data_changes": change_rows, "unknown_data_signals": unknown}
        if change_rows:
            row["status"] = "data_changed_in_window"
            violations.append(dict(row))
        elif unknown:
            row["status"] = "unknown_data"
        else:
            row["status"] = "pass"
        transfers.append(row)
    if violations:
        return _finding(intent, "ERROR", "bundled_data_stability_violation", "payload data changed inside one or more declared setup/hold stability windows", data_signals=data_names, control_signals=control_names, transfers=transfers, violations=violations)
    unknown_count = sum(bool(row["unknown_data_signals"]) for row in transfers)
    if unknown_count:
        return _finding(intent, "WARNING", "bundled_data_unknown", "no data transition violated the configured window, but one or more transfer samples contained unknown payload values", data_signals=data_names, control_signals=control_names, transfers=transfers, violations=[])
    return _finding(intent, "PASS", "bundled_data_stable", "payload data remained stable throughout every configured setup/hold transfer window", data_signals=data_names, control_signals=control_names, transfers=transfers, violations=[])


def analyze_cdc_temporal(trace_or_path: VCDTrace | str | Path, intents: list[CDCProtocolIntent]) -> dict:
    """Dynamically audit temporal CDC intent against an observed VCD trace.

    This is trace-based evidence, not formal proof: unexercised behavior remains
    unproven and is reported as WARNING rather than silently treated as PASS.
    """
    trace = trace_or_path if isinstance(trace_or_path, VCDTrace) else parse_vcd_trace(trace_or_path)
    findings = []
    for intent in intents:
        if intent.kind == "gray_bus":
            findings.append(_analyze_gray(trace, intent))
        elif intent.kind == "handshake":
            findings.append(_analyze_handshake(trace, intent))
        elif intent.kind == "bundled_data":
            findings.append(_analyze_bundled(trace, intent))
        else:
            names = trace.match(intent.members)
            findings.append(_finding(intent, "WARNING", "coherent_bus_requires_sampling_model", "coherent-bus trace signals were located, but destination sampling coherency cannot be inferred from source value changes alone", matched_signals=names))
    errors = sum(row["status"] == "ERROR" for row in findings)
    warnings = sum(row["status"] == "WARNING" for row in findings)
    passes = sum(row["status"] == "PASS" for row in findings)
    return {
        "schema": "openeda-cdc-temporal-v1",
        "analysis": "dynamic_trace",
        "formal_proof": False,
        "ready": errors == 0,
        "trace": trace.to_dict(),
        "summary": {"protocols": len(findings), "pass": passes, "warning": warnings, "error": errors},
        "findings": findings,
        "limitations": [
            "results prove only behavior exercised in the supplied VCD",
            "unknown X/Z values may make individual checks inconclusive",
            "formal liveness and all-state protocol proof require a formal backend",
        ],
    }
