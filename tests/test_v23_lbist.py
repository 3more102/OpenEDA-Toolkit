from pathlib import Path
import pytest

from openeda.advanced_dft import plan_lbist, write_lbist_wrapper_sv


def test_lbist_plan_is_deterministic_and_reports_alias_bound():
    plan = plan_lbist(8, patterns=512, prpg_width=16, misr_width=16)
    data = plan.to_dict()
    assert data["schema"] == "openeda-lbist-plan-v1"
    assert data["prpg"]["taps"] == [16, 14, 13, 11]
    assert data["prpg"]["known_primitive_default"]
    assert data["misr"]["known_primitive_default"]
    assert abs(data["alias_probability_upper_bound"] - 2**-16) < 1e-20
    assert data["estimated_shift_cycles"] == 512


def test_lbist_rejects_zero_prpg_seed():
    with pytest.raises(ValueError, match="PRPG seed"):
        plan_lbist(4, prpg_seed=0)


def test_lbist_custom_taps_require_register_width():
    with pytest.raises(ValueError, match="include the register width"):
        plan_lbist(4, prpg_width=8, prpg_taps=[6, 5, 4])


def test_lbist_sv_wrapper_contains_prpg_misr_and_all_chains(tmp_path):
    plan = plan_lbist(3, patterns=32, prpg_width=8, misr_width=8)
    out = write_lbist_wrapper_sv(plan, tmp_path / "lbist.sv")
    text = Path(out).read_text(encoding="utf-8")
    assert "module openeda_lbist" in text
    assert "prpg_feedback" in text
    assert "misr_feedback" in text
    assert "scan_in_to_chains[2]" in text
    assert "PATTERNS = 32" in text


def test_lbist_cycle_model_uses_scan_length_and_capture_cycles():
    plan = plan_lbist(4, patterns=10, scan_length=32, capture_cycles=2)
    data = plan.to_dict()
    assert data["schema"] == "openeda-lbist-plan-v1"
    assert data["schema_revision"] == 2
    assert data["estimated_shift_cycles"] == 320
    assert data["estimated_capture_cycles"] == 20
    assert data["estimated_total_cycles"] == 340
    assert data["schedule"]["per_pattern_total_cycles"] == 34


def test_lbist_wrapper_has_separate_shift_and_capture_states(tmp_path):
    plan = plan_lbist(2, patterns=3, scan_length=8, capture_cycles=2)
    out = write_lbist_wrapper_sv(plan, tmp_path / "lbist_seq.sv")
    text = Path(out).read_text(encoding="utf-8")
    assert "localparam int SCAN_LENGTH = 8" in text
    assert "localparam int CAPTURE_CYCLES = 2" in text
    assert "{IDLE, SHIFT, CAPTURE}" in text
    assert "assign capture_enable = busy && (state == CAPTURE);" in text
    assert "shift_count == SCAN_LENGTH-1" in text
