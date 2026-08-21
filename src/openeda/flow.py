from __future__ import annotations

import json
import shutil
from pathlib import Path

from .backends import SynthesisConfig, PhysicalConfig, OpenSTAConfig, run_synthesis, run_physical_design, run_opensta
from .equivalence import run_equivalence
from .atpg import LogicLibrary, generate_stuck_at_tests, generate_transition_tests, generate_bridging_tests, generate_path_delay_tests
from .dft import insert_scan_chains, load_scan_spec
from .advanced_dft import plan_scan_compression, diagnose_from_atpg_report, build_jtag_plan, load_memory_specs, march_c_minus_plan, write_scan_compression_sv, write_jtag_tap_sv, write_mbist_controller_skeleton
from .gds import StreamoutConfig, run_streamout
from .lint import lint_file
from .netlist import Netlist, from_yosys_json, write_structural_verilog
from .pdk import PDKManifest, validate_pdk_manifest
from .power import parse_vcd_activity, parse_saif_activity, estimate_dynamic_power, estimate_hierarchical_power, derive_hierarchical_capacitance
from .spef import SPEFParasitics
from .mmmc import TimingView, analyze_mmmc
from .metrics import collect_physical_metrics
from .quality import evaluate_quality_gates
from .provenance import write_run_manifest, finalize_run_manifest
from .reports import write_html_report, summarize_qor, append_qor_history
from .dashboard import write_qor_dashboard
from .cdc import analyze_cdc
from .cdc_advanced import load_cdc_waivers, apply_cdc_waivers
from .eco import plan_eco, build_openroad_eco_script
from .eco_iterative import optimize_eco_candidates, load_reports
from .dse import generate_floorplan_points, write_dse_manifest, rank_dse_results, pareto_front
from .timing_dashboard import write_timing_dashboard
from .formal import FormalConfig, run_formal
from .sdc import parse_sdc
from .constraint_coverage import analyze_constraint_coverage
from .design_check import analyze_design_consistency
from .correlation import correlate_timing
from .exception_analysis import analyze_timing_exceptions
from .scenarios import run_internal_scenarios
from .lef import parse_lef
from .def_parser import parse_def
from .signoff import run_klayout_drc, run_netgen_lvs, run_magic_extract_spice
from .sta import TimingLibrary, analyze_timing, analyze_multiclock_timing
from .tools import run_command
from .verification import run_iverilog, run_verilator_lint
from .run_db import record_run, get_run, evaluate_regression
from .reports import compare_qor
from .physical_analytics import analyze_physical
from .power_grid import load_power_grid_spec, analyze_power_grid, load_em_nets, screen_em
from .flow_graph import write_flow_graph
from .plugin_runner import run_plugin_pipeline
from .verilog import analyze_file


