import json
from pathlib import Path

from openeda.project import Project


def test_project_api_exposes_stageflow_plan_and_run(tmp_path: Path):
    (tmp_path / "clean.sv").write_text("module clean(input logic a, output logic y); assign y=a; endmodule\n")
    p = tmp_path / "project.json"
    p.write_text(json.dumps({"name":"api-v34","sources":["clean.sv"],"build_dir":"build"}))
    project = Project.load(p)
    plan = project.stageflow_plan()
    assert plan["schema"] == "openeda-stageflow-plan-v1"
    assert [x["stage"] for x in plan["plan"]["stages"]] == ["frontend", "final_report"]
    result = project.stageflow_run()
    assert result["success"]
    assert [x["status"] for x in result["stages"]] == ["passed", "passed"]
    cached = project.stageflow_run()
    assert [x["status"] for x in cached["stages"]] == ["cached", "cached"]
