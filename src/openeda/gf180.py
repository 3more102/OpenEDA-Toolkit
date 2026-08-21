from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import os

from .pdk import PDKManifest, validate_pdk_manifest


@dataclass
class GF180Discovery:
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
        if str(p) not in seen:
            seen.add(str(p)); result.append(p)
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


def _all_glob(base: Path, patterns: list[str]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for pattern in patterns:
        for p in sorted(base.glob(pattern)):
            q = p.resolve()
            if str(q) not in seen:
                seen.add(str(q)); result.append(q)
    return result


def discover_gf180(
    root: str | Path | None = None,
    *,
    variant: str = "gf180mcuD",
    standard_cell_library: str = "gf180mcu_fd_sc_mcu7t5v0",
    corner: str = "tt_025C_5v00",
) -> GF180Discovery:
    """Discover an open_pdks-style GF180MCU installation.

    Defaults track the current open_pdks/LibreLane GF180 standard-cell setup:
    gf180mcuD + gf180mcu_fd_sc_mcu7t5v0 + tt_025C_5v00.
    """
    searched: list[str] = []
    pdk_dir: Path | None = None
    selected_root: Path | None = None

    direct = os.environ.get("PDKPATH")
    if direct:
        d = Path(os.path.expanduser(os.path.expandvars(direct))).resolve()
        searched.append(str(d))
        if (d / "libs.ref").is_dir() and (d / "libs.tech").is_dir() and d.name.startswith("gf180mcu"):
            pdk_dir = d; selected_root = d.parent

    if pdk_dir is None:
        for candidate in _candidate_roots(root):
            searched.append(str(candidate))
            d = candidate / variant
            if (d / "libs.ref").is_dir() and (d / "libs.tech").is_dir():
                pdk_dir = d.resolve(); selected_root = candidate; break
            if candidate.name == variant and (candidate / "libs.ref").is_dir():
                pdk_dir = candidate.resolve(); selected_root = candidate.parent; break

    if pdk_dir is None:
        return GF180Discovery(False, None, variant, standard_cell_library, corner, None, searched,
                              [f"{variant}/libs.ref", f"{variant}/libs.tech"])

    lib_base = pdk_dir / "libs.ref" / standard_cell_library
    tech_lef = _pick_existing(lib_base, [f"techlef/{standard_cell_library}__nom.tlef"]) or _pick_glob(
        lib_base, ["techlef/*__nom.tlef", "techlef/*.tlef"]
    )
    cell_lefs = _all_glob(lib_base, ["lef/*.lef"])
    liberty = _pick_existing(lib_base, [f"lib/{standard_cell_library}__{corner}.lib"]) or _pick_glob(
        lib_base, [f"lib/*__{corner}.lib", "lib/*tt*025C*5v00*.lib", "lib/*.lib"]
    )
    timing_corners: dict[str, str] = {}
    lib_dir = lib_base / "lib"
    if lib_dir.is_dir():
        prefix = f"{standard_cell_library}__"
        for lib_file in sorted(lib_dir.glob("*.lib")):
            stem = lib_file.stem
            name = stem[len(prefix):] if stem.startswith(prefix) else stem
            timing_corners[name] = str(lib_file.resolve())

    gds_files = _all_glob(lib_base, ["gds/*.gds"])
    spice = _pick_existing(lib_base, [f"spice/{standard_cell_library}.spice"]) or _pick_glob(lib_base, ["spice/*.spice"])
    verilog = _pick_existing(lib_base, [f"verilog/{standard_cell_library}.v"]) or _pick_glob(lib_base, ["verilog/*.v"])

    netgen_setup = _pick_existing(pdk_dir, [f"libs.tech/netgen/{variant}_setup.tcl"])
    magic_rcfile = _pick_existing(pdk_dir, [f"libs.tech/magic/{variant}.magicrc"])
    klayout_tech = _pick_glob(pdk_dir, ["libs.tech/klayout/tech/*.lyt", "libs.tech/klayout/*.lyt"])
    drc = _pick_existing(pdk_dir, ["libs.tech/klayout/tech/drc/gf180mcu.drc"]) or _pick_glob(
        pdk_dir, ["libs.tech/klayout/tech/drc/*.drc", "libs.tech/klayout/drc/*.drc"]
    )
    rcx_nom = _pick_existing(pdk_dir, [f"libs.tech/librelane/rules.openrcx.{variant}.nom", "libs.tech/librelane/rcx_rules.info"])
    rcx_min = _pick_existing(pdk_dir, [f"libs.tech/librelane/rules.openrcx.{variant}.min"])
    rcx_max = _pick_existing(pdk_dir, [f"libs.tech/librelane/rules.openrcx.{variant}.max"])
    rcx_corners = {k: str(v) for k, v in {"nom": rcx_nom, "min": rcx_min, "max": rcx_max}.items() if v}

    missing: list[str] = []
    for label, value in [("technology LEF", tech_lef), ("standard-cell LEF", cell_lefs), ("Liberty", liberty)]:
        if not value:
            missing.append(label)

    track = "9t" if "9t" in standard_cell_library.lower() else "7t"
    site = "GF018hv5v_green_sc9" if track == "9t" else "GF018hv5v_mcu_sc7"
    prefix = standard_cell_library + "__"
    lefs = ([str(tech_lef)] if tech_lef else []) + [str(x) for x in cell_lefs]

    manifest = PDKManifest(
        name=f"GlobalFoundries GF180MCU {standard_cell_library}",
        family="gf180mcu",
        variant=variant,
        standard_cell_library=standard_cell_library,
        lefs=lefs,
        liberties=[str(liberty)] if liberty else [],
        site=site,
        layers={
            "signal_rc": "Metal2",
            "clock_rc": "Metal5",
            "min_routing": "Metal2",
            "max_routing": "Metal5",
            "horizontal_pin": "Metal3",
            "vertical_pin": "Metal2",
        },
        rcx_rules=str(rcx_nom) if rcx_nom else None,
        rcx_corners=rcx_corners,
        drc_deck=str(drc) if drc else None,
        lvs_setup=str(netgen_setup) if netgen_setup else None,
        clock_buffers=[prefix + "buf_4"],
        root_clock_buffer=prefix + "buf_4",
        macro_layouts=[str(x) for x in gds_files],
        tech_lef=str(tech_lef) if tech_lef else None,
        cell_lef=str(cell_lefs[0]) if cell_lefs else None,
        spice=str(spice) if spice else None,
        verilog_models=[str(verilog)] if verilog else [],
        voltage=5.0,
        power_net="VDD",
        ground_net="VSS",
        power_pin_patterns=["^VDD$", "^VDDPE$", "^VDDCE$", "^VDDP$", "^VDDC$", "^VNW$"],
        ground_pin_patterns=["^VSS$", "^VSSE$", "^VSSC$", "^VPW$"],
        tap_cell=prefix + "filltie",
        endcap_cell=prefix + "endcap",
        filler_cells=[prefix + f"fill_{n}" for n in (64, 32, 16, 8, 4, 2, 1)],
        tiehi_cell=prefix + "tieh",
        tiehi_port="Z",
        tielo_cell=prefix + "tiel",
        tielo_port="ZN",
        min_buf_cell=prefix + "dlya_4",
        min_buf_input="I",
        min_buf_output="Z",
        klayout_tech=str(klayout_tech) if klayout_tech else None,
        magic_rcfile=str(magic_rcfile) if magic_rcfile else None,
        timing_corners=timing_corners,
        metadata={
            "corner": corner,
            "track": track,
            "pdk_dir": str(pdk_dir),
            "pdk_root": str(selected_root) if selected_root else None,
            "source": "open_pdks-compatible GF180 discovery",
        },
    )
    validation = validate_pdk_manifest(manifest)
    return GF180Discovery(not missing and validation.ready, str(selected_root) if selected_root else None,
                          variant, standard_cell_library, corner, manifest, searched, missing)


def build_gf180_pdn_tcl(*, track: str = "7t", power_net: str = "VDD", ground_net: str = "VSS") -> str:
    """Build a GF180 standard-cell PDN definition using public ORFS geometry."""
    if track not in {"7t", "9t"}:
        raise ValueError("GF180 track must be '7t' or '9t'")
    rail_width = 0.600 if track == "7t" else 0.900
    rail_pitch = 3.92 if track == "7t" else 5.040
    return f'''# Generated by OpenEDA Toolkit for GF180MCU {track}
set_voltage_domain -name {{CORE}} -power {{{power_net}}} -ground {{{ground_net}}}
define_pdn_grid -name {{block}} -voltage_domains {{CORE}} -pins {{Metal5}}
add_pdn_stripe -grid {{block}} -layer {{Metal1}} -width {{{rail_width:.3f}}} -pitch {{{rail_pitch:g}}} -offset {{0}} -followpins
add_pdn_stripe -grid {{block}} -layer {{Metal4}} -width {{4.480}} -spacing {{0.56}} -pitch {{44.8}} -offset {{22.4}}
add_pdn_stripe -grid {{block}} -layer {{Metal5}} -width {{4.480}} -pitch {{89.6}} -offset {{44.8}}
add_pdn_connect -grid {{block}} -layers {{Metal1 Metal4}} -max_columns {{5}} -ongrid {{Metal2 Metal3 Metal4}} -split_cuts {{Metal3 0.128}}
add_pdn_connect -grid {{block}} -layers {{Metal4 Metal5}}
'''


def write_gf180_workspace(
    out_dir: str | Path,
    discovery: GF180Discovery,
    *,
    source: str | Path,
    top: str,
    clock_port: str,
    clock_period_ns: float,
    dry_run: bool = False,
) -> dict:
    if not discovery.success or discovery.manifest is None:
        raise ValueError("GF180 PDK discovery is not ready; install/configure open_pdks and retry")
    out = Path(out_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
    manifest = discovery.manifest
    track = str(manifest.metadata.get("track", "7t"))
    pdn = out / "gf180_pdn.tcl"
    pdn.write_text(build_gf180_pdn_tcl(track=track, power_net=manifest.power_net or "VDD", ground_net=manifest.ground_net or "VSS"), encoding="utf-8")
    manifest.pdn_tcl = str(pdn)
    pdk_json = manifest.write_json(out / "gf180.json")
    sdc = out / "constraints.sdc"
    sdc.write_text(
        f"create_clock -name {clock_port} -period {float(clock_period_ns):g} [get_ports {{{clock_port}}}]\n"
        f"set_clock_uncertainty 0.10 [get_clocks {{{clock_port}}}]\n",
        encoding="utf-8",
    )
    src = Path(source).resolve()
    project = {
        "name": f"{top}-gf180",
        "top": top,
        "sources": [str(src)],
        "pdk": str(pdk_json),
        "build_dir": str(out / "build"),
        "synthesis": {"enabled": True, "flatten": True, "dry_run": dry_run},
        "physical": {
            "enabled": True,
            "dry_run": dry_run,
            "sdc": str(sdc),
            "utilization": 40.0,
            "density": 0.40,
            "tap_distance": 20.0,
        },
        "streamout": {"enabled": True, "dry_run": dry_run, "output": str(out / "build/streamout/final.gds")},
        "report": str(out / "build/openeda-report.json"),
        "html_report": str(out / "build/openeda-report.html"),
    }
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
