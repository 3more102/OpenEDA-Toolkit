from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import re
from typing import Iterable

from .netlist import Netlist, from_yosys_json
from .sdc import parse_sdc
from .spef import SPEFParasitics
from .sta import TimingLibrary, analyze_timing, analyze_multiclock_timing


def _safe_id(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return value.strip("_") or "scenario"


@dataclass(frozen=True)
class Scenario:
    id: str
    mode: str
    corner: str
    sdc: str
    library: str
    spef: str | None = None
    check_mode: str = "both"
    metadata: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def expand_scenarios(config: dict, *, base: str | Path | None = None) -> list[Scenario]:
    modes = config.get("modes", {})
    corners = config.get("corners", {})
    if not isinstance(modes, dict) or not modes:
        raise ValueError("scenario config requires non-empty 'modes' mapping")
    if not isinstance(corners, dict) or not corners:
        raise ValueError("scenario config requires non-empty 'corners' mapping")
    root = Path(base).resolve() if base is not None else None

    def resolved(value: str) -> str:
        p = Path(value)
        return str(p if p.is_absolute() or root is None else (root / p).resolve())

    rows: list[Scenario] = []
    for mode_name in sorted(modes):
        mode = modes[mode_name]
        if isinstance(mode, str):
            mode = {"sdc": mode}
        if not isinstance(mode, dict) or not mode.get("sdc"):
            raise ValueError(f"mode {mode_name} requires sdc")
        check_mode = str(mode.get("check_mode", "both"))
        if check_mode not in {"setup", "hold", "both"}:
            raise ValueError(f"mode {mode_name} check_mode must be setup, hold, or both")
        for corner_name in sorted(corners):
            corner = corners[corner_name]
            if not isinstance(corner, dict) or not corner.get("library"):
                raise ValueError(f"corner {corner_name} requires library")
            sid = _safe_id(f"{mode_name}__{corner_name}")
            metadata = {k: v for k, v in corner.items() if k not in {"library", "spef"}}
            metadata.update({"mode_metadata": {k: v for k, v in mode.items() if k not in {"sdc", "check_mode"}}})
            rows.append(Scenario(
                sid, str(mode_name), str(corner_name), resolved(str(mode["sdc"])),
                resolved(str(corner["library"])),
                resolved(str(corner["spef"])) if corner.get("spef") else None,
                check_mode, metadata,
            ))
    if len({x.id for x in rows}) != len(rows):
        raise ValueError("scenario IDs collide after normalization")
    return rows


def _load_netlist(path: Path, top: str | None = None) -> Netlist:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "modules" in raw:
        return from_yosys_json(path, top=top)
    return Netlist.from_json(path)


def _select_scenarios(scenarios: list[Scenario], *, modes: Iterable[str] | None, corners: Iterable[str] | None) -> list[Scenario]:
    mode_filter = set(modes or [])
    corner_filter = set(corners or [])
    known_modes = {s.mode for s in scenarios}
    known_corners = {s.corner for s in scenarios}
    unknown_modes = sorted(mode_filter - known_modes)
    unknown_corners = sorted(corner_filter - known_corners)
    if unknown_modes:
        raise ValueError("unknown scenario mode(s): " + ", ".join(unknown_modes))
    if unknown_corners:
        raise ValueError("unknown scenario corner(s): " + ", ".join(unknown_corners))
    return [
        s for s in scenarios
        if (not mode_filter or s.mode in mode_filter) and (not corner_filter or s.corner in corner_filter)
    ]


def run_internal_scenarios(
    config_path: str | Path,
    *,
    jobs: int | None = None,
    modes: Iterable[str] | None = None,
    corners: Iterable[str] | None = None,
) -> dict:
    p = Path(config_path).resolve()
    cfg = json.loads(p.read_text(encoding="utf-8"))
    base = p.parent
    if not cfg.get("netlist"):
        raise ValueError("scenario config requires netlist")
    netlist_path = Path(cfg["netlist"])
    if not netlist_path.is_absolute():
        netlist_path = (base / netlist_path).resolve()
    netlist = _load_netlist(netlist_path, top=cfg.get("top"))
    all_scenarios = expand_scenarios(cfg, base=base)
    scenarios = _select_scenarios(all_scenarios, modes=modes, corners=corners)
    if not scenarios:
        raise ValueError("scenario selection produced no scenarios")

    max_paths = int(cfg.get("max_paths", 10))
    wire_delay = float(cfg.get("wire_delay", 0.0))
    wire_delay_min = float(cfg.get("wire_delay_min", wire_delay))
    requested_jobs = int(jobs if jobs is not None else cfg.get("jobs", 1))
    if requested_jobs < 1:
        raise ValueError("scenario jobs must be >= 1")
    worker_count = min(requested_jobs, len(scenarios))

    def run_one(sc: Scenario) -> dict:
        lib_path = Path(sc.library)
        library = TimingLibrary.from_liberty(lib_path) if lib_path.suffix.lower() == ".lib" else TimingLibrary.from_json(lib_path)
        constraints = parse_sdc(sc.sdc)
        if constraints.clock_period is None:
            raise ValueError(f"scenario {sc.id} SDC has no resolvable primary clock period")
        net_delays = None
        if sc.spef:
            corner_cfg = cfg["corners"][sc.corner]
            spef = SPEFParasitics.from_file(sc.spef)
            net_delays = spef.to_net_delays(
                early_scale=float(corner_cfg.get("spef_early_scale", 0.5)),
                late_scale=float(corner_cfg.get("spef_late_scale", 1.0)),
            )
        if constraints.advanced:
            result = analyze_multiclock_timing(
                netlist, library, constraints,
                wire_delay=wire_delay, wire_delay_min=wire_delay_min,
                net_delays=net_delays, max_paths=max_paths,
            )
        else:
            waveform = None
            if constraints.clock_name and constraints.clock_name in constraints.clocks:
                waveform = constraints.clocks[constraints.clock_name].waveform
            result = analyze_timing(
                netlist, library, constraints.clock_period,
                input_delays=constraints.input_delays,
                output_delays=constraints.output_delays,
                wire_delay=wire_delay, wire_delay_min=wire_delay_min,
                clock_port=constraints.clock_port,
                clock_uncertainty=constraints.clock_uncertainty,
                net_delays=net_delays, max_paths=max_paths,
                derates=constraints.derates,
                clock_waveform=waveform,
            )
        return {"scenario": sc.to_dict(), **result.to_dict()}

    if worker_count == 1:
        results = [run_one(sc) for sc in scenarios]
    else:
        completed: dict[str, dict] = {}
        with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="openeda-scenario") as pool:
            futures = {pool.submit(run_one, sc): sc for sc in scenarios}
            for future in as_completed(futures):
                sc = futures[future]
                try:
                    completed[sc.id] = future.result()
                except Exception as exc:
                    raise RuntimeError(f"scenario {sc.id} failed: {type(exc).__name__}: {exc}") from exc
        results = [completed[sc.id] for sc in scenarios]

    results.sort(key=lambda x: x["scenario"]["id"])
    setup_rows = [x for x in results if x["scenario"]["check_mode"] in {"setup", "both"} and x.get("worst_setup_slack") is not None]
    hold_rows = [x for x in results if x["scenario"]["check_mode"] in {"hold", "both"} and x.get("worst_hold_slack") is not None]
    worst_setup = min(setup_rows, key=lambda x: (x["worst_setup_slack"], x["scenario"]["id"])) if setup_rows else None
    worst_hold = min(hold_rows, key=lambda x: (x["worst_hold_slack"], x["scenario"]["id"])) if hold_rows else None

    matrix: dict[str, dict[str, dict]] = {}
    for row in results:
        sc = row["scenario"]
        matrix.setdefault(sc["mode"], {})[sc["corner"]] = {
            "scenario": sc["id"],
            "met_timing": bool(row.get("met_timing")),
            "worst_setup_slack": row.get("worst_setup_slack"),
            "worst_hold_slack": row.get("worst_hold_slack"),
            "tns": row.get("tns"),
        }

    return {
        "schema": "openeda-scenarios-v2",
        "model": "deterministic built-in STA scenario execution; external signoff backends are not implied",
        "netlist": str(netlist_path),
        "selection": {
            "modes": sorted(set(modes or [])),
            "corners": sorted(set(corners or [])),
            "total_available": len(all_scenarios),
            "selected": len(scenarios),
        },
        "execution": {"requested_jobs": requested_jobs, "workers": worker_count, "parallel": worker_count > 1},
        "summary": {
            "scenarios": len(results),
            "passed": sum(bool(x.get("met_timing")) for x in results),
            "failed": sum(not bool(x.get("met_timing")) for x in results),
            "worst_setup_scenario": worst_setup["scenario"]["id"] if worst_setup else None,
            "worst_setup_slack": worst_setup.get("worst_setup_slack") if worst_setup else None,
            "worst_hold_scenario": worst_hold["scenario"]["id"] if worst_hold else None,
            "worst_hold_slack": worst_hold.get("worst_hold_slack") if worst_hold else None,
        },
        "matrix": matrix,
        "results": results,
    }
