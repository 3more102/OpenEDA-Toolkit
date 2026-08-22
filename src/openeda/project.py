from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json

from .flow import run_flow
from .backends.registry import builtin_backend_registry
from .stageflow import plan_stageflow, run_stageflow


@dataclass
class Project:
    config_path: Path
    config: dict

    @classmethod
    def load(cls, path: str | Path = ".") -> "Project":
        p = Path(path)
        if p.is_dir():
            candidates = [p / "project.json", p / "openeda.json"]
            p = next((x for x in candidates if x.is_file()), candidates[0])
        p = p.resolve()
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise ValueError("OpenEDA project config must be a JSON object")
        return cls(p, cfg)

    @property
    def root(self) -> Path:
        return self.config_path.parent

    def run(self, stage: str | None = None) -> dict:
        report = run_flow(self.config_path)
        if stage is None or stage == "flow":
            return report
        if stage == "sta" and report.get("sta") is not None:
            return report["sta"]
        if stage in report.get("stages", {}):
            return report["stages"][stage]
        raise ValueError(f"stage '{stage}' is not present in this project flow")


    def stageflow_plan(self, *, resume: bool = True, force: bool = False, from_stage: str | None = None, to_stage: str | None = None) -> dict:
        return plan_stageflow(self.config_path, resume=resume, force=force, from_stage=from_stage, to_stage=to_stage)

    def stageflow_run(
        self, *, resume: bool = True, force: bool = False,
        from_stage: str | None = None, to_stage: str | None = None,
        jobs: int | None = None, resource_limits: dict[str, int] | None = None,
        timeline_html: str | Path | None = None,
    ) -> dict:
        return run_stageflow(
            self.config_path, resume=resume, force=force, from_stage=from_stage, to_stage=to_stage,
            jobs=jobs, resource_limits=resource_limits, timeline_html=timeline_html,
        )

    def backends(self) -> list[dict]:
        return builtin_backend_registry().describe()
