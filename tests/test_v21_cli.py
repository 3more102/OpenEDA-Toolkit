from openeda.cli import build_parser, cmd_manifest_verify, cmd_netlist_diff, cmd_scenarios_run


def test_v21_cli_parsers():
    parser = build_parser()
    args = parser.parse_args(["netlist-diff", "a.json", "b.json"])
    assert args.func is cmd_netlist_diff
    args = parser.parse_args(["manifest", "verify", "run.json"])
    assert args.func is cmd_manifest_verify
    args = parser.parse_args(["scenarios", "run", "scenarios.json", "--jobs", "4", "--mode", "func", "--corner", "ss"])
    assert args.func is cmd_scenarios_run
    assert args.jobs == 4 and args.mode == ["func"] and args.corner == ["ss"]
