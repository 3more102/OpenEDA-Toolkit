from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable
import json

from .flow_engine import FlowContext, FlowEngine, StageSpec
from .verilog import analyze_file
from .lint import lint_file
from .flow import _load_sta_netlist, _run_builtin_sta
from .sta import TimingLibrary
from .sdc import parse_sdc
from .constraint_coverage import analyze_constraint_coverage
from .exception_analysis import analyze_timing_exceptions
from .design_check import analyze_design_consistency
from .cdc import analyze_cdc
from .cdc_advanced import load_cdc_waivers, apply_cdc_waivers
from .lef import parse_lef
from .def_parser import parse_def
from .spef import SPEFParasitics
from .stageflow_timeline import write_stageflow_timeline_html


STAGEFLOW_SCHEMA = "openeda-stageflow-v1"

_DEFAULT_RESOURCE_GROUPS = {
    "frontend": "frontend",
    "internal_sta": "timing",
    "constraint_coverage": "analysis",
    "exception_analysis": "analysis",
    "design_check": "analysis",
    "cdc": "analysis",
    "final_report": "report",
}

_METADATA_KEYS = {
    "name", "top", "sources", "build_dir", "report", "html_report", "stageflow",
}
_SUPPORTED_SECTIONS = {"constraint_coverage", "exception_analysis", "design_check", "cdc"}


