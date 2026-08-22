from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .backends import SynthesisConfig, PhysicalConfig, OpenSTAConfig, OpenROADECOConfig, run_synthesis, run_physical_design, run_opensta, run_openroad_eco, builtin_backend_registry
from .atpg import LogicLibrary, generate_stuck_at_tests, generate_transition_tests, generate_bridging_tests, generate_path_delay_tests
from .doctor import doctor_report
from .dft import insert_scan_chains, load_scan_spec
from .equivalence import run_equivalence
from .flow import run_flow
from .gf180 import discover_gf180, write_gf180_workspace
from .gds import StreamoutConfig, run_streamout
from .lint import lint_file
from .netlist import Netlist, build_connectivity_graph, from_yosys_json, write_structural_verilog
from .netlist_diff import compare_netlist_files
from .pdk import PDKManifest, validate_pdk_manifest
from .power import parse_vcd_activity, parse_saif_activity, estimate_dynamic_power, estimate_hierarchical_power, derive_hierarchical_capacitance
from .spef import SPEFParasitics
from .mmmc import TimingView, analyze_mmmc
from .metrics import collect_physical_metrics
from .sky130 import discover_sky130, write_sky130_workspace
from .reports import write_html_report, summarize_qor, compare_qor, append_qor_history, read_qor_history
from .advanced_dft import plan_scan_compression, diagnose_from_atpg_report, build_jtag_plan, tap_next_state, load_memory_specs, march_c_minus_plan, write_scan_compression_sv, write_jtag_tap_sv, write_mbist_controller_skeleton, plan_lbist, write_lbist_wrapper_sv
from .dashboard import write_qor_dashboard
from .cdc import analyze_cdc
from .cdc_advanced import load_cdc_waivers, apply_cdc_waivers
from .cdc_protocol import load_cdc_protocol_intents, analyze_cdc_protocols
from .cdc_temporal import analyze_cdc_temporal
from .eco import plan_eco, build_openroad_eco_script, load_report
from .eco_iterative import optimize_eco_candidates, load_reports
from .dse import generate_floorplan_points, write_dse_manifest, rank_dse_results, pareto_front
from .timing_dashboard import write_timing_dashboard
from .formal import FormalConfig, run_formal
from .formal_intent import generate_formal_intent_pack
from .platforms import discover_asap7, discover_ihp_sg13g2, write_orfs_workspace
from .sdc import parse_sdc, validate_sdc
from .constraint_coverage import analyze_constraint_coverage
from .design_check import analyze_design_consistency
from .correlation import correlate_timing
from .exception_analysis import analyze_timing_exceptions
from .scenarios import expand_scenarios, run_internal_scenarios
from .sta import TimingLibrary, analyze_timing, analyze_multiclock_timing, derive_def_edge_distances, derive_def_edge_distance_report, normalize_distance_map, resolve_case_analysis
from .tools import discover_tools
from .signoff import run_magic_extract_spice
from .verilog import analyze_file
from .units import convert, available_units
from .lef import parse_lef
from .def_parser import parse_def
from .physical_analytics import analyze_physical
from .run_db import record_run, list_runs, get_run, compare_runs, evaluate_regression
from .power_grid import load_power_grid_spec, analyze_power_grid, load_em_nets, screen_em
from .clock_tree import load_clock_tree_spec, analyze_clock_tree
from .ir_network import load_ir_network_spec, analyze_ir_network
from .distributed_si import parse_distributed_spef_net, simulate_crosstalk_transient
from .timing_path_visual import write_timing_path_svg
from .timing_waveform import write_timing_waveform
from .environment_profile import capture_environment_profile, write_environment_profile, load_environment_profile, compare_environment_profiles
from .repro_bundle import generate_reproducibility_bundle
from .flow_graph import write_flow_graph
from .plugins import load_plugin
from .plugin_runner import run_plugin_pipeline
from .provenance import verify_run_manifest, diff_run_manifests
from .rdc import load_reset_intents, analyze_rdc_intent
from .rdc_temporal import load_temporal_reset_intents, analyze_rdc_temporal
from .memory_repair import load_memory_repair_specs, plan_memory_repairs
from .power_intent import load_power_intent, analyze_power_intent
from .upf_subset import parse_upf_subset
from .closure import build_closure_from_files, diff_closure_ledgers, write_closure_html
from .closure_triage import triage_closure_from_files, load_closure_policy, evaluate_closure_policy, write_closure_triage_html
from .closure_history import build_closure_history_from_files, load_closure_history_policy, evaluate_closure_history_policy, write_closure_history_html
from .closure_export import export_closure_report
from .release_readiness import build_release_readiness, load_readiness_policy, verify_release_readiness_bundle, write_release_readiness_markdown
from .stageflow import plan_stageflow, run_stageflow


def _print_json(obj) -> None: print(json.dumps(obj, indent=2))

def _maybe_write_report(report: dict, path: str | None) -> dict:
    if path:
        out=Path(path); out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        report["report_path"]=str(out)
    return report

def _load_timing_library(path: str | Path) -> TimingLibrary:
    p = Path(path); return TimingLibrary.from_liberty(p) if p.suffix.lower() == ".lib" else TimingLibrary.from_json(p)

def cmd_info(_: argparse.Namespace) -> int:
    print(f"OpenEDA Toolkit {__version__}")
    for tool in discover_tools():
        status = "FOUND" if tool.available else "missing"; suffix = f" ({tool.path})" if tool.path else ""
        print(f"- {tool.name:<16} {status}{suffix}")
    return 0

def cmd_doctor(_: argparse.Namespace) -> int:
    _print_json(doctor_report()); return 0

def cmd_backends_list(args):
    registry = builtin_backend_registry(load_plugins=bool(args.load_plugins))
    _print_json({"schema": "openeda-backends-v1", "backends": registry.describe()})
    return 0

def cmd_stats(args): _print_json(analyze_file(args.file).to_dict()); return 0

def cmd_lint(args):
    issues=lint_file(args.file)
    if not issues: print("PASS: no built-in lint issues found"); return 0
    for i in issues: print(f"{i.severity.upper():7} {args.file}{':' + str(i.line) if i.line else ''}  {i.message}")
    return 1 if any(i.severity=="error" for i in issues) else 0

def cmd_flow(args):
    report=run_flow(args.config); _print_json(report); return 0 if report["success"] else 1

def cmd_netlist(args):
    netlist=Netlist.from_json(args.file); graph=build_connectivity_graph(netlist); order=graph.topological_order()
    result={"summary":netlist.summary(),"graph":{"nodes":len(graph.nodes),"edges":len(graph.edges),"topological_order":order if args.show_order else None}}
    if args.graph_json:
        out=Path(args.graph_json); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(graph.to_dict(),indent=2)); result["graph_json"]=str(out)
    if args.dot:
        out=Path(args.dot); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(graph.to_dot(netlist.name)); result["dot"]=str(out)
    _print_json(result); return 0

def cmd_yosys_import(args):
    nl=from_yosys_json(args.file,top=args.top); out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True); nl.write_json(out); _print_json({"output":str(out),"summary":nl.summary()}); return 0

def _parse_delay_items(items):
    result={}
    for item in items or []:
        if "=" not in item: raise ValueError(f"delay must use NAME=VALUE syntax: {item}")
        n,v=item.split("=",1); result[n.strip()]=float(v)
    return result

def _parse_case_items(items):
    result={}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"case analysis must use TARGET=0 or TARGET=1 syntax: {item}")
        name,value=item.split("=",1); name=name.strip(); value=value.strip()
        if value not in {"0","1"}:
            raise ValueError(f"case analysis value must be 0 or 1: {item}")
        if not name:
            raise ValueError(f"case analysis target cannot be empty: {item}")
        result[name]=int(value)
    return result

def cmd_sdc_check(args):
    constraints=parse_sdc(args.file)
    result={"constraints":constraints.to_dict()}
    if args.netlist:
        nl=Netlist.from_json(args.netlist); validation=validate_sdc(constraints,nl); result["validation"]=validation.to_dict(); code=0 if validation.ready else 1
    else:
        code=0
    _print_json(result); return code

def cmd_scenarios_list(args):
    p=Path(args.config).resolve(); cfg=json.loads(p.read_text(encoding="utf-8"))
    rows=[x.to_dict() for x in expand_scenarios(cfg,base=p.parent)]
    _print_json({"schema":"openeda-scenario-list-v1","count":len(rows),"scenarios":rows}); return 0

def cmd_scenarios_run(args):
    result=run_internal_scenarios(args.config,jobs=args.jobs,modes=args.mode,corners=args.corner)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["summary"]["failed"] == 0 else 1

def cmd_netlist_diff(args):
    result=compare_netlist_files(args.baseline,args.current,baseline_top=args.baseline_top,current_top=args.current_top)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0

def cmd_manifest_verify(args):
    result=verify_run_manifest(args.manifest,verify_inputs=not args.no_inputs,verify_artifacts=not args.no_artifacts)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["success"] else 1

def cmd_manifest_diff(args):
    result=diff_run_manifests(args.baseline,args.current)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0

def cmd_constraint_coverage(args):
    nl=_load_sta_netlist(Path(args.netlist),top=args.top)
    lib=_load_timing_library(args.lib)
    constraints=parse_sdc(args.sdc)
    result=analyze_constraint_coverage(nl,lib,constraints).to_dict()
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["ready"] else 1

def cmd_exceptions_report(args):
    nl=_load_sta_netlist(Path(args.netlist),top=args.top)
    lib=_load_timing_library(args.lib)
    constraints=parse_sdc(args.sdc)
    result=analyze_timing_exceptions(nl,lib,constraints,broad_fraction=args.broad_fraction).to_dict()
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["ready"] else 1

def cmd_design_check(args):
    nl=_load_sta_netlist(Path(args.netlist),top=args.top)
    lib=_load_timing_library(args.lib) if args.lib else None
    lef=parse_lef(args.lef) if args.lef else None
    deffile=parse_def(args.def_file) if args.def_file else None
    spef=SPEFParasitics.from_file(args.spef) if args.spef else None
    constraints=parse_sdc(args.sdc) if args.sdc else None
    result=analyze_design_consistency(nl,library=lib,lef=lef,deffile=deffile,spef=spef,constraints=constraints).to_dict()
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["ready"] else 1

def cmd_correlate_timing(args):
    candidate=json.loads(Path(args.candidate).read_text(encoding="utf-8"))
    reference=json.loads(Path(args.reference).read_text(encoding="utf-8"))
    result=correlate_timing(candidate,reference,slack_tolerance_ns=args.slack_tolerance,path_tolerance_ns=args.path_tolerance)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if result["status"] in {"PASS","WARNING"} else 1

