import json
import pytest
from openeda.power_grid import PowerStripe, PowerGridSpec, analyze_power_grid, screen_em, load_power_grid_spec


def test_pdn_analytical_drop_and_connectivity():
    spec=PowerGridSpec(1.2,0.1,(PowerStripe('M4',10,100,4,0.02,1.0),),('SRAM0','SRAM1'),('SRAM0',))
    r=analyze_power_grid(spec)
    assert r['signoff'] is False
    assert r['effective_resistance_ohm'] == pytest.approx(0.05)
    assert r['estimated_drop_v'] == pytest.approx(0.005)
    assert r['missing_macro_power_connections'] == ['SRAM1']


def test_pdn_spec_loader(tmp_path):
    p=tmp_path/'pdn.json'; p.write_text(json.dumps({'voltage_v':1.0,'total_current_a':0.2,'stripes':[{'layer':'M5','width_um':5,'length_um':50,'count':2,'sheet_resistance_ohm_per_sq':0.01}]}))
    r=analyze_power_grid(load_power_grid_spec(p))
    assert r['estimated_drop_percent'] == pytest.approx(1.0)


def test_em_screen_ranks_and_detects_violation():
    r=screen_em([
        {'net':'ok','layer':'M2','current_a':0.01,'width_um':1.0,'thickness_um':1.0,'limit_a_per_um2':0.02},
        {'net':'bad','layer':'M2','current_a':0.03,'width_um':1.0,'thickness_um':1.0,'limit_a_per_um2':0.02},
    ])
    assert r['violations'] == 1 and not r['passed']
    assert r['nets'][0]['net'] == 'bad'
    assert r['nets'][0]['severity'] == 'critical'


def test_em_rejects_bad_geometry():
    with pytest.raises(ValueError): screen_em([{'net':'x','current_a':1,'width_um':0,'thickness_um':1,'limit_a_per_um2':1}])


@pytest.mark.parametrize('key', ('current_a', 'width_um', 'thickness_um', 'limit_a_per_um2'))
def test_em_rejects_nonfinite_inputs(key):
    item = {'net': 'x', 'current_a': .2, 'width_um': 1., 'thickness_um': 1., 'limit_a_per_um2': 1.}
    item[key] = float('nan')
    with pytest.raises(ValueError, match='nonfinite EM input'):
        screen_em([item])
