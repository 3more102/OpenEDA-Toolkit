import json
from pathlib import Path

from openeda.cli import main


def _write_project(tmp_path: Path) -> Path:
    (tmp_path/'clean.sv').write_text('module clean(input logic a, output logic y); assign y=a; endmodule\n')
    p=tmp_path/'project.json'
    p.write_text(json.dumps({
        'name':'cli-stageflow','sources':['clean.sv'],'build_dir':'build',
        'sta':{'enabled':False},
    }))
    return p


def test_stageflow_cli_plan(monkeypatch, capsys, tmp_path):
    p=_write_project(tmp_path)
    monkeypatch.setattr('sys.argv',['openeda','stageflow','plan',str(p)])
    assert main() == 0
    data=json.loads(capsys.readouterr().out)
    assert data['schema']=='openeda-stageflow-plan-v1'
    assert [x['stage'] for x in data['plan']['stages']] == ['frontend','final_report']
    assert not any(x['section']=='sta' for x in data['migration']['deferred_sections'])


def test_stageflow_cli_run_then_cache(monkeypatch, capsys, tmp_path):
    p=_write_project(tmp_path)
    monkeypatch.setattr('sys.argv',['openeda','stageflow','run',str(p)])
    assert main() == 0
    first=json.loads(capsys.readouterr().out)
    assert [x['status'] for x in first['stages']] == ['passed','passed']
    monkeypatch.setattr('sys.argv',['openeda','stageflow','run',str(p)])
    assert main() == 0
    second=json.loads(capsys.readouterr().out)
    assert [x['status'] for x in second['stages']] == ['cached','cached']
