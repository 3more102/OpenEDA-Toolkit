import json
import threading
import time
from pathlib import Path

from openeda.flow_engine import FlowContext, FlowEngine, StageSpec


def _ctx(tmp_path: Path) -> FlowContext:
    cfg = tmp_path / 'project.json'
    cfg.write_text('{}', encoding='utf-8')
    return FlowContext({}, cfg, tmp_path, tmp_path / 'build')


def test_parallel_scheduler_runs_independent_stages_concurrently(tmp_path):
    ctx = _ctx(tmp_path)
    barrier = threading.Barrier(2)

    def runner(name):
        def _run(c):
            barrier.wait(timeout=2.0)
            return {'success': True, 'name': name}
        return _run

    stages = [
        StageSpec('a', runner('a')),
        StageSpec('b', runner('b')),
        StageSpec('final', lambda c: {'success': True}, dependencies=('a', 'b')),
    ]
    result = FlowEngine(ctx, stages).run_parallel(max_workers=2)
    assert result['success'] is True
    assert result['scheduler']['mode'] == 'parallel'
    assert result['scheduler']['max_parallel_observed'] >= 2
    assert [x['status'] for x in result['stages']] == ['passed', 'passed', 'passed']
    workers = {x.get('worker') for x in result['stages'][:2]}
    assert len(workers) == 2


def test_resource_group_limit_serializes_same_group(tmp_path):
    ctx = _ctx(tmp_path)
    lock = threading.Lock()
    active = 0
    max_active = 0

    def heavy(c):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with lock:
            active -= 1
        return {'success': True}

    stages = [
        StageSpec('a', heavy, resource_group='timing'),
        StageSpec('b', heavy, resource_group='timing'),
    ]
    result = FlowEngine(ctx, stages).run_parallel(max_workers=2, resource_limits={'timing': 1})
    assert result['success'] is True
    assert max_active == 1
    assert result['scheduler']['resource_limits'] == {'timing': 1}


def test_parallel_second_run_is_fully_cached(tmp_path):
    ctx = _ctx(tmp_path)
    stages = [
        StageSpec('a', lambda c: {'success': True}),
        StageSpec('b', lambda c: {'success': True}),
        StageSpec('final', lambda c: {'success': True}, dependencies=('a','b')),
    ]
    engine = FlowEngine(ctx, stages)
    first = engine.run_parallel(max_workers=3)
    assert [x['status'] for x in first['stages']] == ['passed','passed','passed']
    second = FlowEngine(ctx, stages).run_parallel(max_workers=3)
    assert [x['status'] for x in second['stages']] == ['cached','cached','cached']


def test_optional_failure_does_not_block_required_aggregator_parallel(tmp_path):
    ctx = _ctx(tmp_path)
    stages = [
        StageSpec('base', lambda c: {'success': True}),
        StageSpec('screen', lambda c: {'success': False, 'reason': 'screen finding'}, dependencies=('base',), required=False),
        StageSpec('final', lambda c: {'success': True}, dependencies=('base','screen')),
    ]
    result = FlowEngine(ctx, stages).run_parallel(max_workers=2)
    status = {x['name']: x['status'] for x in result['stages']}
    assert status == {'base':'passed','screen':'failed','final':'passed'}
    assert result['success'] is True
    assert result['summary']['optional_failures'] == 1


def test_optional_failure_does_not_block_required_aggregator_serial(tmp_path):
    ctx = _ctx(tmp_path)
    stages = [
        StageSpec('base', lambda c: {'success': True}),
        StageSpec('screen', lambda c: {'success': False}, dependencies=('base',), required=False),
        StageSpec('final', lambda c: {'success': True}, dependencies=('screen',)),
    ]
    result = FlowEngine(ctx, stages).run()
    status = {x['name']: x['status'] for x in result['stages']}
    assert status['screen'] == 'failed'
    assert status['final'] == 'passed'
    assert result['success'] is True


def test_required_failure_blocks_downstream_parallel(tmp_path):
    ctx = _ctx(tmp_path)
    stages = [
        StageSpec('bad', lambda c: {'success': False, 'reason': 'boom'}),
        StageSpec('after', lambda c: {'success': True}, dependencies=('bad',)),
    ]
    result = FlowEngine(ctx, stages).run_parallel(max_workers=2)
    status = {x['name']: x['status'] for x in result['stages']}
    assert status['bad'] == 'failed'
    assert status['after'] == 'blocked'
    assert result['success'] is False
    assert result['summary']['blocking_failures'] >= 1


def test_parallel_validation_rejects_invalid_limits(tmp_path):
    ctx = _ctx(tmp_path)
    engine = FlowEngine(ctx, [StageSpec('a', lambda c: {'success': True})])
    import pytest
    with pytest.raises(ValueError):
        engine.run_parallel(max_workers=0)
    with pytest.raises(ValueError):
        engine.run_parallel(max_workers=2, resource_limits={'timing': 0})