def _resolve(base: Path, value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (base / p).resolve()


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_library(path: Path) -> TimingLibrary:
    return TimingLibrary.from_liberty(path) if path.suffix.lower() == ".lib" else TimingLibrary.from_json(path)


def _stage_result(data: dict[str, Any], *, required: bool, ready: bool, backend: str, report: Path) -> dict[str, Any]:
    # Optional analysis findings remain visible without failing the engine.
    return {
        "success": bool(ready) if required else True,
        "analysis_ready": bool(ready),
        "required": bool(required),
        "backend": backend,
        "report": str(report),
        "summary": data.get("summary", {}),
    }


@dataclass
class StageFlowCompilation:
    config_path: Path
    context: FlowContext
    stages: list[StageSpec]
    supported_sections: list[str]
    deferred_sections: list[dict[str, str]]
    stage_outputs: dict[str, Path]

    def migration_dict(self) -> dict[str, Any]:
        return {
            "schema": "openeda-stageflow-migration-v1",
            "supported_sections": self.supported_sections,
            "deferred_sections": self.deferred_sections,
            "fully_migrated": len(self.deferred_sections) == 0,
            "migrated_stage_count": len(self.stages),
            "legacy_flow_preserved": True,
            "note": (
                "v3.5 preserves the v3.4 StageSpec migration and adds deterministic parallel DAG scheduling "
                "with resource-group limits. Deferred legacy sections remain available through `openeda flow`."
            ),
        }

    def engine(self) -> FlowEngine:
        return FlowEngine(self.context, self.stages, state_path=self.context.build_dir / "stageflow_state.json")


def compile_stageflow_project(config_path: str | Path) -> StageFlowCompilation:
    cfg_path = Path(config_path).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict):
        raise ValueError("OpenEDA project config must be a JSON object")
    base = cfg_path.parent
    build_dir = _resolve(base, cfg.get("build_dir", "build"))
    build_dir.mkdir(parents=True, exist_ok=True)
    ctx = FlowContext(config=cfg, config_path=cfg_path, root=base, build_dir=build_dir)

    outputs: dict[str, Path] = {}
    stages: list[StageSpec] = []
    supported: list[str] = ["frontend"]
    deferred: list[dict[str, str]] = []

    # Front-end inspection is the first migrated stage and preserves the legacy
    # statistics/lint behavior without requiring any external tool.
    sources = [_resolve(base, s) for s in cfg.get("sources", [])]
    frontend_out = build_dir / "stageflow" / "frontend.json"
    outputs["frontend"] = frontend_out

    def run_frontend(c: FlowContext) -> dict[str, Any]:
        stats = [analyze_file(src).to_dict() for src in sources]
        lint_rows = []
        error_count = 0
        warning_count = 0
        for src in sources:
            issues = [i.to_dict() for i in lint_file(src)]
            lint_rows.append({"file": str(src), "issues": issues})
            error_count += sum(i.get("severity") == "error" for i in issues)
            warning_count += sum(i.get("severity") == "warning" for i in issues)
        data = {
            "schema": "openeda-stageflow-frontend-v1",
            "files": len(sources),
            "stats": stats,
            "lint": lint_rows,
            "summary": {"errors": error_count, "warnings": warning_count},
            "ready": error_count == 0,
        }
        _write_json(frontend_out, data)
        return _stage_result(data, required=True, ready=data["ready"], backend="openeda-frontend", report=frontend_out)

    stages.append(StageSpec(
        "frontend", run_frontend,
        inputs=lambda c: list(sources),
        outputs=lambda c: [frontend_out],
        config=lambda c: {"sources": c.config.get("sources", []), "top": c.config.get("top")},
        cache_version="v34-1",
    ))

    def defer(section: str, reason: str) -> None:
        deferred.append({"section": section, "reason": reason})

    sta_cfg = cfg.get("sta") if isinstance(cfg.get("sta"), dict) else {}
    top = cfg.get("top")

    # Built-in STA --------------------------------------------------------
    if sta_cfg and sta_cfg.get("enabled", True):
        netlist_value = sta_cfg.get("netlist")
        corners = sta_cfg.get("corners") if isinstance(sta_cfg.get("corners"), list) else []
        has_library = bool(sta_cfg.get("library")) or bool(corners)
        if not netlist_value or not has_library:
            defer("sta", "v3.4 StageFlow requires explicit sta.netlist and sta.library (or explicit corner libraries)")
        else:
            required = bool(sta_cfg.get("required", True))
            sta_inputs: list[Path] = [_resolve(base, netlist_value)]
            for key in ("library", "sdc", "spef", "aocv", "aocv_distance_map"):
                if sta_cfg.get(key):
                    sta_inputs.append(_resolve(base, sta_cfg[key]))
            for corner in corners:
                if not isinstance(corner, dict):
                    continue
                for key in ("library", "spef"):
                    if corner.get(key):
                        sta_inputs.append(_resolve(base, corner[key]))
            # Deduplicate while keeping deterministic order.
            sta_inputs = list(dict.fromkeys(sta_inputs))
            sta_out = _resolve(base, sta_cfg.get("report", build_dir / "stageflow" / "internal_sta.json"))
            outputs["internal_sta"] = sta_out

            def run_internal_sta(c: FlowContext, sta_cfg=sta_cfg, sta_out=sta_out, required=required):
                data = _run_builtin_sta(base, sta_cfg)
                _write_json(sta_out, data)
                ready = bool(data.get("met_timing", False))
                return _stage_result(data, required=required, ready=ready, backend="openeda-internal-sta", report=sta_out)

            stages.append(StageSpec(
                "internal_sta", run_internal_sta, dependencies=("frontend",),
                inputs=lambda c, sta_inputs=sta_inputs: sta_inputs,
                outputs=lambda c, sta_out=sta_out: [sta_out],
                config=lambda c, sta_cfg=sta_cfg: sta_cfg,
                required=required, cache_version="v34-1",
            ))
            supported.append("sta")

    # Constraint coverage -------------------------------------------------
    ccfg = cfg.get("constraint_coverage")
    if isinstance(ccfg, dict) and ccfg.get("enabled", True):
        source = ccfg.get("netlist") or sta_cfg.get("netlist")
        lib = ccfg.get("library") or sta_cfg.get("library")
        sdc = ccfg.get("sdc") or sta_cfg.get("sdc")
        if not (source and lib and sdc):
            defer("constraint_coverage", "requires materialized netlist, timing library and SDC in project config")
        else:
            required = bool(ccfg.get("required", True))
            paths = [_resolve(base, source), _resolve(base, lib), _resolve(base, sdc)]
            out = _resolve(base, ccfg.get("report", build_dir / "constraints" / "coverage.json"))
            outputs["constraint_coverage"] = out

            def run_coverage(c: FlowContext, paths=paths, out=out, ccfg=ccfg, required=required):
                nl = _load_sta_netlist(paths[0], top=ccfg.get("top", top))
                data = analyze_constraint_coverage(nl, _load_library(paths[1]), parse_sdc(paths[2])).to_dict()
                _write_json(out, data)
                return _stage_result(data, required=required, ready=bool(data.get("ready")), backend="openeda-constraint-coverage", report=out)

            stages.append(StageSpec(
                "constraint_coverage", run_coverage, dependencies=("frontend",),
                inputs=lambda c, paths=paths: paths,
                outputs=lambda c, out=out: [out],
                config=lambda c, ccfg=ccfg: ccfg,
                required=required, cache_version="v34-1",
            ))
            supported.append("constraint_coverage")

    # Timing exception audit ----------------------------------------------
    ecfg = cfg.get("exception_analysis")
    if isinstance(ecfg, dict) and ecfg.get("enabled", True):
        source = ecfg.get("netlist") or sta_cfg.get("netlist")
        lib = ecfg.get("library") or sta_cfg.get("library")
        sdc = ecfg.get("sdc") or sta_cfg.get("sdc")
        if not (source and lib and sdc):
            defer("exception_analysis", "requires materialized netlist, timing library and SDC in project config")
        else:
            required = bool(ecfg.get("required", True))
            paths = [_resolve(base, source), _resolve(base, lib), _resolve(base, sdc)]
            out = _resolve(base, ecfg.get("report", build_dir / "constraints" / "exceptions.json"))
            outputs["exception_analysis"] = out

            def run_exceptions(c: FlowContext, paths=paths, out=out, ecfg=ecfg, required=required):
                nl = _load_sta_netlist(paths[0], top=ecfg.get("top", top))
                data = analyze_timing_exceptions(
                    nl, _load_library(paths[1]), parse_sdc(paths[2]),
                    broad_fraction=float(ecfg.get("broad_fraction", 0.25)),
                ).to_dict()
                _write_json(out, data)
                return _stage_result(data, required=required, ready=bool(data.get("ready")), backend="openeda-exception-analysis", report=out)

            stages.append(StageSpec(
                "exception_analysis", run_exceptions, dependencies=("frontend",),
                inputs=lambda c, paths=paths: paths,
                outputs=lambda c, out=out: [out],
                config=lambda c, ecfg=ecfg: ecfg,
                required=required, cache_version="v34-1",
            ))
            supported.append("exception_analysis")

    # Cross-view design consistency ---------------------------------------
    dcfg = cfg.get("design_check")
    if isinstance(dcfg, dict) and dcfg.get("enabled", True):
        source = dcfg.get("netlist") or sta_cfg.get("netlist")
        if not source:
            defer("design_check", "requires a materialized logical netlist in project config")
        else:
            required = bool(dcfg.get("required", True))
            source_path = _resolve(base, source)
            optional = {
                key: _resolve(base, value) for key, value in {
                    "lib": dcfg.get("library"), "lef": dcfg.get("lef"), "def": dcfg.get("def"),
                    "spef": dcfg.get("spef"), "sdc": dcfg.get("sdc"),
                }.items() if value
            }
            in_paths = [source_path, *optional.values()]
            out = _resolve(base, dcfg.get("report", build_dir / "design_check.json"))
            outputs["design_check"] = out

            def run_design_check(c: FlowContext, source_path=source_path, optional=optional, out=out, dcfg=dcfg, required=required):
                nl = _load_sta_netlist(source_path, top=dcfg.get("top", top))
                lib_path = optional.get("lib")
                library = _load_library(lib_path) if lib_path else None
                data = analyze_design_consistency(
                    nl,
                    library=library,
                    lef=parse_lef(optional["lef"]) if "lef" in optional else None,
                    deffile=parse_def(optional["def"]) if "def" in optional else None,
                    spef=SPEFParasitics.from_file(optional["spef"]) if "spef" in optional else None,
                    constraints=parse_sdc(optional["sdc"]) if "sdc" in optional else None,
                ).to_dict()
                _write_json(out, data)
                return _stage_result(data, required=required, ready=bool(data.get("ready")), backend="openeda-design-check", report=out)

            stages.append(StageSpec(
                "design_check", run_design_check, dependencies=("frontend",),
                inputs=lambda c, in_paths=in_paths: in_paths,
                outputs=lambda c, out=out: [out],
                config=lambda c, dcfg=dcfg: dcfg,
                required=required, cache_version="v34-1",
            ))
            supported.append("design_check")

    # CDC -----------------------------------------------------------------
    cdcfg = cfg.get("cdc")
    if isinstance(cdcfg, dict) and cdcfg.get("enabled", True):
        source = cdcfg.get("netlist")
        lib = cdcfg.get("library")
        sdc = cdcfg.get("sdc") or sta_cfg.get("sdc")
        if not (source and lib and sdc):
            defer("cdc", "v3.4 StageFlow requires explicit materialized cdc.netlist, cdc.library and cdc.sdc (or sta.sdc)")
        else:
            required = bool(cdcfg.get("required", True))
            source_path, lib_path, sdc_path = (_resolve(base, source), _resolve(base, lib), _resolve(base, sdc))
            waiver_path = _resolve(base, cdcfg["waivers"]) if cdcfg.get("waivers") else None
            in_paths = [source_path, lib_path, sdc_path] + ([waiver_path] if waiver_path else [])
            out = _resolve(base, cdcfg.get("report", build_dir / "cdc" / "cdc.json"))
            outputs["cdc"] = out

            def run_cdc(c: FlowContext, source_path=source_path, lib_path=lib_path, sdc_path=sdc_path, waiver_path=waiver_path, out=out, cdcfg=cdcfg, required=required):
                nl = _load_sta_netlist(source_path, top=cdcfg.get("top", top))
                base_report = analyze_cdc(
                    nl, _load_library(lib_path), parse_sdc(sdc_path),
                    include_async_inputs=bool(cdcfg.get("include_async_inputs", True)),
                )
                waivers = load_cdc_waivers(waiver_path) if waiver_path else []
                data = (
                    apply_cdc_waivers(base_report, netlist=nl, waivers=waivers, reconvergence=bool(cdcfg.get("reconvergence", False)))
                    if waivers or cdcfg.get("reconvergence", False)
                    else base_report.to_dict()
                )
                _write_json(out, data)
                return _stage_result(data, required=required, ready=bool(data.get("ready")), backend="openeda-cdc", report=out)

            stages.append(StageSpec(
                "cdc", run_cdc, dependencies=("frontend",),
                inputs=lambda c, in_paths=in_paths: in_paths,
                outputs=lambda c, out=out: [out],
                config=lambda c, cdcfg=cdcfg: cdcfg,
                required=required, cache_version="v34-1",
            ))
            supported.append("cdc")

    # Explicitly surface non-migrated project sections.  This is deliberately
    # conservative: StageFlow never pretends an unknown/legacy section ran.
    already = _METADATA_KEYS | _SUPPORTED_SECTIONS | {"sta"}
    for key, value in cfg.items():
        if key in already or value in (None, False, {}, []):
            continue
        if isinstance(value, dict) and value.get("enabled") is False:
            continue
        defer(key, "legacy project section is not migrated to StageFlow v3.4; use `openeda flow` for this section")

    # Aggregate report is itself a StageSpec stage so it participates in cache
    # identity and downstream invalidation.
    report_out = _resolve(base, cfg.get("stageflow", {}).get("report", build_dir / "stageflow_report.json") if isinstance(cfg.get("stageflow"), dict) else build_dir / "stageflow_report.json")
    outputs["final_report"] = report_out
    analysis_stage_names = [s.name for s in stages if s.name != "frontend"]
    final_deps = tuple(s.name for s in stages)

    def run_final(c: FlowContext, report_out=report_out, outputs=outputs, supported=supported, deferred=deferred):
        stage_reports: dict[str, Any] = {}
        for name, path in outputs.items():
            if name == "final_report" or not path.is_file():
                continue
            try:
                stage_reports[name] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                stage_reports[name] = {"unreadable": True, "path": str(path)}
        data = {
            "schema": "openeda-stageflow-report-v1",
            "project": c.config.get("name", c.config_path.stem),
            "top": c.config.get("top"),
            "migration": {
                "supported_sections": list(supported),
                "deferred_sections": list(deferred),
                "legacy_flow_preserved": True,
            },
            "stage_reports": stage_reports,
        }
        _write_json(report_out, data)
        return {"success": True, "report": str(report_out), "analyses": len(analysis_stage_names)}

    stages.append(StageSpec(
        "final_report", run_final, dependencies=final_deps,
        inputs=lambda c, outputs=outputs: [p for name, p in outputs.items() if name != "final_report"],
        outputs=lambda c, report_out=report_out: [report_out],
        config=lambda c: {"project": c.config.get("name"), "stageflow": c.config.get("stageflow", {})},
        cache_version="v34-1",
    ))
    supported.append("final_report")

    # v3.5 scheduling metadata is deliberately separate from cache identity: changing
    # worker/resource allocation must not invalidate deterministic analysis outputs.
    stageflow_cfg = cfg.get("stageflow") if isinstance(cfg.get("stageflow"), dict) else {}
    resource_overrides = stageflow_cfg.get("stage_resources") if isinstance(stageflow_cfg.get("stage_resources"), dict) else {}
    stages = [
        replace(stage, resource_group=str(resource_overrides.get(stage.name, _DEFAULT_RESOURCE_GROUPS.get(stage.name))))
        if resource_overrides.get(stage.name, _DEFAULT_RESOURCE_GROUPS.get(stage.name)) is not None
        else stage
        for stage in stages
    ]

    ctx.shared["stageflow_outputs"] = outputs
    ctx.shared["stageflow_supported"] = supported
    ctx.shared["stageflow_deferred"] = deferred
    return StageFlowCompilation(cfg_path, ctx, stages, supported, deferred, outputs)


