import json
from pathlib import Path

import pytest

from openeda.errors import FlowDependencyError
from openeda.flow_engine import FlowContext, FlowEngine, StageSpec


def _context(tmp_path: Path) -> FlowContext:
    cfg_path = tmp_path / "project.json"
    cfg_path.write_text(json.dumps({"build_dir": "build", "compile": {"mode": "fast"}}))
    return FlowContext(json.loads(cfg_path.read_text()), cfg_path, tmp_path, tmp_path / "build")


def test_incremental_cache_and_downstream_invalidation(tmp_path):
    ctx = _context(tmp_path)
    src = tmp_path / "rtl.sv"
    src.write_text("module rtl; endmodule\n")
    counts = {"compile": 0, "report": 0}

    def compile_stage(c):
        counts["compile"] += 1
        out = c.build_dir / "netlist.v"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(src.read_text())
        return {"success": True, "count": counts["compile"]}

    def report_stage(c):
        counts["report"] += 1
        out = c.build_dir / "summary.json"
        out.write_text(json.dumps({"netlist": (c.build_dir / "netlist.v").read_text()}))
        return {"success": True, "count": counts["report"]}

    stages = [
        StageSpec("compile", compile_stage, inputs=lambda c: [src], outputs=lambda c: [c.build_dir / "netlist.v"], config=lambda c: c.config["compile"]),
        StageSpec("report", report_stage, dependencies=("compile",), inputs=lambda c: [c.build_dir / "netlist.v"], outputs=lambda c: [c.build_dir / "summary.json"]),
    ]
    engine = FlowEngine(ctx, stages)
    first = engine.run()
    assert first["success"]
    assert counts == {"compile": 1, "report": 1}

    second = FlowEngine(ctx, stages).run()
    assert [s["status"] for s in second["stages"]] == ["cached", "cached"]
    assert counts == {"compile": 1, "report": 1}

    src.write_text("module rtl; wire changed; endmodule\n")
    third = FlowEngine(ctx, stages).run()
    assert [s["status"] for s in third["stages"]] == ["passed", "passed"]
    assert counts == {"compile": 2, "report": 2}


def test_output_tamper_invalidates_stage(tmp_path):
    ctx = _context(tmp_path)
    src = tmp_path / "a.txt"; src.write_text("a")
    calls = {"n": 0}
    def runner(c):
        calls["n"] += 1
        out = c.build_dir / "o.txt"; out.parent.mkdir(parents=True, exist_ok=True); out.write_text(src.read_text())
        return {"success": True}
    spec = StageSpec("copy", runner, inputs=lambda c: [src], outputs=lambda c: [c.build_dir / "o.txt"])
    FlowEngine(ctx, [spec]).run()
    (ctx.build_dir / "o.txt").write_text("tampered")
    result = FlowEngine(ctx, [spec]).run()
    assert result["stages"][0]["status"] == "passed"
    assert calls["n"] == 2


def test_from_stage_requires_valid_upstream_cache(tmp_path):
    ctx = _context(tmp_path)
    a = StageSpec("a", lambda c: {"success": True})
    b = StageSpec("b", lambda c: {"success": True}, dependencies=("a",))
    with pytest.raises(FlowDependencyError):
        FlowEngine(ctx, [a, b]).run(from_stage="b")
    FlowEngine(ctx, [a, b]).run()
    result = FlowEngine(ctx, [a, b]).run(from_stage="b", force=True)
    assert result["stages"][0]["status"] == "cached"
    assert result["stages"][1]["status"] == "passed"


def test_cycle_and_unknown_dependency_are_rejected(tmp_path):
    ctx = _context(tmp_path)
    with pytest.raises(FlowDependencyError):
        FlowEngine(ctx, [StageSpec("a", lambda c: {}, dependencies=("missing",))])
    with pytest.raises(FlowDependencyError):
        FlowEngine(ctx, [StageSpec("a", lambda c: {}, dependencies=("b",)), StageSpec("b", lambda c: {}, dependencies=("a",))])


def test_missing_required_tool_returns_unavailable(tmp_path):
    ctx = _context(tmp_path)
    stage = StageSpec("external", lambda c: {"success": True}, tool_requirements=("openeda-tool-that-does-not-exist-xyz",))
    result = FlowEngine(ctx, [stage]).run()
    assert not result["success"]
    assert result["stages"][0]["status"] == "unavailable"


def test_plan_supports_boundaries(tmp_path):
    ctx = _context(tmp_path)
    stages = [StageSpec("a", lambda c: {}), StageSpec("b", lambda c: {}, dependencies=("a",)), StageSpec("c", lambda c: {}, dependencies=("b",))]
    plan = FlowEngine(ctx, stages).plan(from_stage="b", to_stage="c")
    assert [p["action"] for p in plan] == ["outside-range", "run", "run"]


def test_plan_predicts_downstream_invalidation_before_execution(tmp_path):
    ctx = _context(tmp_path)
    src = tmp_path / "i.txt"; src.write_text("one")
    def a_run(c):
        out=c.build_dir/"a.txt"; out.parent.mkdir(parents=True,exist_ok=True); out.write_text(src.read_text()); return {"success":True}
    def b_run(c):
        out=c.build_dir/"b.txt"; out.write_text((c.build_dir/"a.txt").read_text()); return {"success":True}
    stages=[
        StageSpec("a",a_run,inputs=lambda c:[src],outputs=lambda c:[c.build_dir/"a.txt"]),
        StageSpec("b",b_run,dependencies=("a",),inputs=lambda c:[c.build_dir/"a.txt"],outputs=lambda c:[c.build_dir/"b.txt"]),
    ]
    FlowEngine(ctx,stages).run()
    src.write_text("two")
    plan=FlowEngine(ctx,stages).plan()
    assert [x["action"] for x in plan]==["run","run"]
