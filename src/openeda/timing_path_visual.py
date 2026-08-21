from __future__ import annotations

from pathlib import Path
import html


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


def render_timing_path_svg(report: dict, *, path_index: int = 0, title: str = "OpenEDA Timing Path") -> str:
    timing = _find_timing(report)
    paths = timing.get("top_paths", [])
    if not isinstance(paths, list) or not paths:
        raise ValueError("timing report contains no top_paths")
    if path_index < 0 or path_index >= len(paths):
        raise ValueError(f"path_index must be between 0 and {len(paths)-1}")
    row = paths[path_index]
    path = row.get("path", []) if isinstance(row, dict) else []
    if not isinstance(path, list) or not path:
        raise ValueError("selected timing path contains no path nodes")

    arrivals = timing.get("arrivals", {}) if isinstance(timing.get("arrivals"), dict) else {}
    required = timing.get("required", {}) if isinstance(timing.get("required"), dict) else {}
    slacks = timing.get("slack", {}) if isinstance(timing.get("slack"), dict) else {}

    box_w, box_h, gap = 190, 86, 38
    margin_x, margin_y = 30, 72
    per_row = min(5, max(1, len(path)))
    rows = (len(path) + per_row - 1) // per_row
    width = margin_x * 2 + per_row * box_w + (per_row - 1) * gap
    height = margin_y + rows * (box_h + 74) + 50
    parts = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>",
             "<style>text{font-family:system-ui,sans-serif;fill:#202124}.mono{font-family:ui-monospace,monospace}.box{fill:#fff;stroke:#555;stroke-width:1.5}.arrow{stroke:#555;stroke-width:2;fill:none}.bad{fill:#fff0f0;stroke:#b3261e}.meta{font-size:12px}.node{font-size:13px;font-weight:600}</style>",
             "<defs><marker id='arrow' markerWidth='8' markerHeight='8' refX='7' refY='4' orient='auto'><path d='M0,0 L8,4 L0,8 z' fill='#555'/></marker></defs>",
             f"<text x='{margin_x}' y='30' font-size='20' font-weight='700'>{html.escape(title)}</text>",
             f"<text x='{margin_x}' y='52' class='meta'>path #{path_index} · kind={html.escape(str(row.get('kind','')))} · slack={html.escape(str(row.get('slack','n/a')))} ns · endpoint={html.escape(str(row.get('endpoint','')))}</text>"]

    coords: list[tuple[float, float]] = []
    for i, node in enumerate(path):
        rr, cc = divmod(i, per_row)
        # snake rows to keep arrows visually continuous
        disp_col = cc if rr % 2 == 0 else per_row - 1 - cc
        x = margin_x + disp_col * (box_w + gap)
        y = margin_y + rr * (box_h + 74)
        coords.append((x, y))
    for i in range(len(coords) - 1):
        x1, y1 = coords[i]; x2, y2 = coords[i+1]
        if abs(y2-y1) < 1:
            if x2 > x1:
                sx, sy, ex, ey = x1+box_w, y1+box_h/2, x2, y2+box_h/2
            else:
                sx, sy, ex, ey = x1, y1+box_h/2, x2+box_w, y2+box_h/2
            parts.append(f"<path class='arrow' marker-end='url(#arrow)' d='M{sx},{sy} L{ex},{ey}'/>")
        else:
            sx, sy = x1 + box_w/2, y1+box_h
            ex, ey = x2 + box_w/2, y2
            mid = (sy+ey)/2
            parts.append(f"<path class='arrow' marker-end='url(#arrow)' d='M{sx},{sy} L{sx},{mid} L{ex},{mid} L{ex},{ey}'/>")
    for i, node in enumerate(path):
        x, y = coords[i]
        arr = arrivals.get(node)
        req = required.get(node)
        slk = slacks.get(node)
        bad = isinstance(slk, (int, float)) and slk < 0
        cls = "box bad" if bad else "box"
        label = html.escape(str(node))
        if len(label) > 26:
            label = label[:23] + "…"
        parts.append(f"<rect class='{cls}' x='{x}' y='{y}' width='{box_w}' height='{box_h}' rx='8'/>")
        parts.append(f"<text class='node mono' x='{x+10}' y='{y+22}'>{label}</text>")
        parts.append(f"<text class='meta' x='{x+10}' y='{y+43}'>arrival: {html.escape(str(arr if arr is not None else 'n/a'))}</text>")
        parts.append(f"<text class='meta' x='{x+10}' y='{y+59}'>required: {html.escape(str(req if req is not None else 'n/a'))}</text>")
        parts.append(f"<text class='meta' x='{x+10}' y='{y+75}'>slack: {html.escape(str(slk if slk is not None else 'n/a'))}</text>")
    parts.append("</svg>")
    return "".join(parts)


def write_timing_path_svg(report: dict, output: str | Path, *, path_index: int = 0, title: str = "OpenEDA Timing Path") -> Path:
    out = Path(output); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_timing_path_svg(report, path_index=path_index, title=title), encoding="utf-8")
    return out
