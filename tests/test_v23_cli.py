import json
from pathlib import Path

from openeda.cli import build_parser, cmd_aocv_distance_map, cmd_cdc_protocol, cmd_lbist_plan

ROOT = Path(__file__).resolve().parents[1]


def test_lbist_cli_parser_and_output(capsys, tmp_path):
    parser = build_parser()
    out = tmp_path / "lbist.sv"
    args = parser.parse_args(["lbist-plan", "--chains", "4", "--patterns", "64", "--verilog-output", str(out)])
    assert args.func is cmd_lbist_plan
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["patterns"] == 64
    assert data["scan_chains"] == 4
    assert out.exists()


def test_aocv_distance_map_cli(capsys):
    parser = build_parser()
    args = parser.parse_args(["aocv-distance-map", str(ROOT / "examples/v23/comb_placed.def")])
    assert args.func is cmd_aocv_distance_map
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema"] == "openeda-aocv-distance-map-v1"
    assert data["nets"] >= 3
    assert data["distances_um"]["n1"] > 0


def test_cdc_protocol_cli_handshake(capsys):
    parser = build_parser()
    args = parser.parse_args([
        "cdc-protocol", str(ROOT / "examples/v23/cdc_handshake_netlist.json"),
        "--lib", str(ROOT / "examples/cdc_lib.json"),
        "--sdc", str(ROOT / "examples/cdc_constraints.sdc"),
        "--intent", str(ROOT / "examples/v23/cdc_handshake_intent.json"),
        "--fail-on-error",
    ])
    assert args.func is cmd_cdc_protocol
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ready"]
    assert data["findings"][0]["code"] == "handshake_structure_valid"


def test_lbist_cli_scan_and_capture_schedule(capsys):
    parser = build_parser()
    args = parser.parse_args(["lbist-plan", "--chains", "2", "--patterns", "5", "--scan-length", "16", "--capture-cycles", "2"])
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["estimated_shift_cycles"] == 80
    assert data["estimated_capture_cycles"] == 10
    assert data["estimated_total_cycles"] == 90


def test_sta_parser_accepts_precomputed_aocv_distance_map():
    parser = build_parser()
    args = parser.parse_args([
        "sta", "n.json", "--lib", "l.json", "--clock-period", "2.0",
        "--aocv", "profile.json", "--aocv-distance-map", "distances.json",
    ])
    assert args.aocv_distance_map == "distances.json"
    assert args.aocv_distance_def is None


def test_cdc_protocol_parser_accepts_strict_coverage():
    parser = build_parser()
    args = parser.parse_args([
        "cdc-protocol", "n.json", "--lib", "l.json", "--sdc", "c.sdc",
        "--intent", "i.json", "--require-complete-coverage",
    ])
    assert args.require_complete_coverage
