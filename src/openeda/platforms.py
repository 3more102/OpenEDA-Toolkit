from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json

from .pdk import PDKManifest


@dataclass
class ORFSPlatformDiscovery:
    platform: str
    root: str | None
    success: bool
    manifest: PDKManifest | None
    missing: list[str]

    def to_dict(self) -> dict:
        d=asdict(self); d["manifest"] = self.manifest.to_dict() if self.manifest else None; return d


def _find_orfs_platform(root: str | Path | None, name: str) -> Path | None:
    candidates=[]
    if root:
        r=Path(root).expanduser().resolve(); candidates += [r, r/"flow"/"platforms"/name, r/"platforms"/name]
    for p in candidates:
        if p.name == name and p.is_dir(): return p
        q=p/"flow"/"platforms"/name
        if q.is_dir(): return q
        q=p/"platforms"/name
        if q.is_dir(): return q
    return None


def discover_asap7(root: str | Path | None) -> ORFSPlatformDiscovery:
    p=_find_orfs_platform(root,"asap7")
    if p is None: return ORFSPlatformDiscovery("asap7",None,False,None,["platform directory"])
    tech=p/"lef"/"asap7_tech_1x_201209.lef"
    lefs=sorted(str(x) for x in (p/"lef").glob("*.lef") if x != tech)
    libs=sorted(str(x) for x in (p/"lib").rglob("*.lib")) + sorted(str(x) for x in (p/"lib").rglob("*.lib.gz"))
    missing=[]
    if not tech.exists(): missing.append(str(tech))
    if not lefs: missing.append("cell LEF")
    if not libs: missing.append("Liberty")
    manifest=PDKManifest(
        name="ASAP7 (OpenROAD-flow-scripts)", family="asap7", variant="asap7", standard_cell_library="ASAP7-RVT",
        lefs=[str(tech)] + lefs if tech.exists() else lefs, liberties=libs, site="asap7sc7p5t",
        tech_lef=str(tech) if tech.exists() else None, cell_lef=lefs[0] if lefs else None,
        layers={"horizontal_pin":"M4","vertical_pin":"M5","min_routing":"M2","max_routing":"M7","signal_rc":"M2","clock_rc":"M4"},
        pdn_tcl=str(p/"openRoad"/"pdn"/"grid_strategy-M1-M2-M5-M6.tcl") if (p/"openRoad"/"pdn"/"grid_strategy-M1-M2-M5-M6.tcl").exists() else None,
        klayout_tech=str(p/"KLayout"/"asap7.lyt") if (p/"KLayout"/"asap7.lyt").exists() else None,
        drc_deck=str(p/"drc"/"asap7.lydrc") if (p/"drc"/"asap7.lydrc").exists() else None,
        macro_layouts=sorted(str(x) for x in (p/"gds").glob("*.gds")),
        voltage=0.70, power_net="VDD", ground_net="VSS",
        tap_cell="TAPCELL_ASAP7_75t_R",
        filler_cells=["FILLERxp5_ASAP7_75t_R","FILLER_ASAP7_75t_R","DECAPx1_ASAP7_75t_R","DECAPx2_ASAP7_75t_R","DECAPx4_ASAP7_75t_R","DECAPx6_ASAP7_75t_R","DECAPx10_ASAP7_75t_R"],
        tiehi_cell="TIEHIx1_ASAP7_75t_R", tiehi_port="H", tielo_cell="TIELOx1_ASAP7_75t_R", tielo_port="L",
        min_buf_cell="BUFx2_ASAP7_75t_R", min_buf_input="A", min_buf_output="Y",
        metadata={"source":"OpenROAD-flow-scripts public ASAP7 platform","process_nm":7,"manufacturable":False,"default_vt":"RVT"},
    )
    return ORFSPlatformDiscovery("asap7",str(p),not missing,manifest,missing)


