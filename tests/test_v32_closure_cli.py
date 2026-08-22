import json
from pathlib import Path
import subprocess
import sys


def run(*args):
    return subprocess.run([sys.executable, '-m', 'openeda', *args], text=True, capture_output=True)


def snap(day, issue_id=None, *, severity='ERROR', waived=False, owner='sta', priority='P1'):
    issues=[]
    if issue_id:
        issues=[{
            'issue_id': issue_id, 'source':'openeda-internal-sta', 'category':'TIMING',
            'severity':severity, 'code':'TIMING_NOT_MET', 'message':'timing issue', 'object':'u1/D',
            'waived':waived, 'owner':owner, 'priority':priority,
        }]
    return {'schema':'openeda-closure-triage-v1','as_of':day,'issues':issues,'summary':{}}


def test_history_and_history_gate_cli(tmp_path: Path):
    p1=tmp_path/'r1.json'; p2=tmp_path/'r2.json'; p3=tmp_path/'r3.json'
    p1.write_text(json.dumps(snap('2026-08-01','OE-A')))
    p2.write_text(json.dumps(snap('2026-08-10','OE-A')))
    p3.write_text(json.dumps(snap('2026-08-20','OE-A')))
    history=tmp_path/'history.json'; html=tmp_path/'history.html'
    r=run('closure','history',str(p1),str(p2),str(p3),'-o',str(history),'--html',str(html))
    assert r.returncode == 0, r.stderr
    data=json.loads(history.read_text())
    assert data['summary']['oldest_open_age_days'] == 19
    assert html.exists()

    policy=tmp_path/'policy.json'
    policy.write_text(json.dumps({'max_open_issue_age_days':5}))
    gate=tmp_path/'gate.json'
    r=run('closure','history-gate',str(history),'--policy',str(policy),'-o',str(gate))
    assert r.returncode == 1
    assert json.loads(gate.read_text())['passed'] is False
    r=run('closure','history-gate',str(history),'--policy',str(policy),'--report-only')
    assert r.returncode == 0


def test_export_cli_writes_all_formats(tmp_path: Path):
    report={
        'schema':'openeda-closure-triage-v1','ready':False,
        'issues':[{
            'issue_id':'OE-A','source':'openeda-design-check-v1','category':'DESIGN','severity':'ERROR',
            'code':'BAD','message':'bad','object':'u1','waived':False,'owner':'physical','priority':'P1','change':'NEW'
        }]
    }
    src=tmp_path/'triage.json'; src.write_text(json.dumps(report))
    sarif=tmp_path/'closure.sarif'; junit=tmp_path/'closure.xml'; md=tmp_path/'closure.md'; manifest=tmp_path/'export.json'
    r=run('closure','export',str(src),'--sarif',str(sarif),'--junit',str(junit),'--markdown',str(md),'-o',str(manifest))
    assert r.returncode == 0, r.stderr
    assert sarif.exists() and junit.exists() and md.exists()
    assert json.loads(manifest.read_text())['summary']['outputs'] == 3


def test_export_cli_requires_at_least_one_format(tmp_path: Path):
    src=tmp_path/'triage.json'; src.write_text(json.dumps({'schema':'openeda-closure-triage-v1','issues':[]}))
    r=run('closure','export',str(src))
    assert r.returncode == 2
    assert 'at least one' in r.stderr