def cmd_sta(args):
    nl=Netlist.from_json(args.netlist); lib=_load_timing_library(args.lib)
    constraints=None
    if args.sdc:
        constraints=parse_sdc(args.sdc); period=constraints.clock_period; ins=dict(constraints.input_delays); outs=dict(constraints.output_delays); clock=args.clock_port or constraints.clock_port; unc=max(args.clock_uncertainty,constraints.clock_uncertainty)
    else: period=args.clock_period; ins={}; outs={}; clock=args.clock_port; unc=args.clock_uncertainty
    ins.update(_parse_delay_items(args.input_delay)); outs.update(_parse_delay_items(args.output_delay))
    input_slews=_parse_delay_items(args.input_slew); output_loads=_parse_delay_items(args.output_load)
    case_analysis=dict(constraints.case_analysis) if constraints is not None else {}
    case_analysis.update(_parse_case_items(args.case_analysis))
    net_delays=None
    si_metadata=None
    if args.aocv_distance_def:
        aocv_distances=derive_def_edge_distances(parse_def(args.aocv_distance_def))
    elif args.aocv_distance_map:
        aocv_distances=normalize_distance_map(args.aocv_distance_map)
    else:
        aocv_distances={}
    if args.spef:
        spef=SPEFParasitics.from_file(args.spef)
        if args.si:
            net_delays=spef.to_si_net_delays(
                early_coupling_factor=args.si_early_coupling_factor,
                late_coupling_factor=args.si_late_coupling_factor,
                early_scale=args.spef_early_scale,late_scale=args.spef_late_scale,
            )
            si_metadata={
                "enabled":True,
                "model":"Miller-factor analytical coupling model; not signoff crosstalk-window analysis",
                "early_coupling_factor":args.si_early_coupling_factor,
                "late_coupling_factor":args.si_late_coupling_factor,
                **spef.coupling_summary(),
            }
        else:
            net_delays=spef.to_net_delays(early_scale=args.spef_early_scale,late_scale=args.spef_late_scale)
    if constraints is not None:
        constraints.input_delays.update(ins); constraints.output_delays.update(outs)
        if args.clock_port and constraints.clock_name and constraints.clock_name in constraints.clocks:
            constraints.clocks[constraints.clock_name].target=args.clock_port; constraints.clocks[constraints.clock_name].target_kind="ports"; constraints.clock_port=args.clock_port
        if args.clock_uncertainty > 0:
            constraints.clock_uncertainty=max(constraints.clock_uncertainty,args.clock_uncertainty)
            for name in constraints.clocks:
                constraints.clock_uncertainties[name]=max(constraints.clock_uncertainties.get(name,0.0),args.clock_uncertainty)
    if constraints is not None and constraints.advanced:
        r=analyze_multiclock_timing(nl,lib,constraints,wire_delay=args.wire_delay,wire_delay_min=args.wire_delay_min,input_slews=input_slews,output_loads=output_loads,clock_slew=args.clock_slew,use_tables=not args.no_tables,net_delays=net_delays,max_paths=args.max_paths,crpr=args.crpr,aocv=args.aocv,aocv_distances=aocv_distances,case_analysis=case_analysis)
    else:
        waveform = None
        if constraints is not None and constraints.clock_name and constraints.clock_name in constraints.clocks:
            waveform = constraints.clocks[constraints.clock_name].waveform
        r=analyze_timing(nl,lib,period,input_delays=ins,output_delays=outs,wire_delay=args.wire_delay,wire_delay_min=args.wire_delay_min,clock_port=clock,clock_uncertainty=unc,input_slews=input_slews,output_loads=output_loads,clock_slew=args.clock_slew,use_tables=not args.no_tables,net_delays=net_delays,derates=constraints.derates if constraints is not None else None,max_paths=args.max_paths,clock_waveform=waveform,crpr=args.crpr,aocv=args.aocv,aocv_distances=aocv_distances,case_analysis=case_analysis)
    report=r.to_dict()
    if constraints is not None: report["constraints"]=constraints.to_dict()
    if si_metadata is not None: report["signal_integrity"]=si_metadata
    if args.report:
        p=Path(args.report); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(report,indent=2)); report["report_path"]=str(p)
    _print_json(report); return 0 if r.met_timing else 1

def _load_activity_map(path: str | None) -> dict[str, float] | None:
    if not path:
        return None
    raw=json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw,dict) and "activity" in raw:
        raw=raw["activity"]
    if not isinstance(raw,dict):
        raise ValueError("activity map must be a JSON object or {'activity': {...}}")
    return {str(k):float(v) for k,v in raw.items()}

def cmd_spef_coupling_rank(args):
    spef=SPEFParasitics.from_file(args.file)
    result=spef.coupling_risk_summary(activity=_load_activity_map(args.activity),top=args.top,minimum_coupling_f=args.minimum_coupling)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_spef(args):
    spef=SPEFParasitics.from_file(args.file); result=spef.to_dict(include_nets=args.show_nets)
    if args.delays:
        result["net_delays"]=spef.to_net_delays(early_scale=args.early_scale,late_scale=args.late_scale)
    if args.si_delays:
        result["si_net_delays"]=spef.to_si_net_delays(
            early_coupling_factor=args.si_early_coupling_factor,
            late_coupling_factor=args.si_late_coupling_factor,
            early_scale=args.early_scale,late_scale=args.late_scale,
        )
    if args.noise_voltage is not None:
        result["noise"]=spef.noise_summary(supply_voltage=args.noise_voltage,receiver_threshold_fraction=args.noise_threshold_fraction,extra_victim_load_f=args.noise_extra_load)
    _print_json(result); return 0


def cmd_distributed_si(args):
    model=parse_distributed_spef_net(args.file,args.net)
    result=simulate_crosstalk_transient(
        model,driver_node=args.driver_node,receiver_node=args.receiver_node,
        driver_resistance_ohm=args.driver_resistance,victim_dc_v=args.victim_dc,
        aggressor_step_v=args.aggressor_step,aggressor_rise_ns=args.aggressor_rise,
        duration_ns=args.duration,timestep_ns=args.timestep,receiver_threshold_v=args.receiver_threshold,
    )
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_timing_path_svg(args):
    report=json.loads(Path(args.report_file).read_text(encoding="utf-8"))
    out=write_timing_path_svg(report,args.output,path_index=args.path_index,title=args.title)
    _print_json({"output":str(out),"path_index":args.path_index}); return 0

def cmd_timing_waveform(args):
    report=json.loads(Path(args.report_file).read_text(encoding="utf-8"))
    result=write_timing_waveform(
        report,args.output,json_output=args.json_output,title=args.title,path_index=args.path_index,
        clock_period_ns=args.clock_period,launch_edge_ns=args.launch_edge,capture_edge_ns=args.capture_edge,
        setup_ns=args.setup,hold_ns=args.hold,uncertainty_ns=args.uncertainty,
    )
    _print_json(result); return 0

def cmd_env_profile_capture(args):
    profile=capture_environment_profile(openeda_version=__version__,include_tool_versions=not args.no_tool_versions)
    write_environment_profile(profile,args.output); _print_json(profile); return 0

def cmd_env_profile_compare(args):
    result=compare_environment_profiles(load_environment_profile(args.baseline),load_environment_profile(args.current))
    _maybe_write_report(result,args.output); _print_json(result); return 0 if result["identical"] or not args.fail_on_change else 1

def cmd_repro_bundle(args):
    result=generate_reproducibility_bundle(args.profile,args.output_dir,wheel=args.wheel,base_image=args.base_image)
    _print_json(result); return 0

def cmd_mmmc(args):
    cfg_path=Path(args.config).resolve(); cfg=json.loads(cfg_path.read_text()); base=cfg_path.parent; constraints=None
    nl=Netlist.from_json((base/cfg["netlist"]).resolve() if not Path(cfg["netlist"]).is_absolute() else cfg["netlist"])
    if "sdc" in cfg:
        c=parse_sdc((base/cfg["sdc"]).resolve() if not Path(cfg["sdc"]).is_absolute() else cfg["sdc"]); constraints=c; period=c.clock_period; clock=cfg.get("clock_port") or c.clock_port; ins=dict(c.input_delays); outs=dict(c.output_delays); unc=max(float(cfg.get("clock_uncertainty",0.0)),c.clock_uncertainty)
    else:
        period=float(cfg["clock_period"]); clock=cfg.get("clock_port"); ins={}; outs={}; unc=float(cfg.get("clock_uncertainty",0.0))
    ins.update({k:float(v) for k,v in cfg.get("input_delays",{}).items()}); outs.update({k:float(v) for k,v in cfg.get("output_delays",{}).items()})
    views=[]
    for item in cfg["corners"]:
        lp=Path(item["library"]); lp=lp if lp.is_absolute() else (base/lp).resolve(); lib=TimingLibrary.from_liberty(lp) if lp.suffix.lower()==".lib" else TimingLibrary.from_json(lp)
        net_delays=None
        if item.get("spef"):
            sp=Path(item["spef"]); sp=sp if sp.is_absolute() else (base/sp).resolve(); net_delays=SPEFParasitics.from_file(sp).to_net_delays(early_scale=float(item.get("spef_early_scale",0.5)),late_scale=float(item.get("spef_late_scale",1.0)))
        views.append(TimingView(item["name"],lib,item.get("mode","both"),float(item.get("wire_delay_scale",1.0)),net_delays,dict(item.get("metadata",{}))))
    distance_def=cfg.get("aocv_distance_def")
    distance_map=cfg.get("aocv_distance_map")
    if distance_def and distance_map:
        raise ValueError("MMMC config may specify only one of aocv_distance_def or aocv_distance_map")
    aocv_distances={}
    if distance_def:
        dp=Path(distance_def); dp=dp if dp.is_absolute() else (base/dp).resolve(); aocv_distances=derive_def_edge_distances(parse_def(dp))
    elif distance_map:
        mp=Path(distance_map); mp=mp if mp.is_absolute() else (base/mp).resolve(); aocv_distances=normalize_distance_map(mp)
    case_analysis=dict(constraints.case_analysis) if constraints is not None else {}
    for key,value in cfg.get("case_analysis",{}).items():
        if int(value) not in {0,1}: raise ValueError(f"MMMC case_analysis value for {key} must be 0 or 1")
        case_analysis[str(key)]=int(value)
    r=analyze_mmmc(nl,views,period,input_delays=ins,output_delays=outs,wire_delay=float(cfg.get("wire_delay",0.0)),wire_delay_min=float(cfg.get("wire_delay_min",cfg.get("wire_delay",0.0))),clock_port=clock,clock_uncertainty=unc,input_slews={k:float(v) for k,v in cfg.get("input_slews",{}).items()},output_loads={k:float(v) for k,v in cfg.get("output_loads",{}).items()},clock_slew=float(cfg.get("clock_slew",0.0)),use_tables=bool(cfg.get("use_tables",True)),max_paths=int(cfg.get("max_paths",10)),constraints=constraints,crpr=bool(cfg.get("crpr",False)),aocv=((base/Path(cfg["aocv"])).resolve() if cfg.get("aocv") and not Path(cfg["aocv"]).is_absolute() else cfg.get("aocv")),aocv_distances=aocv_distances,case_analysis=case_analysis)
    report=r.to_dict()
    if args.report:
        out=Path(args.report); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
        report["report_path"]=str(out)
    _print_json(report); return 0 if r.met_timing else 1

def cmd_liberty_import(args):
    lib=TimingLibrary.from_liberty(args.file); result={"summary":lib.summary()}
    if args.output:
        p=Path(args.output); p.parent.mkdir(parents=True,exist_ok=True); lib.write_json(p); result["output"]=str(p)
    if args.show_cells: result["cells"]=lib.to_dict()["cells"]
    _print_json(result); return 0

def cmd_liberty_power(args):
    lib=_load_timing_library(args.file)
    result=lib.characterize_power(args.cell,input_slew=args.input_slew,output_load=args.output_load,pin_values=_parse_case_items(args.pin_value))
    result["library"]=str(Path(args.file).resolve())
    _print_json(result); return 0

def cmd_scan_insert(args):
    nl=Netlist.from_json(args.netlist); spec=load_scan_spec(args.spec)
    result=insert_scan_chains(nl,spec,chains=args.chains,scan_in_base=args.scan_in,scan_out_base=args.scan_out,scan_enable_port=args.scan_enable)
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True); result.netlist.write_json(out)
    report=result.to_dict(); report["output"]=str(out)
    if args.verilog_output:
        report["verilog_output"]=str(write_structural_verilog(result.netlist,args.verilog_output))
    _print_json(report); return 0

def cmd_atpg(args):
    nl=Netlist.from_json(args.netlist)
    logic=LogicLibrary.from_json(args.logic_lib) if args.logic_lib else None
    scan=load_scan_spec(args.scan_spec) if args.scan_spec else None
    common=dict(logic_library=logic,scan_spec=scan,max_exhaustive_inputs=args.max_exhaustive_inputs,max_patterns=args.max_patterns,seed=args.seed,exclude_inputs=set(args.exclude_input or []))
    if args.fault_model == "stuck_at":
        result=generate_stuck_at_tests(nl,**common)
    elif args.fault_model == "transition":
        result=generate_transition_tests(nl,**common)
    elif args.fault_model == "path_delay":
        paths=[]
        for item in args.path or []:
            nets=[x.strip() for x in item.split(",") if x.strip()]
            if len(nets) < 2:
                raise ValueError(f"path must contain at least two comma-separated nets: {item}")
            paths.append(nets)
        result=generate_path_delay_tests(nl,paths,**common)
    else:
        pairs=[]
        for item in args.bridge_pair or []:
            if "," not in item:
                raise ValueError(f"bridge pair must use NET_A,NET_B syntax: {item}")
            a,b=(x.strip() for x in item.split(",",1)); pairs.append((a,b))
        result=generate_bridging_tests(nl,bridge_pairs=pairs or None,max_bridge_pairs=args.max_bridge_pairs,**common)
    report=result.to_dict()
    if args.report:
        out=Path(args.report); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8"); report["report_path"]=str(out)
    _print_json(report)
    return 0 if result.coverage_percent >= args.min_coverage else 1

