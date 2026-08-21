from __future__ import annotations

import json
from pathlib import Path
import tempfile

from openeda import FlowContext, FlowEngine, StageSpec


with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    config_path = root / "project.json"
    source = root / "rtl.sv"
    source.write_text("module demo; endmodule\n")
    config_path.write_text(json.dumps({"compile": {"mode": "fast"}}))
    cfg = json.loads(config_path.read_text())
    ctx = FlowContext(cfg, config_path, root, root / "build")

    def compile_stage(c):
        out = c.build_dir / "netlist.v"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(source.read_text())
        return {"success": True}

    stage = StageSpec(
        "compile", compile_stage,
        inputs=lambda c: [source],
        outputs=lambda c: [c.build_dir / "netlist.v"],
        config=lambda c: c.config["compile"],
    )

    engine = FlowEngine(ctx, [stage])
    print(json.dumps(engine.explain(), indent=2))
    engine.run()
    print(json.dumps(FlowEngine(ctx, [stage]).explain(), indent=2))
