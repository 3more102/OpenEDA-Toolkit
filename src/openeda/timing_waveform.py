from __future__ import annotations

from pathlib import Path
import html
import json
import math


def _find_timing(report: dict) -> dict:
    if isinstance(report.get("top_paths"), list):
        return report
    for key in ("post_route_sta", "sta"):
        if isinstance(report.get(key), dict):
            return report[key]
    stages = report.get("stages", {}) if isinstance(report, dict) else {}
    for key in ("post_route_sta", "internal_sta", "mmmc"):
        if isinstance(stages.get(key), dict):
            return stages[key]
    return {}


def _num(value):
    return float(value) if isinstance(value, (int, float)) and math.isfinite(float(value)) else None


def build_timing_waveform(
    report: dict,
    *,
    path_index: int = 0,
    clock_period_ns: float | None = None,
    launch_edge_ns: float = 0.0,
    capture_edge_ns: float | None = None,
    setup_ns: float = 0.0,
    hold_ns: float = 0.0,
    uncertainty_ns: float = 0.0,
) -> dict:
    timing = _find_timing(report)
    paths = timing.get("top_paths", [])
    if not isinstance(paths, list) or not paths:
        raise ValueError("timing report contains no top_paths")
    if path_index < 0 or path_index >= len(paths):
        raise ValueError(f"path_index must be between 0 and {len(paths)-1}")
    if clock_period_ns is not None and clock_period_ns <= 0:
        raise ValueError("clock_period_ns must be > 0")
    if setup_ns < 0 or hold_ns < 0 or uncertainty_ns < 0:
        raise ValueError("setup_ns, hold_ns and uncertainty_ns must be >= 0")
    row = paths[path_index]
    if not isinstance(row, dict):
        raise ValueError("selected top path is not an object")
    path = row.get("path", [])
    endpoint = str(row.get("endpoint", path[-1] if isinstance(path, list) and path else ""))
    kind = str(row.get("kind", row.get("check", "setup"))).lower()
    arrivals = timing.get("arrivals", {}) if isinstance(timing.get("arrivals"), dict) else {}
    required_map = timing.get("required", {}) if isinstance(timing.get("required"), dict) else {}
    slack_map = timing.get("slack", {}) if isinstance(timing.get("slack"), dict) else {}
    arrival = _num(row.get("arrival"))
    if arrival is None:
        arrival = _num(arrivals.get(endpoint))
    required = _num(row.get("required"))
    if required is None:
        required = _num(required_map.get(endpoint))
    slack = _num(row.get("slack"))
    if slack is None:
        slack = _num(slack_map.get(endpoint))
    if arrival is None and required is not None and slack is not None:
        arrival = required - slack if kind != "hold" else required + slack
    if required is None and arrival is not None and slack is not None:
        required = arrival + slack if kind != "hold" else arrival - slack

    if capture_edge_ns is None and clock_period_ns is not None:
        # Default for a single clock: setup uses the next edge; hold uses
        # the same edge. Shifted clocks can supply an explicit capture edge.
        capture_edge_ns = launch_edge_ns if kind == "hold" else launch_edge_ns + clock_period_ns
    if required is None and capture_edge_ns is not None:
        if kind == "hold":
            required = capture_edge_ns + hold_ns + uncertainty_ns
        else:
            required = capture_edge_ns - setup_ns - uncertainty_ns
    if slack is None and arrival is not None and required is not None:
        slack = (arrival - required) if kind == "hold" else (required - arrival)

    setup_window = None
    hold_window = None
    if capture_edge_ns is not None:
        setup_window = [capture_edge_ns - setup_ns - uncertainty_ns, capture_edge_ns]
        hold_window = [capture_edge_ns, capture_edge_ns + hold_ns + uncertainty_ns]

    markers = []
    for name, time in (("launch_edge", launch_edge_ns), ("capture_edge", capture_edge_ns), ("data_arrival", arrival), ("required", required)):
        if time is not None:
            markers.append({"name": name, "time_ns": float(time)})
    times = [x["time_ns"] for x in markers]
    if setup_window:
        times += setup_window
    if hold_window:
        times += hold_window
    if clock_period_ns is not None:
        times += [launch_edge_ns - 0.25 * clock_period_ns, launch_edge_ns + 1.5 * clock_period_ns]
    if not times:
        times = [0.0, 1.0]
    lo, hi = min(times), max(times)
    span = max(hi - lo, clock_period_ns or 1.0, 1e-6)
    lo -= span * 0.08
    hi += span * 0.08

    return {
        "schema": "openeda-timing-waveform-v1",
        "path_index": path_index,
        "kind": kind,
        "endpoint": endpoint,
        "path": list(path) if isinstance(path, list) else [],
        "launch_clock": row.get("launch_clock"),
        "capture_clock": row.get("capture_clock"),
        "clock_period_ns": clock_period_ns,
        "launch_edge_ns": launch_edge_ns,
        "capture_edge_ns": capture_edge_ns,
        "arrival_ns": arrival,
        "required_ns": required,
        "slack_ns": slack,
        "setup_ns": setup_ns,
        "hold_ns": hold_ns,
        "uncertainty_ns": uncertainty_ns,
        "setup_window_ns": setup_window,
        "hold_window_ns": hold_window,
        "passed": None if slack is None else slack >= -1e-15,
        "markers": markers,
        "view_start_ns": lo,
        "view_end_ns": hi,
        "limitations": [
            "waveform is reconstructed from timing report metadata and supplied clock/check parameters",
            "it is an explanatory timing visualization, not an event-driven logic simulation waveform",
        ],
    }


