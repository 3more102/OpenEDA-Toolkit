import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def run(tmp: Path,*args: str):
    env=os.environ.copy(); env['PYTHONPATH']=str(ROOT/'src')
    return subprocess.run([sys.executable,'-m','openeda',*args],cwd=tmp,env=env,text=True,capture_output=True)

def test_v31_end_to_end_examples(tmp_path: Path):
    baseline=tmp_path/'baseline.json'; current=tmp_path/'current.json'; triage=tmp_path/'triage.json'; gate=tmp_path/'gate.json'; html=tmp_path/'triage.html'
    assert run(tmp_path,'closure','build',str(ROOT/'examples/v31/baseline_design_check.json'),'-o',str(baseline)).returncode == 0
    assert run(tmp_path,'closure','build',str(ROOT/'examples/v31/current_design_check.json'),'-o',str(current)).returncode == 0
    p=run(tmp_path,'closure','triage',str(current),'--assignments',str(ROOT/'examples/v31/assignments.json'),'--baseline',str(baseline),'--html',str(html),'-o',str(triage))
    assert p.returncode == 0, p.stderr
    t=json.loads(triage.read_text())
    assert t['summary']['assigned_open'] == 2
    assert t['summary']['unassigned_open_errors'] == 0
    assert t['summary']['assignment_conflicts'] == 0
    assert t['summary']['change']['NEW'] == 1
    assert t['summary']['change']['PERSISTENT'] == 1
    assert {x['owner'] for x in t['issues']} == {'physical-team','integration-team'}
    assert html.is_file()
    p=run(tmp_path,'closure','gate',str(triage),'--policy',str(ROOT/'examples/v31/closure_policy.json'),'-o',str(gate))
    assert p.returncode == 0, p.stderr
    g=json.loads(gate.read_text())
    assert g['passed'] is True and g['summary']['failed_checks'] == 0


def test_v31_public_version():
    import openeda
    assert openeda.__version__ == '3.5.0'