def discover_ihp_sg13g2(root: str | Path | None) -> ORFSPlatformDiscovery:
    p=_find_orfs_platform(root,"ihp-sg13g2")
    if p is None: return ORFSPlatformDiscovery("ihp-sg13g2",None,False,None,["platform directory"])
    lefs=sorted(str(x) for x in p.rglob("*.lef"))
    libs=sorted(str(x) for x in p.rglob("*.lib"))
    missing=[]
    if not lefs: missing.append("LEF")
    if not libs: missing.append("Liberty")
    # IHP's open platform evolves; infer routing layer names from the public SG13G2 stack conservatively.
    manifest=PDKManifest(
        name="IHP SG13G2 (OpenROAD-flow-scripts)", family="ihp", variant="sg13g2", standard_cell_library="sg13g2_stdcell",
        lefs=lefs, liberties=libs, site="CoreSite",
        layers={"horizontal_pin":"Metal3","vertical_pin":"Metal2","min_routing":"Metal2","max_routing":"Metal5","signal_rc":"Metal2","clock_rc":"Metal3"},
        voltage=1.20, power_net="VDD", ground_net="VSS",
        pdn_tcl=str(p/"pdn.tcl") if (p/"pdn.tcl").exists() else None,
        rcx_rules=str(p/"rcx_patterns.rules") if (p/"rcx_patterns.rules").exists() else None,
        density_fill_rules=str(p/"fill.json") if (p/"fill.json").exists() else None,
        filler_cells=["sg13g2_fill_1","sg13g2_fill_2","sg13g2_decap_4","sg13g2_decap_8"],
        tiehi_cell="sg13g2_tiehi", tiehi_port="L_HI", tielo_cell="sg13g2_tielo", tielo_port="L_LO",
        min_buf_cell="sg13g2_buf_1", min_buf_input="A", min_buf_output="X",
        klayout_tech=str(p/"sg13g2.lyt") if (p/"sg13g2.lyt").exists() else None,
        drc_deck=str(p/"drc"/"sg13g2_minimal.lydrc") if (p/"drc"/"sg13g2_minimal.lydrc").exists() else None,
        timing_corners={
            "slow": str(p/"lib"/"sg13g2_stdcell_slow_1p08V_125C.lib"),
            "typical": str(p/"lib"/"sg13g2_stdcell_typ_1p20V_25C.lib"),
            "fast": str(p/"lib"/"sg13g2_stdcell_fast_1p32V_m40C.lib"),
        },
        macro_layouts=sorted(str(x) for x in (p/"gds").glob("*.gds")),
        metadata={"source":"OpenROAD-flow-scripts public ihp-sg13g2 platform","process_nm":130},
    )
    return ORFSPlatformDiscovery("ihp-sg13g2",str(p),not missing,manifest,missing)


def write_orfs_workspace(
    out_dir: str | Path, discovery: ORFSPlatformDiscovery, *, source: str | Path, top: str,
    clock_port: str, clock_period_ns: float, dry_run: bool = False,
) -> dict:
    """Create an OpenEDA workspace for a discovered ORFS public platform."""
    if not discovery.success or discovery.manifest is None:
        raise ValueError(f"{discovery.platform} discovery is not ready")
    out=Path(out_dir).resolve(); out.mkdir(parents=True,exist_ok=True)
    manifest=discovery.manifest
    pdk_json=manifest.write_json(out/f"{discovery.platform}.json")
    sdc=out/"constraints.sdc"
    sdc.write_text(
        f"create_clock -name {clock_port} -period {float(clock_period_ns):g} [get_ports {{{clock_port}}}]\n"
        f"set_clock_uncertainty 0.10 [get_clocks {{{clock_port}}}]\n", encoding="utf-8"
    )
    src=Path(source).resolve()
    density=0.60 if discovery.platform=="asap7" else 0.65
    project={
        "name":f"{top}-{discovery.platform}","top":top,"sources":[str(src)],"pdk":str(pdk_json),
        "build_dir":str(out/"build"),
        "synthesis":{"enabled":True,"flatten":True,"dry_run":dry_run},
        "physical":{"enabled":True,"dry_run":dry_run,"sdc":str(sdc),"utilization":45.0,"density":density},
        "streamout":{"enabled":True,"dry_run":dry_run,"output":str(out/"build/streamout/final.gds")},
        "report":str(out/"build/openeda-report.json"),"html_report":str(out/"build/openeda-report.html"),
    }
    project_json=out/"project.json"; project_json.write_text(json.dumps(project,indent=2)+"\n",encoding="utf-8")
    return {"success":True,"workspace":str(out),"project":str(project_json),"pdk":str(pdk_json),"sdc":str(sdc),"run":f"openeda flow {project_json}"}
