from openeda.cli import build_parser, cmd_memory_repair, cmd_rdc_check


def test_v22_cli_parsers():
    parser = build_parser()
    args = parser.parse_args(["rdc-check", "netlist.json", "--lib", "cells.lib", "--sdc", "top.sdc", "--intent", "reset.json"])
    assert args.func is cmd_rdc_check
    args = parser.parse_args(["memory-repair", "failures.json", "--fail-on-unrepairable"])
    assert args.func is cmd_memory_repair
    assert args.fail_on_unrepairable is True
