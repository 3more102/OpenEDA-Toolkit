from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import os

from .pdk import PDKManifest, validate_pdk_manifest


SKY130_HD_DONT_USE = [
    "sky130_fd_sc_hd__probe_p_8",
    "sky130_fd_sc_hd__probec_p_8",
    "sky130_fd_sc_hd__lpflow_*",
]


@dataclass
class Sky130Discovery:
    success: bool
    root: str | None
    variant: str
    standard_cell_library: str
    corner: str
    manifest: PDKManifest | None
    searched_roots: list[str]
    missing: list[str]

    def to_dict(self) -> dict:
        data = asdict(self)
        if self.manifest is not None:
            data["manifest"] = self.manifest.to_dict()
        return data


def _candidate_roots(explicit: str | Path | None = None) -> list[Path]:
    raw: list[str | Path] = []
    if explicit:
        raw.append(explicit)
    if os.environ.get("PDK_ROOT"):
        raw.append(os.environ["PDK_ROOT"])
    raw += ["/usr/share/pdk", "/usr/local/share/pdk", "~/.volare", "~/.ciel"]
    seen: set[str] = set()
    result: list[Path] = []
    for item in raw:
        p = Path(os.path.expanduser(os.path.expandvars(str(item)))).resolve()
        key = str(p)
        if key not in seen:
            seen.add(key)
            result.append(p)
    return result


def _pick_existing(base: Path, candidates: list[str]) -> Path | None:
    for rel in candidates:
        p = base / rel
        if p.exists():
            return p.resolve()
    return None


def _pick_glob(base: Path, patterns: list[str]) -> Path | None:
    for pattern in patterns:
        hits = sorted(base.glob(pattern))
        if hits:
            return hits[0].resolve()
    return None


