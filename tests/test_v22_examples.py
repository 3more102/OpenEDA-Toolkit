from pathlib import Path

import openeda
from openeda.memory_repair import load_memory_repair_specs, plan_memory_repairs
from openeda.netlist import Netlist
from openeda.rdc import analyze_rdc_intent, load_reset_intents
from openeda.sdc import parse_sdc
from openeda.sta import TimingLibrary

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "v22"


def test_v22_rdc_example_is_ready():
    report = analyze_rdc_intent(
        Netlist.from_json(EX / "rdc_netlist.json"),
        TimingLibrary.from_json(EX / "rdc_lib.json"),
        parse_sdc(EX / "rdc.sdc"),
        load_reset_intents(EX / "reset_intent.json"),
    ).to_dict()
    assert report["ready"] is True
    assert report["summary"]["synchronized_targets"] == 1


def test_v22_memory_repair_example_and_public_api():
    report = plan_memory_repairs(load_memory_repair_specs(EX / "memory_failures.json")).to_dict()
    assert report["repairable"] is True
    plan = report["plans"][0]
    assert plan["repaired_rows"] == [17]
    assert plan["repaired_columns"] == [9]
    assert openeda.__version__ == "3.0.0"
    assert callable(openeda.analyze_rdc_intent)
    assert callable(openeda.plan_memory_repair)
