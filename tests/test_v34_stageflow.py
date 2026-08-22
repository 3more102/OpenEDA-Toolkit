import json
from pathlib import Path

from openeda.stageflow import compile_stageflow_project, plan_stageflow, run_stageflow


def _project(tmp_path: Path) -> Path:
    (tmp_path / "clean.sv").write_text(
        "module clean(input logic clk,input logic a,output logic y); always_ff @(posedge clk) y <= a; endmodule\n",
        encoding="utf-8",
    )
    (tmp_path / "netlist.json").write_text(json.dumps({
        "name":"cov",
        "ports":{
            "clk":{"direction":"input","net":"clk"},
            "a":{"direction":"input","net":"a"},
            "y":{"direction":"output","net":"q"},
        },
        "cell_types":{"DFF":{"inputs":["CLK","D"],"outputs":["Q"]}},
        "cells":[{"name":"ff","type":"DFF","connections":{"CLK":"clk","D":"a","Q":"q"}}],
    }), encoding="utf-8")
    (tmp_path / "lib.json").write_text(json.dumps({"cells":{"DFF":{
        "arcs":[{"from":"CLK","to":"Q","delay":0.05,"kind":"clock_to_q"}],
        "checks":[
            {"data_pin":"D","clock_pin":"CLK","kind":"setup","value":0.1},
            {"data_pin":"D","clock_pin":"CLK","kind":"hold","value":0.02},
        ],
    }}}), encoding="utf-8")
    (tmp_path / "c.sdc").write_text(
        "create_clock -name clk -period 10 [get_ports clk]\n"
        "set_input_delay 1 -clock clk [get_ports a]\n"
        "set_output_delay 1 -clock clk [get_ports y]\n",
        encoding="utf-8",
    )
    cfg = {
        "name":"stageflow-v34",
        "top":"cov",
        "sources":["clean.sv"],
        "build_dir":"build",
        "constraint_coverage":{"netlist":"netlist.json","library":"lib.json","sdc":"c.sdc"},
        "design_check":{"netlist":"netlist.json","library":"lib.json","sdc":"c.sdc"},
        "cdc":{"netlist":"netlist.json","library":"lib.json","sdc":"c.sdc","include_async_inputs":False},
        "sta":{"enabled":False},
    }
    p = tmp_path / "project.json"
    p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return p


def test_stageflow_compiles_migrated_native_stages_and_surfaces_deferred_legacy(tmp_path):
    p = _project(tmp_path)
    c = compile_stageflow_project(p)
    assert [s.name for s in c.stages] == ["frontend","constraint_coverage","design_check","cdc","final_report"]
    assert c.supported_sections == ["frontend","constraint_coverage","design_check","cdc","final_report"]
    assert not any(x["section"] == "sta" for x in c.deferred_sections)


def test_stageflow_first_run_passes_and_second_run_is_fully_cached(tmp_path):
    p = _project(tmp_path)
    first = run_stageflow(p)
    assert first["success"]
    assert [s["status"] for s in first["stages"]] == ["passed"] * 5
    final = json.loads((tmp_path / "build" / "stageflow_report.json").read_text())
    assert final["schema"] == "openeda-stageflow-report-v1"
    assert final["stage_reports"]["constraint_coverage"]["ready"]
    assert final["stage_reports"]["design_check"]["ready"]
    assert final["stage_reports"]["cdc"]["ready"]

    second = run_stageflow(p)
    assert second["success"]
    assert [s["status"] for s in second["stages"]] == ["cached"] * 5


def test_stageflow_netlist_edit_invalidates_only_consumers_and_final_report(tmp_path):
    p = _project(tmp_path)
    run_stageflow(p)
    netlist = json.loads((tmp_path / "netlist.json").read_text())
    netlist["metadata"] = {"changed": True}
    (tmp_path / "netlist.json").write_text(json.dumps(netlist), encoding="utf-8")
    result = run_stageflow(p)
    status = {s["name"]: s["status"] for s in result["stages"]}
    assert status["frontend"] == "cached"
    assert status["constraint_coverage"] == "passed"
    assert status["design_check"] == "passed"
    assert status["cdc"] == "passed"
    assert status["final_report"] == "passed"


