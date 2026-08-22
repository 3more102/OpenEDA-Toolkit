import json
from pathlib import Path
import subprocess
import sys

import openeda

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/'examples'/'v32'

def run(*args):
    return subprocess.run([sys.executable,'-m','openeda',*args],cwd=ROOT,text=True,capture_output=True)

def test_v32_version():
    assert openeda.__version__ == '3.5.0'

def test_v32_history_example(tmp_path):
    out=tmp_path/'history.json'; html=tmp_path/'history.html'
    r=run('closure','history',str(EX/'run_2026-08-01.json'),str(EX/'run_2026-08-08.json'),str(EX/'run_2026-08-22.json'),'-o',str(out),'--html',str(html))
    assert r.returncode == 0, r.stderr
    data=json.loads(out.read_text())
    assert data['summary']['runs'] == 3
    assert data['summary']['current_open'] == 2
    assert data['summary']['current_open_errors'] == 1
    assert data['summary']['currently_waived'] == 1
    assert data['summary']['reopened_issues'] == 1
    assert data['summary']['oldest_open_age_days'] == 21
    assert data['summary']['max_current_persistent_runs'] == 3
    assert html.exists()

def test_v32_history_gate_and_export_examples(tmp_path):
    history=tmp_path/'history.json'
    assert run('closure','history',str(EX/'run_2026-08-01.json'),str(EX/'run_2026-08-08.json'),str(EX/'run_2026-08-22.json'),'-o',str(history)).returncode == 0
    gate=tmp_path/'gate.json'
    r=run('closure','history-gate',str(history),'--policy',str(EX/'history_policy.json'),'-o',str(gate))
    assert r.returncode == 0, r.stderr
    assert json.loads(gate.read_text())['passed'] is True
    strict=run('closure','history-gate',str(history),'--policy',str(EX/'strict_history_policy.json'))
    assert strict.returncode == 1

    sarif=tmp_path/'closure.sarif'; junit=tmp_path/'closure.xml'; md=tmp_path/'closure.md'
    r=run('closure','export',str(EX/'run_2026-08-22.json'),'--sarif',str(sarif),'--junit',str(junit),'--markdown',str(md))
    assert r.returncode == 0, r.stderr
    assert sarif.exists() and junit.exists() and md.exists()
    assert json.loads(sarif.read_text())['version'] == '2.1.0'