def discover_sky130(
    root: str | Path | None = None,
    *,
    variant: str = "sky130A",
    standard_cell_library: str = "sky130_fd_sc_hd",
    corner: str = "tt_025C_1v80",
) -> Sky130Discovery:
    searched: list[str] = []
    pdk_dir: Path | None = None
    selected_root: Path | None = None

    # PDKPATH may point directly at sky130A, while PDK_ROOT points at its parent.
    direct = os.environ.get("PDKPATH")
    if direct:
        d = Path(os.path.expanduser(os.path.expandvars(direct))).resolve()
        searched.append(str(d))
        if (d / "libs.ref").is_dir() and (d / "libs.tech").is_dir():
            pdk_dir = d
            selected_root = d.parent

    if pdk_dir is None:
        for candidate in _candidate_roots(root):
            searched.append(str(candidate))
            d = candidate / variant
            if (d / "libs.ref").is_dir() and (d / "libs.tech").is_dir():
                pdk_dir = d.resolve()
                selected_root = candidate
                break
            # Accept an explicit root that already points to sky130A.
            if candidate.name == variant and (candidate / "libs.ref").is_dir():
                pdk_dir = candidate.resolve()
                selected_root = candidate.parent
                break

    if pdk_dir is None:
        return Sky130Discovery(False, None, variant, standard_cell_library, corner, None, searched, [f"{variant}/libs.ref", f"{variant}/libs.tech"])

    lib_base = pdk_dir / "libs.ref" / standard_cell_library
    tech_lef = _pick_existing(lib_base, [
        f"techlef/{standard_cell_library}.tlef",
        f"techlef/{standard_cell_library}__nom.tlef",
    ]) or _pick_glob(lib_base, ["techlef/*.tlef"])
    cell_lef = _pick_existing(lib_base, [f"lef/{standard_cell_library}.lef"]) or _pick_glob(lib_base, ["lef/*.lef"])
    liberty = _pick_existing(lib_base, [f"lib/{standard_cell_library}__{corner}.lib"]) or _pick_glob(lib_base, [f"lib/{standard_cell_library}__{corner}.lib", "lib/*tt*025C*1v80*.lib", "lib/*.lib"])
    timing_corners: dict[str, str] = {}
    lib_dir = lib_base / "lib"
    if lib_dir.is_dir():
        prefix = f"{standard_cell_library}__"
        for lib_file in sorted(lib_dir.glob("*.lib")):
            stem = lib_file.stem
            corner_name = stem[len(prefix):] if stem.startswith(prefix) else stem
            timing_corners[corner_name] = str(lib_file.resolve())
    gds = _pick_existing(lib_base, [f"gds/{standard_cell_library}.gds"]) or _pick_glob(lib_base, ["gds/*.gds"])
    spice = _pick_existing(lib_base, [f"spice/{standard_cell_library}.spice"]) or _pick_glob(lib_base, ["spice/*.spice"])
    verilog = _pick_existing(lib_base, [f"verilog/{standard_cell_library}.v"]) or _pick_glob(lib_base, ["verilog/*.v"])

    netgen_setup = _pick_existing(pdk_dir, [f"libs.tech/netgen/{variant}_setup.tcl"])
    klayout_tech = _pick_glob(pdk_dir, ["libs.tech/klayout/*.lyt", "libs.tech/klayout/tech/*.lyt"])
    magic_rcfile = _pick_existing(pdk_dir, [f"libs.tech/magic/{variant}.magicrc", "libs.tech/magic/sky130A.magicrc"])
    # open_pdks layouts vary by revision; discover rule files without assuming they exist.
    drc = _pick_glob(pdk_dir, ["libs.tech/klayout/drc/*.lydrc", "libs.tech/klayout/drc/*.drc"])
    rcx = _pick_existing(pdk_dir, [
        f"libs.tech/librelane/rules.openrcx.{variant}.nom",
        f"libs.tech/openlane/rules.openrcx.{variant}.nom.calibre",
        f"libs.tech/openlane/rules.openrcx.{variant}.nom.spef_extractor",
        "libs.tech/librelane/rcx_rules.info",
    ]) or _pick_glob(pdk_dir, [
        "libs.tech/librelane/*rcx*",
        "libs.tech/openlane/*rcx*nom*",
        "libs.tech/openroad/*rcx*.rules",
        "libs.tech/openroad/**/*rcx*.rules",
        "libs.tech/openroad/*ext*.rules",
    ])

    missing: list[str] = []
    for label, value in [("technology LEF", tech_lef), ("standard-cell LEF", cell_lef), ("Liberty", liberty)]:
        if value is None:
            missing.append(label)

    lefs = [str(x) for x in [tech_lef, cell_lef] if x]
    manifest = PDKManifest(
        name=f"SkyWater SKY130 {standard_cell_library}",
        family="sky130",
        variant=variant,
        standard_cell_library=standard_cell_library,
        lefs=lefs,
        liberties=[str(liberty)] if liberty else [],
        site="unithd",
        layers={
            "signal_rc": "met2",
            "clock_rc": "met5",
            "min_routing": "met1",
            "max_routing": "met5",
            "horizontal_pin": "met3",
            "vertical_pin": "met2",
        },
        rcx_rules=str(rcx) if rcx else None,
        drc_deck=str(drc) if drc else None,
        lvs_setup=str(netgen_setup) if netgen_setup else None,
        clock_buffers=[
            "sky130_fd_sc_hd__clkbuf_2",
            "sky130_fd_sc_hd__clkbuf_4",
            "sky130_fd_sc_hd__clkbuf_8",
        ],
        root_clock_buffer="sky130_fd_sc_hd__clkbuf_4",
        macro_layouts=[str(gds)] if gds else [],
        tech_lef=str(tech_lef) if tech_lef else None,
        cell_lef=str(cell_lef) if cell_lef else None,
        spice=str(spice) if spice else None,
        verilog_models=[str(verilog)] if verilog else [],
        voltage=1.8,
        power_net="VPWR",
        ground_net="VGND",
        tap_cell="sky130_fd_sc_hd__tapvpwrvgnd_1",
        filler_cells=[
            "sky130_fd_sc_hd__fill_1",
            "sky130_fd_sc_hd__fill_2",
            "sky130_fd_sc_hd__fill_4",
            "sky130_fd_sc_hd__fill_8",
        ],
        tiehi_cell="sky130_fd_sc_hd__conb_1",
        tiehi_port="HI",
        tielo_cell="sky130_fd_sc_hd__conb_1",
        tielo_port="LO",
        min_buf_cell="sky130_fd_sc_hd__buf_4",
        min_buf_input="A",
        min_buf_output="X",
        dont_use_cells=SKY130_HD_DONT_USE,
        klayout_tech=str(klayout_tech) if klayout_tech else None,
        magic_rcfile=str(magic_rcfile) if magic_rcfile else None,
        timing_corners=timing_corners,
        metadata={
            "corner": corner,
            "pdk_dir": str(pdk_dir),
            "pdk_root": str(selected_root) if selected_root else None,
            "source": "open_pdks-compatible discovery",
        },
    )
    validation = validate_pdk_manifest(manifest)
    success = not missing and validation.ready
    return Sky130Discovery(success, str(selected_root) if selected_root else None, variant, standard_cell_library, corner, manifest, searched, missing)


