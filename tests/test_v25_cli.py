from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def _run(*args: str):
    env=dict(os.environ); env['PYTHONPATH']=str(ROOT/'src')
    return subprocess.run([sys.executable,'-m','openeda',*args],cwd=ROOT,env=env,text=True,capture_output=True)


def test_spef_coupling_rank_cli():
    proc=_run('spef-coupling-rank','examples/coupled.spef','--activity','examples/v25/activity.json','--top','1')
    assert proc.returncode == 0, proc.stderr
    r=json.loads(proc.stdout)
    assert r['rows_returned'] == 1
    assert r['ranking'][0]['aggressor'] == 'n2'


def test_clock_tree_cli_pass_and_fail():
    good=_run('clock-tree-check','examples/v25/clock_tree.json','--max-skew','0.04','--max-fanout','2','--fail-on-violation')
    assert good.returncode == 0, good.stderr
    assert json.loads(good.stdout)['passed'] is True
    bad=_run('clock-tree-check','examples/v25/clock_tree.json','--max-skew','0.01','--fail-on-violation')
    assert bad.returncode == 1
    assert json.loads(bad.stdout)['passed'] is False


def test_ir_network_cli_pass_and_fail():
    good=_run('ir-network','examples/v25/ir_network.json','--max-drop-percent','3','--fail-on-violation')
    assert good.returncode == 0, good.stderr
    r=json.loads(good.stdout)
    assert r['passed'] is True
    assert r['worst_node']['node'] == 'cpu_region'
    bad=_run('ir-network','examples/v25/ir_network.json','--max-drop-percent','1','--fail-on-violation')
    assert bad.returncode == 1
    assert json.loads(bad.stdout)['passed'] is False