def cmd_scan_compress(args):
    result=plan_scan_compression(args.chains,input_channels=args.input_channels,output_channels=args.output_channels,phase_seed=args.seed)
    report=result.to_dict()
    if args.verilog_output: report["verilog_output"]=str(write_scan_compression_sv(result,args.verilog_output,module_name=args.module_name))
    _maybe_write_report(report,args.report)
    _print_json(report); return 0

def cmd_fault_diagnose(args):
    report=json.loads(Path(args.atpg_report).read_text(encoding="utf-8"))
    failing=[]
    for item in args.failing_pattern or []:
        failing.extend(int(x.strip()) for x in item.split(",") if x.strip())
    result=diagnose_from_atpg_report(report,failing,top_n=args.top)
    output=result.to_dict(); _maybe_write_report(output,args.report)
    _print_json(output); return 0

def cmd_jtag_plan(args):
    nl=Netlist.from_json(args.netlist)
    result=build_jtag_plan(nl,ir_length=args.ir_length,exclude_ports=set(args.exclude_port or []))
    report=result.to_dict()
    if args.verilog_output: report["verilog_output"]=str(write_jtag_tap_sv(result,args.verilog_output,module_name=args.module_name))
    _maybe_write_report(report,args.report)
    _print_json(report); return 0

def cmd_tap_walk(args):
    state=args.start; trace=[state]
    for char in args.tms:
        if char not in "01": raise ValueError("TMS sequence must contain only 0 and 1")
        state=tap_next_state(state,int(char)); trace.append(state)
    _print_json({"schema":"openeda-jtag-tap-walk-v1","start":args.start,"tms":args.tms,"trace":trace,"final_state":state}); return 0

def cmd_mbist_plan(args):
    memories=load_memory_specs(args.memories); result=march_c_minus_plan(memories); report=result.to_dict()
    if args.verilog_dir:
        out=Path(args.verilog_dir); out.mkdir(parents=True,exist_ok=True)
        report["verilog_outputs"]=[str(write_mbist_controller_skeleton(mem,out/f"openeda_mbist_{mem.name}.sv")) for mem in memories]
    _maybe_write_report(report,args.report)
    _print_json(report); return 0

def cmd_lbist_plan(args):
    def taps(text):
        if not text: return None
        return [int(x.strip()) for x in text.split(",") if x.strip()]
    result=plan_lbist(
        args.chains, patterns=args.patterns, scan_length=args.scan_length, capture_cycles=args.capture_cycles,
        prpg_width=args.prpg_width, misr_width=args.misr_width,
        prpg_taps=taps(args.prpg_taps), misr_taps=taps(args.misr_taps),
        prpg_seed=args.prpg_seed, misr_seed=args.misr_seed,
    )
    report=result.to_dict()
    if args.verilog_output:
        report["verilog_output"]=str(write_lbist_wrapper_sv(result,args.verilog_output,module_name=args.module_name))
    _maybe_write_report(report,args.report); _print_json(report); return 0

def cmd_aocv_distance_map(args):
    db=parse_def(args.def_file); result=derive_def_edge_distance_report(db)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_cdc_protocol(args):
    nl=Netlist.from_json(args.netlist); lib=_load_timing_library(args.lib); constraints=parse_sdc(args.sdc)
    base=analyze_cdc(nl,lib,constraints,include_async_inputs=not args.no_async_inputs)
    intents=load_cdc_protocol_intents(args.intent); result=analyze_cdc_protocols(base,intents,strict_coverage=args.require_complete_coverage)
    _maybe_write_report(result,args.report); _print_json(result)
    return 0 if (result["ready"] or not args.fail_on_error) else 1

def cmd_cdc_temporal(args):
    intents=load_cdc_protocol_intents(args.intent)
    result=analyze_cdc_temporal(args.vcd,intents)
    _maybe_write_report(result,args.report); _print_json(result)
    return 1 if args.fail_on_error and not result["ready"] else 0

def cmd_qor_dashboard(args):
    out=write_qor_dashboard(args.history,args.output,title=args.title); _print_json({"output":str(out),"history":str(Path(args.history).resolve())}); return 0

def _cmd_platform_detect(args, fn):
    r=fn(args.root); result=r.to_dict()
    if args.output and r.manifest is not None:
        result["output"]=str(r.manifest.write_json(args.output))
    _print_json(result); return 0 if r.success else 1

def cmd_asap7_detect(args): return _cmd_platform_detect(args,discover_asap7)
def cmd_ihp_detect(args): return _cmd_platform_detect(args,discover_ihp_sg13g2)

def _cmd_orfs_init(args, fn):
    r=fn(args.root)
    if not r.success:
        _print_json(r.to_dict()); return 1
    result=write_orfs_workspace(args.out_dir,r,source=args.source,top=args.top,clock_port=args.clock,clock_period_ns=args.period,dry_run=args.dry_run)
    result["discovery"]={"platform":r.platform,"root":r.root}
    _print_json(result); return 0

def cmd_asap7_init(args): return _cmd_orfs_init(args,discover_asap7)
def cmd_ihp_init(args): return _cmd_orfs_init(args,discover_ihp_sg13g2)

def cmd_saif(args):
    _print_json(parse_saif_activity(args.file,clock_frequency_hz=args.frequency).to_dict()); return 0