def build_sky130_pdn_tcl(*, power_net: str = "VPWR", ground_net: str = "VGND") -> str:
    """Return a compact SKY130 HD PDN definition compatible with OpenROAD PDNGen.

    Geometry follows the public OpenROAD-flow-scripts sky130hd platform defaults.
    The caller's flow invokes ``pdngen`` after sourcing this definition.
    """
    return f'''# Generated by OpenEDA Toolkit for SKY130 HD
# Global VPWR/VGND connections are emitted by the OpenEDA OpenROAD backend.
set_voltage_domain -name {{CORE}} -power {{{power_net}}} -ground {{{ground_net}}}
define_pdn_grid -name {{grid}} -voltage_domains {{CORE}} -pins {{met5}}
add_pdn_stripe -grid {{grid}} -layer {{met1}} -width {{0.48}} -pitch {{5.44}} -offset {{0}} -followpins
add_pdn_stripe -grid {{grid}} -layer {{met4}} -width {{1.600}} -pitch {{27.140}} -offset {{13.570}}
add_pdn_stripe -grid {{grid}} -layer {{met5}} -width {{1.600}} -pitch {{27.200}} -offset {{13.600}}
add_pdn_connect -grid {{grid}} -layers {{met1 met4}}
add_pdn_connect -grid {{grid}} -layers {{met4 met5}}
'''


def write_sky130_workspace(
    out_dir: str | Path,
    discovery: Sky130Discovery,
    *,
    source: str | Path,
    top: str,
    clock_port: str,
    clock_period_ns: float,
    dry_run: bool = False,
) -> dict:
    if not discovery.success or discovery.manifest is None:
        raise ValueError("SKY130 PDK discovery is not ready; install/configure open_pdks and retry")
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = discovery.manifest
    pdn = out / "sky130hd_pdn.tcl"
    pdn.write_text(build_sky130_pdn_tcl(power_net=manifest.power_net or "VPWR", ground_net=manifest.ground_net or "VGND"), encoding="utf-8")
    manifest.pdn_tcl = str(pdn)
    pdk_json = manifest.write_json(out / "sky130hd.json")

    sdc = out / "constraints.sdc"
    sdc.write_text(
        f"create_clock -name {clock_port} -period {float(clock_period_ns):g} [get_ports {{{clock_port}}}]\n"
        f"set_clock_uncertainty 0.10 [get_clocks {{{clock_port}}}]\n",
        encoding="utf-8",
    )
    src = Path(source).resolve()
    project = {
        "name": f"{top}-sky130",
        "top": top,
        "sources": [str(src)],
        "pdk": str(pdk_json),
        "build_dir": str(out / "build"),
        "synthesis": {"enabled": True, "flatten": True, "dry_run": dry_run},
        "physical": {
            "enabled": True,
            "dry_run": dry_run,
            "sdc": str(sdc),
            "utilization": 45.0,
            "density": 0.55,
            "tap_distance": 14.0,
        },
        "streamout": {
            "enabled": True,
            "dry_run": dry_run,
            "output": str(out / "build/streamout/final.gds"),
        },
        "report": str(out / "build/openeda-report.json"),
        "html_report": str(out / "build/openeda-report.html"),
    }
    import json
    project_json = out / "project.json"
    project_json.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    return {
        "success": True,
        "workspace": str(out),
        "project": str(project_json),
        "pdk": str(pdk_json),
        "pdn": str(pdn),
        "sdc": str(sdc),
        "run": f"openeda flow {project_json}",
    }
