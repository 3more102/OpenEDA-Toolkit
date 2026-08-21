import json
from pathlib import Path

from openeda.flow_engine import FlowContext, FlowEngine, StageSpec


def _ctx(tmp_path: Path):
    cfg = tmp_path / "project.json"
    cfg.write_text(json.dumps({"compile": {"mode": "fast"}}))
    return FlowContext(json.loads(cfg.read_text()), cfg, tmp_path, tmp_path / "build")


def test_flow_explain_reports_input_and_output_invalidation(tmp_path):
    ctx = _ctx(tmp_path)
    src = tmp_path / "rtl.sv"
    src.write_text("module x; endmodule\n")

    def run(c):
        out = c.build_dir / "netlist.v"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(src.read_text())
        return {"success": True}

    stage = StageSpec(
        "compile", run,
        inputs=lambda c: [src],
        outputs=lambda c: [c.build_dir / "netlist.v"],
        config=lambda c: c.config["compile"],
    )
    engine = FlowEngine(ctx, [stage])
    first = engine.explain()
    assert first["stages"][0]["reason"] == "no prior stage state"
    engine.run()

    cached = FlowEngine(ctx, [stage]).explain()
    assert cached["stages"][0]["action"] == "cached"
    assert "valid cache" in cached["stages"][0]["reason"]

    src.write_text("module x; wire changed; endmodule\n")
    changed = FlowEngine(ctx, [stage]).explain()
    assert changed["stages"][0]["action"] == "run"
    assert changed["stages"][0]["reason"] == "declared input content changed"
    assert str(src.resolve()) in changed["stages"][0]["details"]["input_changes"]["changed"]

    # Re-establish cache, then tamper with a declared output.
    FlowEngine(ctx, [stage]).run()
    (ctx.build_dir / "netlist.v").write_text("tampered\n")
    tampered = FlowEngine(ctx, [stage]).explain()
    assert tampered["stages"][0]["reason"] == "declared output is missing or its content changed"


def test_flow_explain_reports_configuration_change(tmp_path):
    ctx = _ctx(tmp_path)
    out = ctx.build_dir / "out.txt"

    def run(c):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(c.config["compile"]["mode"])
        return {"success": True}

    stage = StageSpec("compile", run, outputs=lambda c: [out], config=lambda c: c.config["compile"])
    FlowEngine(ctx, [stage]).run()
    ctx.config["compile"]["mode"] = "area"
    explained = FlowEngine(ctx, [stage]).explain()
    assert explained["stages"][0]["reason"] == "stage configuration changed"
