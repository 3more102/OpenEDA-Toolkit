from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import math

from .cdc_temporal import VCDTrace, parse_vcd_trace


def _patterns(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(str(x) for x in value)


@dataclass(frozen=True)
class TemporalResetIntent:
    id: str
    reset: tuple[str, ...]
    clock: tuple[str, ...]
    active_level: int = 0
    synchronized_reset: tuple[str, ...] = ()
    min_assert_ns: float = 0.0
    min_sync_cycles: int = 2
    max_sync_cycles: int | None = None
    deassert_edge_tolerance_ns: float | None = None
    depends_on: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict) -> "TemporalResetIntent":
        if not data.get("id"):
            raise ValueError("temporal reset intent requires a non-empty id")
        reset = _patterns(data.get("reset"))
        clock = _patterns(data.get("clock"))
        if not reset or not clock:
            raise ValueError(f"temporal reset intent {data.get('id')} requires reset and clock patterns")
        active = int(data.get("active_level", 0))
        if active not in (0, 1):
            raise ValueError("active_level must be 0 or 1")
        min_assert = float(data.get("min_assert_ns", 0.0))
        min_cycles = int(data.get("min_sync_cycles", 2))
        max_cycles = data.get("max_sync_cycles")
        max_cycles = None if max_cycles is None else int(max_cycles)
        tolerance = data.get("deassert_edge_tolerance_ns")
        tolerance = None if tolerance is None else float(tolerance)
        if min_assert < 0 or min_cycles < 0 or (max_cycles is not None and max_cycles < min_cycles):
            raise ValueError("invalid reset timing limits")
        if tolerance is not None and tolerance < 0:
            raise ValueError("deassert_edge_tolerance_ns must be >= 0")
        return cls(
            id=str(data["id"]),
            reset=reset,
            clock=clock,
            active_level=active,
            synchronized_reset=_patterns(data.get("synchronized_reset")),
            min_assert_ns=min_assert,
            min_sync_cycles=min_cycles,
            max_sync_cycles=max_cycles,
            deassert_edge_tolerance_ns=tolerance,
            depends_on=_patterns(data.get("depends_on")),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "reset": list(self.reset),
            "clock": list(self.clock),
            "active_level": self.active_level,
            "synchronized_reset": list(self.synchronized_reset),
            "min_assert_ns": self.min_assert_ns,
            "min_sync_cycles": self.min_sync_cycles,
            "max_sync_cycles": self.max_sync_cycles,
            "deassert_edge_tolerance_ns": self.deassert_edge_tolerance_ns,
            "depends_on": list(self.depends_on),
        }


def load_temporal_reset_intents(path: str | Path) -> list[TemporalResetIntent]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = raw.get("resets", raw) if isinstance(raw, dict) else raw
    if not isinstance(rows, list) or not rows:
        raise ValueError("temporal reset intent file must contain a non-empty list or {'resets': [...]} object")
    intents = [TemporalResetIntent.from_dict(x) for x in rows]
    ids = [x.id for x in intents]
    if len(ids) != len(set(ids)):
        raise ValueError("temporal reset intent ids must be unique")
    known = set(ids)
    for intent in intents:
        unknown = sorted(set(intent.depends_on) - known)
        if unknown:
            raise ValueError(f"temporal reset intent {intent.id} depends on unknown reset ids: {', '.join(unknown)}")
        if intent.id in intent.depends_on:
            raise ValueError(f"temporal reset intent {intent.id} cannot depend on itself")
    return intents


def _single_match(trace: VCDTrace, patterns: tuple[str, ...], *, label: str) -> tuple[str | None, list[str]]:
    names = trace.match(patterns)
    if len(names) == 1:
        return names[0], names
    return None, names


def _known_bit(value: str | None) -> int | None:
    if value is None or len(value) != 1 or value not in ("0", "1"):
        return None
    return int(value)


def _value_at(trace: VCDTrace, name: str, time_ns: float) -> str | None:
    value = None
    for t, v in trace.events.get(name, []):
        if t > time_ns:
            break
        value = v
    return value


def _logic_transitions(trace: VCDTrace, name: str) -> list[tuple[float, int | None, int | None]]:
    result: list[tuple[float, int | None, int | None]] = []
    previous: int | None = None
    for time_ns, raw in trace.events.get(name, []):
        current = _known_bit(raw)
        if current != previous:
            result.append((time_ns, previous, current))
        previous = current
    return result


def _rising_edges(trace: VCDTrace, name: str) -> list[float]:
    return [t for t, before, after in _logic_transitions(trace, name) if before == 0 and after == 1]


def _reset_events(trace: VCDTrace, name: str, active_level: int) -> tuple[list[float], list[float], list[float]]:
    assertions: list[float] = []
    deassertions: list[float] = []
    unknowns: list[float] = []
    first = True
    previous_active: bool | None = None
    for time_ns, raw in trace.events.get(name, []):
        bit = _known_bit(raw)
        if bit is None:
            unknowns.append(time_ns)
            previous_active = None
            first = False
            continue
        active = bit == active_level
        if first and active:
            assertions.append(time_ns)
        elif previous_active is False and active:
            assertions.append(time_ns)
        elif previous_active is True and not active:
            deassertions.append(time_ns)
        previous_active = active
        first = False
    return assertions, deassertions, unknowns


