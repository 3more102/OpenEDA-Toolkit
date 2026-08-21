from __future__ import annotations

from pathlib import Path

from openeda.cdc_protocol import CDCProtocolIntent
from openeda.cdc_temporal import analyze_cdc_temporal, parse_vcd_trace


def _write(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def _header(vars: str) -> str:
    return f'''$timescale 1ns $end
$scope module top $end
{vars}$upscope $end
$enddefinitions $end
'''


def test_vcd_trace_preserves_hierarchy_and_vectors(tmp_path: Path):
    vcd = _write(tmp_path / "trace.vcd", _header('$var wire 2 ! gray [1:0] $end\n') + '#0\nb00 !\n#5\nb01 !\n')
    trace = parse_vcd_trace(vcd)
    assert trace.timescale_ns == 1.0
    assert trace.end_time_ns == 5.0
    assert trace.match(("gray*",)) == ["top.gray[1:0]"]
    assert trace.events["top.gray[1:0]"][-1] == (5.0, "01")


def test_gray_temporal_pass_and_violation(tmp_path: Path):
    valid = _write(
        tmp_path / "gray_ok.vcd",
        _header('$var wire 2 ! gray [1:0] $end\n') + '#0\nb00 !\n#5\nb01 !\n#10\nb11 !\n#15\nb10 !\n',
    )
    intent = CDCProtocolIntent("gray", "gray_bus", members=("gray*",))
    result = analyze_cdc_temporal(valid, [intent])
    assert result["ready"]
    assert result["findings"][0]["status"] == "PASS"
    assert result["findings"][0]["observed_transitions"] == 3

    bad = _write(
        tmp_path / "gray_bad.vcd",
        _header('$var wire 2 ! gray [1:0] $end\n') + '#0\nb00 !\n#5\nb11 !\n',
    )
    result = analyze_cdc_temporal(bad, [intent])
    assert not result["ready"]
    assert result["findings"][0]["code"] == "gray_multi_bit_transition"
    assert result["findings"][0]["violations"][0]["changed_bits"] == 2


def test_handshake_liveness_hold_and_latency(tmp_path: Path):
    vcd = _write(
        tmp_path / "hs.vcd",
        _header('$var wire 1 ! req $end\n$var wire 1 " ack $end\n')
        + '#0\n0!\n0"\n#5\n1!\n#7\n1"\n#8\n0!\n#9\n0"\n',
    )
    intent = CDCProtocolIntent("hs", "handshake", request=("req",), acknowledge=("ack",), max_latency_ns=3.0)
    result = analyze_cdc_temporal(vcd, [intent])
    finding = result["findings"][0]
    assert finding["status"] == "PASS"
    assert finding["transactions"][0]["latency_ns"] == 2.0

    bad = _write(
        tmp_path / "hs_bad.vcd",
        _header('$var wire 1 ! req $end\n$var wire 1 " ack $end\n')
        + '#0\n0!\n0"\n#5\n1!\n#6\n0!\n#9\n1"\n',
    )
    result = analyze_cdc_temporal(bad, [intent])
    finding = result["findings"][0]
    assert finding["status"] == "ERROR"
    assert finding["violations"][0]["status"] in {"latency_exceeded", "request_dropped_before_ack"}


def test_bundled_data_stability_window(tmp_path: Path):
    vcd = _write(
        tmp_path / "bundle.vcd",
        _header('$var wire 2 ! data [1:0] $end\n$var wire 1 " valid $end\n')
        + '#0\nb00 !\n0"\n#3\nb01 !\n#5\n1"\n#6\n0"\n#8\nb11 !\n',
    )
    intent = CDCProtocolIntent("bd", "bundled_data", data=("data*",), control=("valid",), data_setup_ns=1.0, data_hold_ns=1.0)
    result = analyze_cdc_temporal(vcd, [intent])
    assert result["findings"][0]["status"] == "PASS"

    bad = _write(
        tmp_path / "bundle_bad.vcd",
        _header('$var wire 2 ! data [1:0] $end\n$var wire 1 " valid $end\n')
        + '#0\nb00 !\n0"\n#5\n1"\nb01 !\n#6\n0"\n',
    )
    result = analyze_cdc_temporal(bad, [intent])
    assert result["findings"][0]["status"] == "ERROR"
    assert result["findings"][0]["code"] == "bundled_data_stability_violation"


def test_unexercised_temporal_property_is_warning(tmp_path: Path):
    vcd = _write(
        tmp_path / "idle.vcd",
        _header('$var wire 1 ! req $end\n$var wire 1 " ack $end\n') + '#0\n0!\n0"\n#10\n',
    )
    intent = CDCProtocolIntent("hs", "handshake", request=("req",), acknowledge=("ack",))
    result = analyze_cdc_temporal(vcd, [intent])
    assert result["ready"]
    assert result["findings"][0]["status"] == "WARNING"
    assert result["formal_proof"] is False