def plan_stageflow(
    config_path: str | Path, *, resume: bool = True, force: bool = False,
    from_stage: str | None = None, to_stage: str | None = None,
) -> dict[str, Any]:
    compiled = compile_stageflow_project(config_path)
    explanation = compiled.engine().explain(resume=resume, force=force, from_stage=from_stage, to_stage=to_stage)
    return {
        "schema": "openeda-stageflow-plan-v1",
        "project": compiled.context.config.get("name", compiled.config_path.stem),
        "migration": compiled.migration_dict(),
        "plan": explanation,
    }


def run_stageflow(
    config_path: str | Path, *, resume: bool = True, force: bool = False,
    from_stage: str | None = None, to_stage: str | None = None,
    jobs: int | None = None, resource_limits: dict[str, int] | None = None,
    timeline_html: str | Path | None = None,
) -> dict[str, Any]:
    compiled = compile_stageflow_project(config_path)
    stageflow_cfg = compiled.context.config.get("stageflow") if isinstance(compiled.context.config.get("stageflow"), dict) else {}
    worker_count = int(jobs if jobs is not None else stageflow_cfg.get("jobs", 1))
    configured_limits = stageflow_cfg.get("resource_limits") if isinstance(stageflow_cfg.get("resource_limits"), dict) else {}
    limits = {str(k): int(v) for k, v in configured_limits.items()}
    if resource_limits:
        limits.update({str(k): int(v) for k, v in resource_limits.items()})
    engine = compiled.engine()
    report = (
        engine.run_parallel(
            resume=resume, force=force, from_stage=from_stage, to_stage=to_stage,
            max_workers=worker_count, resource_limits=limits,
        )
        if worker_count > 1
        else engine.run(resume=resume, force=force, from_stage=from_stage, to_stage=to_stage)
    )
    report["schema"] = STAGEFLOW_SCHEMA
    report["project"] = compiled.context.config.get("name", compiled.config_path.stem)
    report["migration"] = compiled.migration_dict()
    report["final_report"] = str(compiled.stage_outputs["final_report"])
    timeline_value = timeline_html or stageflow_cfg.get("timeline_html")
    if timeline_value:
        timeline_path = _resolve(compiled.context.root, timeline_value)
        write_stageflow_timeline_html(report, timeline_path, title=f"OpenEDA StageFlow — {report['project']}")
        report["timeline_html"] = str(timeline_path)
    return report
