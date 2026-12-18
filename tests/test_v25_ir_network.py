import json
import pytest
from openeda.ir_network import IRNode, IRResistor, IRNetworkSpec, analyze_ir_network, load_ir_network_spec


def test_ir_network_solves_simple_chain():
    spec=IRNetworkSpec(1.0,(
        IRNode('VDD',fixed_voltage_v=1.0),
        IRNode('n1',current_a=0.1),
        IRNode('n2',current_a=0.1),
    ),(
        IRResistor('VDD','n1',0.1),
        IRResistor('n1','n2',0.1),
    ))
    r=analyze_ir_network(spec,max_drop_percent=5.0)
    rows={x['node']:x for x in r['nodes']}
    # VDD->n1 carries 0.2A => 20mV drop; n1->n2 carries 0.1A => another 10mV.
    assert rows['n1']['voltage_v'] == pytest.approx(0.98)
    assert rows['n2']['voltage_v'] == pytest.approx(0.97)
    assert r['worst_node']['node'] == 'n2'
    assert r['passed']
    assert r['total_resistive_loss_w'] == pytest.approx(0.005)


def test_ir_network_flags_drop_limit():
    spec=IRNetworkSpec(1.0,(IRNode('VDD',fixed_voltage_v=1.0),IRNode('load',current_a=0.5)),(IRResistor('VDD','load',0.2),))
    r=analyze_ir_network(spec,max_drop_percent=5.0)
    assert not r['passed']
    assert r['violation_count'] == 1
    assert r['worst_node']['drop_percent'] == pytest.approx(10.0)


def test_ir_network_loader_and_disconnect(tmp_path):
    p=tmp_path/'ir.json'
    p.write_text(json.dumps({'nominal_voltage_v':1.2,'nodes':[{'name':'VDD','fixed_voltage_v':1.2},{'name':'x','current_a':0.1}], 'resistors':[{'a':'VDD','b':'x','resistance_ohm':0.1}]}))
    assert analyze_ir_network(load_ir_network_spec(p))['node_count'] == 2
    bad=IRNetworkSpec(1.0,(IRNode('VDD',fixed_voltage_v=1.0),IRNode('x',current_a=0.1),IRNode('y')), (IRResistor('x','y',1.0),))
    with pytest.raises(ValueError): analyze_ir_network(bad)


@pytest.mark.parametrize('resistance', (1., 1e16, 1e18))
def test_ir_ladder_is_invariant_under_proportional_scaling(resistance):
    spec = IRNetworkSpec(1., (
        IRNode('src', fixed_voltage_v=1.),
        IRNode('a', .1 / resistance),
        IRNode('b', .2 / resistance),
    ), (
        IRResistor('src', 'a', resistance),
        IRResistor('a', 'b', resistance),
    ))
    result = analyze_ir_network(spec, max_drop_percent=40)
    voltages = {row['node']: row['voltage_v'] for row in result['nodes']}
    assert voltages == pytest.approx({'src': 1., 'a': .7, 'b': .5})
    assert result['violations'] == ['b']
