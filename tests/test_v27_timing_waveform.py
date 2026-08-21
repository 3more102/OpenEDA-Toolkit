from pathlib import Path
import json
import pytest

from openeda.timing_waveform import build_timing_waveform, render_timing_waveform_svg, write_timing_waveform

REPORT={
    "top_paths":[{"kind":"setup","endpoint":"u2/D","slack":0.7,"path":["u1/Q","n1","u2/D"],"launch_clock":"clk","capture_clock":"clk"}],
    "arrivals":{"u2/D":9.1},
    "required":{"u2/D":9.8},
    "slack":{"u2/D":0.7},
}

def test_build_setup_waveform_from_timing_report():
    w=build_timing_waveform(REPORT,clock_period_ns=10.0,setup_ns=0.2,hold_ns=0.1,uncertainty_ns=0.05)
    assert w["arrival_ns"] == pytest.approx(9.1)
    assert w["required_ns"] == pytest.approx(9.8)
    assert w["slack_ns"] == pytest.approx(0.7)
    assert w["capture_edge_ns"] == pytest.approx(10.0)
    assert w["setup_window_ns"] == pytest.approx([9.75,10.0])
    assert w["hold_window_ns"] == pytest.approx([10.0,10.15])
    assert w["passed"] is True


def test_waveform_can_infer_required_and_slack():
    report={"top_paths":[{"kind":"setup","endpoint":"d","arrival":9.9,"path":["q","d"]}]}
    w=build_timing_waveform(report,clock_period_ns=10.0,setup_ns=0.2,uncertainty_ns=0.1)
    assert w["required_ns"] == pytest.approx(9.7)
    assert w["slack_ns"] == pytest.approx(-0.2)
    assert w["passed"] is False


def test_timing_waveform_svg_and_json_outputs(tmp_path: Path):
    svg=tmp_path/"wave.svg"; js=tmp_path/"wave.json"
    result=write_timing_waveform(REPORT,svg,json_output=js,clock_period_ns=10.0,setup_ns=0.2,hold_ns=0.1)
    assert svg.exists() and "<svg" in svg.read_text()
    assert "setup requirement" in svg.read_text()
    assert js.exists() and json.loads(js.read_text())["schema"] == "openeda-timing-waveform-v1"
    assert result["svg_output"] == str(svg)


def test_timing_waveform_rejects_missing_paths():
    with pytest.raises(ValueError,match="no top_paths"):
        build_timing_waveform({},clock_period_ns=10.0)