def render_timing_waveform_svg(waveform: dict, *, title: str = "OpenEDA Timing Waveform") -> str:
    start = float(waveform["view_start_ns"]); end = float(waveform["view_end_ns"])
    if end <= start:
        raise ValueError("invalid waveform view range")
    width, height = 1120, 420
    left, right = 95, 40
    plot_w = width - left - right
    def x(t: float) -> float:
        return left + (float(t) - start) / (end - start) * plot_w
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>",
        "<style>text{font-family:system-ui,sans-serif;fill:#202124}.mono{font-family:ui-monospace,monospace}.axis{stroke:#777;stroke-width:1}.grid{stroke:#ddd;stroke-width:1}.clock{fill:none;stroke:#2457c5;stroke-width:2}.data{fill:none;stroke:#16803a;stroke-width:3}.req{stroke:#b3261e;stroke-width:2;stroke-dasharray:5 4}.marker{stroke:#555;stroke-width:1.2;stroke-dasharray:3 4}.setup{fill:#ffd9d6;opacity:.75}.hold{fill:#ffe9b3;opacity:.8}.meta{font-size:12px}.label{font-size:13px;font-weight:600}</style>",
        f"<text x='{left}' y='28' font-size='20' font-weight='700'>{html.escape(title)}</text>",
        f"<text x='{left}' y='49' class='meta'>kind={html.escape(str(waveform.get('kind')))} · endpoint={html.escape(str(waveform.get('endpoint')))} · slack={html.escape(str(waveform.get('slack_ns')))} ns</text>",
    ]
    rows = {"clock": 115, "data": 225, "constraint": 325}
    for label, y in rows.items():
        parts.append(f"<text x='18' y='{y+4}' class='label'>{label}</text><line x1='{left}' y1='{y}' x2='{width-right}' y2='{y}' class='axis'/>")
    # time grid
    for i in range(6):
        t = start + (end-start) * i/5
        xx=x(t)
        parts.append(f"<line x1='{xx:.2f}' y1='75' x2='{xx:.2f}' y2='355' class='grid'/><text x='{xx-18:.2f}' y='378' class='meta'>{t:.3g} ns</text>")

    # clock: square wave when a period is known, otherwise edge markers only
    period = waveform.get("clock_period_ns")
    if isinstance(period,(int,float)) and period > 0:
        half=float(period)/2; t=math.floor((start-waveform["launch_edge_ns"])/half)*half+waveform["launch_edge_ns"]
        points=[]; high=False
        while t <= end+half:
            yy=rows["clock"]-22 if high else rows["clock"]+22
            points.append((x(max(t,start)),yy)); high=not high; t+=half
            yy2=rows["clock"]-22 if high else rows["clock"]+22
            points.append((x(min(t,end)),yy2))
        d=" ".join(("M" if i==0 else "L")+f"{px:.2f},{py:.2f}" for i,(px,py) in enumerate(points) if left-1<=px<=width-right+1)
        if d: parts.append(f"<path d='{d}' class='clock'/>")

    arrival=waveform.get("arrival_ns")
    if isinstance(arrival,(int,float)):
        ax=x(arrival); y=rows["data"]
        parts.append(f"<path d='M{left},{y+22} L{ax:.2f},{y+22} L{ax:.2f},{y-22} L{width-right},{y-22}' class='data'/>")
        parts.append(f"<text x='{ax+5:.2f}' y='{y-30}' class='meta'>arrival {arrival:.4g} ns</text>")

    setup=waveform.get("setup_window_ns")
    hold=waveform.get("hold_window_ns")
    if setup:
        x1,x2=x(setup[0]),x(setup[1]); parts.append(f"<rect x='{min(x1,x2):.2f}' y='292' width='{abs(x2-x1):.2f}' height='66' class='setup'/>")
    if hold:
        x1,x2=x(hold[0]),x(hold[1]); parts.append(f"<rect x='{min(x1,x2):.2f}' y='292' width='{abs(x2-x1):.2f}' height='66' class='hold'/>")
    req=waveform.get("required_ns")
    if isinstance(req,(int,float)):
        rx=x(req); parts.append(f"<line x1='{rx:.2f}' y1='280' x2='{rx:.2f}' y2='360' class='req'/><text x='{rx+5:.2f}' y='287' class='meta'>required {req:.4g} ns</text>")
    for marker in waveform.get("markers",[]):
        if marker["name"] in {"required","data_arrival"}: continue
        xx=x(marker["time_ns"]); parts.append(f"<line x1='{xx:.2f}' y1='72' x2='{xx:.2f}' y2='360' class='marker'/><text x='{xx+4:.2f}' y='70' class='meta'>{html.escape(marker['name'])}</text>")
    parts.append("<text x='95' y='405' class='meta'>red zone = setup requirement · amber zone = hold requirement · reconstructed explanatory waveform (not logic simulation)</text>")
    parts.append("</svg>")
    return "".join(parts)


def write_timing_waveform(report: dict, output: str | Path, *, json_output: str | Path | None = None, title: str = "OpenEDA Timing Waveform", **kwargs) -> dict:
    waveform = build_timing_waveform(report, **kwargs)
    out = Path(output); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_timing_waveform_svg(waveform, title=title), encoding="utf-8")
    result = dict(waveform)
    result["svg_output"] = str(out)
    if json_output:
        jp=Path(json_output); jp.parent.mkdir(parents=True,exist_ok=True); jp.write_text(json.dumps(waveform,indent=2,sort_keys=True)+"\n",encoding="utf-8")
        result["json_output"] = str(jp)
    return result
