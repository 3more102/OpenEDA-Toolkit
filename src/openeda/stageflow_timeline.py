from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any, Mapping


def _dt(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


def render_stageflow_timeline_html(report: Mapping[str, Any], *, title: str = 'OpenEDA StageFlow Timeline') -> str:
    rows = list(report.get('stages', [])) if isinstance(report.get('stages'), list) else []
    starts = [_dt(row.get('started_utc')) for row in rows]
    starts = [x for x in starts if x is not None]
    origin = min(starts) if starts else None

    rendered = []
    for index, row in enumerate(rows):
        name = str(row.get('name', f'stage-{index}'))
        status = str(row.get('status', 'unknown'))
        group = row.get('resource_group') or ''
        worker = row.get('worker') or ''
        duration = row.get('duration_ms')
        start = _dt(row.get('started_utc'))
        offset_ms = 0.0
        if origin is not None and start is not None:
            offset_ms = max(0.0, (start - origin).total_seconds() * 1000.0)
        duration_ms = float(duration) if isinstance(duration, (int, float)) else 0.0
        rendered.append({
            'name': name, 'status': status, 'group': str(group), 'worker': str(worker),
            'duration_ms': duration_ms, 'offset_ms': offset_ms,
            'cache_hit': bool(row.get('cache_hit')),
        })

    span = max((r['offset_ms'] + max(r['duration_ms'], 1.0) for r in rendered), default=1.0)
    scheduler = report.get('scheduler') if isinstance(report.get('scheduler'), Mapping) else {}
    summary = report.get('summary') if isinstance(report.get('summary'), Mapping) else {}

    def bar(row: Mapping[str, Any]) -> str:
        left = min(98.0, 100.0 * float(row['offset_ms']) / span)
        width = max(0.8, 100.0 * max(float(row['duration_ms']), 1.0) / span)
        width = min(width, max(0.8, 100.0 - left))
        label = 'cached' if row['cache_hit'] else f"{row['duration_ms']:.2f} ms"
        return (
            f'<div class="track"><div class="bar status-{escape(str(row["status"]))}" '
            f'style="margin-left:{left:.3f}%;width:{width:.3f}%">{escape(label)}</div></div>'
        )

    body_rows = ''.join(
        '<tr>'
        f'<td>{escape(r["name"])}</td>'
        f'<td>{escape(r["status"])}</td>'
        f'<td>{escape(r["group"])}</td>'
        f'<td>{escape(r["worker"])}</td>'
        f'<td>{r["duration_ms"]:.2f}</td>'
        f'<td>{bar(r)}</td>'
        '</tr>'
        for r in rendered
    )
    return f'''<!doctype html>
<html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:24px;max-width:1400px}}
.cards{{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}}
.card{{border:1px solid #bbb;border-radius:8px;padding:10px 14px;min-width:140px}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{border-bottom:1px solid #ddd;padding:8px;text-align:left;vertical-align:middle}}
.track{{height:22px;background:#eee;border-radius:4px;overflow:hidden;min-width:320px}}
.bar{{height:100%;min-width:2px;border-radius:4px;padding:2px 5px;box-sizing:border-box;overflow:hidden;white-space:nowrap}}
.status-passed{{background:#b8e0c2}}.status-cached{{background:#c9d7ef}}.status-failed,.status-unavailable,.status-blocked{{background:#f0b5b5}}
code{{font-family:ui-monospace,monospace}}
</style></head><body>
<h1>{escape(title)}</h1>
<div class="cards">
<div class="card"><strong>Scheduler</strong><br>{escape(str(scheduler.get('mode','serial')))}</div>
<div class="card"><strong>Workers</strong><br>{escape(str(scheduler.get('max_workers',1)))}</div>
<div class="card"><strong>Peak parallelism</strong><br>{escape(str(scheduler.get('max_parallel_observed',1)))}</div>
<div class="card"><strong>Blocking failures</strong><br>{escape(str(summary.get('blocking_failures',0)))}</div>
</div>
<table><thead><tr><th>Stage</th><th>Status</th><th>Resource</th><th>Worker</th><th>Duration ms</th><th>Timeline</th></tr></thead>
<tbody>{body_rows}</tbody></table>
<p><small>Timeline is derived from OpenEDA orchestration timestamps. It is execution telemetry, not silicon timing data.</small></p>
</body></html>'''


def write_stageflow_timeline_html(report: Mapping[str, Any], output: str | Path, *, title: str = 'OpenEDA StageFlow Timeline') -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_stageflow_timeline_html(report, title=title), encoding='utf-8')
    return path