def test_stageflow_plan_explains_cache_and_boundaries(tmp_path):
    p = _project(tmp_path)
    before = plan_stageflow(p)
    assert before["plan"]["summary"]["run"] == 5
    run_stageflow(p)
    after = plan_stageflow(p)
    assert after["plan"]["summary"]["cached"] == 5
    bounded = plan_stageflow(p, from_stage="cdc", to_stage="cdc", force=True)
    actions = {x["stage"]: x["action"] for x in bounded["plan"]["stages"]}
    assert actions["cdc"] == "run"
    assert actions["frontend"] == "outside-range"
    assert actions["final_report"] == "outside-range"


def test_stageflow_defers_sections_whose_materialized_inputs_are_not_explicit(tmp_path):
    p = _project(tmp_path)
    cfg = json.loads(p.read_text())
    cfg["cdc"] = {"enabled": True}  # legacy flow may consume synthesis/DFT outputs
    p.write_text(json.dumps(cfg), encoding="utf-8")
    c = compile_stageflow_project(p)
    assert "cdc" not in c.supported_sections
    row = next(x for x in c.deferred_sections if x["section"] == "cdc")
    assert "explicit materialized" in row["reason"]


def test_stageflow_migrates_explicit_builtin_sta(tmp_path):
    p = _project(tmp_path)
    cfg = json.loads(p.read_text())
    cfg["sta"] = {
        "enabled": True,
        "netlist": "netlist.json",
        "library": "lib.json",
        "sdc": "c.sdc",
        "clock_period": 10.0,
        "required": True,
    }
    p.write_text(json.dumps(cfg), encoding="utf-8")
    c = compile_stageflow_project(p)
    assert "sta" in c.supported_sections
    assert "internal_sta" in [x.name for x in c.stages]
    assert not any(x["section"] == "sta" for x in c.deferred_sections)
    result = run_stageflow(p)
    assert result["success"]
    sta = next(x for x in result["stages"] if x["name"] == "internal_sta")
    assert sta["status"] == "passed"
    assert sta["result"]["analysis_ready"] is True
    report = json.loads((tmp_path / "build" / "stageflow" / "internal_sta.json").read_text())
    assert report["met_timing"] is True


def test_stageflow_defers_sta_when_it_depends_on_unmaterialized_legacy_outputs(tmp_path):
    p = _project(tmp_path)
    cfg = json.loads(p.read_text())
    cfg["sta"] = {"enabled": True, "clock_period": 10.0}
    p.write_text(json.dumps(cfg), encoding="utf-8")
    c = compile_stageflow_project(p)
    assert "sta" not in c.supported_sections
    row = next(x for x in c.deferred_sections if x["section"] == "sta")
    assert "explicit sta.netlist" in row["reason"]

def test_stageflow_surfaces_active_unmigrated_sections(tmp_path):
    p = _project(tmp_path)
    cfg = json.loads(p.read_text())
    cfg["synthesis"] = {"enabled": True, "top": "cov"}
    cfg["run_database"] = {"path": "runs.sqlite"}
    p.write_text(json.dumps(cfg), encoding="utf-8")
    c = compile_stageflow_project(p)
    deferred = {x["section"] for x in c.deferred_sections}
    assert {"synthesis", "run_database"}.issubset(deferred)
    assert c.migration_dict()["fully_migrated"] is False


def test_stageflow_ignores_explicitly_disabled_legacy_sections(tmp_path):
    p = _project(tmp_path)
    cfg = json.loads(p.read_text())
    cfg["synthesis"] = {"enabled": False}
    p.write_text(json.dumps(cfg), encoding="utf-8")
    c = compile_stageflow_project(p)
    assert not any(x["section"] == "synthesis" for x in c.deferred_sections)

def test_flowengine_optional_failure_is_reported_but_non_blocking(tmp_path):
    from openeda.flow_engine import FlowContext, FlowEngine, StageSpec
    cfg_path = tmp_path / "optional.json"
    cfg_path.write_text('{}')
    ctx = FlowContext({}, cfg_path, tmp_path, tmp_path / "build")
    stages = [
        StageSpec("required", lambda c: {"success": True}),
        StageSpec("optional", lambda c: {"success": False, "reason": "screening-only failure"}, dependencies=("required",), required=False),
    ]
    result = FlowEngine(ctx, stages).run()
    assert result["success"] is True
    assert result["summary"]["blocking_failures"] == 0
    assert result["summary"]["optional_failures"] == 1
    assert next(x for x in result["stages"] if x["name"] == "optional")["status"] == "failed"
