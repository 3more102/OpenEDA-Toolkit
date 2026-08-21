from __future__ import annotations

from pathlib import Path
import html
import json

from .reports import read_qor_history


def _metric_rows(entries: list[dict]) -> dict[str, list[tuple[str, float]]]:
    rows: dict[str, list[tuple[str, float]]] = {}
    for entry in entries:
        label = str(entry.get("label", "run"))
        qor = entry.get("qor", {})
        stack = [("", qor)]
        while stack:
            prefix, obj = stack.pop()
            if isinstance(obj, dict):
                for key, value in obj.items():
                    name = f"{prefix}.{key}" if prefix else str(key)
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        rows.setdefault(name, []).append((label, float(value)))
                    elif isinstance(value, dict):
                        stack.append((name, value))
    return rows


def write_qor_dashboard(history_path: str | Path, output: str | Path, *, title: str = "OpenEDA QoR Dashboard") -> Path:
    history = read_qor_history(history_path)
    entries = history["entries"]
    metrics = _metric_rows(entries)
    cards = []
    if entries:
        latest = entries[-1].get("qor", {})
        for key in ("success", "timing", "power", "physical", "atpg"):
            if key in latest:
                cards.append((key, latest[key]))
    metric_blocks = []
    for name, points in sorted(metrics.items()):
        if len(points) < 2:
            continue
        values = [v for _, v in points]
        lo, hi = min(values), max(values)
        span = hi - lo or 1.0
        coords=[]
        for i, (_, value) in enumerate(points):
            x = 10 + (280 * i / max(1, len(points)-1))
            y = 90 - 70 * (value-lo)/span
            coords.append(f"{x:.1f},{y:.1f}")
        labels = " / ".join(html.escape(label) for label, _ in points)
        metric_blocks.append(f"""<section class='metric' data-metric='{html.escape(name.lower())}'><h3>{html.escape(name)}</h3>
<svg viewBox='0 0 300 100' role='img' aria-label='{html.escape(name)} trend'><polyline points='{' '.join(coords)}'/></svg>
<div class='small'>{labels}</div><div>latest: <b>{values[-1]:.6g}</b></div></section>""")
    card_html = "".join(f"<div class='card'><b>{html.escape(str(k))}</b><pre>{html.escape(json.dumps(v, indent=2))}</pre></div>" for k,v in cards)
    js = "const input=document.getElementById('metric-filter');if(input){input.addEventListener('input',()=>{const q=input.value.trim().toLowerCase();document.querySelectorAll('[data-metric]').forEach(el=>{el.hidden=Boolean(q && !el.dataset.metric.includes(q));});});}"
    doc=f"""<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;background:#111;color:#eee}}h1{{margin-bottom:6px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}}.card,.metric{{background:#1b1b1b;border:1px solid #333;border-radius:10px;padding:14px}}pre{{white-space:pre-wrap}}svg{{width:100%;height:120px;background:#151515}}polyline{{fill:none;stroke:currentColor;stroke-width:2}}.small{{font-size:12px;opacity:.7;overflow-wrap:anywhere}}input{{background:#1b1b1b;color:#eee;border:1px solid #444;border-radius:6px;padding:8px 10px;margin:0 0 14px 8px;min-width:260px}}</style></head><body>
<h1>{html.escape(title)}</h1><p>{len(entries)} recorded run(s); generated locally with no external JavaScript dependencies.</p>
<div class='grid'>{card_html}</div><h2>Metric history</h2>
<label for='metric-filter'>Filter metrics</label> <input id='metric-filter' type='search' placeholder='slack, power, area…'>
<div class='grid' id='metric-grid'>{''.join(metric_blocks) or '<p>Need at least two runs with numeric QoR metrics.</p>'}</div>
<script>{js}</script>
</body></html>"""
    out=Path(output); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(doc,encoding="utf-8"); return out
