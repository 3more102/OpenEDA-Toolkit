import json
import pytest
from openeda.clock_tree import ClockTreeNode, ClockTreeSpec, analyze_clock_tree, load_clock_tree_spec


def sample_spec():
    return ClockTreeSpec('clk','clk',(
        ClockTreeNode('clk'),
        ClockTreeNode('bufA','clk',0.10),
        ClockTreeNode('bufB','clk',0.12),
        ClockTreeNode('ff0/CK','bufA',0.05,True),
        ClockTreeNode('ff1/CK','bufB',0.08,True),
    ))


def test_clock_tree_latency_skew_and_limits():
    r=analyze_clock_tree(sample_spec(),max_skew_ns=0.06,max_fanout=2,max_latency_ns=0.25)
    assert r['sink_count'] == 2
    assert r['min_sink_latency_ns'] == pytest.approx(0.15)
    assert r['max_sink_latency_ns'] == pytest.approx(0.20)
    assert r['skew_ns'] == pytest.approx(0.05)
    assert r['passed']


def test_clock_tree_detects_violation():
    r=analyze_clock_tree(sample_spec(),max_skew_ns=0.02,max_fanout=1)
    assert not r['passed']
    assert {x['type'] for x in r['violations']} == {'skew','fanout'}


def test_clock_tree_loader_and_cycle(tmp_path):
    p=tmp_path/'tree.json'
    p.write_text(json.dumps({'clock':'clk','source':'clk','nodes':[{'name':'clk'},{'name':'ff/CK','parent':'clk','delay_ns':0.1,'sink':True}]}))
    assert analyze_clock_tree(load_clock_tree_spec(p))['sink_count'] == 1
    bad=ClockTreeSpec('clk','clk',(ClockTreeNode('clk'),ClockTreeNode('a','b'),ClockTreeNode('b','a',sink=True)))
    with pytest.raises(ValueError): analyze_clock_tree(bad)
