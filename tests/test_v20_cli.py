import json

from openeda.cli import build_parser, cmd_backends_list


def test_backends_cli_parser_and_output(capsys):
    parser = build_parser()
    args = parser.parse_args(["backends", "list"])
    assert args.func is cmd_backends_list
    assert args.func(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert {x["name"] for x in data["backends"]} == {"yosys", "opensta", "openroad"}
