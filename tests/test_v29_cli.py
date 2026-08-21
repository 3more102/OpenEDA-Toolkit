from pathlib import Path
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def _run(*args):
    env=dict(os.environ); env['PYTHONPATH']=str(ROOT/'src')
    return subprocess.run([sys.executable,'-m','openeda',*map(str,args)],cwd=ROOT,env=env,text=True,capture_output=True)


def test_power_intent_cli_example(tmp_path: Path):
    out=tmp_path/'power.json'
    p=_run('power-intent-check','--netlist','examples/v29/low_power_netlist.json','--intent','examples/v29/power_intent.json','--fail-on-error','-o',out)
    assert p.returncode==0, p.stderr
    data=json.loads(out.read_text())
    assert data['ready'] is True
    assert data['summary']['domains']==2
    assert data['summary']['crossing_errors']==0
    row=next(x for x in data['crossings'] if x['source']['object']=='u_core/src/Y')
    assert row['level_shifter_required'] and row['isolation_required']
    assert [x['cell_type'] for x in row['interface_path']]==['LS_UP','ISO0']


def test_upf_info_cli_reports_unsupported(tmp_path: Path):
    out=tmp_path/'upf.json'
    p=_run('upf-info','examples/v29/design.upf','-o',out)
    assert p.returncode==0, p.stderr
    data=json.loads(out.read_text())
    assert data['summary']['commands']==11
    assert data['summary']['unsupported_commands']==1
    assert data['unsupported'][0]['command']=='set_port_attributes'
    strict=_run('upf-info','examples/v29/design.upf','--fail-on-unsupported')
    assert strict.returncode==1
