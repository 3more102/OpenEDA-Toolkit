import json
import os
from pathlib import Path
import subprocess
import sys


def run_cli(tmp_path: Path,*args: str):
    env=os.environ.copy(); env["PYTHONPATH"]=str(Path(__file__).resolve().parents[1]/"src")
    return subprocess.run([sys.executable,"-m","openeda",*args],cwd=tmp_path,env=env,text=True,capture_output=True)


def write_ledger(path: Path, findings):
    report=path.with_name(path.stem+"_report.json")
    report.write_text(json.dumps({"schema":"openeda-design-check-v1","findings":findings}))
    p=run_cli(path.parent,"closure","build",str(report),"-o",str(path))
    assert p.returncode == 0, p.stderr


def test_closure_triage_cli_assigns_and_renders_html(tmp_path: Path):
    ledger=tmp_path/"ledger.json"
    write_ledger(ledger,[{"severity":"ERROR","code":"BAD","message":"bad","object":"u1"}])
    assignments=tmp_path/"assignments.json"
    assignments.write_text(json.dumps({"assignments":[{"id":"DESIGN","owner":"physical-team","category":"DESIGN","priority":"P0"}]}))
    out=tmp_path/"triage.json"; html=tmp_path/"triage.html"
    p=run_cli(tmp_path,"closure","triage",str(ledger),"--assignments",str(assignments),"--html",str(html),"-o",str(out))
    assert p.returncode == 0, p.stderr
    data=json.loads(out.read_text())
    assert data["issues"][0]["owner"] == "physical-team"
    assert data["issues"][0]["priority"] == "P0"
    assert "physical-team" in html.read_text()


def test_closure_triage_cli_baseline_marks_new(tmp_path: Path):
    base=tmp_path/"base.json"; cur=tmp_path/"cur.json"
    write_ledger(base,[{"severity":"WARNING","code":"OLD","message":"old","object":"u0"}])
    write_ledger(cur,[{"severity":"ERROR","code":"NEW","message":"new","object":"u1"}])
    p=run_cli(tmp_path,"closure","triage",str(cur),"--baseline",str(base))
    assert p.returncode == 0, p.stderr
    data=json.loads(p.stdout)
    assert data["issues"][0]["change"] == "NEW"


def test_closure_gate_cli_fails_policy(tmp_path: Path):
    ledger=tmp_path/"ledger.json"
    write_ledger(ledger,[{"severity":"ERROR","code":"BAD","message":"bad","object":"u1"}])
    triage=tmp_path/"triage.json"
    assert run_cli(tmp_path,"closure","triage",str(ledger),"-o",str(triage)).returncode == 0
    policy=tmp_path/"policy.json"; policy.write_text(json.dumps({"max_open_errors":0,"max_unassigned_open_errors":0}))
    out=tmp_path/"gate.json"
    p=run_cli(tmp_path,"closure","gate",str(triage),"--policy",str(policy),"-o",str(out))
    assert p.returncode == 1
    data=json.loads(out.read_text())
    assert data["passed"] is False and data["summary"]["failed_checks"] == 2


def test_closure_gate_report_only_returns_zero(tmp_path: Path):
    ledger=tmp_path/"ledger.json"
    write_ledger(ledger,[{"severity":"ERROR","code":"BAD","message":"bad","object":"u1"}])
    triage=tmp_path/"triage.json"
    assert run_cli(tmp_path,"closure","triage",str(ledger),"-o",str(triage)).returncode == 0
    policy=tmp_path/"policy.json"; policy.write_text(json.dumps({"max_open_errors":0}))
    p=run_cli(tmp_path,"closure","gate",str(triage),"--policy",str(policy),"--report-only")
    assert p.returncode == 0
    assert json.loads(p.stdout)["passed"] is False
