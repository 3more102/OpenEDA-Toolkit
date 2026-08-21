import json
import os
from pathlib import Path
import subprocess
import sys


def run_cli(tmp_path: Path, *args: str):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    return subprocess.run([sys.executable, "-m", "openeda", *args], cwd=tmp_path, env=env, text=True, capture_output=True)


def write_report(path: Path, code="BAD", severity="ERROR", obj="u1"):
    path.write_text(json.dumps({"schema": "openeda-design-check-v1", "findings": [{"severity": severity, "code": code, "message": code, "object": obj}]}))


def test_closure_cli_build_gate_and_html(tmp_path: Path):
    report = tmp_path / "report.json"; write_report(report)
    out = tmp_path / "closure.json"; html = tmp_path / "closure.html"
    proc = run_cli(tmp_path, "closure", "build", str(report), "--as-of", "2026-08-21", "--html", str(html), "-o", str(out), "--fail-on-open-error")
    assert proc.returncode == 1, proc.stderr
    data = json.loads(out.read_text())
    assert data["ready"] is False and data["summary"]["open_errors"] == 1
    assert html.is_file() and "OE-" in html.read_text()


def test_closure_cli_active_waiver_closes_gate(tmp_path: Path):
    report = tmp_path / "report.json"; write_report(report, code="TEMP", obj="u_tmp")
    waivers = tmp_path / "waivers.json"
    waivers.write_text(json.dumps({"waivers": [{"id": "W1", "code": "TEMP", "object": "u_*", "justification": "temporary", "expires": "2026-12-31"}]}))
    proc = run_cli(tmp_path, "closure", "build", str(report), "--waivers", str(waivers), "--as-of", "2026-08-21", "--fail-on-open-error")
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["ready"] is True and data["summary"]["waived"] == 1


def test_closure_cli_diff_fails_on_new_error(tmp_path: Path):
    base_report = tmp_path / "base_report.json"; write_report(base_report, code="OLD", severity="WARNING", obj="u_old")
    cur_report = tmp_path / "cur_report.json"; write_report(cur_report, code="NEW_ERR", severity="ERROR", obj="u_new")
    base = tmp_path / "base.json"; cur = tmp_path / "cur.json"
    assert run_cli(tmp_path, "closure", "build", str(base_report), "--as-of", "2026-08-21", "-o", str(base)).returncode == 0
    assert run_cli(tmp_path, "closure", "build", str(cur_report), "--as-of", "2026-08-21", "-o", str(cur)).returncode == 0
    proc = run_cli(tmp_path, "closure", "diff", str(base), str(cur), "--fail-on-new-error")
    assert proc.returncode == 1
    data = json.loads(proc.stdout)
    assert data["summary"]["new"] == 1 and data["summary"]["resolved"] == 1