def _resolve(base: Path, value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (base / p).resolve()


def _resolved_list(base: Path, values: list[str]) -> list[str]:
    return [str(_resolve(base, x)) for x in values]


def _stage_success(report: dict, name: str, stage: dict, *, required: bool = True) -> None:
    report["stages"][name] = stage
    if required and not stage.get("success", True):
        report["success"] = False


def _load_sta_netlist(path: Path, top: str | None = None) -> Netlist:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "modules" in raw:
        return from_yosys_json(path, top=top)
    return Netlist.from_json(path)


def _run_builtin_sta(base: Path, sta_cfg: dict) -> dict:
    netlist_path = _resolve(base, sta_cfg["netlist"])
    netlist = _load_sta_netlist(netlist_path, top=sta_cfg.get("top"))
    input_delays: dict[str, float] = {}
    output_delays: dict[str, float] = {}
    clock_port = sta_cfg.get("clock_port")
    clock_uncertainty = float(sta_cfg.get("clock_uncertainty", 0.0))
    constraints = None
    if "sdc" in sta_cfg:
        constraints = parse_sdc(_resolve(base, sta_cfg["sdc"]))
        clock_period = constraints.clock_period
        clock_port = clock_port or constraints.clock_port
        clock_uncertainty = max(clock_uncertainty, constraints.clock_uncertainty)
        input_delays.update(constraints.input_delays)
        output_delays.update(constraints.output_delays)
    elif "clock_period" in sta_cfg:
        clock_period = float(sta_cfg["clock_period"])
    else:
        raise ValueError("STA config requires either 'clock_period' or 'sdc'")
    input_delays.update({k: float(v) for k, v in sta_cfg.get("input_delays", {}).items()})
    output_delays.update({k: float(v) for k, v in sta_cfg.get("output_delays", {}).items()})
    input_slews={k:float(v) for k,v in sta_cfg.get("input_slews",{}).items()}
    output_loads={k:float(v) for k,v in sta_cfg.get("output_loads",{}).items()}
    wire_delay = float(sta_cfg.get("wire_delay", 0.0))
    wire_delay_min = float(sta_cfg.get("wire_delay_min", wire_delay))
    use_tables=bool(sta_cfg.get("use_tables", True))
    max_paths=int(sta_cfg.get("max_paths",10))
    aocv = str(_resolve(base, sta_cfg["aocv"])) if sta_cfg.get("aocv") else None
    crpr = bool(sta_cfg.get("crpr", False))

    if constraints is not None:
        constraints.input_delays.update(input_delays)
        constraints.output_delays.update(output_delays)
        if clock_port and constraints.clock_name and constraints.clock_name in constraints.clocks:
            constraints.clocks[constraints.clock_name].target=clock_port
            constraints.clocks[constraints.clock_name].target_kind="ports"
            constraints.clock_port=clock_port
        override_unc=float(sta_cfg.get("clock_uncertainty",0.0))
        if override_unc > 0:
            constraints.clock_uncertainty=max(constraints.clock_uncertainty,override_unc)
            for name in constraints.clocks:
                constraints.clock_uncertainties[name]=max(constraints.clock_uncertainties.get(name,0.0),override_unc)

    if sta_cfg.get("corners"):
        views=[]
        for item in sta_cfg["corners"]:
            lib_path=_resolve(base,item["library"])
            library=TimingLibrary.from_liberty(lib_path) if lib_path.suffix.lower()==".lib" else TimingLibrary.from_json(lib_path)
            net_delays=None
            if item.get("spef"):
                spef=SPEFParasitics.from_file(_resolve(base,item["spef"]))
                si_cfg=item.get("si", {})
                if si_cfg.get("enabled", False):
                    net_delays=spef.to_si_net_delays(
                        early_coupling_factor=float(si_cfg.get("early_coupling_factor",0.0)),
                        late_coupling_factor=float(si_cfg.get("late_coupling_factor",2.0)),
                        early_scale=float(item.get("spef_early_scale",1.0)),late_scale=float(item.get("spef_late_scale",1.0)),
                    )
                else:
                    net_delays=spef.to_net_delays(early_scale=float(item.get("spef_early_scale",0.5)),late_scale=float(item.get("spef_late_scale",1.0)))
            metadata=dict(item.get("metadata",{}))
            if item.get("si",{}).get("enabled",False): metadata["signal_integrity"]="Miller-factor analytical coupling model"
            views.append(TimingView(item["name"],library,item.get("mode","both"),float(item.get("wire_delay_scale",1.0)),net_delays,metadata))
        result=analyze_mmmc(netlist,views,clock_period,input_delays=input_delays,output_delays=output_delays,wire_delay=wire_delay,wire_delay_min=wire_delay_min,clock_port=clock_port,clock_uncertainty=clock_uncertainty,input_slews=input_slews,output_loads=output_loads,clock_slew=float(sta_cfg.get("clock_slew",0.0)),use_tables=use_tables,max_paths=max_paths,constraints=constraints,crpr=crpr,aocv=aocv).to_dict()
        if constraints is not None:
            result["constraints"]=constraints.to_dict()
        return result

    lib_path = _resolve(base, sta_cfg["library"])
    library = TimingLibrary.from_liberty(lib_path) if lib_path.suffix.lower() == ".lib" else TimingLibrary.from_json(lib_path)
    net_delays=None
    si_metadata=None
    if sta_cfg.get("spef"):
        spef=SPEFParasitics.from_file(_resolve(base,sta_cfg["spef"]))
        si_cfg=sta_cfg.get("si",{})
        if si_cfg.get("enabled",False):
            net_delays=spef.to_si_net_delays(
                early_coupling_factor=float(si_cfg.get("early_coupling_factor",0.0)),
                late_coupling_factor=float(si_cfg.get("late_coupling_factor",2.0)),
                early_scale=float(sta_cfg.get("spef_early_scale",1.0)),late_scale=float(sta_cfg.get("spef_late_scale",1.0)),
            )
            si_metadata={"enabled":True,"model":"Miller-factor analytical coupling model; not signoff crosstalk-window analysis",**spef.coupling_summary()}
        else:
            net_delays=spef.to_net_delays(early_scale=float(sta_cfg.get("spef_early_scale",0.5)),late_scale=float(sta_cfg.get("spef_late_scale",1.0)))
    if constraints is not None and constraints.advanced:
        result=analyze_multiclock_timing(
            netlist,library,constraints,wire_delay=wire_delay,wire_delay_min=wire_delay_min,
            input_slews=input_slews,output_loads=output_loads,clock_slew=float(sta_cfg.get("clock_slew",0.0)),
            use_tables=use_tables,net_delays=net_delays,max_paths=max_paths,crpr=crpr,aocv=aocv,
        ).to_dict()
    else:
        waveform = None
        if constraints is not None and constraints.clock_name and constraints.clock_name in constraints.clocks:
            waveform = constraints.clocks[constraints.clock_name].waveform
        result=analyze_timing(
            netlist, library, clock_period, input_delays=input_delays, output_delays=output_delays,
            wire_delay=wire_delay, wire_delay_min=wire_delay_min, clock_port=clock_port,
            clock_uncertainty=clock_uncertainty,input_slews=input_slews,output_loads=output_loads,
            clock_slew=float(sta_cfg.get("clock_slew",0.0)),use_tables=use_tables,net_delays=net_delays,
            derates=constraints.derates if constraints is not None else None,max_paths=max_paths,clock_waveform=waveform,
            crpr=crpr,aocv=aocv,
        ).to_dict()
    if constraints is not None:
        result["constraints"]=constraints.to_dict()
    if si_metadata is not None:
        result["signal_integrity"]=si_metadata
    return result


def run_flow(config_path: str | Path) -> dict:
    cfg_path = Path(config_path).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    base = cfg_path.parent
    build_dir = _resolve(base, cfg.get("build_dir", "build"))
    build_dir.mkdir(parents=True, exist_ok=True)
    run_manifest_path = write_run_manifest(cfg_path, build_dir / "run_manifest.json")

    sources = [_resolve(base, s) for s in cfg.get("sources", [])]
    top = cfg.get("top")
    report: dict = {
        "schema": "openeda-flow-v1",
        "project": cfg.get("name", cfg_path.stem), "top": top,
        "sources": [str(s) for s in sources], "stats": [], "lint": [], "external": {},
        "stages": {}, "sta": None, "success": True, "run_manifest": str(run_manifest_path),
    }

    # Load and validate the technology before any stage that may consume it.
    pdk = None
    if cfg.get("pdk"):
        pdk_path = _resolve(base, cfg["pdk"])
        pdk = PDKManifest.from_json(pdk_path)
        report["pdk"] = pdk.to_dict()
        validation = validate_pdk_manifest(pdk, manifest_path=str(pdk_path)).to_dict()
        _stage_success(report, "pdk_validation", {"backend": "openeda", "success": validation["ready"], **validation})

    # Front-end inspection is always available and remains backward-compatible.
    for src in sources:
        report["stats"].append(analyze_file(src).to_dict())
        issues = [i.to_dict() for i in lint_file(src)]
        report["lint"].append({"file": str(src), "issues": issues})
        if any(i["severity"] == "error" for i in issues): report["success"] = False
    _stage_success(report, "frontend", {"success": report["success"], "files": len(sources), "backend": "openeda"})

    verify = cfg.get("verification", {})
    legacy_verilator = bool(cfg.get("run_verilator", False) and shutil.which("verilator"))
    if verify.get("verilator", legacy_verilator) and sources:
        stage = run_verilator_lint([str(x) for x in sources], top=top)
        report["external"]["verilator"] = stage
        _stage_success(report, "verilator_lint", stage, required=verify.get("required", True))
    legacy_iverilog = bool(cfg.get("run_iverilog", True) and shutil.which("iverilog"))
    if verify.get("iverilog", legacy_iverilog) and sources:
        tb = verify.get("testbench")
        tb_path = str(_resolve(base, tb)) if tb else None
        stage = run_iverilog([str(x) for x in sources], top=verify.get("sim_top", top), testbench=tb_path,
                             out_dir=str(build_dir / "sim"), run=verify.get("run", bool(tb)))
        report["external"]["iverilog"] = stage
        _stage_success(report, "simulation", stage, required=verify.get("required", True))

    # Legacy one-shot Yosys stat support.
    if cfg.get("run_yosys", False) and not cfg.get("synthesis") and shutil.which("yosys") and sources and top:
        script = "read_verilog -sv " + " ".join(map(str, sources)) + f"; hierarchy -top {top}; proc; opt; stat"
        res = run_command(["yosys", "-p", script])
        report["external"]["yosys"] = res
        report["success"] &= res["returncode"] == 0

    synth_cfg = cfg.get("synthesis")
    synth_result = None
    if synth_cfg and synth_cfg.get("enabled", True):
        if not top: raise ValueError("synthesis requires project 'top'")
        lib = synth_cfg.get("liberty") or (pdk.liberties[0] if pdk and pdk.liberties else None)
        sc = SynthesisConfig(
            sources=[str(x) for x in sources], top=top, out_dir=str(_resolve(base, synth_cfg.get("out_dir", build_dir / "synth"))),
            liberty=str(_resolve(base, lib)) if lib else None,
            include_dirs=_resolved_list(base, synth_cfg.get("include_dirs", [])), defines=dict(synth_cfg.get("defines", {})),
            flatten=bool(synth_cfg.get("flatten", False)), abc_delay_target_ps=synth_cfg.get("abc_delay_target_ps"),
        )
        synth_result = run_synthesis(sc, dry_run=bool(synth_cfg.get("dry_run", False)))
        _stage_success(report, "synthesis", synth_result, required=synth_cfg.get("required", True))

    dft_cfg = cfg.get("dft")
    dft_result = None
    if dft_cfg and dft_cfg.get("enabled", True):
        source = dft_cfg.get("netlist") or (synth_result and synth_result.get("outputs", {}).get("yosys_json"))
        if not source:
            raise ValueError("DFT scan insertion requires 'netlist' or synthesis JSON output")
        source_path = _resolve(base, source)
        if not source_path.exists():
            stage={"backend":"openeda-dft","success":True,"skipped":True,"reason":"DFT source netlist is not materialized (expected during synthesis dry-run)","missing":[str(source_path)]}
            _stage_success(report,"dft_scan",stage,required=False)
        else:
            spec_path=_resolve(base,dft_cfg["spec"])
            nl=_load_sta_netlist(source_path,top=dft_cfg.get("top",top))
            scan=insert_scan_chains(
                nl,load_scan_spec(spec_path),chains=int(dft_cfg.get("chains",1)),
                scan_in_base=dft_cfg.get("scan_in","scan_in"),scan_out_base=dft_cfg.get("scan_out","scan_out"),
                scan_enable_port=dft_cfg.get("scan_enable","scan_enable"),cells=dft_cfg.get("cells"),
            )
            out_dir=_resolve(base,dft_cfg.get("out_dir",build_dir / "dft")); out_dir.mkdir(parents=True,exist_ok=True)
            json_out=out_dir / "scan_netlist.json"; verilog_out=out_dir / "scan_netlist.v"
            scan.netlist.write_json(json_out); write_structural_verilog(scan.netlist,verilog_out)
            dft_result={"backend":"openeda-dft","success":True,**scan.to_dict(),"outputs":{"json":str(json_out),"verilog":str(verilog_out)}}
            _stage_success(report,"dft_scan",dft_result,required=dft_cfg.get("required",True))
            compression_cfg=dft_cfg.get("compression",{})
            if compression_cfg and compression_cfg.get("enabled",True):
                comp=plan_scan_compression(
                    len(scan.chains),input_channels=int(compression_cfg.get("input_channels",4)),
                    output_channels=int(compression_cfg.get("output_channels",4)),phase_seed=int(compression_cfg.get("seed",1)),
                )
                comp_report=comp.to_dict(); comp_path=out_dir/"scan_compression.json"
                comp_path.write_text(json.dumps(comp_report,indent=2)+"\n",encoding="utf-8")
                if compression_cfg.get("verilog_output"):
                    comp_report["verilog_output"]=str(write_scan_compression_sv(comp,_resolve(base,compression_cfg["verilog_output"]),module_name=compression_cfg.get("module_name","openeda_scan_codec")))
                _stage_success(report,"scan_compression",{"backend":"openeda-dft","success":True,**comp_report,"report":str(comp_path)},required=False)

    atpg_cfg = cfg.get("atpg")
    if atpg_cfg and atpg_cfg.get("enabled", True):
        source = atpg_cfg.get("netlist") or (dft_result and dft_result.get("outputs", {}).get("json")) or (synth_result and synth_result.get("outputs", {}).get("yosys_json"))
        if not source:
            raise ValueError("ATPG requires 'netlist', DFT output, or synthesis JSON output")
        source_path = _resolve(base, source)
        if not source_path.exists():
            stage={"backend":"openeda-atpg","success":True,"skipped":True,"reason":"ATPG source netlist is not materialized (expected during dry-run)","missing":[str(source_path)]}
            _stage_success(report,"atpg",stage,required=False)
        else:
            nl=_load_sta_netlist(source_path,top=atpg_cfg.get("top",top))
            logic=None
            if atpg_cfg.get("logic_library"):
                logic=LogicLibrary.from_json(_resolve(base,atpg_cfg["logic_library"]))
            scan_spec_path=atpg_cfg.get("scan_spec") or (dft_cfg and dft_cfg.get("spec"))
            scan_spec=load_scan_spec(_resolve(base,scan_spec_path)) if scan_spec_path else None
            atpg_common=dict(
                logic_library=logic,scan_spec=scan_spec,
                max_exhaustive_inputs=int(atpg_cfg.get("max_exhaustive_inputs",12)),
                max_patterns=int(atpg_cfg.get("max_patterns",4096)),seed=int(atpg_cfg.get("seed",1)),
                exclude_inputs=set(atpg_cfg.get("exclude_inputs",[])),
            )
            fault_model=atpg_cfg.get("fault_model","stuck_at")
            if fault_model == "stuck_at":
                atpg=generate_stuck_at_tests(nl,**atpg_common)
            elif fault_model == "transition":
                atpg=generate_transition_tests(nl,**atpg_common)
            elif fault_model == "bridging":
                pairs=[tuple(x) for x in atpg_cfg.get("bridge_pairs",[])] or None
                atpg=generate_bridging_tests(nl,bridge_pairs=pairs,max_bridge_pairs=int(atpg_cfg.get("max_bridge_pairs",256)),**atpg_common)
            elif fault_model == "path_delay":
                atpg=generate_path_delay_tests(nl,atpg_cfg.get("paths",[]),**atpg_common)
            else:
                raise ValueError(f"unsupported ATPG fault_model: {fault_model}")
            atpg_report=atpg.to_dict(); min_cov=float(atpg_cfg.get("min_coverage",100.0))
            atpg_report["minimum_coverage_percent"]=min_cov
            out_dir=_resolve(base,atpg_cfg.get("out_dir",build_dir / "atpg")); out_dir.mkdir(parents=True,exist_ok=True)
            rpt=out_dir / "atpg.json"; rpt.write_text(json.dumps(atpg_report,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-atpg","success":atpg.coverage_percent >= min_cov,**atpg_report,"report":str(rpt)}
            _stage_success(report,"atpg",stage,required=atpg_cfg.get("required",True))
            diag_cfg=atpg_cfg.get("diagnosis",{})
            if diag_cfg and diag_cfg.get("enabled",True):
                diag=diagnose_from_atpg_report(atpg_report,[int(x) for x in diag_cfg.get("failing_pattern_indices",[])],top_n=int(diag_cfg.get("top_n",20)))
                diag_report=diag.to_dict(); diag_path=out_dir/"diagnosis.json"
                diag_path.write_text(json.dumps(diag_report,indent=2)+"\n",encoding="utf-8")
                _stage_success(report,"fault_diagnosis",{"backend":"openeda-dft","success":True,**diag_report,"report":str(diag_path)},required=False)

    jtag_cfg=cfg.get("jtag")
    if jtag_cfg and jtag_cfg.get("enabled",True):
        source=jtag_cfg.get("netlist") or (dft_result and dft_result.get("outputs",{}).get("json"))
        if not source:
            raise ValueError("JTAG planning requires a netlist or materialized DFT JSON output")
        source_path=_resolve(base,source)
        if not source_path.exists():
            _stage_success(report,"jtag",{"backend":"openeda-jtag","success":True,"skipped":True,"reason":"JTAG source netlist is not materialized","missing":[str(source_path)]},required=False)
        else:
            nl=_load_sta_netlist(source_path,top=jtag_cfg.get("top",top))
            plan=build_jtag_plan(nl,ir_length=int(jtag_cfg.get("ir_length",4)),exclude_ports=set(jtag_cfg.get("exclude_ports",[])))
            out=_resolve(base,jtag_cfg.get("report",build_dir/"dft/jtag.json")); out.parent.mkdir(parents=True,exist_ok=True)
            data=plan.to_dict(); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            if jtag_cfg.get("verilog_output"):
                data["verilog_output"]=str(write_jtag_tap_sv(plan,_resolve(base,jtag_cfg["verilog_output"]),module_name=jtag_cfg.get("module_name","openeda_jtag_tap")))
            _stage_success(report,"jtag",{"backend":"openeda-jtag","success":True,**data,"report":str(out)},required=jtag_cfg.get("required",False))

    mbist_cfg=cfg.get("mbist")
    if mbist_cfg and mbist_cfg.get("enabled",True):
        memories=load_memory_specs(_resolve(base,mbist_cfg["memories"]))
        plan=march_c_minus_plan(memories); data=plan.to_dict()
        out=_resolve(base,mbist_cfg.get("report",build_dir/"dft/mbist.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        if mbist_cfg.get("verilog_dir"):
            vdir=_resolve(base,mbist_cfg["verilog_dir"]); vdir.mkdir(parents=True,exist_ok=True)
            data["verilog_outputs"]=[str(write_mbist_controller_skeleton(mem,vdir/f"openeda_mbist_{mem.name}.sv")) for mem in memories]
        _stage_success(report,"mbist",{"backend":"openeda-mbist","success":True,**data,"report":str(out)},required=mbist_cfg.get("required",False))


    formal_cfg = cfg.get("formal")
    if formal_cfg and formal_cfg.get("enabled", True):
        formal_sources = formal_cfg.get("sources") or [str(x) for x in sources]
        if not formal_sources:
            raise ValueError("formal stage requires RTL sources")
        fc = FormalConfig(
            sources=[str(_resolve(base, x)) for x in formal_sources], top=formal_cfg.get("top", top),
            out_dir=str(_resolve(base, formal_cfg.get("out_dir", build_dir / "formal"))),
            sequence_depth=int(formal_cfg.get("depth", 20)), timeout_seconds=int(formal_cfg.get("timeout", 0)),
            include_dirs=_resolved_list(base, formal_cfg.get("include_dirs", [])), defines=dict(formal_cfg.get("defines", {})),
            set_assumes=bool(formal_cfg.get("set_assumes", True)), induction=bool(formal_cfg.get("induction", False)),
            induction_maxsteps=int(formal_cfg["maxsteps"]) if formal_cfg.get("maxsteps") is not None else None,
        )
        stage = run_formal(fc, dry_run=bool(formal_cfg.get("dry_run", False)))
        _stage_success(report, "formal", stage, required=formal_cfg.get("required", True))

    equiv_cfg = cfg.get("equivalence")
    if equiv_cfg and equiv_cfg.get("enabled", True):
        revised = equiv_cfg.get("revised") or (synth_result and synth_result.get("outputs", {}).get("verilog"))
        if not revised: raise ValueError("equivalence requires 'revised' netlist or synthesis output")
        golden = equiv_cfg.get("golden") or (str(sources[0]) if len(sources) == 1 else None)
        if not golden: raise ValueError("equivalence requires 'golden' when multiple RTL sources are used")
        stage = run_equivalence(str(_resolve(base, golden)), str(_resolve(base, revised)), equiv_cfg.get("top", top),
                                out_dir=str(_resolve(base, equiv_cfg.get("out_dir", build_dir / "equiv"))),
                                dry_run=bool(equiv_cfg.get("dry_run", False)))
        _stage_success(report, "equivalence", stage, required=equiv_cfg.get("required", True))

    sta_cfg = cfg.get("sta")
    if sta_cfg and sta_cfg.get("enabled", True):
        sta_report = _run_builtin_sta(base, sta_cfg)
        report["sta"] = sta_report
        _stage_success(report, "internal_sta", {"success": sta_report["met_timing"], "backend":"openeda", **sta_report}, required=sta_cfg.get("required", True))


    coverage_cfg = cfg.get("constraint_coverage")
    if coverage_cfg and coverage_cfg.get("enabled", True):
        source = coverage_cfg.get("netlist") or (sta_cfg and sta_cfg.get("netlist")) or (synth_result and synth_result.get("outputs", {}).get("yosys_json"))
        lib = coverage_cfg.get("library") or (sta_cfg and sta_cfg.get("library")) or (pdk.liberties[0] if pdk and pdk.liberties else None)
        sdc_file = coverage_cfg.get("sdc") or (sta_cfg and sta_cfg.get("sdc"))
        if not source or not lib or not sdc_file:
            raise ValueError("constraint_coverage requires netlist, timing library and SDC")
        paths=[_resolve(base,source),_resolve(base,lib),_resolve(base,sdc_file)]
        missing=[str(x) for x in paths if not x.exists()]
        if missing:
            stage={"backend":"openeda-constraint-coverage","success":False,"skipped":True,"reason":"constraint coverage input(s) are not materialized","missing":missing}
        else:
            nl=_load_sta_netlist(paths[0],top=coverage_cfg.get("top",top))
            timing_lib=TimingLibrary.from_liberty(paths[1]) if paths[1].suffix.lower()==".lib" else TimingLibrary.from_json(paths[1])
            data=analyze_constraint_coverage(nl,timing_lib,parse_sdc(paths[2])).to_dict()
            out=_resolve(base,coverage_cfg.get("report",build_dir/"constraints/coverage.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-constraint-coverage","success":data["ready"],**data,"report":str(out)}
        _stage_success(report,"constraint_coverage",stage,required=coverage_cfg.get("required",True))

    exception_cfg = cfg.get("exception_analysis")
    if exception_cfg and exception_cfg.get("enabled", True):
        source = exception_cfg.get("netlist") or (sta_cfg and sta_cfg.get("netlist")) or (synth_result and synth_result.get("outputs", {}).get("yosys_json"))
        lib = exception_cfg.get("library") or (sta_cfg and sta_cfg.get("library")) or (pdk.liberties[0] if pdk and pdk.liberties else None)
        sdc_file = exception_cfg.get("sdc") or (sta_cfg and sta_cfg.get("sdc"))
        if not source or not lib or not sdc_file:
            raise ValueError("exception_analysis requires netlist, timing library and SDC")
        paths=[_resolve(base,source),_resolve(base,lib),_resolve(base,sdc_file)]
        missing=[str(x) for x in paths if not x.exists()]
        if missing:
            stage={"backend":"openeda-exception-analysis","success":False,"skipped":True,"reason":"exception-analysis input(s) are not materialized","missing":missing}
        else:
            nl=_load_sta_netlist(paths[0],top=exception_cfg.get("top",top))
            timing_lib=TimingLibrary.from_liberty(paths[1]) if paths[1].suffix.lower()==".lib" else TimingLibrary.from_json(paths[1])
            data=analyze_timing_exceptions(nl,timing_lib,parse_sdc(paths[2]),broad_fraction=float(exception_cfg.get("broad_fraction",0.25))).to_dict()
            out=_resolve(base,exception_cfg.get("report",build_dir/"constraints/exceptions.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-exception-analysis","success":data["ready"],**data,"report":str(out)}
        _stage_success(report,"exception_analysis",stage,required=exception_cfg.get("required",True))


    design_check_cfg = cfg.get("design_check")
    if design_check_cfg and design_check_cfg.get("enabled", True):
        source=design_check_cfg.get("netlist") or (sta_cfg and sta_cfg.get("netlist")) or (synth_result and synth_result.get("outputs",{}).get("yosys_json"))
        if not source: raise ValueError("design_check requires a logical netlist")
        source_path=_resolve(base,source)
        optional={k:_resolve(base,v) for k,v in {
            "lib":design_check_cfg.get("library"),
            "lef":design_check_cfg.get("lef"),
            "def":design_check_cfg.get("def"),
            "spef":design_check_cfg.get("spef"),
            "sdc":design_check_cfg.get("sdc"),
        }.items() if v}
        missing=[str(source_path)] if not source_path.exists() else []
        missing += [str(v) for v in optional.values() if not v.exists()]
        if missing:
            stage={"backend":"openeda-design-check","success":False,"skipped":True,"reason":"design-check input(s) are not materialized","missing":missing}
        else:
            nl=_load_sta_netlist(source_path,top=design_check_cfg.get("top",top))
            lib_path=optional.get("lib"); timing_lib=(TimingLibrary.from_liberty(lib_path) if lib_path and lib_path.suffix.lower()==".lib" else TimingLibrary.from_json(lib_path)) if lib_path else None
            data=analyze_design_consistency(
                nl,library=timing_lib,lef=parse_lef(optional["lef"]) if "lef" in optional else None,
                deffile=parse_def(optional["def"]) if "def" in optional else None,
                spef=SPEFParasitics.from_file(optional["spef"]) if "spef" in optional else None,
                constraints=parse_sdc(optional["sdc"]) if "sdc" in optional else None,
            ).to_dict()
            out=_resolve(base,design_check_cfg.get("report",build_dir/"design_check.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-design-check","success":data["ready"],**data,"report":str(out)}
        _stage_success(report,"design_check",stage,required=design_check_cfg.get("required",True))

    correlation_cfg=cfg.get("timing_correlation")
    if correlation_cfg and correlation_cfg.get("enabled",True):
        if not correlation_cfg.get("reference"): raise ValueError("timing_correlation requires reference report")
        ref_path=_resolve(base,correlation_cfg["reference"])
        cand_path=_resolve(base,correlation_cfg["candidate"]) if correlation_cfg.get("candidate") else None
        if not ref_path.exists() or (cand_path is not None and not cand_path.exists()):
            missing=[str(x) for x in (ref_path,cand_path) if x is not None and not x.exists()]
            stage={"backend":"openeda-correlation","success":False,"skipped":True,"reason":"timing correlation report(s) are not materialized","missing":missing}
        else:
            reference=json.loads(ref_path.read_text(encoding="utf-8"))
            candidate=json.loads(cand_path.read_text(encoding="utf-8")) if cand_path else report.get("sta",{})
            data=correlate_timing(candidate,reference,slack_tolerance_ns=float(correlation_cfg.get("slack_tolerance_ns",0.02)),path_tolerance_ns=float(correlation_cfg.get("path_tolerance_ns",0.02)))
            out=_resolve(base,correlation_cfg.get("report",build_dir/"correlation/timing.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-correlation","success":data["status"] in {"PASS","WARNING"},**data,"report":str(out)}
        _stage_success(report,"timing_correlation",stage,required=correlation_cfg.get("required",True))


    scenarios_cfg=cfg.get("scenarios")
    if scenarios_cfg and scenarios_cfg.get("enabled",True):
        if not scenarios_cfg.get("config"):
            raise ValueError("scenarios stage requires config")
        scenario_path=_resolve(base,scenarios_cfg["config"])
        if not scenario_path.exists():
            stage={"backend":"openeda-scenarios","success":False,"skipped":True,"reason":"scenario configuration is not materialized","missing":[str(scenario_path)]}
        else:
            data=run_internal_scenarios(scenario_path)
            out=_resolve(base,scenarios_cfg.get("report",build_dir/"scenarios/results.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda-scenarios","success":data["summary"]["failed"]==0,**data,"report":str(out)}
        _stage_success(report,"scenarios",stage,required=scenarios_cfg.get("required",True))


    cdc_cfg = cfg.get("cdc")
    if cdc_cfg and cdc_cfg.get("enabled", True):
        source = cdc_cfg.get("netlist") or (dft_result and dft_result.get("outputs", {}).get("json")) or (synth_result and synth_result.get("outputs", {}).get("yosys_json"))
        lib = cdc_cfg.get("library") or (pdk.liberties[0] if pdk and pdk.liberties else None)
        sdc_file = cdc_cfg.get("sdc") or (sta_cfg and sta_cfg.get("sdc")) or (cfg.get("physical", {}) and cfg.get("physical", {}).get("sdc"))
        if not source or not lib or not sdc_file:
            raise ValueError("CDC stage requires netlist, timing library and SDC")
        source_path=_resolve(base,source); lib_path=_resolve(base,lib); sdc_path=_resolve(base,sdc_file)
        missing=[str(x) for x in (source_path,lib_path,sdc_path) if not x.exists()]
        if missing:
            _stage_success(report,"cdc",{"backend":"openeda-cdc","success":True,"skipped":True,"reason":"CDC inputs are not materialized (expected during dry-run)","missing":missing},required=False)
        else:
            nl=_load_sta_netlist(source_path,top=cdc_cfg.get("top",top))
            timing_lib=TimingLibrary.from_liberty(lib_path) if lib_path.suffix.lower()==".lib" else TimingLibrary.from_json(lib_path)
            base_cdc=analyze_cdc(nl,timing_lib,parse_sdc(sdc_path),include_async_inputs=bool(cdc_cfg.get("include_async_inputs",True)))
            waiver_path=_resolve(base,cdc_cfg["waivers"]) if cdc_cfg.get("waivers") else None
            waiver_rows=load_cdc_waivers(waiver_path) if waiver_path else []
            cdc_report=apply_cdc_waivers(base_cdc,netlist=nl,waivers=waiver_rows,reconvergence=bool(cdc_cfg.get("reconvergence",False))) if (waiver_rows or cdc_cfg.get("reconvergence",False)) else base_cdc.to_dict()
            out=_resolve(base,cdc_cfg.get("report",build_dir/"cdc/cdc.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(cdc_report,indent=2)+"\n",encoding="utf-8")
            _stage_success(report,"cdc",{"backend":"openeda-cdc","success":cdc_report["ready"],**cdc_report,"report":str(out)},required=cdc_cfg.get("required",True))

    dse_cfg = cfg.get("dse")
    if dse_cfg and dse_cfg.get("enabled", True):
        dse_dir=_resolve(base,dse_cfg.get("out_dir",build_dir/"dse")); dse_dir.mkdir(parents=True,exist_ok=True)
        stage={"backend":"openeda-dse","success":True}
        if dse_cfg.get("generate",True):
            points=generate_floorplan_points(utilizations=dse_cfg.get("utilizations",[0.45,0.55,0.65]),aspect_ratios=dse_cfg.get("aspect_ratios",[0.8,1.0,1.2]),densities=dse_cfg.get("densities",[0.55,0.65]),clock_periods=dse_cfg.get("clock_periods",[10.0]),limit=dse_cfg.get("limit"))
            manifest=write_dse_manifest(points,dse_dir/"manifest.json"); stage.update({"points":len(points),"manifest":str(manifest)})
        if dse_cfg.get("results"):
            raw=json.loads(_resolve(base,dse_cfg["results"]).read_text(encoding="utf-8")); rows=raw.get("results",raw) if isinstance(raw,dict) else raw
            ranking=rank_dse_results(rows,timing_target=float(dse_cfg.get("timing_target",0.0)),weights=dse_cfg.get("weights"))
            ranking_path=dse_dir/"ranking.json"; ranking_path.write_text(json.dumps(ranking,indent=2)+"\n",encoding="utf-8"); stage.update({"ranking":str(ranking_path),"best":ranking.get("best")})
            pareto_cfg=dse_cfg.get("pareto",{})
            if pareto_cfg.get("enabled",False):
                pareto=pareto_front(rows,objectives=pareto_cfg.get("objectives"),constraints=pareto_cfg.get("constraints"))
                pareto_path=dse_dir/"pareto.json"; pareto_path.write_text(json.dumps(pareto,indent=2)+"\n",encoding="utf-8")
                stage.update({"pareto":str(pareto_path),"pareto_optimal":pareto["summary"]["pareto_optimal"]})
        _stage_success(report,"dse",stage,required=False)

    physical_cfg = cfg.get("physical")
    physical_result = None
    if physical_cfg and physical_cfg.get("enabled", True):
        if not top: raise ValueError("physical design requires project 'top'")
        netlist = physical_cfg.get("netlist") or (dft_result and dft_result.get("outputs", {}).get("verilog")) or (synth_result and synth_result.get("outputs", {}).get("verilog"))
        if not netlist: raise ValueError("physical design requires 'netlist' or synthesis output")
        lefs = physical_cfg.get("lefs") or (pdk.lefs if pdk else [])
        libs = physical_cfg.get("liberties") or (pdk.liberties if pdk else [])
        site = physical_cfg.get("site") or (pdk.site if pdk else None)
        sdc = physical_cfg.get("sdc")
        if not lefs or not libs or not site or not sdc:
            raise ValueError("physical design requires LEF(s), Liberty file(s), site, and SDC (directly or through PDK manifest)")
        layers = (pdk.layers if pdk else {}) | dict(physical_cfg.get("layers", {}))
        antenna_cfg = physical_cfg.get("antenna", {})
        ir_cfg = physical_cfg.get("ir_drop", {})
        power_analysis_cfg = physical_cfg.get("power_analysis", {})
        macro_cfg = physical_cfg.get("macro_placement", {})
        openroad_dft_cfg = physical_cfg.get("dft", {})
        pc = PhysicalConfig(
            top=top, netlist=str(_resolve(base, netlist)), sdc=str(_resolve(base, sdc)),
            lefs=[str(_resolve(base, x)) for x in lefs], liberties=[str(_resolve(base, x)) for x in libs], site=site,
            out_dir=str(_resolve(base, physical_cfg.get("out_dir", build_dir / "pnr"))),
            utilization=float(physical_cfg.get("utilization", 60.0)), aspect_ratio=float(physical_cfg.get("aspect_ratio", 1.0)),
            core_space=float(physical_cfg.get("core_space", 2.0)), density=float(physical_cfg.get("density", 0.65)),
            die_area=physical_cfg.get("die_area"), core_area=physical_cfg.get("core_area"),
            signal_wire_rc_layer=layers.get("signal_rc"), clock_wire_rc_layer=layers.get("clock_rc"),
            min_routing_layer=layers.get("min_routing"), max_routing_layer=layers.get("max_routing"),
            horizontal_pin_layer=layers.get("horizontal_pin"), vertical_pin_layer=layers.get("vertical_pin"),
            clock_buffers=physical_cfg.get("clock_buffers", pdk.clock_buffers if pdk else []),
            root_clock_buffer=physical_cfg.get("root_clock_buffer", pdk.root_clock_buffer if pdk else None),
            timing_driven=bool(physical_cfg.get("timing_driven", True)), routability_driven=bool(physical_cfg.get("routability_driven", True)),
            rcx_rules=str(_resolve(base, physical_cfg.get("rcx_rules"))) if physical_cfg.get("rcx_rules") else (pdk.rcx_rules if pdk else None),
            pdn_tcl=str(_resolve(base, physical_cfg.get("pdn_tcl"))) if physical_cfg.get("pdn_tcl") else (pdk.pdn_tcl if pdk else None),
            power_net=physical_cfg.get("power_net", pdk.power_net if pdk else None),
            ground_net=physical_cfg.get("ground_net", pdk.ground_net if pdk else None),
            power_pin_patterns=physical_cfg.get("power_pin_patterns", pdk.power_pin_patterns if pdk else []),
            ground_pin_patterns=physical_cfg.get("ground_pin_patterns", pdk.ground_pin_patterns if pdk else []),
            tap_cell=physical_cfg.get("tap_cell", pdk.tap_cell if pdk else None),
            endcap_cell=physical_cfg.get("endcap_cell", pdk.endcap_cell if pdk else None),
            tap_distance=float(physical_cfg.get("tap_distance", 14.0)),
            filler_cells=physical_cfg.get("filler_cells", pdk.filler_cells if pdk else []),
            density_fill_rules=str(_resolve(base, physical_cfg.get("density_fill_rules"))) if physical_cfg.get("density_fill_rules") else (pdk.density_fill_rules if pdk else None),
            antenna_repair=bool(antenna_cfg.get("enabled", physical_cfg.get("antenna_repair", False))),
            antenna_diode_cell=antenna_cfg.get("diode_cell", pdk.antenna_diode_cell if pdk else None),
            antenna_iterations=int(antenna_cfg.get("iterations", 2)),
            antenna_ratio_margin=int(antenna_cfg.get("ratio_margin", 10)),
            ir_drop_enabled=bool(ir_cfg.get("enabled", False)),
            ir_drop_net=ir_cfg.get("net", pdk.power_net if pdk else None),
            ir_drop_voltage=float(ir_cfg["voltage"]) if ir_cfg.get("voltage") is not None else (pdk.voltage if pdk else None),
            ir_drop_corner=ir_cfg.get("corner"),
            ir_drop_source_type=ir_cfg.get("source_type", "FULL"),
            ir_drop_vsrc=str(_resolve(base, ir_cfg["vsrc"])) if ir_cfg.get("vsrc") else None,
            ir_drop_em=bool(ir_cfg.get("enable_em", False)),
            power_report_enabled=bool(power_analysis_cfg.get("enabled", False)),
            power_vcd=str(_resolve(base, power_analysis_cfg["vcd"])) if power_analysis_cfg.get("vcd") else None,
            power_saif=str(_resolve(base, power_analysis_cfg["saif"])) if power_analysis_cfg.get("saif") else None,
            power_input_activity=float(power_analysis_cfg["input_activity"]) if power_analysis_cfg.get("input_activity") is not None else None,
            power_input_duty=float(power_analysis_cfg["input_duty"]) if power_analysis_cfg.get("input_duty") is not None else None,
            macro_placer_enabled=bool(macro_cfg.get("enabled", False)),
            macro_target_util=float(macro_cfg.get("target_util", 0.25)),
            macro_base_halo=[float(x) for x in macro_cfg.get("base_halo", [])] or None,
            macro_guidance={str(k): [float(x) for x in v] for k,v in macro_cfg.get("guidance", {}).items()},
            macro_placements=list(macro_cfg.get("manual", [])),
            placement_blockages=list(physical_cfg.get("placement_blockages", [])),
            block_macro_channels=bool(macro_cfg.get("block_channels", False)),
            dft_enabled=bool(openroad_dft_cfg.get("enabled", False)),
            dft_max_length=int(openroad_dft_cfg["max_length"]) if openroad_dft_cfg.get("max_length") is not None else None,
            dft_max_chains=int(openroad_dft_cfg["max_chains"]) if openroad_dft_cfg.get("max_chains") is not None else None,
            dft_clock_mixing=openroad_dft_cfg.get("clock_mixing", "no_mix"),
            dft_scan_enable_pattern=openroad_dft_cfg.get("scan_enable_name_pattern"),
            dft_scan_in_pattern=openroad_dft_cfg.get("scan_in_name_pattern"),
            dft_scan_out_pattern=openroad_dft_cfg.get("scan_out_name_pattern"),
            ssta_mode=physical_cfg.get("statistical_timing",{}).get("mode","scalar"),
            ssta_quantile=float(physical_cfg.get("statistical_timing",{}).get("quantile",3.0)),
        )
        physical_result = run_physical_design(pc, dry_run=bool(physical_cfg.get("dry_run", False)))
        if not physical_result.get("dry_run") and physical_result.get("success"):
            physical_result["metrics"] = collect_physical_metrics(physical_result.get("outputs", {}), supply_voltage=pc.ir_drop_voltage or (pdk.voltage if pdk else None))
        _stage_success(report, "physical_design", physical_result, required=physical_cfg.get("required", True))


    external_sta_cfg = cfg.get("external_sta")
    if external_sta_cfg and external_sta_cfg.get("enabled", True):
        ex=dict(external_sta_cfg)
        ex_netlist=ex.get("netlist") or (physical_result and physical_result.get("outputs",{}).get("verilog")) or (dft_result and dft_result.get("outputs",{}).get("verilog")) or (synth_result and synth_result.get("outputs",{}).get("verilog"))
        ex_sdc=ex.get("sdc") or (physical_cfg and physical_cfg.get("sdc"))
        ex_libs=ex.get("liberties") or (pdk.liberties if pdk else [])
        ex_spef=ex.get("spef") or (physical_result and (physical_result.get("outputs",{}).get("spef") or physical_result.get("outputs",{}).get("estimated_spef")))
        if not ex_netlist or not ex_sdc or not ex_libs:
            raise ValueError("external_sta requires netlist, SDC, and at least one Liberty file")
        dry=bool(ex.get("dry_run", False))
        resolved_netlist=str(_resolve(base,ex_netlist)); resolved_sdc=str(_resolve(base,ex_sdc))
        resolved_libs=[str(_resolve(base,x)) for x in ex_libs]
        resolved_spef=str(_resolve(base,ex_spef)) if ex_spef else None
        required_inputs=[resolved_netlist,resolved_sdc,*resolved_libs] + ([resolved_spef] if resolved_spef else [])
        missing=[x for x in required_inputs if not Path(x).exists()]
        if missing and not dry:
            stage={"backend":"opensta","success":True,"skipped":True,"reason":"external OpenSTA inputs are not materialized (expected when an upstream backend was dry-run)","missing":missing}
            _stage_success(report,"external_sta",stage,required=False)
        else:
            oc=OpenSTAConfig(
                top=ex.get("top",top),netlist=resolved_netlist,sdc=resolved_sdc,liberties=resolved_libs,
                out_dir=str(_resolve(base,ex.get("out_dir",build_dir / "opensta"))),spef=resolved_spef,
                ssta_mode=ex.get("ssta_mode",ex.get("statistical_timing",{}).get("mode","scalar")),
                ssta_quantile=float(ex.get("ssta_quantile",ex.get("statistical_timing",{}).get("quantile",3.0))),
                power_vcd=str(_resolve(base,ex["power_vcd"])) if ex.get("power_vcd") else None,
                power_saif=str(_resolve(base,ex["power_saif"])) if ex.get("power_saif") else None,
                power_report=bool(ex.get("power_report",False)),max_paths=int(ex.get("max_paths",10)),
                extra_tcl=list(ex.get("extra_tcl",[])),
            )
            stage=run_opensta(oc,dry_run=dry)
            _stage_success(report,"external_sta",stage,required=ex.get("required",True))


    post_sta_cfg = cfg.get("post_route_sta")
    if post_sta_cfg and post_sta_cfg.get("enabled", True):
        auto = dict(post_sta_cfg)
        auto.setdefault("top", top)
        if "netlist" not in auto and synth_result:
            auto["netlist"] = synth_result.get("outputs", {}).get("yosys_json")
        if "library" not in auto and not auto.get("corners") and pdk and pdk.liberties:
            auto["library"] = pdk.liberties[0]
        if "sdc" not in auto and physical_cfg and physical_cfg.get("sdc"):
            auto["sdc"] = str(_resolve(base, physical_cfg["sdc"]))
        if "spef" not in auto and physical_result:
            auto["spef"] = physical_result.get("outputs", {}).get("spef") or physical_result.get("outputs", {}).get("estimated_spef")
        required_paths=[auto.get("netlist"),auto.get("sdc"),auto.get("spef")]
        if not auto.get("corners"):
            required_paths.append(auto.get("library"))
        missing=[str(x) for x in required_paths if not x or not _resolve(base,x).exists()]
        if missing:
            stage={"backend":"openeda","success":True,"skipped":True,"reason":"post-route STA inputs are not materialized (expected during dry-run)","missing":missing}
            _stage_success(report,"post_route_sta",stage,required=False)
        else:
            post_report=_run_builtin_sta(base,auto)
            report["post_route_sta"]=post_report
            _stage_success(report,"post_route_sta",{"backend":"openeda","success":post_report["met_timing"],**post_report},required=post_sta_cfg.get("required",True))


    eco_cfg = cfg.get("eco")
    if eco_cfg and eco_cfg.get("enabled", True):
        plan=plan_eco(
            report, setup_target=float(eco_cfg.get("setup_target",0.0)), hold_target=float(eco_cfg.get("hold_target",0.0)),
            max_utilization=float(eco_cfg.get("max_utilization",0.85)), recover_power=float(eco_cfg.get("recover_power_percent",0.0)),
            source=str(cfg_path),
        )
        eco_dir=_resolve(base,eco_cfg.get("out_dir",build_dir/"eco")); eco_dir.mkdir(parents=True,exist_ok=True)
        eco_json=eco_dir/"eco_plan.json"; eco_tcl=eco_dir/"eco.tcl"
        data=plan.to_dict(); eco_json.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        eco_tcl.write_text(build_openroad_eco_script(plan,write_prefix=eco_cfg.get("write_prefix")),encoding="utf-8")
        _stage_success(report,"eco_plan",{"backend":"openeda-eco","success":True,**data,"report":str(eco_json),"tcl":str(eco_tcl)},required=False)

    eco_iter_cfg=cfg.get("eco_iterative")
    if eco_iter_cfg and eco_iter_cfg.get("enabled",True):
        candidate_paths=[_resolve(base,x) for x in eco_iter_cfg.get("candidate_reports",[])]
        candidates=load_reports(candidate_paths) if candidate_paths else []
        iter_result=optimize_eco_candidates(report,candidates,setup_target=float(eco_iter_cfg.get("setup_target",0.0)),hold_target=float(eco_iter_cfg.get("hold_target",0.0)),max_iterations=int(eco_iter_cfg.get("max_iterations",10)),min_improvement=float(eco_iter_cfg.get("min_improvement",1e-9)),power_weight=float(eco_iter_cfg.get("power_weight",0.0)),congestion_weight=float(eco_iter_cfg.get("congestion_weight",1.0)),drc_weight=float(eco_iter_cfg.get("drc_weight",100.0)))
        iter_out=_resolve(base,eco_iter_cfg.get("report",build_dir/"eco/iterations.json")); iter_out.parent.mkdir(parents=True,exist_ok=True); iter_out.write_text(json.dumps(iter_result,indent=2)+"\n",encoding="utf-8")
        _stage_success(report,"eco_iterative",{"backend":"openeda-eco","success":True,**iter_result,"report":str(iter_out)},required=False)


    streamout_result = None
    stream_cfg = cfg.get("streamout")
    if stream_cfg and stream_cfg.get("enabled", True):
        def_file = stream_cfg.get("def") or (physical_result and physical_result.get("outputs", {}).get("def"))
        if not def_file: raise ValueError("streamout requires DEF or physical-design output")
        lefs = stream_cfg.get("lefs") or (pdk.lefs if pdk else [])
        if not lefs: raise ValueError("streamout requires LEF files")
        macro_layouts = stream_cfg.get("macro_layouts") or (pdk.macro_layouts if pdk else [])
        output = str(_resolve(base, stream_cfg.get("output", build_dir / "streamout/final.gds")))
        stage = run_streamout(StreamoutConfig(def_file=str(_resolve(base, def_file)), lefs=[str(_resolve(base, x)) for x in lefs], output=output, macro_layouts=[str(_resolve(base, x)) for x in macro_layouts], out_dir=str(_resolve(base, stream_cfg.get("out_dir", build_dir / "streamout")))), dry_run=bool(stream_cfg.get("dry_run", False)))
        streamout_result = stage
        _stage_success(report, "streamout", stage, required=stream_cfg.get("required", True))

    power_cfg = cfg.get("power")
    if power_cfg and power_cfg.get("enabled", True):
        freq = float(power_cfg["frequency_hz"])
        activity = float(power_cfg.get("activity_factor", 0.1))
        activity_report = None
        if power_cfg.get("vcd") and power_cfg.get("saif"):
            raise ValueError("power stage accepts either VCD or SAIF, not both")
        if power_cfg.get("vcd"):
            activity_report = parse_vcd_activity(_resolve(base, power_cfg["vcd"]), clock_frequency_hz=freq)
        elif power_cfg.get("saif"):
            activity_report = parse_saif_activity(_resolve(base, power_cfg["saif"]), clock_frequency_hz=freq)
        if activity_report is not None and power_cfg.get("use_activity_file", power_cfg.get("use_vcd_activity", True)) and activity_report.average_activity_factor > 0:
            activity = activity_report.average_activity_factor

        hier_cfg=power_cfg.get("hierarchical")
        derived_map=None
        cap_map={}
        static_map={}
        if hier_cfg and hier_cfg.get("enabled",True):
            if not power_cfg.get("saif"):
                raise ValueError("hierarchical power requires SAIF activity")
            cap_map=dict(hier_cfg.get("capacitance_by_scope_f",{}))
            if hier_cfg.get("capacitance_map"):
                raw=json.loads(_resolve(base,hier_cfg["capacitance_map"]).read_text(encoding="utf-8")); cap_map=raw.get("capacitance_by_scope_f",raw)
            static_map=dict(hier_cfg.get("static_power_by_scope_w",{}))
            derive_cfg=hier_cfg.get("derive_capacitance")
            if derive_cfg:
                dc={} if derive_cfg is True else dict(derive_cfg)
                net_source=dc.get("netlist") or (sta_cfg and sta_cfg.get("netlist")) or (synth_result and synth_result.get("outputs",{}).get("yosys_json"))
                lib_source=dc.get("liberty") or (sta_cfg and (sta_cfg.get("lib") or sta_cfg.get("library"))) or (pdk.liberties[0] if pdk and pdk.liberties else None)
                spef_source=dc.get("spef") or (physical_result and physical_result.get("outputs",{}).get("spef"))
                if not net_source or not lib_source:
                    raise ValueError("hierarchical derive_capacitance requires a netlist and Liberty source")
                net_path=_resolve(base,net_source); lib_path=_resolve(base,lib_source)
                if net_path.exists() and lib_path.exists():
                    nl=_load_sta_netlist(net_path,top=dc.get("top",top))
                    lib=TimingLibrary.from_liberty(lib_path) if lib_path.suffix.lower()==".lib" else TimingLibrary.from_json(lib_path)
                    spef_obj=SPEFParasitics.from_file(_resolve(base,spef_source)) if spef_source and _resolve(base,spef_source).exists() else None
                    derived_map=derive_hierarchical_capacitance(
                        nl,lib,spef=spef_obj,hierarchy_separator=str(dc.get("separator","/")),root_scope=dc.get("root_scope"),
                    )
                    if not cap_map: cap_map=dict(derived_map["capacitance_by_scope_f"])
                    if not static_map: static_map=dict(derived_map["static_power_by_scope_w"])
                else:
                    derived_map={"skipped":True,"reason":"netlist/Liberty not materialized (expected during dry-run)","netlist":str(net_path),"liberty":str(lib_path)}

        effective_cap=power_cfg.get("effective_capacitance_f")
        if effective_cap is None and derived_map and not derived_map.get("skipped"):
            effective_cap=derived_map["totals"]["effective_capacitance_f"]
        if effective_cap is None:
            raise ValueError("power stage requires effective_capacitance_f or hierarchical.derive_capacitance")
        static_power=float(power_cfg.get("static_power_w",0.0))
        if "static_power_w" not in power_cfg and derived_map and not derived_map.get("skipped"):
            static_power=float(derived_map["totals"]["library_leakage_power_w"])
        estimate = estimate_dynamic_power(voltage=float(power_cfg["voltage"]), frequency_hz=freq,
                                          effective_capacitance_f=float(effective_cap),
                                          activity_factor=activity, static_power_w=static_power)
        stage = {"success":True,"backend":"openeda-activity-model","estimate":estimate.to_dict(),"activity":activity_report.to_dict() if activity_report else None}
        if derived_map is not None:
            stage["derived_capacitance"]=derived_map
        if hier_cfg and hier_cfg.get("enabled",True) and cap_map:
            stage["hierarchical"]=estimate_hierarchical_power(
                activity_report,voltage=float(power_cfg["voltage"]),frequency_hz=freq,
                capacitance_by_scope_f={str(k):float(v) for k,v in cap_map.items()},
                static_power_by_scope_w={str(k):float(v) for k,v in static_map.items()},
                default_activity_factor=float(hier_cfg.get("default_activity_factor",0.1)),
            )
        _stage_success(report, "power", stage)

    pdn_cfg=cfg.get("pdn_screen")
    if pdn_cfg and pdn_cfg.get("enabled",True):
        data=analyze_power_grid(load_power_grid_spec(_resolve(base,pdn_cfg["spec"])))
        success=True
        if pdn_cfg.get("max_drop_percent") is not None and data["estimated_drop_percent"] > float(pdn_cfg["max_drop_percent"]): success=False
        if pdn_cfg.get("require_connectivity",False) and not data["connectivity_ok"]: success=False
        _stage_success(report,"pdn_screen",{"backend":"openeda-analytical","success":success,**data},required=bool(pdn_cfg.get("required",False)))

    em_cfg=cfg.get("em_screen")
    if em_cfg and em_cfg.get("enabled",True):
        data=screen_em(load_em_nets(_resolve(base,em_cfg["file"])))
        success=data["passed"] or not em_cfg.get("fail_on_violation",False)
        _stage_success(report,"em_screen",{"backend":"openeda-analytical","success":success,**data},required=bool(em_cfg.get("required",False)))

    signoff = cfg.get("signoff", {})
    if signoff.get("drc", {}).get("enabled"):
        dc = signoff["drc"]
        layout = dc.get("layout") or (streamout_result and streamout_result.get("output"))
        deck = dc.get("deck") or (pdk.drc_deck if pdk else None)
        if not layout or not deck: raise ValueError("DRC requires layout/streamout output and deck")
        stage = run_klayout_drc(str(_resolve(base, layout)), str(_resolve(base, deck)), report=str(_resolve(base, dc.get("report", build_dir / "signoff/drc.lyrdb"))), variables=dc.get("variables"), dry_run=bool(dc.get("dry_run", False)))
        _stage_success(report, "drc", stage, required=dc.get("required", True))
    if signoff.get("lvs", {}).get("enabled"):
        lc = signoff["lvs"]
        setup = lc.get("setup") or (pdk.lvs_setup if pdk else None)
        if not setup: raise ValueError("LVS requires Netgen setup")
        layout_netlist = lc.get("layout_netlist")
        if not layout_netlist:
            layout = lc.get("layout") or (streamout_result and streamout_result.get("output"))
            magic_rc = lc.get("magic_rcfile") or (pdk.magic_rcfile if pdk else None)
            if not layout or not magic_rc:
                raise ValueError("LVS requires layout_netlist, or layout/streamout plus Magic rcfile")
            extract_out = str(_resolve(base, lc.get("extracted_netlist", build_dir / "signoff/layout.spice")))
            extract_stage = run_magic_extract_spice(str(_resolve(base, layout)), str(_resolve(base, magic_rc)), top=lc.get("top", top), output=extract_out, out_dir=str(_resolve(base, lc.get("extract_out_dir", build_dir / "signoff/magic"))), dry_run=bool(lc.get("dry_run", False)))
            _stage_success(report, "lvs_extract", extract_stage, required=lc.get("required", True))
            layout_netlist = extract_stage["output"]
        schematic = lc.get("schematic_netlist") or (physical_result and physical_result.get("outputs", {}).get("verilog")) or (synth_result and synth_result.get("outputs", {}).get("verilog"))
        if not schematic: raise ValueError("LVS requires schematic_netlist or synthesis/physical netlist output")
        stage = run_netgen_lvs(str(_resolve(base, layout_netlist)), str(_resolve(base, schematic)), str(_resolve(base, setup)), top=lc.get("top", top), report=str(_resolve(base, lc.get("report", build_dir / "signoff/lvs.out"))), dry_run=bool(lc.get("dry_run", False)))
        _stage_success(report, "lvs", stage, required=lc.get("required", True))

    quality_cfg = cfg.get("quality_gates")
    if quality_cfg:
        quality = evaluate_quality_gates(report, quality_cfg)
        _stage_success(report, "quality_gates", {"backend":"openeda", **quality}, required=True)

    pa_cfg=cfg.get("physical_analytics")
    if pa_cfg and pa_cfg.get("enabled",True):
        def_file=pa_cfg.get("def") or (physical_result and physical_result.get("outputs",{}).get("def"))
        lef_file=pa_cfg.get("lef") or (pdk.lefs[0] if pdk and pdk.lefs else None)
        if not def_file or not _resolve(base,def_file).exists():
            stage={"backend":"openeda","success":True,"skipped":True,"reason":"DEF not materialized (expected during dry-run)","analytical":True}
        else:
            data=analyze_physical(_resolve(base,def_file),_resolve(base,lef_file) if lef_file else None,grid_x=int(pa_cfg.get("grid_x",10)),grid_y=int(pa_cfg.get("grid_y",10)))
            out=_resolve(base,pa_cfg.get("report",build_dir/"physical_analytics.json")); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
            stage={"backend":"openeda","success":True,"analytical":True,"report":str(out),**data}
        _stage_success(report,"physical_analytics",stage,required=False)

    plugin_cfg=cfg.get("plugins")
    if plugin_cfg:
        plugin_report=run_plugin_pipeline(project_dir=base,build_dir=build_dir,report=report,config=plugin_cfg)
        for stage_id, stage in plugin_report.get("stages",{}).items():
            _stage_success(report,f"plugin:{stage_id}",stage,required=False)
        report["plugins"]={k:v for k,v in plugin_report.items() if k != "stages"}
        if not plugin_report.get("success",True):
            report["success"]=False

    report["qor"] = summarize_qor(report)

    run_db_cfg=cfg.get("run_database")
    if run_db_cfg:
        rdc={"path":run_db_cfg} if isinstance(run_db_cfg,str) else dict(run_db_cfg)
        db_path=_resolve(base,rdc.get("path",build_dir/"runs.sqlite"))
        regression=None
        baseline_id=rdc.get("baseline_id")
        if baseline_id is not None:
            baseline=get_run(db_path,int(baseline_id))
            comparison={"comparison":compare_qor(report["qor"],baseline["qor"])}
            regression=evaluate_regression(comparison,rdc.get("regression",{})) if rdc.get("regression") else None
            if regression is not None and not regression["passed"] and rdc.get("fail_on_regression",False): report["success"]=False
            report["regression"]={"baseline_id":int(baseline_id),**comparison,"gates":regression}
        recorded=record_run(db_path,report,label=rdc.get("label"))
        _stage_success(report,"run_database",{"backend":"openeda-sqlite","success":True,"database":str(db_path),"run_id":recorded["id"],"regression":regression},required=False)
        report["qor"] = summarize_qor(report)

    report_path = cfg.get("report")
    if report_path:
        rp = _resolve(base, report_path); rp.parent.mkdir(parents=True, exist_ok=True)
        report["report_path"] = str(rp); rp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    html_path = cfg.get("html_report")
    if html_path:
        hp = write_html_report(report, _resolve(base, html_path)); report["html_report"] = str(hp)
        if report_path: Path(report["report_path"]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    history_cfg=cfg.get("qor_history")
    if history_cfg:
        history_path=history_cfg if isinstance(history_cfg,str) else history_cfg.get("path")
        if history_path:
            history_resolved=_resolve(base,history_path)
            report["qor_history"]=append_qor_history(history_resolved,report,label=(history_cfg.get("label") if isinstance(history_cfg,dict) else None))
            if isinstance(history_cfg,dict) and history_cfg.get("dashboard"):
                dash_cfg=history_cfg["dashboard"] if isinstance(history_cfg["dashboard"],dict) else {}
                dash_out=_resolve(base,dash_cfg.get("output",build_dir/"qor_dashboard.html"))
                write_qor_dashboard(history_resolved,dash_out,title=dash_cfg.get("title","OpenEDA QoR Dashboard"))
                report["qor_dashboard"]=str(dash_out)
            if report_path: Path(report["report_path"]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    timing_dash_cfg=cfg.get("timing_dashboard")
    if timing_dash_cfg:
        td=timing_dash_cfg if isinstance(timing_dash_cfg,dict) else {}
        td_out=_resolve(base,td.get("output",build_dir/"timing_dashboard.html")); write_timing_dashboard(report,td_out,title=td.get("title","OpenEDA Timing Explorer")); report["timing_dashboard"]=str(td_out)
        if report_path: Path(report["report_path"]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    flow_graph_cfg=cfg.get("flow_graph")
    if flow_graph_cfg:
        fg=flow_graph_cfg if isinstance(flow_graph_cfg,dict) else {}
        fg_out=_resolve(base,fg.get("output",build_dir/"flow_graph.html")); write_flow_graph(report,fg_out,title=fg.get("title","OpenEDA Flow Graph")); report["flow_graph"]=str(fg_out)
        if report_path: Path(report["report_path"]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    finalize_run_manifest(run_manifest_path,report)
    if report_path: Path(report["report_path"]).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
