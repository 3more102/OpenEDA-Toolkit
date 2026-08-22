import json
from pathlib import Path

from openeda.cli import main
from openeda.project import Project
from openeda.stageflow import compile_stageflow_project, run_stageflow


def _copy_example(tmp_path: Path) -> Path:
    src = Path('examples/v34')
    for p in src.iterdir():
        if p.is_file():
            (tmp_path / p.name).write_bytes(p.read_bytes())
    cfg = tmp_path / 'project.json'
    data = json.loads(cfg.read_text())
    data.setdefault('stageflow', {})['jobs'] = 4
    data['stageflow']['resource_limits'] = {'analysis': 2, 'timing': 1}
    cfg.write_text(json.dumps(data, indent=2))
    return cfg


def test_stageflow_parallel_config_and_resource_groups(tmp_path):
    cfg = _copy_example(tmp_path)
    compiled = compile_stageflow_project(cfg)
    groups = {s.name: s.resource_group for s in compiled.stages}
    assert groups['internal_sta'] == 'timing'
    assert groups['constraint_coverage'] == 'analysis'
    assert groups['final_report'] == 'report'
    result = run_stageflow(cfg)
    assert result['success'] is True
    assert result['scheduler']['mode'] == 'parallel'
    assert result['scheduler']['max_workers'] == 4
    assert result['scheduler']['resource_limits']['analysis'] == 2
    assert result['scheduler']['max_parallel_observed'] >= 2
    assert result['timeline']


def test_stageflow_parallel_second_run_cached(tmp_path):
    cfg = _copy_example(tmp_path)
    first = run_stageflow(cfg)
    assert all(x['status'] == 'passed' for x in first['stages'])
    second = run_stageflow(cfg)
    assert all(x['status'] == 'cached' for x in second['stages'])


def test_project_api_parallel_stageflow(tmp_path):
    cfg = _copy_example(tmp_path)
    project = Project.load(cfg)
    result = project.stageflow_run(jobs=3, resource_limits={'analysis': 2})
    assert result['success'] is True
    assert result['scheduler']['mode'] == 'parallel'
    assert result['scheduler']['max_workers'] == 3


def test_cli_parallel_stageflow(monkeypatch, capsys, tmp_path):
    cfg = _copy_example(tmp_path)
    monkeypatch.setattr('sys.argv', [
        'openeda','stageflow','run',str(cfg),'--jobs','3',
        '--resource-limit','analysis=2','--resource-limit','timing=1'
    ])
    assert main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data['scheduler']['mode'] == 'parallel'
    assert data['scheduler']['max_workers'] == 3
    assert data['scheduler']['resource_limits'] == {'analysis':2,'timing':1}


def test_plan_exposes_resource_groups(tmp_path):
    cfg = _copy_example(tmp_path)
    project = Project.load(cfg)
    plan = project.stageflow_plan()
    rows = {x['stage']: x for x in plan['plan']['stages']}
    assert rows['internal_sta']['resource_group'] == 'timing'
    assert rows['cdc']['resource_group'] == 'analysis'


def test_stageflow_timeline_html_from_api(tmp_path):
    cfg = _copy_example(tmp_path)
    out = tmp_path / 'timeline.html'
    result = run_stageflow(cfg, jobs=3, resource_limits={'analysis': 2}, timeline_html=out)
    assert result['success'] is True
    assert result['timeline_html'] == str(out.resolve())
    text = out.read_text(encoding='utf-8')
    assert 'OpenEDA StageFlow' in text
    assert 'Peak parallelism' in text
    assert 'constraint_coverage' in text


def test_cli_timeline_html(monkeypatch, capsys, tmp_path):
    cfg = _copy_example(tmp_path)
    out = tmp_path / 'cli_timeline.html'
    monkeypatch.setattr('sys.argv', [
        'openeda','stageflow','run',str(cfg),'--jobs','3','--timeline-html',str(out)
    ])
    assert main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data['timeline_html'] == str(out.resolve())
    assert out.is_file()