def cmd_synth(args):
    cfg=SynthesisConfig(args.sources,args.top,args.out_dir,args.liberty,flatten=args.flatten,abc_delay_target_ps=args.delay_target_ps)
    r=run_synthesis(cfg,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_pnr(args):
    pdk=PDKManifest.from_json(args.pdk)
    layers=pdk.layers
    cfg=PhysicalConfig(top=args.top,netlist=str(Path(args.netlist).resolve()),sdc=str(Path(args.sdc).resolve()),lefs=pdk.lefs,liberties=pdk.liberties,site=pdk.site,out_dir=args.out_dir,
        utilization=args.utilization,density=args.density,signal_wire_rc_layer=layers.get("signal_rc"),clock_wire_rc_layer=layers.get("clock_rc"),
        min_routing_layer=layers.get("min_routing"),max_routing_layer=layers.get("max_routing"),horizontal_pin_layer=layers.get("horizontal_pin"),vertical_pin_layer=layers.get("vertical_pin"),
        clock_buffers=pdk.clock_buffers,root_clock_buffer=pdk.root_clock_buffer,rcx_rules=pdk.rcx_rules,pdn_tcl=pdk.pdn_tcl,power_net=pdk.power_net,ground_net=pdk.ground_net,power_pin_patterns=pdk.power_pin_patterns,ground_pin_patterns=pdk.ground_pin_patterns,tap_cell=pdk.tap_cell,endcap_cell=pdk.endcap_cell,filler_cells=pdk.filler_cells,
        density_fill_rules=args.metal_fill_rules or pdk.density_fill_rules,antenna_repair=args.antenna_repair,antenna_diode_cell=args.antenna_diode_cell or pdk.antenna_diode_cell,antenna_iterations=args.antenna_iterations,antenna_ratio_margin=args.antenna_ratio_margin,
        ir_drop_enabled=args.ir_drop,ir_drop_net=args.ir_drop_net or pdk.power_net,ir_drop_voltage=args.ir_drop_voltage if args.ir_drop_voltage is not None else pdk.voltage,ir_drop_corner=args.ir_drop_corner,ir_drop_source_type=args.ir_drop_source_type,ir_drop_vsrc=args.ir_drop_vsrc,ir_drop_em=args.ir_drop_em,
        power_report_enabled=args.power_report,power_vcd=args.power_vcd,power_saif=args.power_saif,power_input_activity=args.power_input_activity,power_input_duty=args.power_input_duty,
        macro_placer_enabled=args.macro_place,macro_target_util=args.macro_target_util,macro_base_halo=args.macro_halo,block_macro_channels=args.block_macro_channels,
        dft_enabled=args.openroad_dft,dft_max_length=args.dft_max_length,dft_max_chains=args.dft_max_chains,dft_clock_mixing=args.dft_clock_mixing,dft_scan_enable_pattern=args.dft_scan_enable_pattern,dft_scan_in_pattern=args.dft_scan_in_pattern,dft_scan_out_pattern=args.dft_scan_out_pattern,
        ssta_mode=args.ssta_mode,ssta_quantile=args.ssta_quantile)
    r=run_physical_design(cfg,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_opensta(args):
    cfg=OpenSTAConfig(
        top=args.top,netlist=str(Path(args.netlist).resolve()),sdc=str(Path(args.sdc).resolve()),
        liberties=[str(Path(x).resolve()) for x in args.liberty],out_dir=args.out_dir,
        spef=str(Path(args.spef).resolve()) if args.spef else None,
        ssta_mode=args.ssta_mode,ssta_quantile=args.ssta_quantile,
        power_vcd=str(Path(args.power_vcd).resolve()) if args.power_vcd else None,
        power_saif=str(Path(args.power_saif).resolve()) if args.power_saif else None,
        power_report=args.power_report,max_paths=args.max_paths,
    )
    r=run_opensta(cfg,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_equiv(args):
    r=run_equivalence(args.golden,args.revised,args.top,out_dir=args.out_dir,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_power(args):
    activity=args.activity; activity_report=None
    if args.vcd:
        activity_report=parse_vcd_activity(args.vcd,clock_frequency_hz=args.frequency)
    elif args.saif:
        activity_report=parse_saif_activity(args.saif,clock_frequency_hz=args.frequency)
    if activity_report is not None and args.use_activity_file and activity_report.average_activity_factor>0:
        activity=activity_report.average_activity_factor
    est=estimate_dynamic_power(voltage=args.voltage,frequency_hz=args.frequency,effective_capacitance_f=args.capacitance,activity_factor=activity,static_power_w=args.static)
    _print_json({"activity":activity_report.to_dict() if activity_report else None,"estimate":est.to_dict()}); return 0

def cmd_hier_power(args):
    activity=parse_saif_activity(args.saif,clock_frequency_hz=args.frequency)
    cap_data=json.loads(Path(args.cap_map).read_text(encoding="utf-8"))
    caps=cap_data.get("capacitance_by_scope_f",cap_data)
    static={}
    if args.static_map:
        raw=json.loads(Path(args.static_map).read_text(encoding="utf-8")); static=raw.get("static_power_by_scope_w",raw)
    report=estimate_hierarchical_power(activity,voltage=args.voltage,frequency_hz=args.frequency,capacitance_by_scope_f={str(k):float(v) for k,v in caps.items()},static_power_by_scope_w={str(k):float(v) for k,v in static.items()},default_activity_factor=args.default_activity)
    _print_json(report); return 0

def cmd_cap_map(args):
    nl=Netlist.from_json(args.netlist)
    lib=_load_timing_library(args.lib)
    spef=SPEFParasitics.from_file(args.spef) if args.spef else None
    report=derive_hierarchical_capacitance(nl,lib,spef=spef,hierarchy_separator=args.separator,root_scope=args.root_scope)
    _maybe_write_report(report,args.output)
    _print_json(report); return 0

def cmd_plugin_info(args):
    _print_json(load_plugin(args.plugin).to_dict()); return 0

def cmd_plugin_run(args):
    project=Path(args.project_dir).resolve(); build=Path(args.build_dir).resolve()
    stage_cfg={}
    if args.config:
        stage_cfg=json.loads(Path(args.config).read_text(encoding="utf-8"))
    cfg={"paths":[str(Path(args.plugin).resolve())],"stages":[{"id":"cli","plugin":load_plugin(args.plugin).name,"stage":args.stage,"config":stage_cfg,"inputs":args.input or [],"cache":not args.no_cache}]}
    result=run_plugin_pipeline(project_dir=project,build_dir=build,report={"schema":"openeda-plugin-cli-v1","success":True},config=cfg)
    _print_json(result); return 0 if result["success"] else 1

def cmd_qor_compare(args):
    baseline=json.loads(Path(args.baseline).read_text(encoding="utf-8")); current=json.loads(Path(args.current).read_text(encoding="utf-8"))
    _print_json(compare_qor(current,baseline)); return 0

def cmd_qor_history(args):
    report=json.loads(Path(args.report).read_text(encoding="utf-8")); _print_json(append_qor_history(args.history,report,label=args.label)); return 0

def cmd_qor_history_show(args):
    _print_json(read_qor_history(args.history)); return 0

def cmd_pdk_corners(args):
    pdk=PDKManifest.from_json(args.file)
    _print_json({"name":pdk.name,"timing_corners":pdk.timing_corners,"rcx_corners":pdk.rcx_corners,"default_liberties":pdk.liberties})
    return 0

def cmd_pnr_metrics(args):
    out=Path(args.pnr_dir).resolve()
    candidates={
        "timing_max": out/"timing_max.rpt", "timing_min": out/"timing_min.rpt",
        "wns_max": out/"wns_max.rpt", "wns_min": out/"wns_min.rpt", "tns": out/"tns.rpt", "clock_skew": out/"clock_skew.rpt",
        "power_report": out/"power.rpt", "area": out/"area.rpt", "drc_report": out/"drc.rpt",
        "antenna_report": out/"antenna.rpt", "ir_drop_voltages": out/"ir_drop.csv",
    }
    outputs={k:str(v) for k,v in candidates.items() if v.exists()}
    _print_json({"pnr_dir":str(out),"metrics":collect_physical_metrics(outputs,supply_voltage=args.supply_voltage)})
    return 0

def cmd_pdk_info(args):
    pdk=PDKManifest.from_json(args.file); result=pdk.to_dict()
    if args.validate:
        result["validation"]=validate_pdk_manifest(pdk,manifest_path=str(Path(args.file).resolve())).to_dict()
    _print_json(result); return 0

def cmd_pdk_check(args):
    pdk=PDKManifest.from_json(args.file); r=validate_pdk_manifest(pdk,manifest_path=str(Path(args.file).resolve()))
    _print_json(r.to_dict()); return 0 if r.ready else 1

def cmd_sky130_detect(args):
    r=discover_sky130(args.root,variant=args.variant,standard_cell_library=args.scl,corner=args.corner)
    result=r.to_dict()
    if args.output and r.manifest is not None:
        out=r.manifest.write_json(args.output); result["output"]=str(out)
    _print_json(result); return 0 if r.success else 1

def cmd_sky130_init(args):
    r=discover_sky130(args.root,variant=args.variant,standard_cell_library=args.scl,corner=args.corner)
    if not r.success:
        _print_json(r.to_dict()); return 1
    result=write_sky130_workspace(args.out_dir,r,source=args.source,top=args.top,clock_port=args.clock,clock_period_ns=args.period,dry_run=args.dry_run)
    result["discovery"]={"root":r.root,"variant":r.variant,"standard_cell_library":r.standard_cell_library,"corner":r.corner}
    _print_json(result); return 0


def cmd_gf180_detect(args):
    r=discover_gf180(args.root,variant=args.variant,standard_cell_library=args.scl,corner=args.corner)
    result=r.to_dict()
    if args.output and r.manifest is not None:
        out=r.manifest.write_json(args.output); result["output"]=str(out)
    _print_json(result); return 0 if r.success else 1

def cmd_gf180_init(args):
    r=discover_gf180(args.root,variant=args.variant,standard_cell_library=args.scl,corner=args.corner)
    if not r.success:
        _print_json(r.to_dict()); return 1
    result=write_gf180_workspace(args.out_dir,r,source=args.source,top=args.top,clock_port=args.clock,clock_period_ns=args.period,dry_run=args.dry_run)
    result["discovery"]={"root":r.root,"variant":r.variant,"standard_cell_library":r.standard_cell_library,"corner":r.corner}
    _print_json(result); return 0

def cmd_streamout(args):
    pdk=PDKManifest.from_json(args.pdk)
    cfg=StreamoutConfig(def_file=str(Path(args.def_file).resolve()), lefs=pdk.lefs, output=str(Path(args.output).resolve()), macro_layouts=pdk.macro_layouts, out_dir=args.out_dir)
    r=run_streamout(cfg,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_magic_extract(args):
    r=run_magic_extract_spice(args.layout,args.rcfile,top=args.top,output=args.output,out_dir=args.out_dir,dry_run=args.dry_run); _print_json(r); return 0 if r["success"] else 1

def cmd_qor(args):
    report=json.loads(Path(args.report).read_text(encoding="utf-8")); _print_json(summarize_qor(report)); return 0

def cmd_html(args):
    report=json.loads(Path(args.report).read_text()); p=write_html_report(report,args.output); print(p); return 0



def cmd_cdc_check(args):
    nl=Netlist.from_json(args.netlist); lib=_load_timing_library(args.lib); constraints=parse_sdc(args.sdc)
    base=analyze_cdc(nl,lib,constraints,include_async_inputs=not args.no_async_inputs)
    waivers=load_cdc_waivers(args.waivers) if args.waivers else []
    report=apply_cdc_waivers(base,netlist=nl,waivers=waivers,reconvergence=not args.no_reconvergence) if (args.waivers or not args.no_reconvergence) else base.to_dict()
    _maybe_write_report(report,args.report); _print_json(report)
    return 0 if (report["ready"] or not args.fail_on_unsafe) else 1

def cmd_rdc_check(args):
    nl=Netlist.from_json(args.netlist); lib=_load_timing_library(args.lib); constraints=parse_sdc(args.sdc)
    intents=load_reset_intents(args.intent)
    report=analyze_rdc_intent(nl,lib,constraints,intents).to_dict()
    _maybe_write_report(report,args.report); _print_json(report)
    return 0 if (report["ready"] or not args.fail_on_unsafe) else 1

def cmd_rdc_temporal(args):
    intents=load_temporal_reset_intents(args.intent)
    report=analyze_rdc_temporal(args.vcd,intents)
    _maybe_write_report(report,args.report); _print_json(report)
    return 1 if args.fail_on_error and not report["ready"] else 0

def cmd_memory_repair(args):
    specs=load_memory_repair_specs(args.spec)
    report=plan_memory_repairs(specs).to_dict()
    _maybe_write_report(report,args.output); _print_json(report)
    return 0 if (report["repairable"] or not args.fail_on_unrepairable) else 1

def cmd_eco_iterate(args):
    reports=load_reports([args.baseline,*args.candidates])
    result=optimize_eco_candidates(reports[0],reports[1:],setup_target=args.setup_target,hold_target=args.hold_target,max_iterations=args.max_iterations,min_improvement=args.min_improvement,power_weight=args.power_weight,congestion_weight=args.congestion_weight,drc_weight=args.drc_weight)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def _floats(values):
    return [float(x) for x in values.split(',') if x.strip()]

def cmd_dse_generate(args):
    points=generate_floorplan_points(utilizations=_floats(args.utilizations),aspect_ratios=_floats(args.aspect_ratios),densities=_floats(args.densities),clock_periods=_floats(args.clock_periods),limit=args.limit)
    result={"schema":"openeda-dse-manifest-v1","points":[x.to_dict() for x in points]}
    if args.output: write_dse_manifest(points,args.output)
    _print_json(result); return 0

def cmd_dse_rank(args):
    data=json.loads(Path(args.results).read_text(encoding="utf-8")); rows=data.get("results",data) if isinstance(data,dict) else data
    if not isinstance(rows,list): raise ValueError("DSE result file must be a list or {'results': [...]} object")
    result=rank_dse_results(rows,timing_target=args.timing_target,weights={"area":args.area_weight,"power":args.power_weight,"wirelength":args.wirelength_weight,"congestion":args.congestion_weight})
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_dse_pareto(args):
    raw=json.loads(Path(args.results).read_text(encoding="utf-8"))
    rows=raw.get("results",raw.get("points",raw)) if isinstance(raw,dict) else raw
    if not isinstance(rows,list): raise ValueError("DSE Pareto input must be a list or contain a results list")
    objectives=None; constraints=None
    if args.config:
        cfg=json.loads(Path(args.config).read_text(encoding="utf-8"))
        objectives=cfg.get("objectives"); constraints=cfg.get("constraints")
    result=pareto_front(rows,objectives=objectives,constraints=constraints)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_timing_dashboard(args):
    report=json.loads(Path(args.report_file).read_text(encoding="utf-8")); out=write_timing_dashboard(report,args.output,title=args.title); _print_json({"output":str(out)}); return 0

def cmd_units_convert(args):
    value=convert(args.value,args.from_unit,args.to_unit); _print_json({"value":value,"from":args.from_unit,"to":args.to_unit}); return 0

def cmd_lef_info(args):
    from dataclasses import asdict
    db=parse_lef(args.file); result=db.summary()
    if args.full:
        result["sites_detail"]=db.sites; result["layers_detail"]={k:asdict(v) for k,v in db.layers.items()}; result["macros_detail"]={k:asdict(v) for k,v in db.macros.items()}
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_def_info(args):
    from dataclasses import asdict
    db=parse_def(args.file); result=db.summary()
    if args.full:
        result["components_detail"]={k:asdict(v) for k,v in db.components.items()}; result["pins_detail"]={k:asdict(v) for k,v in db.pins.items()}; result["nets_detail"]={k:asdict(v) for k,v in db.nets.items()}
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_physical_analyze(args):
    result=analyze_physical(args.def_file,args.lef,grid_x=args.grid_x,grid_y=args.grid_y); _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_flow_graph(args):
    report=json.loads(Path(args.report).read_text(encoding="utf-8")); out=write_flow_graph(report,args.output,title=args.title); _print_json({"output":str(out)}); return 0

def cmd_clock_tree_check(args):
    result=analyze_clock_tree(load_clock_tree_spec(args.spec),max_skew_ns=args.max_skew,max_fanout=args.max_fanout,max_latency_ns=args.max_latency)
    _maybe_write_report(result,args.output); _print_json(result)
    return 1 if args.fail_on_violation and not result["passed"] else 0

def cmd_ir_network(args):
    result=analyze_ir_network(load_ir_network_spec(args.spec),max_drop_percent=args.max_drop_percent)
    _maybe_write_report(result,args.output); _print_json(result)
    return 1 if args.fail_on_violation and not result["passed"] else 0

def cmd_pdn_screen(args):
    result=analyze_power_grid(load_power_grid_spec(args.spec)); _maybe_write_report(result,args.output); _print_json(result)
    failed=(args.max_drop_percent is not None and result["estimated_drop_percent"] > args.max_drop_percent) or (args.require_connectivity and not result["connectivity_ok"])
    return 1 if failed else 0

def cmd_em_screen(args):
    result=screen_em(load_em_nets(args.file)); _maybe_write_report(result,args.output); _print_json(result); return 1 if args.fail_on_violation and not result["passed"] else 0

def cmd_runs_record(args):
    _print_json(record_run(args.database,args.report,label=args.label,manifest=args.manifest)); return 0

def cmd_runs_list(args):
    _print_json(list_runs(args.database,limit=args.limit)); return 0

def cmd_runs_show(args):
    _print_json(get_run(args.database,args.id)); return 0

def cmd_runs_compare(args):
    result=compare_runs(args.database,args.baseline,args.current)
    if args.thresholds:
        raw=json.loads(Path(args.thresholds).read_text(encoding="utf-8")); result["regression"]=evaluate_regression(result,raw.get("regression",raw))
    _print_json(result); return 1 if result.get("regression",{}).get("passed") is False else 0

def cmd_eco_plan(args):
    report=load_report(args.report_file)
    plan=plan_eco(report,setup_target=args.setup_target,hold_target=args.hold_target,max_utilization=args.max_utilization,recover_power=args.recover_power,source=args.report_file)
    result=plan.to_dict()
    if args.tcl:
        out=Path(args.tcl); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(build_openroad_eco_script(plan,write_prefix=args.write_prefix),encoding="utf-8"); result["tcl"]=str(out)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_case_propagate(args):
    nl=Netlist.from_json(args.netlist); lib=_load_timing_library(args.lib)
    case_values=_parse_case_items(args.case_analysis)
    result=resolve_case_analysis(nl,lib,case_values)
    _maybe_write_report(result,args.output); _print_json(result); return 0

def cmd_formal_intent_pack(args):
    cdc=load_cdc_protocol_intents(args.cdc_intent) if args.cdc_intent else []
    resets=load_temporal_reset_intents(args.rdc_intent) if args.rdc_intent else []
    if not cdc and not resets:
        raise ValueError("formal-intent-pack requires --cdc-intent and/or --rdc-intent")
    clocks={}
    if args.domain_clocks:
        raw=json.loads(Path(args.domain_clocks).read_text(encoding="utf-8"))
        clocks=raw.get("domain_clocks",raw) if isinstance(raw,dict) else {}
        if not isinstance(clocks,dict):
            raise ValueError("domain clock map must be a JSON object or {'domain_clocks': {...}}")
    result=generate_formal_intent_pack(args.output_dir,cdc_intents=cdc,reset_intents=resets,domain_clocks=clocks,bind_top=args.bind_top)
    _print_json(result)
    return 1 if args.fail_on_unresolved and result["summary"]["unresolved"] else 0

def cmd_power_intent_check(args):
    nl=Netlist.from_json(args.netlist)
    intent=load_power_intent(args.intent)
    report=analyze_power_intent(nl,intent,voltage_tolerance=args.voltage_tolerance,max_interface_depth=args.max_interface_depth)
    _maybe_write_report(report,args.output); _print_json(report)
    return 1 if args.fail_on_error and not report["ready"] else 0

def cmd_upf_info(args):
    report=parse_upf_subset(args.file).to_dict()
    _maybe_write_report(report,args.output); _print_json(report)
    return 1 if args.fail_on_unsupported and report["summary"]["unsupported_commands"] else 0


def cmd_closure_build(args):
    ledger=build_closure_from_files(args.reports,waiver_path=args.waivers,as_of=args.as_of)
    _maybe_write_report(ledger,args.output)
    if args.html:
        write_closure_html(ledger,args.html,title=args.title)
        ledger["html_path"]=str(Path(args.html))
    _print_json(ledger)
    return 1 if args.fail_on_open_error and not ledger["ready"] else 0

def cmd_closure_diff(args):
    baseline=json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    current=json.loads(Path(args.current).read_text(encoding="utf-8"))
    result=diff_closure_ledgers(baseline,current)
    _maybe_write_report(result,args.output); _print_json(result)
    return 1 if args.fail_on_new_error and any((not x.get("waived")) and x.get("severity") in {"ERROR","FATAL"} for x in result["new"]) else 0

def cmd_closure_triage(args):
    result=triage_closure_from_files(args.ledger,assignments_path=args.assignments,baseline_path=args.baseline)
    _maybe_write_report(result,args.output)
    if args.html:
        write_closure_triage_html(result,args.html,title=args.title)
        result["html_path"]=str(Path(args.html))
    _print_json(result)
    return 1 if args.fail_on_assignment_conflict and result["summary"]["assignment_conflicts"] else 0

def cmd_closure_gate(args):
    triage=json.loads(Path(args.triage).read_text(encoding="utf-8"))
    policy=load_closure_policy(args.policy)
    result=evaluate_closure_policy(triage,policy)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if args.report_only or result["passed"] else 1


def cmd_closure_history(args):
    result=build_closure_history_from_files(args.snapshots)
    _maybe_write_report(result,args.output)
    if args.html:
        write_closure_history_html(result,args.html,title=args.title)
        result["html_path"]=str(Path(args.html))
    _print_json(result)
    return 0

def cmd_closure_history_gate(args):
    history=json.loads(Path(args.history).read_text(encoding="utf-8"))
    policy=load_closure_history_policy(args.policy)
    result=evaluate_closure_history_policy(history,policy)
    _maybe_write_report(result,args.output); _print_json(result)
    return 0 if args.report_only or result["passed"] else 1

def cmd_closure_export(args):
    report=json.loads(Path(args.report).read_text(encoding="utf-8"))
    result=export_closure_report(
        report,
        sarif_path=args.sarif,
        junit_path=args.junit,
        markdown_path=args.markdown,
        failure_threshold=args.failure_threshold,
    )
    _maybe_write_report(result,args.output); _print_json(result)
    return 0


def cmd_closure_readiness(args):
    policy=load_readiness_policy(args.policy)
    result=build_release_readiness(
        args.evidence,
        artifact_paths=args.artifact or [],
        policy=policy,
        bundle_dir=args.bundle_dir,
        openeda_version=__version__,
    )
    if args.markdown:
        write_release_readiness_markdown(result,args.markdown)
        result["markdown_path"]=str(Path(args.markdown))
    _maybe_write_report(result,args.output); _print_json(result)
    return 1 if args.fail_on_not_ready and not result["ready"] else 0

def cmd_closure_readiness_verify(args):
    result=verify_release_readiness_bundle(args.bundle_dir)
    _maybe_write_report(result,args.output); _print_json(result)
    return 1 if args.fail_on_error and not result["success"] else 0

def cmd_formal(args):
    cfg=FormalConfig(sources=args.sources,top=args.top,out_dir=args.out_dir,sequence_depth=args.depth,timeout_seconds=args.timeout,induction=args.induction,induction_maxsteps=args.maxsteps,set_assumes=not args.no_assumes)
    result=run_formal(cfg,dry_run=args.dry_run); _print_json(result); return 0 if result.get("success",False) else 1


def cmd_eco_run(args):
    report=load_report(args.report_file); plan=plan_eco(report,setup_target=args.setup_target,hold_target=args.hold_target,max_utilization=args.max_utilization,recover_power=args.recover_power,source=args.report_file)
    cfg=OpenROADECOConfig(database=args.database,liberties=args.liberty,sdc=args.sdc,out_dir=args.out_dir,propagated_clocks=not args.no_propagated_clocks)
    result=run_openroad_eco(cfg,plan,dry_run=args.dry_run); _print_json(result); return 0 if result.get("success",False) else 1

def cmd_stageflow_plan(args):
    report=plan_stageflow(
        args.config, resume=not args.no_resume, force=bool(args.force),
        from_stage=args.from_stage, to_stage=args.to_stage,
    )
    _print_json(report)
    return 0

def cmd_stageflow_run(args):
    limits={}
    for item in (args.resource_limit or []):
        if "=" not in item:
            raise ValueError("--resource-limit must use GROUP=N")
        group,value=item.split("=",1)
        group=group.strip()
        if not group:
            raise ValueError("--resource-limit group must not be empty")
        count=int(value)
        if count < 1:
            raise ValueError("--resource-limit value must be >= 1")
        limits[group]=count
    report=run_stageflow(
        args.config, resume=not args.no_resume, force=bool(args.force),
        from_stage=args.from_stage, to_stage=args.to_stage,
        jobs=args.jobs, resource_limits=limits or None, timeline_html=args.timeline_html,
    )
    _print_json(report)
    return 0 if report.get("success",False) else 1

def build_parser():
    parser=argparse.ArgumentParser(prog="openeda",description="OpenEDA ASIC tool-suite controller")
    parser.add_argument("--version",action="version",version=__version__); sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("info",help="discover installed EDA backends"); p.set_defaults(func=cmd_info)
    p=sub.add_parser("doctor",help="machine-readable environment readiness report"); p.set_defaults(func=cmd_doctor)
    p=sub.add_parser("backends",help="inspect registered EDA backends"); bs=p.add_subparsers(dest="backends_command",required=True)
    q=bs.add_parser("list",help="list built-in and optionally installed plugin backends"); q.add_argument("--load-plugins",action="store_true"); q.set_defaults(func=cmd_backends_list)
    p=sub.add_parser("stats"); p.add_argument("file"); p.set_defaults(func=cmd_stats)
    p=sub.add_parser("lint"); p.add_argument("file"); p.set_defaults(func=cmd_lint)
    p=sub.add_parser("netlist"); p.add_argument("file"); p.add_argument("--show-order",action="store_true"); p.add_argument("--graph-json"); p.add_argument("--dot"); p.set_defaults(func=cmd_netlist)
    p=sub.add_parser("netlist-diff",help="structurally compare two logical netlist views for ECO/debug provenance"); p.add_argument("baseline"); p.add_argument("current"); p.add_argument("--baseline-top"); p.add_argument("--current-top"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_netlist_diff)
    p=sub.add_parser("yosys-import"); p.add_argument("file"); p.add_argument("-o","--output",required=True); p.add_argument("--top"); p.set_defaults(func=cmd_yosys_import)
    p=sub.add_parser("liberty-import"); p.add_argument("file"); p.add_argument("-o","--output"); p.add_argument("--show-cells",action="store_true"); p.set_defaults(func=cmd_liberty_import)
    p=sub.add_parser("liberty-power",help="lookup Liberty internal/leakage power characterization for one cell"); p.add_argument("file"); p.add_argument("--cell",required=True); p.add_argument("--input-slew",type=float,default=0.0); p.add_argument("--output-load",type=float,default=0.0); p.add_argument("--pin-value",action="append",help="PIN=0/1; evaluate conditional internal-power arcs"); p.set_defaults(func=cmd_liberty_power)
    p=sub.add_parser("sdc-check",help="parse advanced SDC and optionally validate objects against a netlist"); p.add_argument("file"); p.add_argument("--netlist"); p.set_defaults(func=cmd_sdc_check)
    p=sub.add_parser("scenarios",help="deterministic mode x corner scenario execution"); ss=p.add_subparsers(dest="scenarios_command",required=True)
    q=ss.add_parser("list",help="expand scenario IDs without running timing"); q.add_argument("config"); q.set_defaults(func=cmd_scenarios_list)
    q=ss.add_parser("run",help="run built-in STA for configured scenarios with deterministic optional parallelism"); q.add_argument("config"); q.add_argument("--jobs",type=int); q.add_argument("--mode",action="append",help="run only this mode; repeatable"); q.add_argument("--corner",action="append",help="run only this corner; repeatable"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_scenarios_run)
    p=sub.add_parser("constraint-coverage",help="report structural SDC coverage of sequential endpoints, clocks and I/O delays"); p.add_argument("--netlist",required=True); p.add_argument("--lib",required=True); p.add_argument("--sdc",required=True); p.add_argument("--top"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_constraint_coverage)
    p=sub.add_parser("exceptions-report",help="audit false-path/multicycle selector effectiveness for dead, broad and duplicate exceptions"); p.add_argument("--netlist",required=True); p.add_argument("--lib",required=True); p.add_argument("--sdc",required=True); p.add_argument("--top"); p.add_argument("--broad-fraction",type=float,default=0.25); p.add_argument("-o","--output"); p.set_defaults(func=cmd_exceptions_report)
    p=sub.add_parser("design-check",help="cross-check logical, timing, physical, parasitic and SDC design views"); p.add_argument("--netlist",required=True); p.add_argument("--lib"); p.add_argument("--lef"); p.add_argument("--def",dest="def_file"); p.add_argument("--spef"); p.add_argument("--sdc"); p.add_argument("--top"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_design_check)
    p=sub.add_parser("correlate-timing",help="compare canonical timing metrics/path slacks between two measured reports"); p.add_argument("candidate"); p.add_argument("reference"); p.add_argument("--slack-tolerance",type=float,default=0.02); p.add_argument("--path-tolerance",type=float,default=0.02); p.add_argument("-o","--output"); p.set_defaults(func=cmd_correlate_timing)
    p=sub.add_parser("scan-insert",help="replace flops with a scan-cell variant and stitch scan chains"); p.add_argument("netlist"); p.add_argument("--spec",required=True); p.add_argument("-o","--output",required=True); p.add_argument("--chains",type=int,default=1); p.add_argument("--scan-in",default="scan_in"); p.add_argument("--scan-out",default="scan_out"); p.add_argument("--scan-enable",default="scan_enable"); p.add_argument("--verilog-output"); p.set_defaults(func=cmd_scan_insert)
    p=sub.add_parser("atpg",help="generate ATPG patterns for stuck-at, transition, bridging, or explicit path-delay faults"); p.add_argument("netlist"); p.add_argument("--logic-lib"); p.add_argument("--scan-spec"); p.add_argument("--fault-model",choices=["stuck_at","transition","bridging","path_delay"],default="stuck_at"); p.add_argument("--path",action="append",default=[],help="ordered comma-separated net path for path-delay ATPG; repeatable"); p.add_argument("--bridge-pair",action="append",default=[],help="explicit bridging candidate NET_A,NET_B (repeatable)"); p.add_argument("--max-bridge-pairs",type=int,default=256); p.add_argument("--exclude-input",action="append",default=[],help="exclude a primary input from ATPG controllable bits (repeatable; useful for clocks/resets)"); p.add_argument("--max-exhaustive-inputs",type=int,default=12); p.add_argument("--max-patterns",type=int,default=4096); p.add_argument("--seed",type=int,default=1); p.add_argument("--min-coverage",type=float,default=100.0); p.add_argument("-o","--report"); p.set_defaults(func=cmd_atpg)
    p=sub.add_parser("scan-compress",help="plan analytical XOR scan decompression/compaction"); p.add_argument("--chains",type=int,required=True); p.add_argument("--input-channels",type=int,default=4); p.add_argument("--output-channels",type=int,default=4); p.add_argument("--seed",type=int,default=1); p.add_argument("--verilog-output"); p.add_argument("--module-name",default="openeda_scan_codec"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_scan_compress)
    p=sub.add_parser("fault-diagnose",help="rank candidate faults from an ATPG detection dictionary and failing pattern indices"); p.add_argument("atpg_report"); p.add_argument("--failing-pattern",action="append",required=True,help="index or comma-separated indices; repeatable"); p.add_argument("--top",type=int,default=20); p.add_argument("-o","--report"); p.set_defaults(func=cmd_fault_diagnose)
    p=sub.add_parser("jtag-plan",help="build IEEE 1149.1 boundary-scan architecture plan from netlist ports"); p.add_argument("netlist"); p.add_argument("--ir-length",type=int,default=4); p.add_argument("--exclude-port",action="append",default=[]); p.add_argument("--verilog-output"); p.add_argument("--module-name",default="openeda_jtag_tap"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_jtag_plan)
    p=sub.add_parser("tap-walk",help="simulate IEEE 1149.1 TAP state transitions for a TMS bit sequence"); p.add_argument("tms"); p.add_argument("--start",default="Test-Logic-Reset"); p.set_defaults(func=cmd_tap_walk)
    p=sub.add_parser("mbist-plan",help="generate March C- MBIST schedule from memory geometry JSON"); p.add_argument("memories"); p.add_argument("--verilog-dir",help="emit one controller skeleton per memory"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_mbist_plan)
    p=sub.add_parser("lbist-plan",help="plan deterministic PRPG/MISR logic BIST and optionally emit a synthesizable wrapper"); p.add_argument("--chains",type=int,required=True); p.add_argument("--patterns",type=int,default=1024); p.add_argument("--scan-length",type=int,default=1,help="shift cycles per LBIST pattern"); p.add_argument("--capture-cycles",type=int,default=1,help="capture cycles per LBIST pattern"); p.add_argument("--prpg-width",type=int,default=16); p.add_argument("--misr-width",type=int,default=16); p.add_argument("--prpg-taps",help="comma-separated one-based polynomial exponents"); p.add_argument("--misr-taps",help="comma-separated one-based polynomial exponents"); p.add_argument("--prpg-seed",type=lambda x:int(x,0),default=1); p.add_argument("--misr-seed",type=lambda x:int(x,0),default=0); p.add_argument("--verilog-output"); p.add_argument("--module-name",default="openeda_lbist"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_lbist_plan)
    p=sub.add_parser("saif-info",help="parse SAIF switching activity including hierarchy"); p.add_argument("file"); p.add_argument("--frequency",type=float); p.set_defaults(func=cmd_saif)
    p=sub.add_parser("hier-power",help="estimate hierarchical power from SAIF and an explicit per-scope capacitance map"); p.add_argument("--saif",required=True); p.add_argument("--cap-map",required=True); p.add_argument("--static-map"); p.add_argument("--voltage",type=float,required=True); p.add_argument("--frequency",type=float,required=True); p.add_argument("--default-activity",type=float,default=0.1); p.set_defaults(func=cmd_hier_power)
    p=sub.add_parser("cap-map",help="derive hierarchical capacitance/leakage map from netlist + Liberty and optional SPEF"); p.add_argument("netlist"); p.add_argument("--lib",required=True); p.add_argument("--spef"); p.add_argument("--separator",default="/"); p.add_argument("--root-scope"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_cap_map)
    p=sub.add_parser("plugin-info",help="inspect an explicitly selected OpenEDA Python plugin"); p.add_argument("plugin"); p.set_defaults(func=cmd_plugin_info)
    p=sub.add_parser("plugin-run",help="run one explicitly selected plugin stage with content-addressed caching"); p.add_argument("plugin"); p.add_argument("--stage",required=True); p.add_argument("--config"); p.add_argument("--input",action="append"); p.add_argument("--project-dir",default="."); p.add_argument("--build-dir",default="build"); p.add_argument("--no-cache",action="store_true"); p.set_defaults(func=cmd_plugin_run)
    p=sub.add_parser("sta"); p.add_argument("netlist"); p.add_argument("--lib",required=True); g=p.add_mutually_exclusive_group(required=True); g.add_argument("--clock-period",type=float); g.add_argument("--sdc"); p.add_argument("--wire-delay",type=float,default=0.0); p.add_argument("--wire-delay-min",type=float); p.add_argument("--clock-port"); p.add_argument("--clock-uncertainty",type=float,default=0.0); p.add_argument("--input-delay",action="append"); p.add_argument("--output-delay",action="append"); p.add_argument("--input-slew",action="append",help="NAME=ns"); p.add_argument("--output-load",action="append",help="NAME=Liberty-capacitance-units"); p.add_argument("--clock-slew",type=float,default=0.0); p.add_argument("--case-analysis",action="append",help="TARGET=0/1; constrain a top port or instance/pin for conditional Liberty arcs"); p.add_argument("--spef"); p.add_argument("--spef-early-scale",type=float,default=0.5); p.add_argument("--spef-late-scale",type=float,default=1.0); p.add_argument("--si",action="store_true",help="use analytical SPEF coupling-aware early/late delays"); p.add_argument("--si-early-coupling-factor",type=float,default=0.0); p.add_argument("--si-late-coupling-factor",type=float,default=2.0); p.add_argument("--no-tables",action="store_true"); p.add_argument("--max-paths",type=int,default=10); p.add_argument("--crpr",action="store_true",help="enable common-path pessimism removal for register timing checks"); p.add_argument("--aocv",help="stage/distance-aware AOCV JSON profile"); ag=p.add_mutually_exclusive_group(); ag.add_argument("--aocv-distance-def",help="placed DEF used to derive per-net HPWL distance annotations"); ag.add_argument("--aocv-distance-map",help="precomputed JSON HPWL annotation map from aocv-distance-map"); p.add_argument("--report"); p.set_defaults(func=cmd_sta)
    p=sub.add_parser("spef-info",help="parse SPEF, coupling capacitance, and RC/SI delay estimates"); p.add_argument("file"); p.add_argument("--show-nets",action="store_true"); p.add_argument("--delays",action="store_true"); p.add_argument("--si-delays",action="store_true"); p.add_argument("--early-scale",type=float,default=0.5); p.add_argument("--late-scale",type=float,default=1.0); p.add_argument("--si-early-coupling-factor",type=float,default=0.0); p.add_argument("--si-late-coupling-factor",type=float,default=2.0); p.add_argument("--noise-voltage",type=float,help="run analytical capacitive noise screening at this VDD"); p.add_argument("--noise-threshold-fraction",type=float,default=0.3); p.add_argument("--noise-extra-load",type=float,default=0.0,help="extra victim load in farads"); p.set_defaults(func=cmd_spef)
    p=sub.add_parser("spef-coupling-rank",help="rank directional SPEF aggressor/victim coupling risk for early SI triage"); p.add_argument("file"); p.add_argument("--activity",help="JSON net activity map with values from 0 to 1"); p.add_argument("--top",type=int); p.add_argument("--minimum-coupling",type=float,default=0.0,help="minimum coupling capacitance in farads"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_spef_coupling_rank)

    p=sub.add_parser("distributed-si",help="distributed victim RC transient crosstalk screening from SPEF (not signoff SI)"); p.add_argument("file"); p.add_argument("--net",required=True); p.add_argument("--driver-node",required=True); p.add_argument("--receiver-node",required=True); p.add_argument("--driver-resistance",type=float,default=50.0,help="victim driver resistance in ohms"); p.add_argument("--victim-dc",type=float,default=0.0); p.add_argument("--aggressor-step",type=float,default=1.0); p.add_argument("--aggressor-rise",type=float,default=0.05,help="aggressor rise time in ns"); p.add_argument("--duration",type=float,default=1.0,help="simulation duration in ns"); p.add_argument("--timestep",type=float,default=0.005,help="time step in ns"); p.add_argument("--receiver-threshold",type=float); p.add_argument("-o","--output"); p.set_defaults(func=cmd_distributed_si)
    p=sub.add_parser("mmmc",help="run multi-mode multi-corner internal STA from JSON config"); p.add_argument("config"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_mmmc)
    p=sub.add_parser("synth",help="technology-aware Yosys synthesis"); p.add_argument("sources",nargs="+"); p.add_argument("--top",required=True); p.add_argument("--liberty"); p.add_argument("--out-dir",default="build/synth"); p.add_argument("--flatten",action="store_true"); p.add_argument("--delay-target-ps",type=int); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_synth)
    p=sub.add_parser("pnr",help="OpenROAD floorplan/place/CTS/route/RCX/signoff-prep flow"); p.add_argument("--netlist",required=True); p.add_argument("--top",required=True); p.add_argument("--sdc",required=True); p.add_argument("--pdk",required=True); p.add_argument("--out-dir",default="build/pnr"); p.add_argument("--utilization",type=float,default=60.0); p.add_argument("--density",type=float,default=0.65); p.add_argument("--metal-fill-rules"); p.add_argument("--antenna-repair",action="store_true"); p.add_argument("--antenna-diode-cell"); p.add_argument("--antenna-iterations",type=int,default=2); p.add_argument("--antenna-ratio-margin",type=int,default=10); p.add_argument("--ir-drop",action="store_true"); p.add_argument("--ir-drop-net"); p.add_argument("--ir-drop-voltage",type=float); p.add_argument("--ir-drop-corner"); p.add_argument("--ir-drop-source-type",choices=["FULL","BUMPS","STRAPS"],default="FULL"); p.add_argument("--ir-drop-vsrc"); p.add_argument("--ir-drop-em",action="store_true"); p.add_argument("--power-report",action="store_true",help="emit OpenSTA Liberty-based power report"); p.add_argument("--power-vcd",help="VCD activity file for signoff power"); p.add_argument("--power-saif",help="SAIF activity file for signoff power"); p.add_argument("--power-input-activity",type=float,help="fallback input toggle activity when no VCD is supplied"); p.add_argument("--power-input-duty",type=float,help="fallback input duty cycle"); p.add_argument("--macro-place",action="store_true"); p.add_argument("--macro-target-util",type=float,default=0.25); p.add_argument("--macro-halo",type=float,nargs="+"); p.add_argument("--block-macro-channels",action="store_true"); p.add_argument("--openroad-dft",action="store_true",help="use OpenROAD scan replacement and post-placement scan-chain architecture"); p.add_argument("--dft-max-length",type=int); p.add_argument("--dft-max-chains",type=int); p.add_argument("--dft-clock-mixing",choices=["no_mix","clock_mix"],default="no_mix"); p.add_argument("--dft-scan-enable-pattern"); p.add_argument("--dft-scan-in-pattern"); p.add_argument("--dft-scan-out-pattern"); p.add_argument("--ssta-mode",choices=["scalar","normal","skew_normal"],default="scalar",help="OpenSTA LVF/SSTA mode"); p.add_argument("--ssta-quantile",type=float,default=3.0,help="SSTA target quantile in sigma"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_pnr)
    p=sub.add_parser("opensta",help="standalone OpenSTA timing/signoff and LVF/SSTA runner"); p.add_argument("--netlist",required=True); p.add_argument("--top",required=True); p.add_argument("--sdc",required=True); p.add_argument("--liberty",action="append",required=True,help="Liberty file (repeatable for multiple libraries/corners)"); p.add_argument("--spef"); p.add_argument("--out-dir",default="build/opensta"); p.add_argument("--ssta-mode",choices=["scalar","normal","skew_normal"],default="scalar"); p.add_argument("--ssta-quantile",type=float,default=3.0); g=p.add_mutually_exclusive_group(); g.add_argument("--power-vcd"); g.add_argument("--power-saif"); p.add_argument("--power-report",action="store_true"); p.add_argument("--max-paths",type=int,default=10); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_opensta)
    p=sub.add_parser("equiv",help="Yosys RTL/netlist formal equivalence"); p.add_argument("golden"); p.add_argument("revised"); p.add_argument("--top",required=True); p.add_argument("--out-dir",default="build/equiv"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_equiv)
    p=sub.add_parser("power",help="VCD/SAIF activity + first-order dynamic power estimate"); p.add_argument("--voltage",type=float,required=True); p.add_argument("--frequency",type=float,required=True); p.add_argument("--capacitance",type=float,required=True,help="effective switched capacitance in farads"); p.add_argument("--activity",type=float,default=0.1); p.add_argument("--static",type=float,default=0.0); g=p.add_mutually_exclusive_group(); g.add_argument("--vcd"); g.add_argument("--saif"); p.add_argument("--use-activity-file",action="store_true"); p.add_argument("--use-vcd-activity",dest="use_activity_file",action="store_true",help=argparse.SUPPRESS); p.set_defaults(func=cmd_power)
    p=sub.add_parser("pdk-info"); p.add_argument("file"); p.add_argument("--validate",action="store_true"); p.set_defaults(func=cmd_pdk_info)
    p=sub.add_parser("pdk-corners",help="show timing/RC corners declared by a PDK manifest"); p.add_argument("file"); p.set_defaults(func=cmd_pdk_corners)
    p=sub.add_parser("pnr-metrics",help="parse OpenROAD timing/area/DRC/antenna/IR reports"); p.add_argument("pnr_dir"); p.add_argument("--supply-voltage",type=float); p.set_defaults(func=cmd_pnr_metrics)
    p=sub.add_parser("pdk-check",help="validate required PDK views and paths"); p.add_argument("file"); p.set_defaults(func=cmd_pdk_check)
    p=sub.add_parser("sky130-detect",help="discover an open_pdks SKY130 installation"); p.add_argument("--root"); p.add_argument("--variant",default="sky130A"); p.add_argument("--scl",default="sky130_fd_sc_hd"); p.add_argument("--corner",default="tt_025C_1v80"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_sky130_detect)
    p=sub.add_parser("sky130-init",help="create a runnable SKY130 RTL-to-GDS workspace"); p.add_argument("--source",required=True); p.add_argument("--top",required=True); p.add_argument("--clock",required=True); p.add_argument("--period",type=float,required=True,help="clock period in ns"); p.add_argument("--root"); p.add_argument("--variant",default="sky130A"); p.add_argument("--scl",default="sky130_fd_sc_hd"); p.add_argument("--corner",default="tt_025C_1v80"); p.add_argument("--out-dir",default="openeda-sky130"); p.add_argument("--dry-run",action="store_true",help="generate a workspace whose external backend stages only emit scripts"); p.set_defaults(func=cmd_sky130_init)
    p=sub.add_parser("gf180-detect",help="discover an open_pdks GF180MCU installation"); p.add_argument("--root"); p.add_argument("--variant",default="gf180mcuD"); p.add_argument("--scl",default="gf180mcu_fd_sc_mcu7t5v0"); p.add_argument("--corner",default="tt_025C_5v00"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_gf180_detect)
    p=sub.add_parser("gf180-init",help="create a runnable GF180MCU RTL-to-GDS workspace"); p.add_argument("--source",required=True); p.add_argument("--top",required=True); p.add_argument("--clock",required=True); p.add_argument("--period",type=float,required=True,help="clock period in ns"); p.add_argument("--root"); p.add_argument("--variant",default="gf180mcuD"); p.add_argument("--scl",default="gf180mcu_fd_sc_mcu7t5v0"); p.add_argument("--corner",default="tt_025C_5v00"); p.add_argument("--out-dir",default="openeda-gf180"); p.add_argument("--dry-run",action="store_true",help="generate a workspace whose external backend stages only emit scripts"); p.set_defaults(func=cmd_gf180_init)
    p=sub.add_parser("asap7-detect",help="discover the public ASAP7 platform inside OpenROAD-flow-scripts"); p.add_argument("--root",required=True); p.add_argument("-o","--output"); p.set_defaults(func=cmd_asap7_detect)
    p=sub.add_parser("ihp-detect",help="discover the public IHP SG13G2 platform inside OpenROAD-flow-scripts"); p.add_argument("--root",required=True); p.add_argument("-o","--output"); p.set_defaults(func=cmd_ihp_detect)
    p=sub.add_parser("asap7-init",help="create an OpenEDA workspace from the public ORFS ASAP7 platform"); p.add_argument("--source",required=True); p.add_argument("--top",required=True); p.add_argument("--clock",required=True); p.add_argument("--period",type=float,required=True); p.add_argument("--root",required=True); p.add_argument("--out-dir",default="openeda-asap7"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_asap7_init)
    p=sub.add_parser("ihp-init",help="create an OpenEDA workspace from the public ORFS IHP SG13G2 platform"); p.add_argument("--source",required=True); p.add_argument("--top",required=True); p.add_argument("--clock",required=True); p.add_argument("--period",type=float,required=True); p.add_argument("--root",required=True); p.add_argument("--out-dir",default="openeda-ihp-sg13g2"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_ihp_init)
    p=sub.add_parser("streamout",help="KLayout DEF/LEF to GDS/OASIS stream-out"); p.add_argument("--def",dest="def_file",required=True); p.add_argument("--pdk",required=True); p.add_argument("-o","--output",required=True); p.add_argument("--out-dir",default="build/streamout"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_streamout)
    p=sub.add_parser("magic-extract",help="Magic GDS-to-SPICE extraction for LVS"); p.add_argument("layout"); p.add_argument("--rcfile",required=True); p.add_argument("--top",required=True); p.add_argument("-o","--output",required=True); p.add_argument("--out-dir",default="build/signoff/magic"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_magic_extract)
    p=sub.add_parser("qor",help="summarize quality-of-results from an OpenEDA flow report"); p.add_argument("report"); p.set_defaults(func=cmd_qor)
    p=sub.add_parser("qor-compare",help="compare two OpenEDA flow/QoR reports"); p.add_argument("baseline"); p.add_argument("current"); p.set_defaults(func=cmd_qor_compare)
    p=sub.add_parser("qor-history",help="append a report to a JSONL QoR history and compare with the previous run"); p.add_argument("history"); p.add_argument("report"); p.add_argument("--label"); p.set_defaults(func=cmd_qor_history)
    p=sub.add_parser("qor-history-show",help="read a QoR history JSONL file"); p.add_argument("history"); p.set_defaults(func=cmd_qor_history_show)
    p=sub.add_parser("qor-dashboard",help="generate a standalone HTML dashboard from QoR history JSONL"); p.add_argument("history"); p.add_argument("-o","--output",required=True); p.add_argument("--title",default="OpenEDA QoR Dashboard"); p.set_defaults(func=cmd_qor_dashboard)
    p=sub.add_parser("html-report"); p.add_argument("report"); p.add_argument("-o","--output",required=True); p.set_defaults(func=cmd_html)
    p=sub.add_parser("cdc-check",help="structural CDC/RDC screening with optional waivers and reconvergence checks"); p.add_argument("netlist"); p.add_argument("--lib",required=True); p.add_argument("--sdc",required=True); p.add_argument("--waivers"); p.add_argument("--no-reconvergence",action="store_true"); p.add_argument("--no-async-inputs",action="store_true"); p.add_argument("--fail-on-unsafe",action="store_true"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_cdc_check)
    p=sub.add_parser("cdc-protocol",help="audit CDC crossings against coherent-bus, Gray, handshake, or bundled-data protocol intent"); p.add_argument("netlist"); p.add_argument("--lib",required=True); p.add_argument("--sdc",required=True); p.add_argument("--intent",required=True); p.add_argument("--no-async-inputs",action="store_true"); p.add_argument("--require-complete-coverage",action="store_true",help="require every crossing to match exactly one protocol intent"); p.add_argument("--fail-on-error",action="store_true"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_cdc_protocol)
    p=sub.add_parser("cdc-temporal",help="dynamically audit Gray, handshake, and bundled-data temporal CDC properties from a VCD trace"); p.add_argument("vcd"); p.add_argument("--intent",required=True); p.add_argument("--fail-on-error",action="store_true"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_cdc_temporal)
    p=sub.add_parser("rdc-check",help="reset-intent analysis with structural synchronized-deassertion evidence"); p.add_argument("netlist"); p.add_argument("--lib",required=True); p.add_argument("--sdc",required=True); p.add_argument("--intent",required=True); p.add_argument("--fail-on-unsafe",action="store_true"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_rdc_check)
    p=sub.add_parser("rdc-temporal",help="dynamically audit reset pulse width, synchronized deassertion and reset sequencing from VCD"); p.add_argument("vcd"); p.add_argument("--intent",required=True); p.add_argument("--fail-on-error",action="store_true"); p.add_argument("-o","--report"); p.set_defaults(func=cmd_rdc_temporal)
    p=sub.add_parser("memory-repair",help="exact spare-row/spare-column BIRA/BISR planning from SRAM failure maps"); p.add_argument("spec"); p.add_argument("--fail-on-unrepairable",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_memory_repair)
    p=sub.add_parser("eco-plan",help="plan incremental OpenROAD timing/routability ECO actions from a flow/QoR report"); p.add_argument("report_file"); p.add_argument("--setup-target",type=float,default=0.0); p.add_argument("--hold-target",type=float,default=0.0); p.add_argument("--max-utilization",type=float,default=0.85); p.add_argument("--recover-power",type=float,default=0.0); p.add_argument("--tcl"); p.add_argument("--write-prefix"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_eco_plan)
    p=sub.add_parser("case-propagate",help="resolve SDC-style case values through combinational Liberty output functions"); p.add_argument("--netlist",required=True); p.add_argument("--lib",required=True); p.add_argument("--case",dest="case_analysis",action="append",default=[],help="TARGET=0/1; repeatable"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_case_propagate)
    p=sub.add_parser("formal-intent-pack",help="generate backend-neutral SVA checker modules from CDC/RDC temporal intent without claiming proof"); p.add_argument("--cdc-intent"); p.add_argument("--rdc-intent"); p.add_argument("--domain-clocks",help="JSON map from CDC domain names to HDL clock expressions"); p.add_argument("--bind-top",help="optional DUT top used to emit bind templates"); p.add_argument("-o","--output-dir",required=True); p.add_argument("--fail-on-unresolved",action="store_true"); p.set_defaults(func=cmd_formal_intent_pack)
    p=sub.add_parser("formal",help="prove SystemVerilog assertions with the Yosys SAT engine"); p.add_argument("sources",nargs="+"); p.add_argument("--top",required=True); p.add_argument("--out-dir",default="build/formal"); p.add_argument("--depth",type=int,default=20); p.add_argument("--timeout",type=int,default=0); p.add_argument("--induction",action="store_true"); p.add_argument("--maxsteps",type=int); p.add_argument("--no-assumes",action="store_true"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_formal)
    p=sub.add_parser("eco-run",help="run an incremental OpenROAD ECO session from an existing ODB and QoR report"); p.add_argument("report_file"); p.add_argument("--database",required=True); p.add_argument("--liberty",action="append",required=True); p.add_argument("--sdc",required=True); p.add_argument("--out-dir",default="build/eco"); p.add_argument("--setup-target",type=float,default=0.0); p.add_argument("--hold-target",type=float,default=0.0); p.add_argument("--max-utilization",type=float,default=0.85); p.add_argument("--recover-power",type=float,default=0.0); p.add_argument("--no-propagated-clocks",action="store_true"); p.add_argument("--dry-run",action="store_true"); p.set_defaults(func=cmd_eco_run)
    p=sub.add_parser("eco-iterate",help="evaluate measured ECO candidates with accept/rollback decisions"); p.add_argument("baseline"); p.add_argument("candidates",nargs="+"); p.add_argument("--setup-target",type=float,default=0.0); p.add_argument("--hold-target",type=float,default=0.0); p.add_argument("--max-iterations",type=int,default=10); p.add_argument("--min-improvement",type=float,default=1e-9); p.add_argument("--power-weight",type=float,default=0.0); p.add_argument("--congestion-weight",type=float,default=1.0); p.add_argument("--drc-weight",type=float,default=100.0); p.add_argument("-o","--output"); p.set_defaults(func=cmd_eco_iterate)
    p=sub.add_parser("dse-generate",help="generate floorplan/PPA design-space points"); p.add_argument("--utilizations",default="0.45,0.55,0.65"); p.add_argument("--aspect-ratios",default="0.8,1.0,1.2"); p.add_argument("--densities",default="0.55,0.65"); p.add_argument("--clock-periods",default="10.0"); p.add_argument("--limit",type=int); p.add_argument("-o","--output"); p.set_defaults(func=cmd_dse_generate)
    p=sub.add_parser("dse-rank",help="rank measured DSE results by timing feasibility and normalized PPA/congestion score"); p.add_argument("results"); p.add_argument("--timing-target",type=float,default=0.0); p.add_argument("--area-weight",type=float,default=1.0); p.add_argument("--power-weight",type=float,default=1.0); p.add_argument("--wirelength-weight",type=float,default=0.5); p.add_argument("--congestion-weight",type=float,default=1.0); p.add_argument("-o","--output"); p.set_defaults(func=cmd_dse_rank)
    p=sub.add_parser("dse-pareto",help="compute a multi-objective Pareto front from measured DSE results"); p.add_argument("results"); p.add_argument("--config",help="JSON containing objectives and hard constraints"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_dse_pareto)
    p=sub.add_parser("timing-dashboard",help="generate an interactive standalone HTML timing-path explorer"); p.add_argument("report_file"); p.add_argument("-o","--output",required=True); p.add_argument("--title",default="OpenEDA Timing Explorer"); p.set_defaults(func=cmd_timing_dashboard)

    p=sub.add_parser("timing-path-svg",help="render one top timing path as standalone SVG"); p.add_argument("report_file"); p.add_argument("-o","--output",required=True); p.add_argument("--path-index",type=int,default=0); p.add_argument("--title",default="OpenEDA Timing Path"); p.set_defaults(func=cmd_timing_path_svg)
    p=sub.add_parser("timing-waveform",help="render an explanatory setup/hold timing waveform from a timing report"); p.add_argument("report_file"); p.add_argument("-o","--output",required=True,help="SVG output"); p.add_argument("--json-output",help="optional machine-readable waveform JSON"); p.add_argument("--path-index",type=int,default=0); p.add_argument("--clock-period",type=float); p.add_argument("--launch-edge",type=float,default=0.0); p.add_argument("--capture-edge",type=float); p.add_argument("--setup",type=float,default=0.0); p.add_argument("--hold",type=float,default=0.0); p.add_argument("--uncertainty",type=float,default=0.0); p.add_argument("--title",default="OpenEDA Timing Waveform"); p.set_defaults(func=cmd_timing_waveform)
    p=sub.add_parser("env-profile",help="capture or compare reproducible environment/tool profiles"); es=p.add_subparsers(dest="env_profile_command",required=True)
    q=es.add_parser("capture",help="capture Python/platform/OpenEDA/tool versions"); q.add_argument("-o","--output",required=True); q.add_argument("--no-tool-versions",action="store_true"); q.set_defaults(func=cmd_env_profile_capture)
    q=es.add_parser("compare",help="compare two environment profiles"); q.add_argument("baseline"); q.add_argument("current"); q.add_argument("--fail-on-change",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_env_profile_compare)
    p=sub.add_parser("repro-bundle",help="generate a reproducibility handoff bundle and Containerfile skeleton from an environment profile"); p.add_argument("profile"); p.add_argument("-o","--output-dir",required=True); p.add_argument("--wheel",help="optional OpenEDA wheel to copy into the bundle"); p.add_argument("--base-image",help="override generated Python base image"); p.set_defaults(func=cmd_repro_bundle)
    p=sub.add_parser("units-convert",help="safely convert EDA engineering units"); p.add_argument("value",type=float); p.add_argument("from_unit",choices=available_units()); p.add_argument("to_unit",choices=available_units()); p.set_defaults(func=cmd_units_convert)
    p=sub.add_parser("lef-info",help="parse useful LEF technology/macro metadata"); p.add_argument("file"); p.add_argument("--full",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_lef_info)
    p=sub.add_parser("def-info",help="parse useful DEF floorplan/placement/connectivity metadata"); p.add_argument("file"); p.add_argument("--full",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_def_info)
    p=sub.add_parser("aocv-distance-map",help="derive per-net HPWL distance annotations from placed DEF for distance-aware AOCV"); p.add_argument("def_file"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_aocv_distance_map)
    p=sub.add_parser("physical-analyze",help="analytical DEF/LEF floorplan, placement and congestion screening"); p.add_argument("--def",dest="def_file",required=True); p.add_argument("--lef"); p.add_argument("--grid-x",type=int,default=10); p.add_argument("--grid-y",type=int,default=10); p.add_argument("-o","--output"); p.set_defaults(func=cmd_physical_analyze)
    p=sub.add_parser("flow-graph",help="generate a standalone HTML/SVG flow DAG from a machine report"); p.add_argument("report"); p.add_argument("-o","--output",required=True); p.add_argument("--title",default="OpenEDA Flow Graph"); p.set_defaults(func=cmd_flow_graph)
    p=sub.add_parser("clock-tree-check",help="analyze explicit clock-tree latency, skew, depth and fanout (not CTS signoff)"); p.add_argument("spec"); p.add_argument("--max-skew",type=float,help="maximum allowed sink skew in ns"); p.add_argument("--max-fanout",type=int); p.add_argument("--max-latency",type=float,help="maximum allowed sink latency in ns"); p.add_argument("--fail-on-violation",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_clock_tree_check)
    p=sub.add_parser("ir-network",help="solve an analytical linear resistive DC power-grid network (not signoff IR/EM)"); p.add_argument("spec"); p.add_argument("--max-drop-percent",type=float); p.add_argument("--fail-on-violation",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_ir_network)
    p=sub.add_parser("power-intent-check",help="audit multi-voltage domain crossings, level shifters, isolation and retention from explicit power intent")
    p.add_argument("--netlist",required=True); p.add_argument("--intent",required=True,help="OpenEDA power-intent JSON")
    p.add_argument("--voltage-tolerance",type=float,default=1e-6); p.add_argument("--max-interface-depth",type=int,default=8)
    p.add_argument("--fail-on-error",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_power_intent_check)
    p=sub.add_parser("upf-info",help="inventory an explicit supported subset of IEEE 1801/UPF without claiming full semantic elaboration")
    p.add_argument("file"); p.add_argument("--fail-on-unsupported",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_upf_info)
    p=sub.add_parser("pdn-screen",help="analytical early power-grid/IR-drop screening (not signoff)"); p.add_argument("spec"); p.add_argument("--max-drop-percent",type=float); p.add_argument("--require-connectivity",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_pdn_screen)
    p=sub.add_parser("em-screen",help="analytical current-density/EM screening (not signoff)"); p.add_argument("file"); p.add_argument("--fail-on-violation",action="store_true"); p.add_argument("-o","--output"); p.set_defaults(func=cmd_em_screen)
    p=sub.add_parser("runs",help="SQLite QoR run database"); rs=p.add_subparsers(dest="runs_command",required=True)
    q=rs.add_parser("record",help="record a flow/QoR report"); q.add_argument("database"); q.add_argument("report"); q.add_argument("--label"); q.add_argument("--manifest"); q.set_defaults(func=cmd_runs_record)
    q=rs.add_parser("list",help="list recorded runs"); q.add_argument("database"); q.add_argument("--limit",type=int,default=50); q.set_defaults(func=cmd_runs_list)
    q=rs.add_parser("show",help="show one recorded run"); q.add_argument("database"); q.add_argument("id",type=int); q.set_defaults(func=cmd_runs_show)
    q=rs.add_parser("compare",help="compare two recorded runs and optionally apply regression thresholds"); q.add_argument("database"); q.add_argument("baseline",type=int); q.add_argument("current",type=int); q.add_argument("--thresholds"); q.set_defaults(func=cmd_runs_compare)
    p=sub.add_parser("manifest",help="verify and compare reproducible OpenEDA run manifests"); ms=p.add_subparsers(dest="manifest_command",required=True)
    q=ms.add_parser("verify",help="re-hash recorded config, inputs and artifacts and report tampering/missing files"); q.add_argument("manifest"); q.add_argument("--no-inputs",action="store_true"); q.add_argument("--no-artifacts",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_manifest_verify)
    q=ms.add_parser("diff",help="compare environment, tool, input and artifact provenance between two manifests"); q.add_argument("baseline"); q.add_argument("current"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_manifest_diff)
    p=sub.add_parser("closure",help="build and compare a unified cross-analysis closure ledger"); cs=p.add_subparsers(dest="closure_command",required=True)
    q=cs.add_parser("build",help="normalize OpenEDA reports into stable issues with auditable project-wide waivers"); q.add_argument("reports",nargs="+"); q.add_argument("--waivers",help="JSON closure waiver database"); q.add_argument("--as-of",help="ISO date used for waiver expiry checks"); q.add_argument("--html",help="optional standalone HTML closure dashboard"); q.add_argument("--title",default="OpenEDA Closure Ledger"); q.add_argument("--fail-on-open-error",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_build)
    q=cs.add_parser("diff",help="compare two closure ledgers as NEW/RESOLVED/PERSISTENT issues"); q.add_argument("baseline"); q.add_argument("current"); q.add_argument("--fail-on-new-error",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_diff)
    q=cs.add_parser("triage",help="assign closure ownership, deterministic priority, and NEW/PERSISTENT state"); q.add_argument("ledger"); q.add_argument("--assignments",help="JSON ownership/priority assignment rules"); q.add_argument("--baseline",help="optional baseline closure ledger used to classify NEW/PERSISTENT issues"); q.add_argument("--html",help="optional standalone HTML triage dashboard"); q.add_argument("--title",default="OpenEDA Closure Triage"); q.add_argument("--fail-on-assignment-conflict",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_triage)
    q=cs.add_parser("gate",help="evaluate a closure triage report against an auditable CI/project policy"); q.add_argument("triage"); q.add_argument("--policy",required=True,help="JSON closure policy"); q.add_argument("--report-only",action="store_true",help="always return success while still reporting failed checks"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_gate)
    q=cs.add_parser("history",help="track stable closure issues across dated snapshots with aging/reopen statistics"); q.add_argument("snapshots",nargs="+"); q.add_argument("--html",help="optional standalone closure-history dashboard"); q.add_argument("--title",default="OpenEDA Closure History"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_history)
    q=cs.add_parser("history-gate",help="apply aging/persistence/reopen policy to a closure-history report"); q.add_argument("history"); q.add_argument("--policy",required=True); q.add_argument("--report-only",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_history_gate)
    q=cs.add_parser("export",help="export a closure ledger/triage report to SARIF, JUnit XML and/or Markdown"); q.add_argument("report"); q.add_argument("--sarif"); q.add_argument("--junit"); q.add_argument("--markdown"); q.add_argument("--failure-threshold",default="ERROR",choices=["INFO","WARNING","ERROR","FATAL","info","warning","error","fatal"]); q.add_argument("-o","--output",help="optional JSON export manifest"); q.set_defaults(func=cmd_closure_export)
    q=cs.add_parser("readiness",help="aggregate closure/integrity evidence into an auditable release-readiness verdict and optional evidence bundle"); q.add_argument("evidence",nargs="+",help="JSON evidence reports such as closure/history gates, manifest verification, or environment diff"); q.add_argument("--artifact",action="append",default=[],help="release artifact to hash/copy into the evidence bundle; repeatable"); q.add_argument("--policy",help="JSON release-readiness policy"); q.add_argument("--bundle-dir",help="optional output directory containing copied evidence/artifacts plus integrity manifest"); q.add_argument("--markdown",help="optional Markdown readiness summary"); q.add_argument("--fail-on-not-ready",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_readiness)
    q=cs.add_parser("readiness-verify",help="re-hash a release-readiness evidence bundle and detect tampering/missing files"); q.add_argument("bundle_dir"); q.add_argument("--fail-on-error",action="store_true"); q.add_argument("-o","--output"); q.set_defaults(func=cmd_closure_readiness_verify)
    p=sub.add_parser("stageflow",help="run the v3.4 StageSpec/FlowEngine migration path for framework-native project stages"); sf=p.add_subparsers(dest="stageflow_command",required=True)
    q=sf.add_parser("plan",help="explain StageFlow DAG/cache actions without executing stages"); q.add_argument("config"); q.add_argument("--from",dest="from_stage"); q.add_argument("--to",dest="to_stage"); q.add_argument("--force",action="store_true"); q.add_argument("--no-resume",action="store_true"); q.set_defaults(func=cmd_stageflow_plan)
    q=sf.add_parser("run",help="execute migrated framework-native project stages through FlowEngine"); q.add_argument("config"); q.add_argument("--from",dest="from_stage"); q.add_argument("--to",dest="to_stage"); q.add_argument("--force",action="store_true"); q.add_argument("--no-resume",action="store_true"); q.add_argument("--jobs",type=int,help="parallel StageSpec workers; >1 enables the v3.5 DAG scheduler"); q.add_argument("--resource-limit",action="append",help="GROUP=N concurrency limit for a StageSpec resource group; repeatable"); q.add_argument("--timeline-html",help="write a self-contained StageFlow execution timeline HTML"); q.set_defaults(func=cmd_stageflow_run)
    p=sub.add_parser("flow",help="run complete project JSON flow"); p.add_argument("config"); p.set_defaults(func=cmd_flow)
    return parser

def main():
    parser=build_parser(); args=parser.parse_args()
    try: return args.func(args)
    except FileNotFoundError as exc: print(f"error: {exc}",file=sys.stderr); return 2
    except (ValueError,json.JSONDecodeError) as exc: print(f"error: {exc}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
