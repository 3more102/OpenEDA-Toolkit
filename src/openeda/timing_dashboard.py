from __future__ import annotations

from pathlib import Path
import html
import json


def _find_timing(report: dict) -> dict:
    for key in ("post_route_sta","sta"):
        if isinstance(report.get(key),dict): return report[key]
    stages=report.get("stages",{}) if isinstance(report,dict) else {}
    for key in ("post_route_sta","internal_sta","mmmc"):
        if isinstance(stages.get(key),dict): return stages[key]
    return {}


def write_timing_dashboard(report: dict, output: str | Path, *, title: str="OpenEDA Timing Explorer") -> Path:
    timing=_find_timing(report)
    paths=timing.get("top_paths",[]) if isinstance(timing,dict) else []
    if not isinstance(paths,list): paths=[]
    rows=[]
    for i,p in enumerate(paths,1):
        if not isinstance(p,dict): continue
        slack=p.get("slack",""); check=p.get("check",p.get("kind",p.get("critical_check","")))
        endpoint=p.get("endpoint",p.get("destination",p.get("capture_pin","")))
        launch=p.get("launch_clock",p.get("source_domain",p.get("startpoint","")))
        capture=p.get("capture_clock",p.get("destination_domain",p.get("clock","")))
        path=p.get("path",[]); path_text=" → ".join(map(str,path)) if isinstance(path,list) else str(path)
        rows.append(f"<tr data-search='{html.escape((str(check)+' '+str(endpoint)+' '+str(launch)+' '+str(capture)+' '+path_text).lower())}'><td>{i}</td><td>{html.escape(str(check))}</td><td>{html.escape(str(slack))}</td><td>{html.escape(str(launch))}</td><td>{html.escape(str(capture))}</td><td>{html.escape(str(endpoint))}</td><td class='path'>{html.escape(path_text)}</td></tr>")
    critical=" → ".join(map(str,timing.get("critical_path",[]))) if isinstance(timing.get("critical_path"),list) else ""
    raw=html.escape(json.dumps(timing,indent=2))
    js="const q=document.getElementById('q');q.addEventListener('input',()=>{const s=q.value.toLowerCase();document.querySelectorAll('tbody tr').forEach(r=>r.hidden=!!s&&!r.dataset.search.includes(s));});"
    doc=f"""<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>
body{{font-family:system-ui,sans-serif;margin:24px;color:#202124}}.cards{{display:flex;gap:12px;flex-wrap:wrap}}.card{{padding:12px 16px;border:1px solid #ddd;border-radius:10px}}table{{border-collapse:collapse;width:100%;margin-top:16px}}th,td{{padding:8px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}}.path{{font-family:ui-monospace,monospace;font-size:12px;max-width:520px;overflow-wrap:anywhere}}input{{padding:8px 10px;min-width:320px}}pre{{background:#111;color:#eee;padding:12px;border-radius:8px;overflow:auto}}</style></head><body>
<h1>{html.escape(title)}</h1><div class='cards'><div class='card'>Worst slack<br><b>{html.escape(str(timing.get('worst_slack','n/a')))}</b></div><div class='card'>Setup<br><b>{html.escape(str(timing.get('worst_setup_slack','n/a')))}</b></div><div class='card'>Hold<br><b>{html.escape(str(timing.get('worst_hold_slack','n/a')))}</b></div><div class='card'>Critical check<br><b>{html.escape(str(timing.get('critical_check','n/a')))}</b></div></div>
<p><b>Critical path:</b> {html.escape(critical or 'n/a')}</p><label>Filter paths <input id='q' type='search' placeholder='clock, endpoint, check, node…'></label>
<table><thead><tr><th>#</th><th>Check</th><th>Slack</th><th>Launch</th><th>Capture</th><th>Endpoint</th><th>Path</th></tr></thead><tbody>{''.join(rows) or '<tr><td colspan=7>No top_paths in timing report.</td></tr>'}</tbody></table>
<details><summary>Raw timing JSON</summary><pre>{raw}</pre></details><script>{js}</script></body></html>"""
    out=Path(output); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(doc,encoding="utf-8"); return out
