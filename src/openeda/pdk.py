from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import os


@dataclass
class PDKManifest:
    name: str
    lefs: list[str]
    liberties: list[str]
    site: str
    layers: dict[str, str] = field(default_factory=dict)
    rcx_rules: str | None = None
    drc_deck: str | None = None
    lvs_setup: str | None = None
    clock_buffers: list[str] = field(default_factory=list)
    root_clock_buffer: str | None = None
    macro_layouts: list[str] = field(default_factory=list)
    pdn_tcl: str | None = None

    # Extended PDK metadata used by real technology integrations.
    family: str | None = None
    variant: str | None = None
    standard_cell_library: str | None = None
    tech_lef: str | None = None
    cell_lef: str | None = None
    spice: str | None = None
    verilog_models: list[str] = field(default_factory=list)
    voltage: float | None = None
    power_net: str | None = None
    ground_net: str | None = None
    power_pin_patterns: list[str] = field(default_factory=list)
    ground_pin_patterns: list[str] = field(default_factory=list)
    tap_cell: str | None = None
    endcap_cell: str | None = None
    filler_cells: list[str] = field(default_factory=list)
    tiehi_cell: str | None = None
    tiehi_port: str | None = None
    tielo_cell: str | None = None
    tielo_port: str | None = None
    min_buf_cell: str | None = None
    min_buf_input: str | None = None
    min_buf_output: str | None = None
    dont_use_cells: list[str] = field(default_factory=list)
    klayout_tech: str | None = None
    magic_rcfile: str | None = None
    density_fill_rules: str | None = None
    antenna_diode_cell: str | None = None
    timing_corners: dict[str, str] = field(default_factory=dict)
    rcx_corners: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, object] = field(default_factory=dict)

    @classmethod
    def from_json(cls, path: str | Path) -> "PDKManifest":
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        base = p.parent

        def expand(x: str) -> str:
            # Allow portable manifests to use $PDK_ROOT and other environment variables.
            return os.path.expanduser(os.path.expandvars(x))

        def resolve_many(items):
            result = []
            for x in items:
                x = expand(str(x))
                result.append(str((base / x).resolve()) if not Path(x).is_absolute() else str(Path(x).resolve()))
            return result

        def resolve_one(x):
            if x is None:
                return None
            x = expand(str(x))
            return str((base / x).resolve()) if not Path(x).is_absolute() else str(Path(x).resolve())

        def resolve_map(items):
            return {str(k): resolve_one(v) for k, v in dict(items or {}).items()}

        return cls(
            name=data["name"],
            lefs=resolve_many(data.get("lefs", [])),
            liberties=resolve_many(data.get("liberties", [])),
            site=data["site"],
            layers=dict(data.get("layers", {})),
            rcx_rules=resolve_one(data.get("rcx_rules")),
            drc_deck=resolve_one(data.get("drc_deck")),
            lvs_setup=resolve_one(data.get("lvs_setup")),
            clock_buffers=list(data.get("clock_buffers", [])),
            root_clock_buffer=data.get("root_clock_buffer"),
            macro_layouts=resolve_many(data.get("macro_layouts", [])),
            pdn_tcl=resolve_one(data.get("pdn_tcl")),
            family=data.get("family"),
            variant=data.get("variant"),
            standard_cell_library=data.get("standard_cell_library"),
            tech_lef=resolve_one(data.get("tech_lef")),
            cell_lef=resolve_one(data.get("cell_lef")),
            spice=resolve_one(data.get("spice")),
            verilog_models=resolve_many(data.get("verilog_models", [])),
            voltage=float(data["voltage"]) if data.get("voltage") is not None else None,
            power_net=data.get("power_net"),
            ground_net=data.get("ground_net"),
            power_pin_patterns=list(data.get("power_pin_patterns", [])),
            ground_pin_patterns=list(data.get("ground_pin_patterns", [])),
            tap_cell=data.get("tap_cell"),
            endcap_cell=data.get("endcap_cell"),
            filler_cells=list(data.get("filler_cells", [])),
            tiehi_cell=data.get("tiehi_cell"),
            tiehi_port=data.get("tiehi_port"),
            tielo_cell=data.get("tielo_cell"),
            tielo_port=data.get("tielo_port"),
            min_buf_cell=data.get("min_buf_cell"),
            min_buf_input=data.get("min_buf_input"),
            min_buf_output=data.get("min_buf_output"),
            dont_use_cells=list(data.get("dont_use_cells", [])),
            klayout_tech=resolve_one(data.get("klayout_tech")),
            magic_rcfile=resolve_one(data.get("magic_rcfile")),
            density_fill_rules=resolve_one(data.get("density_fill_rules")),
            antenna_diode_cell=data.get("antenna_diode_cell"),
            timing_corners=resolve_map(data.get("timing_corners", {})),
            rcx_corners=resolve_map(data.get("rcx_corners", {})),
            metadata=dict(data.get("metadata", {})),
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def write_json(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return p


@dataclass
class PDKValidation:
    manifest: str
    ready: bool
    required: dict[str, list[str]]
    optional: dict[str, list[str]]
    missing_required: list[str]
    missing_optional: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def validate_pdk_manifest(manifest: PDKManifest, *, manifest_path: str = "<memory>") -> PDKValidation:
    required_paths = {
        "lef": list(manifest.lefs),
        "liberty": list(manifest.liberties),
    }
    optional_paths = {
        "macro_layout": list(manifest.macro_layouts),
        "verilog_model": list(manifest.verilog_models),
        "timing_corner": list(manifest.timing_corners.values()),
        "rcx_corner": list(manifest.rcx_corners.values()),
    }
    for key, value in {
        "rcx_rules": manifest.rcx_rules,
        "drc_deck": manifest.drc_deck,
        "lvs_setup": manifest.lvs_setup,
        "pdn_tcl": manifest.pdn_tcl,
        "tech_lef": manifest.tech_lef,
        "cell_lef": manifest.cell_lef,
        "spice": manifest.spice,
        "klayout_tech": manifest.klayout_tech,
        "magic_rcfile": manifest.magic_rcfile,
        "density_fill_rules": manifest.density_fill_rules,
    }.items():
        if value:
            optional_paths[key] = [value]

    missing_required = [p for paths in required_paths.values() for p in paths if not Path(p).exists()]
    missing_optional = [p for paths in optional_paths.values() for p in paths if not Path(p).exists()]
    ready = bool(manifest.lefs and manifest.liberties and manifest.site) and not missing_required
    return PDKValidation(
        manifest=manifest_path,
        ready=ready,
        required=required_paths,
        optional=optional_paths,
        missing_required=missing_required,
        missing_optional=missing_optional,
    )
