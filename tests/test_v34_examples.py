import json
import shutil
import openeda
from pathlib import Path

from openeda.stageflow import plan_stageflow, run_stageflow

ROOT = Path(__file__).resolve().parents[1]


def test_v34_example_is_fully_migrated_and_cacheable(tmp_path):
    assert openeda.__version__ == "3.5.0"
    src = ROOT / "examples" / "v34"
    dst = tmp_path / "v34"
    shutil.copytree(src, dst)
    # Rewrite build_dir/output paths so the example is self-contained in tmp.
    p = dst / "project.json"
    cfg = json.loads(p.read_text())
    cfg["build_dir"] = "build"
    cfg["sta"]["report"] = "build/sta.json"
    cfg["constraint_coverage"]["report"] = "build/coverage.json"
    cfg["exception_analysis"]["report"] = "build/exceptions.json"
    cfg["design_check"]["report"] = "build/design_check.json"
    cfg["cdc"]["report"] = "build/cdc.json"
    cfg["stageflow"]["report"] = "build/stageflow_report.json"
    p.write_text(json.dumps(cfg, indent=2))

    plan = plan_stageflow(p)
    assert plan["migration"]["fully_migrated"] is True
    assert [x["stage"] for x in plan["plan"]["stages"]] == [
        "frontend", "internal_sta", "constraint_coverage", "exception_analysis", "design_check", "cdc", "final_report"
    ]

    first = run_stageflow(p)
    assert first["success"]
    assert all(x["status"] == "passed" for x in first["stages"])
    second = run_stageflow(p)
    assert second["success"]
    assert all(x["status"] == "cached" for x in second["stages"])
