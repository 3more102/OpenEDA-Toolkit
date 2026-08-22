import json
from pathlib import Path

import openeda
from openeda.stageflow import run_stageflow


def test_v35_parallel_example_runs_and_caches(tmp_path):
    assert openeda.__version__ == '3.5.0'
    src = Path('examples/v35')
    for p in src.iterdir():
        if p.is_file():
            (tmp_path / p.name).write_bytes(p.read_bytes())
    cfg = tmp_path / 'project.json'
    data = json.loads(cfg.read_text())
    data['build_dir'] = 'build'
    for key in ['sta','constraint_coverage','exception_analysis','design_check','cdc']:
        if isinstance(data.get(key), dict) and 'report' in data[key]:
            data[key]['report'] = f'build/{key}.json'
    data['stageflow']['report'] = 'build/stageflow_report.json'
    data['stageflow']['timeline_html'] = 'build/timeline.html'
    cfg.write_text(json.dumps(data, indent=2))
    first = run_stageflow(cfg)
    assert first['success'] is True
    assert first['scheduler']['mode'] == 'parallel'
    assert first['scheduler']['max_workers'] == 4
    assert first['scheduler']['max_parallel_observed'] >= 2
    assert Path(first['timeline_html']).is_file()
    second = run_stageflow(cfg)
    assert all(row['status'] == 'cached' for row in second['stages'])