def _pair_pulses(assertions: list[float], deassertions: list[float], end_time_ns: float) -> list[dict]:
    rows = []
    used = set()
    for start in assertions:
        end_index = next((i for i, t in enumerate(deassertions) if i not in used and t >= start), None)
        if end_index is None:
            rows.append({"assert_time_ns": start, "deassert_time_ns": None, "duration_ns": end_time_ns - start, "still_asserted_at_end": True})
        else:
            used.add(end_index)
            end = deassertions[end_index]
            rows.append({"assert_time_ns": start, "deassert_time_ns": end, "duration_ns": end - start, "still_asserted_at_end": False})
    return rows


def _cycle_count(edges: list[float], start: float, end: float) -> int:
    eps = 1e-15
    return sum((t > start + eps) and (t <= end + eps) for t in edges)


def _nearest_distance(values: list[float], target: float) -> float | None:
    if not values:
        return None
    return min(abs(x - target) for x in values)


def _analyze_one(trace: VCDTrace, intent: TemporalResetIntent) -> dict:
    findings: list[dict] = []
    reset_name, reset_matches = _single_match(trace, intent.reset, label="reset")
    clock_name, clock_matches = _single_match(trace, intent.clock, label="clock")
    sync_name = None
    sync_matches: list[str] = []
    if intent.synchronized_reset:
        sync_name, sync_matches = _single_match(trace, intent.synchronized_reset, label="synchronized_reset")

    if reset_name is None:
        findings.append({"status": "ERROR", "code": "reset_signal_ambiguous_or_missing", "message": "reset pattern must match exactly one VCD signal", "matches": reset_matches})
    if clock_name is None:
        findings.append({"status": "ERROR", "code": "clock_signal_ambiguous_or_missing", "message": "clock pattern must match exactly one VCD signal", "matches": clock_matches})
    if intent.synchronized_reset and sync_name is None:
        findings.append({"status": "ERROR", "code": "sync_reset_signal_ambiguous_or_missing", "message": "synchronized_reset pattern must match exactly one VCD signal", "matches": sync_matches})
    if findings:
        return {
            "id": intent.id,
            "status": "ERROR",
            "intent": intent.to_dict(),
            "matched_signals": {"reset": reset_matches, "clock": clock_matches, "synchronized_reset": sync_matches},
            "findings": findings,
            "pulses": [],
            "deassertions": [],
        }

    assert reset_name is not None and clock_name is not None
    assertions, deassertions, unknowns = _reset_events(trace, reset_name, intent.active_level)
    pulses = _pair_pulses(assertions, deassertions, trace.end_time_ns)
    edges = _rising_edges(trace, clock_name)
    if not assertions:
        findings.append({"status": "WARNING", "code": "reset_assertion_not_observed", "message": "no reset assertion was observed, so assertion width was not exercised"})
    for pulse in pulses:
        if pulse["duration_ns"] + 1e-15 < intent.min_assert_ns:
            findings.append({"status": "ERROR", "code": "minimum_assertion_violated", "message": "observed reset assertion was shorter than min_assert_ns", **pulse, "min_assert_ns": intent.min_assert_ns})
    if unknowns:
        findings.append({"status": "WARNING", "code": "reset_unknown_values", "message": "reset signal contained X/Z values; affected intervals are inconclusive", "times_ns": unknowns})
    if not edges:
        findings.append({"status": "ERROR", "code": "clock_edges_missing", "message": "no clock rising edges were observed"})

    release_rows: list[dict] = []
    if sync_name is not None:
        _sa, sync_deassertions, sync_unknowns = _reset_events(trace, sync_name, intent.active_level)
        if sync_unknowns:
            findings.append({"status": "WARNING", "code": "sync_reset_unknown_values", "message": "synchronized reset contained X/Z values", "times_ns": sync_unknowns})
        for raw_time in deassertions:
            state_before = _known_bit(_value_at(trace, sync_name, max(0.0, raw_time - 1e-12)))
            already_inactive = state_before is not None and state_before != intent.active_level
            sync_time = next((t for t in sync_deassertions if t + 1e-15 >= raw_time), None)
            row = {"raw_deassert_time_ns": raw_time, "sync_deassert_time_ns": sync_time}
            if already_inactive:
                row["status"] = "sync_released_before_raw"
                findings.append({**row, "status": "ERROR", "code": "sync_released_before_raw", "message": "synchronized reset was inactive before the raw reset deasserted"})
            elif sync_time is None:
                row["status"] = "sync_release_missing"
                findings.append({**row, "status": "ERROR", "code": "sync_release_missing", "message": "raw reset deasserted but synchronized reset did not release in the observed trace"})
            else:
                cycles = _cycle_count(edges, raw_time, sync_time)
                row["sync_cycles"] = cycles
                if cycles < intent.min_sync_cycles:
                    row["status"] = "too_few_sync_cycles"
                    findings.append({**row, "status": "ERROR", "code": "too_few_sync_cycles", "message": "synchronized reset released before the minimum number of destination clock edges", "min_sync_cycles": intent.min_sync_cycles})
                elif intent.max_sync_cycles is not None and cycles > intent.max_sync_cycles:
                    row["status"] = "too_many_sync_cycles"
                    findings.append({**row, "status": "ERROR", "code": "too_many_sync_cycles", "message": "synchronized reset release exceeded max_sync_cycles", "max_sync_cycles": intent.max_sync_cycles})
                else:
                    row["status"] = "pass"
            release_rows.append(row)
    else:
        for raw_time in deassertions:
            row = {"raw_deassert_time_ns": raw_time, "sync_deassert_time_ns": None}
            if intent.deassert_edge_tolerance_ns is not None:
                distance = _nearest_distance(edges, raw_time)
                row["nearest_clock_edge_distance_ns"] = distance
                if distance is None or distance > intent.deassert_edge_tolerance_ns + 1e-15:
                    row["status"] = "deassert_not_edge_aligned"
                    findings.append({**row, "status": "ERROR", "code": "deassert_not_edge_aligned", "message": "raw reset deassertion was outside the configured clock-edge tolerance", "tolerance_ns": intent.deassert_edge_tolerance_ns})
                else:
                    row["status"] = "pass"
            else:
                row["status"] = "unproven_sync"
                findings.append({"status": "WARNING", "code": "no_sync_observation_declared", "message": "no synchronized_reset or deassert_edge_tolerance_ns was declared; reset release synchronization is not dynamically checked", "raw_deassert_time_ns": raw_time})
            release_rows.append(row)

    if assertions and not deassertions:
        findings.append({"status": "WARNING", "code": "reset_release_not_observed", "message": "reset was asserted but no release was observed before the end of the VCD"})
    errors = sum(x["status"] == "ERROR" for x in findings)
    warnings = sum(x["status"] == "WARNING" for x in findings)
    return {
        "id": intent.id,
        "status": "ERROR" if errors else ("WARNING" if warnings else "PASS"),
        "intent": intent.to_dict(),
        "matched_signals": {"reset": [reset_name], "clock": [clock_name], "synchronized_reset": [sync_name] if sync_name else []},
        "clock_rising_edges": len(edges),
        "pulses": pulses,
        "deassertions": release_rows,
        "findings": findings,
    }


