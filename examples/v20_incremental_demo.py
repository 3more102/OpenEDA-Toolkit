"""Minimal v2 FlowEngine example using OpenEDA's built-in RTL analyzer."""
from __future__ import annotations

import json
from pathlib import Path

from openeda import FlowContext, FlowEngine, StageSpec
from openeda.verilog import analyze_file

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "examples" / "v20_engine_project.json"
SOURCE = ROOT / "examples" / "counter.sv"
BUILD = ROOT / "build" / "v20_engine_demo"


def run_frontend(ctx: FlowContext):
    report = analyze_file(SOURCE).to_dict()
    out = ctx.build_dir / "frontend.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {"success": True, "module_count": report.get("module_count", 0)}


def run_summary(ctx: FlowContext):
    frontend = json.loads((ctx.build_dir / "frontend.json").read_text(encoding="utf-8"))
    out = ctx.build_dir / "summary.json"
    out.write_text(json.dumps({"source": str(SOURCE), "frontend": frontend}, indent=2) + "\n", encoding="utf-8")
    return {"success": True}


def main() -> None:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    ctx = FlowContext(cfg, CONFIG, ROOT, BUILD)
    engine = FlowEngine(ctx, [
        StageSpec(
            "frontend",
            run_frontend,
            inputs=lambda c: [SOURCE],
            outputs=lambda c: [c.build_dir / "frontend.json"],
            config=lambda c: c.config.get("frontend", {}),
        ),
        StageSpec(
            "summary",
            run_summary,
            dependencies=("frontend",),
            inputs=lambda c: [c.build_dir / "frontend.json"],
            outputs=lambda c: [c.build_dir / "summary.json"],
        ),
    ])
    print(json.dumps(engine.run(resume=True), indent=2))


if __name__ == "__main__":
    main()
