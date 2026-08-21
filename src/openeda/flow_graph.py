from __future__ import annotations

from html import escape
from pathlib import Path


def _status(stage: dict) -> str:
    if stage.get("skipped"): return "skipped"
    reason=str(stage.get("reason","")).lower()
    if "unavailable" in reason or stage.get("status") == "UNAVAILABLE": return "unavailable"
    if stage.get("success",True):
        if stage.get("warning") or stage.get("warnings"): return "warning"
        return "passed"
    return "failed"


def build_flow_graph(report: dict) -> dict:
    stages=report.get("stages",{}) if isinstance(report,dict) else {}
    nodes=[]; edges=[]; previous=None
    for index,(name,data) in enumerate(stages.items()):
        if not isinstance(data,dict): data={"success":True,"detail":data}
        node={"id":name,"label":name.replace("_"," "),"status":_status(data),"index":index,"backend":data.get("backend"),"reason":data.get("reason")}
        nodes.append(node)
        if previous is not None: edges.append({"from":previous,"to":name})
        previous=name
    return {"schema":"openeda-flow-graph-v1","project":report.get("project"),"success":bool(report.get("success",False)),"nodes":nodes,"edges":edges}


def write_flow_graph(report: dict, path: str | Path, *, title: str="OpenEDA Flow Graph") -> Path:
    graph=build_flow_graph(report); p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    width=900; row_h=74; height=max(180,80+len(graph["nodes"])*row_h)
    colors={"passed":"#dcfce7","failed":"#fee2e2","warning":"#fef3c7","skipped":"#e5e7eb","unavailable":"#e0e7ff"}
    borders={"passed":"#15803d","failed":"#b91c1c","warning":"#b45309","skipped":"#6b7280","unavailable":"#4338ca"}
    svg=[]
    for i,node in enumerate(graph["nodes"]):
        y=40+i*row_h
        if i>0: svg.append(f'<line x1="450" y1="{y-24}" x2="450" y2="{y}" stroke="#94a3b8" stroke-width="2" marker-end="url(#arrow)"/>')
        st=node["status"]; label=escape(node["label"]); backend=escape(str(node.get("backend") or ""))
        svg.append(f'<rect x="250" y="{y}" width="400" height="48" rx="10" fill="{colors[st]}" stroke="{borders[st]}" stroke-width="2"/>')
        svg.append(f'<text x="270" y="{y+21}" font-family="system-ui" font-size="15" font-weight="700">{label}</text>')
        svg.append(f'<text x="270" y="{y+39}" font-family="system-ui" font-size="11" fill="#475569">{escape(st.upper())} {backend}</text>')
    legend=' '.join(f'<span><i style="background:{colors[k]};border-color:{borders[k]}"></i>{k}</span>' for k in colors)
    html=f'''<!doctype html><html><head><meta charset="utf-8"><title>{escape(title)}</title>
<style>body{{font-family:system-ui;margin:2rem;color:#0f172a}}.wrap{{max-width:960px;margin:auto}}.legend{{display:flex;gap:14px;flex-wrap:wrap;margin:1rem 0}}.legend i{{display:inline-block;width:12px;height:12px;border:1px solid;margin-right:5px;vertical-align:-1px}}svg{{width:100%;height:auto;border:1px solid #e2e8f0;border-radius:12px;background:#fff}}</style></head><body><div class="wrap"><h1>{escape(title)}</h1><p>Project: {escape(str(graph.get("project") or "project"))} — {'PASS' if graph['success'] else 'FAIL'}</p><div class="legend">{legend}</div><svg viewBox="0 0 {width} {height}" role="img" aria-label="OpenEDA flow DAG"><defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#94a3b8"/></marker></defs>{''.join(svg)}</svg></div></body></html>'''
    p.write_text(html,encoding="utf-8"); return p