def _release_times(row: dict) -> list[float]:
    result = []
    for item in row.get("deassertions", []):
        t = item.get("sync_deassert_time_ns")
        if t is None:
            t = item.get("raw_deassert_time_ns")
        if isinstance(t, (int, float)) and math.isfinite(float(t)):
            result.append(float(t))
    return result


def analyze_rdc_temporal(trace_or_path: VCDTrace | str | Path, intents: list[TemporalResetIntent]) -> dict:
    """Audit observed reset sequencing and synchronized deassertion in a VCD.

    This provides dynamic trace evidence only.  It is deliberately not labelled
    as a formal RDC proof because unexercised reset/clock behavior remains
    outside the evidence supplied by the trace.
    """
    if not intents:
        raise ValueError("at least one temporal reset intent is required")
    trace = trace_or_path if isinstance(trace_or_path, VCDTrace) else parse_vcd_trace(trace_or_path)
    rows = [_analyze_one(trace, intent) for intent in intents]
    by_id = {row["id"]: row for row in rows}
    sequencing: list[dict] = []
    for intent in intents:
        current_times = _release_times(by_id[intent.id])
        for dependency in intent.depends_on:
            dep_times = _release_times(by_id[dependency])
            for current in current_times:
                prior = [t for t in dep_times if t <= current + 1e-15]
                if prior:
                    sequencing.append({"status": "PASS", "reset_id": intent.id, "depends_on": dependency, "release_time_ns": current, "dependency_release_time_ns": max(prior)})
                else:
                    finding = {"status": "ERROR", "code": "reset_sequence_violation", "message": f"{intent.id} released before required dependency {dependency}", "depends_on": dependency, "release_time_ns": current}
                    by_id[intent.id]["findings"].append(finding)
                    by_id[intent.id]["status"] = "ERROR"
                    sequencing.append({"status": "ERROR", "reset_id": intent.id, "depends_on": dependency, "release_time_ns": current, "dependency_release_time_ns": None})
    errors = sum(row["status"] == "ERROR" for row in rows)
    warnings = sum(row["status"] == "WARNING" for row in rows)
    passes = sum(row["status"] == "PASS" for row in rows)
    return {
        "schema": "openeda-rdc-temporal-v1",
        "analysis": "dynamic_trace",
        "formal_proof": False,
        "ready": errors == 0,
        "trace": trace.to_dict(),
        "summary": {"resets": len(rows), "pass": passes, "warning": warnings, "error": errors, "sequence_checks": len(sequencing)},
        "resets": rows,
        "sequencing": sequencing,
        "limitations": [
            "results cover only reset/clock behavior exercised in the supplied VCD",
            "X/Z reset values make affected intervals inconclusive",
            "formal all-state reset sequencing and metastability proof require a formal/CDC backend",
        ],
    }
