from __future__ import annotations

import csv
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


def _read(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace")


def parse_openroad_area(path: str | Path) -> dict:
    text = _read(path)
    result = {"raw": text.strip()}
    m = re.search(rf"Design area\s+({_NUM})", text, re.I)
    if m:
        result["design_area"] = float(m.group(1))
    m = re.search(rf"utilization\s*[:=]?\s*({_NUM})\s*%?", text, re.I)
    if m:
        result["utilization"] = float(m.group(1))
    return result


def parse_timing_report(path: str | Path) -> dict:
    text = _read(path)
    slacks = [float(x) for x in re.findall(rf"slack\s+\(?[A-Z ]*\)?\s*({_NUM})", text, re.I)]
    return {"worst_slack": min(slacks) if slacks else None, "paths_seen": len(slacks), "raw": text.strip()}


def parse_openroad_drc(path: str | Path) -> dict:
    """Parse a detailed-route DRC report conservatively across wording changes."""
    text = _read(path)
    counts: list[int] = []
    for pattern in (
        r"(?:total\s+)?(?:drc\s+)?violations?\s*[:=]\s*(\d+)",
        r"found\s+(\d+)\s+(?:drc\s+)?violations?",
        r"number\s+of\s+violations?\s*[:=]\s*(\d+)",
    ):
        counts.extend(int(x) for x in re.findall(pattern, text, re.I))
    if counts:
        violations = max(counts)
    else:
        # TritonRoute reports often contain one marker per violation. Keep this
        # fallback deliberately narrow to avoid treating explanatory prose as DRCs.
        markers = re.findall(r"^\s*(?:violation|marker)\b", text, re.I | re.M)
        violations = len(markers) if markers else None
    return {"violations": violations, "clean": violations == 0 if violations is not None else None, "raw": text.strip()}


def parse_antenna_report(path: str | Path) -> dict:
    text = _read(path)
    count = None
    patterns = (
        r"(?:total\s+)?(?:antenna\s+)?violations?\s*[:=]\s*(\d+)",
        r"found\s+(\d+)\s+(?:antenna\s+)?violations?",
    )
    for pattern in patterns:
        hits = re.findall(pattern, text, re.I)
        if hits:
            count = max(int(x) for x in hits)
            break
    if count is None:
        violating = [line for line in text.splitlines() if re.search(r"\bviolat(?:ing|ion)\b", line, re.I)]
        count = len(violating) if violating else 0
    return {"violations": count, "clean": count == 0, "raw": text.strip()}


def parse_ir_drop_voltage_csv(path: str | Path, *, supply_voltage: float | None = None) -> dict:
    """Read non-negative finite samples from a uniquely labeled Voltage column.

    PDNSim's per-instance report can include numeric instance names and X/Y
    locations; those fields are never voltage measurements.
    """
    values: list[float] = []
    with Path(path).open(newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        header = next((row for row in reader if any(cell.strip() for cell in row)), [])
        columns = [
            i for i, label in enumerate(header)
            if label.strip().casefold() in {"voltage", "voltage (v)"}
        ]
        if len(columns) == 1:
            voltage_index = columns[0]
            for row in reader:
                if voltage_index >= len(row):
                    continue
                try:
                    value = float(row[voltage_index])
                except ValueError:
                    continue
                if math.isfinite(value) and value >= 0:
                    values.append(value)
    minimum = min(values) if values else None
    maximum = max(values) if values else None
    result: dict[str, object] = {"samples": len(values), "min_voltage": minimum, "max_voltage": maximum}
    if supply_voltage is not None and minimum is not None:
        drop = float(supply_voltage) - minimum
        result["supply_voltage"] = float(supply_voltage)
        result["worst_drop_v"] = drop
        result["worst_drop_percent"] = (100.0 * drop / float(supply_voltage)) if supply_voltage else None
    return result


def parse_netgen_lvs_report(path: str | Path) -> dict:
    text = _read(path)
    match = bool(re.search(r"circuits\s+match\s+uniquely", text, re.I))
    mismatch = bool(re.search(r"(?:do\s+not\s+match|mismatch|property\s+errors?|netlists?\s+do\s+not\s+match)", text, re.I))
    return {"matched": match and not mismatch, "match_phrase_seen": match, "mismatch_phrase_seen": mismatch, "raw": text.strip()}


def parse_klayout_lyrdb(path: str | Path) -> dict:
    """Count KLayout report-database items when the report is XML-based."""
    p = Path(path)
    try:
        root = ET.parse(p).getroot()
    except (ET.ParseError, OSError):
        text = _read(p)
        # Ruby/Python decks sometimes emit plain-text summaries instead.
        m = re.search(r"(?:violations?|items?)\s*[:=]\s*(\d+)", text, re.I)
        count = int(m.group(1)) if m else None
        return {"violations": count, "clean": count == 0 if count is not None else None, "format": "text"}
    # KLayout report databases contain <item> records; tolerate namespaces.
    count = sum(1 for elem in root.iter() if elem.tag.split("}")[-1] == "item")
    return {"violations": count, "clean": count == 0, "format": "lyrdb-xml"}




def parse_opensta_scalar(path: str | Path, *, labels: tuple[str, ...]) -> dict:
    text = _read(path)
    value = None
    for label in labels:
        m = re.search(rf"{label}\s*[:=]?\s*({_NUM})", text, re.I)
        if m:
            value = float(m.group(1)); break
    if value is None:
        # Some OpenSTA scalar reports contain the label followed by spacing rather than punctuation.
        nums = re.findall(_NUM, text)
        if len(nums) == 1:
            value = float(nums[0])
    return {"value": value, "raw": text.strip()}

def parse_openroad_power(path: str | Path) -> dict:
    """Parse the total row from OpenSTA/OpenROAD ``report_power`` output.

    OpenROAD reports internal, switching, leakage and total power in Watts.
    """
    text = _read(path)
    result: dict[str, object] = {"raw": text.strip()}
    m = re.search(rf"^\s*Total\s+({_NUM})\s+({_NUM})\s+({_NUM})\s+({_NUM})(?:\s+100(?:\.0)?%)?", text, re.I | re.M)
    if m:
        result.update({
            "internal_w": float(m.group(1)),
            "switching_w": float(m.group(2)),
            "leakage_w": float(m.group(3)),
            "total_w": float(m.group(4)),
        })
    return result

def collect_physical_metrics(outputs: dict[str, str], *, supply_voltage: float | None = None) -> dict:
    metrics: dict[str, object] = {}
    mappings = (
        ("timing_max", "setup_timing", parse_timing_report),
        ("timing_min", "hold_timing", parse_timing_report),
        ("area", "area", parse_openroad_area),
        ("drc_report", "route_drc", parse_openroad_drc),
        ("antenna_report", "antenna", parse_antenna_report),
        ("power_report", "power", parse_openroad_power),
    )
    for key, out_name, parser in mappings:
        path = outputs.get(key)
        if path and Path(path).exists():
            metrics[out_name] = parser(path)
    scalar_reports = {
        "wns_max": ("setup_wns", (r"worst\s+slack", r"wns")),
        "wns_min": ("hold_wns", (r"worst\s+slack", r"wns")),
        "tns": ("tns", (r"tns", r"total\s+negative\s+slack")),
        "clock_skew": ("clock_skew", (r"clock\s+skew", r"skew")),
    }
    for key, (name, labels) in scalar_reports.items():
        path = outputs.get(key)
        if path and Path(path).exists():
            metrics[name] = parse_opensta_scalar(path, labels=labels)
    ir = outputs.get("ir_drop_voltages")
    if ir and Path(ir).exists():
        metrics["ir_drop"] = parse_ir_drop_voltage_csv(ir, supply_voltage=supply_voltage)
    return metrics
