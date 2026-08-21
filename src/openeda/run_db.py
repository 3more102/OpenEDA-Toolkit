from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from .reports import summarize_qor, compare_qor

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_utc TEXT NOT NULL,
  label TEXT NOT NULL,
  project TEXT,
  success INTEGER NOT NULL,
  report_path TEXT,
  openeda_version TEXT,
  git_commit TEXT,
  platform TEXT,
  qor_json TEXT NOT NULL,
  manifest_json TEXT,
  report_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_utc DESC);
CREATE INDEX IF NOT EXISTS idx_runs_label ON runs(label);
"""


def _connect(path: str | Path) -> sqlite3.Connection:
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(p); con.row_factory=sqlite3.Row; con.executescript(_SCHEMA); return con


def _load_json(value: str | Path | dict) -> tuple[dict, str | None]:
    if isinstance(value, dict): return value, None
    p=Path(value); return json.loads(p.read_text(encoding="utf-8")), str(p.resolve())


def record_run(db_path: str | Path, report: str | Path | dict, *, label: str | None = None, manifest: str | Path | dict | None = None) -> dict:
    rep,report_path=_load_json(report); man={}
    if manifest is not None: man,_=_load_json(manifest)
    elif report_path:
        candidate=Path(report_path).parent/"run_manifest.json"
        if candidate.exists(): man=json.loads(candidate.read_text(encoding="utf-8"))
    qor=rep.get("qor") if isinstance(rep.get("qor"),dict) else summarize_qor(rep)
    with _connect(db_path) as con:
        cur=con.execute("""INSERT INTO runs(created_utc,label,project,success,report_path,openeda_version,git_commit,platform,qor_json,manifest_json,report_json)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(
            datetime.now(timezone.utc).isoformat(), label or rep.get("project") or "run", rep.get("project"), int(bool(rep.get("success",False))), report_path,
            man.get("openeda_version"), man.get("git_commit"), man.get("platform") if isinstance(man.get("platform"),str) else None,
            json.dumps(qor,sort_keys=True), json.dumps(man,sort_keys=True) if man else None, json.dumps(rep,sort_keys=True)))
        run_id=cur.lastrowid
    return get_run(db_path,int(run_id))


def _row_to_dict(row: sqlite3.Row, *, include_report: bool = False) -> dict:
    d={k:row[k] for k in row.keys() if k not in {"qor_json","manifest_json","report_json"}}
    d["success"]=bool(d["success"]); d["qor"]=json.loads(row["qor_json"]); d["manifest"]=json.loads(row["manifest_json"]) if row["manifest_json"] else None
    if include_report: d["report"]=json.loads(row["report_json"])
    return d


def list_runs(db_path: str | Path, *, limit: int = 50) -> dict:
    if limit <= 0: raise ValueError("limit must be positive")
    with _connect(db_path) as con: rows=con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?",(limit,)).fetchall()
    return {"schema":"openeda-run-db-v1","database":str(Path(db_path).resolve()),"count":len(rows),"runs":[_row_to_dict(r) for r in rows]}


def get_run(db_path: str | Path, run_id: int) -> dict:
    with _connect(db_path) as con: row=con.execute("SELECT * FROM runs WHERE id=?",(int(run_id),)).fetchone()
    if row is None: raise ValueError(f"run id not found: {run_id}")
    return _row_to_dict(row,include_report=True)


def compare_runs(db_path: str | Path, baseline_id: int, current_id: int) -> dict:
    base=get_run(db_path,baseline_id); cur=get_run(db_path,current_id)
    return {"schema":"openeda-run-compare-v1","baseline_id":baseline_id,"current_id":current_id,"comparison":compare_qor(cur["qor"],base["qor"])}


def evaluate_regression(comparison: dict, thresholds: dict[str, float]) -> dict:
    metrics=comparison.get("comparison",comparison).get("metrics",{})
    findings=[]
    aliases={
        "area_percent":"area", "power_percent":"power", "wirelength_percent":"wirelength", "tns_percent":"tns", "wns_ns":"slack"
    }
    for key,limit in thresholds.items():
        token=aliases.get(key,key).lower(); limit=float(limit)
        matched=[(name,row) for name,row in metrics.items() if token in name.lower()]
        for name,row in matched:
            dp=row.get("delta_percent"); delta=row.get("delta")
            if key=="wns_ns": violated=(delta is not None and delta < -abs(limit)); observed=delta
            else:
                # For area/power/wirelength/TNS thresholds, positive percent change is treated as regression.
                violated=(dp is not None and dp > abs(limit)); observed=dp
            if violated: findings.append({"threshold":key,"metric":name,"limit":limit,"observed":observed})
    return {"schema":"openeda-regression-gates-v1","passed":not findings,"violations":findings,"thresholds":{k:float(v) for k,v in thresholds.items()}}
